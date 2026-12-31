# encoding: utf-8
"""Hace los dos PDF descargables de la guía de la primera licitación (31-12-2026, encargo de César):

    static/guia-primera-licitacion.pdf    el texto de guias/primera-licitacion.html (se edita AHÍ, no aquí)
    static/lista-antes-de-presentar.pdf   la lista «Antes de presentar tu oferta» (LISTA, aquí abajo)

Se ejecuta en el PC al cambiar los textos:  python backend/guias_pdf.py
"""
import html
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))
SITIO = "https://dinero-publico.com"
GUIA_HTML = os.path.join(BASE, "guias", "primera-licitacion.html")
GUIA_PDF = os.path.join(BASE, "static", "guia-primera-licitacion.pdf")
LISTA_PDF = os.path.join(BASE, "static", "lista-antes-de-presentar.pdf")

# (bloque, [(qué comprobar, de dónde sale)]). LCSP = Ley 9/2017; RG = Reglamento general (RD 1098/2001).
LISTA = (
    ("1. ¿Podemos presentarnos?", (
        ("El objeto del contrato encaja con el objeto social de la empresa.", "LCSP 140"),
        ("Solvencia económica: llegamos al importe que pide el pliego.", "LCSP 87"),
        ("Solvencia técnica: tenemos los trabajos, medios o títulos que pide, y cómo probarlos.", "LCSP 88 a 90"),
        ("Clasificación, si el pliego la exige (en obras de 500.000 € o más, siempre).", "LCSP 77"),
        ("Inscripción en el ROLECE o registro autonómico, si es abierto simplificado.", "LCSP 159.4"),
        ("Certificados (ISO, ENS…) y habilitaciones que pide el pliego: en vigor.", "Pliego"),
        ("Al corriente con Hacienda y la Seguridad Social, y sin prohibición de contratar.", "LCSP 71"),
        ("Hemos hecho números: con nuestro precio cubrimos costes, convenio y personal a subrogar.", "Pliego"),
    )),
    ("2. Sobre administrativo", (
        ("DEUC o declaración responsable: en el modelo del pliego, completa y firmada.", "LCSP 140 y 141"),
        ("Firma quien tiene poder para hacerlo.", "LCSP 140"),
        ("UTE: una declaración por empresa y el compromiso de constituirla, con los porcentajes.", "LCSP 69 y 140"),
        ("Medios de otra empresa: su declaración también.", "LCSP 75 y 140"),
        ("Garantía provisional, solo si el pliego la pide.", "LCSP 106"),
        ("No aparece el precio ni ningún dato que se puntúe.", "LCSP 139.2"),
    )),
    ("3. Sobre técnico (si hay juicio de valor)", (
        ("La memoria sigue el orden de los criterios del pliego.", "Pliego"),
        ("Respeta páginas, letra y formato, si el pliego los fija.", "Pliego"),
        ("Cumple todo lo que exige el pliego técnico.", "LCSP 139.1"),
        ("No aparece el precio ni nada que se puntúe con fórmula.", "LCSP 139.2 y 157"),
        ("Lo confidencial está señalado.", "LCSP 133"),
    )),
    ("4. Sobre económico", (
        ("El modelo es el del pliego, sin cambiarlo.", "RG 84"),
        ("El precio no pasa del presupuesto base (ni los precios unitarios, si los hay).", "RG 84"),
        ("El IVA va aparte.", "LCSP 139.4"),
        ("Las cifras y las letras coinciden, y las sumas cuadran.", "RG 84"),
        ("Lotes: hay oferta para cada lote al que vamos, sin pasar del máximo permitido.", "Pliego"),
        ("Comprobado si la baja se consideraría anormal. Si lo es, la justificación está lista.", "LCSP 149"),
        ("Las mejoras y los plazos ofrecidos se pueden cumplir.", "Pliego"),
    )),
    ("5. Firma y envío", (
        ("Cada archivo está en su sobre.", "LCSP 157"),
        ("Todo está firmado con un certificado en vigor.", "Pliego"),
        ("Los archivos se abren y pesan menos del límite de la plataforma.", "Plataforma"),
        ("Es la única oferta de la empresa: no va además en otra UTE.", "LCSP 139.3"),
        ("Enviada con margen antes del día y la hora de cierre.", "Anuncio"),
        ("Justificante de presentación guardado.", "Plataforma"),
        ("Si solo se envió la huella: la oferta completa sale antes de 24 horas.", "LCSP DA 16.ª"),
    )),
    ("6. Después de enviar", (
        ("Alguien mira las notificaciones a diario (3 días para corregir un defecto).", "LCSP 141.2"),
        ("Preparados los papeles por si ganamos: escrituras, poderes, solvencia, Hacienda y Seguridad Social "
         "(10 días hábiles).", "LCSP 150.2"),
        ("El banco o la aseguradora puede dar a tiempo el aval de la garantía definitiva.", "LCSP 107"),
    )),
)


def _fuentes():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    d = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    if all(os.path.exists(os.path.join(d, f)) for f in ("arial.ttf", "arialbd.ttf")):
        pdfmetrics.registerFont(TTFont("Arial", os.path.join(d, "arial.ttf")))
        pdfmetrics.registerFont(TTFont("Arial-Bold", os.path.join(d, "arialbd.ttf")))
        pdfmetrics.registerFontFamily("Arial", normal="Arial", bold="Arial-Bold", italic="Arial", boldItalic="Arial-Bold")
        return "Arial", "Arial-Bold"
    return "Helvetica", "Helvetica-Bold"


def _pie(texto, fuente):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import cm

    def pie(c, doc):
        c.saveState()
        c.setFont(fuente, 7.5)
        c.setFillColor(colors.Color(.35, .35, .35))
        c.drawString(1.8 * cm, 1.0 * cm, texto)
        c.drawRightString(A4[0] - 1.8 * cm, 1.0 * cm, f"Página {doc.page}")
        c.restoreState()
    return pie


def _enlace(m):
    """Enlaces de la web en el PDF: los internos, con el dominio; los de una sección (#...), solo el texto."""
    url, texto = html.unescape(m.group(1)), m.group(2)
    if url.startswith("#"):
        return texto
    url = SITIO + url if url.startswith("/") else url
    return f'<link href="{html.escape(url, quote=True)}" color="#1d4ed8"><u>{texto}</u></link>'


def guia_pdf(salida=GUIA_PDF):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate
    fn, fb = _fuentes()
    gris = colors.Color(.35, .35, .35)
    st = {"h1": ParagraphStyle("h1", fontName=fb, fontSize=19, leading=23, spaceAfter=6),
          "h2": ParagraphStyle("h2", fontName=fb, fontSize=12, leading=15, spaceBefore=9, spaceAfter=3),
          "p": ParagraphStyle("p", fontName=fn, fontSize=9.6, leading=13, spaceAfter=4),
          "li": ParagraphStyle("li", fontName=fn, fontSize=9.6, leading=12.8, leftIndent=12, bulletIndent=2, spaceAfter=2),
          "f": ParagraphStyle("f", fontName=fn, fontSize=7.6, leading=10, textColor=gris, spaceAfter=2)}
    with open(GUIA_HTML, encoding="utf-8") as f:
        t = re.sub(r"<!--.*?-->", "", f.read(), flags=re.S)
    # el enlace al propio PDF no va dentro del PDF
    t = re.sub(r'<p><a href="/static/guia-primera-licitacion\.pdf">.*?</p>',
               '<p>Con esta guía va la lista <a href="/static/lista-antes-de-presentar.pdf">«Antes de presentar tu oferta»</a>.</p>',
               t, flags=re.S)
    h, grupo = [], []
    for m in re.finditer(r"<(h1|h2|p|li)\b([^>]*)>(.*?)</\1>", t, re.S):
        et, attr, x = m.groups()
        x = re.sub(r'<a href="([^"]+)"[^>]*>(.*?)</a>', _enlace, " ".join(x.split()), flags=re.S)
        clase = "f" if "guia-fuente" in attr or "guia-aviso" in attr else et
        parr = Paragraph(x, st[clase], bulletText="•" if et == "li" else None)
        if et == "h2" and grupo:
            h.append(KeepTogether(grupo))
            grupo = []
        grupo.append(parr)
    h.append(KeepTogether(grupo))
    SimpleDocTemplate(salida, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.5 * cm,
                      bottomMargin=1.6 * cm, title="Cómo presentarte a tu primera licitación", author="Dinero Público",
                      invariant=1).build(h, *[_pie("Dinero Público · dinero-publico.com/guias/primera-licitacion", fn)] * 2)


def lista_pdf(salida=LISTA_PDF):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    fn, fb = _fuentes()
    gris, claro = colors.Color(.35, .35, .35), colors.Color(.82, .82, .82)
    td = ParagraphStyle("td", fontName=fn, fontSize=8.8, leading=11)
    tb = ParagraphStyle("tb", fontName=fb, fontSize=9.6, leading=12)
    th = ParagraphStyle("th", fontName=fn, fontSize=7.4, leading=9, textColor=gris)
    ancho = A4[0] - 3.2 * cm

    class Casilla(Flowable):
        def __init__(self):
            super().__init__()
            self.width = self.height = 9

        def draw(self):
            self.canv.setLineWidth(0.8)
            self.canv.rect(0, 0, 9, 9)

    h = [Paragraph("Antes de presentar tu oferta", ParagraphStyle("h", fontName=fb, fontSize=18, leading=22, spaceAfter=3)),
         Paragraph("Una hoja por licitación (y por lote, si cambian los requisitos). Marca cada línea con el pliego delante: si "
                   "la lista y el pliego no dicen lo mismo, vale el pliego. «N. A.» = no se aplica.",
                   ParagraphStyle("s", fontName=fn, fontSize=9, leading=12, textColor=gris, spaceAfter=6))]
    datos = [[Paragraph(x, th) for x in ("Empresa", "Licitación y lote", "Expediente")],
             [Paragraph(x, th) for x in ("Organismo", "Cierra: día y hora", "Revisado por y fecha")]]
    t = Table(datos, colWidths=[ancho / 3] * 3, rowHeights=[1.05 * cm] * 2)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, gris), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("TOPPADDING", (0, 0), (-1, -1), 2), ("LEFTPADDING", (0, 0), (-1, -1), 4)]))
    h += [t, Spacer(1, 6)]
    cols = [0.75 * cm, 0.75 * cm, 0.85 * cm, ancho - 7.75 * cm, 2.5 * cm, 2.9 * cm]
    for titulo, lineas in LISTA:
        filas = [[Paragraph(x, th) for x in ("Sí", "No", "N. A.")]
                 + [Paragraph(titulo, tb), Paragraph("De dónde sale", th), Paragraph("Página del pliego / nota", th)]]
        for q, base in lineas:
            filas.append([Casilla(), Casilla(), Casilla(), Paragraph(q, td), Paragraph(base, th), ""])
        t = Table(filas, colWidths=cols, repeatRows=1, splitByRow=0)
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 2.6),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6), ("LEFTPADDING", (0, 0), (-1, -1), 3),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 3), ("LINEBELOW", (0, 0), (-1, 0), 0.9, colors.black),
                               ("LINEBELOW", (0, 1), (-1, -1), 0.3, claro)]))
        h += [t, Spacer(1, 7)]
    t = Table([[Paragraph("<b>Resultado</b>", td), Casilla(), Paragraph("Se puede enviar", td), Casilla(),
                Paragraph("Falta algo (qué, quién y para cuándo):", td)]],
              colWidths=[2.2 * cm, 0.6 * cm, 3.4 * cm, 0.6 * cm, ancho - 6.8 * cm], rowHeights=[1.5 * cm])
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.9, colors.black), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("TOPPADDING", (0, 0), (-1, -1), 5)]))
    h += [t, Spacer(1, 5),
          Paragraph("LCSP: Ley 9/2017 de Contratos del Sector Público. RG: Reglamento general, RD 1098/2001. Consultados en el BOE "
                    "el 31-12-2026. Esta lista ayuda a no olvidar nada; no es asesoramiento jurídico ni garantiza que la "
                    "oferta se admita.", th)]
    SimpleDocTemplate(salida, pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.3 * cm,
                      bottomMargin=1.5 * cm, title="Antes de presentar tu oferta", author="Dinero Público",
                      invariant=1).build(h, *[_pie("Dinero Público · dinero-publico.com/guias/primera-licitacion", fn)] * 2)


if __name__ == "__main__":
    guia_pdf()
    lista_pdf()
    for r in (GUIA_PDF, LISTA_PDF):
        print(r, os.path.getsize(r))
