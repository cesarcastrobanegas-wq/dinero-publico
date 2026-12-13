# encoding: utf-8
"""Reglas de importes R1-R6 (07-12-2026): lee los ZIP mensuales de contratos formales de PLACE (sindicación 643) ya
bajados y saca, de la versión MÁS NUEVA de cada licitación (por <updated>), los datos que necesitan las reglas y que
los contratos guardados no tienen:

    tipo        TypeCode del contrato (1 suministros, 2 servicios, 3 obras, 21/22 gestión de servicios públicos,
                31/32 concesión de obras/servicios, 50 patrimonial, 7 administrativo especial, 8 privado...)
    sistema     ContractingSystemCode (0 no aplica, 1 acuerdo marco, 2 sistema dinámico, 3 basado en acuerdo marco,
                4 basado en sistema dinámico)
    valor_est   valor estimado (EstimatedOverallContractAmount) sin IVA
    presup      presupuesto base de licitación sin IVA (BudgetAmount/TaxExclusiveAmount)
    n_adj       número de adjudicatarias distintas (WinningParty) en los lotes no desiertos

Solo identificadores, códigos e importes: NINGÚN nombre ni NIF (el fichero va al repositorio, que es público).
Solo se guardan las licitaciones en las que alguna regla puede hacer algo (tipo distinto de 1/2/3, sistema 1-4 o más
de una adjudicataria) y las de suministros, servicios u obras (1/2/3) cuyo TÍTULO parece de una regla por el título
(venta o cesión, acuerdo marco u homologación, adhesión): sin su código, la regla por el título las apartaría
(medido el 07-12-2026: 105 contratos y 51,6 M€, p. ej. «Venta de entradas...», que es un servicio). El resto no
cambia nada y no hace falta.

Sin red. Uso (desde backend/):
    python -I generar_tipos_contrato_place.py DIR_ZIPS [--salida tipos_contrato_place.json.gz]
Lo aplica la web una vez al arrancar (_aplicar_tipos_place), como fechas_formales_place.json.gz."""
import argparse
import glob
import gzip
import json
import os
import re
import sys
import time
import zipfile
import html

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import reglas_importes as R  # noqa: E402

RX_TITULO = re.compile(rb"<title[^>]*>(.*?)</title>", re.S)
RX_LINK = re.compile(rb'<link\b[^>]*href="([^"]+)"')
RX_UPD = re.compile(rb"<updated>([^<]+)</updated>")
RX_EST = re.compile(rb"ContractFolderStatusCode[^>]*>\s*([A-Z]{2,4})\s*<")
RX_IDEVL = re.compile(r"idEvl=([^&#\s\"<]+)")
RX_PP = re.compile(r"<cac:ProcurementProject>(.*?)</cac:ProcurementProject>", re.S)
RX_TIPO = re.compile(r"<cbc:TypeCode\b[^>]*>\s*([^<\s]+)\s*<")
RX_SISTEMA = re.compile(r"<cbc:ContractingSystemCode\b[^>]*>\s*([^<\s]+)\s*<")
RX_BUDGET = re.compile(r"<cac:BudgetAmount>(.*?)</cac:BudgetAmount>", re.S)
RX_TAXEX = re.compile(r"<cbc:TaxExclusiveAmount\b[^>]*>\s*([0-9][0-9.,]*)\s*<")
RX_ESTIM = re.compile(r"<cbc:EstimatedOverallContractAmount\b[^>]*>\s*([0-9][0-9.,]*)\s*<")
RX_TR = re.compile(r"<cac:TenderResult>(.*?)</cac:TenderResult>", re.S)
RX_RC = re.compile(r"<cbc:ResultCode\b[^>]*>\s*(\d+)\s*<")
RX_WP = re.compile(r"<cac:Winn(?:ing|er)Party>(.*?)</cac:Winn(?:ing|er)Party>", re.S)
RX_WP_ID = re.compile(r"<cbc:ID\b[^>]*>\s*([^<]+?)\s*<")
RX_WP_NAME = re.compile(r"<cbc:Name\b[^>]*>\s*([^<]+?)\s*<")
SIN_ADJUDICATARIO = {"3", "4", "5", "6", "7"}


def num(s):
    try:
        return round(float(s.replace(",", ".")), 2)
    except (AttributeError, ValueError):
        return 0.0


def datos_entrada(e):
    """[tipo, sistema, valor_est, presup, n_adj] de una entrada (texto). Ver cabecera."""
    pp_m = RX_PP.search(e)
    pp = pp_m.group(1) if pp_m else ""
    # El TypeCode del contrato es el PRIMERO dentro de ProcurementProject (los lotes repiten el suyo más abajo)
    tipo_m = RX_TIPO.search(pp)
    sist_m = RX_SISTEMA.search(e)
    b_m = RX_BUDGET.search(pp)
    budget = b_m.group(1) if b_m else ""
    tx = RX_TAXEX.search(budget)
    es = RX_ESTIM.search(budget)
    ganadoras = set()
    for tr in RX_TR.findall(e):
        rc = RX_RC.search(tr)
        if rc and rc.group(1) in SIN_ADJUDICATARIO:
            continue
        for wp in RX_WP.findall(tr):
            k = RX_WP_ID.search(wp) or RX_WP_NAME.search(wp)
            if k:
                ganadoras.add(" ".join(k.group(1).upper().split()))
    return [tipo_m.group(1) if tipo_m else "", sist_m.group(1) if sist_m else "",
            num(es.group(1)) if es else 0.0, num(tx.group(1)) if tx else 0.0, len(ganadoras)]


def titulo_de_regla(titulo):
    """True si alguna regla por el título (R1, R2 o R7 de reglas_importes) podría fijarse en él."""
    t = R.normal(titulo)
    return bool(R._RE_VENTA_CESION.search(t) or R._RE_TECHO.search(t) or R._RE_ADHESION.search(t))


def interesa(fila, por_titulo=False):
    tipo, sistema, _, _, n_adj = fila
    return ((tipo not in ("", "1", "2", "3")) or sistema in ("1", "2", "3", "4") or n_adj > 1
            or (por_titulo and tipo in ("1", "2", "3")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("zips")
    ap.add_argument("--salida", default="tipos_contrato_place.json.gz")
    ap.add_argument("--todas", action="store_true", help="guarda todas las licitaciones (para medir), no solo las que interesan")
    a = ap.parse_args()
    rutas = sorted(glob.glob(os.path.join(a.zips, "place_2*.zip")))
    if not rutas:
        sys.exit(f"no hay place_AAAAMM.zip en {a.zips}")
    ultimas = {}   # idEvl -> (updated, fila)
    t0 = time.time()
    for ruta in rutas:
        n = 0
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
                    me = RX_EST.search(e)
                    if not me or me.group(1) not in (b"ADJ", b"RES", b"FOR"):
                        continue
                    ml = RX_LINK.search(e)
                    mi = RX_IDEVL.search(ml.group(1).decode("utf-8", "replace")) if ml else None
                    if not mi:
                        continue
                    mu = RX_UPD.search(e)
                    upd = mu.group(1).decode() if mu else ""
                    previo = ultimas.get(mi.group(1))
                    if previo and previo[0] >= upd:
                        continue
                    mt = RX_TITULO.search(e)
                    titulo = html.unescape(mt.group(1).decode("utf-8", "replace")) if mt else ""
                    ultimas[mi.group(1)] = (upd, datos_entrada(e.decode("utf-8", "replace")), titulo_de_regla(titulo))
                    n += 1
                del raw
        print(f"[{time.strftime('%H:%M:%S')}] {os.path.basename(ruta)}: {n} versiones nuevas, {len(ultimas)} "
              f"licitaciones, {time.time() - t0:.0f} s", flush=True)
    lic = {k: f for k, (_, f, por_titulo) in ultimas.items() if a.todas or interesa(f, por_titulo)}
    tmp = a.salida + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump({"version": 1, "zips": [os.path.basename(r) for r in rutas], "lic": dict(sorted(lic.items()))}, f,
                  ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, a.salida)
    print(f"FIN: {len(lic)} de {len(ultimas)} licitaciones en {a.salida} ({os.path.getsize(a.salida):,} bytes)", flush=True)


if __name__ == "__main__":
    main()
