# encoding: utf-8
"""Imagen de cada pieza de /casos (30-11-2026): 1200x675 (16:9), la que usan el NewsArticle (Google Noticias), og:image
y twitter:image. Se dibuja en el servidor con Pillow y las fuentes de la web (Space Grotesk, en static/fuentes); nada
de fotos de terceros.

Blanco y negro más un solo color de la web (--blue, #22477e): el nombre del pueblo, la cifra principal en grande, una
nota corta bajo la cifra, el resumen en una línea (dos como mucho) y el nombre de Dinero Público en la franja de abajo.
Letra grande: en un móvil la imagen se ve a unos 350 px de ancho (un 30 %), así que nada baja de 34 px.

Los textos salen de _CASOS_IMAGEN en app.py, sacados de cada pieza; prueba_imagen_casos.py comprueba que cada cifra de
la imagen está tal cual en la pieza publicada."""
import io
import os

ANCHO, ALTO = 1200, 675
BLANCO = (0xFF, 0xFF, 0xFF)
NEGRO = (0x11, 0x11, 0x11)
GRIS = (0x44, 0x44, 0x44)
GRIS_CLARO = (0xC8, 0xC8, 0xC8)
AZUL = (0x22, 0x47, 0x7E)           # --blue de la web
DIR_FUENTES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "fuentes")
MARGEN = 72
PIE = 92                            # alto de la franja negra de abajo


def _fuente(peso, tam):
    from PIL import ImageFont
    nombre = "SpaceGrotesk-Bold.ttf" if peso == "bold" else "SpaceGrotesk-Medium.ttf"
    return ImageFont.truetype(os.path.join(DIR_FUENTES, nombre), tam)


def _ajustar(d, texto, peso, tam, minimo, ancho):
    """La fuente más grande (de tam hacia abajo, hasta minimo) con la que el texto cabe en una línea."""
    while tam > minimo and d.textlength(texto, font=_fuente(peso, tam)) > ancho:
        tam -= 2
    return _fuente(peso, tam)


def _partir(d, texto, fuente, ancho, max_lineas):
    lineas, actual = [], ""
    for p in texto.split():
        prueba = (actual + " " + p).strip()
        if d.textlength(prueba, font=fuente) <= ancho or not actual:
            actual = prueba
        else:
            lineas.append(actual)
            actual = p
    if actual:
        lineas.append(actual)
    if len(lineas) > max_lineas:
        lineas = lineas[:max_lineas]
        ultima = lineas[-1]
        while ultima and d.textlength(ultima + "…", font=fuente) > ancho:
            ultima = ultima.rsplit(" ", 1)[0] if " " in ultima else ultima[:-1]
        lineas[-1] = ultima + "…"
    return lineas


def lineas_resumen(linea):
    """Cómo queda partido el resumen en la imagen (para la prueba: que no se corte con «…»)."""
    from PIL import Image, ImageDraw
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    return _partir(d, linea, _fuente("medium", 40), ANCHO - 2 * MARGEN, 99)


CAPA = 0.65                        # capa negra sobre la foto (55-65 %): el texto blanco se lee en el móvil
AZUL_CLARO = (0x9C, 0xC0, 0xF0)     # la etiqueta «CASO» sobre la foto (el azul de la web no se lee sobre oscuro)


def preparar_foto(origen, destino):
    """Recorta una foto (JPEG de Commons) al encuadre 1200x675 por el centro y la guarda en destino (JPEG, calidad 82).
    Solo se usa al elegir la foto, no en cada visita."""
    from PIL import Image, ImageOps
    with Image.open(origen) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im = ImageOps.fit(im, (ANCHO, ALTO), method=Image.LANCZOS, centering=(0.5, 0.5))
        im.save(destino, format="JPEG", quality=82, optimize=True, progressive=True)


def dibujar(lugar, cifra, nota, linea, sitio="dinero-publico.com", foto=None, credito="", formato="PNG"):
    """PNG de 1200x675. lugar: el pueblo (o pueblos); cifra: la cifra principal tal cual sale en la pieza; nota: qué
    es esa cifra (una línea); linea: el resumen (una o dos líneas). foto: ruta de un JPEG ya recortado a 1200x675
    (casos_fotos/); con ella, la foto va de fondo bajo una capa negra del 65 %, el texto en blanco y el crédito
    («Foto: autor · licencia · Wikimedia Commons») en pequeño en la esquina de abajo a la derecha. Sin foto, el diseño
    en blanco y negro."""
    from PIL import Image, ImageDraw
    if foto:
        with Image.open(foto) as f:
            fondo = f.convert("RGB")
            if fondo.size != (ANCHO, ALTO):
                from PIL import ImageOps
                fondo = ImageOps.fit(fondo, (ANCHO, ALTO), method=Image.LANCZOS)
        img = Image.blend(fondo, Image.new("RGB", (ANCHO, ALTO), (0, 0, 0)), CAPA)
        c_texto, c_cifra, c_nota, c_etiqueta = BLANCO, BLANCO, (0xDD, 0xDD, 0xDD), AZUL_CLARO
    else:
        img = Image.new("RGB", (ANCHO, ALTO), BLANCO)
        c_texto, c_cifra, c_nota, c_etiqueta = NEGRO, AZUL, GRIS, AZUL
    d = ImageDraw.Draw(img)
    util = ANCHO - 2 * MARGEN
    d.rectangle((0, 0, ANCHO, 12), fill=AZUL)
    # etiqueta y pueblo
    d.text((MARGEN, 46), "CASO", font=_fuente("bold", 30), fill=c_etiqueta)
    fl = _ajustar(d, lugar, "bold", 64, 40, util)
    d.text((MARGEN, 92), lugar, font=fl, fill=c_texto)
    # la cifra, lo más grande de la imagen
    fc = _ajustar(d, cifra, "bold", 156, 80, util)
    y = 178 + (156 - fc.size) // 2
    d.text((MARGEN, y), cifra, font=fc, fill=c_cifra)
    fn = _ajustar(d, nota, "medium", 38, 30, util)
    d.text((MARGEN, 360), nota, font=fn, fill=c_nota)
    d.line((MARGEN, 424, MARGEN + 120, 424), fill=c_texto, width=4)
    # el resumen: una línea, dos como mucho
    fr = _fuente("medium", 40)
    y = 444
    for texto in _partir(d, linea, fr, util, 2):
        d.text((MARGEN, y), texto, font=fr, fill=c_texto)
        y += 52
    # crédito de la foto, en pequeño, encima de la franja de abajo a la derecha
    if foto and credito:
        fcr = _fuente("medium", 18)
        cr = _partir(d, credito, fcr, util, 1)[0]
        d.text((ANCHO - MARGEN - d.textlength(cr, font=fcr), ALTO - PIE - 30), cr, font=fcr, fill=(0xCC, 0xCC, 0xCC))
    # franja de abajo con el nombre de la web
    d.rectangle((0, ALTO - PIE, ANCHO, ALTO), fill=NEGRO)
    fm = _fuente("bold", 40)
    d.text((MARGEN, ALTO - PIE + 22), "Dinero Público", font=fm, fill=BLANCO)
    fs = _fuente("medium", 30)
    d.text((ANCHO - MARGEN - d.textlength(sitio, font=fs), ALTO - PIE + 30), sitio, font=fs, fill=GRIS_CLARO)
    out = io.BytesIO()
    if formato == "JPEG":                # con foto: JPEG (una foto en PNG pesa cinco veces más)
        img.save(out, format="JPEG", quality=85, optimize=True, progressive=True)
    else:
        img.save(out, format="PNG", optimize=True)
    return out.getvalue()
