# encoding: utf-8
"""
Informe de mercado público en PDF (3-5 páginas, blanco y negro) para enseñar y vender: encargo del titular del 04-11-2026.

Dos modos:
  - EMPRESA: por NIF de una persona jurídica (nunca personas físicas ni autónomos). Sector(es) = los de sus contratos.
  - SECTOR + PROVINCIA: uno de los sectores de SECTORES (los mismos 21 de la lista de clientes) en una provincia.

Contenido: resumen con cifras, licitaciones abiertas que encajan (de los ZIP mensuales de PLACE), contratos ganados
por la empresa (modo empresa), principales adjudicatarias del sector (solo sociedades; las personas físicas y
autónomos se suman en una línea sin identificar), organismos que más contratan, cuándo se contrata (trimestres y
tamaños), subvenciones abiertas para pymes y autónomos (02-12-2026) y nota de método.

Subvenciones abiertas (02-12-2026): se leen de la página PÚBLICA /convocatorias de dinero-publico.com (pestaña
Subvenciones, la provincia, «Pymes y autónomos» y la división CPV del sector), que es lo único que sale a la red: una
petición GET por página, sin ningún dato de nadie en la dirección. Con --sin-subvenciones no se pide nada.

HERRAMIENTA LOCAL: lee una copia de cache.db en modo solo lectura y ZIP de PLACE ya descargados. No arranca la web, no
escribe en ninguna base, no sale a la red. Producción no tiene reportlab (no está en requirements.txt) y no lo necesita.
Nunca usa el campo «directivo» de los contratos (nombres de administradores).

Uso:
  python backend/informe_mercado.py --db COPIA.db --zip place_202610.zip --zip place_202611.zip \
         (--nif B30000000 | --sector "Limpieza" [--provincia murcia]) --salida informe.pdf [--titulo "..."]
  python backend/informe_mercado.py --db COPIA.db --zip ... --cpv 45 --provincia murcia --salida obras.pdf
  python backend/informe_mercado.py --sectores        (lista los sectores)
"""
import argparse
import collections
import json
import os
import re
import sqlite3
import sys
import unicodedata
import urllib.parse
import urllib.request
import zipfile
from datetime import date, datetime, timedelta
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import filtro_licitaciones as FLIC  # noqa: E402
import licitaciones_place as LIC  # noqa: E402
import reglas_importes as RIMP  # noqa: E402

MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre")
NOMBRE_PROVINCIA = {"murcia": "Región de Murcia"}       # el resto: el nombre de la clave con mayúscula
LETRAS_SOCIEDAD = set("ABCDFJNW")
LETRAS_ENTIDAD = set("UG")      # UTE y entidades sin forma de sociedad: se suman aparte, sin nombre (20-12-2026)
FORMA_JURIDICA = re.compile(r"\b(S\.?\s?L\.?\s?U?\.?|S\.?\s?A\.?\s?U?\.?|S\.?\s?COOP|SOCIEDAD (LIMITADA|ANONIMA|COOPERATIVA)|"
                            r"S\.?\s?L\.?\s?L\.?|S\.?\s?L\.?\s?P\.?|COOPERATIVA|SDAD\.? COOP)\b")

# (nombre, división CPV de referencia, prefijos CPV, palabras del objeto). Un contrato con CPV va al sector del prefijo
# más largo que encaje; sin CPV (los formales de la base no lo guardan), por las palabras del objeto.
SECTORES = [
    # 909 (06-12-2026, antes 9091 y 9092): el 90900000 «servicios de limpieza e higienización» a secas también es
    # limpieza, y con 9091/9092 se iba a «Medio ambiente y residuos» (prefijo 90)
    ("Limpieza", "90", ("909",), r"LIMPIEZA|LIMPIAR|DESINFECC|DESRATIZ|FUMIGA"),
    ("Medio ambiente y residuos", "90", ("905", "90"), r"RESIDUO|BASURA|RECOGIDA DE|VERTED|ECOPARQUE|CONTENEDOR"),
    ("Jardinería y zonas verdes", "77", ("77",), r"JARDIN|PODA|ARBOLADO|ZONAS VERDES|DESBROCE"),
    ("Eventos, cultura y espectáculos", "92", ("7995", "92"),
     r"ACTUACION|ESPECTACULO|CONCIERTO|ORQUESTA|FIESTA|FERIA|FESTIVAL|CARNAVAL|SEMANA SANTA|NAVIDAD|ESCENARIO|SONIDO|"
     r"ILUMINACION ORNAMENTAL|TEATRO|CABALGATA|PIROTECN|FUEGOS|EVENTO|GALA|DISCO MOVIL|CARPA"),
    ("Informática y telecomunicaciones", "72", ("72", "48", "302", "32", "64"),
     r"INFORMATIC|SOFTWARE|LICENCIA|ORDENADOR|SERVIDOR|PLATAFORMA|APLICACION|WEB|TELEFON|FIBRA|INTERNET|CIBERSEG|"
     r"IMPRESORA|TOTEM|DIGITAL|PORTATIL|VIDEOVIGILANCIA|HOSTING|CERTIFICADO ELECTRONICO"),
    ("Publicidad, comunicación e imprenta", "79", ("7934", "7982", "22"),
     r"PUBLICIDAD|PUBLICITAR|CARTEL|IMPRESION|IMPRENTA|FOLLETO|REVISTA|COMUNICACION|DISENO GRAFICO|RADIO|TELEVISION|"
     r"CUNA|LONA|ROTULO|VINILO"),
    ("Seguridad y vigilancia", "79", ("7971", "35"),
     r"VIGILANCIA|SEGURIDAD PRIVADA|ALARMA|CONTROL DE ACCESO|EXTINTOR|CONTRA INCENDIO"),
    ("Mantenimiento e instalaciones", "50", ("50", "51", "31", "42"),
     r"MANTENIMIENTO|REPARACION|INSTALACION|ALUMBRADO|ELECTRIC|CLIMATIZ|FONTANER|ASCENSOR|CALDERA|AIRE ACONDICIONADO|"
     r"SEMAFOR|FOTOVOLTAIC|CERRAJER|PINTURA"),
    ("Construcción y obra civil", "45", ("45", "44"),
     r"OBRA|PAVIMENT|ASFALT|URBANIZ|REHABILIT|CONSTRUC|REFORMA|ACERA|SANEAMIENTO|ABASTECIMIENTO|CAMINO|CARRETERA|"
     r"ALCANTARILLAD|DEMOLIC|HORMIG|ALBANIL|CUBIERTA"),     # ALCANTARILLAD: «Alcantarilla» es un municipio
    ("Ingeniería y arquitectura", "71", ("71",),
     r"REDACCION DE PROYECTO|PROYECTO TECNICO|DIRECCION DE OBRA|DIRECCION FACULTATIVA|COORDINACION DE SEGURIDAD|"
     r"ARQUITECT|INGENIERI|TOPOGRAF|ESTUDIO GEOTECNICO|AUDITORIA ENERGETICA"),
    ("Formación, educación y servicios sociales", "80", ("80", "85"),
     r"FORMACION|CURSO|TALLER|ESCUELA|EDUCAT|MONITOR|AYUDA A DOMICILIO|DEPENDENCIA|MAYORES|INFANCIA|CONCILIACION|"
     r"LUDOTECA|SOCIAL|PSICOLOG|IGUALDAD|JUVENTUD|CAMPAMENTO"),
    ("Transporte", "60", ("60", "63"), r"TRANSPORTE|AUTOBUS|AUTOCAR|VIAJE|EXCURSION|TRASLADO|GRUA"),
    ("Vehículos y maquinaria", "34", ("34", "43", "16"),
     r"VEHICULO|CAMION|FURGONETA|TURISMO|MAQUINARIA|BARREDORA|NEUMATICO|RENTING"),
    ("Alimentación y restauración", "55", ("55", "15", "03"),
     r"COMIDA|CATERING|ALIMENT|COMEDOR|MENU|ALMUERZO|CENA|BEBIDA|AGUA EMBOTELLADA|RESTAURA|DESAYUNO|VINO DE HONOR"),
    ("Energía y combustibles", "09", ("09", "65"),
     r"COMBUSTIBLE|GASOLEO|GASOIL|CARBURANTE|SUMINISTRO ELECTRICO|ENERGIA ELECTRICA|GAS NATURAL"),
    ("Sanidad y material sanitario", "33", ("33", "851"),     # 851: servicios sanitarios (ambulancias...)
     r"SANITARI|MEDIC|FARMAC|DESFIBRIL|AMBULANCIA|PREVENCION DE RIESGOS|VIGILANCIA DE LA SALUD"),
    ("Deporte y ocio", "37", ("37",), r"DEPORT|PISCINA|GIMNAS|SOCORRIST|CAMPO DE FUTBOL|CESPED ARTIFICIAL|COMPETICION"),
    ("Mobiliario y equipamiento", "39", ("39",), r"MOBILIARIO|MUEBLE|SILLA|MESA|JUEGOS INFANTILES|PAPELERA|BANCO"),
    ("Vestuario y material diverso", "18", ("18", "19", "24"),
     r"VESTUARIO|UNIFORME|ROPA|CALZADO|MATERIAL DE OFICINA|PAPEL|TROFEO|MEDALLA|MATERIAL FUNGIBLE|FERRETER|"
     r"PRODUCTOS QUIMICOS|SENALIZACION"),
    ("Consultoría y servicios a empresas", "79", ("79", "73", "66"),
     r"ASESORAMIENTO|CONSULTORIA|ASISTENCIA TECNICA|SEGURO|POLIZA|GESTION|AUDITORIA|ESTUDIO|PLAN|TRADUCC|NOTIFICAC|"
     r"TURISMO|TURISTIC"),
]
NOMBRES_SECTOR = [s[0] for s in SECTORES]
_POR_CPV = sorted(((p, s[0]) for s in SECTORES for p in s[2]), key=lambda x: -len(x[0]))
_POR_PALABRAS = [(s[0], re.compile(s[3])) for s in SECTORES]


# ───────────────────────────── utilidades ─────────────────────────────

def norm(t):
    t = unicodedata.normalize("NFKD", (t or "").upper())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    t = re.sub(r"[^A-Z0-9 ]", " ", t)
    t = re.sub(r"\b(SOCIEDAD LIMITADA|SOCIEDAD ANONIMA|S L U|S L|SLU|SL|S A U|S A|SAU|SA|S COOP|COOP|LIMITADA|ANONIMA|"
               r"UNIPERSONAL)\b", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def nif_ok(n):
    n = (n or "").strip().upper().replace("-", "").replace(" ", "").replace(".", "")
    if n.startswith("ES") and len(n) == 11:
        n = n[2:]
    return n if re.fullmatch(r"[A-Z0-9]{9}", n) else ""


def es_sociedad(nif, nombre):
    """Persona jurídica por la letra del NIF; sin NIF, solo si el nombre lleva la forma jurídica."""
    if nif:
        return nif[0] in LETRAS_SOCIEDAD
    return bool(FORMA_JURIDICA.search((nombre or "").upper()))


def sector_por_cpv(cpv):
    cpv = re.sub(r"\D", "", cpv or "")
    for pref, s in _POR_CPV:
        if cpv.startswith(pref):
            return s
    return ""


# 20-12-2026: los contratos de Cataluña (Plataforma de Serveis de Contractació Pública, PSCP) llegan casi todos sin CPV
# y con el objeto en catalán, y _POR_PALABRAS solo entiende el castellano: en la provincia de Tarragona, 899 contratos de
# obras (114 M€ en 2 años) se quedaban en «Otros» («obres», «urbanització», «voreres», «clavegueram»...). Segunda pasada,
# SOLO cuando el castellano no da ningún sector: (sector, palabras en catalán, exclusiones). No quita nada a otro sector.
# Medido con la copia de producción del 20-12 sobre las cuatro provincias catalanas (ver el PR).
_CATALAN_NO_COMUN = (r"DIRECCIO (D |DE )?(LES )?OBR|DIRECCIO FACULTATIVA|DIRECCIO D EXECUCIO|REDACCIO|"
                     r"COORDINACIO (DE |EN )?(LA )?SEGURETAT|ASSISTENCIA TECNICA|HONORAR|PROJECTE BASIC|ESTUDI|"
                     r"OBRA (TEATRAL|DE TEATRE|MUSICAL|D ART)|OBRES D ART|\bLLUM\b|OBRES I SERVEIS|MAGATZEM|"
                     r"\bFIRA\b|TALLER|INFLABLE|CONCERT|ESPECTACLE|TEATRE|LLIBRE|INFORME|MEMORIA VALORADA|"
                     r"TOPOGRAF|GEOTECNI|LLICENCI|PUBLICITAT|ANUNCI|\bSEGUR\b|ASSEGURAN|BRIGADA|VESTUARI|ALLOTJAMENT|"
                     r"HOTEL|RETOL|PANELLS|PLAFO|SENYALITZACIO|VALORACIO|TAXACIO|ANALITIQU|ASSAIG|BRUIXES|"
                     r"CONCESSIO|SERVEI PUBLIC|GESTIO DEL SERVEI|COORDINACIO|\bDF\b|SUPERVISIO|SEGUIMENT|ASSESSORAMENT|"
                     r"CONTROL DE (QUALITAT|CALIDAD)|COL ?LECCIO|MUSEU|LITERARI|EXEMPLARS|MAQUETACIO|DISSENY|"
                     r"CAMISET|ANIMACI|BATUCADA|VISITA|\bCURSA\b|SENDER|HOMOLOGACI|LLUMINARI|LUMINARIA")
_POR_PALABRAS_CA = [(s, re.compile(r"\b(?:" + si + ")"), re.compile(_CATALAN_NO_COMUN + ("|" + no if no else "")))
                    for s, si, no in (
    ("Construcción y obra civil",
     r"OBRES|OBRA D|OBRA DE|PAVIMENTACIO|URBANITZ|REHABILITACIO|CONSTRUCCIO|REFORMA|VORER|SANEJAMENT|ABASTAMENT|"
     r"CAMI |CAMINS|CARRETERA|CLAVEGUER|ENDERROC|FORMIGO|COBERTA|IMPERMEABILITZ|ARRANJAMENT|ESCULLERA|"
     r"ASFALTAT|MUR DE CONTENCIO",
     r"MANTENIMENT|NETEJA|DESRATITZ|DESINSECT|DESBROSS|ALARMA|PISTA COBERTA|AMPLIACIO (DE )?(LA )?DESPESA|"
     r"MATERIAL (D )?OBRES|SERVEI (D )?ABASTAMENT|SUBMINISTRAMENT (D )?AIGUA|AIGUA FONT|GARRAF"),
)]


def sector_por_texto(texto):
    t = norm(texto)
    for s, rx in _POR_PALABRAS:
        if rx.search(t):
            return s
    t = " " + t + " "
    for s, si, no in _POR_PALABRAS_CA:
        if si.search(t) and not no.search(t):
            return s
    return ""


def eur(x, dec=0):
    s = f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s + " €"


def num(x):
    return f"{x:,}".replace(",", ".")


def pct(a, b):
    return f"{(100 * a / b if b else 0):.0f} %"


def fecha_larga(d):
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def fecha_corta(iso):
    try:
        d = datetime.strptime(iso[:10], "%Y-%m-%d")
        return f"{d:%d/%m/%Y}"
    except ValueError:
        return iso


_RX_ORGANO = re.compile(r"^(junta de gobierno( local)?|pleno|alcald[ií]a(-presidencia)?|presidencia|concejal[ií]a[^,]*?|"
                        r"mesa de contrataci[oó]n|[oó]rgano de contrataci[oó]n|junta de contrataci[oó]n)\s+"
                        r"(del?|de la)\s+(?=ayuntamiento|excmo|ilmo)", re.I)


def organismo_corto(o):
    """"Junta de Gobierno Local del Ayuntamiento de Lorca (Murcia)" -> "Ayuntamiento de Lorca": agrupa los órganos de
    un mismo ayuntamiento (pleno, junta, alcaldía) en uno."""
    o = re.sub(r"\s+", " ", (o or "").strip())
    o2 = _RX_ORGANO.sub("", o)
    o2 = re.sub(r"^(Excmo\.?|Ilmo\.?)\s+", "", o2, flags=re.I)
    o2 = re.sub(r"\s*\((Murcia|Región de Murcia)\)$", "", o2, flags=re.I)
    o2 = ALIAS_ORGANISMO.get(o2.lower().rstrip(". "), o2)
    return o2[:1].upper() + o2[1:] if o2 else o


SIN_ADJUDICATARIO = {"", "NO LOCALIZADA", "NO LOCALIZADO", "DESIERTO", "DESIERTA", "SIN ADJUDICATARIO"}
# TenderResultCode de PLACE sin contrato (los mismos que _RESULTADO_SIN_ADJUDICATARIO de app.py): 3 desierto,
# 4 desistimiento, 5 renuncia, 6 desierto provisional, 7 desierto definitivo
# Los importes son el total del contrato (todos sus años); los formales de la base no traen la duración
# para pasarlo a importe anual (06-12-2026).
NOTA_ANIOS = "Importes: total de cada contrato, todos sus años (no importe anual)."
# 06-12-2026: contratos adjudicados cuyo importe es el presupuesto de licitación (la fuente no publica lo adjudicado)
MARCA_PRES = "*"
NOTA_PRES = (f"{MARCA_PRES} Incluye contratos cuyo importe es el presupuesto de licitación: la fuente no publica lo "
             f"adjudicado.")


def es_presupuesto(r):
    """Contrato adjudicado cuyo importe es el presupuesto de licitación, no el adjudicado."""
    return r.get("importe_tipo") == "presupuesto" and not r.get("fallida") and r.get("importe", 0) > 0
# ── Baja de adjudicación y fondos europeos (21-12-2026, informe para empresas) ──
# Baja = cuánto por debajo del presupuesto de licitación se adjudicó: 1 - adjudicado / presupuesto, los dos sin IVA.
# Solo contratos formales de PLACE de una sola adjudicataria y sin lotes: con lotes o varias adjudicatarias, el
# presupuesto es el de toda la licitación y lo adjudicado el de una parte, y saldría una «baja» falsa. Fuera de 0-70 %
# casi siempre es un error de la fuente (un importe con IVA y otro sin, o anual contra total): no se usa.
BAJA_MAX = 0.70
MIN_BAJAS = 3            # menos contratos con baja en un organismo: no se da su mediana
PRTR_DESDE = "2020-02-01"     # = app.py: el Plan de Recuperación solo admite medidas desde el 1-2-2020
NOMBRE_FONDO = {"PRTR": "Plan de Recuperación (MRR)", "FEDER": "FEDER", "FSE+": "FSE+", "FEADER": "FEADER",
                "FEMP": "FEMP", "REU": "REACT-UE", "OFE": "Otros fondos europeos", "EU": "Fondos UE sin detallar"}


def baja_de(x):
    """Baja (0-0,70) de un contrato formal tal como está en la ficha, o None si no se puede calcular con garantías."""
    if x.get("fuente") != "PLACE" or x.get("lotes") or "#adj-" in (x.get("url") or ""):
        return None
    pres, adj = _f(x.get("presupuesto_sin_iva_num")), _f(x.get("adjudicado_sin_iva_num"))
    if not (pres and adj):
        if (x.get("importe_tipo") or "") != "adjudicado":
            return None
        pres, adj = _f(x.get("presupuesto_num")), _f(x.get("importe_num"))
    if pres <= 0 or adj <= 0:
        return None
    b = 1 - adj / pres
    return round(b, 4) if 0 <= b <= BAJA_MAX else None


def fondos_de(x):
    """Fondos europeos de un contrato, como los cuenta /fondos-ue: el Plan de Recuperación antes de PRTR_DESDE queda
    como «Fondos UE» y el genérico solo sale si no hay otro."""
    cods = [c for c in (x.get("fondos_ue") or []) if c in NOMBRE_FONDO]
    if "PRTR" in cods and (x.get("fecha") or "9999")[:10] < PRTR_DESDE:
        cods = [c for c in cods if c != "PRTR"] or ["EU"]
    concretos = [c for c in cods if c != "EU"]
    return concretos or (["EU"] if "EU" in cods else [])


def mediana(v):
    v = sorted(v)
    if not v:
        return None
    m = len(v) // 2
    return v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2


RESULTADO_SIN_CONTRATO = {"3", "4", "5", "6", "7"}
MOTIVO_SIN_CONTRATO = {"3": "desierta", "6": "desierta", "7": "desierta", "4": "desistida", "5": "renuncia"}
# nombres largos que se repiten mucho en la Región de Murcia
ALIAS_ORGANISMO = {
    "gerencia de la empresa municipal de aguas y saneamiento de murcia s.a.": "Aguas de Murcia (EMUASA)",
    "intendente de cartagena": "Intendencia de Cartagena (Defensa)",
    "jefatura de la sección económico-administrativa 41 - base aérea de san javier":
        "Base Aérea de San Javier (Defensa)",
    "agencia de desarrollo local y empleo del ayuntamiento de cartagena": "ADLE (Ayuntamiento de Cartagena)",
    "dirección gerente de aguas de lorca, s.a": "Aguas de Lorca",
    "sociedadmercantil servicios comunitarios de molina, s.a": "Servicios Comunitarios de Molina (SERCOMOSA)",
}
# Consejerías que han cambiado de nombre (06-12-2026): PLACE guarda cada contrato con el nombre que tenía el órgano al
# publicarlo y la misma consejería salía dos veces. Se agrupan con el nombre actual (el que trae el ZIP de PLACE de
# noviembre de 2026). Solo cambios de nombre de la misma consejería, no reparto de competencias entre dos.
_CARM = " de la Región de Murcia"
CONSEJERIAS_RENOMBRADAS = {
    "Consejería de Economía, Hacienda, Fondos Europeos y Transformación Digital":
        "Consejería de Economía, Hacienda, Portavocía, Fondos Europeos y Transformación Digital",
    "Consejería de Fomento e Infraestructuras": "Consejería de Infraestructuras y Desarrollo Territorial",
    "Consejería de Turismo, Cultura, Juventud y Deportes": "Consejería de Turismo, Cultura y Deportes",
    "Consejería de Medio Ambiente, Universidades, Investigación y Mar Menor":
        "Consejería de Medio Ambiente, Industria, Universidades, Investigación y Mar Menor",
}
ALIAS_ORGANISMO.update({(v + _CARM).lower(): n + _CARM for v, n in CONSEJERIAS_RENOMBRADAS.items()})
ALIAS_ORGANISMO = {k.rstrip(". "): v for k, v in ALIAS_ORGANISMO.items()}


def plural(n, uno, varios):
    return f"{num(n)} {uno if n == 1 else varios}"


def motivos_txt(motivos):
    """Counter({'desierta': 3, 'desistida': 1}) -> «3 desiertas y 1 desistida»."""
    pl = {"desierta": "desiertas", "desistida": "desistidas", "renuncia": "con renuncia", "otra": "otras"}
    sg = {"renuncia": "con renuncia"}
    partes = [plural(n, sg.get(m, m), pl.get(m, m)) for m, n in motivos.most_common()]
    return " y ".join(partes) if len(partes) <= 2 else ", ".join(partes[:-1]) + " y " + partes[-1]


def texto_aparte(apt):
    """«3 ventas o cesiones de bienes, 1 techo de gasto de acuerdo marco...» en el orden de TEXTO_BLOQUE."""
    return ", ".join(f"{v['n']} {TEXTO_BLOQUE[b][0] if v['n'] == 1 else TEXTO_BLOQUE[b][1]}"
                     for b in TEXTO_BLOQUE for v in [apt.get(b)] if v and v["n"])


# 20-12-2026: la nota de método citaba siempre el Boletín de Murcia. Ahora, la fuente autonómica de la provincia.
PROVINCIAS_CATALUNA = {"barcelona", "girona", "lleida", "tarragona"}


def fuentes_autonomicas(provincia):
    if provincia == "murcia":
        return "Boletín Oficial de la Región de Murcia y "
    if provincia in PROVINCIAS_CATALUNA:
        return ("Plataforma de Serveis de Contractació Pública de la Generalitat de Catalunya (contratos formales y "
                "menores), ")
    return ""


def en_lugar(lugar):
    """«en la Región de Murcia», pero «en Alicante» (antes salía «en la Alicante»)."""
    return f"en la {lugar}" if lugar.startswith("Región") else f"en {lugar}"


def de_lugar(lugar):
    return f"de la {lugar}" if lugar.startswith("Región") else f"de {lugar}"


def nombre_provincia(p):
    return NOMBRE_PROVINCIA.get(p, (p or "").replace("_", " ").title())


def bonito(t, largo=None):
    """Mayúsculas de las fuentes -> texto normal; recorta con «…»."""
    t = re.sub(r"\s+", " ", (t or "").strip())
    if t.isupper() and len(t) > 6:
        t = t.capitalize()
    if largo and len(t) > largo:
        t = t[:largo - 1].rstrip(" ,.;-") + "…"
    return t


def nombre_empresa(t, largo=None):
    t = re.sub(r"\s+", " ", (t or "").strip()).rstrip(" ,")
    if largo and len(t) > largo:
        t = t[:largo - 1].rstrip(" ,.;-") + "…"
    return t


# ───────────────────────────── datos ─────────────────────────────

# Reglas de importes R1-R8 del #111 (10-12-2026, encargo de César): las mismas que aplica la web al leer una ficha
# (reglas_importes.separar). Los códigos de PLACE que necesitan (tipo, sistema, valor estimado...) salen del fichero de
# generar_tipos_contrato_place.py cuando la copia no los trae (una copia anterior al #111 no los tiene).
TIPOS_CONTRATO_PLACE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tipos_contrato_place.json.gz")
_RE_IDEVL = re.compile(r"idEvl=([^&#\s\"<]+)")
# Por qué no se suma cada bloque (frases del PDF; el orden es el de la lista)
TEXTO_BLOQUE = {
    RIMP.VENTAS_CESIONES: ("venta o cesión de bienes", "ventas o cesiones de bienes"),
    RIMP.TECHOS_ACUERDO_MARCO: ("techo de gasto de acuerdo marco o sistema dinámico",
                                "techos de gasto de acuerdos marco o sistemas dinámicos"),
    RIMP.ADHESIONES_CENTRALES: ("adhesión a una central de compras", "adhesiones a centrales de compras"),
    RIMP.CONCESIONES_FACTURACION: ("concesión con la facturación prevista a los usuarios",
                                   "concesiones con la facturación prevista a los usuarios"),
    RIMP.REPETIDOS_OTRO_ENLACE: ("contrato publicado dos veces", "contratos publicados dos veces"),
    RIMP.LOTES_IMPORTE_REPETIDO: ("lote repetido de una adhesión", "lotes repetidos de una adhesión"),
}


def cargar_codigos_place(ruta=TIPOS_CONTRATO_PLACE):
    """{idEvl: [tipo, sistema, valor_est, presup, n_adj]} del fichero del #111, o {} si no está."""
    import gzip
    try:
        with gzip.open(ruta, "rt", encoding="utf-8") as f:
            return json.load(f).get("lic") or {}
    except (OSError, ValueError):
        return {}


def con_codigos_place(x, lic):
    """El contrato con los códigos de PLACE de `lic` si es de PLACE y no los trae (copia; el original no se toca).
    Igual que app._rellenar_codigos_place."""
    if not lic or (x.get("fuente") or "PLACE") != "PLACE" or "tipo_place" in x or "sistema_place" in x:
        return x
    m = _RE_IDEVL.search((x.get("url") or "").replace("&amp;", "&"))
    reg = lic.get(m.group(1)) if m else None
    if not reg:
        return x
    tipo, sistema, valor_est, presup, n_adj = (list(reg) + [""] * 5)[:5]
    x = dict(x)
    for campo, v in (("tipo_place", tipo), ("sistema_place", sistema), ("valor_estimado_num", valor_est),
                     ("presupuesto_licitacion_num", presup)):
        if v:
            x[campo] = v
    if (n_adj or 0) > 1:
        x["n_adjudicatarios"] = int(n_adj)
    return x


def reglas_de_ficha(contratos):
    """({id(contrato): bloque} de los que no suman, {id(contrato)} de los adjudicados a varias empresas sin reparto)
    con las reglas R1-R8 sobre los contratos de UNA ficha (R5 y R8 comparan dentro de la ficha entera)."""
    validos = [x for x in contratos if str(x.get("resultado_code") or "") not in RESULTADO_SIN_CONTRATO]
    sep = RIMP.separar(validos)
    aparte = {id(x): b for b in RIMP.BLOQUES_APARTE for x in sep[b]}
    varias = {id(x) for x in validos if id(x) not in aparte and RIMP.varias_sin_reparto(x)}
    return aparte, varias


def cargar_contratos(db, provincia, desde, hasta, reglas=True, codigos=None):
    """Contratos formales (municipios.data) y menores (contratos_menors_locales) de una provincia, sin repetidos.
    Menor repetido entre fuentes (misma empresa, fecha e importe) = uno. NIF por nombre cuando la fuente no lo trae.
    Con `reglas` (10-12-2026), los formales llevan «aparte» (el bloque de reglas_importes por el que no suman) y
    «varias» (adjudicado a varias empresas sin decir cuánto lleva cada una: el importe no se atribuye a ninguna).
    `codigos`: {idEvl: [...]} de PLACE; None = el fichero del #111."""
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    lic = (cargar_codigos_place() if codigos is None else codigos) if reglas else {}
    regs = []
    for muni, data in c.execute("SELECT municipio, data FROM municipios WHERE provincia=?", (provincia,)):
        todos = json.loads(data).get("contratos", [])
        aparte, varias = {}, set()
        if reglas:
            todos = [con_codigos_place(x, lic) for x in todos]
            aparte, varias = reglas_de_ficha(todos)
        for x in todos:
            f = (x.get("fecha") or "")[:10]
            if not (desde <= f <= hasta):
                continue
            pf = "Persona f" in (x.get("cargo") or "")
            rc = str(x.get("resultado_code") or "")
            regs.append(dict(nombre=(x.get("empresa") or "").strip(), nif=nif_ok(x.get("nif")), persona_fisica=pf,
                             importe=float(x.get("importe_num") or 0), fecha=f,
                             organismo=organismo_corto(x.get("organo")) or muni.split("|")[0].title(),
                             cpv="", sector=sector_por_texto(x.get("titulo")) or "Otros", tipo="formal",
                             texto=(x.get("titulo") or "").strip(), exp=x.get("licitacion_id") or "",
                             municipio=muni.split("|")[0], resultado=rc,
                             importe_tipo=x.get("importe_tipo") or "",
                             lotes=tuple(sorted(str(lt) for lt in (x.get("lotes") or []))),
                             # 06-12-2026: desierta, desistida o con renuncia = NO hubo contrato. Antes contaba como
                             # contrato «sin adjudicatario» por su presupuesto (San Javier: 224 M€ de una concesión
                             # de agua desistida). Se apartan aquí y el informe las cuenta aparte.
                             fallida=rc in RESULTADO_SIN_CONTRATO,
                             aparte=aparte.get(id(x), ""), varias=id(x) in varias,
                             baja=baja_de(x), fondos=fondos_de(x), place=x.get("fuente") == "PLACE"))
            if regs[-1]["varias"]:          # R4: ni la primera adjudicataria ni su NIF se llevan el importe
                regs[-1].update(nombre=RIMP.VARIAS_EMPRESAS, nif="", persona_fisica=False)
    # el mismo contrato dos veces (una fila por licitación y otra por adjudicación, o el mismo lote repetido): uno
    vistos_f, sin_rep = set(), []
    for r in regs:
        k = (r["organismo"], r["exp"], norm(r["nombre"]), round(r["importe"]), r["lotes"], r["fallida"])
        if r["exp"] and k in vistos_f:
            continue
        vistos_f.add(k)
        sin_rep.append(r)
    regs = sin_rep
    for nombre, nif, imp, fch, org, muni, cpv, desc in c.execute(
            "SELECT adjudicatari, nif, import_num, data_adjudicacio, organisme, municipio, codi_cpv, descripcio "
            "FROM contratos_menors_locales WHERE provincia=? AND data_adjudicacio >= ? AND data_adjudicacio <= ?",
            (provincia, desde, hasta + "T99")):
        cpv = re.sub(r"\D", "", cpv or "")
        regs.append(dict(nombre=(nombre or "").strip(), nif=nif_ok(nif), persona_fisica=False,
                         importe=float(imp or 0), fecha=(fch or "")[:10],
                         organismo=organismo_corto(org) or (muni or "").title(), cpv=cpv,
                         sector=sector_por_cpv(cpv) or sector_por_texto(desc) or "Otros", tipo="menor",
                         texto=(desc or "").strip(), exp="", municipio=(muni or "").split("|")[0], resultado="",
                         importe_tipo="adjudicado", lotes=(), fallida=False, baja=None, fondos=[], place=False))
    c.close()
    # Un mismo expediente adjudicado a varias empresas con el MISMO importe (acuerdos marco, lotes sin desglose): la
    # fuente repite el total en cada una; se reparte a partes iguales para no contarlo varias veces.
    grupos = collections.defaultdict(list)
    for r in regs:
        if r["tipo"] == "formal" and r["exp"] and r["importe"] > 0 and not r["fallida"]:
            grupos[(r["organismo"], r["exp"], round(r["importe"]))].append(r)
    for g in grupos.values():
        if len({norm(r["nombre"]) for r in g}) > 1:
            for r in g:
                r["importe"] = r["importe"] / len(g)
                r["repartido"] = len(g)
    por_nombre = collections.defaultdict(collections.Counter)
    for r in regs:
        if r["nif"]:
            por_nombre[norm(r["nombre"])][r["nif"]] += 1
    for r in regs:
        if not r["nif"] and not r.get("varias"):
            cand = por_nombre.get(norm(r["nombre"]))
            if cand:
                r["nif"] = cand.most_common(1)[0][0]
    vistos, unicos = set(), []
    for r in regs:
        if r["tipo"] == "menor" and r["importe"] > 0:
            k = (r["nif"] or norm(r["nombre"]), r["fecha"], round(r["importe"]))
            if k in vistos:
                continue
            vistos.add(k)
        r["sin_adjudicatario"] = not r["nif"] and norm(r["nombre"]) in SIN_ADJUDICATARIO
        r["sociedad"] = (not r["persona_fisica"] and not r["sin_adjudicatario"] and not r.get("varias")
                         and es_sociedad(r["nif"], r["nombre"]))
        unicos.append(r)
    return unicos


CACHE_LICITACIONES = "cache_licitaciones.sqlite"     # junto a los ZIP; se puede borrar sin perder nada


def _leer_zip(ruta):
    """{id: última versión} de un ZIP de PLACE (todas las provincias; las borradas como BORRADA)."""
    ultimas = {}
    with zipfile.ZipFile(ruta) as z:
        for nombre in sorted(x for x in z.namelist() if x.endswith(".atom")):
            raw = z.read(nombre)
            for e in LIC.entradas(raw):
                r = LIC.analizar_entrada(e)
                if r and (r["id"] not in ultimas or r["actualizado"] >= ultimas[r["id"]]["actualizado"]):
                    ultimas[r["id"]] = r
            for ref, cuando in LIC.borradas(raw):
                if ref not in ultimas or cuando >= ultimas[ref]["actualizado"]:
                    ultimas[ref] = {"id": ref, "actualizado": cuando, "estado": "BORRADA"}
            del raw
    return ultimas


def _huella_lector():
    """Cambia si cambia el código que interpreta los ZIP: entonces la caché se rehace sola."""
    import hashlib
    with open(LIC.__file__, "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()[:12]


def _zip_con_cache(ruta, provincia, cache):
    """Lo mismo que _leer_zip, pero guardado en `cache` (SQLite local). Solo se vuelve a leer el ZIP si ha cambiado
    (nombre, tamaño o fecha de modificación) o si ha cambiado el lector. De las demás provincias guarda solo id y
    fecha (para que una versión posterior en otra provincia siga mandando, igual que sin caché)."""
    st = os.stat(ruta)
    firma = (st.st_size, st.st_mtime_ns, _huella_lector())
    con = sqlite3.connect(cache, timeout=60)
    try:
        con.execute("CREATE TABLE IF NOT EXISTS zips (zip TEXT, provincia TEXT, tam INTEGER, mtime INTEGER, "
                    "lector TEXT, creada TEXT, PRIMARY KEY (zip, provincia))")
        con.execute("CREATE TABLE IF NOT EXISTS regs (zip TEXT, provincia TEXT, id TEXT, actualizado TEXT, datos TEXT)")
        con.execute("CREATE INDEX IF NOT EXISTS regs_zip ON regs (zip, provincia)")
        clave = (os.path.basename(ruta), provincia)
        fila = con.execute("SELECT tam, mtime, lector FROM zips WHERE zip=? AND provincia=?", clave).fetchone()
        if fila and tuple(fila) == firma:
            ultimas = {}
            for i, act, datos in con.execute("SELECT id, actualizado, datos FROM regs WHERE zip=? AND provincia=?",
                                             clave):
                ultimas[i] = json.loads(datos) if datos else {"id": i, "actualizado": act, "estado": "OTRA_PROVINCIA"}
            return ultimas
        ultimas = _leer_zip(ruta)
        with con:
            con.execute("DELETE FROM regs WHERE zip=? AND provincia=?", clave)
            con.execute("DELETE FROM zips WHERE zip=? AND provincia=?", clave)
            con.executemany("INSERT INTO regs VALUES (?,?,?,?,?)", (
                clave + (r["id"], r.get("actualizado") or "",
                         json.dumps(r, ensure_ascii=False) if r.get("provincia") == provincia
                         or r.get("estado") == "BORRADA" else None) for r in ultimas.values()))
            con.execute("INSERT INTO zips VALUES (?,?,?,?,?,?)",
                        clave + firma + (datetime.now().isoformat(timespec="seconds"),))
        return ultimas
    finally:
        con.close()


def cargar_licitaciones(zips, provincia, ahora, cache=True, margen_dias=0, info=None):
    """Licitaciones de PLACE en plazo (estado PUB, fin de plazo posterior a `ahora` + `margen_dias`) de la provincia.
    cache=True: lo leído de cada ZIP se guarda en «cache_licitaciones.sqlite» junto al ZIP y solo se relee el ZIP si
    cambia (de ~2-4 min a segundos). cache=False: sin caché. También vale la ruta de un .sqlite.
    06-12-2026: las muestras del 2-12 enseñaban licitaciones que cerraban esa misma noche o al día siguiente, vencidas
    cuando alguien leía el PDF. margen_dias deja fuera las que cierran antes de ahora + margen (en main, 2 días por
    defecto). info (dict): se rellena con «datos_hasta» (la última actualización que traen los ZIP: lo que se sepa
    después de esa fecha, una anulación o una ampliación de plazo, no está) y «cierran_ya» (abiertas que quedan fuera
    por el margen)."""
    ultimas = {}
    for ruta in zips:
        if cache:
            c = cache if isinstance(cache, str) else os.path.join(os.path.dirname(os.path.abspath(ruta)),
                                                                   CACHE_LICITACIONES)
            del_zip = _zip_con_cache(ruta, provincia, c)
        else:
            del_zip = _leer_zip(ruta)
        for i, r in del_zip.items():
            if i not in ultimas or r["actualizado"] >= ultimas[i]["actualizado"]:
                ultimas[i] = r
    ya = ahora.strftime("%Y-%m-%d %H:%M")
    corte = (ahora + timedelta(days=margen_dias)).strftime("%Y-%m-%d %H:%M")
    en_plazo = [r for r in ultimas.values() if r.get("estado") in LIC.ESTADOS_ABIERTOS
                and r.get("provincia") == provincia and (r.get("fin_plazo") or "") >= ya]
    if info is not None:
        info["datos_hasta"] = max((r.get("actualizado") or "" for r in ultimas.values()), default="")
        info["cierran_ya"] = sum(1 for r in en_plazo if r["fin_plazo"] < corte)
        info["corte"] = corte
    return [r for r in en_plazo if r["fin_plazo"] >= corte]


def cargar_licitaciones_db(db, provincia, ahora, margen_dias=0, info=None):
    """Como cargar_licitaciones, pero de la tabla `licitaciones` de una copia de cache.db (20-12-2026): la misma que
    usa la web y el informe gratis, con PLACE (643) y las plataformas autonómicas (1044; las repetidas con PLACE van
    en estado DUP y no salen). Los ZIP de PLACE apenas traen las de Cataluña o el País Vasco."""
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    try:
        ya = ahora.strftime("%Y-%m-%d %H:%M")
        corte = (ahora + timedelta(days=margen_dias)).strftime("%Y-%m-%d %H:%M")
        en_plazo = []
        for fila in c.execute("SELECT * FROM licitaciones WHERE estado IN ({}) AND provincia=? AND fin_plazo>=?".format(
                ",".join("?" * len(LIC.ESTADOS_ABIERTOS))), (*LIC.ESTADOS_ABIERTOS, provincia, ya)):
            d = dict(fila)
            try:
                d.update(json.loads(d.pop("requisitos", None) or "{}"))
            except ValueError:
                pass
            en_plazo.append(d)
        if info is not None:
            info["datos_hasta"] = c.execute("SELECT max(actualizado) FROM licitaciones").fetchone()[0] or ""
            info["cierran_ya"] = sum(1 for r in en_plazo if r["fin_plazo"] < corte)
            info["corte"] = corte
    finally:
        c.close()
    return [r for r in en_plazo if r["fin_plazo"] >= corte]


WEB_SUBVENCIONES = "https://dinero-publico.com/convocatorias"
_RX_SUBV_FILA = re.compile(r'<tr><td><a class="conv-tit" href="([^"]+)"[^>]*>(.*?)</a><div class="lid">(.*?)</div></td>'
                           r'<td class="fue-importe">(.*?)</td><td[^>]*>(.*?)</td></tr>', re.S)
_RX_ETIQUETAS = re.compile(r"<[^>]+>")


def _txt_html(t):
    import html as _html
    return " ".join(_html.unescape(_RX_ETIQUETAS.sub(" ", t or "")).split())


def leer_subvenciones_html(pagina):
    """[{titulo, url, detalle, importe, fin, plazo}] de una página de /convocatorias?tab=subvenciones."""
    res = []
    for url, tit, lid, imp, plazo in _RX_SUBV_FILA.findall(pagina):
        plazo_txt = _txt_html(plazo)
        m = re.match(r"(\d{2})/(\d{2})/(\d{4})", plazo_txt)
        res.append({"titulo": _txt_html(tit), "url": _txt_html(url), "detalle": _txt_html(lid),
                    "importe": _f(_txt_html(imp).replace("€", "").replace(".", "").replace(",", ".").strip() or 0),
                    "fin": f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else "",
                    "plazo": plazo_txt})
    return res


_RX_RESOLUCION = re.compile(r"^(?:extracto de la )?(?:resoluci[oó]n|orden|decreto|acuerdo)\b.{0,220}?\b(?:de |por la que se aprueba la |por la que se convoca[n]? )?"
                            r"(convocatoria\b.*)$", re.I | re.S)


def titulo_subvencion(t):
    """«Resolución de 6 de mayo de 2026, del Director del …, de convocatoria plurianual de ayudas a …» ->
    «Convocatoria plurianual de ayudas a …»: lo que dice de qué va, que es lo que cabe en la tabla."""
    t = " ".join((t or "").split())
    m = _RX_RESOLUCION.match(t)
    if m:
        t = m.group(1)
        t = t[0].upper() + t[1:]
    return t


def corto(t, maximo):
    t = " ".join((t or "").split())
    if len(t) <= maximo:
        return t
    return t[:maximo].rsplit(" ", 1)[0].rstrip(" ,.;:·-") + "…"


def cargar_subvenciones(provincia, division, base=WEB_SUBVENCIONES, max_paginas=5):
    """Subvenciones con plazo abierto para pymes y autónomos de la provincia y el sector (división CPV), tal como las
    enseña la web pública. [] si la web no contesta (el informe sale igual, sin ese apartado)."""
    res, vistos = [], set()
    for pag in range(1, max_paginas + 1):
        q = {"tab": "subvenciones", "provincia": provincia, "benef": "pymes"}
        if division:
            q["sector"] = division
        if pag > 1:
            q["pag"] = str(pag)
        url = base + "?" + urllib.parse.urlencode(q)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "DineroPublico-informe-local/1.0"})
            with urllib.request.urlopen(req, timeout=90) as r:
                pagina = r.read().decode("utf-8", "replace")
        except OSError as ex:
            print(f"  subvenciones: la web no contesta ({type(ex).__name__}); el informe sale sin ellas", flush=True)
            break
        nuevas = [x for x in leer_subvenciones_html(pagina) if x["url"] not in vistos]
        if not nuevas:
            break
        for x in nuevas:
            vistos.add(x["url"])
        res += nuevas
        if f"pag={pag + 1}" not in pagina:
            break
    hoy = date.today().isoformat()          # la web puede tener aún las que cerraron ayer (se monta cada pocos minutos)
    res = [x for x in res if not x["fin"] or x["fin"] >= hoy]
    return sorted(res, key=lambda x: (x["fin"] or "9999", -x["importe"]))


BENEF_PYMES = "PYME Y PERSONAS FÍSICAS QUE DESARROLLAN"     # = _CONV_BENEFICIARIOS["pymes"] de app.py
URL_BDNS = "https://www.infosubvenciones.es/bdnstrans/GE/es/convocatorias/"


def cargar_subvenciones_db(db, provincia, division, hoy=None, maximo=60):
    """Como cargar_subvenciones, pero de la tabla `subvenciones` de cache.db (21-12-2026: el informe gratis se hace en
    el servidor y no debe pedirse páginas a sí mismo). El mismo filtro que /convocatorias?tab=subvenciones con la
    provincia, «pymes y autónomos» y el sector: plazo abierto hoy y ya empezado. Cada una lleva `mrr` (Plan de
    Recuperación, como la marca la BDNS). [] si la tabla no existe."""
    hoy = hoy or date.today().isoformat()
    where = ["fin >= ?", "(inicio = '' OR inicio <= ?)", "provincia = ?", "beneficiarios LIKE ?"]
    args = [hoy, hoy, provincia, f"%{BENEF_PYMES}%"]
    if division:
        where.append("sectores LIKE ?")
        args.append(f"% {division} %")
    try:
        c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    except sqlite3.OperationalError:
        return []
    try:
        filas = c.execute("SELECT bdns, titulo, organo, nivel1, nivel2, finalidad, presupuesto, fin, mrr FROM "
                          f"subvenciones WHERE {' AND '.join(where)} ORDER BY fin, registrada DESC LIMIT ?",
                          args + [maximo]).fetchall()
    except sqlite3.OperationalError:
        return []
    finally:
        c.close()
    res = []
    for bdns, titulo, organo, nivel1, nivel2, finalidad, pres, fin, mrr in filas:
        detalle = [organo or ""]
        if nivel1 in ("LOCAL", "AUTONOMICA") and nivel2:
            detalle.append(nivel2.title())
        if finalidad:
            detalle.append(finalidad)
        res.append({"titulo": titulo or "", "url": URL_BDNS + urllib.parse.quote_plus(str(bdns)),
                    "detalle": " · ".join(d for d in detalle if d) + f" · BDNS {bdns}", "importe": _f(pres),
                    "fin": (fin or "")[:10], "plazo": fin or "", "mrr": bool(mrr)})
    return sorted(res, key=lambda x: (x["fin"] or "9999", -x["importe"]))


def division_de(sectores):
    """División CPV (2 cifras) del primer sector, la que usa el filtro de sector de las subvenciones."""
    return next((s[1] for s in SECTORES if s[0] == sectores[0]), "") if sectores else ""


def _f(x):
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


def a_medida_encaja(a_medida, cpv, texto):
    """Sector «a medida» (informe gratis, 13-12-2026): dict(nombre, prefijos, si, no). Con CPV manda SOLO el CPV (sus
    prefijos); sin CPV, las palabras del objeto: alguna de «si» y ninguna de «no»."""
    cpv = re.sub(r"\D", "", cpv or "")
    if cpv:
        return cpv.startswith(tuple(a_medida["prefijos"]))
    t = " " + norm(texto) + " "
    # «si» al principio de palabra: «FORMACION» no casa con «INFORMACION», ni «OCIO» con «PROMOCION»
    return bool(re.search(r"\b(?:" + a_medida["si"] + ")", t)) and not re.search(a_medida["no"], t)


def encaja(lic, sectores, prefijos_propios=(), a_medida=None):
    if a_medida:
        cpvs = [re.sub(r"\D", "", c) for c in (lic.get("cpvs") or [lic.get("cpv") or ""]) if c]
        principal = re.sub(r"\D", "", lic.get("cpv") or "") or (cpvs[0] if cpvs else "")
        return a_medida_encaja(a_medida, principal, lic.get("titulo"))
    cpvs = [re.sub(r"\D", "", c) for c in (lic.get("cpvs") or [lic.get("cpv") or ""]) if c]
    principal = re.sub(r"\D", "", lic.get("cpv") or "") or (cpvs[0] if cpvs else "")
    s_principal = sector_por_cpv(principal)
    if s_principal:      # manda el CPV principal: un suministro de electricidad no es «mantenimiento»
        return s_principal in sectores or bool(prefijos_propios) and principal.startswith(prefijos_propios)
    if any(sector_por_cpv(c) in sectores for c in cpvs):
        return True
    if prefijos_propios and any(c.startswith(p) for c in cpvs for p in prefijos_propios):
        return True
    return not cpvs and sector_por_texto(lic.get("titulo")) in sectores


def requisitos_txt(lic):
    req = lic.get("req") or {}
    partes = []
    if req.get("clas"):
        partes.append("Clasificación " + ", ".join(req["clas"][:3]))
    if req.get("umbral_eco"):
        partes.append("Solvencia ec. " + eur(_f(req["umbral_eco"])))
    if lic.get("lotes_detalle"):
        partes.append(f"{len(lic['lotes_detalle'])} lotes")
    if (lic.get("procedimiento") or "") == "9" or "simplificado" in (lic.get("procedimiento_txt") or "").lower():
        partes.append("Simplificado")
    g = [x for x in lic.get("gar") or [] if x[0] == "2" and x[1]]
    if g:
        partes.append(f"Garantía def. {num_dec(g[0][1])} %")
    return "; ".join(partes) or "Ver pliego"


# ── Lo que una empresa mira antes de presentarse (21-12-2026) ──

def num_dec(x):
    """5.0 -> "5"; 2.5 -> "2,5"."""
    return (f"{x:.1f}".rstrip("0").rstrip(".") if x is not None else "").replace(".", ",")


def plazo_txt(lic, ahora):
    fin = lic.get("fin_plazo") or ""
    if not re.match(r"\d{4}-\d\d-\d\d", fin):
        return "Ver anuncio"
    dias = (date.fromisoformat(fin[:10]) - ahora.date()).days
    hora = "" if lic.get("plazo_sin_hora") or len(fin) < 16 else f" a las {fin[11:16]}"
    return f"{fecha_corta(fin)}{hora} (quedan {plural(dias, 'día', 'días')})" if dias >= 0 else fecha_corta(fin)


def solvencia_txt(lic):
    """Clasificación, solvencia económica mínima, certificados, procedimiento, duración y lotes, en llano."""
    req = lic.get("req") or {}
    partes = []
    if req.get("clas"):
        partes.append("Clasificación: " + "; ".join(FLIC.clas_llano(c) for c in req["clas"][:3])
                      + (" (o solvencia equivalente si el pliego lo admite)" if (lic.get("tipo") or "") == "3" else ""))
    if req.get("umbral_eco"):
        partes.append(f"Solvencia económica mínima: {eur(_f(req['umbral_eco']))} de volumen de negocio")
    elif req.get("eco"):
        partes.append("Solvencia económica: la que fija el pliego")
    if req.get("cert"):
        partes.append("Certificados: " + ", ".join(FLIC.cert_llano(c) for c in req["cert"]))
    if (lic.get("procedimiento") or "") == "9":
        partes.append("Procedimiento abierto simplificado")
    if lic.get("duracion_meses"):
        partes.append(f"Duración {num_dec(lic['duracion_meses'])} meses" + (" con prórrogas" if lic.get("prorrogas")
                                                                           else ""))
    if lic.get("lotes_detalle"):
        partes.append(f"{len(lic['lotes_detalle'])} lotes: se puede optar a uno o a varios")
    return partes


def garantias_txt(lic):
    partes = []
    for tipo, pct_, imp in lic.get("gar") or []:
        nombre = LIC.TIPOS_GARANTIA.get(tipo, "")
        if pct_:
            partes.append(f"{nombre} del {num_dec(pct_)} %" + (" del importe de adjudicación" if tipo == "2" else ""))
        elif imp:
            partes.append(f"{nombre} de {eur(imp)}")
    return ("Garantía " + "; ".join(partes)) if partes else ""


_RX_PRECIO = re.compile(r"\b(PRECIO|PREU|OFERTA ECONOMICA|PROPOSICION ECONOMICA|IMPORTE)\b")


def criterios_txt(lic):
    """«Criterios: precio 60 %, otros automáticos 10 %, juicio de valor 30 %», o el número de cada tipo si los pesos
    no suman 100 (hay órganos que los dan en puntos)."""
    crit = lic.get("crit") or []
    if not crit:
        return ""
    obj = [c for c in crit if c[0] == "OBJ"]
    subj = [c for c in crit if c[0] == "SUBJ"]
    pesos = [c[1] for c in crit]
    lote = " (los del primer lote)" if lic.get("crit_lote") else ""
    if all(p is not None for p in pesos) and abs(sum(pesos) - 100) < 0.6:
        precio = sum(c[1] for c in obj if _RX_PRECIO.search(norm(c[2])))
        otros = sum(c[1] for c in obj) - precio
        ps = sum(c[1] for c in subj)
        if precio >= 99.5:
            return "Criterio: solo el precio" + lote
        t = ([f"precio {num_dec(precio)} %"] if precio else []) + \
            ([f"{'otros automáticos' if precio else 'automáticos (fórmula)'} {num_dec(otros)} %"] if otros >= 0.5
             else []) + ([f"juicio de valor {num_dec(ps)} %"] if ps else [])
        return "Criterios: " + ", ".join(t) + lote
    t = [plural(len(obj), "automático (fórmula)", "automáticos (fórmula)")] if obj else []
    if subj:
        t.append(f"{len(subj)} de juicio de valor")
    return "Criterios: " + " y ".join(t) + " (pesos en puntos: ver el pliego)" + lote


def historial_txt(o):
    """Lo que ha pasado en el organismo de la licitación (dict de analizar()["organismos"], o None)."""
    if not o:
        return "Sin contratos del sector de este organismo en los dos últimos años en nuestros datos."
    t = f"En dos años, {plural(o['n'], 'contrato', 'contratos')} del sector ({eur(o['importe'])})"
    g = o.get("ganador")
    if g:
        t += f"; el que más gana: {nombre_empresa(g[0], 60)} ({plural(g[2], 'contrato', 'contratos')})"
    if o.get("baja_med") is not None:
        t += f"; baja mediana {num_dec(round(o['baja_med'] * 100, 1))} % (de {o['n_bajas']} contratos)"
    elif o.get("n_bajas"):
        t += "; pocas adjudicaciones con presupuesto publicado para dar una baja"
    return t + "."


# ───────────────────────────── análisis ─────────────────────────────

def analizar(contratos, licitaciones, sector=None, nif=None, a_medida=None):
    """Devuelve un dict con todo lo que pinta el PDF. Con a_medida (ver a_medida_encaja), el sector es ese y no uno de
    SECTORES: los contratos se reclasifican con su regla."""
    if a_medida:
        for r in contratos:
            if a_medida_encaja(a_medida, r.get("cpv"), r.get("texto")):
                r["sector"] = a_medida["nombre"]
            elif r["sector"] == a_medida["nombre"]:
                r["sector"] = "Otros"
    fallidas_todas = [r for r in contratos if r.get("fallida")]
    aparte_todas = [r for r in contratos if r.get("aparte") and not r.get("fallida")]
    contratos = [r for r in contratos if not r.get("fallida") and not r.get("aparte")]
    empresa = None
    prefijos_propios = ()
    if nif:
        nif = nif_ok(nif)
        if not nif or nif[0] not in LETRAS_SOCIEDAD:
            raise SystemExit("Solo personas jurídicas (NIF que empiece por A, B, C, D, F, J, N o W).")
        propios = [r for r in contratos if r["nif"] == nif]
        if not propios:
            raise SystemExit(f"El NIF {nif} no tiene contratos en el periodo y la provincia.")
        cuenta = collections.Counter(r["sector"] for r in propios if r["sector"] != "Otros")
        if not cuenta:
            raise SystemExit("No se puede deducir el sector de sus contratos; use --sector.")
        if sector:           # el sector lo fija quien encarga el informe (el deducido puede ser demasiado amplio)
            if sector not in NOMBRES_SECTOR:
                raise SystemExit(f"Sector desconocido: {sector}. Use --sectores para ver la lista.")
            sectores = [sector]
        else:
            principal, n1 = cuenta.most_common(1)[0]
            sectores = [principal] + [s for s, n in cuenta.most_common(3)[1:] if n >= max(3, 0.25 * len(propios))]
        cpv4 = collections.Counter(r["cpv"][:4] for r in propios if len(r["cpv"]) >= 4)
        prefijos_propios = tuple(p for p, n in cpv4.most_common(5) if n >= 2)
        empresa = dict(nif=nif, nombre=collections.Counter(r["nombre"] for r in propios).most_common(1)[0][0],
                       contratos=sorted(propios, key=lambda r: r["fecha"], reverse=True))
    else:
        # 13-12-2026: también una lista (informe gratis: un sector del formulario que abarca varios del informe)
        sectores = [sector] if isinstance(sector, str) or sector is None else list(sector)
        if a_medida:
            sectores = [a_medida["nombre"]]
        for s in ([] if a_medida else sectores):
            if s not in NOMBRES_SECTOR:
                raise SystemExit(f"Sector desconocido: {s}. Use --sectores para ver la lista.")
    del_sector = [r for r in contratos if r["sector"] in sectores]
    if empresa:      # sus contratos cuentan aunque alguno caiga en otro sector
        ids = {id(r) for r in del_sector}
        del_sector += [r for r in empresa["contratos"] if id(r) not in ids]
    abiertas = sorted((x for x in licitaciones if encaja(x, set(sectores), prefijos_propios, a_medida)),
                      key=lambda x: x.get("fin_plazo") or "")

    # adjudicatarias: solo sociedades con nombre; el resto en una línea
    adj, otros, sin_adj = {}, dict(n=0, importe=0.0, n_pres=0), dict(n=0, importe=0.0, n_pres=0)
    varias = dict(n=0, importe=0.0, n_pres=0)
    # 20-12-2026: las UTE (NIF U) y las asociaciones, fundaciones y otras entidades (G) no son autónomos ni
    # personas físicas: antes iban en esa línea (en Tarragona, obras, 30 de sus 38 M€). Línea propia, sin nombres
    # (hay UTE que se llaman con los apellidos de sus socios).
    entidades = dict(n=0, importe=0.0, n_pres=0)
    for r in del_sector:
        if r.get("varias"):
            varias["n"] += 1
            varias["importe"] += r["importe"]
            varias["n_pres"] += es_presupuesto(r)
            continue
        if r["sin_adjudicatario"]:
            sin_adj["n"] += 1
            sin_adj["importe"] += r["importe"]
            sin_adj["n_pres"] += es_presupuesto(r)
            continue
        if not r["sociedad"] and (r["nif"] or " ")[0] in LETRAS_ENTIDAD:
            entidades["n"] += 1
            entidades["importe"] += r["importe"]
            entidades["n_pres"] += es_presupuesto(r)
            continue
        if not r["sociedad"]:
            otros["n"] += 1
            otros["importe"] += r["importe"]
            otros["n_pres"] += es_presupuesto(r)
            continue
        k = r["nif"] or "SIN:" + norm(r["nombre"])
        a = adj.setdefault(k, dict(nif=r["nif"], nombres=collections.Counter(), n=0, importe=0.0, n_pres=0,
                                   org=collections.Counter(), ultima=""))
        a["n_pres"] += es_presupuesto(r)
        a["nombres"][r["nombre"]] += 1
        a["n"] += 1
        a["importe"] += r["importe"]
        a["org"][r["organismo"]] += 1
        a["ultima"] = max(a["ultima"], r["fecha"])
    ranking = sorted(adj.values(), key=lambda a: (-a["importe"], -a["n"]))
    for i, a in enumerate(ranking, 1):
        a["puesto"] = i
        a["nombre"] = a["nombres"].most_common(1)[0][0]
    ranking_n = sorted(adj.values(), key=lambda a: (-a["n"], -a["importe"]))

    org = {}
    for r in del_sector:
        o = org.setdefault(r["organismo"], dict(nombre=r["organismo"], n=0, importe=0.0, formales=0, menores=0,
                                                ultima="", empresas=set(), n_pres=0))
        o["n_pres"] += es_presupuesto(r)
        o["n"] += 1
        o["importe"] += r["importe"]
        o["formales" if r["tipo"] == "formal" else "menores"] += 1
        o["ultima"] = max(o["ultima"], r["fecha"])
        o["empresas"].add(r["nif"] or norm(r["nombre"]))
    organismos = sorted(org.values(), key=lambda o: (-o["importe"], -o["n"]))

    trimestres = collections.Counter()
    for r in del_sector:
        if r["fecha"][:4].isdigit():
            trimestres[f"{r['fecha'][:4]}-T{(int(r['fecha'][5:7]) - 1) // 3 + 1}"] += 1
    tramos = [("Hasta 15.000 €", 0, 15000), ("15.000 – 40.000 €", 15000, 40000), ("40.000 – 100.000 €", 40000, 100000),
              ("100.000 – 500.000 €", 100000, 500000), ("Más de 500.000 €", 500000, float("inf"))]
    con_importe = [r for r in del_sector if r["importe"] > 0]
    tamanos = [(t, sum(1 for r in con_importe if lo <= r["importe"] < hi),
                sum(r["importe"] for r in con_importe if lo <= r["importe"] < hi)) for t, lo, hi in tramos]
    # solo trimestres completos dentro de las fechas con datos (el primero y el último suelen ir a medias)
    fechas = sorted(r["fecha"][:10] for r in del_sector if r["fecha"][:4].isdigit())
    tri = []
    for k, v in sorted(trimestres.items()):
        a, t = int(k[:4]), int(k[-1])
        ini_t = f"{a}-{3 * t - 2:02d}-01"
        fin_t = f"{a}-{3 * t:02d}-{'31' if t in (1, 4) else '30'}"
        if fechas and ini_t >= fechas[0] and fin_t <= fechas[-1]:
            tri.append((k, v))
    # licitaciones del sector que no llegaron a contrato (desiertas, desistidas, renuncia): aparte, por su presupuesto
    fall = [r for r in fallidas_todas if r["sector"] in sectores]
    motivos = collections.Counter(MOTIVO_SIN_CONTRATO.get(r["resultado"], "otra") for r in fall)
    fallidas = dict(n=len(fall), presupuesto=sum(r["importe"] for r in fall), motivos=motivos,
                    mayor=max(fall, key=lambda r: r["importe"]) if fall else None)
    pres = [r for r in del_sector if es_presupuesto(r)]
    # reglas de importes (10-12-2026): lo que no se suma, por bloque, solo del sector
    ap = [r for r in aparte_todas if r["sector"] in sectores]
    aparte = {b: dict(n=sum(1 for r in ap if r["aparte"] == b), importe=sum(r["importe"] for r in ap
                                                                          if r["aparte"] == b))
              for b in TEXTO_BLOQUE}
    aparte = {b: v for b, v in aparte.items() if v["n"]}

    # 21-12-2026 (informe para empresas): en cada organismo, la baja mediana y la sociedad que más contratos le gana
    bajas_sector = []
    for r in del_sector:
        o = org[r["organismo"]]
        o.setdefault("bajas", [])
        if r.get("baja") is not None and not r.get("repartido") and not r.get("varias"):
            o["bajas"].append(r["baja"])
            bajas_sector.append(r["baja"])
        if r["sociedad"]:
            o.setdefault("ganan", collections.Counter())[r["nif"] or "SIN:" + norm(r["nombre"])] += 1
    for o in organismos:
        o["n_bajas"] = len(o["bajas"])
        o["baja_med"] = mediana(o["bajas"]) if o["n_bajas"] >= MIN_BAJAS else None
        k, n = (o.get("ganan") or collections.Counter()).most_common(1)[0] if o.get("ganan") else (None, 0)
        o["ganador"] = (adj[k]["nombre"], adj[k]["nif"], n) if k and n >= 2 else None   # con 1 contrato no «suele»
    # el historial de cada licitación abierta: su organismo en los contratos (mismo nombre corto)
    por_org = {norm(o["nombre"]): o for o in organismos}
    historial = [por_org.get(norm(organismo_corto(x.get("organo")) or "")) for x in abiertas]
    # fondos europeos: contratos del sector con la marca de PLACE (solo PLACE la publica)
    fondos = {}
    for r in del_sector:
        for cod in r.get("fondos") or []:
            f = fondos.setdefault(cod, dict(n=0, importe=0.0))
            f["n"] += 1
            f["importe"] += r["importe"]
    con_fondos = [r for r in del_sector if r.get("fondos")]
    fondos_ue = dict(por_fondo=sorted(fondos.items(), key=lambda kv: -kv[1]["importe"]), n=len(con_fondos),
                     importe=sum(r["importe"] for r in con_fondos),
                     n_place=sum(1 for r in del_sector if r.get("place")),
                     abiertas=[x for x in abiertas if x.get("fondos")])
    return dict(sectores=sectores, empresa=empresa, contratos=del_sector, abiertas=abiertas, ranking=ranking,
                historial=historial, baja_sector=mediana(bajas_sector) if len(bajas_sector) >= MIN_BAJAS else None,
                n_bajas=len(bajas_sector), fondos_ue=fondos_ue,
                fallidas=fallidas, aparte=aparte, varias=varias, presupuesto=dict(n=len(pres), importe=sum(r["importe"] for r in pres)),
                ranking_n=ranking_n, otros=otros, entidades=entidades, sin_adj=sin_adj, organismos=organismos,
                trimestres=tri,
                tamanos=tamanos, importe=sum(r["importe"] for r in del_sector),
                n_formales=sum(1 for r in del_sector if r["tipo"] == "formal"),
                n_menores=sum(1 for r in del_sector if r["tipo"] == "menor"),
                prefijos_propios=prefijos_propios)


# ───────────────────────────── PDF ─────────────────────────────

# Recuadro final de contacto. El teléfono NO se escribe aquí (el repositorio es público): se pasa con --contacto-tel o
# la variable INFORME_CONTACTO_TEL al generar el PDF. Correo y web son los públicos de la web.
CONTACTO_EMAIL = os.environ.get("INFORME_CONTACTO_EMAIL", "contacto@dinero-publico.com")
CONTACTO_WEB = os.environ.get("INFORME_CONTACTO_WEB", "dinero-publico.com")
CONTACTO_TEL = os.environ.get("INFORME_CONTACTO_TEL", "")


def informe_pdf(ruta, A, provincia, desde, hasta, ahora, titulo=None, muestra=True, max_paginas=6, contacto=None,
                pagina1=None):
    """contacto: dict con tel, email y web (por defecto, CONTACTO_*). Sin ninguno de los tres, no hay recuadro.
    pagina1 (31-12-2026, informe gratis): dict con aviso_url y empresa; pone delante la página de informe_pagina1.py."""
    from reportlab.graphics.shapes import Drawing, Line, Rect, String
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (CondPageBreak, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table,
                                    TableStyle)

    fuente, negrita, cursiva = "Helvetica", "Helvetica-Bold", "Helvetica-Oblique"
    d = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    rutas = {"Arial": "arial.ttf", "Arial-Bold": "arialbd.ttf", "Arial-Italic": "ariali.ttf"}
    if all(os.path.exists(os.path.join(d, f)) for f in rutas.values()):
        for n, f in rutas.items():
            pdfmetrics.registerFont(TTFont(n, os.path.join(d, f)))
        fuente, negrita, cursiva = "Arial", "Arial-Bold", "Arial-Italic"

    NEGRO, GRIS, GRIS_C, GRIS_F = colors.black, colors.Color(.35, .35, .35), colors.Color(.82, .82, .82), \
        colors.Color(.94, .94, .94)
    st = {
        "marca": ParagraphStyle("marca", fontName=negrita, fontSize=9, leading=11, textColor=GRIS),
        "h0": ParagraphStyle("h0", fontName=negrita, fontSize=21, leading=25, spaceAfter=4),
        "sub": ParagraphStyle("sub", fontName=fuente, fontSize=10.5, leading=14, textColor=GRIS, spaceAfter=10),
        "h1": ParagraphStyle("h1", fontName=negrita, fontSize=13, leading=16, spaceBefore=12, spaceAfter=5),
        "p": ParagraphStyle("p", fontName=fuente, fontSize=9.5, leading=13, spaceAfter=5),
        "pc": ParagraphStyle("pc", fontName=fuente, fontSize=8.5, leading=11, textColor=GRIS, spaceAfter=4),
        "td": ParagraphStyle("td", fontName=fuente, fontSize=8, leading=10),
        "tdb": ParagraphStyle("tdb", fontName=negrita, fontSize=8, leading=10),
        "tdr": ParagraphStyle("tdr", fontName=fuente, fontSize=8, leading=10, alignment=TA_RIGHT),
        "tdrb": ParagraphStyle("tdrb", fontName=negrita, fontSize=8, leading=10, alignment=TA_RIGHT),
        "th": ParagraphStyle("th", fontName=negrita, fontSize=7.5, leading=9, textColor=NEGRO),
        "thr": ParagraphStyle("thr", fontName=negrita, fontSize=7.5, leading=9, alignment=TA_RIGHT),
        "kn": ParagraphStyle("kn", fontName=negrita, fontSize=16, leading=19),
        "kt": ParagraphStyle("kt", fontName=fuente, fontSize=8, leading=10, textColor=GRIS),
        "h1c": ParagraphStyle("h1c", fontName=negrita, fontSize=13, leading=16, spaceAfter=3),
        "pcont": ParagraphStyle("pcont", fontName=fuente, fontSize=10, leading=14),
        "li": ParagraphStyle("li", fontName=fuente, fontSize=9.5, leading=13, leftIndent=12, bulletIndent=2,
                             spaceAfter=3),
    }
    P = lambda t, s="td": Paragraph(t, st[s])        # noqa: E731
    datos_contacto = {k: v for k, v in (contacto if contacto is not None else
                                        {"tel": CONTACTO_TEL, "email": CONTACTO_EMAIL, "web": CONTACTO_WEB}).items()
                      if (v or "").strip()}
    E = escape
    info_lic = A.get("lic_info") or {}
    datos_lic = (info_lic.get("datos_hasta") or "")[:10]
    corte_lic = info_lic.get("corte") or ""
    ancho = A4[0] - 3.6 * cm
    lugar = nombre_provincia(provincia)
    periodo = f"del {fecha_corta(desde)} al {fecha_corta(hasta)}"
    emp = A["empresa"]
    if not titulo:
        titulo = (nombre_empresa(emp["nombre"]) if emp else f"{A['sectores'][0]} en la {lugar}"
                  if lugar.startswith("Región") else f"{A['sectores'][0]} en {lugar}")

    def tabla(filas, anchos, cabecera=True, resaltar=()):
        t = Table(filas, colWidths=anchos, repeatRows=1 if cabecera else 0)
        estilo = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                  ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5), ("LEFTPADDING", (0, 0), (-1, -1), 3),
                  ("RIGHTPADDING", (0, 0), (-1, -1), 3), ("LINEBELOW", (0, 1), (-1, -1), 0.25, GRIS_C)]
        if cabecera:
            estilo += [("LINEABOVE", (0, 0), (-1, 0), 1, NEGRO), ("LINEBELOW", (0, 0), (-1, 0), 0.75, NEGRO)]
        for i in resaltar:
            estilo += [("BACKGROUND", (0, i), (-1, i), GRIS_F), ("LINEABOVE", (0, i), (-1, i), 0.75, NEGRO),
                       ("LINEBELOW", (0, i), (-1, i), 0.75, NEGRO)]
        t.setStyle(TableStyle(estilo))
        return t

    def kpis(celdas):
        filas = [[[P(n, "kn"), P(t, "kt")] for n, t in celdas]]
        t = Table(filas, colWidths=[ancho / len(celdas)] * len(celdas))
        t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.75, NEGRO), ("INNERGRID", (0, 0), (-1, -1), 0.5, GRIS_C),
                               ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 6),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 7), ("LEFTPADDING", (0, 0), (-1, -1), 7)]))
        return t

    def barras(datos, alto=3.4 * cm, etiqueta_y="contratos"):
        """Columnas grises finas, una serie; etiqueta de valor solo en el máximo y en el último trimestre."""
        dw = Drawing(ancho, alto + 0.9 * cm)
        if not datos:
            return dw
        mx = max(v for _, v in datos) or 1
        izq, base = 0.9 * cm, 0.6 * cm
        hueco = (ancho - izq) / len(datos)
        bw = min(hueco * 0.55, 1.1 * cm)
        for k in (0.5, 1.0):
            y = base + alto * k
            dw.add(Line(izq, y, ancho, y, strokeColor=GRIS_C, strokeWidth=0.4))
            dw.add(String(izq - 3, y - 3, num(round(mx * k)), fontName=fuente, fontSize=6.5, fillColor=GRIS,
                          textAnchor="end"))
        dw.add(Line(izq, base, ancho, base, strokeColor=NEGRO, strokeWidth=0.6))
        i_max = max(range(len(datos)), key=lambda i: datos[i][1])
        for i, (et, v) in enumerate(datos):
            x = izq + i * hueco + (hueco - bw) / 2
            h = alto * v / mx
            dw.add(Rect(x, base, bw, h, fillColor=colors.Color(.45, .45, .45), strokeColor=None))
            dw.add(String(x + bw / 2, base - 9, et.replace("-T", " T"), fontName=fuente, fontSize=6.5,
                          fillColor=GRIS, textAnchor="middle"))
            if i in (i_max, len(datos) - 1):
                dw.add(String(x + bw / 2, base + h + 2.5, num(v), fontName=negrita, fontSize=7, fillColor=NEGRO,
                              textAnchor="middle"))
        return dw

    def pie(canvas, doc):
        canvas.saveState()
        canvas.setFont(fuente, 7.5)
        canvas.setFillColor(GRIS)
        canvas.drawString(1.8 * cm, 1.1 * cm, f"Dinero Público · Informe de mercado público · {titulo[:70]}")
        canvas.drawRightString(A4[0] - 1.8 * cm, 1.1 * cm, f"Página {doc.page}")
        canvas.setStrokeColor(GRIS_C)
        canvas.setLineWidth(0.5)
        canvas.line(1.8 * cm, 1.45 * cm, A4[0] - 1.8 * cm, 1.45 * cm)
        if muestra:
            canvas.setFont(negrita, 7.5)
            canvas.drawRightString(A4[0] - 1.8 * cm, A4[1] - 1.1 * cm, "INFORME DE MUESTRA")
        canvas.restoreState()

    def imp_m(x):     # importe con la marca si incluye contratos por su presupuesto de licitación
        return eur(x["importe"]) + (MARCA_PRES if x.get("n_pres") else "")

    def ficha_licitacion(x, o):
        """Recuadro de una licitación abierta: lo que pide y su organismo (21-12-2026)."""
        imp = _f(x.get("presupuesto"))
        cab = [P(E(bonito(x.get("titulo"), 160)), "tdb"),
               P(f"{E(bonito(x.get('organo'), 90))} · {eur(imp) + ' sin IVA' if imp else 'sin importe publicado'}")]
        req = solvencia_txt(x)
        docs = []
        url = (x.get("url") or "").replace("&amp;", "&")
        if url:
            docs.append(f'<link href="{E(url)}"><u>anuncio</u></link>')
        pl = x.get("pliegos") or {}
        if pl.get("pcap"):
            docs.append(f'<link href="{E(pl["pcap"])}"><u>pliego administrativo</u></link>')
        if pl.get("ppt"):
            docs.append(f'<link href="{E(pl["ppt"])}"><u>pliego técnico</u></link>')
        filas = [[cab, ""],
                 [P("Plazo", "tdb"), P(E(plazo_txt(x, ahora)))],
                 [P("Requisitos", "tdb"), P("<br/>".join(E(t) for t in req) if req
                                            else "El anuncio no los detalla: ver el pliego administrativo.")],
                 [P("Garantías", "tdb"), P(E(garantias_txt(x) or "No constan en el anuncio."))],
                 [P("Adjudicación", "tdb"), P(E(criterios_txt(x) or "Los criterios no constan en el anuncio."))],
                 [P("Este organismo", "tdb"), P(E(historial_txt(o)))]]
        if x.get("fondos"):
            filas.append([P("Fondos UE", "tdb"), P(E("Financiada con " + ", ".join(NOMBRE_FONDO.get(c, c)
                                                                              for c in x["fondos"])))])
        filas.append([P("Documentos", "tdb"), P(" · ".join(docs) if docs else "Ver la Plataforma de Contratación.")])
        t = Table(filas, colWidths=[2.6 * cm, ancho - 2.6 * cm])
        t.setStyle(TableStyle([("SPAN", (0, 0), (-1, 0)), ("BACKGROUND", (0, 0), (-1, 0), GRIS_F),
                               ("BOX", (0, 0), (-1, -1), 0.75, NEGRO), ("LINEBELOW", (0, 0), (-1, -2), 0.25, GRIS_C),
                               ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5), ("LEFTPADDING", (0, 0), (-1, -1), 4)]))
        return KeepTogether([t])

    def construir(n_lic, n_comp, n_org, n_propios, n_det=5):
        h = []
        h.append(P("DINERO PÚBLICO · INFORME DE MERCADO PÚBLICO", "marca"))
        h.append(Spacer(1, 4))
        h.append(P(E(titulo), "h0"))
        if emp:
            sub = (f"NIF {emp['nif']} · Sector{'es' if len(A['sectores']) > 1 else ''}: "
                   f"{E(', '.join(A['sectores']))} · {E(lugar)}")
        else:
            sub = (f"Sector{'es' if len(A['sectores']) > 1 else ''}: {E(', '.join(A['sectores']))} · "
                   f"{E(lugar)}")
        h.append(P(f"{sub}<br/>Contratos adjudicados {periodo} · Licitaciones abiertas a {fecha_larga(ahora)}"
                   + (f" (datos de PLACE del {fecha_corta(datos_lic)})" if datos_lic and datos_lic < ahora.date()
                      .isoformat() else ""), "sub"))
        ab = A["abiertas"]
        imp_ab = sum(_f(x.get("presupuesto")) for x in ab)
        h.append(kpis([
            (num(len(ab)), ("licitación abierta que encaja" if len(ab) == 1 else "licitaciones abiertas que encajan")
             + f"<br/>{eur(imp_ab)} sin IVA en juego"),
            (num(len(A["contratos"])), f"contratos adjudicados en 2 años<br/>{eur(A['importe'])}"),
            (num(len(A["ranking"])), "empresas adjudicatarias distintas<br/>(sociedades)"),
            (num(len(A["organismos"])), "organismo que ha<br/>contratado en el sector" if len(A["organismos"]) == 1
             else "organismos que han<br/>contratado en el sector"),
        ]))
        h.append(Spacer(1, 8))
        h.append(P("Lo más importante", "h1"))
        claves = []
        if ab:
            x = ab[0]
            claves.append(f"La próxima licitación que cierra es «{E(bonito(x.get('titulo'), 90))}» "
                          f"({E(bonito(x.get('organo'), 60))}), el {fecha_corta(x['fin_plazo'])}.")
        else:
            claves.append("Hoy no hay licitaciones abiertas en PLACE que encajen; el servicio de alertas avisa en "
                          "cuanto se publique una.")
        if emp:
            pos = next((a for a in A["ranking"] if a["nif"] == emp["nif"]), None)
            imp_e = sum(r["importe"] for r in emp["contratos"])
            if pos:
                claves.append(f"{E(nombre_empresa(emp['nombre']))} ha ganado {num(len(emp['contratos']))} contratos "
                              f"por {eur(imp_e)}: es la n.º {pos['puesto']} de {num(len(A['ranking']))} sociedades "
                              f"del sector por importe en la {E(lugar)}." if lugar.startswith("Región") else
                              f"{E(nombre_empresa(emp['nombre']))} ha ganado {num(len(emp['contratos']))} contratos "
                              f"por {eur(imp_e)}: puesto {pos['puesto']} de {num(len(A['ranking']))}.")
        top5 = sum(a["importe"] for a in A["ranking"][:5])
        if A["importe"] > 0 and A["ranking"]:
            claves.append(f"Las 5 primeras sociedades se llevan el {pct(top5, A['importe'])} del importe adjudicado "
                          f"en el sector.")
        if A["organismos"]:
            o = A["organismos"][0]
            claves.append(f"Organismo que más importe adjudica: {E(bonito(o['nombre'], 120))} "
                          f"({plural(o['n'], 'contrato', 'contratos')} por {eur(o['importe'])}).")
            o2 = max(A["organismos"], key=lambda o: o["n"])
            if o2 is not o:
                claves.append(f"Organismo que más contratos firma: {E(bonito(o2['nombre'], 80))} "
                              f"({plural(o2['n'], 'contrato', 'contratos')} con "
                              f"{plural(len(o2['empresas']), 'empresa distinta', 'empresas distintas')}).")
        fa = A.get("fallidas") or {}
        if fa.get("n"):
            claves.append(f"{plural(fa['n'], 'licitación del sector quedó', 'licitaciones del sector quedaron')} sin "
                          f"contrato ({motivos_txt(fa['motivos'])}) por {eur(fa['presupuesto'])} de presupuesto: no "
                          f"se cuentan como contratos adjudicados.")
        apt = A.get("aparte") or {}
        if apt:
            n_ap = sum(v["n"] for v in apt.values())
            imp_ap = sum(v["importe"] for b, v in apt.items() if b not in RIMP.BLOQUES_REPETICION)
            claves.append(f"{plural(n_ap, 'contrato del sector no se suma', 'contratos del sector no se suman')} al "
                          f"importe adjudicado ({texto_aparte(apt)})"
                          + (f": {eur(imp_ap)} que no son gasto" if imp_ap else "") + ".")
        tot = A["n_formales"] + A["n_menores"]
        if tot:
            claves.append(f"El {pct(A['n_menores'], tot)} de los contratos son menores (adjudicación directa, sin "
                          f"licitación abierta): conviene darse a conocer en los organismos que más compran.")
        if A.get("baja_sector") is not None:
            claves.append(f"Baja mediana en el sector: los contratos formales se adjudican un "
                          f"{num_dec(round(A['baja_sector'] * 100, 1))} % por debajo del presupuesto base de licitación "
                          f"(mediana de {num(A['n_bajas'])} contratos con los dos importes publicados).")
        fu = A.get("fondos_ue") or {}
        if fu.get("n"):
            claves.append(f"{plural(fu['n'], 'contrato del sector lleva', 'contratos del sector llevan')} fondos "
                          f"europeos ({eur(fu['importe'])}): ver el apartado de fondos.")
        subv = A.get("subvenciones")
        if subv:
            claves.append(f"Hay {plural(len(subv), 'subvención abierta', 'subvenciones abiertas')} a las que pueden "
                          f"optar pymes y autónomos {E(de_lugar(lugar))} en este sector o en cualquiera "
                          f"({eur(sum(x['importe'] for x in subv))} de presupuesto): ver el apartado final.")
        for c in claves:
            h.append(Paragraph(c, st["li"], bulletText="•"))

        # 1. licitaciones abiertas
        h.append(P("1. Licitaciones abiertas que le encajan", "h1"))
        if ab:
            h.append(P(f"Publicadas en la Plataforma de Contratación del Sector Público con el plazo abierto hoy"
                       + (" (también las de las plataformas autonómicas que la Plataforma recoge)"
                          if any((x.get("fuente") or "") == "1044" for x in ab) else "")
                       + f", {E(en_lugar(lugar))}, {'de los sectores' if len(A['sectores']) > 1 else 'del sector'} "
                       f"{E(', '.join(A['sectores']))}. Ordenadas por fecha de cierre. Importe de licitación sin IVA."
                       + (f" Solo las que cierran a partir del {fecha_corta(corte_lic)}: las que cierran antes no dan "
                          f"tiempo a preparar una oferta." if corte_lic and corte_lic[:10] > ahora.date().isoformat()
                          else ""), "pc"))
            filas = [[P("Cierra", "th"), P("Objeto y organismo", "th"), P("Importe", "thr"), P("Requisitos", "th")]]
            for x in ab[:n_lic]:
                url = (x.get("url") or "").replace("&amp;", "&")
                obj = f"<b>{E(bonito(x.get('titulo'), 120))}</b><br/>{E(bonito(x.get('organo'), 80))}"
                if url:
                    obj += f' · <link href="{E(url)}"><u>ver anuncio</u></link>'
                filas.append([P(fecha_corta(x["fin_plazo"]) + "<br/>" + x["fin_plazo"][11:16]), P(obj),
                              P(eur(_f(x.get("presupuesto"))) if _f(x.get("presupuesto")) else "Sin importe", "tdr"), P(E(requisitos_txt(x)))])
            h.append(tabla(filas, [1.7 * cm, ancho - 7.4 * cm, 2.4 * cm, 3.3 * cm]))
            if len(ab) > n_lic:
                h.append(P(f"Y {len(ab) - n_lic} más. El servicio completo las envía todas por correo, con aviso de las "
                           f"nuevas.", "pc"))
        else:
            h.append(P("No hay licitaciones abiertas que encajen en este momento.", "p"))

        # 2. antes de presentarse (21-12-2026): lo que pide cada una y lo que ha pasado en su organismo
        sec = 2
        if ab and n_det:
            hist = A.get("historial") or [None] * len(ab)
            h.append(CondPageBreak(7 * cm))
            h.append(P(f"{sec}. Antes de presentarse: " + ("la que cierra antes, en detalle" if min(n_det, len(ab)) == 1
                       else f"las {min(n_det, len(ab))} que cierran antes, en detalle"), "h1"))
            h.append(P("Plazo, requisitos, garantías y criterios, tal como los publica el anuncio de licitación; y lo "
                       "que ha pasado en ese organismo en los dos últimos años: cuántos contratos del sector ha "
                       "adjudicado, la sociedad que más le gana y la baja mediana (cuánto por debajo del presupuesto "
                       "base de licitación se adjudica). Lo que manda es el pliego: compruébelo antes de presentarse.", "pc"))
            for x, o in list(zip(ab, hist))[:n_det]:
                h.append(ficha_licitacion(x, o))
                h.append(Spacer(1, 5))
            sec += 1

        # contratos de la empresa
        if emp:
            h.append(CondPageBreak(6 * cm))
            h.append(P(f"{sec}. Contratos ganados por {E(nombre_empresa(emp['nombre']))}", "h1"))
            cs = emp["contratos"]
            orgs = collections.Counter(r["organismo"] for r in cs)
            h.append(P(f"{num(len(cs))} contratos {periodo} por {eur(sum(r['importe'] for r in cs))} "
                       f"({sum(1 for r in cs if r['tipo'] == 'formal')} formales y "
                       f"{sum(1 for r in cs if r['tipo'] == 'menor')} menores). Clientes principales: "
                       + "; ".join(f"{E(bonito(o, 60))} ({n})" for o, n in orgs.most_common(3)) + ".", "p"))
            filas = [[P("Fecha", "th"), P("Objeto", "th"), P("Organismo", "th"), P("Tipo", "th"),
                      P("Importe", "thr")]]
            for r in sorted(cs, key=lambda r: -r["importe"])[:n_propios]:
                filas.append([P(fecha_corta(r["fecha"])), P(E(bonito(r["texto"], 95))),
                              P(E(bonito(r["organismo"], 45))), P("Formal" if r["tipo"] == "formal" else "Menor"),
                              P((eur(r["importe"]) + (MARCA_PRES if es_presupuesto(r) else "")) if r["importe"]
                                else "s/d", "tdr")])
            h.append(tabla(filas, [1.7 * cm, ancho - 9.6 * cm, 4.4 * cm, 1.2 * cm, 2.3 * cm]))
            hay = any(es_presupuesto(r) for r in sorted(cs, key=lambda r: -r["importe"])[:n_propios])
            h.append(P(f"Los {min(n_propios, len(cs))} de mayor importe. {NOTA_ANIOS}"
                       + (f" {MARCA_PRES} Importe = presupuesto de licitación: la fuente no publica lo adjudicado."
                          if hay else ""), "pc"))

        # competidores
        n_sec = sec + 1 if emp else sec
        h.append(CondPageBreak(7 * cm))
        h.append(P(f"{n_sec}. {'Sus competidores' if emp else 'Quién gana en el sector'}: principales adjudicatarias",
                   "h1"))
        h.append(P(f"Sociedades que más importe han ganado en el sector {E(en_lugar(lugar))} {periodo}. "
                   f"Cuota = parte del importe adjudicado en el sector. {NOTA_ANIOS}", "pc"))
        filas = [[P("#", "th"), P("Empresa", "th"), P("NIF", "th"), P("Contratos", "thr"), P("Importe", "thr"),
                  P("Cuota", "thr"), P("Organismo principal", "th")]]
        resaltar = []
        lista = A["ranking"][:n_comp]
        if emp and not any(a["nif"] == emp["nif"] for a in lista):
            lista = lista + [a for a in A["ranking"] if a["nif"] == emp["nif"]]
        for a in lista:
            yo = emp and a["nif"] == emp["nif"]
            s = "tdb" if yo else "td"
            filas.append([P(str(a["puesto"]), s), P(E(nombre_empresa(a["nombre"], 48)), s), P(a["nif"] or "—", s),
                          P(num(a["n"]), "tdrb" if yo else "tdr"), P(imp_m(a), "tdrb" if yo else "tdr"),
                          P(pct(a["importe"], A["importe"]), "tdrb" if yo else "tdr"),
                          P(E(bonito(a["org"].most_common(1)[0][0], 40)), s)])
            if yo:
                resaltar.append(len(filas) - 1)
        if A["otros"]["n"]:
            filas.append([P(""), P("<i>Autónomos, personas físicas y adjudicatarias sin NIF publicado "
                                     "(no se identifican)</i>"), P(""),
                          P(num(A["otros"]["n"]), "tdr"), P(imp_m(A["otros"]), "tdr"),
                          P(pct(A["otros"]["importe"], A["importe"]), "tdr"), P("")])
        en = A.get("entidades") or {}
        if en.get("n"):
            filas.append([P(""), P("<i>UTE, asociaciones y otras entidades (no se identifican)</i>"), P(""),
                          P(num(en["n"]), "tdr"), P(imp_m(en), "tdr"),
                          P(pct(en["importe"], A["importe"]), "tdr"), P("")])
        va = A.get("varias") or {}
        if va.get("n"):
            filas.append([P(""), P("<i>Varias empresas (la fuente no dice cuánto lleva cada una)</i>"), P(""),
                          P(num(va["n"]), "tdr"), P(imp_m(va), "tdr"),
                          P(pct(va["importe"], A["importe"]), "tdr"), P("")])
        if A["sin_adj"]["n"]:
            filas.append([P(""), P("<i>Adjudicatario no publicado por la fuente</i>"), P(""),
                          P(num(A["sin_adj"]["n"]), "tdr"), P(imp_m(A["sin_adj"]), "tdr"),
                          P(pct(A["sin_adj"]["importe"], A["importe"]), "tdr"), P("")])
        h.append(tabla(filas, [0.7 * cm, ancho - 13.0 * cm, 1.9 * cm, 1.5 * cm, 2.5 * cm, 1.3 * cm, 5.1 * cm],
                       resaltar=resaltar))
        mas = A["ranking_n"][:3]
        if mas:
            h.append(P("Las que más contratos firman (más presencia, aunque sean pequeños): "
                       + "; ".join(f"{E(nombre_empresa(a['nombre'], 40))} ({num(a['n'])})" for a in mas) + ".", "pc"))
        nota = []
        if any(x.get("n_pres") for x in lista + [A["otros"], A["sin_adj"], A.get("varias") or {}] if x.get("n")):
            nota.append(NOTA_PRES)
        if A["sin_adj"]["n"]:
            nota.append("«Adjudicatario no publicado por la fuente»: contratos que la fuente da por adjudicados sin "
                        "decir a quién.")
        if fa.get("n"):
            nota.append(f"No están en la tabla {plural(fa['n'], 'licitación', 'licitaciones')} del sector que "
                        f"quedaron sin contrato ({motivos_txt(fa['motivos'])}; {eur(fa['presupuesto'])} de "
                        f"presupuesto): no hubo adjudicatario porque no hubo contrato.")
        if nota:
            h.append(P(" ".join(nota), "pc"))

        # 4. organismos
        h.append(CondPageBreak(7 * cm))
        h.append(P(f"{n_sec + 1}. Organismos que más contratan en el sector", "h1"))
        filas = [[P("Organismo", "th"), P("Contratos<br/>(form./men.)", "thr"), P("Importe", "thr"),
                  P("Empresas", "thr"), P("Baja<br/>mediana", "thr"), P("La que más le gana", "th")]]
        for o in A["organismos"][:n_org]:
            g = o.get("ganador")
            filas.append([P(E(bonito(o["nombre"], 70))), P(f"{num(o['n'])}<br/>({o['formales']}/{o['menores']})", "tdr"),
                          P(imp_m(o), "tdr"), P(num(len(o["empresas"])), "tdr"),
                          P(f"{num_dec(round(o['baja_med'] * 100, 1))} %" if o.get("baja_med") is not None else "—",
                            "tdr"),
                          P(f"{E(nombre_empresa(g[0], 34))} ({g[2]})" if g else "—")])
        h.append(tabla(filas, [ancho - 12.3 * cm, 1.9 * cm, 2.4 * cm, 1.5 * cm, 1.5 * cm, 5.0 * cm]))
        h.append(P("«Empresas» = adjudicatarias distintas de ese organismo en el sector (cuantas menos, más difícil "
                   "entrar; cuantas más, más abierto). «Baja mediana»: cuánto por debajo del presupuesto base de licitación "
                   f"se adjudica, en los contratos formales de la Plataforma que publican los dos importes (al menos "
                   f"{MIN_BAJAS}). «La que más le gana»: la sociedad con más contratos del sector en ese organismo "
                   "(entre paréntesis, cuántos; solo si son dos o más). " + NOTA_ANIOS
                   + (" " + NOTA_PRES if any(o["n_pres"] for o in A["organismos"][:n_org]) else ""), "pc"))

        # 5. cuándo y cuánto
        bloque = [P(f"{n_sec + 2}. Cuándo y de qué tamaño se contrata", "h1"),
                  P("Contratos adjudicados por trimestre (solo trimestres completos)", "tdb"), Spacer(1, 2), barras(A["trimestres"]),
                  P("El último trimestre puede salir bajo: algunas fuentes publican los contratos con semanas de "
                    "retraso.", "pc")]
        filas = [[P("Tamaño del contrato", "th"), P("Contratos", "thr"), P("% contratos", "thr"), P("Importe", "thr"),
                  P("% importe", "thr")]]
        n_ci = sum(n for _, n, _ in A["tamanos"]) or 1
        i_ci = sum(i for _, _, i in A["tamanos"]) or 1
        for t, n, i in A["tamanos"]:
            filas.append([P(t), P(num(n), "tdr"), P(pct(n, n_ci), "tdr"), P(eur(i), "tdr"), P(pct(i, i_ci), "tdr")])
        bloque += [Spacer(1, 6), tabla(filas, [ancho - 10 * cm, 2.5 * cm, 2.5 * cm, 2.5 * cm, 2.5 * cm])]
        h.append(KeepTogether(bloque))

        # 6. subvenciones abiertas (02-12-2026)
        subv = A.get("subvenciones")
        if subv is not None:
            h.append(CondPageBreak(6 * cm))
            h.append(P(f"{n_sec + 3}. Subvenciones abiertas para pymes y autónomos", "h1"))
            if subv:
                h.append(P(f"Convocatorias de la Base de Datos Nacional de Subvenciones con el plazo abierto hoy, de "
                           f"organismos {E(de_lugar(lugar))} o de ámbito estatal o autonómico que la incluyen, "
                           f"para pymes y "
                           f"autónomos, del sector o de cualquier sector. Ordenadas por fecha de cierre.", "pc"))
                filas = [[P("Cierra", "th"), P("Convocatoria", "th"), P("Presupuesto", "thr")]]
                for x in subv[:n_subv]:
                    obj = f"<b>{E(bonito(titulo_subvencion(x['titulo']), 130))}</b><br/>{E(corto(x['detalle'], 110))}"
                    if x.get("mrr"):
                        obj += " · <b>Plan de Recuperación</b>"
                    if x["url"]:
                        obj += f' · <link href="{E(x["url"])}"><u>ver convocatoria</u></link>'
                    filas.append([P(fecha_corta(x["fin"]) if x["fin"] else E(x["plazo"][:20])), P(obj),
                                  P(eur(x["importe"]) if x["importe"] else "Sin importe", "tdr")])
                h.append(tabla(filas, [1.9 * cm, ancho - 4.5 * cm, 2.6 * cm]))
                if len(subv) > n_subv:
                    h.append(P(f"Y {len(subv) - n_subv} más en dinero-publico.com/convocatorias.", "pc"))
            else:
                h.append(P("Hoy no hay subvenciones abiertas para pymes y autónomos de este sector en la provincia.",
                           "p"))

        # fondos europeos (21-12-2026)
        fu = A.get("fondos_ue") or {}
        if fu:
            h.append(CondPageBreak(6 * cm))
            h.append(P(f"{n_sec + (4 if subv is not None else 3)}. Fondos europeos y Plan de Recuperación", "h1"))
            if fu.get("n"):
                h.append(P(f"{plural(fu['n'], 'contrato', 'contratos')} del sector {E(en_lugar(lugar))} {periodo} "
                           f"declaran financiación europea ({eur(fu['importe'])}), de "
                           f"{plural(fu['n_place'], 'contrato formal', 'contratos formales')} de la Plataforma. "
                           "Es dinero que llega con plazos de ejecución y justificación propios: los organismos que lo "
                           "reciben suelen licitar más y con prisa.", "p"))
                filas = [[P("Fondo", "th"), P("Contratos", "thr"), P("Importe", "thr")]]
                for cod, v in fu["por_fondo"]:
                    filas.append([P(E(NOMBRE_FONDO.get(cod, cod))), P(num(v["n"]), "tdr"), P(eur(v["importe"]), "tdr")])
                h.append(tabla(filas, [ancho - 5.0 * cm, 2.2 * cm, 2.8 * cm]))
            else:
                h.append(P(f"Ningún contrato formal del sector {E(en_lugar(lugar))} {periodo} declara financiación "
                           f"europea en la Plataforma ({plural(fu.get('n_place', 0), 'contrato formal', 'contratos formales')} "
                           "mirados).", "p"))
            fab = fu.get("abiertas") or []
            if fab:
                h.append(P(f"{plural(len(fab), 'licitación abierta de las de este informe está', 'licitaciones abiertas de las de este informe están')} "
                           "financiada con fondos europeos: "
                           + "; ".join(f"«{E(bonito(x.get('titulo'), 70))}» ({E(', '.join(NOMBRE_FONDO.get(c, c) for c in x['fondos']))})"
                                       for x in fab[:4]) + ("…" if len(fab) > 4 else "."), "p"))
            n_mrr = sum(1 for x in subv or [] if x.get("mrr"))
            if n_mrr:
                h.append(P(f"{plural(n_mrr, 'subvención abierta del apartado anterior es', 'subvenciones abiertas del apartado anterior son')} "
                           "del Plan de Recuperación (marca de la BDNS).", "p"))
            h.append(P("Fuente: la marca de financiación europea que pone el órgano de contratación en la Plataforma "
                       "de Contratación del Sector Público (las plataformas autonómicas y los contratos menores no la "
                       "publican, así que puede haber más) y la Base de Datos Nacional de Subvenciones. El detalle "
                       "por provincia, en dinero-publico.com/fondos-ue.", "pc"))

        # método y servicio
        h.append(CondPageBreak(8 * cm))
        h.append(P("Qué incluye el servicio", "h1"))
        for t in ("<b>Alertas de licitaciones</b>: cada día, las licitaciones nuevas que encajan con su empresa "
                  "(sector, provincias, tamaño, clasificación), separadas en «puede optar», «revise el pliego» y "
                  "«solo en UTE».",
                  "<b>Informe a medida</b> como este, con su empresa, sus competidores y los organismos que le "
                  "interesan, actualizado cuando lo necesite.",
                  "<b>Seguimiento de competidores y organismos</b>: qué ganan, cuándo y por cuánto."):
            h.append(Paragraph(t, st["li"], bulletText="•"))
        h.append(P("Cómo se ha hecho", "h1"))
        h.append(P(
            "Fuentes públicas: Plataforma de Contratación del Sector Público (licitaciones y contratos formales), "
            + fuentes_autonomicas(provincia) + "los contratos menores que publican los ayuntamientos y la propia "
            "Plataforma. Contratos: los que Dinero Público tiene de organismos de la provincia "
            f"{periodo}; un contrato menor publicado en dos fuentes cuenta una vez. Importes: el adjudicado que "
            "publica cada fuente (con o sin IVA según la fuente); algunos menores se publican sin importe; si un mismo "
            "expediente figura con el mismo importe para varias empresas (acuerdos marco), se reparte entre ellas; "
            "un contrato publicado dos veces cuenta una. Cada importe es el total del contrato, todos sus años: un "
            "contrato de varios años (por ejemplo, una recogida de residuos y limpieza viaria) no se divide "
            "por año. "
            + (f"En {plural(A['presupuesto']['n'], 'contrato', 'contratos')} ({eur(A['presupuesto']['importe'])}) "
               f"el importe es el presupuesto de licitación, porque la fuente no publica lo adjudicado; en las tablas "
               f"van marcados con {MARCA_PRES}. " if (A.get("presupuesto") or {}).get("n") else "")
            + "Las licitaciones desiertas, desistidas o con renuncia no son "
            "contratos y no se suman. Tampoco se suman, porque no son gasto o ya están contados, las ventas y "
            "cesiones de bienes, los techos de gasto de los acuerdos marco, sistemas dinámicos y adhesiones a "
            "centrales de compras (el gasto son los contratos basados en ellos), las concesiones cuyo importe es lo "
            "que facturará el concesionario a los usuarios y los contratos publicados dos veces; un contrato "
            "adjudicado a varias empresas sin reparto publicado no se atribuye a ninguna. Las consejerías que han cambiado de nombre se agrupan con el nombre actual. "
            "El sector "
            "sale del código CPV y, si no lo hay, del objeto del contrato. Licitaciones abiertas: las publicadas en "
            "la Plataforma con el plazo abierto en la fecha del informe"
            + (f", según los datos de la Plataforma del {fecha_corta(datos_lic)}" if datos_lic else "")
            + " (no incluye las que un organismo publique "
            "solo en su propio perfil). Solo se identifican personas jurídicas; los contratos de autónomos y "
            "personas físicas, de UTE y de otras entidades se cuentan sin nombre. Plazo, requisitos, garantías y "
            "criterios de adjudicación: los del anuncio de la Plataforma; los porcentajes de los criterios solo se "
            "dan cuando sus pesos suman 100. Baja: 1 − adjudicado / presupuesto base de licitación, ambos sin IVA, en "
            "contratos formales de la Plataforma de una sola adjudicataria y sin lotes; se descartan las que salen "
            f"por encima del {num_dec(BAJA_MAX * 100)} %, casi siempre errores de la fuente. Compruebe siempre los "
            "pliegos en el anuncio oficial antes de presentarse." + (" Subvenciones: las convocatorias de la Base de Datos Nacional de Subvenciones (BDNS) "
                              "con plazo abierto en la fecha del informe, tal como las recoge Dinero Público; lea "
                              "siempre las bases en la convocatoria oficial." if A.get("subvenciones") is not None
                              else ""), "pc"))
        h.append(P(f"Elaborado por Dinero Público el {fecha_larga(ahora)}.", "pc"))
        if datos_contacto:
            h.append(Spacer(1, 10))
            h.append(recuadro_contacto())
        return h

    def recuadro_contacto():
        """«¿Quiere este informe para su empresa?»: borde negro, sin color, sin precios. No se parte entre páginas."""
        lineas = []
        if datos_contacto.get("tel"):
            lineas.append(f"Teléfono: <b>{E(datos_contacto['tel'])}</b>")
        if datos_contacto.get("email"):
            mail = E(datos_contacto["email"])
            lineas.append(f'Correo: <b><link href="mailto:{mail}">{mail}</link></b>')
        if datos_contacto.get("web"):
            web = E(datos_contacto["web"])
            url = web if web.startswith("http") else "https://" + web
            lineas.append(f'Web: <b><link href="{url}">{web}</link></b>')
        celda = [P("¿Quiere este informe para su empresa?", "h1c"),
                 P("Lo preparamos con sus datos, sus competidores y los organismos que le interesan.", "p"),
                 P(" · ".join(lineas), "pcont")]
        t = Table([[celda]], colWidths=[ancho])
        t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1.2, NEGRO), ("BACKGROUND", (0, 0), (-1, -1), GRIS_F),
                               ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
                               ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10)]))
        return KeepTogether([t])

    import io

    class Doc(SimpleDocTemplate):
        paginas = 0

        def afterPage(self):
            Doc.paginas = self.page

    # se recorta de menos importante a más hasta caber en max_paginas
    n_lic, n_comp, n_org, n_propios = 15, 12, 10, 10
    n_subv, n_det = 10, 5
    delante = []
    if pagina1 is not None:
        try:
            from . import informe_pagina1 as P1
        except ImportError:
            import informe_pagina1 as P1
        from reportlab.platypus import PageBreak
        # la primera página es UNA: se quitan filas hasta que cabe
        for n_v, n_g in ((6, 5), (5, 5), (4, 5), (4, 4), (3, 4), (3, 3), (2, 3)):
            hacer = lambda: P1.flujo(A, provincia, desde, hasta, ahora, titulo, n_vencen=n_v, n_ganan=n_g, **pagina1)  # noqa
            Doc(io.BytesIO(), pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.6 * cm,
                bottomMargin=1.8 * cm).build(hacer())
            if Doc.paginas == 1:
                break
        delante = [hacer, PageBreak]
        max_paginas += 1
    while True:
        buf = io.BytesIO()
        doc = Doc(buf, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.6 * cm,
                  bottomMargin=1.8 * cm, title=f"Informe de mercado público - {titulo}", author="Dinero Público")
        doc.build((delante[0]() + [delante[1]()] if delante else [])
                  + construir(n_lic, n_comp, n_org, n_propios, n_det), onFirstPage=pie, onLaterPages=pie)
        if Doc.paginas <= max_paginas or n_lic <= 6 and n_det <= 2:
            break
        if n_det > 2:            # primero, menos fichas en detalle (la tabla del apartado 1 las tiene todas)
            n_det -= 1
            continue
        n_lic, n_comp, n_org, n_propios = n_lic - 3, max(8, n_comp - 1), max(6, n_org - 1), max(6, n_propios - 1)
        n_subv = max(5, n_subv - 2)
    with open(ruta, "wb") as f:
        f.write(buf.getvalue())
    return Doc.paginas, min(n_lic, len(A["abiertas"]))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db")
    ap.add_argument("--zip", action="append", default=[])
    ap.add_argument("--licitaciones-db", help="licitaciones abiertas de la tabla de una copia de cache.db (PLACE y "
                    "plataformas autonómicas, sin repetidas), en vez de los ZIP")
    ap.add_argument("--nif")
    ap.add_argument("--sector")
    ap.add_argument("--cpv", help="código CPV (o su principio, p. ej. 45 o 909): el sector es el que le corresponde")
    ap.add_argument("--sin-subvenciones", action="store_true", help="no pedir las subvenciones a la web pública")
    ap.add_argument("--margen-dias", type=float, default=2,
                    help="no enseñar las licitaciones que cierran antes de este número de días (por defecto 2)")
    ap.add_argument("--web-subvenciones", default=WEB_SUBVENCIONES)
    ap.add_argument("--provincia", default="murcia")
    ap.add_argument("--desde")
    ap.add_argument("--hasta", help="último día de contratos (por defecto, el día de la copia o hoy)")
    ap.add_argument("--salida")
    ap.add_argument("--titulo")
    ap.add_argument("--contacto-tel", default=CONTACTO_TEL, help="teléfono del recuadro final (no se guarda en el repo)")
    ap.add_argument("--contacto-email", default=CONTACTO_EMAIL)
    ap.add_argument("--contacto-web", default=CONTACTO_WEB)
    ap.add_argument("--sectores", action="store_true")
    ap.add_argument("--sin-reglas", action="store_true",
                    help="no aplicar las reglas de importes R1-R8 (como antes del 10-12-2026; para comparar)")
    a = ap.parse_args(argv)
    if a.sectores:
        print("\n".join(NOMBRES_SECTOR))
        return
    if a.cpv and not a.sector:
        a.sector = sector_por_cpv(re.sub(r"\D", "", a.cpv))
        if not a.sector:
            ap.error(f"el CPV {a.cpv} no corresponde a ningún sector (ver --sectores)")
    if not (a.db and a.salida and (a.nif or a.sector)):
        ap.error("hacen falta --db, --salida y --nif, --sector o --cpv")
    ahora = datetime.now()
    hasta = a.hasta or date.fromtimestamp(os.path.getmtime(a.db)).isoformat()
    desde = a.desde or f"{int(hasta[:4]) - 2}{hasta[4:]}"
    contratos = cargar_contratos(a.db, a.provincia, desde, hasta, reglas=not a.sin_reglas)
    info = {}
    if a.licitaciones_db:
        lic = cargar_licitaciones_db(a.licitaciones_db, a.provincia, ahora, margen_dias=a.margen_dias, info=info)
    else:
        lic = cargar_licitaciones(a.zip, a.provincia, ahora, margen_dias=a.margen_dias, info=info) if a.zip else []
    A = analizar(contratos, lic, sector=a.sector, nif=a.nif)   # con --nif, --sector fija el sector
    if a.zip or a.licitaciones_db:
        A["lic_info"] = info
        dh = (info.get("datos_hasta") or "")[:10]
        if dh and (ahora.date() - date.fromisoformat(dh)).days > 1:
            print(f"  AVISO: los ZIP de PLACE llegan al {fecha_corta(dh)}; lo publicado o anulado después no sale. "
                  f"Para enseñarlo, bajar los ZIP del día y regenerar.", flush=True)
    if not a.sin_subvenciones:
        division = division_de(A["sectores"])
        A["subvenciones"] = (cargar_subvenciones_db(a.licitaciones_db, a.provincia, division, ahora.date().isoformat())
                             if a.licitaciones_db else cargar_subvenciones(a.provincia, division, a.web_subvenciones))
    paginas, mostradas = informe_pdf(a.salida, A, a.provincia, desde, hasta, ahora, titulo=a.titulo,
                                     contacto={"tel": a.contacto_tel, "email": a.contacto_email,
                                               "web": a.contacto_web})
    print(f"{a.salida}: {paginas} páginas; {len(A['abiertas'])} licitaciones abiertas ({mostradas} en el PDF); "
          f"{len(A['contratos'])} contratos; {len(A['ranking'])} sociedades; sectores {A['sectores']}; "
          f"subvenciones {len(A.get('subvenciones') or [])}")


if __name__ == "__main__":
    main()
