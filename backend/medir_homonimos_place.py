# encoding: utf-8
"""Homónimos (09/10-12-2026): genera homonimos_place_evidencia.json y mide el efecto de la regla de homonimos_place.py
sobre una COPIA de la base de producción. Herramienta local: no la usa la web.

  1. Lee de la copia (solo lectura, sin tocarla) las fichas de los municipios homónimos (clave «nombre|provincia»)
     y apunta el idEvl de cada contrato de PLACE.
  2. Recorre los ZIP mensuales de PLACE ya bajados (place_AAAAMM.zip) y, de la versión más nueva de cada uno de esos
     idEvl, saca SOLO códigos del órgano: DIR3 propio, DIR3 de los padres, código postal y NUTS del lugar de
     ejecución. Ningún nombre ni NIF: el fichero va al repositorio, que es público.
  3. Con esa evidencia, homonimos_place.plan_reubicacion dice qué contratos están en el homónimo de otra provincia.
     Escribe un resumen por municipio (número de contratos e importe, sin títulos ni empresas).

Sin red. Proceso pesado (lee la base y 66 ZIP): de uno en uno. Uso, desde backend/:
    python -I medir_homonimos_place.py COPIA.db DIR_ZIPS [--evidencia homonimos_place_evidencia.json]
                                       [--resumen RUTA.json]
"""
import argparse
import collections
import glob
import json
import os
import re
import sqlite3
import sys
import time
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import homonimos_place as HOM  # noqa: E402

RX_IDEVL = re.compile(r"idEvl=([^&#\s\"<]+)")
RX_LINK = re.compile(rb'<link\b[^>]*href="([^"]+)"')
RX_UPD = re.compile(rb"<updated>([^<]+)</updated>")
RX_PARTY = re.compile(r"<cac-place-ext:LocatedContractingParty>(.*?)</cac-place-ext:LocatedContractingParty>", re.S)
RX_CP = re.compile(r"<cbc:PostalZone>\s*([^<\s]+)\s*</cbc:PostalZone>")
RX_DIR3 = re.compile(r'<cbc:ID schemeName="DIR3">\s*([^<\s]+)\s*</cbc:ID>')
RX_NUTS = re.compile(r"<cbc:CountrySubentityCode[^>]*>\s*([^<\s]+)\s*</cbc:CountrySubentityCode>")


def idevl(url):
    m = RX_IDEVL.search((url or "").replace("&amp;", "&"))
    return m.group(1) if m else None


def datos_organo(e):
    """{dir3_organo, dir3_padres, cp, nuts_ejecucion} de una entrada (texto), solo lo que venga."""
    out = {}
    mp = RX_PARTY.search(e)
    if mp:
        bloque = mp.group(1)
        propio, _, padres = bloque.partition("ParentLocatedParty>")
        m = RX_DIR3.search(propio)
        if m:
            out["dir3_organo"] = m.group(1)
        dp = RX_DIR3.findall(padres)
        if dp:
            out["dir3_padres"] = dp
        m = RX_CP.search(propio)
        if m and len(m.group(1)) == 5 and m.group(1).isdigit():
            out["cp"] = m.group(1)
    m = RX_NUTS.search(e)
    if m:
        out["nuts_ejecucion"] = m.group(1)
    return out


def fichas_homonimas(ruta_db):
    """{(nombre, provincia): (ficha, [contratos])} de las claves «nombre|provincia» de la copia."""
    con = sqlite3.connect(f"file:{ruta_db}?mode=ro&immutable=1", uri=True)
    try:
        filas = con.execute("SELECT municipio, provincia, data FROM municipios WHERE municipio LIKE '%|%'").fetchall()
    finally:
        con.close()
    out = {}
    for clave, prov, data in filas:
        try:
            d = json.loads(data)
        except (TypeError, ValueError):
            continue
        out[(clave.split("|")[0], prov or clave.split("|")[1])] = d.get("contratos") or []
    return out


def evidencia_de_zips(dir_zips, buscados):
    rutas = sorted(glob.glob(os.path.join(dir_zips, "place_2*.zip")))
    if not rutas:
        sys.exit(f"no hay place_AAAAMM.zip en {dir_zips}")
    ultimas = {}
    t0 = time.time()
    for ruta in rutas:
        with zipfile.ZipFile(ruta) as z:
            for nombre in z.namelist():
                if not nombre.endswith(".atom"):
                    continue
                raw = z.read(nombre)
                pos = 0
                while True:
                    i = raw.find(b"<entry>", pos)
                    if i < 0:
                        break
                    j = raw.find(b"</entry>", i)
                    if j < 0:
                        break
                    e = raw[i:j]
                    pos = j + 8
                    ml = RX_LINK.search(e)
                    k = idevl(ml.group(1).decode("utf-8", "replace")) if ml else None
                    if not k or k not in buscados:
                        continue
                    mu = RX_UPD.search(e)
                    upd = mu.group(1).decode() if mu else ""
                    previo = ultimas.get(k)
                    if previo and previo[0] >= upd:
                        continue
                    ultimas[k] = (upd, datos_organo(e.decode("utf-8", "replace")))
                del raw
        print(f"[{time.strftime('%H:%M:%S')}] {os.path.basename(ruta)}: {len(ultimas)} de {len(buscados)} "
              f"encontrados, {time.time() - t0:.0f} s", flush=True)
    return {k: v for k, (_, v) in sorted(ultimas.items()) if v}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("copia")
    ap.add_argument("zips")
    ap.add_argument("--evidencia", default="homonimos_place_evidencia.json")
    ap.add_argument("--resumen", default="")
    a = ap.parse_args()

    fichas = fichas_homonimas(a.copia)
    place = {k: [c for c in lst if (c.get("fuente") or "PLACE") == "PLACE"] for k, lst in fichas.items()}
    buscados = {i for lst in place.values() for c in lst for i in [idevl(c.get("url"))] if i}
    print(f"{len(fichas)} fichas homónimas, {sum(map(len, place.values()))} contratos de PLACE, "
          f"{len(buscados)} idEvl distintos", flush=True)

    evidencia = evidencia_de_zips(a.zips, buscados)
    tmp = a.evidencia + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(evidencia, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    os.replace(tmp, a.evidencia)
    print(f"evidencia: {len(evidencia)} idEvl en {a.evidencia} ({os.path.getsize(a.evidencia):,} bytes)", flush=True)

    # Señal de cada contrato de PLACE (con lo que trae + la evidencia)
    senales = collections.Counter()
    bien = collections.Counter()
    for (nombre, prov), lst in place.items():
        for c in lst:
            p, s = HOM.provincia_del_organo(HOM.con_evidencia(c, evidencia))
            senales[s or "sin señal"] += 1
            if p == prov:
                bien[nombre] += 1
    plan = HOM.plan_reubicacion(fichas, evidencia)
    por_muni = collections.defaultdict(lambda: {"contratos": 0, "importe": 0.0, "ya_en_destino": 0,
                                                "destino_sin_ficha": 0, "senales": collections.Counter()})
    for x in plan:
        r = por_muni[f"{x['nombre']}: {x['de']} -> {x['a']}"]
        r["contratos"] += 1
        r["importe"] += x["contrato"].get("importe_num") or 0.0
        r["ya_en_destino"] += x["ya_en_destino"]
        r["destino_sin_ficha"] += not x["destino_existe"]
        r["senales"][x["senal"]] += 1
    total_imp = sum(r["importe"] for r in por_muni.values())
    resumen = {
        "copia": os.path.basename(a.copia),
        "fichas_homonimas": len(fichas),
        "nombres_homonimos_con_ficha": len({n for n, _ in fichas}),
        "contratos_place": sum(map(len, place.values())),
        "con_evidencia": len(evidencia),
        "senal_de_cada_contrato": dict(senales.most_common()),
        "mal_asignados": len(plan),
        "mal_asignados_importe": round(total_imp, 2),
        "ya_estaban_tambien_en_la_buena": sum(r["ya_en_destino"] for r in por_muni.values()),
        "van_a_un_homonimo_sin_ficha": sum(r["destino_sin_ficha"] for r in por_muni.values()),
        "por_municipio": {k: {**v, "importe": round(v["importe"], 2), "senales": dict(v["senales"])}
                          for k, v in sorted(por_muni.items(), key=lambda kv: -kv[1]["importe"])},
    }
    print(json.dumps({k: v for k, v in resumen.items() if k != "por_municipio"}, ensure_ascii=False, indent=1))
    for k, v in list(resumen["por_municipio"].items())[:40]:
        print(f"  {k:55} {v['contratos']:5} contratos {v['importe'] / 1e6:10.2f} M€  ya en la buena: "
              f"{v['ya_en_destino']}  sin ficha: {v['destino_sin_ficha']}  {v['senales']}")
    if a.resumen:
        with open(a.resumen, "w", encoding="utf-8") as f:
            json.dump(resumen, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
