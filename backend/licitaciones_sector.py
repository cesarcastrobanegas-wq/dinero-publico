# encoding: utf-8
"""Páginas por sector y provincia (/licitaciones/<sector>/<provincia>, encargo de César del 21-12-2026): lo que
escriben las empresas en Google es «licitaciones de limpieza en Murcia».

Los sectores son los del formulario del informe gratis (lista_espera.SECTORES, sin «Otro sector») y se reconocen con
las MISMAS reglas que el informe gratis (informe_gratis_auto): un sector del formulario abarca uno o varios sectores
del informe (sectores_del_formulario), y los tres amplios (sanidad, formación, medio ambiente) tienen su regla propia
(A_MEDIDA). Este módulo no toca la web: recibe rutas y filas y devuelve datos. Solo personas jurídicas
(informe_mercado.LETRAS_SOCIEDAD), como en los informes.
"""
import collections
import heapq
import json
import re
import sqlite3
from datetime import datetime, timedelta

try:
    from . import informe_gratis_auto as IGAUTO
    from . import informe_mercado as IM
    from . import lista_espera as LESP
except ImportError:
    import informe_gratis_auto as IGAUTO
    import informe_mercado as IM
    import lista_espera as LESP

RUTA = "/licitaciones"
ANIOS = 2                 # adjudicaciones de los dos últimos años, como el informe gratis
ULTIMAS = 10              # adjudicaciones que se enseñan
ORGANISMOS = 10           # organismos que más contratan
# Con menos datos que esto la página lleva noindex y no va al mapa del sitio (que Google no vea páginas vacías)
MIN_ABIERTAS_INDEXAR = 3
MIN_ADJUDICACIONES_INDEXAR = 20
VERSION = 2               # súbase si cambia el cálculo: el resumen guardado se rehace

SECTORES = [(c, e) for c, e, _p in LESP.SECTORES if c != "otros"]
SECTOR_ETIQUETA = dict(SECTORES)
_SLUG_SECTOR = {c: c.replace("_", "-") for c, _e in SECTORES}
_SECTOR_DE_SLUG = {v: k for k, v in _SLUG_SECTOR.items()}
# Cómo se dice en el título («Licitaciones de limpieza en Murcia»)
SECTOR_TITULO = {
    "obras": "obras y construcción", "limpieza": "limpieza", "informatica": "informática y servicios digitales",
    "mantenimiento": "mantenimiento e instalaciones", "suministros": "suministros y material",
    "consultoria": "consultoría, ingeniería y asesoría", "sanidad": "sanidad y servicios sociales",
    "transporte": "transporte", "formacion": "formación, cultura y ocio",
    "medio_ambiente": "jardinería, residuos y medio ambiente",
}

_INFORME_DE = {c: IGAUTO.sectores_del_formulario(c) for c, _e in SECTORES if c not in IGAUTO.A_MEDIDA}


def slug_sector(codigo):
    return _SLUG_SECTOR.get(codigo, "")


def sector_de_slug(slug):
    return _SECTOR_DE_SLUG.get(slug or "", "")


def slug_provincia(clave):
    return (clave or "").replace("_", "-")


def provincia_de_slug(slug, validas):
    clave = (slug or "").replace("-", "_")
    return clave if clave in validas else ""


def ruta(codigo, provincia):
    return f"{RUTA}/{slug_sector(codigo)}/{slug_provincia(provincia)}"


def sectores_de_contrato(titulo):
    """Sectores del formulario de un contrato adjudicado (sin CPV: por las palabras del objeto, como el informe)."""
    s = IM.sector_por_texto(titulo)
    fuera = {c for c, sects in _INFORME_DE.items() if s and s in sects}
    fuera.update(c for c, am in IGAUTO.A_MEDIDA.items() if c in SECTOR_ETIQUETA and IM.a_medida_encaja(am, "", titulo))
    return fuera


def cpvs_de(texto):
    return re.findall(r"\d{8}", texto or "")


def licitacion_en_sector(codigo, cpv, titulo):
    """¿Es del sector del formulario esta licitación abierta? Mismas reglas que el informe gratis."""
    cpvs = cpvs_de(cpv)
    if codigo in IGAUTO.A_MEDIDA:
        return IM.a_medida_encaja(IGAUTO.A_MEDIDA[codigo], cpvs[0] if cpvs else "", titulo)
    return IM.encaja({"cpv": cpvs[0] if cpvs else "", "cpvs": cpvs, "titulo": titulo}, _INFORME_DE.get(codigo, []))


def persona_juridica(clave):
    return bool(clave) and not clave.startswith("n:") and clave[:1].upper() in IM.LETRAS_SOCIEDAD


def resumir_indice(ruta_indice, hoy=None):
    """Una pasada por el índice de empresas: {(sector, provincia): {n, importe, empresas, ultimas, organismos}}.
    Solo contratos con NIF de persona jurídica, de los dos últimos años y sin nota de importe (las de las reglas de
    importes no se suman; los «sin importe» tampoco)."""
    hoy = hoy or datetime.now()
    desde = (hoy - timedelta(days=365 * ANIOS)).strftime("%Y-%m-%d")
    hasta = hoy.strftime("%Y-%m-%d")
    con = sqlite3.connect(f"file:{ruta_indice}?mode=ro", uri=True)
    try:
        acum = {}
        for fecha, tipo, importe, nota, clave, titulo, url, organo, provincia in con.execute(
                "SELECT c.fecha, c.tipo, c.importe, c.nota, c.clave, c.titulo, c.url, o.organo, o.provincia "
                "FROM c JOIN organos o ON o.id=c.org WHERE c.fecha >= ? AND c.fecha <= ?", (desde, hasta + "T99")):
            if not provincia or not persona_juridica(clave) or nota:
                continue
            for codigo in sectores_de_contrato(titulo):
                a = acum.get((codigo, provincia))
                if a is None:
                    a = acum[(codigo, provincia)] = dict(n=0, importe=0.0, empresas=set(), ultimas=[],
                                                         organismos=collections.Counter(),
                                                         organismos_imp=collections.Counter())
                a["n"] += 1
                a["importe"] += importe or 0
                a["empresas"].add(clave)
                org = IM.organismo_corto(organo)       # pleno, junta y alcaldía de un ayuntamiento, juntos
                if org:
                    a["organismos"][org] += 1
                    a["organismos_imp"][org] += importe or 0
                fila = (fecha or "", clave, tipo, importe or 0, (titulo or "")[:200], org,
                        url if (url or "").startswith("http") else "")
                if len(a["ultimas"]) < ULTIMAS:
                    heapq.heappush(a["ultimas"], fila)
                elif fila > a["ultimas"][0]:
                    heapq.heapreplace(a["ultimas"], fila)
        claves = {f[1] for a in acum.values() for f in a["ultimas"]}
        nombres = {}
        lista = sorted(claves)
        for i in range(0, len(lista), 500):
            trozo = lista[i:i + 500]
            nombres.update(con.execute(f"SELECT clave, nombre FROM empresas WHERE clave IN ({','.join('?' * len(trozo))})",
                                       trozo).fetchall())
    finally:
        con.close()
    salida = {}
    for (codigo, provincia), a in acum.items():
        salida[f"{codigo}|{provincia}"] = dict(
            n=a["n"], importe=round(a["importe"], 2), empresas=len(a["empresas"]),
            ultimas=[dict(fecha=f, nif=c, nombre=nombres.get(c, c), tipo=t, importe=i, titulo=ti, organo=o, url=u)
                     for f, c, t, i, ti, o, u in sorted(a["ultimas"], reverse=True)],
            organismos=[(o, n, round(a["organismos_imp"][o], 2)) for o, n in a["organismos"].most_common(ORGANISMOS)])
    return {"version": VERSION, "desde": desde, "hasta": hasta, "datos": salida}


def guardar(resumen, ruta_json):
    with open(ruta_json, "w", encoding="utf-8") as f:
        json.dump(resumen, f, ensure_ascii=False)


def cargar(ruta_json):
    try:
        with open(ruta_json, encoding="utf-8") as f:
            r = json.load(f)
        return r if r.get("version") == VERSION else None
    except (OSError, ValueError):
        return None


def contar_abiertas(filas):
    """filas: (provincia, cpv, titulo) de las licitaciones abiertas -> Counter {(sector, provincia): n}."""
    cuenta = collections.Counter()
    for provincia, cpv, titulo in filas:
        if not provincia:
            continue
        for codigo, _e in SECTORES:
            if licitacion_en_sector(codigo, cpv, titulo):
                cuenta[(codigo, provincia)] += 1
    return cuenta


def indexable(n_abiertas, n_adjudicaciones):
    return n_abiertas >= MIN_ABIERTAS_INDEXAR or n_adjudicaciones >= MIN_ADJUDICACIONES_INDEXAR


if __name__ == "__main__":
    # La web lo lanza en un proceso aparte (app._lsec_asegurar): python licitaciones_sector.py <índice> <json> <hoy>
    import sys
    hoy = datetime.strptime(sys.argv[3], "%Y-%m-%d") if len(sys.argv) > 3 else None
    guardar(resumir_indice(sys.argv[1], hoy=hoy), sys.argv[2] + ".tmp")
    import os
    os.replace(sys.argv[2] + ".tmp", sys.argv[2])
