# encoding: utf-8
"""Presupuesto de licitación e importe adjudicado, sin y con IVA, del histórico de contratos formales de PLACE
(19-12-2026, encargo de César). Lee los ZIP mensuales de la sindicación 643 ya bajados y, de la versión MÁS NUEVA de
cada licitación (por <updated>), saca {clave: [presupuesto sin IVA, con IVA, [[adjudicado sin IVA, con IVA], ...]]}.

Los importes los calcula el mismo código de la web (app._presupuesto_iva_place y app._adjudicaciones_place), así que lo
que rellena el fichero es lo mismo que guarda el analizador en un contrato nuevo. Solo importes y los 12 primeros
caracteres del idEvl: NINGÚN nombre ni NIF (el fichero va al repositorio, que es público).

Sin red. Uso (desde backend/):
    python generar_importes_iva_place.py DIR_ZIPS [--solo importe_adjudicado_place.json.gz] [--salida FICHERO]
--solo: fichero con las licitaciones que interesan (las municipales); sin él se guardan todas.
Lo aplica la web una vez al arrancar (_aplicar_importes_iva_place)."""
import argparse
import glob
import gzip
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
import zipfile
from urllib.parse import unquote

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RX_LINK = re.compile(r'<link\b[^>]*href="([^"]+)"')
RX_UPD = re.compile(r"<updated>([^<]+)</updated>")
RX_IDEVL = re.compile(r"idEvl=([^&#\s\"<]+)")
LARGO = 12


def importar_app():
    tmp = tempfile.mkdtemp(prefix="importes_iva_")
    sqlite3.connect(os.path.join(tmp, "cache.db")).close()
    os.environ.update(DATA_DIR=tmp, HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9")
    sys.path.insert(0, BASE_DIR)
    real, sys.stdout = sys.stdout, open(os.devnull, "w")
    import app
    sys.stdout = real
    return app


def fila(app, entry_xml):
    p = app._presupuesto_iva_place(entry_xml)
    adjs = [app._adjudicado_iva_place(a) for a in app._adjudicaciones_place(entry_xml)]
    return [p.get("presupuesto_sin_iva_num", 0), p.get("presupuesto_con_iva_num", 0),
            [[a.get("adjudicado_sin_iva_num", 0), a.get("adjudicado_con_iva_num", 0)] for a in adjs]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("zips")
    ap.add_argument("--solo")
    ap.add_argument("--salida", default=os.path.join(BASE_DIR, "importes_iva_place.json.gz"))
    a = ap.parse_args()
    a.zips, a.salida = os.path.abspath(a.zips), os.path.abspath(a.salida)
    solo = None
    if a.solo:
        with gzip.open(a.solo, "rt", encoding="utf-8") as f:
            solo = {unquote(k) for k in json.load(f)["lic"]}
    app = importar_app()
    rutas = sorted(glob.glob(os.path.join(a.zips, "place_2*.zip")))
    if not rutas:
        sys.exit(f"no hay place_AAAAMM.zip en {a.zips}")
    ultimas, t0 = {}, time.time()
    for ruta in rutas:
        with zipfile.ZipFile(ruta) as z:
            for nombre in z.namelist():
                if not nombre.endswith(".atom"):
                    continue
                for e in app._entries_con_estado_todas_bytes(z.read(nombre)):
                    ml = RX_LINK.search(e)
                    mi = RX_IDEVL.search(ml.group(1)) if ml else None
                    if not mi:
                        continue
                    k = unquote(mi.group(1))
                    if solo is not None and k not in solo:
                        continue
                    mu = RX_UPD.search(e)
                    upd = mu.group(1) if mu else ""
                    if k in ultimas and ultimas[k][0] >= upd:
                        continue
                    ultimas[k] = (upd, fila(app, e))
        print(f"[{time.strftime('%H:%M:%S')}] {os.path.basename(ruta)}: {len(ultimas)} licitaciones, "
              f"{time.time() - t0:.0f} s", flush=True)
    lic, choques = {}, set()
    for k, (_u, f) in ultimas.items():
        if k[:LARGO] in lic or k[:LARGO] in choques:
            choques.add(k[:LARGO])                 # dos licitaciones con el mismo principio: ninguna de las dos
            lic.pop(k[:LARGO], None)
        elif f[0] or f[1] or f[2]:
            lic[k[:LARGO]] = f
    with gzip.open(a.salida + ".tmp", "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump({"version": 1, "lic": dict(sorted(lic.items()))}, f, separators=(",", ":"))
    os.replace(a.salida + ".tmp", a.salida)
    print(f"FIN: {len(lic)} licitaciones, {len(choques)} claves repetidas sin guardar, "
          f"{os.path.getsize(a.salida) / 1e6:.1f} MB", flush=True)
    os._exit(0)


if __name__ == "__main__":
    main()
