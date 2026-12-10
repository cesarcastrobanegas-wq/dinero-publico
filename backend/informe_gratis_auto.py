# encoding: utf-8
"""Informe gratis: el informe de cada interesado se genera SOLO al confirmar su correo (10-12-2026, encargo de César).

La web (app.py) lo encola al confirmar; aquí se decide el sector y la provincia del informe, se genera el PDF con
informe_mercado.py (con las reglas de importes R1-R8 del #111) y se dice en qué estado queda. NADA se envía desde
aquí: el informe sale solo cuando César pulsa «Enviar» en el panel /admin/revision/interesados.

Estados del informe (columna informe_estado de informe_gratis.db):
  ""                  todavía no se ha generado (solicitud sin confirmar, o anterior a esto)
  "generando"         en la cola o generándose
  "pendiente_revisar" PDF listo para que César lo mire y, si le vale, lo envíe
  "revisar_a_mano"    no se puede hacer solo (ver la nota): sector o provincia que el informe no cubre, o pocos datos
  "enviado"           enviado desde el panel

Sin red y sin la web: lee la base en solo lectura (como informe_mercado.py). Prueba: prueba_informe_gratis_auto.py.
"""
import os
import unicodedata
from datetime import date, timedelta

try:
    from . import informe_mercado as IM
except ImportError:
    import informe_mercado as IM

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

# Sector del formulario (lista_espera.SECTORES) -> sector del informe (informe_mercado.SECTORES). Solo los que casan
# con UNO. Los demás abarcan varios del informe («Suministros y material», «Consultoría, ingeniería y asesoría»...):
# sin CPV en la solicitud, «Revisar a mano».
SECTOR_INFORME = {
    "obras": "Construcción y obra civil",
    "limpieza": "Limpieza",
    "informatica": "Informática y telecomunicaciones",
    "mantenimiento": "Mantenimiento e instalaciones",
    "transporte": "Transporte",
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


def sector_informe(sol):
    """(sector del informe, motivo): por el CPV de la solicitud si lo trae y casa con un sector; si no, por el sector
    del formulario cuando casa con uno solo. Sector None con el motivo si va a mano."""
    cpv = "".join(ch for ch in (sol.get("cpv") or "") if ch.isdigit())
    if cpv:
        s = IM.sector_por_cpv(cpv)
        if s:
            return s, ""
    s = SECTOR_INFORME.get(sol.get("sector") or "")
    if s:
        return s, ""
    if cpv:
        return None, f"el CPV {sol.get('cpv')} no casa con ningún sector del informe"
    return None, "el sector del formulario abarca varios del informe y no hay CPV"


def licitaciones_de(abiertas, provincia, ahora, margen_dias=MARGEN_DIAS):
    """Las licitaciones abiertas de la web (dicts de filtro_licitaciones.desde_fila) de la provincia que cierran
    después de ahora + margen_dias, en el formato de informe_mercado (los campos se llaman igual)."""
    corte = (ahora + timedelta(days=margen_dias)).strftime("%Y-%m-%d %H:%M")
    return [x for x in abiertas if x.get("provincia") == provincia and (x.get("fin_plazo") or "") >= corte]


def generar(sol, ruta_db, abiertas, ahora, salida, provincias_validas=None, hasta=None, contacto=None):
    """Genera el informe de una solicitud. Devuelve {estado, nota, sector, provincia, contratos, sociedades,
    abiertas, pdf}. Si no se puede hacer solo, estado A_MANO, la nota dice por qué y no se escribe ningún PDF; con
    pocos datos el PDF SÍ se escribe (César puede mirarlo y decidir) pero el estado es A_MANO."""
    out = dict(estado=A_MANO, nota="", sector="", provincia="", contratos=0, sociedades=0, abiertas=0, pdf="")
    provincia, motivo = provincia_clave(sol.get("provincia"), provincias_validas)
    if not provincia:
        out["nota"] = motivo
        return out
    sector, motivo = sector_informe(sol)
    if not sector:
        out["nota"] = motivo
        return out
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
    A = IM.analizar(contratos, lic, sector=sector)
    out.update(contratos=len(A["contratos"]), sociedades=len(A["ranking"]), abiertas=len(A["abiertas"]))
    os.makedirs(os.path.dirname(os.path.abspath(salida)) or ".", exist_ok=True)
    tmp = salida + ".tmp"
    IM.informe_pdf(tmp, A, provincia, desde, hasta, ahora, muestra=False, contacto=contacto)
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
