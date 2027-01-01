# encoding: utf-8
"""Contratos que vencen pronto (31-12-2026, informe gratis): lee los ZIP mensuales de PLACE (sindicación 643) ya bajados
y saca, de la versión MÁS NUEVA de cada licitación, cuándo empezó el contrato y cuánto dura.

PLACE NO publica la fecha de fin real. Publica la duración (el 100 % de las adjudicadas de junio de 2026), la fecha de
formalización (92 % de las resueltas) y, a veces, la de entrada en vigor y la de fin previstas. Por eso el fin es:
    "p"  previsto por el anuncio (PlannedPeriod/EndDate), si es posterior al inicio del contrato
    "e"  estimado: entrada en vigor (o, si no está, formalización) + duración inicial
Las prórrogas NO se suman (PLACE solo las cuenta en texto libre): se guarda si el anuncio dice que las hay.

Solo se guardan los que tiene sentido que se vuelvan a licitar: servicios, suministros y gestión de servicios (las obras
no se repiten), de 11 meses o más, adjudicados, que no sean pedidos de un acuerdo marco o sistema dinámico.
Ningún adjudicatario ni NIF de adjudicatario: el fichero va al repositorio, que es público.

Dos pasos, sin red y con poca memoria (el primero, unos 40 min; se puede cortar y sigue por donde iba):
    python generar_vencimientos_place.py leer DIR_ZIPS TRABAJO.sqlite
    python generar_vencimientos_place.py guardar TRABAJO.sqlite --desde 2027-01-01 --hasta 2027-12-31
"""
import argparse
import calendar
import glob
import gzip
import html
import json
import os
import re
import sqlite3
import sys
import time
import zipfile
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import licitaciones_place as LP  # noqa: E402

SALIDA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vencimientos_place.jsonl.gz")
SIN_CONTRATO = {"3", "4", "5", "6", "7"}
TIPOS = ("1", "2", "21", "22", "32")          # suministros, servicios, gestión de servicios y concesión de servicios
MIN_MESES = 11
MIN_IMPORTE = 15000
_ENTRY = re.compile(rb"<entry>.*?</entry>", re.S)
_ESTADO = re.compile(rb"ContractFolderStatusCode[^>]*>\s*(\w+)")
_TR = re.compile(r"<cac:TenderResult>(.*?)</cac:TenderResult>", re.S)
_F = re.compile(r"\d{4}-\d\d-\d\d")
# «No procede», «sin prórroga», «no se contempla»...: el anuncio trae el apartado, pero para decir que no hay
_SIN_PRORROGA = re.compile(r"\bno\b.{0,40}(proced|prev|contempl|admit|prorrog|existe|hay|habr|aplica|cabe)|\bsin\b.{0,20}"
                           r"pr[oó]rrog|^\W*(no|0|ninguna|n/?a)\W*$", re.I)
# acuerdos marco y sistemas dinámicos que el anuncio no codifica como tales
_ACUERDO = re.compile(r"\bac(uer|or)do?s?[ -]marco?|\bacord marc|sistemas? din[aá]mic", re.I)
_PERSONA = re.compile(r"\b(don|do[ñn]a|d\.|d[ñn]a\.?|\d{8}[ -]?[A-Z])\s", re.I)


def sumar_meses(iso, meses):
    """Fecha de fin: iso + meses (con decimales, p. ej. 0,5) menos un día."""
    a, m, d = int(iso[:4]), int(iso[5:7]), int(iso[8:10])
    ent = int(meses)
    m0 = m - 1 + ent
    a, m = a + m0 // 12, m0 % 12 + 1
    base = date(a, m, min(d, calendar.monthrange(a, m)[1])).toordinal() + round((meses - ent) * 30.4) - 1
    return date.fromordinal(base).isoformat()


def prorroga(pp):
    """1 si el anuncio dice que se puede prorrogar, 0 si no lo dice o dice que no."""
    x = LP._bloque("ContractExtension", pp)
    if not x:
        return 0
    t = html.unescape(re.sub(r"<[^>]+>", " ", x)).strip()
    return 0 if not t or _SIN_PRORROGA.search(t) else 1


def fin_de(inicio, meses, fin_prev):
    """(fecha de fin, "p" o "e") o ("", "")."""
    if inicio and fin_prev and fin_prev > inicio:
        return fin_prev, "p"
    if inicio and meses:
        return sumar_meses(inicio, meses), "e"
    return "", ""


def fila(e):
    """Datos de una entrada (texto) adjudicada o resuelta, o de cualquiera (para ver qué se licitó después)."""
    sin_lotes = LP._RE_LOTE.sub("", e)
    pp = LP._bloque("ProcurementProject", sin_lotes)
    party = LP._bloque("Party", LP._bloque("LocatedContractingParty", e))
    nif = re.search(r'<cbc:ID schemeName="NIF">([^<]+)</cbc:ID>', party)
    tp = LP._bloque("TenderingProcess", e)
    m = re.search(r'<link\b[^>]+href="([^"]+)"', e)
    nuts = LP._tag("CountrySubentityCode", LP._bloque("RealizedLocation", pp))
    importe, inicio, firma, adj = 0.0, "", "", ""
    for tr in _TR.findall(e):
        if LP._tag("ResultCode", tr).strip() in SIN_CONTRATO:
            continue
        importe += LP._importe(LP._tag("TaxExclusiveAmount", LP._bloque("AwardedTenderedProject", tr))) or 0
        inicio = max(inicio, LP._tag("StartDate", tr)[:10])
        firma = max(firma, LP._tag("IssueDate", LP._bloque("Contract", tr))[:10])
        adj = max(adj, LP._tag("AwardDate", tr)[:10])
    fin_prev = LP._tag("EndDate", LP._bloque("PlannedPeriod", pp))[:10]
    cpv = re.search(r"<cbc:ItemClassificationCode[^>]*>(\d{8})", pp)
    return (LP._tag("id", e), LP._tag("updated", e), LP._tag("ContractFolderStatusCode", e).upper(),
            LP._tag("Name", LP._bloque("PartyName", party)), nif.group(1).strip() if nif else "",
            LP.provincia_de_nuts(nuts) or "", cpv.group(1) if cpv else "", LP._tag("TypeCode", pp),
            LP._tag("ContractingSystemCode", tp), LP._tag("title", e)[:300], html.unescape(m.group(1)) if m else "",
            round(importe, 2), LP._duracion_meses(pp) or 0, inicio if _F.fullmatch(inicio) else "",
            firma if _F.fullmatch(firma) else "", adj, fin_prev if _F.fullmatch(fin_prev) else "", prorroga(pp),
            LP._tag("EndDate", LP._bloque("TenderSubmissionDeadlinePeriod", tp))[:10])


COLS = ("id upd estado organo nif_org provincia cpv tipo sistema titulo url importe meses inicio firma adj fin_prev "
        "prorroga plazo").split()


def leer(dir_zips, trabajo):
    c = sqlite3.connect(trabajo)
    c.execute(f"CREATE TABLE IF NOT EXISTS lic({', '.join(COLS)}, PRIMARY KEY(id)) WITHOUT ROWID")
    c.execute("CREATE TABLE IF NOT EXISTS hechos(zip PRIMARY KEY)")
    hechos = {r[0] for r in c.execute("SELECT zip FROM hechos")}
    sql = (f"INSERT INTO lic VALUES({','.join('?' * len(COLS))}) ON CONFLICT(id) DO UPDATE SET "
           + ",".join(f"{k}=excluded.{k}" for k in COLS[1:]) + " WHERE excluded.upd > lic.upd")
    # del más nuevo al más viejo: la mayoría de versiones viejas se saltan sin analizarlas
    for ruta in sorted(glob.glob(os.path.join(dir_zips, "place_2*.zip")), reverse=True):
        nombre = os.path.basename(ruta)
        if nombre in hechos:
            continue
        t0, n, salt = time.time(), 0, 0
        with zipfile.ZipFile(ruta) as z:
            for at in sorted((x for x in z.namelist() if x.endswith(".atom")), reverse=True):
                for m in _ENTRY.finditer(z.read(at)):
                    b = m.group(0)
                    if not _ESTADO.search(b):
                        continue
                    i = re.search(rb"<id>([^<]+)</id>", b)
                    u = re.search(rb"<updated>([^<]+)</updated>", b)
                    ya = i and u and c.execute("SELECT upd FROM lic WHERE id=?", (i.group(1).decode().strip(),)).fetchone()
                    if ya and ya[0] >= u.group(1).decode().strip():
                        salt += 1
                        continue
                    c.execute(sql, fila(b.decode("utf-8", "replace")))
                    n += 1
        c.execute("INSERT INTO hechos VALUES(?)", (nombre,))
        c.commit()
        print(f"{nombre}: {n} leídas, {salt} versiones viejas, {time.time() - t0:.0f} s", flush=True)
    print("licitaciones:", c.execute("SELECT count(*) FROM lic").fetchone()[0])


def candidatas(c):
    """Las adjudicadas que se pueden volver a licitar, con su fin: dicts (campos de COLS + fin y como)."""
    q = (f"SELECT {', '.join(COLS)} FROM lic WHERE estado IN ('ADJ','RES') AND tipo IN ({','.join('?' * len(TIPOS))}) "
         "AND sistema NOT IN ('3','4') AND importe >= ? AND meses >= ?")
    for r in c.execute(q, (*TIPOS, MIN_IMPORTE, MIN_MESES)):
        d = dict(zip(COLS, r))
        d["fin"], d["como"] = fin_de(d["inicio"] or d["firma"], d["meses"], d["fin_prev"])
        if d["fin"]:
            yield d


def guardar(trabajo, desde, hasta, salida=SALIDA):
    c = sqlite3.connect(f"file:{trabajo}?mode=ro", uri=True)
    datos = c.execute("SELECT max(upd) FROM lic").fetchone()[0][:10]
    filas = [d for d in candidatas(c) if desde <= d["fin"] <= hasta and d["provincia"] and d["url"].startswith("https://")
             and not _PERSONA.search(d["titulo"]) and not _ACUERDO.search(d["titulo"])]
    filas.sort(key=lambda d: (d["provincia"], d["fin"], d["url"]))
    with open(salida + ".tmp", "wb") as crudo, gzip.GzipFile(fileobj=crudo, mode="wb", mtime=0) as g:
        g.write((json.dumps({"version": 1, "datos": datos, "desde": desde, "hasta": hasta, "n": len(filas)}) + "\n").encode())
        for d in filas:
            g.write((json.dumps([d["provincia"], d["fin"], d["como"], d["organo"], d["titulo"], round(d["importe"]), d["cpv"],
                                 d["meses"], d["prorroga"], d["url"]], ensure_ascii=False, separators=(",", ":")) + "\n").encode())
    os.replace(salida + ".tmp", salida)
    print(f"{salida}: {len(filas)} contratos que acaban del {desde} al {hasta}; datos hasta {datos}; "
          f"{os.path.getsize(salida) / 1e6:.1f} MB")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sp = ap.add_subparsers(dest="paso", required=True)
    a = sp.add_parser("leer")
    a.add_argument("zips")
    a.add_argument("trabajo")
    b = sp.add_parser("guardar")
    b.add_argument("trabajo")
    b.add_argument("--desde", required=True)
    b.add_argument("--hasta", required=True)
    b.add_argument("--salida", default=SALIDA)
    x = ap.parse_args()
    leer(x.zips, x.trabajo) if x.paso == "leer" else guardar(x.trabajo, x.desde, x.hasta, x.salida)


if __name__ == "__main__":
    main()
