# encoding: utf-8
"""Primera página del informe gratis (31-12-2026, encargo de César): lo que una empresa puede usar ya, en UNA hoja.

    1. Tres licitaciones abiertas que encajan, con la fecha límite bien visible y lo que pide el anuncio
    2. Contratos de su sector y provincia que acaban en 3-6 meses (los que se volverán a licitar)
    3. Quién gana (solo sociedades) y cuánto se baja
    4. «¿Quieres esto cada día? Un mes gratis», con el enlace al aviso

Detrás van las páginas de siempre (informe_mercado.informe_pdf). Los vencimientos salen de vencimientos_place.jsonl.gz
(generar_vencimientos_place.py): la fecha de fin NO la publica PLACE, es inicio + duración, sin prórrogas, y así se
dice. Medido el 31-12-2026 con los que acabaron entre 07/2023 y 12/2025: entre un tercio y la mitad se volvió a licitar
entre 9 meses antes y 6 después de la fecha calculada (mismo organismo, CPV y título parecido). De lo que le falta a la empresa no se afirma nada: solo lo que pide el anuncio. Sin precios.
"""
import gzip
import json
import os
import re
from datetime import date, timedelta

try:
    from . import generar_vencimientos_place as GV
    from . import informe_mercado as IM
except ImportError:
    import generar_vencimientos_place as GV
    import informe_mercado as IM

VENCIMIENTOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vencimientos_place.jsonl.gz")
CAMPOS = ("provincia", "fin", "como", "organo", "titulo", "importe", "cpv", "meses", "prorroga", "url")
GUIA = "https://dinero-publico.com/guias/primera-licitacion"
LISTA = "https://dinero-publico.com/static/lista-antes-de-presentar.pdf"
DIAS_PREPARAR = 7        # las tres que se destacan dejan al menos una semana, si hay bastantes
MIN_VENCEN = 3           # con menos en 3-6 meses, la ventana se abre a 1-9 (y se dice)
# plataformas propias: sus contratos adjudicados no están en el fichero de PLACE que se lee
CCAA_PROPIA = {"barcelona", "girona", "lleida", "tarragona", "pais_vasco", "navarra", "a_coruna", "lugo", "ourense",
               "pontevedra", "la_rioja", "almeria", "cadiz", "cordoba", "granada", "huelva", "jaen", "malaga", "sevilla",
               "madrid"}


def leer_vencimientos(provincia, ruta=VENCIMIENTOS):
    """(cabecera, contratos de la provincia). Se lee línea a línea: nunca está entero en memoria."""
    if not os.path.exists(ruta):
        return {}, []
    marca, res = f'["{provincia}",', []
    with gzip.open(ruta, "rt", encoding="utf-8") as f:
        cab = json.loads(f.readline())
        for linea in f:
            if linea.startswith(marca):
                res.append(dict(zip(CAMPOS, json.loads(linea))))
    return cab, res


def vencen(contratos, sectores, hoy, a_medida=None):
    """(los del sector que acaban en la ventana, por fecha; (meses desde, meses hasta))."""
    del_sector = [x for x in contratos if IM.encaja(x, set(sectores), a_medida=a_medida)]
    for m1, m2 in ((3, 6), (1, 9)):
        a, b = GV.sumar_meses(hoy.isoformat(), m1), GV.sumar_meses(hoy.isoformat(), m2)
        en = sorted((x for x in del_sector if a <= x["fin"] <= b), key=lambda x: (x["fin"], -x["importe"]))
        if len(en) >= MIN_VENCEN:
            break
    return en, (m1, m2)


def tres_abiertas(abiertas, ahora, sectores=(), a_medida=None):
    """Las tres que se destacan, por fecha de cierre. Van antes las que dejan tiempo a preparar la oferta y, entre ellas,
    las que encajan también por el título: hay anuncios con el CPV de otro sector (una «captación de inversores» con CPV
    de informática)."""
    corte = (ahora + timedelta(days=DIAS_PREPARAR)).strftime("%Y-%m-%d")

    def por_titulo(x):
        if a_medida:
            return IM.a_medida_encaja(a_medida, "", x.get("titulo"))
        # «en aplicación del artículo 36» no es una aplicación informática
        return IM.sector_por_texto(re.sub(r"en aplicaci[oó]n del?\b", "", x.get("titulo") or "", flags=re.I)) in sectores
    orden = sorted(abiertas, key=lambda x: ((x.get("fin_plazo") or "") < corte, not por_titulo(x), x.get("fin_plazo") or ""))
    return sorted(orden[:3], key=lambda x: x.get("fin_plazo") or "")


def media_baja(contratos):
    v = [r["baja"] for r in contratos if r.get("baja") is not None and not r.get("repartido") and not r.get("varias")]
    return sum(v) / len(v) if len(v) >= IM.MIN_BAJAS else None


def que_pide(x):
    """Lo que el ANUNCIO dice que pide (nunca lo que le falta a la empresa), en una línea, y el apartado de la guía."""
    req = x.get("req") or {}
    t = []
    if req.get("clas"):
        t.append("clasificación " + "; ".join(IM.FLIC.clas_llano(c) for c in req["clas"][:2]))
    if req.get("umbral_eco"):
        t.append(f"facturar al menos {IM.eur(IM._f(req['umbral_eco']))} al año")
    if req.get("cert"):
        t.append("certificados " + ", ".join(sorted({IM.FLIC.cert_llano(c) for c in req["cert"]})))
    if (x.get("procedimiento") or "") == "9":
        t.append("estar en el ROLECE o en el registro autonómico")
    g = [k for k in x.get("gar") or [] if k[0] == "2" and k[1]]
    if g:
        t.append(f"garantía definitiva del {IM.num_dec(g[0][1])} %")
    return "; ".join(t)


def flujo(A, provincia, desde, hasta, ahora, titulo, aviso_url="", empresa="", n_vencen=6, n_ganan=5):
    """Lista de elementos de reportlab de la página."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.platypus import Paragraph, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape as E

    hay_arial = "Arial-Bold" in pdfmetrics.getRegisteredFontNames()
    fn, fb = ("Arial", "Arial-Bold") if hay_arial else ("Helvetica", "Helvetica-Bold")
    if hay_arial:
        pdfmetrics.registerFontFamily("Arial", normal="Arial", bold="Arial-Bold", italic="Arial-Italic",
                                      boldItalic="Arial-Bold")
    gris, claro, fondo = colors.Color(.35, .35, .35), colors.Color(.82, .82, .82), colors.Color(.94, .94, .94)
    ancho = A4[0] - 3.6 * cm

    def S(nombre, tam, neg=False, **k):
        return ParagraphStyle(nombre, fontName=fb if neg else fn, fontSize=tam, leading=k.pop("leading", tam * 1.25), **k)
    st = dict(marca=S("m", 8.5, True, textColor=gris), h0=S("h0", 18, True, spaceAfter=2),
              sub=S("s", 9, textColor=gris, spaceAfter=3), h1=S("h1", 11.5, True, spaceBefore=7, spaceAfter=3),
              td=S("td", 8.3), tdr=S("tdr", 8.3, alignment=TA_RIGHT), pc=S("pc", 7.5, textColor=gris, spaceBefore=2),
              th=S("th", 7.4, True), thr=S("thr", 7.4, True, alignment=TA_RIGHT),
              cierra=S("c", 7.4, alignment=TA_CENTER, textColor=colors.white),
              dia=S("d", 14, True, alignment=TA_CENTER, textColor=colors.white),
              cta=S("cta", 13, True), p=S("p", 9.3))
    P = lambda t, s="td": Paragraph(t, st[s])       # noqa: E731
    enl = lambda u, t: f'<link href="{E(u, {chr(34): "&quot;"})}"><u>{t}</u></link>'       # noqa: E731
    lugar = IM.nombre_provincia(provincia)

    def tabla(filas, anchos):
        t = Table(filas, colWidths=anchos)
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 2), ("LEFTPADDING", (0, 0), (-1, -1), 3),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 3), ("LINEBELOW", (0, 0), (-1, 0), 0.75, colors.black),
                               ("LINEBELOW", (0, 1), (-1, -1), 0.25, claro)]))
        return t

    h = [P("DINERO PÚBLICO · INFORME GRATIS", "marca"), P(E(titulo), "h0"),
         P((f"Preparado para {E(empresa)} · " if empresa else "") + f"{IM.fecha_larga(ahora)} · En esta página, lo que puedes "
           "usar ya; detrás, el detalle.", "sub")]

    # 1. tres licitaciones abiertas
    ab = A["abiertas"]
    tres = tres_abiertas(ab, ahora, A.get("sectores_p1") or (), A.get("a_medida_p1"))
    h.append(P("1. Licitaciones abiertas que encajan con tu sector" if len(tres) != 1
               else "1. Una licitación abierta que encaja con tu sector", "h1"))
    for x in tres:
        fin = x.get("fin_plazo") or ""
        dias = (date.fromisoformat(fin[:10]) - ahora.date()).days
        hora = "hora: en el anuncio" if x.get("plazo_sin_hora") or fin[11:16] in ("", "23:59") else f"a las {fin[11:16]}"
        izq = [P("CIERRA", "cierra"), P(IM.fecha_corta(fin), "dia"),
               P(f"{hora}<br/>{'queda' if dias == 1 else 'quedan'} {IM.plural(dias, 'día', 'días')}", "cierra")]
        imp = IM._f(x.get("presupuesto"))
        pide = que_pide(x)
        docs = [enl(x["url"].replace("&amp;", "&"), "anuncio")] if x.get("url") else []
        if (x.get("pliegos") or {}).get("pcap"):
            docs.append(enl(x["pliegos"]["pcap"], "pliego"))
        der = [P(f"<b>{E(IM.bonito(x.get('titulo'), 130))}</b>"),
               P(f"{E(IM.bonito(x.get('organo'), 80))} · <b>{IM.eur(imp) + ' sin IVA' if imp else 'sin importe publicado'}</b>"),
               P((f"Para esta el anuncio pide: {E(pide)}." if pide else
                  "El anuncio no concreta los requisitos: míralos en el pliego.") + (" · " + " · ".join(docs) if docs else ""))]
        t = Table([[izq, der]], colWidths=[3.6 * cm, ancho - 3.6 * cm])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), colors.Color(.12, .23, .54)), ("BOX", (0, 0), (-1, -1), 0.75, colors.black),
                               ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 4),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LEFTPADDING", (1, 0), (1, 0), 7)]))
        h += [t, Spacer(1, 4)]
    if not tres:
        h.append(P("Hoy no hay ninguna abierta de tu sector en la provincia. Con el aviso de abajo te llega la siguiente.", "p"))
    h.append(P((f"Hay {len(ab)} en total: están en las páginas siguientes. " if len(ab) > len(tres) else "")
               + f"¿Es tu primera vez? {enl(GUIA, 'Cómo presentarte a tu primera licitación')} · "
               f"{enl(LISTA, 'Lista «Antes de presentar tu oferta»')}", "td"))

    # 2. contratos que acaban
    v = A.get("vencen")
    if v is not None:
        lista, (m1, m2), cab = v["lista"], v["meses"], v["cabecera"]
        h.append(P(f"2. Contratos que acaban en {m1}-{m2} meses {E(IM.en_lugar(lugar))}", "h1"))
        if lista:
            filas = [[P("Acaba (aprox.)", "th"), P("Contrato y organismo", "th"), P("Importe total", "thr"), P("Prórroga", "th")]]
            # los de más importe, en orden de fecha
            for x in sorted(sorted(lista, key=lambda x: -x["importe"])[:n_vencen], key=lambda x: x["fin"]):
                filas.append([P(f"<b>{IM.fecha_corta(x['fin'])}</b>"),
                              P(f"{E(IM.bonito(x['titulo'], 95))}<br/><font color='#595959'>{E(IM.bonito(x['organo'], 54))}</font> · "
                                f"{enl(x['url'], 'ver')}"),
                              P(IM.eur(x["importe"]), "tdr"), P("Posible" if x["prorroga"] else "No consta")])
            h.append(tabla(filas, [2.4 * cm, ancho - 6.9 * cm, 2.6 * cm, 1.9 * cm]))
            h.append(P((f"Los {n_vencen} de más importe, de {IM.num(len(lista))}. " if len(lista) > n_vencen else "")
                       + "Servicios y suministros de 11 meses o más. <b>La fecha es una estimación</b>: la Plataforma no publica "
                       "cuándo acaba cada contrato, así que sumamos su duración a la fecha de inicio o de firma, sin prórrogas. "
                       "Si se prorroga, saldrá más tarde, y no todos se vuelven a licitar. Importe adjudicado sin IVA, todos sus años. "
                       f"Datos de la Plataforma hasta el {IM.fecha_corta(cab.get('datos', ''))}."
                       + (" Faltan los de la plataforma de contratación autonómica." if provincia in CCAA_PROPIA else ""), "pc"))
        elif v.get("obras"):
            h.append(P("Las obras se hacen una vez: no hay contratos que se vuelvan a licitar al acabar.", "p"))
        else:
            h.append(P("No hemos encontrado ninguno de tu sector con fecha de inicio y duración publicadas.", "p"))

    # 3. quién gana y cuánto se baja
    h.append(P(f"3. Quién gana en tu sector {E(IM.en_lugar(lugar))}", "h1"))
    filas = [[P("Empresa", "th"), P("Contratos", "thr"), P("Importe", "thr"), P("Parte del total", "thr")]]
    for a in A["ranking"][:n_ganan]:
        filas.append([P(E(IM.nombre_empresa(a["nombre"], 60))), P(IM.num(a["n"]), "tdr"),
                      P(IM.eur(a["importe"]) + (IM.MARCA_PRES if a.get("n_pres") else ""), "tdr"),
                      P(IM.pct(a["importe"], A["importe"]), "tdr")])
    if len(filas) > 1:
        h.append(tabla(filas, [ancho - 8.1 * cm, 2.0 * cm, 3.4 * cm, 2.7 * cm]))
    med, mdn = media_baja(A["contratos"]), A.get("baja_sector")
    if med is not None and mdn is not None:
        c = lambda z: IM.num_dec(round(z * 100, 1))         # noqa: E731
        baja = (f"<b>Baja media: {c(med)} %</b> por debajo del presupuesto. La mitad de los contratos bajó menos del {c(mdn)} %. "
                f"Sale de {IM.num(A['n_bajas'])} contratos con los dos importes publicados.")
    else:
        baja = "Baja media: no hay bastantes contratos con el presupuesto y el precio publicados para darla."
    h.append(Spacer(1, 3))
    h.append(P(baja, "p"))
    h.append(P(f"Contratos del {IM.fecha_corta(desde)} al {IM.fecha_corta(hasta)}. Solo sociedades; los de personas físicas, UTE y "
               "otras entidades cuentan en el total, sin nombre."
               + (f" {IM.NOTA_PRES}" if any(a.get("n_pres") for a in A["ranking"][:n_ganan]) else ""), "pc"))

    # 4. el aviso
    if aviso_url:
        t = Table([[[P("¿Quieres esto cada día? Un mes gratis", "cta"), Spacer(1, 2),
                     P("Un correo cada día que salga una licitación nueva de tu sector en tu provincia. Te das de baja con un clic.", "p")],
                    P(f"<b>{enl(aviso_url, 'Activar el aviso')}</b>", "cta")]], colWidths=[ancho - 4.9 * cm, 4.9 * cm])
        t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1.2, colors.black), ("BACKGROUND", (0, 0), (-1, -1), fondo),
                               ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 6),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 7), ("LEFTPADDING", (0, 0), (-1, -1), 9)]))
        h += [Spacer(1, 7), t]
    return h


def datos_vencen(provincia, sectores, hoy, a_medida=None, ruta=VENCIMIENTOS):
    """Lo que necesita el apartado 2, o None si no hay fichero o si ya no cubre la ventana (fichero viejo)."""
    cab, contratos = leer_vencimientos(provincia, ruta)
    if not cab or cab["hasta"] < GV.sumar_meses(hoy.isoformat(), 6):
        return None
    lista, meses = vencen(contratos, sectores, hoy, a_medida)
    return dict(lista=lista, meses=meses, cabecera=cab, obras=not lista and list(sectores) == ["Construcción y obra civil"])
