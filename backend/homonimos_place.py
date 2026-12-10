# encoding: utf-8
"""Municipios homónimos (Cieza, Moya, Arroyomolinos...): a qué ficha va un contrato de PLACE (09-12-2026).

Hoy un contrato formal de PLACE se ata a un municipio por el NOMBRE del órgano («Ayuntamiento de Cieza») y, si el
nombre existe en varias provincias, por el código postal del órgano (app._cp_de_otra_provincia). Sin código postal
(lo anterior a que se guardara, y lo que entra por otros caminos) el contrato puede quedar en el homónimo equivocado,
o en los dos. Esta regla decide con los datos OFICIALES del órgano de contratación, en este orden:

  1. DIR3 del ayuntamiento: «L01» + código INE del municipio (5 cifras, las 2 primeras son la provincia) + 1 cifra.
     Es el dato más fiable: lo pone la Administración, no quien publica. (L02-L08 no son ayuntamientos: no deciden.)
  2. DIR3 de un nodo padre de la jerarquía de PLACE con la misma forma (organismos que cuelgan del ayuntamiento).
  3. Código postal del órgano (5 cifras; las 2 primeras son la provincia; País Vasco: 01, 20 y 48).
  4. Provincia entre paréntesis al final del nombre del órgano: «Junta de Gobierno del Ayuntamiento de Cieza (Murcia)».
  5. NUTS del lugar de ejecución (ProcurementProject/RealizedLocation). Es del CONTRATO, no del órgano: solo se usa si
     no hay nada de lo anterior, y nunca contra 1-4.

Sin ninguna señal la regla no dice nada (None) y manda lo de siempre (app._cp_de_otra_provincia).

Sin dependencias de la app (solo la tabla NUTS de licitaciones_place): prueba en prueba_homonimos_place.py, con datos
inventados y sin red. La regla se programa en la app detrás de HOMONIMOS_REGLA_ORGANO (apagada: NO se aplica en
producción hasta que César lo decida)."""
import re
import unicodedata

try:
    from licitaciones_place import NUTS_PROVINCIA
except ImportError:      # importado como paquete (backend.homonimos_place)
    from .licitaciones_place import NUTS_PROVINCIA

# Prefijo de provincia (INE = código postal) -> clave de provincia de la app
PREFIJO_PROVINCIA = {
    "02": "albacete", "03": "alicante", "04": "almeria", "05": "avila", "06": "badajoz", "07": "baleares",
    "08": "barcelona", "09": "burgos", "10": "caceres", "11": "cadiz", "12": "castellon", "13": "ciudad_real",
    "14": "cordoba", "15": "a_coruna", "16": "cuenca", "17": "girona", "18": "granada", "19": "guadalajara",
    "21": "huelva", "22": "huesca", "23": "jaen", "24": "leon", "25": "lleida", "26": "la_rioja", "27": "lugo",
    "28": "madrid", "29": "malaga", "30": "murcia", "31": "navarra", "32": "ourense", "33": "asturias",
    "34": "palencia", "35": "las_palmas", "36": "pontevedra", "37": "salamanca", "38": "santa_cruz_tenerife",
    "39": "cantabria", "40": "segovia", "41": "sevilla", "42": "soria", "43": "tarragona", "44": "teruel",
    "45": "toledo", "46": "valencia", "47": "valladolid", "49": "zamora", "50": "zaragoza", "51": "ceuta",
    "52": "melilla", "01": "pais_vasco", "20": "pais_vasco", "48": "pais_vasco",
}

# Nombre de provincia tal como sale entre paréntesis en el nombre del órgano -> clave de la app
_NOMBRE_PROVINCIA = {
    "a coruna": "a_coruna", "la coruna": "a_coruna", "coruna": "a_coruna", "lugo": "lugo", "ourense": "ourense",
    "orense": "ourense", "pontevedra": "pontevedra", "asturias": "asturias", "cantabria": "cantabria",
    "navarra": "navarra", "la rioja": "la_rioja", "huesca": "huesca", "teruel": "teruel", "zaragoza": "zaragoza",
    "madrid": "madrid", "avila": "avila", "burgos": "burgos", "leon": "leon", "palencia": "palencia",
    "salamanca": "salamanca", "segovia": "segovia", "soria": "soria", "valladolid": "valladolid", "zamora": "zamora",
    "albacete": "albacete", "ciudad real": "ciudad_real", "cuenca": "cuenca", "guadalajara": "guadalajara",
    "toledo": "toledo", "badajoz": "badajoz", "caceres": "caceres", "barcelona": "barcelona", "girona": "girona",
    "gerona": "girona", "lleida": "lleida", "lerida": "lleida", "tarragona": "tarragona", "alicante": "alicante",
    "alacant": "alicante", "castellon": "castellon", "castello": "castellon", "valencia": "valencia",
    "baleares": "baleares", "illes balears": "baleares", "almeria": "almeria", "cadiz": "cadiz", "cordoba": "cordoba",
    "granada": "granada", "huelva": "huelva", "jaen": "jaen", "malaga": "malaga", "sevilla": "sevilla",
    "murcia": "murcia", "region de murcia": "murcia", "las palmas": "las_palmas", "gran canaria": "las_palmas",
    "santa cruz de tenerife": "santa_cruz_tenerife", "tenerife": "santa_cruz_tenerife", "ceuta": "ceuta",
    "melilla": "melilla", "alava": "pais_vasco", "araba": "pais_vasco", "gipuzkoa": "pais_vasco",
    "guipuzcoa": "pais_vasco", "bizkaia": "pais_vasco", "vizcaya": "pais_vasco",
}

_RE_DIR3_AYTO = re.compile(r"^L01(\d{2})\d{3}\d$")
_RE_PARENTESIS = re.compile(r"\(([^()]{3,40})\)\s*$")

SENAL_DIR3 = "DIR3 del ayuntamiento"
SENAL_DIR3_PADRE = "DIR3 del ayuntamiento del que depende"
SENAL_CP = "código postal del órgano"
SENAL_NOMBRE = "provincia en el nombre del órgano"
SENAL_NUTS = "NUTS del lugar de ejecución"


def _plano(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode("ascii").lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


def provincia_por_dir3(dir3):
    m = _RE_DIR3_AYTO.match((dir3 or "").strip().upper())
    return PREFIJO_PROVINCIA.get(m.group(1)) if m else None


def provincia_por_cp(cp):
    cp = (cp or "").strip()
    return PREFIJO_PROVINCIA.get(cp[:2]) if len(cp) == 5 and cp.isdigit() else None


def provincia_por_nombre_organo(organo):
    m = _RE_PARENTESIS.search(organo or "")
    if not m:
        return None
    t = _plano(m.group(1))
    return _NOMBRE_PROVINCIA.get(t) or _NOMBRE_PROVINCIA.get(t.split(" ")[0] if "/" in m.group(1) else "")


def provincia_por_nuts(nuts):
    n = (nuts or "").strip().upper()
    return NUTS_PROVINCIA.get(n) or NUTS_PROVINCIA.get(n[:4]) if n else None


def provincia_del_organo(c):
    """(provincia de la app, señal) del órgano de contratación de un contrato, o (None, None) sin señal.
    Campos que mira: dir3_organo, dir3_padres (lista), cp, organo, nuts_ejecucion."""
    p = provincia_por_dir3(c.get("dir3_organo"))
    if p:
        return p, SENAL_DIR3
    for d in c.get("dir3_padres") or ():
        p = provincia_por_dir3(d)
        if p:
            return p, SENAL_DIR3_PADRE
    p = provincia_por_cp(c.get("cp"))
    if p:
        return p, SENAL_CP
    p = provincia_por_nombre_organo(c.get("organo"))
    if p:
        return p, SENAL_NOMBRE
    p = provincia_por_nuts(c.get("nuts_ejecucion"))
    if p:
        return p, SENAL_NUTS
    return None, None


def es_de_otra_provincia(c, provincia):
    """True si el órgano es de otra provincia, False si es de `provincia`, None si no hay señal."""
    p, _senal = provincia_del_organo(c)
    if p is None:
        return None
    return p != provincia


def con_evidencia(c, evidencia):
    """Copia del contrato con los datos del órgano de `evidencia` (idEvl -> {dir3_organo, dir3_padres, cp,
    nuts_ejecucion}), para lo guardado antes de que se guardaran. Lo que el contrato ya trae no se pisa."""
    m = re.search(r"idEvl=([^&\"<\s]+)", c.get("url") or "")
    ev = evidencia.get(m.group(1)) if m else None
    if not ev:
        return c
    out = dict(c)
    for k in ("dir3_organo", "dir3_padres", "cp", "nuts_ejecucion"):
        if ev.get(k) and not out.get(k):
            out[k] = ev[k]
    return out


def plan_reubicacion(fichas, evidencia=None):
    """Qué contratos de PLACE de las fichas homónimas están en la provincia equivocada y a dónde van.

    fichas: {(nombre normalizado, provincia): [contratos]} SOLO de homónimos (mismo nombre en varias provincias).
    Devuelve una lista de dicts: {nombre, de, a, indice, contrato, senal, destino_existe, ya_en_destino}.
      - a: provincia del órgano según la regla; destino_existe: hay ficha de ese homónimo;
      - ya_en_destino: el mismo enlace ya está en la ficha buena (entonces solo hay que quitarlo de la mala).
    Lo que no es de PLACE o no tiene señal no se toca."""
    evidencia = evidencia or {}
    urls = {k: {(c.get("url") or "") for c in lst if c.get("url")} for k, lst in fichas.items()}
    plan = []
    for (nombre, prov), lst in fichas.items():
        for i, c in enumerate(lst):
            if (c.get("fuente") or "PLACE") != "PLACE":
                continue
            p, senal = provincia_del_organo(con_evidencia(c, evidencia))
            if p is None or p == prov:
                continue
            destino = (nombre, p)
            plan.append({"nombre": nombre, "de": prov, "a": p, "indice": i, "contrato": c, "senal": senal,
                         "destino_existe": destino in fichas,
                         "ya_en_destino": bool(c.get("url")) and c.get("url") in urls.get(destino, ())})
    return plan
