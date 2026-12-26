# encoding: utf-8
"""Prueba SIN RED de los puntos (a), (b) y (c) del INFORME ADSENSE (05-12-2026):
  (a) /privacidad, /cookies y /contacto redirigen a /aviso-legal; el banner y el aviso legal ya no dicen «en el
      futuro» / «cuando esté activo» (en los cuatro idiomas);
  (b) fichas de municipio con menos de FICHA_MIN_CONTRATOS_INDEXAR contratos: noindex y fuera del sitemap; anuncios
      solo desde FICHA_MIN_CONTRATOS_ANUNCIOS;
  (c) fichas de municipio y de entidad en gl/ca/eu: canonical al castellano, noindex, sin hreflang y fuera del mapa
      por idioma.
Web montada en una carpeta temporal (base vacía) con municipios INVENTADOS.

    python backend/prueba_adsense_indexacion.py      (proceso pesado: importa la web; de uno en uno)
"""
import os
import re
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


# Municipios inventados (provincia de Burgos) y sus contratos según el Índice. None = sin fila en el Índice.
FICHAS = {"Villaprueba del Vacío": 0, "Villaprueba de Pocos": 3, "Villaprueba de Cinco": 5,
          "Villaprueba del Medio": 10, "Villaprueba de Muchos": 25, "Villaprueba Sin Fila": None}


def main():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="adsense_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", I18N_PUBLICADOS="gl,ca,eu")
    import app

    def get(ruta, idioma_qs=""):
        ruta_sin_q, _, query = ruta.partition("?")
        code, h, body = app._route_get_i18n(ruta_sin_q, app.parse_qs(query), gzip_ok=False, query_string=query)
        return code, dict(h), body.decode("utf-8") if isinstance(body, bytes) else body

    def robots(html_):
        m = re.search(r'<meta name="robots" content="([^"]+)">', html_)
        return m.group(1) if m else ""

    def canonical(html_):
        m = re.search(r'<link rel="canonical" href="([^"]+)">', html_)
        return m.group(1) if m else ""

    # ------------------------------------------------------------------ (a) redirecciones y textos
    for ruta, destino in (("/privacidad", "/aviso-legal"), ("/cookies", "/aviso-legal#cookies"),
                          ("/contacto", "/aviso-legal#contacto"), ("/contacto/", "/aviso-legal#contacto"),
                          ("/gl/cookies", "/gl/aviso-legal#cookies"), ("/eu/privacidad", "/eu/aviso-legal")):
        code, h, _ = get(ruta)
        comprobar(code == 301 and h.get("Location") == destino, f"{ruta} -> {destino}: {code} {h.get('Location')}")
    code, _, aviso = get("/aviso-legal")
    comprobar(code == 200 and 'id="cookies"' in aviso and 'id="contacto"' in aviso, "anclas #cookies y #contacto")
    comprobar("cuando esté activo" not in aviso and "Google AdSense</b> — para mostrar publicidad" in aviso,
              "aviso legal sin «cuando esté activo»")
    comprobar("en el futuro" not in aviso and "(Google Analytics y publicidad de Google AdSense)" in aviso,
              "banner sin «en el futuro»")
    for lang, banner, adsense in (
            ("gl", "(Google Analytics e publicidade de Google AdSense)", "Google AdSense</b> — para amosar publicidade"),
            ("ca", "(Google Analytics i publicitat de Google AdSense)", "Google AdSense</b> — per mostrar publicitat"),
            ("eu", "(Google Analytics eta Google AdSenseren publizitatea)", "Google AdSense</b> — publizitatea erakusteko")):
        code, _, t = get(f"/{lang}/aviso-legal")
        comprobar(banner in t, f"{lang}: banner traducido sin «en el futuro»")
        comprobar(adsense in t, f"{lang}: AdSense traducido sin «cuando esté activo»")
        comprobar("Usamos cookies propias y de terceros" not in t, f"{lang}: el banner no cae al castellano")

    # ------------------------------------------------------------------ (b) fichas con pocos contratos
    for nombre in FICHAS:
        app._db_set_municipio(nombre, {"municipio": nombre, "total_contratos": 0, "contratos": []}, "burgos")
    filas = [{"municipio": n, "provincia": "burgos", "n_contratos": k, "indice": None, "en_ranking": False,
              "componentes": {}, "comunidad_autonoma": "castilla_y_leon", "habitantes": 100}
             for n, k in FICHAS.items() if k is not None]
    # El precálculo de arranque va en otro hilo: si terminaba a mitad de la prueba, cambiaba estas filas por las suyas
    # (todas las fichas inventadas pasaban a «sin fila»). Desde aquí calcula lo mismo que ponemos, y se espera al que
    # ya estuviera en marcha.
    app._calcular_indice_transparencia = lambda: filas
    with app._indice_calculo_lock:
        app._INDICE_TRANSPARENCIA_CACHE.update(ts=time.time(), filas=filas)
    app.ADSENSE_SLOT_ID = "1234567890"     # para que _ad_banner_html pinte el <ins> y se vea dónde sale
    # Punto (e): los anuncios en fichas van tras ANUNCIOS_EN_FICHAS (apagado hasta la aprobación). Aquí se enciende para
    # probar el umbral de 20 del punto (b); apagado, ninguna ficha lleva anuncio (ver prueba_adsense_anuncios.py).
    app.ANUNCIOS_EN_FICHAS = True

    esperado = {  # nombre: (indexar, anuncios)
        "Villaprueba del Vacío": (False, False), "Villaprueba de Pocos": (False, False),
        "Villaprueba de Cinco": (True, False), "Villaprueba del Medio": (True, False),
        "Villaprueba de Muchos": (True, True), "Villaprueba Sin Fila": (True, False)}
    for nombre, (indexar, anuncios) in esperado.items():
        code, _, t = get(f"/?muni={app.quote_plus(nombre)}&provincia=burgos")
        comprobar(code == 200 and nombre in t, f"{nombre}: ficha {code}")
        comprobar(robots(t) == ("index, follow" if indexar else "noindex, follow"), f"{nombre}: robots {robots(t)}")
        comprobar(('class="adsbygoogle"' in t) == anuncios, f"{nombre}: anuncios {anuncios}")
        comprobar(app._ficha_indexable(nombre, "burgos") == indexar, f"{nombre}: _ficha_indexable")
    app.ANUNCIOS_EN_FICHAS = False
    code, _, t = get(f"/?muni={app.quote_plus('Villaprueba de Muchos')}&provincia=burgos")
    comprobar('class="adsbygoogle"' not in t, "ANUNCIOS_EN_FICHAS apagado: la ficha de 25 contratos sin anuncio")
    app.ANUNCIOS_EN_FICHAS = True
    code, _, portada = get("/")
    comprobar(code == 200 and robots(portada) == "index, follow" and 'class="adsbygoogle"' not in portada,
              "portada: indexada y sin anuncio, como antes (ya llevaba show_ad_banner=False)")
    code, _, prov = get("/?provincia=burgos")
    comprobar(code == 200 and robots(prov) == "index, follow", "portada de provincia: indexada, como antes")

    code, _, mapa = get("/sitemap.xml")
    locs = re.findall(r"<loc>([^<]+)</loc>", mapa)
    for nombre, (indexar, _a) in esperado.items():
        loc = f"{app.SITE_URL}/?muni={app.quote_plus(nombre)}&amp;provincia=burgos"
        comprobar((loc in locs) == indexar, f"sitemap: {nombre} {'dentro' if indexar else 'fuera'}")

    # Índice aún sin calcular (justo al arrancar): no se espera, se indexa todo y no hay anuncios en fichas.
    app._INDICE_TRANSPARENCIA_CACHE.update(ts=0.0, filas=None)
    t0 = time.time()
    comprobar(app._ficha_indexable("Villaprueba del Vacío", "burgos") is True, "sin Índice: se indexa")
    comprobar(app._ficha_con_anuncios("Villaprueba de Muchos", "burgos") is False, "sin Índice: sin anuncios")
    comprobar(time.time() - t0 < 0.5, "sin Índice: no espera al cálculo")
    app._INDICE_TRANSPARENCIA_CACHE.update(ts=time.time(), filas=filas)

    # ------------------------------------------------------------------ (c) idiomas
    comprobar(app._i18n_ficha_de_datos("/", "muni=Lorca") and app._i18n_ficha_de_datos("/entidad", "id=x")
              and not app._i18n_ficha_de_datos("/", "provincia=burgos") and not app._i18n_ficha_de_datos("/rankings"),
              "_i18n_ficha_de_datos")
    ruta = f"/?muni={app.quote_plus('Villaprueba de Muchos')}&provincia=burgos"
    code, _, es = get(ruta)
    comprobar('hreflang="gl"' not in es.split("</head>")[0], "ficha en castellano: sin hreflang")
    comprobar(canonical(es) == f"{app.SITE_URL}/?muni={app.quote_plus('Villaprueba de Muchos')}&amp;provincia=burgos",
              f"ficha en castellano: canonical propio ({canonical(es)})")
    for lang in ("gl", "ca", "eu"):
        code, h, t = get(f"/{lang}{ruta}")
        comprobar(code == 200, f"{lang}: ficha {code}")
        comprobar(robots(t) == "noindex, follow" and h.get("X-Robots-Tag") == "noindex", f"{lang}: ficha noindex")
        comprobar(canonical(t) == canonical(es), f"{lang}: canonical al castellano ({canonical(t)})")
        comprobar('hreflang="' not in t.split("</head>")[0].replace('hreflang="es" lang', ""),
                  f"{lang}: ficha sin hreflang en la cabecera")
        comprobar(f'href="/{lang}/aviso-legal"' in t, f"{lang}: la interfaz sigue en su idioma (enlaces prefijados)")
        # páginas traducidas de verdad: como antes
        code, h, q = get(f"/{lang}/quien-soy")
        comprobar(robots(q) == "index, follow" and canonical(q) == f"{app.SITE_URL}/{lang}/quien-soy"
                  and 'hreflang="es"' in q, f"{lang}: quién soy sigue indexada con su canonical y hreflang")
    comprobar(not any(re.match(rf"{re.escape(app.SITE_URL)}/(gl|ca|eu)/\?muni=", u) for u in locs),
              "sitemap: ninguna ficha de municipio en gl/ca/eu")
    comprobar(not any(re.match(rf"{re.escape(app.SITE_URL)}/(gl|ca|eu)/entidad", u) for u in locs),
              "sitemap: ninguna ficha de entidad en gl/ca/eu")
    comprobar(f"{app.SITE_URL}/gl/quien-soy" in locs and f"{app.SITE_URL}/eu/" in locs,
              "sitemap: las páginas traducidas siguen en gl/ca/eu")
    bloque = next((u for u in mapa.split("<url>") if "Villaprueba+de+Muchos" in u), "")
    comprobar(bloque and "xhtml:link" not in bloque, "sitemap: la ficha no lleva alternativas de idioma")

    print(f"{bien[0]} comprobaciones bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    sys.exit(1 if mal else 0)


if __name__ == "__main__":
    main()
