# encoding: utf-8
"""Genera los ficheros del sector público NO municipal (ver sector_publico.py) a partir de los ZIP mensuales oficiales
de la Plataforma de Contratación del Sector Público. EN LOCAL; nada de esto va al repositorio.

    python generar_sector_publico_place.py menores  --zips DIR_ZIPS_1143 --salida DIR
    python generar_sector_publico_place.py formales ZIP_643 [ZIP_643 ...] --salida DIR
    python generar_sector_publico_place.py exportar --salida DIR

- menores: ZIP de la sindicación 1143 (contratosMenoresPerfilesContratantes_AAAAMM.zip; se aceptan los nombres de la
  caché del importador municipal, place_menores_AAAAMM.zip y men_AAAAMM.zip).
- formales: ZIP de la sindicación 643 (licitacionesPerfilesContratanteCompleto3_AAAAMM.zip); solo expedientes con
  adjudicación (TenderResult con adjudicatario): una fila por lote adjudicado.
- Cada pasada guarda en DIR/sp_staging.db la ÚLTIMA versión de cada expediente (<updated> más reciente), así que se
  pueden pasar los meses en cualquier orden y en varias veces, con la memoria de un solo fichero .atom.
- exportar: escribe DIR/sector_publico/sector_publico_{menores|formales}_AAAA-MM.json.gz (por mes de adjudicación) y
  DIR/sector_publico/sector_publico_organos.json.gz, que es lo que lee la web (copiar esa carpeta a DATA_DIR).

Qué entra, órganos y personas físicas: ver sector_publico.py. Alcance de 5 años: alcance.alcance_desde()."""
import argparse
import collections
import glob
import gzip
import json
import os
import re
import sqlite3
import sys
import time
import zipfile

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
import sector_publico as SP                    # noqa: E402
from alcance import alcance_desde             # noqa: E402

ESTADOS_ADJUDICADOS = {"ADJ", "RES"}         # adjudicada, resuelta (formales)


# ── Cero duplicados con las fichas de municipio y de entidad local (decisión de César, 06-12-2026) ─────────────────
# Un contrato FORMAL no entra en el sector público si está o va a ir en una ficha de la web:
#   1. el asignador de la fase 2 (generar_asignacion_place.py, carpeta reg/) lo manda a un municipio o a una entidad
#      local propia: ayuntamientos, distritos, áreas de gobierno, organismos autónomos, empresas, fundaciones y
#      patronatos municipales, diputaciones, mancomunidades... y la Ciudad Autónoma de Ceuta o de Melilla;
#   2. el patrón por nombre con que la web asigna cada día los formales («Ayuntamiento de X») lo da a un municipio;
#   3. ya está en una ficha de la copia de producción (--base), salvo lo que el PR #100 saca de las fichas para
#      dejarlo solo aquí (fichas especiales de Murcia y órganos claramente no municipales; Ceuta y Melilla no).
# Los menores no cambian: siguen la regla del importador municipal de menores (es_municipal).
_PSEUDO_FICHAS = {"region de murcia", "provincia de girona", "provincia de lleida", "provincia de barcelona",
                  "provincia de tarragona", "administracion general del estado", "universidad de murcia",
                  "universidad politecnica de cartagena"}
# Copia de _RE_ORGANO_NO_MUNICIPAL / _RE_ORGANO_PALABRA_MUNICIPAL del PR #100 (app.py, _formal_solo_sector_publico).
_RE_ORGANO_NO_MUNICIPAL = re.compile(
    r"consejeria|rectorado|universidad (?!popular)|\buned\b|federacion de municipios|guardia civil|"
    r"autoridad portuaria|agencia estatal|agencia tributaria|delegacion (especial )?del gobierno|"
    r"subdelegacion del gobierno|ministerio|tesoreria general|seguridad social|\binss\b|\btgss\b|"
    r"centro penitenciario|base aerea|intendente|asamblea regional|servicio publico de empleo estatal|"
    r"confederacion hidrografica")
_RE_ORGANO_PALABRA_MUNICIPAL = re.compile(
    r"ayuntamiento|ajuntament|concello|\budal|municipal|distrito|alcald|concejal|pedania|junta vecinal")


def _sale_al_sector_publico_por_el_100(c, ficha, provincia):
    """True si el PR #100 saca este contrato de su ficha para dejarlo solo en el sector público."""
    if (provincia or "") in ("ceuta", "melilla") or c.get("fuente") != "PLACE":
        return False
    if SP.normalizar(ficha) in _PSEUDO_FICHAS:
        return True
    organo = SP.normalizar(c.get("organo") or "")
    if "federacion de municipios" in organo:
        return True
    return bool(_RE_ORGANO_NO_MUNICIPAL.search(organo)) and not _RE_ORGANO_PALABRA_MUNICIPAL.search(organo)


def _clave_url(u):
    """La web guarda la URL de PLACE tal cual llega en el XML («&amp;»); sector_publico la guarda sin escapar («&»)."""
    return (u or "").split("#")[0].replace("&amp;", "&").strip()


def urls_en_fichas(ruta):
    """URL de PLACE (sin «#adj-...») de los contratos que la copia de cache.db tiene en una ficha de municipio o de
    entidad local y que se quedan allí."""
    con = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)
    urls, por_100 = set(), 0
    tablas = {t for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for k, prov, data in con.execute("SELECT municipio, provincia, data FROM municipios"):
        d = json.loads(data)
        for c in d.get("contratos") or []:
            u = _clave_url(c.get("url"))
            if "contrataciondelestado.es" not in u:
                continue
            if _sale_al_sector_publico_por_el_100(c, d.get("municipio") or k, prov):
                por_100 += 1
                continue
            urls.add(u)
    for tabla in ("entidades_locales", "contratos_sin_ficha"):
        if tabla in tablas:
            for (data,) in con.execute(f"SELECT data FROM {tabla}"):
                d = json.loads(data)
                for c in (d.get("contratos") or [] if isinstance(d, dict) and "contratos" in d else [d]):
                    u = _clave_url(c.get("url")) if isinstance(c, dict) else ""
                    if "contrataciondelestado.es" in u:
                        urls.add(u)
    con.close()
    log(f"base {ruta}: {len(urls):,} licitaciones de PLACE en fichas que se quedan; {por_100:,} filas que el #100 "
        f"deja solo en el sector público")
    return urls


def ids_del_asignador(carpeta):
    """Ids de licitación que generar_asignacion_place.py ha visto como de una entidad local o de la Ciudad Autónoma
    de Ceuta/Melilla (reg/AAAAMM.json.gz): todas van a una ficha de municipio o de entidad local, nunca aquí."""
    ids, meses = set(), 0
    for ruta in sorted(glob.glob(os.path.join(carpeta, "reg", "*.json.gz"))):
        with gzip.open(ruta, "rt", encoding="utf-8") as f:
            ids.update(r["id"] for r in json.load(f))
        meses += 1
    if not meses:
        raise SystemExit(f"{carpeta}/reg no tiene ningún mes: hay que pasar antes generar_asignacion_place.py")
    log(f"asignador: {len(ids):,} licitaciones locales o de Ceuta/Melilla en {meses} meses")
    return ids


class FiltroFichas:
    """Lo que ya está o va a ir en una ficha de la web (ver la cabecera de este bloque)."""

    def __init__(self, carpeta_asignacion, base):
        self.ids = ids_del_asignador(carpeta_asignacion)
        self.urls = urls_en_fichas(base) if base else set()
        if not base:
            log("AVISO: sin --base. Vale para medir; para subir a la web hace falta una copia ACTUAL de producción.")
        # el patrón por nombre de la web (import app: sin red y con una base temporal; ver generar_asignacion_place.py)
        import tempfile
        os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="sp_filtro_")
        os.environ["DINERO_HILOS_EN_POST_FORK"] = "1"
        os.environ["HTTP_PROXY"] = os.environ["HTTPS_PROXY"] = "http://127.0.0.1:9"
        salida, sys.stdout = sys.stdout, open(os.devnull, "w")
        try:
            import app as A
            import asignador_place as AP
        finally:
            sys.stdout = salida
        self.asg = AP.AsignadorPlace(A)

    def motivo(self, org, cab):
        if cab["id"] in self.ids:
            return "va a una ficha de municipio o de entidad local (asignador)"
        if _clave_url(cab["url"]) in self.urls:
            return "ya está en una ficha de la web"
        if self.asg.por_nombre({"organo": org["nombre"], "cp": org["cp"]}):
            return "la web lo asigna por el nombre del órgano"
        return ""

STAGING = """
CREATE TABLE IF NOT EXISTS expedientes (clave TEXT PRIMARY KEY, clase TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS filas (id TEXT PRIMARY KEY, expediente TEXT, clase TEXT, organo TEXT, fecha TEXT,
    sin_iva REAL, con_iva REAL, adj TEXT, nif_adj TEXT, pf INTEGER, tipo TEXT, cpv TEXT, titulo TEXT, exp TEXT,
    url TEXT, lote TEXT);
CREATE INDEX IF NOT EXISTS ix_filas_exp ON filas (expediente);
CREATE TABLE IF NOT EXISTS organos (clave TEXT PRIMARY KEY, updated TEXT, nombre TEXT, dir3 TEXT, nif TEXT,
    nivel TEXT, comunidad TEXT, provincia TEXT, ciudad TEXT, padres TEXT);
CREATE TABLE IF NOT EXISTS pasadas (zip TEXT PRIMARY KEY, firma TEXT, cuando TEXT, resumen TEXT);
CREATE TABLE IF NOT EXISTS muni_sin_jerarquia (id TEXT PRIMARY KEY, fecha TEXT);
"""


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def staging(salida):
    os.makedirs(salida, exist_ok=True)
    con = sqlite3.connect(os.path.join(salida, "sp_staging.db"))
    con.executescript(STAGING)
    return con


def _firma(ruta):
    st = os.stat(ruta)
    return f"{st.st_size}:{int(st.st_mtime)}"


def procesar_zip(con, ruta, clase, desde, hasta, est, filtro=None):
    """Lee un ZIP mensual y guarda la última versión de cada expediente no municipal."""
    with zipfile.ZipFile(ruta) as z:
        for nombre in z.namelist():
            x = z.read(nombre).decode("utf-8", "replace")
            for e in x.split("<entry>")[1:]:
                est["entradas"] += 1
                org = SP.organo_de_entrada(e)
                if SP.es_municipal(org["padres"], org["dir3"], org["nombre"], org["nif"], org["tipo_poder"]):
                    if org["padres"]:
                        est["municipal (lo carga el importador de siempre)"] += 1
                    else:
                        # entrada antigua de un ayuntamiento sin jerarquía: el importador municipal tampoco la carga.
                        # Se apunta su id (solo el id) si cae en la ventana, para medir cuántas faltan en la web.
                        est["municipal sin jerarquía (entrada antigua)"] += 1
                        fechas = [r["fecha"] for r in SP.resultados_de_entrada(e) if r["fecha"]]
                        cab_id = SP.cabecera_de_entrada(e)["id"]
                        if fechas and desde <= max(fechas) <= hasta and cab_id:
                            con.execute("INSERT OR IGNORE INTO muni_sin_jerarquia VALUES (?, ?)", (cab_id, max(fechas)))
                    continue
                cab = SP.cabecera_de_entrada(e)
                if not cab["id"]:
                    continue
                if filtro is not None and clase == "formal":
                    motivo = filtro.motivo(org, cab)
                    if motivo:
                        est[motivo] += 1
                        # una versión anterior que sí entró (de antes de este filtro) se quita
                        con.execute("DELETE FROM filas WHERE expediente = ?", (f"{clase}:{cab['id']}",))
                        continue
                clave_exp = f"{clase}:{cab['id']}"
                prev = con.execute("SELECT updated FROM expedientes WHERE clave = ?", (clave_exp,)).fetchone()
                if prev and prev[0] >= cab["updated"]:
                    est["versión más antigua (se queda la nueva)"] += 1
                    continue
                if clase == "formal" and cab["estado"] not in ESTADOS_ADJUDICADOS:
                    # sin adjudicar todavía: si había una versión adjudicada anterior, se conserva (anulaciones aparte)
                    est[f"formal sin adjudicar ({cab['estado'] or '?'})"] += 1
                    continue
                resultados = SP.resultados_de_entrada(e)
                if not resultados:
                    est["sin adjudicatario"] += 1
                    continue
                nivel = SP.nivel_de(org["padres"], org["tipo_poder"])
                if not org["padres"]:
                    est["sin jerarquía: nivel por el tipo de poder adjudicador"] += 1
                prov, com = SP.lugar_de(org["cp"], org["padres"], nivel)
                oclave = SP.organo_clave(org["dir3"], org["nif"], org["nombre"], org["padres"])
                filas = []
                for i, r in enumerate(resultados):
                    if not r["fecha"] or r["fecha"] < desde or r["fecha"] > hasta:
                        est["fuera de la ventana de 5 años (o sin fecha)"] += 1
                        continue
                    adj, nif, pf = SP.adjudicatario_publicable(r["adj"], r["nif_adj"])
                    if pf:
                        nl = SP.nif_limpio(r["nif_adj"])
                        est["persona física: DNI/NIE" if nl and ("*" in nl or SP.RE_NIF_PERSONA.match(nl))
                            else "persona física: sin NIF de sociedad ni forma de entidad"] += 1
                    else:
                        est["adjudicatario con nombre"] += 1
                    fid = f"place-sp-{clase}::{cab['id']}" + (f"::{r['lote'] or i}" if clase == "formal" else "")
                    filas.append((fid, clave_exp, clase, oclave, r["fecha"], r["sin_iva"], r["con_iva"], adj, nif,
                                  1 if pf else 0, cab["tipo"], cab["cpv"], cab["titulo"][:500], cab["exp"][:120],
                                  cab["url"], r["lote"] if clase == "formal" else ""))
                con.execute("DELETE FROM filas WHERE expediente = ?", (clave_exp,))
                con.execute("INSERT OR REPLACE INTO expedientes VALUES (?,?,?)", (clave_exp, clase, cab["updated"]))
                if not filas:
                    continue
                con.executemany("INSERT OR REPLACE INTO filas VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", filas)
                est[f"filas {clase}"] += len(filas)
                o = con.execute("SELECT updated FROM organos WHERE clave = ?", (oclave,)).fetchone()
                if not o or o[0] <= cab["updated"]:
                    con.execute("INSERT OR REPLACE INTO organos VALUES (?,?,?,?,?,?,?,?,?,?)",
                                (oclave, cab["updated"], org["nombre"], org["dir3"], org["nif"], nivel, com, prov,
                                 org["ciudad"], json.dumps(org["padres"], ensure_ascii=False)))
            del x
            con.commit()


def _zips_menores(directorio):
    out = {}
    for p in glob.glob(os.path.join(directorio, "*.zip")):
        m = re.search(r"(?:place_menores_|men_|contratosMenoresPerfilesContratantes_)(\d{6})\.zip$", os.path.basename(p))
        if m:
            out[m.group(1)] = p
    return [out[k] for k in sorted(out)]


def pasada(con, zips, clase, filtro=None):
    desde, hasta = alcance_desde(), f"{time.localtime().tm_year + 1}-12-31"
    for ruta in zips:
        firma = _firma(ruta)
        hecho = con.execute("SELECT firma FROM pasadas WHERE zip = ?", (os.path.basename(ruta) + ":" + clase,)).fetchone()
        if hecho and hecho[0] == firma and filtro is None:
            log(f"{os.path.basename(ruta)}: ya leído, se salta")
            continue
        t0 = time.time()
        est = collections.Counter()
        try:
            procesar_zip(con, ruta, clase, desde, hasta, est, filtro)
        except zipfile.BadZipFile:
            con.rollback()
            log(f"!!! {os.path.basename(ruta)}: ZIP roto o incompleto, se salta (volver a bajarlo)")
            continue
        con.execute("INSERT OR REPLACE INTO pasadas VALUES (?,?,?,?)",
                    (os.path.basename(ruta) + ":" + clase, firma, time.strftime("%Y-%m-%d %H:%M:%S"),
                     json.dumps(est, ensure_ascii=False)))
        con.commit()
        log(f"{os.path.basename(ruta)} ({clase}): {time.time() - t0:.0f} s · {dict(est)}")


def exportar(con, salida):
    destino = os.path.join(salida, "sector_publico")
    os.makedirs(destino, exist_ok=True)
    for viejo in glob.glob(os.path.join(destino, "sector_publico_*.json.gz")):
        os.remove(viejo)
    desde = alcance_desde()
    usados = set()
    por_mes = collections.defaultdict(list)
    cols = ["id", "expediente", "clase", "organo", "fecha", "sin_iva", "con_iva", "adj", "nif_adj", "pf", "tipo",
            "cpv", "titulo", "exp", "url", "lote"]
    for fila in con.execute("SELECT * FROM filas WHERE fecha >= ? ORDER BY fecha, id", (desde,)):
        r = dict(zip(cols, fila))
        r.pop("expediente")
        r["pf"] = bool(r["pf"])
        usados.add(r["organo"])
        por_mes[(r["clase"], r["fecha"][:7])].append(r)
    total = 0
    for (clase, mes), regs in sorted(por_mes.items()):
        nombre = f"sector_publico_{'menores' if clase == 'menor' else 'formales'}_{mes}.json.gz"
        with gzip.open(os.path.join(destino, nombre), "wt", encoding="utf-8") as f:
            json.dump({"tipo": "contratos", "clase": clase, "mes": mes, "generado": time.strftime("%Y-%m-%d"),
                       "registros": regs}, f, ensure_ascii=False, separators=(",", ":"))
        total += len(regs)
    organos = []
    for clave, _u, nombre, dir3, nif, nivel, com, prov, ciudad, padres in con.execute("SELECT * FROM organos"):
        if clave in usados:
            organos.append({"clave": clave, "nombre": nombre, "dir3": dir3, "nif": nif, "nivel": nivel,
                            "comunidad": com, "provincia": prov, "ciudad": ciudad, "padres": json.loads(padres)})
    with gzip.open(os.path.join(destino, "sector_publico_organos.json.gz"), "wt", encoding="utf-8") as f:
        json.dump({"tipo": "organos", "generado": time.strftime("%Y-%m-%d"), "registros": organos}, f,
                  ensure_ascii=False, separators=(",", ":"))
    mb = sum(os.path.getsize(p) for p in glob.glob(os.path.join(destino, "*.json.gz"))) / 1e6
    log(f"exportado: {total} contratos en {len(por_mes)} ficheros y {len(organos)} órganos ({mb:.1f} MB) en {destino}")
    return total, len(organos)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("orden", choices=["menores", "formales", "exportar"])
    ap.add_argument("zips", nargs="*")
    ap.add_argument("--zips", dest="dir_zips")
    ap.add_argument("--salida", required=True)
    ap.add_argument("--asignacion", default="", help="formales: carpeta de salida de generar_asignacion_place.py "
                                                    "(obligatoria: así nada sale a la vez en una ficha y aquí)")
    ap.add_argument("--base", default="", help="formales: copia de cache.db de producción (lo que ya esté en una ficha "
                                              "no entra aquí)")
    ap.add_argument("--sin-filtro-fichas", action="store_true", help="formales sin el filtro (solo para medir)")
    a = ap.parse_args()
    con = staging(a.salida)
    if a.orden == "menores":
        zips = _zips_menores(a.dir_zips) if a.dir_zips else a.zips
        log(f"{len(zips)} ZIP de menores")
        pasada(con, zips, "menor")
    elif a.orden == "formales":
        if not a.asignacion and not a.sin_filtro_fichas:
            raise SystemExit("formales: falta --asignacion (carpeta de generar_asignacion_place.py). Ver la cabecera.")
        filtro = None if a.sin_filtro_fichas else FiltroFichas(a.asignacion, a.base)
        # con el filtro se relee todo: los expedientes ya guardados se vuelven a mirar (ver procesar_zip)
        if filtro is not None:
            con.execute("DELETE FROM expedientes WHERE clase = 'formal'")
            con.execute("DELETE FROM filas WHERE clase = 'formal'")
            con.commit()
        pasada(con, a.zips, "formal", filtro)
    else:
        exportar(con, a.salida)


if __name__ == "__main__":
    main()
