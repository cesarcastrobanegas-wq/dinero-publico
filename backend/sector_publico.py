# encoding: utf-8
"""Sector público no municipal (bloque a del informe de viabilidad, 03-12-2026): contratos menores y formales de la
Plataforma de Contratación del Sector Público (PLACE) de los órganos que NO son ayuntamientos: Administración General
del Estado, comunidades y ciudades autónomas, universidades, servicios de salud, empresas públicas, fundaciones,
consorcios, diputaciones, mancomunidades, entidades locales menores...

Lo usan el generador (generar_sector_publico_place.py, en local) y la web (app.py, fichas /sector-publico). Nada de
esto toca las tablas municipales (cache.db): su base es aparte, sector_publico.db en DATA_DIR.

Reglas:
- Qué entra: toda entrada del feed que el importador municipal NO se queda. El municipal solo acepta lo que cuelga de
  «Ayuntamientos» en la jerarquía oficial y no es una entidad local no municipal (ELM, mancomunidad, consorcio,
  comarca o DIR3 L02-L09, ver es_no_municipal en actualizar_contratos_menores_place.py). Aquí entra exactamente el
  resto, así que un contrato no puede salir a la vez en una ficha de municipio y en una de órgano.
- Órgano: el «órgano de contratación» de cada contrato, con su DIR3 (o su NIF, o su nombre y jerarquía si no hay) y
  la JERARQUÍA OFICIAL que trae el propio contrato (ParentLocatedParty, de dentro afuera hasta «Sector Público»).
  Nivel = el segundo escalón empezando por arriba (Estado, comunidades, entidades locales u otras entidades).
  Comunidad: la que nombre la jerarquía; si no la nombra, la del código postal del órgano. Provincia: la del código
  postal (un ministerio con sede en Madrid cuelga de Madrid).
- Personas físicas (misma regla del PR #98): un adjudicatario con NIF de persona jurídica (A, B, C, D, E, F, G, H, J,
  N, P, Q, R, S, U, V, W) se guarda con nombre y NIF. Con DNI/NIE (o K/L/M, o NIF enmascarado) NO se guarda ni el nombre
  ni el NIF: solo que es una persona física. Sin NIF, el nombre solo se guarda si tiene forma de entidad (S.L., S.A.,
  fundación, universidad, ayuntamiento...); si no, como persona física. Nunca se escribe en disco el dato descartado.
- Alcance: el mismo de 5 años móviles (alcance.alcance_desde).
"""
import hashlib
import json
import re
import sqlite3
import unicodedata

# ── Niveles (segundo escalón de la jerarquía oficial) ─────────────────────────────────────────────────────────────
NIVELES = {"administracion general del estado": "estado", "comunidades y ciudades autonomas": "comunidad",
           "entidades locales": "local", "otras entidades del sector publico": "otras"}
NIVEL_LABEL = {"estado": "Administración General del Estado", "comunidad": "Comunidades y ciudades autónomas",
               "local": "Entidades locales (no municipales)", "otras": "Otras entidades del sector público",
               "": "Sin clasificar"}

# ── Provincias por las 2 primeras cifras del código postal: (clave de provincia de la app, nombre, comunidad) ───────
# Las claves son las de PROVINCIA_LABEL / COMUNIDAD_AUTONOMA_LABEL de app.py (Álava, Gipuzkoa y Bizkaia van juntas
# en «pais_vasco», como en el resto de la web).
PROVINCIAS_CP = {
    "01": ("pais_vasco", "Araba/Álava", "pais_vasco"), "02": ("albacete", "Albacete", "castilla_la_mancha"),
    "03": ("alicante", "Alicante", "valenciana"), "04": ("almeria", "Almería", "andalucia"),
    "05": ("avila", "Ávila", "castilla_y_leon"), "06": ("badajoz", "Badajoz", "extremadura"),
    "07": ("baleares", "Illes Balears", "baleares"), "08": ("barcelona", "Barcelona", "cataluna"),
    "09": ("burgos", "Burgos", "castilla_y_leon"), "10": ("caceres", "Cáceres", "extremadura"),
    "11": ("cadiz", "Cádiz", "andalucia"), "12": ("castellon", "Castellón", "valenciana"),
    "13": ("ciudad_real", "Ciudad Real", "castilla_la_mancha"), "14": ("cordoba", "Córdoba", "andalucia"),
    "15": ("a_coruna", "A Coruña", "galicia"), "16": ("cuenca", "Cuenca", "castilla_la_mancha"),
    "17": ("girona", "Girona", "cataluna"), "18": ("granada", "Granada", "andalucia"),
    "19": ("guadalajara", "Guadalajara", "castilla_la_mancha"), "20": ("pais_vasco", "Gipuzkoa", "pais_vasco"),
    "21": ("huelva", "Huelva", "andalucia"), "22": ("huesca", "Huesca", "aragon"),
    "23": ("jaen", "Jaén", "andalucia"), "24": ("leon", "León", "castilla_y_leon"),
    "25": ("lleida", "Lleida", "cataluna"), "26": ("la_rioja", "La Rioja", "la_rioja"),
    "27": ("lugo", "Lugo", "galicia"), "28": ("madrid", "Madrid", "madrid"),
    "29": ("malaga", "Málaga", "andalucia"), "30": ("murcia", "Murcia", "murcia"),
    "31": ("navarra", "Navarra", "navarra"), "32": ("ourense", "Ourense", "galicia"),
    "33": ("asturias", "Asturias", "asturias"), "34": ("palencia", "Palencia", "castilla_y_leon"),
    "35": ("las_palmas", "Las Palmas", "canarias"), "36": ("pontevedra", "Pontevedra", "galicia"),
    "37": ("salamanca", "Salamanca", "castilla_y_leon"), "38": ("santa_cruz_tenerife", "Santa Cruz de Tenerife", "canarias"),
    "39": ("cantabria", "Cantabria", "cantabria"), "40": ("segovia", "Segovia", "castilla_y_leon"),
    "41": ("sevilla", "Sevilla", "andalucia"), "42": ("soria", "Soria", "castilla_y_leon"),
    "43": ("tarragona", "Tarragona", "cataluna"), "44": ("teruel", "Teruel", "aragon"),
    "45": ("toledo", "Toledo", "castilla_la_mancha"), "46": ("valencia", "Valencia", "valenciana"),
    "47": ("valladolid", "Valladolid", "castilla_y_leon"), "48": ("pais_vasco", "Bizkaia", "pais_vasco"),
    "49": ("zamora", "Zamora", "castilla_y_leon"), "50": ("zaragoza", "Zaragoza", "aragon"),
    "51": ("ceuta", "Ceuta", "ceuta"), "52": ("melilla", "Melilla", "melilla"),
}
COMUNIDAD_LABEL = {"murcia": "Región de Murcia", "cataluna": "Cataluña", "valenciana": "Comunitat Valenciana",
                   "andalucia": "Andalucía", "pais_vasco": "País Vasco", "ceuta": "Ciudad Autónoma de Ceuta",
                   "melilla": "Ciudad Autónoma de Melilla", "canarias": "Canarias", "baleares": "Illes Balears",
                   "cantabria": "Cantabria", "la_rioja": "La Rioja", "madrid": "Comunidad de Madrid",
                   "asturias": "Principado de Asturias", "extremadura": "Extremadura", "aragon": "Aragón",
                   "galicia": "Galicia", "castilla_y_leon": "Castilla y León",
                   "castilla_la_mancha": "Castilla-La Mancha", "navarra": "Comunidad Foral de Navarra"}
PROVINCIA_LABEL = {v[0]: ("País Vasco" if v[0] == "pais_vasco" else v[1]) for v in PROVINCIAS_CP.values()}

# Nombre de comunidad tal como sale en la jerarquía de PLACE (normalizado) -> clave
_COMUNIDAD_EN_JERARQUIA = [
    (re.compile(r"\bandalucia\b|junta de andalucia"), "andalucia"), (re.compile(r"\baragon\b"), "aragon"),
    (re.compile(r"\basturias\b"), "asturias"), (re.compile(r"illes balears|islas baleares|\bbalears\b"), "baleares"),
    (re.compile(r"\bcanarias\b"), "canarias"), (re.compile(r"\bcantabria\b"), "cantabria"),
    (re.compile(r"castilla y leon"), "castilla_y_leon"), (re.compile(r"castilla[ -]la mancha"), "castilla_la_mancha"),
    (re.compile(r"\bcatalu(n|ny)a\b|generalitat de catalunya"), "cataluna"),
    (re.compile(r"comunidad valenciana|comunitat valenciana|generalitat valenciana"), "valenciana"),
    (re.compile(r"\bextremadura\b"), "extremadura"), (re.compile(r"\bgalicia\b|xunta de galicia"), "galicia"),
    (re.compile(r"comunidad de madrid"), "madrid"), (re.compile(r"region de murcia|comunidad autonoma de murcia"), "murcia"),
    (re.compile(r"\bnavarra\b"), "navarra"), (re.compile(r"pais vasco|\beuskadi\b"), "pais_vasco"),
    (re.compile(r"\bla rioja\b"), "la_rioja"), (re.compile(r"\bceuta\b"), "ceuta"), (re.compile(r"\bmelilla\b"), "melilla"),
]


def normalizar(s):
    s = unicodedata.normalize("NFKD", (s or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip()


# Sin jerarquía (entradas antiguas): el tipo de poder adjudicador (ContractingPartyTypeCode)
NIVEL_POR_TIPO_PODER = {"1": "estado", "2": "comunidad", "3": "local"}


def nivel_de(padres, tipo_poder=""):
    """`padres`: la jerarquía de dentro afuera (el último suele ser «Sector Público»)."""
    for p in reversed(padres or []):
        n = NIVELES.get(normalizar(p))
        if n:
            return n
    if not padres and tipo_poder:
        return NIVEL_POR_TIPO_PODER.get(tipo_poder, "otras")
    return ""


def comunidad_de_jerarquia(padres, nivel):
    """La comunidad que nombra la jerarquía (solo nivel comunidad u otras: universidades, consorcios autonómicos...).
    En el nivel Estado no se busca: «Delegación del Gobierno en Andalucía» es del Estado, no de la Junta."""
    if nivel not in ("comunidad", "otras"):
        return ""
    for p in reversed(padres or []):
        n = normalizar(p)
        if n in NIVELES or n == "sector publico":
            continue
        for rx, clave in _COMUNIDAD_EN_JERARQUIA:
            if rx.search(n):
                return clave
    return ""


def lugar_de(cp, padres, nivel):
    """(provincia, comunidad) de un órgano: provincia por el código postal; comunidad la de la jerarquía o, si no la
    nombra, la de la provincia."""
    cp = re.sub(r"\D", "", cp or "")
    prov = PROVINCIAS_CP.get(cp[:2]) if len(cp) == 5 else None
    com = comunidad_de_jerarquia(padres, nivel)
    return (prov[0] if prov else ""), (com or (prov[2] if prov else ""))


# ── Qué entra (lo que el importador municipal NO se queda) ─────────────────────────────────────────────────────────
NO_MUNICIPAL = re.compile(r"entidad local menor|entidad local autonoma|parroquia rural|mancomunidad|consorcio|comarca")


RE_NOMBRE_AYUNTAMIENTO = re.compile(r"\b(ayuntamiento|ajuntament|concello|udala|ayto)\b")


def es_ayuntamiento_sin_jerarquia(padres, dir3, organo, nif="", tipo_poder=""):
    """Entradas ANTIGUAS del feed (sobre todo hasta 2022) que no traen jerarquía: es de un ayuntamiento si su DIR3 es
    de ayuntamiento (L01...), su NIF es el de un ayuntamiento (P + código INE + 00 + letra; código 000 = la provincia: diputación) o es una entidad local
    (tipo 3) que se llama «Ayuntamiento/Ajuntament/Concello/Udala de...». No entran aquí (el importador municipal
    tampoco las carga: ver el informe del 03-12)."""
    if padres:
        return False
    if re.match(r"^L01", (dir3 or "").upper()) or re.match(r"^P\d{2}(?!000)\d{3}00[A-Z]$", nif_limpio(nif)):
        return True
    return tipo_poder == "3" and bool(RE_NOMBRE_AYUNTAMIENTO.search(normalizar(organo)))


def es_municipal(padres, dir3, organo, nif="", tipo_poder=""):
    """True si el contrato es de un ayuntamiento: lo que el importador municipal se queda (cuelga de «Ayuntamientos»
    y no es una entidad local no municipal, mismo criterio que actualizar_contratos_menores_place.py) o una entrada
    antigua sin jerarquía que es de un ayuntamiento (es_ayuntamiento_sin_jerarquia)."""
    padres = padres or []
    if not padres:
        return es_ayuntamiento_sin_jerarquia(padres, dir3, organo, nif, tipo_poder)
    if "Ayuntamientos" not in padres:
        return False
    if re.match(r"^L0[2-9]", dir3 or ""):
        return False
    i = padres.index("Ayuntamientos")
    hueco = padres[i - 1] if i > 0 else ""
    return not (NO_MUNICIPAL.search(normalizar(hueco)) or NO_MUNICIPAL.search(normalizar(organo)))


def organo_clave(dir3, nif, nombre, padres):
    if dir3:
        return "D" + dir3.strip().upper()
    base = (nif or "").strip().upper() + "|" + normalizar(nombre) + "|" + "|".join(normalizar(p) for p in padres or [])
    return "H" + hashlib.sha1(base.encode("utf-8")).hexdigest()[:14]


# ── Personas físicas ──────────────────────────────────────────────────────────────────────────────────────────────
RE_NIF_SOCIEDAD = re.compile(r"^[ABCDEFGHJNPQRSUVW][0-9]{7}[0-9A-J]$")
RE_NIF_PERSONA = re.compile(r"^(?:[0-9]{8}[A-Z]|[XYZKLM][0-9]{7}[A-Z])$")
_RE_FORMA_ENTIDAD = re.compile(
    r"\b(s\.?\s?l\.?\s?u?|s\.?\s?a\.?\s?u?|s\.?\s?c\.?\s?p?|s\.?\s?coop|s\.?\s?l\.?\s?l|s\.?\s?l\.?\s?p|s\.?\s?r\.?\s?l|"
    r"slu|sau|sl|sa|sll|scoop|ute|u\.t\.e|aie|a\.i\.e|gmbh|ltd|limited|inc|llc|bv|nv|ag|spa|sas|sarl|plc|oy|ab|as|"
    r"sociedad|societat|fundaci[oó]n?|fundacio|asociaci[oó]n|associaci[oó]|cooperativa|federaci[oó]n?|consorci[oa]?|"
    r"universidad|universitat|university|instituto?|institut|ayuntamiento|ajuntament|concello|diputaci[oó]n?|"
    r"comunidad|mancomunidad|servicio|servicios|hospital|cl[ií]nica|colegio|grupo|empresa|compa[nñ][ií]a|company|"
    r"corporaci[oó]n|corporation|international|internacional|ingenier[ií]a|construcciones|distribuciones|"
    r"suministros|sistemas|tecnolog[ií]as?|soluciones|consulting|consultores|laboratorios?|farmac[eé]utica|"
    r"industrias?|comercial|ib[eé]rica|uni[oó]n temporal|c\.?\s?b\.?|"
    r"comunidad de bienes|club|agencia|c[aá]mara|colegio oficial|real academia)\b", re.I)
PERSONA_FISICA = "Persona física"


def nif_limpio(nif):
    return re.sub(r"[\s.\-]", "", (nif or "").upper())


def adjudicatario_publicable(nombre, nif):
    """(nombre, nif, es_persona_fisica) que se puede GUARDAR. Ver la regla en la cabecera del módulo."""
    n = nif_limpio(nif)
    nombre = re.sub(r"\s+", " ", (nombre or "").strip())
    if n and ("*" in n or RE_NIF_PERSONA.match(n)):
        return "", "", True
    if n and RE_NIF_SOCIEDAD.match(n):
        return nombre, n, False
    if _RE_FORMA_ENTIDAD.search(normalizar(nombre)):
        return nombre, n, False             # sin NIF español (o extranjero) pero con forma de entidad
    if not nombre and not n:
        return "", "", False                # sin adjudicatario
    return "", "", True                     # sin forma de entidad: puede ser una persona, no se guarda


# ── Lectura de una entrada del feed (menores 1143 y formales 643, mismo CODICE) ────────────────────────────────────
def _g(pat, txt):
    m = re.search(pat, txt, re.S)
    return m.group(1).strip() if m else ""


def _num(s):
    try:
        return round(float(s), 2)
    except (TypeError, ValueError):
        return None


_RE_PADRES = re.compile(r"<cac-place-ext:ParentLocatedParty>\s*(?:<cac:PartyIdentification>(?:(?!</cac:PartyIdentification>).)*"
                        r"</cac:PartyIdentification>\s*)*<cac:PartyName>\s*<cbc:Name>([^<]+)</cbc:Name>", re.S)
_RE_PADRES_DIR3 = re.compile(r"<cac-place-ext:ParentLocatedParty>\s*((?:<cac:PartyIdentification>(?:(?!</cac:PartyIdentification>).)*"
                             r"</cac:PartyIdentification>\s*)*)<cac:PartyName>", re.S)
TIPOS = {"1": "Suministros", "2": "Servicios", "3": "Obras", "21": "Gestión de Servicios Públicos",
         "22": "Concesión de Servicios", "31": "Concesión de Obras", "7": "Administrativo especial", "8": "Privado",
         "50": "Patrimonial"}


def _xml_txt(s):
    return (s or "").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&apos;", "'")


def organo_de_entrada(e):
    """El órgano de contratación de una entrada: dict con nombre, dir3, nif, cp, ciudad, padres (de dentro afuera)."""
    lcp = _g(r"<cac-place-ext:LocatedContractingParty>(.*?)</cac-place-ext:LocatedContractingParty>", e)
    propio = lcp.split("<cac-place-ext:ParentLocatedParty>")[0]
    padres = [_xml_txt(p.strip()) for p in _RE_PADRES.findall(lcp)]
    return {"nombre": _xml_txt(_g(r"<cac:PartyName>\s*<cbc:Name>([^<]+)</cbc:Name>", propio)),
            "dir3": _g(r'<cbc:ID schemeName="DIR3">([^<]+)</cbc:ID>', propio),
            "nif": _g(r'<cbc:ID schemeName="NIF">([^<]+)</cbc:ID>', propio),
            "cp": _g(r"<cbc:PostalZone>([^<]+)</cbc:PostalZone>", propio),
            "ciudad": _xml_txt(_g(r"<cbc:CityName>([^<]+)</cbc:CityName>", propio)),
            "tipo_poder": _g(r"<cbc:ContractingPartyTypeCode[^>]*>([^<]+)<", lcp),
            "padres": padres}


def cabecera_de_entrada(e):
    pp = _g(r"<cac:ProcurementProject>(.*?)</cac:ProcurementProject>", e)
    return {"id": _g(r"<id>[^<]*/(\d+)</id>", e) or _g(r"<id>([^<]+)</id>", e),
            "updated": _g(r"<updated>([^<]+)</updated>", e),
            "titulo": _xml_txt(_g(r"<title>([^<]*)</title>", e)),
            "url": _xml_txt(_g(r'<link href="([^"]+)"', e)),
            "exp": _xml_txt(_g(r"<cbc:ContractFolderID>([^<]+)</cbc:ContractFolderID>", e)),
            "estado": _g(r"<cbc-place-ext:ContractFolderStatusCode[^>]*>([^<]+)<", e),
            "tipo": TIPOS.get(_g(r"<cbc:TypeCode[^>]*>([^<]+)</cbc:TypeCode>", pp), ""),
            "cpv": _g(r"<cbc:ItemClassificationCode[^>]*>([^<]+)</cbc:ItemClassificationCode>", pp)}


def resultados_de_entrada(e):
    """Las adjudicaciones de una entrada: una por <cac:TenderResult> con adjudicatario (en un contrato por lotes, una
    por lote). Cada una: lote, fecha, sin_iva, con_iva, adj, nif_adj."""
    out = []
    for tr in re.findall(r"<cac:TenderResult>(.*?)</cac:TenderResult>", e, re.S):
        wp = _g(r"<cac:WinningParty>(.*?)</cac:WinningParty>", tr)
        if not wp:
            continue
        alt = _g(r"<cac:AwardedTenderedProject>(.*?)</cac:AwardedTenderedProject>", tr)
        out.append({"lote": _g(r"<cbc:ProcurementProjectLotID[^>]*>([^<]+)<", alt) or _g(r"<cbc:ProcurementProjectLotID[^>]*>([^<]+)<", tr),
                    "fecha": _g(r"<cbc:AwardDate>([^<]+)</cbc:AwardDate>", tr)[:10],
                    "sin_iva": _num(_g(r'<cbc:TaxExclusiveAmount currencyID="EUR">([^<]+)<', alt)),
                    "con_iva": _num(_g(r'<cbc:PayableAmount currencyID="EUR">([^<]+)<', alt)),
                    "adj": _xml_txt(_g(r"<cac:PartyName>\s*<cbc:Name>([^<]+)</cbc:Name>", wp)),
                    "nif_adj": _g(r"<cac:PartyIdentification>\s*<cbc:ID[^>]*>([^<]+)</cbc:ID>", wp)})
    return out


# ── Base de la web (sector_publico.db, en DATA_DIR) ───────────────────────────────────────────────────────────────
ESQUEMA = """
CREATE TABLE IF NOT EXISTS organos (clave TEXT PRIMARY KEY, nombre TEXT, dir3 TEXT, nif TEXT, nivel TEXT,
    comunidad TEXT, provincia TEXT, ciudad TEXT, jerarquia TEXT, n_menores INTEGER DEFAULT 0,
    imp_menores REAL DEFAULT 0, n_formales INTEGER DEFAULT 0, imp_formales REAL DEFAULT 0, ultimo TEXT);
CREATE TABLE IF NOT EXISTS contratos (id TEXT PRIMARY KEY, clase TEXT, organo TEXT, fecha TEXT, sin_iva REAL,
    con_iva REAL, adj TEXT, nif_adj TEXT, pf INTEGER, tipo TEXT, cpv TEXT, titulo TEXT, exp TEXT, url TEXT,
    lote TEXT, fichero TEXT);
CREATE INDEX IF NOT EXISTS ix_sp_contratos_organo ON contratos (organo, clase, fecha);
CREATE INDEX IF NOT EXISTS ix_sp_contratos_fichero ON contratos (fichero);
CREATE INDEX IF NOT EXISTS ix_sp_organos_lugar ON organos (comunidad, provincia, nivel);
CREATE TABLE IF NOT EXISTS ficheros (nombre TEXT PRIMARY KEY, firma TEXT, filas INTEGER, cargado TEXT);
"""


def abrir(ruta):
    con = sqlite3.connect(ruta, timeout=30, check_same_thread=False)
    con.executescript(ESQUEMA)
    return con


def cargar_fichero(con, ruta, nombre, firma, datos):
    """Sustituye en la base lo que venía de `nombre` (un mes de contratos o la lista de órganos)."""
    import time as _t
    if datos.get("tipo") == "organos":
        con.execute("DELETE FROM organos")
        con.executemany("INSERT OR REPLACE INTO organos (clave, nombre, dir3, nif, nivel, comunidad, provincia, ciudad, "
                        "jerarquia) VALUES (?,?,?,?,?,?,?,?,?)",
                        [(o["clave"], o["nombre"], o.get("dir3", ""), o.get("nif", ""), o.get("nivel", ""),
                          o.get("comunidad", ""), o.get("provincia", ""), o.get("ciudad", ""),
                          json.dumps(o.get("padres") or [], ensure_ascii=False)) for o in datos["registros"]])
    else:
        for r in datos["registros"]:          # segunda barrera: la regla de personas físicas también al cargar
            if not r.get("pf"):
                adj, nif, pf = adjudicatario_publicable(r.get("adj", ""), r.get("nif_adj", ""))
                if pf:
                    r.update(adj="", nif_adj="", pf=True)
            else:
                r.update(adj="", nif_adj="")
        con.execute("DELETE FROM contratos WHERE fichero = ?", (nombre,))
        con.executemany("INSERT OR REPLACE INTO contratos (id, clase, organo, fecha, sin_iva, con_iva, adj, nif_adj, pf, "
                        "tipo, cpv, titulo, exp, url, lote, fichero) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        [(r["id"], r["clase"], r["organo"], r["fecha"], r.get("sin_iva"), r.get("con_iva"),
                          r.get("adj", ""), r.get("nif_adj", ""), 1 if r.get("pf") else 0, r.get("tipo", ""),
                          r.get("cpv", ""), r.get("titulo", ""), r.get("exp", ""), r.get("url", ""), r.get("lote", ""),
                          nombre) for r in datos["registros"]])
    con.execute("INSERT OR REPLACE INTO ficheros VALUES (?,?,?,?)",
                (nombre, firma, len(datos.get("registros") or []), _t.strftime("%Y-%m-%d %H:%M:%S")))


def recalcular_totales(con):
    con.execute("UPDATE organos SET n_menores=0, imp_menores=0, n_formales=0, imp_formales=0, ultimo=NULL")
    con.execute("""UPDATE organos SET
        n_menores = (SELECT count(*) FROM contratos c WHERE c.organo = organos.clave AND c.clase = 'menor'),
        imp_menores = (SELECT coalesce(sum(sin_iva), 0) FROM contratos c WHERE c.organo = organos.clave AND c.clase = 'menor'),
        n_formales = (SELECT count(*) FROM contratos c WHERE c.organo = organos.clave AND c.clase = 'formal'),
        imp_formales = (SELECT coalesce(sum(sin_iva), 0) FROM contratos c WHERE c.organo = organos.clave AND c.clase = 'formal'),
        ultimo = (SELECT max(fecha) FROM contratos c WHERE c.organo = organos.clave)""")
