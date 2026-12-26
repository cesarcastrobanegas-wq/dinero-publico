# encoding: utf-8
"""Prueba de la oposición estimada en parte (18-12-2026): una persona con limitación del tratamiento (ver
prueba_limitacion_rgpd.py) cuyo nombre vuelve a verse SOLO en la ficha de un municipio y junto a los contratos de una
sociedad. Sin red: base vacía en una carpeta temporal, clave de prueba y lista de prueba (no la real).

- La lista no guarda el nombre, el municipio ni la sociedad en claro (solo huellas).
- Ficha del municipio (es/ca/gl/eu), formales y menores: el HTML no lleva el nombre; lleva el hueco con data-nosnippet
  y el script que lo pide a la ruta diferida. El otro administrador se sigue viendo tal cual.
- La ruta diferida da el nombre solo para ese contexto, con X-Robots-Tag noindex y sin caché; 404 para otro municipio
  u otra sociedad; 403 a los robots; con prefijo de idioma, tapado. robots.txt la bloquea antes de «Allow: /».
- En cualquier otro sitio sigue tapado: ficha de otro municipio con la misma sociedad, /api/buscar, /?q=, sitemap.
- El buscador no devuelve nada por su nombre (completo, en otro orden o dos palabras) ni la cruza en «Directivo».
- Si el BORME deja de darla como administradora vigente (otro administrador o sociedad extinguida), la excepción se
  apaga sola.

Nombres, sociedades y NIF: inventados (ninguna persona real).

    python backend/prueba_oposicion_parcial.py      (proceso pesado: importa la web; de uno en uno)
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
NUEVO = "Ruiz Supuesto, Carlos Imaginario"
EMPRESA, OTRA = "Metales de Prueba, S.L.", "Talleres Inventados, S.L."
SOCIEDAD_BORME = "METALES DE PRUEBA SOCIEDAD LIMITADA"
MUNI, PROV, OTRO_MUNI = "Valls", "tarragona", "Reus"
CLAVE = "clave-de-prueba-oposicion-" + "0" * 20


def main():
    tmp = temporal_pruebas.mkdtemp(prefix="oposicion_parcial_")
    lista = os.path.join(tmp, "limitaciones.json")
    os.environ.update(DATA_DIR=os.path.join(tmp, "datos"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", DINERO_HILOS_EN_POST_FORK="1", EXCLUSION_CLAVE=CLAVE,
                      LIMITACIONES_RGPD_FILE=lista)
    os.makedirs(os.environ["DATA_DIR"])
    import limitaciones_rgpd as L
    L.anadir(NOMBRE, ruta=lista)                          # primero la limitación, como el 03-12
    L.parcial(NOMBRE, MUNI, PROV, "Metales de Prueba SL", ruta=lista)
    crudo_lista = open(lista, encoding="utf-8").read()
    mal, bien = [], [0]

    def comprobar(cond, texto):
        if cond:
            bien[0] += 1
        else:
            mal.append(texto)

    # ── el módulo ────────────────────────────────────────────────────────────────────────────────────────────────
    for palabra in ("Inventado", "Prueba", "Valls", "valls", "Metales", "metales", "tarragona"):
        comprobar(palabra not in crudo_lista, f"la lista guarda «{palabra}» en claro")
    d = json.loads(crudo_lista)
    comprobar(len(d["entradas"]) == 1 and d["entradas"][0]["medida"] == L.MEDIDA_PARCIAL, "una entrada parcial")
    comprobar(L.cargar(lista) and len(L.cargar_contextos(lista)) == 1, "carga de huellas y contextos")
    comprobar(not L.parcial(NOMBRE, MUNI, PROV, SOCIEDAD_BORME, ruta=lista), "el mismo contexto se añade dos veces")
    comprobar(L.huella_contexto(NOMBRE, MUNI, PROV, "Metales de Prueba, S.L.")
              == L.huella_contexto("IÑIGO INVENTADO PEREZ PRUEBA", "VALLS", "Tarragona", SOCIEDAD_BORME),
              "el contexto depende de mayúsculas, tildes, orden o forma jurídica")
    comprobar(L.huella_contexto(NOMBRE, OTRO_MUNI, PROV, SOCIEDAD_BORME) not in L.cargar_contextos(lista),
              "otro municipio casa con el contexto")

    # ── la web ───────────────────────────────────────────────────────────────────────────────────────────────────
    import app
    app._DISCO_CONFIABLE = True
    comprobar(app.LIMITACIONES_RGPD_PARCIALES == L.cargar_contextos(lista), "la web no carga los contextos")
    reg = lambda nombre, doc, soc, ext=None: {"nombre": nombre, "cargo": "Administrador Único", "desde": "20260120",
                                              "fuente": doc, "sociedad_borme": soc, "extinguida": ext}
    borme = {app.normalizar(EMPRESA): reg(NOMBRE.upper(), "BORME-A-2026-1-11", SOCIEDAD_BORME),
             app.normalizar(OTRA): reg(OTRO.upper(), "BORME-A-2026-2-22", "TALLERES INVENTADOS SL")}
    app.ADMINISTRADORES_BORME = dict(borme)

    def ficha(muni):
        contratos = [{"titulo": f"Contrato de prueba {i}", "organo": f"Ayuntamiento de {muni}", "empresa": e,
                      "nif": "", "importe": "5.000,00 €", "importe_num": 5000.0 + i, "fuente": "PLACE",
                      "fecha": "2026-06-01", "url": f"https://contrataciondelsectorpublico.gob.es/prueba/{muni}/{i}"}
                     for i, e in enumerate((EMPRESA, OTRA))]
        app._db_set_municipio(muni, {"municipio": muni, "organismo": f"Ayuntamiento de {muni}", "contratos": contratos,
                                     "total_contratos": 2, "alertas": [], "timestamp": time.time()}, provincia=PROV)
        with app._db_lock:
            app._db.execute("INSERT OR REPLACE INTO contratos_menors_locales (id, municipio, provincia, fuente, "
                            "adjudicatari, nif, import_num, data_adjudicacio, exercici, descripcio, ts) "
                            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            (f"prueba-op-{muni}", muni, PROV, "place-menores", EMPRESA, "", 900.0, "2026-05-02",
                             "2026", "Menor de prueba", 1.0))
            app._db.commit()
    ficha(MUNI)
    ficha(OTRO_MUNI)

    def pedir(ruta, query="", ua="Mozilla/5.0 (Windows NT 10.0; Win64; x64) Firefox/133.0"):
        env = {"REQUEST_METHOD": "GET", "PATH_INFO": ruta, "QUERY_STRING": query, "HTTP_USER_AGENT": ua,
               "REMOTE_ADDR": "127.0.0.1", "wsgi.input": io.BytesIO(b""), "CONTENT_LENGTH": "0",
               "HTTP_ACCEPT_ENCODING": "gzip"}
        res = {}

        def sr(estado, cab, exc=None):
            res["estado"], res["cab"] = estado, dict(cab)
        cuerpo = b"".join(app.app(env, sr))
        if res["cab"].get("Content-Encoding") == "gzip":
            cuerpo = gzip.decompress(cuerpo)
        return int(res["estado"][:3]), res["cab"], cuerpo.decode("utf-8", "replace")

    def sin_nombre(texto):
        t = texto.lower().replace("\\u00ed", "í").replace("\\u00f1", "ñ").replace("\\u00e9", "é")
        return all(p not in t for p in ("íñigo inventado", "iñigo inventado", "inigo inventado", "perez prueba",
                                        "pérez prueba"))

    def limpiar():
        app._paginas_cache.clear()
        app._FILTRO_SALIDA_LIMPIOS.clear()

    q_ficha = f"muni={MUNI}&provincia={PROV}"
    for pref in ("", "/ca", "/gl", "/eu"):
        code, _c, html = pedir(pref + "/", q_ficha)
        et = pref or "es"
        comprobar(code == 200, f"{et}: código {code}")
        comprobar(sin_nombre(html), f"{et}: el nombre va en el HTML de la ficha")
        comprobar(html.count('class="adm-dif" data-nosnippet') == 2, f"{et}: faltan los 2 huecos (formal y menor)")
        comprobar('<div class="directivo" data-nosnippet>' in html, f"{et}: el hueco no está en un data-nosnippet")
        comprobar(L.RUTA_DIFERIDA in html and "URLSearchParams" in html, f"{et}: falta el script del hueco")
        comprobar("gómez ejemplo" in html.lower(), f"{et}: el otro administrador ya no se ve")
        comprobar("BORME-A-2026-1-11" not in html, f"{et}: enlace al anuncio con el nombre")
        comprobar("Metales de Prueba" in html and "Contrato de prueba 0" in html, f"{et}: falta la sociedad")

    # la ruta diferida
    q_dif = f"m={MUNI}&p={PROV}&e=Metales+de+Prueba%2C+S.L.&n="
    code, cab, txt = pedir(L.RUTA_DIFERIDA, q_dif)
    comprobar(code == 200 and txt == NOMBRE.upper(), f"ruta diferida: {code}, no da el nombre")
    comprobar("noindex" in cab.get("X-Robots-Tag", "") and cab.get("Cache-Control") == "no-store",
              "ruta diferida sin noindex o con caché")
    for q_mal, que in ((f"m={OTRO_MUNI}&p={PROV}&e=Metales+de+Prueba%2C+S.L.", "otro municipio"),
                       (f"m={MUNI}&p=girona&e=Metales+de+Prueba%2C+S.L.", "otra provincia"),
                       (f"m={MUNI}&p={PROV}&e=Talleres+Inventados%2C+S.L.", "otra sociedad"),
                       ("", "sin datos")):
        code, _c, txt = pedir(L.RUTA_DIFERIDA, q_mal)
        comprobar(code == 404 and sin_nombre(txt), f"ruta diferida con {que}: {code}")
    code, _c, txt = pedir(L.RUTA_DIFERIDA, q_dif, ua="Mozilla/5.0 (compatible; Googlebot/2.1)")
    comprobar(code == 403 and sin_nombre(txt), f"ruta diferida a un robot: {code}")
    code, _c, txt = pedir("/gl" + L.RUTA_DIFERIDA, q_dif)
    comprobar(sin_nombre(txt), "ruta diferida con prefijo de idioma da el nombre")
    _c, _h, robots = pedir("/robots.txt")
    bloque = robots.split("User-agent: *", 1)[-1]
    comprobar("Disallow: /privado/" in bloque and bloque.index("Disallow: /privado/") < bloque.index("Allow: /"),
              "robots.txt no bloquea la ruta diferida antes de «Allow: /»")

    # en cualquier otro sitio, tapado
    code, _c, html = pedir("/", f"muni={OTRO_MUNI}&provincia={PROV}")
    comprobar(code == 200 and sin_nombre(html) and "adm-dif" not in html and "Nombre no mostrado" in html,
              "ficha de otro municipio: nombre visible o con hueco")
    code, _c, html = pedir("/", f"q=Metales+de+Prueba&provincia={PROV}")
    comprobar(sin_nombre(html) and "adm-dif" not in html, "/?q=sociedad: nombre visible o con hueco")
    for q in ("Íñigo Inventado Pérez Prueba", "PEREZ PRUEBA, IÑIGO", "inigo inventado"):
        _c, _h, html = pedir("/", f"q={q}&provincia={PROV}")
        comprobar("Contrato de prueba" not in html, f"/?q={q!r} da resultados")
        for tipo in ("directivo", "empresa", "ayuntamiento"):
            _c, _h, j = pedir("/api/buscar", f"tipo={tipo}&q={q}")
            r = json.loads(j)
            comprobar(not r.get("grupos") and not r.get("resultados"), f"/api/buscar {tipo} {q!r} da resultados")
    _c, _h, j = pedir("/api/buscar", "tipo=directivo&q=prueba")    # palabra del apellido y de la sociedad
    comprobar(sin_nombre(j) and all("Metales" not in g["empresa"] for g in json.loads(j).get("grupos", [])),
              "/api/buscar directivo cruza la persona con su sociedad")
    _c, _h, j = pedir("/api/buscar", "tipo=directivo&q=gomez")
    comprobar(len(json.loads(j).get("grupos", [])) == 1, "/api/buscar directivo ya no encuentra al otro")
    _c, _h, j = pedir("/api/buscar", "tipo=empresa&q=metales de prueba")
    comprobar(json.loads(j).get("resultados") and sin_nombre(j) and "Nombre no mostrado" in j,
              "/api/buscar empresa: sin la sociedad o con el nombre")
    for ruta in ("/sitemap.xml", "/sitemap-empresas.xml"):
        _c, _h, x = pedir(ruta)
        comprobar(sin_nombre(x), f"{ruta} con el nombre")

    # vigencia: si cesa (otro administrador) o la sociedad se extingue, la excepción se apaga sola
    for cambio, que in ((reg(NUEVO.upper(), "BORME-A-2026-3-33", SOCIEDAD_BORME), "cese"),
                        (reg(NOMBRE.upper(), "BORME-A-2026-1-11", SOCIEDAD_BORME, ext="20261201"), "extinción")):
        app.ADMINISTRADORES_BORME = dict(borme, **{app.normalizar(EMPRESA): cambio})
        limpiar()
        code, _c, html = pedir("/", q_ficha)
        comprobar(code == 200 and sin_nombre(html) and "adm-dif" not in html, f"{que}: sigue el hueco")
        code, _c, txt = pedir(L.RUTA_DIFERIDA, q_dif)
        comprobar(code == 404 and sin_nombre(txt), f"{que}: la ruta diferida sigue dando el nombre ({code})")
    app.ADMINISTRADORES_BORME = dict(borme)
    limpiar()

    # sin contextos (solo limitación): como el 03-12, tapado y sin hueco
    app.LIMITACIONES_RGPD_PARCIALES = frozenset()
    limpiar()
    code, _c, html = pedir("/", q_ficha)
    comprobar(sin_nombre(html) and "adm-dif" not in html and "Nombre no mostrado" in html, "sin contextos: hueco")
    code, _c, _t = pedir(L.RUTA_DIFERIDA, q_dif)
    comprobar(code == 404, "sin contextos: la ruta diferida da algo")

    print(f"{bien[0]} bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
