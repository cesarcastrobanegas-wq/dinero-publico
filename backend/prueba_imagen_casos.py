# encoding: utf-8
"""Prueba SIN RED de la imagen de cada pieza de /casos y de «Casos sobre este municipio» (30-11-2026):
  - cada pieza publicada tiene su imagen /casos/<slug>/imagen.png, PNG de 1200x675, dibujada con sus datos de
    _CASOS_IMAGEN, y es la de su NewsArticle, og:image y twitter:image, con texto alternativo;
  - cada número que sale en la imagen (cifra, nota y resumen) está tal cual en la pieza publicada, y también el pueblo;
  - cada municipio que enlaza la pieza está en su lista, y la ficha de cada uno de esos municipios enlaza a la pieza
    en castellano, catalán, gallego y euskera.
Web montada en una carpeta temporal (base vacía).

    python backend/prueba_imagen_casos.py      (proceso pesado: importa la web; de uno en uno)
"""
import html
import io
import json
import os
import re
import sys
import tempfile
from urllib.parse import unquote_plus

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
mal, bien = [], [0]
NUMERO = re.compile(r"(?<![\d.,])\d+(?:[.,]\d+)*(?![\d])")


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


def numeros(texto):
    return [n.rstrip(".,") for n in NUMERO.findall(texto)]


def texto_plano(pagina):
    cuerpo = pagina.split('<div class="static-page">', 1)[-1]
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", cuerpo)))


def main():
    os.environ.update(DATA_DIR=tempfile.mkdtemp(prefix="imagen_casos_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9")
    real = sys.stdout
    sys.stdout = io.StringIO()                       # app.py habla mucho al importar
    try:
        import app
    finally:
        sys.stdout = real
    import imagen_casos
    from PIL import Image

    def get(ruta):
        code, h, body = app._route_get(ruta, {}, gzip_ok=False)
        return code, h, body

    publicados = [c["slug"] for c in app._CASOS if c["slug"] not in app._CASOS_BORRADOR_POR_SLUG]
    comprobar(len(publicados) == 19, f"19 piezas publicadas: {len(publicados)}")
    comprobar(not [s for s in publicados if s not in app._CASOS_IMAGEN],
              f"todas las piezas tienen imagen: faltan {[s for s in publicados if s not in app._CASOS_IMAGEN]}")
    comprobar(not [s for s in app._CASOS_IMAGEN if s not in publicados],
              f"ninguna imagen de una pieza que no existe: {[s for s in app._CASOS_IMAGEN if s not in publicados]}")
    sitio = re.sub(r"^https?://", "", app.SITE_URL).rstrip("/")

    for slug in publicados:
        datos = app._CASOS_IMAGEN.get(slug)
        if not datos:
            continue
        # ── la imagen ──
        code, h, png = get(f"/casos/{slug}/imagen.png")
        comprobar(code == 200 and h.get("Content-Type") == "image/png", f"{slug}: imagen.png responde {code}")
        if code != 200:
            continue
        img = Image.open(io.BytesIO(png))
        comprobar(img.size == (1200, 675) and img.format == "PNG", f"{slug}: PNG de 1200x675 ({img.size})")
        comprobar(png == imagen_casos.dibujar(datos["lugar"], datos["cifra"], datos["nota"], datos["linea"], sitio),
                  f"{slug}: la imagen está dibujada con sus datos de _CASOS_IMAGEN")
        comprobar(len(imagen_casos.lineas_resumen(datos["linea"])) <= 2, f"{slug}: el resumen cabe en dos líneas")
        for campo in ("lugar", "cifra", "nota", "linea"):
            comprobar(datos[campo].strip() and len(datos[campo]) <= 110, f"{slug}: {campo} vacío o demasiado largo")

        # ── la pieza: cabecera y NewsArticle ──
        code, _h, pagina = get("/casos/" + slug)
        pagina = pagina.decode("utf-8") if isinstance(pagina, bytes) else pagina
        url_img = f"{app.SITE_URL}/casos/{slug}/imagen.png"
        alt = app._caso_imagen_alt(slug)
        comprobar(f'<meta property="og:image" content="{html.escape(url_img)}">' in pagina, f"{slug}: og:image")
        comprobar(f'<meta name="twitter:image" content="{html.escape(url_img)}">' in pagina, f"{slug}: twitter:image")
        comprobar('<meta property="og:image:width" content="1200">' in pagina
                  and '<meta property="og:image:height" content="675">' in pagina, f"{slug}: medidas en og:image")
        comprobar(f'<meta property="og:image:alt" content="{html.escape(alt)}">' in pagina
                  and f'<meta name="twitter:image:alt" content="{html.escape(alt)}">' in pagina,
                  f"{slug}: texto alternativo en og y twitter")
        comprobar(datos["lugar"] in alt and datos["cifra"] in alt and datos["linea"] in alt,
                  f"{slug}: el texto alternativo dice lo que pone la imagen")
        bloques = re.findall(r'<script type="application/ld\+json">(.*?)</script>', pagina, re.S)
        noticias = [json.loads(b) for b in bloques if '"NewsArticle"' in b]
        imagen_na = noticias[0]["image"] if noticias else []
        comprobar(imagen_na == [url_img], f"{slug}: imagen del NewsArticle ({imagen_na})")

        # ── las cifras de la imagen están en la pieza ──
        texto = texto_plano(pagina)
        en_pieza = set(numeros(texto))
        for campo in ("cifra", "nota", "linea", "lugar"):
            faltan = [n for n in numeros(datos[campo]) if n not in en_pieza]
            comprobar(not faltan, f"{slug}: números de «{campo}» que no están en la pieza: {faltan}")
        comprobar(datos["cifra"] in texto or datos["cifra"].replace(" ", "\xa0") in texto,
                  f"{slug}: la cifra «{datos['cifra']}» está escrita igual en la pieza")
        lugar = re.sub(r"\s*\(.*?\)|…|\by otros\b|^España, \d+ municipios$", "", datos["lugar"])
        for parte in [p.strip() for p in re.split(r",| y ", lugar) if p.strip()]:
            if parte not in ("Contratos menores",):
                comprobar(parte in texto, f"{slug}: el lugar «{parte}» no sale en la pieza")

        # ── los municipios de la pieza ──
        enlazados = {(unquote_plus(n), p) for n, p in
                     re.findall(r'href="/\?muni=([^"&]+)&amp;provincia=([a-z_]+)"', pagina.split('<div class="static-page">', 1)[-1])}
        lista = set(datos["municipios"])
        comprobar(enlazados <= lista, f"{slug}: municipios enlazados que faltan en _CASOS_IMAGEN: {enlazados - lista}")
        for nombre, prov in lista:
            comprobar(nombre in app.MUNICIPIOS_POR_PROVINCIA.get(prov, []), f"{slug}: «{nombre}» no está en {prov}")
            visible = re.sub(r"^(.*), (el|la|los|las|El|La|Los|Las)$", r"\2 \1", nombre)
            comprobar((nombre, prov) in enlazados or visible.split(" de ")[0] in texto
                      or nombre.split(" ")[0] in texto, f"{slug}: «{nombre}» no sale en la pieza")

    # ── la ficha de cada municipio con caso enlaza a la pieza, en los cuatro idiomas ──
    por_muni = {}
    for slug, datos in app._CASOS_IMAGEN.items():
        for m in datos["municipios"]:
            por_muni.setdefault(m, []).append(slug)
    titulos = {"es": "Casos sobre este municipio", "ca": "Casos sobre aquest municipi",
               "gl": "Casos sobre este municipio", "eu": "Udalerri honi buruzko kasuak"}
    comprobar(len(por_muni) >= 30, f"municipios con caso: {len(por_muni)}")
    for (nombre, prov), slugs in sorted(por_muni.items()):
        for lang, titulo in titulos.items():
            pagina = ficha(app, nombre, prov, lang)
            comprobar(titulo in pagina, f"{nombre} ({prov}) [{lang}]: falta «{titulo}»")
            pref = "" if lang == "es" else f"/{lang}"
            for slug in slugs:
                comprobar(f'href="{pref}/casos/{slug}"' in pagina, f"{nombre} ({prov}) [{lang}]: no enlaza a {slug}")
    # un municipio sin casos no lleva el bloque; una pieza que no existe no tiene imagen
    comprobar("Casos sobre este municipio" not in ficha(app, "Abanilla", "murcia", "es"), "Abanilla sin casos")
    comprobar(app._casos_de_municipio_html("Cartagena", "murcia").count("<li>") == 3, "Cartagena: tres piezas")
    comprobar(get("/casos/no-existe/imagen.png")[0] == 404, "imagen de una pieza que no existe: 404")
    comprobar(get("/casos/../imagen.png")[0] == 404, "ruta rara: 404")
    # una página que no es de /casos sigue con la imagen genérica
    code, _h, portada = get("/metodologia")
    portada = portada.decode("utf-8") if isinstance(portada, bytes) else portada
    comprobar("/imagen.png" not in portada and 'content="630"' in portada, "/metodologia con la imagen genérica")

    print(f"{bien[0]} comprobaciones bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    return 1 if mal else 0


def ficha(app, nombre, prov, lang):
    """La ficha de un municipio (sin contratos: la base está vacía) en el idioma pedido, con los enlaces ya
    reescritos como los sirve la web."""
    datos = [{"municipio": nombre, "provincia": prov, "contratos": [], "total_contratos": 0}]
    t1 = app._I18N_IDIOMA.set(lang)
    t2 = app._I18N_RUTA.set(("/", f"muni={nombre}&provincia={prov}"))
    try:
        salida, sys.stdout = sys.stdout, io.StringIO()
        try:
            pagina = app.render_html(datos, muni_filter=nombre, provincia=prov)
        finally:
            sys.stdout = salida
        return pagina if lang == "es" else app._i18n_reescribir_html(pagina, lang)
    finally:
        app._I18N_RUTA.reset(t2)
        app._I18N_IDIOMA.reset(t1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
