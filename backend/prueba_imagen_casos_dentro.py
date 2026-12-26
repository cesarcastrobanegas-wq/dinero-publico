# encoding: utf-8
"""Prueba SIN RED de la imagen de cada pieza de /casos DENTRO de la web (01-12-2026):
  - cada pieza publicada, en castellano, catalán, gallego y euskera (en castellano y, con I18N_CASOS_PUBLICADOS, con
    las traducciones que hay), lleva arriba, justo bajo el título, su imagen /casos/<slug>/imagen.png|.jpg a todo el
    ancho, con su texto alternativo, sin loading="lazy", y la imagen responde 200;
  - la lista de /casos y el bloque «Casos de investigación» de la portada, en los cuatro idiomas, lleva una miniatura por pieza, en su orden, con loading="lazy" y texto
    alternativo, antes del título de la pieza;
  - una página que no es de /casos no lleva ninguna;
  - el control de cifras de las traducciones sigue cuadrando (el texto alternativo no cuenta).
Web montada en una carpeta temporal (base vacía).

    python backend/prueba_imagen_casos_dentro.py      (proceso pesado: importa la web; de uno en uno)
"""
import html
import io
import os
import re
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
from urllib.parse import parse_qs

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
mal, bien = [], [0]
IDIOMAS = ("es", "ca", "gl", "eu")


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


def main():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="imagen_casos_dentro_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9")
    os.environ.pop("I18N_CASOS_PUBLICADOS", None)
    real = sys.stdout
    sys.stdout = io.StringIO()                       # app.py habla mucho al importar
    try:
        import app
    finally:
        sys.stdout = real

    def get(ruta):
        ruta, _, query = ruta.partition("?")
        code, _h, body = app._route_get_i18n(ruta, parse_qs(query), gzip_ok=False, query_string=query)
        return code, (body.decode("utf-8") if isinstance(body, bytes) else body)

    publicados = [c["slug"] for c in app._CASOS if c["slug"] not in app._CASOS_BORRADOR_POR_SLUG]
    comprobar(len(publicados) == 23, f"23 piezas publicadas (19 + 4 del 14-12): {len(publicados)}")

    def revisar_pieza(slug, lang, etiqueta):
        pref = "" if lang == "es" else f"/{lang}"
        code, pagina = get(f"{pref}/casos/{slug}")
        comprobar(code == 200, f"{etiqueta}: la pieza responde {code}")
        ruta = app._caso_imagen_ruta("/casos/" + slug)
        alt = html.escape(app._caso_imagen_alt(slug))
        imgs = re.findall(r'<img class="caso-imagen-pieza"[^>]*>', pagina)
        comprobar(len(imgs) == 1, f"{etiqueta}: una sola imagen de pieza ({len(imgs)})")
        if not imgs:
            return
        img = imgs[0]
        comprobar(f'src="{ruta}"' in img, f"{etiqueta}: src {ruta} ({img[:120]})")
        comprobar(f'alt="{alt}"' in img, f"{etiqueta}: texto alternativo")
        comprobar('width="1200" height="675"' in img and 'lang="es"' in img, f"{etiqueta}: medidas y lang")
        comprobar("loading=" not in img, f"{etiqueta}: la de la pieza no es perezosa (se ve al abrir)")
        # arriba del todo, bajo el título: entre </h1> y la imagen no hay nada
        comprobar(re.search(r'</h1>\s*<img class="caso-imagen-pieza"', pagina), f"{etiqueta}: justo bajo el título")
        comprobar(pagina.find('<div class="static-page">') < pagina.find("<h1>") < pagina.find(img),
                  f"{etiqueta}: dentro de la página, tras el título")

    for lang in IDIOMAS:
        for slug in publicados:
            revisar_pieza(slug, lang, f"{slug} [{lang}]")

    # la imagen que enlazan responde
    for slug in publicados:
        code, _h, _b = app._route_get_i18n(app._caso_imagen_ruta("/casos/" + slug), {}, gzip_ok=False)
        comprobar(code == 200, f"{slug}: su imagen responde {code}")

    # la lista de /casos y el bloque «Casos de investigación» de la portada (02-12-2026), en los cuatro idiomas
    # (02-12-2026, noche) y la portada de cada provincia (/?provincia=X), con dos de muestra
    for lang, donde in [(l, d) for d in ("/casos", "/", "/?provincia=murcia", "/?provincia=madrid") for l in IDIOMAS]:
        pref = "" if lang == "es" else f"/{lang}"
        code, pagina = get(f"{pref}{donde}")
        etq = f"{donde} [{lang}]"
        comprobar(code == 200, f"{etq} responde {code}")
        comprobar(pagina.count('class="region-grid casos-lista"') == 1, f"{etq}: lista de casos")
        tarjetas = re.findall(r'<a class="region-card caso-tarjeta" href="([^"]+)">\s*(<img [^>]*>)\s*'
                              r'<div class="caso-tarjeta-texto">\s*<h3>', pagina)
        comprobar([h.rsplit("/", 1)[-1] for h, _i in tarjetas] == publicados,
                  f"{etq}: una tarjeta con miniatura por pieza y en orden ({len(tarjetas)})")
        for href, img in tarjetas:
            slug = href.rsplit("/", 1)[-1]
            comprobar(href == f"{pref}/casos/{slug}", f"{etq}: enlace con su prefijo ({href})")
            comprobar('class="caso-miniatura"' in img and f'src="{app._caso_imagen_ruta("/casos/" + slug)}"' in img,
                      f"{etq} {slug}: miniatura con su imagen")
            comprobar('loading="lazy"' in img, f"{etq} {slug}: miniatura con loading=lazy")
            comprobar(f'alt="{html.escape(app._caso_imagen_alt(slug))}"' in img, f"{etq} {slug}: texto alternativo")
        comprobar(f'href="{app._pwa_asset("/static/style.css")}"' in pagina, f"{etq}: con la hoja de estilo nueva")
    # en el móvil (max-width:700px) la tarjeta pasa a columna: la imagen encima del título; en escritorio, a la izquierda
    _c, css = get("/static/style.css")
    p_fila = css.find(".casos-lista .caso-tarjeta{flex-direction:row")
    p_col = css.find(".casos-lista .caso-tarjeta{flex-direction:column")
    p_media = css.rfind("@media (max-width:700px){", 0, p_col)
    comprobar(0 <= p_fila < p_media < p_col and "\n}" not in css[p_media:p_col]
              and css.find(".caso-miniatura{flex:none;width:100%;}", p_col) > p_col,
              "en escritorio la miniatura va a la izquierda y en el móvil encima del título, a todo el ancho")

    # una pieza sin imagen (o un borrador) no lleva <img>; otra página tampoco
    comprobar(app._caso_imagen_html("no-existe") == "", "pieza que no existe: sin imagen")
    app._CASOS_BORRADOR_POR_SLUG[publicados[0]] = lambda: ""
    comprobar(app._caso_imagen_html(publicados[0]) == "", "borrador: sin imagen")
    del app._CASOS_BORRADOR_POR_SLUG[publicados[0]]
    _c, meto = get("/metodologia")
    comprobar("caso-imagen-pieza" not in meto and "caso-miniatura" not in meto.split("<style", 1)[0] + meto.split("</style>")[-1],
              "/metodologia sin imagen de caso")

    # con las traducciones publicadas: también llevan la imagen y las cifras siguen cuadrando
    os.environ["I18N_CASOS_PUBLICADOS"] = "gl,ca,eu"
    for lang in ("ca", "gl", "eu"):
        for nombre in sorted(os.listdir(os.path.join(app.CASOS_I18N_DIR, lang))):
            slug = nombre[:-5]
            ok, faltan, sobran = app._comparar_cifras_caso(slug, lang)
            comprobar(ok, f"{slug} [{lang}]: cifras de la traducción ({dict(faltan)}, {dict(sobran)})")
            revisar_pieza(slug, lang, f"{slug} [{lang}, traducida]")
            _c, pagina = get(f"/{lang}/casos/{slug}")
            comprobar(f'<a href="/casos">{app._CASOS_I18N_TEXTOS[lang]["volver"]}' in pagina
                      or f'{app._CASOS_I18N_TEXTOS[lang]["volver"]}' in pagina, f"{slug} [{lang}]: es la traducción")
    os.environ.pop("I18N_CASOS_PUBLICADOS", None)

    print(f"{bien[0]} comprobaciones bien, {len(mal)} mal")
    for m in mal[:60]:
        print("  MAL:", m)
    return 1 if mal else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
