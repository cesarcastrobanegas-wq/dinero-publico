# encoding: utf-8
"""Prueba SIN RED del punto (d) del INFORME ADSENSE (05-12-2026): las fichas de empresa solo se indexan (y van a
/sitemap-empresas-*.xml) desde EMPRESAS_MIN_CONTRATOS_INDEXAR contratos, que pasa de 5 a 20 hasta que AdSense apruebe
el sitio. Por debajo: «noindex» y fuera del mapa, pero la ficha se ve igual. El umbral es una constante: si se baja,
las fichas vuelven al índice sin tocar nada más.

Web montada en una carpeta temporal (base vacía) con empresas y NIF INVENTADOS (contratos menores de mentira).

    python backend/prueba_adsense_empresas.py      (proceso pesado: importa la web; de uno en uno)
"""
import os
import re
import sqlite3
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
mal, bien = [], [0]


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


# Empresas inventadas: NIF de sociedad inventado -> (nombre, número de contratos)
EMPRESAS = {"B99000041": ("Pruebas Cuatro, S.L.", 4), "B99000052": ("Pruebas Cinco, S.L.", 5),
            "B99000193": ("Pruebas Diecinueve, S.L.", 19), "B99000204": ("Pruebas Veinte, S.L.", 20),
            "B99000305": ("Pruebas Treinta, S.L.", 30)}


def main():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="adsense_empresas_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", DINERO_HILOS_EN_POST_FORK="1")  # sin hilos de fondo
    import app

    comprobar(app.EMPRESAS_MIN_CONTRATOS_INDEXAR == 20, f"umbral = {app.EMPRESAS_MIN_CONTRATOS_INDEXAR} (debe ser 20)")

    def get(ruta):
        ruta_sin_q, _, query = ruta.partition("?")
        code, h, body = app._route_get_i18n(ruta_sin_q, app.parse_qs(query), gzip_ok=False, query_string=query)
        return code, dict(h), body.decode("utf-8") if isinstance(body, bytes) else body

    def robots(html_):
        m = re.search(r'<meta name="robots" content="([^"]+)">', html_)
        return m.group(1) if m else ""

    def sin_robots(html_):
        return re.sub(r'<meta name="robots" content="[^"]+">', "", html_)

    def mapa():
        _, _, indice = get("/sitemap-empresas.xml")
        locs = []
        for parte in re.findall(r"<loc>[^<]*/sitemap-empresas-(\d+)\.xml</loc>", indice):
            _, _, x = get(f"/sitemap-empresas-{parte}.xml")
            locs += re.findall(r"<loc>([^<]+)</loc>", x)
        return locs

    # contratos menores inventados -> índice de empresas. El índice se construye desde una base APARTE con solo estas
    # empresas (la web, al importarse, carga en la suya los contratos públicos que trae el repositorio).
    real = sqlite3.connect(app.DB_FILE)
    esquemas = [sql for (sql,) in real.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name IN ('municipios', 'contratos_menors_locales')")]
    real.close()
    db_real, app.DB_FILE = app.DB_FILE, os.path.join(os.environ["DATA_DIR"], "solo_inventadas.db")
    con = sqlite3.connect(app.DB_FILE)
    for sql in esquemas:
        con.execute(sql)
    filas = []
    for nif, (nombre, n) in EMPRESAS.items():
        for i in range(n):
            filas.append((f"prueba-{nif}-{i}", "Villaprueba", "burgos", "rpc-girona", "Ayuntamiento de Villaprueba",
                          nombre, nif, 1000.0 + i, f"2026-0{1 + i % 9}-1{i % 9}", "Servicios",
                          f"Servicio de prueba número {i}", time.time()))
    con.executemany("INSERT INTO contratos_menors_locales (id, municipio, provincia, fuente, organisme, adjudicatari,"
                    " nif, import_num, data_adjudicacio, tipus_contracte, descripcio, ts)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", filas)
    con.commit()
    con.close()
    app._empresas_construir()
    app.DB_FILE = db_real

    # ------------------------------------------------------------------ umbral 20
    paginas = {}
    for nif, (nombre, n) in EMPRESAS.items():
        code, h, t = get(f"/empresa/{nif}")
        paginas[nif] = t
        indexar = n >= 20
        comprobar(code == 200 and nombre in t and nif in t, f"{nombre}: la ficha se ve ({code})")
        comprobar(robots(t) == ("index, follow" if indexar else "noindex, follow"), f"{nombre}: robots {robots(t)}")
        comprobar((h.get("X-Robots-Tag") == "noindex") == (not indexar), f"{nombre}: X-Robots-Tag {h.get('X-Robots-Tag')}")
    locs = mapa()
    for nif, (nombre, n) in EMPRESAS.items():
        dentro = f"{app.SITE_URL}/empresa/{nif}" in locs
        comprobar(dentro == (n >= 20), f"sitemap (umbral 20): {nombre} {'dentro' if dentro else 'fuera'}")
    comprobar(len(locs) == 2, f"sitemap (umbral 20): 2 fichas ({len(locs)})")
    # la ficha de 5 a 19 contratos sigue enlazada desde el buscador / las fichas: no se borra nada
    code, _, t = get("/empresa/n-pruebas-diecinueve")
    comprobar(code == 301, f"la dirección por nombre sigue llevando a la ficha ({code})")

    # ------------------------------------------------------------------ el umbral se puede bajar
    app.EMPRESAS_MIN_CONTRATOS_INDEXAR = 5
    for nif, (nombre, n) in EMPRESAS.items():
        code, h, t = get(f"/empresa/{nif}")
        comprobar(robots(t) == ("index, follow" if n >= 5 else "noindex, follow"), f"umbral 5: {nombre} robots {robots(t)}")
        # la ficha es la misma con un umbral o con otro: solo cambia la etiqueta robots
        comprobar(sin_robots(t) == sin_robots(paginas[nif]), f"{nombre}: la ficha se ve igual con un umbral y con otro")
    locs = mapa()
    comprobar(sorted(u.rsplit("/", 1)[1] for u in locs) == ["B99000052", "B99000193", "B99000204", "B99000305"],
              f"sitemap (umbral 5): las de 5 o más ({locs})")
    app.EMPRESAS_MIN_CONTRATOS_INDEXAR = 20

    print(f"{bien[0]} comprobaciones bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    sys.exit(1 if mal else 0)


if __name__ == "__main__":
    main()
