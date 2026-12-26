# encoding: utf-8
"""Prueba SIN RED de la imagen de cada pieza de /casos y de «Casos sobre este municipio» (30-11-2026):
  - cada pieza publicada tiene su imagen /casos/<slug>/imagen.png (o .jpg, en JPEG, si lleva foto de fondo de
    Wikimedia Commons), de 1200x675, dibujada con sus datos de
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
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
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
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="imagen_casos_"), HTTP_PROXY="http://127.0.0.1:9",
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
    comprobar(len(publicados) == 23, f"23 piezas publicadas (19 + 4 del 14-12): {len(publicados)}")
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
        ext = "jpg" if datos.get("foto") else "png"
        tipo = "image/jpeg" if ext == "jpg" else "image/png"
        comprobar(app._caso_imagen_ruta("/casos/" + slug) == f"/casos/{slug}/imagen.{ext}", f"{slug}: ruta imagen.{ext}")
        otra = "png" if ext == "jpg" else "jpg"
        for vieja in (f"/casos/{slug}/imagen.{otra}", f"/casos/{slug}/imagen"):    # 18-12: 301 a la de ahora
            r_v = get(vieja)
            comprobar(r_v[0] == 301 and r_v[1].get("Location") == f"/casos/{slug}/imagen.{ext}",
                      f"{vieja}: 301 a imagen.{ext} ({r_v[0]} {r_v[1].get('Location')})")
        code, h, png = get(f"/casos/{slug}/imagen.{ext}")
        comprobar(code == 200 and h.get("Content-Type") == tipo, f"{slug}: imagen.{ext} responde {code}")
        if code != 200:
            continue
        img = Image.open(io.BytesIO(png))
        comprobar(img.size == (1200, 675) and img.format == ("JPEG" if ext == "jpg" else "PNG"),
                  f"{slug}: {ext} de 1200x675 ({img.size}, {img.format})")
        comprobar(len(png) < 350_000, f"{slug}: la imagen pesa menos de 350 KB ({len(png) // 1024} KB)")
        foto_f = app._caso_foto(slug)
        comprobar(bool(foto_f) == bool(datos.get("foto")), f"{slug}: la foto elegida ({datos.get('foto')}) se usa")
        esperado = imagen_casos.dibujar(datos["lugar"], datos["cifra"], datos["nota"], datos["linea"], sitio,
                                        foto=foto_f["ruta"] if foto_f else None,
                                        credito=app._caso_foto_credito(foto_f) if foto_f else "",
                                        formato="JPEG" if foto_f else "PNG")
        comprobar(png == esperado, f"{slug}: la imagen está dibujada con sus datos de _CASOS_IMAGEN (y su foto)")
        if foto_f:
            comprobar(png != imagen_casos.dibujar(datos["lugar"], datos["cifra"], datos["nota"], datos["linea"], sitio),
                      f"{slug}: con foto la imagen cambia")
            claro = sum(img.convert("L").crop((0, 20, 1200, 560)).getdata()) / (1200 * 540)
            comprobar(claro < 110, f"{slug}: el fondo con foto está oscurecido (brillo medio {claro:.0f})")
        comprobar(len(imagen_casos.lineas_resumen(datos["linea"])) <= 2, f"{slug}: el resumen cabe en dos líneas")
        for campo in ("lugar", "cifra", "nota", "linea"):
            comprobar(datos[campo].strip() and len(datos[campo]) <= 110, f"{slug}: {campo} vacío o demasiado largo")

        # ── la pieza: cabecera y NewsArticle ──
        code, _h, pagina = get("/casos/" + slug)
        pagina = pagina.decode("utf-8") if isinstance(pagina, bytes) else pagina
        url_img = f"{app.SITE_URL}/casos/{slug}/imagen.{ext}"
        comprobar(f'<meta property="og:image:type" content="{tipo}">' in pagina, f"{slug}: og:image:type {tipo}")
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

        # ── el crédito de la foto, al pie de la pieza ──
        if foto_f:
            pie = re.search(r'<p class="caso-foto-credito"[^>]*>(.*?)</p>', pagina, re.S)
            comprobar(pie and f'href="{html.escape(foto_f["enlace"])}"' in pie.group(1)
                      and html.escape(foto_f["autor"]) in pie.group(1) and foto_f["licencia"] in pie.group(1),
                      f"{slug}: crédito de la foto al pie, con enlace a Commons, autor y licencia")
            comprobar(foto_f["descripcion"] in alt, f"{slug}: el texto alternativo describe la foto")
        else:
            comprobar("caso-foto-credito" not in pagina, f"{slug}: sin foto, sin crédito")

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

    # ── las fotos: cada una tiene autor, licencia permitida y enlace a Commons ──
    usadas = {d["foto"] for d in app._CASOS_IMAGEN.values() if d.get("foto")}
    comprobar(usadas == set(app._CASOS_FOTOS), f"fotos con ficha y sin usar o usadas sin ficha: {usadas ^ set(app._CASOS_FOTOS)}")
    for clave, f in app._CASOS_FOTOS.items():
        comprobar(str(f.get("autor", "")).strip(), f"foto {clave}: sin autor")
        comprobar(f.get("licencia") in app.CASOS_FOTOS_LICENCIAS, f"foto {clave}: licencia no permitida ({f.get('licencia')})")
        comprobar(not re.search(r"\bN[CD]\b|-N[CD]", f.get("licencia", ""), re.I), f"foto {clave}: NC o ND")
        comprobar(f.get("licencia") in ("Dominio público", "CC0 1.0")
                  or str(f.get("licencia_url", "")).startswith("https://creativecommons.org/licenses/"),
                  f"foto {clave}: enlace a la licencia")
        comprobar(re.fullmatch(r"https://commons\.wikimedia\.org/wiki/File:\S+", f.get("enlace", "")),
                  f"foto {clave}: enlace a Commons ({f.get('enlace')})")
        comprobar(f.get("descripcion") and f.get("municipio") and f.get("titulo_commons", "").startswith("File:"),
                  f"foto {clave}: descripción, municipio y título")
        ruta = os.path.join(app.CASOS_FOTOS_DIR, clave + ".jpg")
        comprobar(os.path.exists(ruta) and Image.open(ruta).size == (1200, 675) and os.path.getsize(ruta) < 400_000,
                  f"foto {clave}: JPEG de 1200x675 y menos de 400 KB en el repositorio")
        pueblos = [d["municipios"] for d in app._CASOS_IMAGEN.values() if d.get("foto") == clave]
        comprobar(any(f["municipio"] in (n for n, _p in ms) or f["municipio"] in
                      (re.sub(r"^(.*), (El|La|Los|Las)$", r"\2 \1", n) for n, _p in ms) for ms in pueblos),
                  f"foto {clave}: es de un municipio de su pieza ({f['municipio']})")
    # una licencia no permitida o una foto que falta: se queda el diseño sin foto
    slug_f = next(s for s, d in app._CASOS_IMAGEN.items() if d.get("foto"))
    clave_f = app._CASOS_IMAGEN[slug_f]["foto"]
    antes = dict(app._CASOS_FOTOS[clave_f])
    app._CASOS_FOTOS[clave_f]["licencia"] = "CC BY-NC-SA 4.0"
    comprobar(app._caso_foto(slug_f) is None, "una licencia NC no se usa")
    app._CASOS_FOTOS[clave_f] = dict(antes, autor="")
    comprobar(app._caso_foto(slug_f) is None, "una foto sin autor no se usa")
    app._CASOS_FOTOS[clave_f] = antes
    comprobar(app._caso_foto(slug_f) is not None, "vuelta a la ficha buena")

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
    comprobar(get("/casos/no-existe/imagen")[0] == 404, "imagen sin extensión de una pieza que no existe: 404")
    for lang in ("gl", "ca", "eu"):                                   # 18-12: la 301 también con prefijo de idioma
        s_l = "casas-ibanez-pavimentacion-ocho-contratos-mismo-dia"
        r_l = app._route_get_i18n(f"/{lang}/casos/{s_l}/imagen.png", {}, gzip_ok=False)
        comprobar(r_l[0] == 301 and r_l[1].get("Location") == f"/{lang}/casos/{s_l}/imagen.jpg",
                  f"/{lang}: 301 de imagen.png a /{lang}/.../imagen.jpg ({r_l[0]} {r_l[1].get('Location')})")
        r_l2 = app._route_get_i18n(f"/{lang}/casos/{s_l}/imagen.jpg", {}, gzip_ok=False)
        comprobar(r_l2[0] == 200 and r_l2[2][:2] == b"\xff\xd8", f"/{lang}: imagen.jpg con prefijo responde la foto")
    comprobar(get("/casos/../imagen.png")[0] == 404, "ruta rara: 404")
    # una página que no es de /casos sigue con la imagen genérica
    code, _h, portada = get("/metodologia")
    portada = portada.decode("utf-8") if isinstance(portada, bytes) else portada
    comprobar("/imagen.png" not in portada and "/imagen.jpg" not in portada and 'content="630"' in portada, "/metodologia con la imagen genérica")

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
