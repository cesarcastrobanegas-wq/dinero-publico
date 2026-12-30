# encoding: utf-8
"""Prueba SIN RED del punto (e) del INFORME ADSENSE (05-12-2026): bloques de anuncio SOLO en las páginas editoriales
(casos, guías, política editorial, quién soy) y en ninguna página de datos (fichas de municipio, empresa y entidad,
rankings, portadas...) mientras ANUNCIOS_EN_FICHAS esté apagado. Desde el 29-12-2026 el script de AdSense no va en ninguna página.
Con ANUNCIOS_EN_FICHAS encendido, vuelven a las fichas con FICHA_MIN_CONTRATOS_ANUNCIOS contratos o más (en castellano).

Web montada en una carpeta temporal (base vacía), sin hilos de fondo, con municipios, empresas y entidades INVENTADOS.

    python backend/prueba_adsense_anuncios.py      (proceso pesado: importa la web; de uno en uno)
"""
import json
import os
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


MUNICIPIOS = {"Villaprueba de Pocos": 10, "Villaprueba de Muchos": 25}            # contratos según el Índice
EMPRESAS = {"B99000052": ("Pruebas Cinco, S.L.", 5), "B99000305": ("Pruebas Treinta, S.L.", 30)}
ENTIDADES = {"prueba-mancomunidad-pequena": 3, "prueba-mancomunidad-grande": 25}
BLOQUE = 'class="adsbygoogle"'


def main():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="adsense_anuncios_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", I18N_PUBLICADOS="gl,ca,eu",
                      DINERO_HILOS_EN_POST_FORK="1")                         # sin hilos de fondo
    os.environ.pop("ANUNCIOS_EN_FICHAS", None)
    import app

    comprobar(app.ANUNCIOS_EN_FICHAS is False, "ANUNCIOS_EN_FICHAS apagado por defecto")
    app.ADSENSE_CLIENT_ID = "ca-pub-de-prueba"     # retirado el 29-12-2026: se rellena solo para esta prueba
    app.ADSENSE_SLOT_ID = "1234567890"     # para que _ad_banner_html pinte el <ins> y se vea dónde sale
    script = "adsbygoogle.js"

    def get(ruta):
        ruta_sin_q, _, query = ruta.partition("?")
        code, h, body = app._route_get_i18n(ruta_sin_q, app.parse_qs(query), gzip_ok=False, query_string=query)
        return code, dict(h), body.decode("utf-8") if isinstance(body, bytes) else body

    # ---------------------------------------------------------------- datos inventados
    for nombre in MUNICIPIOS:
        app._db_set_municipio(nombre, {"municipio": nombre, "total_contratos": 0, "contratos": []}, "burgos")
    app._INDICE_TRANSPARENCIA_CACHE.update(ts=time.time(), filas=[
        {"municipio": n, "provincia": "burgos", "n_contratos": k, "indice": None, "en_ranking": False,
         "componentes": {}, "comunidad_autonoma": "castilla_y_leon", "habitantes": 100} for n, k in MUNICIPIOS.items()])

    contrato = {"empresa": "Pruebas Treinta, S.L.", "nif": "B99000305", "importe": "1.000,00 €", "importe_num": 1000.0,
                "fecha": "2026-01-15", "titulo": "Servicio de prueba", "organo": "Mancomunidad de prueba"}
    app._entidades_tablas()
    with app._db_lock:
        for clave, n in ENTIDADES.items():
            app._db.execute("INSERT INTO entidades_locales (clave, tipo, nombre, provincia, data, n, importe, ts) "
                            "VALUES (?,?,?,?,?,?,?,?)",
                            (clave, "mancomunidad", f"Mancomunidad {clave}", "burgos",
                             json.dumps({"contratos": [dict(contrato, titulo=f"Servicio {i}") for i in range(n)]}),
                             n, 1000.0 * n, time.time()))
        app._db.commit()

    # índice de empresas desde una base APARTE con solo estas empresas (la web carga en la suya datos del repositorio)
    real = sqlite3.connect(app.DB_FILE)
    esquemas = [sql for (sql,) in real.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name IN ('municipios', 'contratos_menors_locales')")]
    real.close()
    db_real, app.DB_FILE = app.DB_FILE, os.path.join(os.environ["DATA_DIR"], "solo_inventadas.db")
    con = sqlite3.connect(app.DB_FILE)
    for sql in esquemas:
        con.execute(sql)
    con.executemany("INSERT INTO contratos_menors_locales (id, municipio, provincia, fuente, organisme, adjudicatari,"
                    " nif, import_num, data_adjudicacio, tipus_contracte, descripcio, ts)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    [(f"prueba-{nif}-{i}", "Villaprueba", "burgos", "rpc-girona", "Ayuntamiento de Villaprueba",
                      nombre, nif, 1000.0 + i, f"2026-0{1 + i % 9}-1{i % 9}", "Servicios", f"Servicio {i}", time.time())
                     for nif, (nombre, n) in EMPRESAS.items() for i in range(n)])
    con.commit()
    con.close()
    app._empresas_construir()
    app.DB_FILE = db_real

    ficha = {n: f"/?muni={app.quote_plus(n)}&provincia=burgos" for n in MUNICIPIOS}
    casos = [c["slug"] for c in app._CASOS if app._caso_publicado(c.get("slug"))]
    comprobar(len(casos) >= 5, f"hay casos publicados para probar ({len(casos)})")

    editoriales = (["/casos", "/politica-editorial", "/quien-soy", app._GUIA_LICITACIONES_RUTA]
                   + [f"/guias/{slug}" for slug, _titulo in app.GUIAS]          # guías cortas (punto g)
                   + [f"/casos/{s}" for s in casos])
    datos = ["/", "/?provincia=burgos", ficha["Villaprueba de Muchos"], ficha["Villaprueba de Pocos"],
             "/empresa/B99000305", "/empresa/B99000052", "/entidad?id=prueba-mancomunidad-grande",
             "/entidad?id=prueba-mancomunidad-pequena", "/entidades", "/rankings", "/metodologia", "/aviso-legal",
             "/convocatorias", "/fondos-ue", "/sueldos-concejales", "/esta-pagina-no-existe"]

    def revisar(rutas, con_bloque, etiqueta):
        for ruta in rutas:
            code, _, t = get(ruta)
            if code in (301, 302):
                continue
            comprobar(script not in t, f"{etiqueta}: {ruta} lleva el script de AdSense ({code})")
            comprobar((BLOQUE in t) == con_bloque,
                      f"{etiqueta}: {ruta} {'debería' if con_bloque else 'no debería'} llevar anuncio ({code})")

    # ---------------------------------------------------------------- ANUNCIOS_EN_FICHAS apagado (como queda)
    revisar(editoriales, True, "editorial")
    revisar(datos, False, "datos")
    revisar([f"/gl{r}" for r in ("/casos", "/quien-soy")] + [f"/ca/casos/{s}" for s in casos[:3]], True,
            "editorial traducida")
    revisar([f"/gl{ficha['Villaprueba de Muchos']}", "/eu/rankings", "/ca/"], False, "datos traducidos")
    code, _, t = get(ficha["Villaprueba de Muchos"])
    comprobar(code == 200 and "Villaprueba de Muchos" in t, "la ficha grande se sigue viendo")

    # ---------------------------------------------------------------- ANUNCIOS_EN_FICHAS encendido
    app.ANUNCIOS_EN_FICHAS = True
    revisar(editoriales, True, "encendido, editorial")
    revisar([ficha["Villaprueba de Muchos"], "/empresa/B99000305", "/entidad?id=prueba-mancomunidad-grande"], True,
            "encendido, ficha de 20 o más")
    revisar([ficha["Villaprueba de Pocos"], "/empresa/B99000052", "/entidad?id=prueba-mancomunidad-pequena",
             f"/gl{ficha['Villaprueba de Muchos']}", "/gl/entidad?id=prueba-mancomunidad-grande",
             "/", "/?provincia=burgos", "/rankings", "/entidades", "/aviso-legal"], False,
            "encendido, ficha pequeña, traducida o página de datos")
    app.ANUNCIOS_EN_FICHAS = False

    print(f"{bien[0]} comprobaciones bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    sys.exit(1 if mal else 0)


if __name__ == "__main__":
    main()
