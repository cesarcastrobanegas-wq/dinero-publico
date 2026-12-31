# encoding: utf-8
"""Hace static/informe-ejemplo.pdf, el informe de EJEMPLO que se enseña en /informe-gratis (28-12-2026, encargo de César).

Es un informe de verdad (informe_mercado.py) de un sector y una provincia, con los NOMBRES Y NIF DE LAS EMPRESAS
CAMBIADOS por «Empresa 1», «Empresa 2»...: el repositorio es público y no lleva adjudicatarios. Las personas físicas ya
no salen con nombre en ningún informe. Se ejecuta en el PC, con una copia de la base (proceso pesado: de uno en uno):

    python backend/informe_ejemplo.py --db COPIA.db --hasta 2026-11-05 [--provincia murcia] [--sector "Limpieza"]
"""
import argparse
import os
from datetime import date, datetime, timedelta

import informe_mercado as IM
import informe_pagina1 as P1

AVISO = "https://dinero-publico.com/informe-gratis"
SALIDA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "informe-ejemplo.pdf")


def ocultar_empresas(A):
    """Cambia en el análisis el nombre y el NIF de cada adjudicataria por «Empresa N» (la misma en todas las tablas).
    Devuelve los nombres quitados, para comprobar después que ninguno está en el PDF."""
    numeros, quitados = {}, set()

    def nuevo(nombre, nif):
        clave = nif or "SIN:" + IM.norm(nombre)
        quitados.update(x for x in (nombre, nif) if x)
        return f"Empresa {numeros.setdefault(clave, len(numeros) + 1)}"

    vistos = set()
    for a in list(A["ranking"]) + list(A["ranking_n"]):
        if id(a) not in vistos:
            vistos.add(id(a))
            quitados.update(a.get("nombres") or ())
            a["nombre"], a["nif"] = nuevo(a["nombre"], a["nif"]), ""
    for o in A["organismos"]:
        if o.get("ganador"):
            nombre, nif, n = o["ganador"]
            o["ganador"] = (nuevo(nombre, nif), "", n)
    return quitados


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db", required=True)
    ap.add_argument("--hasta", required=True, help="día de los datos de la copia (AAAA-MM-DD)")
    ap.add_argument("--provincia", default="murcia")
    ap.add_argument("--sector", required=True)
    ap.add_argument("--salida", default=SALIDA)
    a = ap.parse_args(argv)
    dia = date.fromisoformat(a.hasta)
    ahora = datetime(dia.year, dia.month, dia.day, 12, 0)
    desde = (dia - timedelta(days=730)).isoformat()
    contratos = IM.cargar_contratos(a.db, a.provincia, desde, a.hasta, reglas=True)
    lic = IM.cargar_licitaciones_db(a.db, a.provincia, ahora, margen_dias=2)
    A = IM.analizar(contratos, lic, sector=a.sector)
    quitados = ocultar_empresas(A)
    titulo = f"EJEMPLO · {a.sector} en {IM.en_lugar(IM.nombre_provincia(a.provincia)).removeprefix('en ')} (empresas sin nombre)"
    # 31-12-2026: la primera página del informe gratis, también en el ejemplo (el enlace lleva a la petición del informe)
    A.update(sectores_p1=[a.sector], vencen=P1.datos_vencen(a.provincia, [a.sector], dia))
    paginas, _n = IM.informe_pdf(a.salida, A, a.provincia, desde, a.hasta, ahora, titulo=titulo,
                                 contacto={"tel": "", "email": IM.CONTACTO_EMAIL, "web": IM.CONTACTO_WEB},
                                 pagina1=dict(aviso_url=AVISO))
    print(f"{a.salida}: {paginas} páginas, {len(A['contratos'])} contratos, {len(quitados)} nombres y NIF quitados")
    return quitados


if __name__ == "__main__":
    main()
