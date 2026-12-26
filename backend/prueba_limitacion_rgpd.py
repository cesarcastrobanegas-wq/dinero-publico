# encoding: utf-8
"""Prueba de la limitación del tratamiento (art. 18 RGPD) de administradores del BORME (03-12-2026). Sin red: base
vacía en una carpeta temporal, clave de prueba y lista de prueba (no la real).

- El nombre con limitación no sale en ninguna respuesta (ficha del municipio en es/ca/gl/eu, JSON), en ningún orden
  de palabras, con o sin tildes ni mayúsculas, ni escrito como \\u00e1 en JSON; en su lugar «Nombre no mostrado» en el
  idioma de la página. La sociedad, su contrato y el cargo siguen.
- Su celda no enlaza al anuncio del BORME; la de otra sociedad sí. Otro administrador se sigue viendo.
- Sin la clave, o sin la huella en la lista, se ve como antes (la lista no hace nada por sí sola).
- El ETag cambia con la lista (sin eso, una copia vieja con el nombre podría volver con un 304).

Nombres, sociedades y NIF: inventados (ninguna persona real).

    python backend/prueba_limitacion_rgpd.py      (proceso pesado: importa la web; de uno en uno)
"""
import gzip
import io
import json
import os
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

NOMBRE = "Pérez Prueba, Íñigo Inventado"            # con tildes y coma, como en el BORME
OTRO = "Gómez Ejemplo, Ana Ficticia"
EMPRESA, OTRA = "Metales de Prueba, S.L.", "Talleres Inventados, S.L."
CLAVE = "clave-de-prueba-limitacion-" + "0" * 20


def main():
    tmp = temporal_pruebas.mkdtemp(prefix="limitacion_rgpd_")
    lista = os.path.join(tmp, "limitaciones.json")
    os.environ.update(DATA_DIR=os.path.join(tmp, "datos"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", DINERO_HILOS_EN_POST_FORK="1", EXCLUSION_CLAVE=CLAVE,
                      LIMITACIONES_RGPD_FILE=lista)
    os.makedirs(os.environ["DATA_DIR"])
    import limitaciones_rgpd as L
    L.anadir(NOMBRE, ruta=lista)
    crudo_lista = open(lista, encoding="utf-8").read()
    mal, bien = [], [0]

    def comprobar(cond, texto):
        if cond:
            bien[0] += 1
        else:
            mal.append(texto)

    comprobar("Inventado" not in crudo_lista and "Prueba" not in crudo_lista, "la lista guarda el nombre")
    # ── el módulo, sin la web ───────────────────────────────────────────────────────────────────────────────────
    huellas = L.cargar(lista)
    comprobar(len(huellas) == 1, "una entrada")
    comprobar(L.nombres_limitados(["IÑIGO INVENTADO PEREZ PRUEBA", OTRO], huellas) == {"IÑIGO INVENTADO PEREZ PRUEBA"},
              "la huella casa en otro orden, mayúsculas y sin tildes; no con otro nombre")
    rx = L.compilar([NOMBRE])
    for variante in ("Pérez Prueba, Íñigo Inventado", "PEREZ PRUEBA IÑIGO INVENTADO", "Íñigo Inventado Pérez Prueba",
                     "p\\u00e9rez prueba, \\u00cd\\u00f1igo inventado", "Pérez&nbsp;Prueba".replace("&nbsp;", " ")
                     + " Íñigo Inventado"):
        comprobar(L.tapar(f"<td>{variante}</td>", rx)[1] == 1, f"no tapa la variante {variante!r}")
    comprobar(L.tapar("Pérez Pruebas Íñigo Inventado", rx)[1] == 0, "tapa una palabra distinta")
    comprobar(L.tapar(NOMBRE, rx, "ca")[0] == "Nom no mostrat", "reemplazo en catalán")
    os.environ.pop("EXCLUSION_CLAVE")
    comprobar(L.nombres_limitados([NOMBRE], huellas) == set(), "sin clave no casa nada")
    os.environ["EXCLUSION_CLAVE"] = CLAVE

    # ── la web ───────────────────────────────────────────────────────────────────────────────────────────────────
    import app
    app._DISCO_CONFIABLE = True
    comprobar(app.LIMITACIONES_RGPD == huellas, "la web no carga la lista")
    reg = lambda nombre, doc: {"nombre": nombre, "cargo": "Administrador Único", "desde": "20260120", "fuente": doc,
                               "sociedad_borme": "x", "extinguida": None}
    app.ADMINISTRADORES_BORME = {app.normalizar(EMPRESA): reg(NOMBRE.upper(), "BORME-A-2026-1-11"),
                                 app.normalizar(OTRA): reg(OTRO.upper(), "BORME-A-2026-2-22")}
    contratos = [{"titulo": f"Contrato de prueba {i}", "organo": "Ayuntamiento de Vila-seca", "empresa": e, "nif": "",
                  "importe": "5.000,00 €", "importe_num": 5000.0 + i, "fuente": "PLACE", "fecha": "2026-06-01",
                  "url": f"https://contrataciondelsectorpublico.gob.es/prueba/{i}"} for i, e in enumerate((EMPRESA, OTRA))]
    app._db_set_municipio("Vila-seca", {"municipio": "Vila-seca", "organismo": "Ayuntamiento de Vila-seca",
                                        "contratos": contratos, "total_contratos": 2, "alertas": [],
                                        "timestamp": time.time()}, provincia="tarragona")

    def pedir(ruta, query="", inm=""):
        env = {"REQUEST_METHOD": "GET", "PATH_INFO": ruta, "QUERY_STRING": query, "HTTP_USER_AGENT": "Mozilla/5.0",
               "REMOTE_ADDR": "127.0.0.1", "wsgi.input": io.BytesIO(b""), "CONTENT_LENGTH": "0",
               "HTTP_ACCEPT_ENCODING": "gzip"}
        if inm:
            env["HTTP_IF_NONE_MATCH"] = inm
        res = {}

        def sr(estado, cab, exc=None):
            res["estado"], res["cab"] = estado, dict(cab)
        cuerpo = b"".join(app.app(env, sr))
        if res["cab"].get("Content-Encoding") == "gzip":
            cuerpo = gzip.decompress(cuerpo)
        return int(res["estado"][:3]), res["cab"], cuerpo.decode("utf-8", "replace")

    def sin_nombre(texto):
        t = texto.lower()
        return all(p not in t for p in ("íñigo inventado", "iñigo inventado", "perez prueba", "pérez prueba"))

    q = "muni=Vila-seca&provincia=tarragona"
    for pref, reemplazo in (("", "Nombre no mostrado"), ("/ca", "Nom no mostrat"), ("/gl", "Nome non mostrado"),
                            ("/eu", "Izena ez da erakusten")):
        code, cab, html = pedir(pref + "/", q)
        comprobar(code == 200, f"{pref or 'es'}: código {code}")
        comprobar(sin_nombre(html), f"{pref or 'es'}: el nombre sale en la ficha")
        comprobar(reemplazo in html, f"{pref or 'es'}: no dice «{reemplazo}»")
        comprobar("Metales de Prueba" in html and "Contrato de prueba 0" in html, f"{pref or 'es'}: falta la sociedad o el contrato")
        comprobar("gómez ejemplo" in html.lower(), f"{pref or 'es'}: el otro administrador ya no se ve")
        comprobar("BORME-A-2026-1-11" not in html and "BORME-A-2026-2-22" in html,
                  f"{pref or 'es'}: enlaces al anuncio del BORME mal")
    # la misma página otra vez (ya en la caché de páginas): sigue tapado
    code, cab, html = pedir("/", q)
    comprobar(sin_nombre(html), "la segunda vez (página en caché) sale el nombre")
    # con el ETag de la respuesta (si lo hay) no vuelve una copia con el nombre
    if cab.get("ETag"):
        code2, _c, html2 = pedir("/", q, inm=cab["ETag"])
        comprobar(code2 == 304 or sin_nombre(html2), "304 con nombre")
    # JSON con el nombre escrito con á (ensure_ascii) también se tapa
    j = json.dumps({"directivo": NOMBRE}).encode()
    _c, _h, b = app._filtro_salida_dni("/api/prueba", 200, {"Content-Type": "application/json"}, j)
    comprobar(sin_nombre(json.loads(b)["directivo"]) and "Nombre no mostrado" in b.decode(), "JSON con \\u00e1")
    # el ETag lleva la lista dentro
    _c, h1, _b = app._con_etag("/x", "", 200, {"Content-Type": "text/html"}, b"cuerpo")
    import hashlib
    comprobar(h1["ETag"] != 'W/"' + hashlib.sha1(b"cuerpo").hexdigest()[:20] + '"', "el ETag no cambia con la lista")
    # el nombre sigue en los datos (limitación, no supresión)
    comprobar(app.ADMINISTRADORES_BORME[app.normalizar(EMPRESA)]["nombre"] == NOMBRE.upper(), "se ha borrado el dato")

    # sin la lista, se ve como antes
    app.LIMITACIONES_RGPD = frozenset()
    app._paginas_cache.clear()
    app._FILTRO_SALIDA_LIMPIOS.clear()
    code, cab, html = pedir("/", q)
    comprobar("íñigo inventado" in html.lower() and "BORME-A-2026-1-11" in html, "sin lista no se ve el nombre")

    print(f"{bien[0]} bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
