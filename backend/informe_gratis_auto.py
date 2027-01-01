# encoding: utf-8
"""Informe gratis: el informe de cada interesado se genera SOLO al confirmar su correo (10-12-2026, encargo de César).

La web (app.py) lo encola al confirmar; aquí se decide el sector y la provincia del informe, se genera el PDF con
informe_mercado.py (con las reglas de importes R1-R8 del #111) y se dice en qué estado queda. NADA se envía desde
aquí: el informe sale solo cuando César pulsa «Enviar» en el panel /admin/revision/interesados.

Estados del informe (columna informe_estado de informe_gratis.db):
  ""                  todavía no se ha generado (solicitud sin confirmar, o anterior a esto)
  "generando"         en la cola o generándose
  "pendiente_revisar" PDF listo para que César lo mire y, si le vale, lo envíe
  "revisar_a_mano"    no se puede hacer solo (ver la nota): «Toda España» o una provincia vasca, pocos datos (menos de
                      MIN_CONTRATOS contratos o MIN_SOCIEDADES sociedades), «Otro sector» sin CPV, o un error
  "enviado"           enviado desde el panel

Sin red y sin la web: lee la base en solo lectura (como informe_mercado.py). Prueba: prueba_informe_gratis_auto.py.
"""
import os
import unicodedata
from datetime import date, timedelta

try:
    from . import informe_mercado as IM
    from . import informe_pagina1 as P1
    from .lista_espera import SECTORES as IGRA_SECTORES, SECTOR_ETIQUETA as IGRA_ETIQUETA
except ImportError:
    import informe_mercado as IM
    import informe_pagina1 as P1
    from lista_espera import SECTORES as IGRA_SECTORES, SECTOR_ETIQUETA as IGRA_ETIQUETA

GENERANDO = "generando"
PENDIENTE = "pendiente_revisar"
A_MANO = "revisar_a_mano"
ENVIADO = "enviado"
ETIQUETA_ESTADO = {GENERANDO: "Generando…", PENDIENTE: "Pendiente de revisar", A_MANO: "Revisar a mano",
                   ENVIADO: "Enviado", "": "—"}

# «Datos suficientes» para un informe que se pueda enseñar: en los 2 últimos años, al menos MIN_CONTRATOS contratos del
# sector en la provincia y MIN_SOCIEDADES sociedades distintas con nombre. Por debajo, «Revisar a mano».
MIN_CONTRATOS = 30
MIN_SOCIEDADES = 5
MARGEN_DIAS = 2             # licitaciones que cierran antes de hoy + 2 días: fuera (no da tiempo a presentarse)

# Sector del formulario (lista_espera.SECTORES) -> sector del informe (informe_mercado.SECTORES), los que casan con UNO.
# Los demás abarcan varios del informe («Sanidad y servicios sociales», «Suministros y material»...): desde el 13-12-2026
# (encargo de César) el informe sale con TODOS ellos juntos, los que casan con los CPV del sector del formulario (ver
# sectores_del_formulario), y queda «Pendiente de revisar» como los demás.
SECTOR_INFORME = {
    "obras": "Construcción y obra civil",
    "limpieza": "Limpieza",
    "informatica": "Informática y telecomunicaciones",
    "mantenimiento": "Mantenimiento e instalaciones",
    "transporte": "Transporte",
}

# 13-12-2026 (revisión de César del informe de Kifi10): sumar sectores del informe arrastraba de todo (autobuses del
# transporte escolar, informática y obras en «Sanidad y servicios sociales», porque los formales no traen CPV y el
# sector del informe «Formación, educación y servicios sociales» los pilla por palabras; y «colonias felinas» por el
# CPV 852, veterinaria). Los sectores del formulario que abarcan varios tienen ahora su PROPIA regla
# (informe_mercado.a_medida_encaja): con CPV, solo estos prefijos; sin CPV, alguna palabra de «si» y ninguna de «no».
_NO_COMUN = (r"TRANSPORTE|AUTOBUS|AUTOCAR|\bRUTAS?\b|\bOBRAS?\b|CONSTRUC|REFORMA|REHABILIT|URBANIZ|PAVIMENT|ASFALT|"
             r"INFORMATIC|SOFTWARE|PLATAFORMA|APLICACION|LICENCIA|ORDENADOR|LIMPIEZA|CATERING|COMEDOR|ANIMAL|FELIN|"
             r"CANIN|VETERIN|SEGURO|POLIZA|COMBUSTIBLE|CARBURANTE|ENERGIA ELECTRICA|SUMINISTRO ELECTRICO|VIGILANCIA|"
             r"SEGURIDAD PRIVADA|MANTENIMIENTO|RESTAURACION|CONSERVACION|HOTEL|MARKETING|PROMOCION|COMUNICACIONES|"
             r"SOPORTE|SISTEMAS? DE INFORMACION|TELECOMUNICAC")
A_MEDIDA = {
    "sanidad": dict(
        nombre="Sanidad y servicios sociales",
        prefijos=("851", "853", "33"),     # sanidad, servicios sociales y material sanitario (sin 80 ni 852)
        si=(r"SANITARI|MEDIC|FARMAC|AMBULANCIA|ENFERMER|HOSPITAL|CONSULTORIO|DESFIBRIL|ODONTOL|FISIOTERAP|\bSALUD\b|"
            r"AYUDA A DOMICILIO|DEPENDENCIA|SERVICIOS? SOCIAL|ATENCION SOCIAL|TELEASISTENCIA|CENTRO DE DIA|RESIDENCIA|"
            r"PERSONAS MAYORES|DISCAPACI|INCLUSION SOCIAL|EXCLUSION SOCIAL|VIOLENCIA DE GENERO|ACOGIDA|PSICOLOG|"
            r"INTERVENCION SOCIAL|TRABAJO SOCIAL|DROGODEPEND|ADICCION"),
        no=_NO_COMUN + (r"|MOBILIARIO|INSTALACION|EQUIPAMIENTO|MODULO|CAMPUS|ALIMENTACION|ALIMENTOS|EDIFICIO")),
    "formacion": dict(
        nombre="Formación, cultura y ocio",
        prefijos=("80", "92"),
        si=(r"FORMACION|CURSOS?\b|TALLER|ESCUELA|EDUCAT|MONITOR|LUDOTECA|CAMPAMENTO|ESPECTACULO|"
            r"CONCIERTO|ORQUESTA|FESTIVAL|TEATRO|CULTURA|BIBLIOTECA|MUSEO|EXPOSICION|ANIMACION|OCIO"),
        no=_NO_COMUN + (r"|SUMINISTRO|MATERIAL ESCOLAR|MOBILIARIO|ESCENARIO|SONIDO|ILUMINACION|CARPA|ACCESIBILIDAD|"
                        r"PERSONAL DE SEGURIDAD|AUXILIAR DE SALA|PERSONAL DE SALA|TAQUILLA|CONSERJE")),
    "consultoria": dict(
        nombre="Consultoría, ingeniería y asesoría",
        prefijos=("71", "73", "791", "792", "794"),  # sin 7934/7982 publicidad, 7971 seguridad ni 7995 eventos
        si=(r"ASESORAMIENTO|ASESORIA|CONSULTORIA|ASISTENCIA TECNICA|AUDITORIA|\bESTUDIO|REDACCION DE(L)? PROYECTO|"
            r"PROYECTO TECNICO|DIRECCION DE (LAS )?OBRAS?|DIRECCION FACULTATIVA|COORDINACION DE SEGURIDAD|ARQUITECT|"
            r"INGENIERI|TOPOGRAF|GEOTECNIC|JURIDIC|LETRAD|ABOGAD|DEFENSA JUDICIAL|\bPLAN (DE|DIRECTOR|GENERAL)"),
        no=(r"^ ?(OBRAS?|EJECUCION DE (LAS )?OBRAS?)\b|EJECUCION DE (LAS )?OBRAS|\bY (DE )?(LAS )?OBRAS\b|"
            r"OBRAS DE EJECUCION|\bLAS OBRAS\b|CONTRATO MIXTO|REHABILITACION|INSTALACION|MANTENIMIENTO|AMPLIACION|"
            r"MAMOGRAF|IMAGEN|CRIBADO|SANITARI|MEDIC|PLATAFORMA|DESARROLLO|AUTOMATIZACION|INFORMATIC|TRIBUTAR|"
            r"RECAUDAC|TRANSPORTE|AUTOBUS|SUMINISTRO|LIMPIEZA|CATERING|VIGILANCIA Y "
            r"SEGURIDAD|SEGURIDAD PRIVADA|FIESTA|ESPECTACULO|PUBLICIDAD|SOFTWARE|LICENCIA")),
    "suministros": dict(
        nombre="Suministros y material",
        prefijos=("03", "15", "18", "19", "22", "30", "31", "33", "34", "39", "44"),
        si=r"^ ?(SUMINISTRO|ADQUISICION|COMPRA|ARRENDAMIENTO|RENTING)",
        no=r"ENERGIA ELECTRICA|SUMINISTRO ELECTRICO|ELECTRICIDAD|GAS NATURAL|COMBUSTIBLE|CARBURANTE|\bAGUA\b|SERVICIO"),
    "medio_ambiente": dict(
        nombre="Jardinería, residuos y medio ambiente",
        prefijos=("77", "905", "9071"),
        si=(r"JARDIN|PODA|ARBOLADO|ZONAS VERDES|DESBROCE|RESIDUO|BASURA|RECOGIDA DE|VERTED|ECOPARQUE|CONTENEDOR|"
            r"MEDIO ?AMBIENT|FORESTAL|REFORESTA"),
        no=(r"\bOBRAS?\b|TRANSPORTE ESCOLAR|AUTOBUS|AUTOCAR|INFORMATIC|SOFTWARE|LICENCIA|CATERING|ANIMAL|FELIN|"
            r"CANIN")),
}

# Provincia del formulario -> clave de la web. Las tres vascas están juntas en la web («pais_vasco»): un informe de
# Álava saldría con datos de todo el País Vasco, así que van a mano. «Toda España» no la cubre el informe.
_PROVINCIA_ESPECIAL = {"illes balears": "baleares", "santa cruz de tenerife": "santa_cruz_tenerife"}
PROVINCIAS_A_MANO = {"alava": "la web junta las tres provincias vascas", "bizkaia": "la web junta las tres provincias vascas",
                     "gipuzkoa": "la web junta las tres provincias vascas",
                     "toda espana": "el informe es de una provincia, no de toda España"}


def _plano(t):
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode("ascii").lower()
    return " ".join(t.replace("-", " ").split())


def provincia_clave(etiqueta, validas=None):
    """(clave de la web, motivo) de la provincia del formulario; clave None con el motivo si va a mano."""
    p = _plano(etiqueta)
    if p in PROVINCIAS_A_MANO:
        return None, PROVINCIAS_A_MANO[p]
    clave = _PROVINCIA_ESPECIAL.get(p) or p.replace(" ", "_")
    if validas is not None and clave not in validas:
        return None, f"la provincia «{etiqueta}» no está en la web"
    return clave, ""


def sectores_del_formulario(codigo):
    """Sectores del informe que abarca un sector del formulario, en el orden de informe_mercado.SECTORES: el de
    SECTOR_INFORME si casa con uno; si no, los de sus prefijos CPV (lista_espera.SECTORES), sumados. Un prefijo cuenta
    para el sector al que lleva (el del prefijo más largo, como un contrato) y para los que tienen prefijos más finos
    dentro de él (el 85 de «Sanidad y servicios sociales» lleva a «Formación, educación y servicios sociales» y además
    abarca el 851 de «Sanidad y material sanitario»). [] si no tiene CPV («Otro sector»)."""
    if codigo in SECTOR_INFORME:
        return [SECTOR_INFORME[codigo]]
    prefijos = next((p for c, _e, p in IGRA_SECTORES if c == codigo), ())
    halla = set()
    for pref in prefijos:
        halla.add(IM.sector_por_cpv(pref))
        halla.update(s for p, s in IM._POR_CPV if p.startswith(pref))
    return [s for s in IM.NOMBRES_SECTOR if s in halla]


def sector_informe(sol):
    """(sectores del informe, motivo): por el CPV de la solicitud si lo trae y casa con un sector (uno solo); si no,
    los del sector del formulario (uno o varios, ver sectores_del_formulario). Lista vacía con el motivo si va a mano."""
    cpv = "".join(ch for ch in (sol.get("cpv") or "") if ch.isdigit())
    if cpv:
        s = IM.sector_por_cpv(cpv)
        if s:
            return [s], ""
    codigo = sol.get("sector") or ""
    if codigo in A_MEDIDA:
        return [A_MEDIDA[codigo]["nombre"]], ""
    sectores = sectores_del_formulario(codigo)
    if sectores:
        return sectores, ""
    if cpv:
        return [], f"el CPV {sol.get('cpv')} no casa con ningún sector del informe"
    return [], "«Otro sector» sin CPV: no se sabe de qué sector hacer el informe"


def licitaciones_de(abiertas, provincia, ahora, margen_dias=MARGEN_DIAS):
    """Las licitaciones abiertas de la web (dicts de filtro_licitaciones.desde_fila) de la provincia que cierran
    después de ahora + margen_dias, en el formato de informe_mercado (los campos se llaman igual)."""
    corte = (ahora + timedelta(days=margen_dias)).strftime("%Y-%m-%d %H:%M")
    return [x for x in abiertas if x.get("provincia") == provincia and (x.get("fin_plazo") or "") >= corte]


def generar(sol, ruta_db, abiertas, ahora, salida, provincias_validas=None, hasta=None, contacto=None,
            subvenciones=False, aviso_url="", vencimientos=P1.VENCIMIENTOS):
    """Genera el informe de una solicitud. Devuelve {estado, nota, sector, provincia, contratos, sociedades,
    abiertas, pdf}. Con `subvenciones` (21-12-2026), el PDF lleva las subvenciones abiertas de la provincia y el sector
    para pymes y autónomos, de la tabla de la base (las mismas que /convocatorias). Si no se puede hacer solo, estado A_MANO, la nota dice por qué y no se escribe ningún PDF; con
    pocos datos el PDF SÍ se escribe (César puede mirarlo y decidir) pero el estado es A_MANO."""
    out = dict(estado=A_MANO, nota="", sector="", provincia="", contratos=0, sociedades=0, abiertas=0, pdf="")
    provincia, motivo = provincia_clave(sol.get("provincia"), provincias_validas)
    if not provincia:
        out["nota"] = motivo
        return out
    sectores, motivo = sector_informe(sol)
    if not sectores:
        out["nota"] = motivo
        return out
    sector = ", ".join(sectores)
    a_medida = A_MEDIDA.get(sol.get("sector") or "") if sector not in IM.NOMBRES_SECTOR else None
    out.update(sector=sector, provincia=provincia)
    try:
        import reportlab  # noqa: F401
    except ImportError:
        out["nota"] = "falta reportlab en el servidor (requirements.txt)"
        return out
    hasta = hasta or ahora.date().isoformat()
    desde = (date.fromisoformat(hasta) - timedelta(days=730)).isoformat()
    contratos = IM.cargar_contratos(ruta_db, provincia, desde, hasta, reglas=True)
    lic = licitaciones_de(abiertas, provincia, ahora)
    A = IM.analizar(contratos, lic, sector=sectores, a_medida=a_medida)
    if subvenciones:
        A["subvenciones"] = IM.cargar_subvenciones_db(ruta_db, provincia, IM.division_de(sectores),
                                                      ahora.date().isoformat())
    out.update(contratos=len(A["contratos"]), sociedades=len(A["ranking"]), abiertas=len(A["abiertas"]))
    os.makedirs(os.path.dirname(os.path.abspath(salida)) or ".", exist_ok=True)
    tmp = salida + ".tmp"
    titulo = None
    if len(sectores) > 1:       # varios sectores: el título lleva el sector del formulario (el subtítulo, todos)
        lugar = IM.nombre_provincia(provincia)
        etiqueta = IGRA_ETIQUETA.get(sol.get("sector") or "", sector)
        titulo = f"{etiqueta} en la {lugar}" if lugar.startswith("Región") else f"{etiqueta} en {lugar}"
    # 31-12-2026: delante, la página con lo que se puede usar ya (licitaciones, contratos que acaban, quién gana y aviso)
    A.update(sectores_p1=sectores, a_medida_p1=a_medida)
    A["vencen"] = P1.datos_vencen(provincia, sectores, ahora.date(), a_medida, vencimientos)
    IM.informe_pdf(tmp, A, provincia, desde, hasta, ahora, titulo=titulo, muestra=False, contacto=contacto,
                   pagina1=dict(aviso_url=aviso_url, empresa=(sol.get("empresa") or "").strip()[:80]))
    os.replace(tmp, salida)
    out["pdf"] = salida
    if out["contratos"] < MIN_CONTRATOS or out["sociedades"] < MIN_SOCIEDADES:
        out["nota"] = (f"pocos datos: {out['contratos']} contratos y {out['sociedades']} sociedades en 2 años "
                       f"(mínimo {MIN_CONTRATOS} y {MIN_SOCIEDADES})")
        return out
    out["estado"] = PENDIENTE
    out["nota"] = (f"{sector} en {IM.nombre_provincia(provincia)}: {out['contratos']} contratos, "
                   f"{out['sociedades']} sociedades, {out['abiertas']} licitaciones abiertas")
    return out
