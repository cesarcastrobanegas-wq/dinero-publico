"""Fase 2 de cobertura, paso 3: recorre los ZIP mensuales de contratos formales de PLACE (sindicación 643) y calcula,
para cada licitación adjudicada de una entidad local, su destino con asignador_place.AsignadorPlace (jerarquía oficial
y DIR3) frente al que le da hoy el patrón por nombre.

Pensado para GitHub Actions (no para el PC): tarda horas y descarga 62 ZIP. No toca producción ni ninguna base.

Deja en --salida:
  reg/AAAAMM.json.gz        una fila por licitación local adjudicada (órgano, DIR3, jerarquía, destino de hoy). Sin
                            adjudicatarios. Sirve para reanudar: un mes ya hecho no se vuelve a descargar.
  contratos/AAAAMM.json.gz  los contratos completos (formato de la app) de las licitaciones que HOY no van a ningún
                            municipio: los necesitará el paso 4. Llevan adjudicatarios: NO se publican como artefacto.
  asignacion_place.json.gz  resultado: {id de licitación: destino} para las que ganan municipio y para las entidades
                            propias. Solo identificadores, municipios y nombres de entidades públicas.
  asignacion_place_resumen.txt   recuentos (sin adjudicatarios).
  prov/<provincia>.json.gz  paso 4: {"municipios": {municipio: [contratos]}} con los contratos de las licitaciones que
                            GANAN municipio, en el formato de backfill_formales_place_prov (lo aplica la web con
                            _aplicar_backfill_formales_place). Llevan adjudicatarios: NO van en el artefacto en claro.
  ent/<provincia>.json.gz   paso 5: {"entidades": {clave: {"tipo", "nombre", "provincia", "contratos": [...]}}} con los
                            contratos de las ENTIDADES PROPIAS (diputaciones, cabildos, mancomunidades, consorcios...),
                            agrupados por la provincia de la entidad (la de su jerarquía o, si no la trae, la de los
                            códigos postales de sus contratos; "sin_provincia" si no hay ninguna). Los aplica la web
                            con _aplicar_entidades_locales. Llevan adjudicatarios: tampoco van en el artefacto.

Se procesa del mes más reciente al más antiguo: de cada licitación vale su estado más reciente.

Uso (desde backend/):
    python generar_asignacion_place.py 202610 202109 --salida ../asignacion_place [--zip-local place_cache] [--minutos 300]

Desde el PC con los 64 ZIP ya bajados (06-12-2026; ~50 min, sin pedir nada a PLACE):
    python generar_asignacion_place.py 202612 202109 --solo-local --zip-local ".../PLACE_ZIPS" --salida DIR \
        --base COPIA_ACTUAL_DE_PRODUCCION.db
    python subir_asignacion_formales.py DIR/prov            (enseña; --de-verdad para subir, con el OK de César)
Decisiones de César del 06-12-2026 que aplica: empresas, fundaciones, patronatos, distritos, áreas de gobierno y
organismos autónomos municipales en la ficha de su ayuntamiento (ya lo hacía el asignador); Ceuta y Melilla (la
ciudad, sus consejerías y sus entes) en su ficha (AsignadorPlace.ciudad_autonoma); las desiertas/desistidas/renuncias
de los ayuntamientos entran (la web las enseña aparte y no las suma, #107), las de entidades propias no; con --base,
nada que ya esté en la web; solo lo adjudicado dentro de la ventana de 5 años. Prueba: prueba_formales_64.py."""
import argparse
import collections
import gzip
import json
import os
import re
import sys
import tempfile
import time
import zipfile


def leer(ruta):
    with gzip.open(ruta, "rt", encoding="utf-8") as f:
        return json.load(f)


def escribir(ruta, datos):
    tmp = ruta + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=6) as f:
        json.dump(datos, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, ruta)


def clave_entidad(A, provincia, nombre):
    """Clave estable de una entidad propia: provincia + nombre normalizado (la misma que calcula la web)."""
    import re
    return f"{provincia or 'sin_provincia'}:" + re.sub(r"[^a-z0-9]+", "-", A.normalizar(nombre)).strip("-")[:120]


# Licitación sin adjudicatario por decisión de la fuente (desierta 3/6/7, desistida 4, renuncia 5: los códigos de
# app._RESULTADO_SIN_ADJUDICATARIO). Desde el 06-12-2026 (decisión de César) las de los ayuntamientos también entran en
# la ficha, donde la web las enseña aparte y no las suma (_sin_fallidas, PR #107). A las entidades propias no van.
_RE_FALLIDA = re.compile(r"<cbc:ResultCode[^>]*>\s*[34567]\s*<")


def urls_de_la_base(ruta):
    """Claves (URL de PLACE sin el «#adj-...») de TODOS los contratos que ya tiene una copia de cache.db, en cualquier
    sitio: fichas de municipio (también las especiales), archivo de formales, contratos sin ficha y entidades locales.
    Lo que ya está en la web no se vuelve a meter en otra ficha (cero duplicados)."""
    import sqlite3
    con = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)
    claves = set()

    def meter(c):
        u = (c.get("url") or "").split("#")[0]
        if "contrataciondelestado.es" in u:
            claves.add(u)

    tablas = {t for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for (data,) in con.execute("SELECT data FROM municipios"):
        for c in json.loads(data).get("contratos") or []:
            meter(c)
    for tabla in ("contratos_formales_archivo", "contratos_sin_ficha"):
        if tabla in tablas:
            for (data,) in con.execute(f"SELECT data FROM {tabla}"):
                meter(json.loads(data))
    if "entidades_locales" in tablas:
        for (data,) in con.execute("SELECT data FROM entidades_locales"):
            d = json.loads(data)
            for c in (d.get("contratos") if isinstance(d, dict) else d) or []:
                if isinstance(c, dict):
                    meter(c)
    con.close()
    return claves


def meses_atras(desde, hasta):
    a, m = int(desde[:4]), int(desde[4:])
    while f"{a}{m:02d}" >= hasta:
        yield f"{a}{m:02d}"
        m -= 1
        if m == 0:
            a, m = a - 1, 12


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("desde")
    ap.add_argument("hasta")
    ap.add_argument("--salida", required=True)
    ap.add_argument("--zip-local", default="", help="directorio con place_AAAAMM.zip ya descargados")
    ap.add_argument("--minutos", type=int, default=0, help="no empezar un mes nuevo pasado este tiempo")
    ap.add_argument("--solo-local", action="store_true",
                    help="no bajar nada: solo los ZIP de --zip-local (en el PC, sin pedir nada a PLACE)")
    ap.add_argument("--base", default="", help="copia de cache.db de producción: lo que ya tenga no sale en prov/ "
                                               "(cero duplicados). Obligatoria antes de subir nada a la web")
    ap.add_argument("--solo-texto", default="", help="palabras separadas por |: solo las licitaciones cuyo XML la contiene (para "
                                                      "recuperar unos pocos municipios sin leer todo)")
    args = ap.parse_args()
    # búsqueda directa, no regex: sobre GB de XML es mucho más rápida
    solo_texto = [v for t in args.solo_texto.split("|") if t for v in {t.lower(), t.capitalize(), t.upper()}]
    t_ini = time.time()
    salida = os.path.abspath(args.salida)
    zip_local = os.path.abspath(args.zip_local) if args.zip_local else ""
    for d in ("reg", "contratos"):
        os.makedirs(os.path.join(salida, d), exist_ok=True)
    out = sys.stdout

    def log(*a):
        print(*a, file=out, flush=True)

    # `import app` reasigna sys.argv, escribe mucho y, sin esto, abriría la base de producción o saldría a la red.
    tmp = tempfile.mkdtemp(prefix="asignacion_place_")
    os.environ["DATA_DIR"] = tmp
    os.environ["DINERO_HILOS_EN_POST_FORK"] = "1"
    proxies = {k: os.environ.get(k) for k in ("HTTP_PROXY", "HTTPS_PROXY")}
    os.environ["HTTP_PROXY"] = os.environ["HTTPS_PROXY"] = "http://127.0.0.1:9"
    sys.stdout = open(os.devnull, "w")
    import app as A
    import actualizar_contratos_menores_place as M
    import asignador_place as AP
    import generar_backfill_nombres_place as G
    sys.stdout = out
    for k, v in proxies.items():                       # la red hace falta para bajar los ZIP
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    G.DESCARGA_PLAZO_S = 7200
    asg = AP.AsignadorPlace(A)
    log(f"app importada ({time.time() - t_ini:.0f} s)")

    ruta_reg = lambda mes: os.path.join(salida, "reg", f"{mes}.json.gz")
    ruta_con = lambda mes: os.path.join(salida, "contratos", f"{mes}.json.gz")
    todos = list(meses_atras(args.desde, args.hasta))
    vistos = set()
    for mes in todos:
        if os.path.exists(ruta_reg(mes)):
            vistos.update(r["id"] for r in leer(ruta_reg(mes)))
    pendientes = [m for m in todos if not os.path.exists(ruta_reg(m))]
    log(f"{len(todos) - len(pendientes)} meses ya hechos ({len(vistos):,} licitaciones); {len(pendientes)} pendientes")

    completo = True
    for mes in pendientes:
        if args.minutos and time.time() - t_ini > args.minutos * 60:
            log(f"fuera de plazo antes de {mes}; al relanzar continúa donde lo dejó.")
            completo = False
            break
        ruta, propio = "", False
        cand = os.path.join(zip_local, f"place_{mes}.zip") if zip_local else ""
        if cand and os.path.exists(cand) and (os.path.getsize(cand) > 1_000_000 or args.solo_local):
            ruta = cand
        if not ruta and args.solo_local:
            log(f"{mes}: no está en {zip_local} y con --solo-local no se baja; paro.")
            completo = False
            break
        t0 = time.time()
        if not ruta:
            ruta, estado = G.descargar(mes, os.path.join(tmp, f"place_{mes}.zip"))
            propio = True
            if not ruta or not zipfile.is_zipfile(ruta):
                log(f"{mes}: ZIP no disponible ({estado}); paro. Al relanzar continúa donde lo dejó.")
                completo = False
                break
        t_desc, t0 = time.time() - t0, time.time()
        mb = os.path.getsize(ruta) / 1048576
        regs, contratos, ya = {}, {}, 0
        with zipfile.ZipFile(ruta) as z:
            for nombre in z.namelist():
                x = z.read(nombre).decode("utf-8", "replace")
                for e in x.split("<entry>")[1:]:
                    if solo_texto and not any(t in e for t in solo_texto):
                        continue
                    if "<cac:WinningParty>" not in e and not _RE_FALLIDA.search(e):
                        continue
                    e = "<entry>" + e.split("</entry>")[0] + "</entry>"
                    r = M.parsear(e)
                    if not (asg.es_local(r) or asg.ciudad_autonoma(r)):
                        continue
                    if r["id"] in vistos:
                        ya += 1
                        continue
                    prev = regs.get(r["id"])
                    if prev and prev["updated"] > r["updated"]:
                        continue
                    cs = A._entry_to_contratos(e)
                    if not cs:
                        continue
                    act = sorted(set().union(*(asg.por_nombre(c) for c in cs)))
                    regs[r["id"]] = {
                        "id": r["id"], "updated": r["updated"], "organo": r["organo"], "dir3": r["dir3"],
                        "nif_org": r["nif_org"], "ciudad": r["ciudad"], "padres": r["padres"], "fecha": r["fecha"],
                        "cs": [{"organo": c.get("organo", ""), "cp": c.get("cp", "")} for c in cs], "n": len(cs),
                        "imp": round(sum(c["importe_num"] for c in cs if isinstance(c.get("importe_num"), (int, float))), 2),
                        "act": [list(a) for a in act],
                        "fallida": all(A._es_licitacion_fallida(c) for c in cs)}
                    if act:
                        contratos.pop(r["id"], None)
                    else:
                        contratos[r["id"]] = cs
                del x
        if propio:
            os.remove(ruta)
        escribir(ruta_con(mes), contratos)
        escribir(ruta_reg(mes), list(regs.values()))       # el registro, lo último: marca el mes como hecho
        vistos.update(regs)
        log(f"{mes}: ZIP de {mb:.0f} MB, descarga {t_desc:.0f} s, lectura {time.time() - t0:.0f} s | +{len(regs):,} licitaciones "
            f"locales adjudicadas ({ya:,} ya vistas en meses posteriores) | hoy sin municipio: {len(contratos):,} | "
            f"acumulado {len(vistos):,} | {(time.time() - t_ini) / 60:.0f} min")

    hechos = [m for m in todos if os.path.exists(ruta_reg(m))]
    if not completo or len(hechos) < len(todos):
        log(f"INCOMPLETO: {len(hechos)} de {len(todos)} meses. No se genera el resultado todavía.")
        return 2

    # ---- resultado: dos pasadas (la segunda, con los órganos aprendidos de la jerarquía) ----
    t0 = time.time()
    regs = [r for m in hechos for r in leer(ruta_reg(m))]
    res = {r["id"]: asg.asignar(r, r["cs"]) for r in regs}
    n_apr = asg.aprender((r, res[r["id"]]) for r in regs)
    segunda = 0
    for r in regs:
        if res[r["id"]]["via"] != "jerarquía oficial":
            nuevo = asg.asignar(r, r["cs"])
            segunda += nuevo != res[r["id"]]
            res[r["id"]] = nuevo
    municipios, entidades = {}, {}
    est = collections.Counter()
    vias, tipos, gana, imp_gana = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    ents = collections.defaultdict(lambda: [0, 0.0])
    det = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))   # para revisar a mano
    cambian, pierden, sin_destino = collections.Counter(), collections.Counter(), collections.Counter()
    entes = collections.defaultdict(lambda: [0, 0.0])     # entes asignados a un municipio (para revisar a mano)
    prov_jer = collections.defaultdict(collections.Counter)  # (tipo, entidad) -> provincias que da su jerarquía
    for r in regs:
        x, act = res[r["id"]], {tuple(a) for a in r["act"]}
        nuevo = (x["prov"], x["muni"]) if x["destino"] == "municipio" else None
        if nuevo and not x["aplica"]:
            est["de provincias con fuente propia (no se tocan)"] += 1
            continue
        est["licitaciones locales adjudicadas"] += 1
        est["hoy asignadas a un municipio"] += bool(act)
        est["con el asignador nuevo, a un municipio"] += bool(nuevo)
        if nuevo:
            vias[x["via"]] += 1
            if x["via"] == "ente con su municipio en la jerarquía":
                k = ((r["padres"][0] if r["padres"] else r["organo"]).strip(), nuevo[0], nuevo[1])
                entes[k][0] += 1
                entes[k][1] += r["imp"]
            if act == {nuevo}:
                est["mismo municipio"] += 1
            elif act:
                cambian[(r["organo"][:80], str(sorted(act)), f"{nuevo[1]} ({nuevo[0]})", x["via"])] += 1
            else:
                est["ganan municipio"] += 1
                est["contratos que ganan municipio"] += r["n"]
                gana[nuevo] += 1
                imp_gana[nuevo] += r["imp"]
                municipios[r["id"]] = [nuevo[0], nuevo[1], x["via"]]
        elif x["destino"] == "entidad":
            for nodo in r["padres"]:
                pv = asg.asg.provincia(nodo) or asg.asg.provincia(re.sub(r"^diputacion( provincial| foral)? de ", "", asg.norm(nodo)))
                if pv:
                    prov_jer[(x["tipo"], x["entidad"])][pv] += 1
                    break
            tipos[x["tipo"]] += 1
            ents[(x["tipo"], x["entidad"])][0] += 1
            ents[(x["tipo"], x["entidad"])][1] += r["imp"]
            entidades[r["id"]] = [x["tipo"], x["entidad"], r["dir3"]]
            d = det[(x["tipo"], x["entidad"])]
            for campo, valor in (("organos", r["organo"]), ("jerarquia", " / ".join(r["padres"])), ("ciudad", r["ciudad"]),
                                 ("dir3", r["dir3"]), ("nif", r["nif_org"])):
                if valor:
                    d[campo][valor] += 1
            if act:
                pierden[(r["organo"][:80], str(sorted(act)), x["tipo"])] += 1
        else:
            sin_destino[(r["organo"][:80], " / ".join(r["padres"][:3])[:80])] += 1
            if act:
                pierden[(r["organo"][:80], str(sorted(act)), "sin destino")] += 1
    escribir(os.path.join(salida, "asignacion_place.json.gz"),
             {"generado": time.strftime("%Y-%m-%d"), "meses": sorted(hechos), "municipios": municipios, "entidades": entidades})
    # paso 4: contratos de las que ganan municipio, un fichero por provincia. Sin lo que ya tenga la base (--base) y
    # sin lo adjudicado antes de la ventana de 5 años (la web tampoco lo deja entrar: _recortar_nuevos_al_alcance).
    en_base = urls_de_la_base(args.base) if args.base else set()
    if args.base:
        log(f"base {args.base}: {len(en_base):,} licitaciones de PLACE ya guardadas")
    else:
        log("AVISO: sin --base. Sirve para medir, NO para subir a la web (podría repetir contratos ya guardados).")
    corte = A.alcance_desde()
    por_prov = collections.defaultdict(lambda: collections.defaultdict(list))
    n_con, fuera4 = 0, collections.Counter()
    for m in hechos:
        for id_lic, cs in leer(ruta_con(m)).items():
            if id_lic in municipios:
                if any((c.get("url") or "").split("#")[0] in en_base for c in cs):
                    fuera4["ya en la base (licitaciones)"] += 1
                    continue
                cs = [c for c in cs if not (c.get("fecha") and c["fecha"] < corte)]
                if not cs:
                    fuera4["adjudicadas antes de la ventana de 5 años (licitaciones)"] += 1
                    continue
                prov, muni_app = municipios[id_lic][:2]
                por_prov[prov][muni_app].extend(cs)
                n_con += len(cs)
                fuera4["fallidas que entran (contratos)"] += sum(1 for c in cs if A._es_licitacion_fallida(c))
                fuera4["Ciudad Autónoma (contratos)"] += len(cs) if municipios[id_lic][2] == "Ciudad Autónoma" else 0
    dir_prov = os.path.join(salida, "prov")
    os.makedirs(dir_prov, exist_ok=True)
    for viejo in os.listdir(dir_prov):
        os.remove(os.path.join(dir_prov, viejo))
    for prov, munis in por_prov.items():
        escribir(os.path.join(dir_prov, f"{prov}.json.gz"), {"municipios": munis})
    log(f"paso 4: {n_con:,} contratos de {len(municipios):,} licitaciones en {len(por_prov)} provincias | {dict(fuera4)}")
    del por_prov
    # paso 5: contratos de las entidades propias, un fichero por provincia de la entidad
    prefijo_cp = {}
    for pv, pref in A._CP_PREFIJO_PROVINCIA.items():
        for x in (pref if isinstance(pref, tuple) else (pref,)):
            prefijo_cp[x] = pv
    # Una diputación o un cabildo publican con muchos nombres de órgano ("Diputación de Badajoz", "Diputación
    # Provincial de Badajoz", "Área de Fomento de la Diputación...") pero un solo DIR3: una ficha por código, con el
    # nombre más usado de los que empiezan por "Diputación"/"Cabildo"/"Consell".
    grupo, nombres_dir3 = {}, collections.defaultdict(collections.Counter)
    for (tipo, nombre), v in ents.items():
        dir3s = det[(tipo, nombre)]["dir3"]
        d3 = dir3s.most_common(1)[0][0] if dir3s else ""
        if tipo in ("diputación", "cabildo o consell insular") and re.match(r"^L0[23]\d{6}$", d3):
            grupo[(tipo, nombre)] = (tipo, "dir3:" + d3)
            canonico = re.match(r"^(diputaci|cabildo|consell|consejo insular)", A.normalizar(nombre))
            nombres_dir3[(tipo, "dir3:" + d3)][nombre] += v[0] * (1000 if canonico else 1)
        else:
            grupo[(tipo, nombre)] = (tipo, nombre)
    nombre_de = lambda g: nombres_dir3[g].most_common(1)[0][0] if g in nombres_dir3 else g[1]
    for k, pvs in list(prov_jer.items()):
        if grupo.get(k, k) != k:
            prov_jer[grupo[k]].update(pvs)
    cs_ent, prov_cp = collections.defaultdict(list), collections.defaultdict(collections.Counter)
    for m in hechos:
        for id_lic, cs in leer(ruta_con(m)).items():
            if id_lic in entidades:
                cs = [c for c in cs if not A._es_licitacion_fallida(c)]     # las fallidas solo van a municipios
                if not cs:
                    continue
                k = grupo[tuple(entidades[id_lic][:2])]
                cs_ent[k].extend(cs)
                for c in cs:
                    cp = (c.get("cp") or "").strip()
                    if len(cp) == 5 and cp[:2] in prefijo_cp:
                        prov_cp[k][prefijo_cp[cp[:2]]] += 1
    por_prov_ent = collections.defaultdict(dict)
    sin_contratos = 0
    for k in sorted(set(grupo.values())):
        if not cs_ent.get(k):
            sin_contratos += 1
            continue
        votos = prov_jer.get(k) or prov_cp.get(k)
        prov = votos.most_common(1)[0][0] if votos else ""
        nombre = nombre_de(k)
        clave = clave_entidad(A, prov, nombre)
        previo = por_prov_ent[prov or "sin_provincia"].get(clave)
        if previo:                                  # mismo nombre por dos caminos: una sola ficha
            previo["contratos"].extend(cs_ent[k])
            continue
        por_prov_ent[prov or "sin_provincia"][clave] = {
            "tipo": k[0], "nombre": nombre, "provincia": prov, "contratos": cs_ent[k]}
    dir_ent = os.path.join(salida, "ent")
    os.makedirs(dir_ent, exist_ok=True)
    for viejo in os.listdir(dir_ent):
        os.remove(os.path.join(dir_ent, viejo))
    for prov, ents_prov in por_prov_ent.items():
        escribir(os.path.join(dir_ent, f"{prov}.json.gz"), {"entidades": ents_prov})
    log(f"paso 5: {sum(len(v['contratos']) for e in por_prov_ent.values() for v in e.values()):,} contratos de "
        f"{sum(len(e) for e in por_prov_ent.values()):,} entidades propias en {len(por_prov_ent)} ficheros "
        f"({len(por_prov_ent.get('sin_provincia', {})):,} sin provincia; {sin_contratos:,} entidades sin contratos guardados)")
    del cs_ent, por_prov_ent
    with open(os.path.join(salida, "asignacion_place_entidades.json"), "w", encoding="utf-8") as f:
        json.dump([{"tipo": k[0], "entidad": k[1], "licitaciones": v[0], "importe": round(v[1], 2),
                    **{campo: [a for a, _ in det[k][campo].most_common(3)] for campo in ("organos", "jerarquia", "ciudad", "dir3", "nif")}}
                   for k, v in sorted(ents.items(), key=lambda kv: -kv[1][0])], f, ensure_ascii=False, indent=0)
    with open(os.path.join(salida, "asignacion_place_entes_municipales.json"), "w", encoding="utf-8") as f:
        json.dump([{"ente": k[0], "provincia": k[1], "municipio": k[2], "licitaciones": v[0], "importe": round(v[1], 2)}
                   for k, v in sorted(entes.items(), key=lambda kv: -kv[1][0])], f, ensure_ascii=False, indent=0)
    with open(os.path.join(salida, "asignacion_place_resumen.txt"), "w", encoding="utf-8") as f:
        w = lambda *a: print(*a, file=f)
        w(f"meses: {hechos[-1]}..{hechos[0]} ({len(hechos)}) | órganos aprendidos: {n_apr:,} | cambian en la segunda pasada: {segunda:,}")
        w(f"paso 4 (prov/): {n_con:,} contratos | {dict(fuera4)} | base: {args.base or 'NINGUNA (solo para medir)'}")
        for k, v in est.items():
            w(f"{v:9,}  {k}")
        w(f"{sum(imp_gana.values()) / 1e6:9,.0f}  M€ de las que ganan municipio, en {len(gana):,} municipios")
        w("\nvía de las asignadas a un municipio:")
        for k, v in vias.most_common():
            w(f"{v:9,}  {k}")
        w("\nentidades propias, por tipo (licitaciones | entidades distintas):")
        for k, v in tipos.most_common():
            w(f"{v:9,}  {k} | {sum(1 for e in ents if e[0] == k):,}")
        w("\nmunicipios que más ganan:")
        for (prov, m), v in gana.most_common(150):
            w(f"{v:9,}  {m} ({prov}) | {imp_gana[(prov, m)] / 1e6:,.1f} M€")
        w(f"\nCAMBIAN de municipio: {sum(cambian.values()):,}")
        for k, v in cambian.most_common(200):
            w(f"{v:9,}  {' | '.join(k)}")
        w(f"\nPIERDEN municipio: {sum(pierden.values()):,}")
        for k, v in pierden.most_common(200):
            w(f"{v:9,}  {' | '.join(k)}")
        w(f"\nSIN DESTINO: {sum(sin_destino.values()):,}")
        for k, v in sin_destino.most_common(200):
            w(f"{v:9,}  {' | '.join(k)}")
    log(f"FIN: {len(regs):,} licitaciones | ganan municipio {len(municipios):,} | entidades propias {len(entidades):,} | cambian "
        f"{sum(cambian.values()):,} | pierden {sum(pierden.values()):,} | sin destino {sum(sin_destino.values()):,} | "
        f"resultado en {time.time() - t0:.0f} s; total {(time.time() - t_ini) / 60:.0f} min")
    return 0


if __name__ == "__main__":
    codigo = main()
    sys.stdout.flush()
    os._exit(codigo)
