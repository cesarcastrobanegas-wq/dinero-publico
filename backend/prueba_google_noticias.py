# encoding: utf-8
"""Prueba SIN RED de lo que pide Google Noticias (29-11-2026): fecha de publicación y de actualización visibles en
cada pieza de /casos, datos estructurados NewsArticle, /sitemap-noticias.xml (solo las de los dos últimos días),
robots.txt, la política editorial y el sitemap general. Web montada en una carpeta temporal (base vacía).

    python backend/prueba_google_noticias.py      (proceso pesado: importa la web; de uno en uno)
"""
import json
import os
import re
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
import xml.etree.ElementTree as ET

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
mal, bien = [], [0]


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


def main():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="noticias_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9")
    for v in ("CASOS_AUTOR", "EXCLUSION_CLAVE"):
        os.environ.pop(v, None)
    import app

    def get(ruta):
        code, h, body = app._route_get(ruta, {}, gzip_ok=False)
        return code, h, body.decode("utf-8") if isinstance(body, bytes) else body

    publicados = [c["slug"] for c in app._CASOS if c["slug"] not in app._CASOS_BORRADOR_POR_SLUG]
    comprobar(len(publicados) == 23, f"23 piezas publicadas (19 + 4 del 14-12): {len(publicados)}")
    sin_fecha = [s for s in publicados if s not in app._CASOS_FECHAS]
    comprobar(not sin_fecha, f"todas las piezas tienen fechas: faltan {sin_fecha}")
    sobran = [s for s in app._CASOS_FECHAS if s not in publicados]
    comprobar(not sobran, f"ninguna fecha de una pieza que no existe: {sobran}")
    for s, (p, a) in app._CASOS_FECHAS.items():
        comprobar(app._caso_fecha_valida(p) and app._caso_fecha_valida(a) and p[:10] <= a[:10],
                  f"fechas bien formadas y en orden: {s} {p} {a}")

    for slug in publicados:
        code, _h, html = get("/casos/" + slug)
        comprobar(code == 200, f"{slug}: {code}")
        bloques = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        noticias = [json.loads(b) for b in bloques if '"NewsArticle"' in b]
        comprobar(len(noticias) == 1, f"{slug}: un NewsArticle ({len(noticias)})")
        if not noticias:
            continue
        n = noticias[0]
        pub, act = app._CASOS_FECHAS[slug]
        comprobar(n["datePublished"] == pub and n["dateModified"] == act, f"{slug}: fechas en el NewsArticle")
        comprobar(0 < len(n["headline"]) <= 110 and n["image"] and n["image"][0].startswith("https://"),
                  f"{slug}: titular e imagen")
        # 14-12-2026: el titular es el que se ve en la pieza (su <h1>), no el del <title>
        h1s = [re.sub(r"\s+", " ", app.html.unescape(re.sub(r"<[^>]+>", "", x))).strip()
               for x in re.findall(r"<h1[^>]*>(.*?)</h1>", html, re.S)]
        comprobar(n["headline"][:1].isupper() or n["headline"][:1].isdigit(), f"{slug}: titular en mayúscula ({n['headline'][:40]})")
        comprobar(any(h and h[:110] == n["headline"] for h in h1s), f"{slug}: titular = el <h1> visible ({n['headline'][:40]})")
        comprobar(n["author"][0]["@type"] == "Organization" and n["author"][0]["name"] == "Dinero Público",
                  f"{slug}: sin CASOS_AUTOR firma la organización")
        comprobar(n["mainEntityOfPage"]["@id"].endswith("/casos/" + slug), f"{slug}: página principal")
        comprobar(f'<time datetime="{pub}">' in html and "Publicado el" in html and 'href="/politica-editorial"' in html,
                  f"{slug}: fecha visible y enlace a la política editorial")
    # una pieza con fecha de actualización distinta y autor por variable de entorno
    slug = publicados[0]
    antes = app._CASOS_FECHAS[slug]
    app._CASOS_FECHAS[slug] = ("2026-09-29", "2026-12-03")
    os.environ["CASOS_AUTOR"] = "Nombre De Prueba"
    with app._paginas_lock:                        # la página ya montada está guardada: se vuelve a montar
        app._paginas_cache.clear()
    _c, _h, html = get("/casos/" + slug)
    n = json.loads(re.search(r'<script type="application/ld\+json">(\{"@context":"https://schema.org","@type":'
                             r'"NewsArticle".*?)</script>', html, re.S).group(1))
    comprobar("actualizado el" in html and "3 de diciembre de 2026" in html, "actualizado visible cuando cambia")
    comprobar(n["author"][0] == {"@type": "Person", "name": "Nombre De Prueba",
                                 "url": app.SITE_URL.rstrip("/") + "/quien-soy"}, f"autor por variable: {n['author']}")
    app._CASOS_FECHAS[slug] = antes
    os.environ.pop("CASOS_AUTOR")

    # 14-12-2026: piezas nuevas con la hora real de publicación (las 19 de antes, solo con el día)
    viejas = [s for s in publicados if s in app._CASOS_FECHAS and len(app._CASOS_FECHAS[s][0]) > 10
              and app._CASOS_FECHAS[s][0] < "2026-12-14"]
    comprobar(not viejas, f"ninguna pieza anterior al 14-12 con hora inventada: {viejas}")
    app._CASOS_FECHAS[slug] = ("2026-12-14T22:40+01:00", "2026-12-14T22:40+01:00")
    with app._paginas_lock:
        app._paginas_cache.clear()
    _c, _h, html = get("/casos/" + slug)
    n = json.loads(re.search(r'<script type="application/ld\+json">(\{"@context":"https://schema.org","@type":'
                             r'"NewsArticle".*?)</script>', html, re.S).group(1))
    comprobar(n["datePublished"] == "2026-12-14T22:40+01:00" and n["dateModified"] == "2026-12-14T22:40+01:00",
              f"NewsArticle con hora y zona: {n['datePublished']}")
    comprobar('<time datetime="2026-12-14T22:40+01:00">14 de diciembre de 2026 a las 22:40</time>' in html
              and "actualizado el" not in html, "hora visible y sin «actualizado» si no cambia")
    raiz_h = ET.fromstring(app._sitemap_noticias_xml(hoy="2026-12-15"))
    fechas_h = [u.find("n:news/n:publication_date", {"n": "http://www.google.com/schemas/sitemap-news/0.9"}).text
                for u in raiz_h.findall("{http://www.sitemaps.org/schemas/sitemap/0.9}url")]
    comprobar("2026-12-14T22:40+01:00" in fechas_h, f"sitemap de noticias con hora: {fechas_h}")
    comprobar(not app._caso_fecha_valida("2026-12-14 22:40") and not app._caso_fecha_valida("2026-12-14T22:40"),
              "fecha con hora pero sin zona: no vale")
    app._CASOS_FECHAS[slug] = antes
    with app._paginas_lock:
        app._paginas_cache.clear()

    # sitemap de noticias
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9", "n": "http://www.google.com/schemas/sitemap-news/0.9"}
    raiz = ET.fromstring(app._sitemap_noticias_xml(hoy="2026-12-01"))
    locs = [u.find("s:loc", ns).text for u in raiz.findall("s:url", ns)]
    comprobar(len(locs) == 6 and all("/casos/" in l for l in locs), f"01-12: las 6 del 30-11 ({len(locs)})")
    pub = raiz.find("s:url/n:news/n:publication_date", ns).text
    comprobar(pub == "2026-11-30", f"fecha de publicación en el sitemap: {pub}")
    comprobar(raiz.find("s:url/n:news/n:publication/n:language", ns).text == "es", "idioma es")
    titulos_n = [t.text for t in raiz.findall("s:url/n:news/n:title", ns)]
    comprobar(all(t[:1].isupper() or t[:1].isdigit() for t in titulos_n), f"títulos del sitemap en mayúscula: {titulos_n}")
    raiz = ET.fromstring(app._sitemap_noticias_xml(hoy="2026-12-03"))
    comprobar(raiz.findall("s:url", ns) == [], "03-12: ya ninguna (más de 2 días)")
    raiz = ET.fromstring(app._sitemap_noticias_xml(hoy="2026-11-29"))
    comprobar(raiz.findall("s:url", ns) == [], "29-11: las del 30-11 todavía no")
    code, h, body = get("/sitemap-noticias.xml")
    comprobar(code == 200 and "xml" in h.get("Content-Type", "") and ET.fromstring(body) is not None,
              "la ruta del sitemap de noticias")

    _c, _h, robots = get("/robots.txt")
    comprobar("Sitemap: https://dinero-publico.com/sitemap-noticias.xml" in robots.replace(app.SITE_URL,
                                                                                         "https://dinero-publico.com"),
              "robots.txt anuncia el sitemap de noticias")
    code, _h, html = get("/politica-editorial")
    comprobar(code == 200 and "Correcciones" in html and 'href="/quien-soy"' in html, "política editorial")
    # 02-12-2026: réplica y derecho de respuesta de las administraciones juntos en una sola sección, antes de correcciones
    plano = " ".join(html.split())
    comprobar(plano.count("<h2>Derecho de r") == 1
              and 0 < plano.find("<h2>Derecho de réplica de las administraciones</h2>") < plano.find("<h2>Correcciones</h2>")
              and "le damos un plazo para contestar" in plano
              and "le preguntamos expresamente si desea que la publiquemos" in plano
              and "si la respuesta ofrece una justificación lógica y suficiente, no publicamos la pieza" in plano
              and "Solo la publicamos si la administración nos lo pide por escrito" in plano
              and "«El Ayuntamiento de X explica…»" in plano
              and "incluimos su respuesta íntegra o fielmente resumida." in plano
              and "«La versión del Ayuntamiento»" in plano,
              "política editorial: derecho de respuesta de las administraciones")
    cuerpo =html[html.find('<div class="static-page">'):]
    cuerpo = cuerpo[:cuerpo.find("</div>") + 6].lower()        # solo el texto de la página, no la plantilla común
    for palabra in ("fraude", "corrupc", "delito"):
        comprobar(palabra not in cuerpo, f"política editorial sin «{palabra}»")
    _c, _h, mapa = get("/sitemap.xml")
    comprobar("/politica-editorial</loc>" in mapa, "la política editorial en el sitemap")
    comprobar("<lastmod>2026-11-30</lastmod>" in mapa, "las piezas con su fecha en el sitemap")
    comprobar(app._i18n_ruta_editorial("/politica-editorial") if hasattr(app, "_i18n_ruta_editorial") else True,
              "la política editorial se trata como página editorial en los otros idiomas")


main()
print(f"{bien[0]} bien, {len(mal)} mal")
for m in mal:
    print("  MAL:", m)
print("TODO BIEN" if not mal else "HAY FALLOS")
sys.exit(1 if mal else 0)
