# encoding: utf-8
"""Informe de mercado con las reglas de importes R1-R8 del #111 (10-12-2026). Base INVENTADA en un fichero temporal,
sin red. Comprueba que en el informe:

  1. una venta de parcela (R1), un techo de acuerdo marco por su código de PLACE (R2), una concesión cuyo importe es
     el valor estimado (R3) y un contrato publicado dos veces con otro enlace (R5) NO suman y se cuentan aparte;
  2. un contrato adjudicado a varias empresas sin reparto (R4) suma, pero no se atribuye a ninguna empresa ni a su NIF;
  3. los códigos de PLACE salen del fichero del #111 si la copia no los trae (con `codigos`), y lo que ya traen manda;
  4. el PDF dice cuántos no se suman y por qué, y la nota de método lo explica;
  5. con reglas=False todo suma como antes.

    python backend/prueba_informe_reglas.py      (necesita reportlab y pypdf o pypdfium2)
"""
import json
import os
import sqlite3
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import informe_mercado as I  # noqa: E402

FALLOS = []
URL = "https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&amp;idEvl={}"
ORG = "Ayuntamiento de Villainventada"


def ok(cond, txt):
    print(("OK   " if cond else "FALLO") + " " + txt)
    if not cond:
        FALLOS.append(txt)


def k(n, titulo, importe, **kw):
    c = dict(titulo=titulo, empresa=f"LIMPIEZAS INVENTADAS {n} SL", nif=f"B0000000{n}", importe_num=importe,
             fecha="2025-06-1" + str(n % 9), organo=ORG, licitacion_id=f"EXP-{n}", url=URL.format(f"inv{n}"),
             fuente="PLACE", importe_tipo="adjudicado", resultado_code="8", cargo="", directivo="")
    c.update(kw)
    return c


FORMALES = [
    k(1, "Servicio de limpieza de colegios públicos", 100000.0),
    k(2, "Venta de la parcela municipal de limpieza viaria", 50000.0),                  # R1 por el título
    k(3, "Limpieza de edificios municipales (acuerdo marco)", 800000.0),               # R2 por el código (abajo)
    k(4, "Concesión del servicio de limpieza de la piscina", 2000000.0, valor_estimado_num=2000000.0,
      tipo_place="22"),                                                                 # R3 (el código ya viene)
    k(5, "Servicio de limpieza del mercado de abastos", 30000.0),
    k(6, "Servicio de limpieza del mercado de abastos", 30000.0, url=URL.format("inv6-otra"),
      fecha="2025-06-15"),                                                              # R5: repetido de 5
    k(7, "Servicio de limpieza de dependencias en lotes", 60000.0, importe_tipo="presupuesto"),   # R4 (abajo)
    k(8, "Servicio de limpieza de la biblioteca", 9000.0, resultado_code="4", empresa=""),       # desistida
]
# el mismo contrato que el 5, publicado con otro enlace y SIN expediente (con el mismo expediente ya lo quitaba el
# informe antes de las reglas): R5 lo reconoce por objeto, importe, empresa y fecha
FORMALES[5].update(licitacion_id="", fecha=FORMALES[4]["fecha"], empresa=FORMALES[4]["empresa"],
                  nif=FORMALES[4]["nif"])
CODIGOS = {"inv3": ["2", "1", 800000.0, 800000.0, 3],       # sistema 1 = acuerdo marco: techo
           "inv4": ["2", "0", 1.0, 1.0, 1],                   # el contrato ya trae tipo 22: no se pisa
           "inv7": ["2", "0", 60000.0, 60000.0, 3]}           # tres adjudicatarias, importe = presupuesto


def base(ruta):
    db = sqlite3.connect(ruta)
    db.execute("CREATE TABLE municipios (municipio TEXT, provincia TEXT, data TEXT)")
    db.execute("CREATE TABLE contratos_menors_locales (id TEXT, municipio TEXT, organisme TEXT, adjudicatari TEXT, "
               "import_num REAL, data_adjudicacio TEXT, tipus_contracte TEXT, descripcio TEXT, codi_cpv TEXT, "
               "exercici TEXT, ts TEXT, provincia TEXT, fuente TEXT, nif TEXT)")
    db.execute("INSERT INTO municipios VALUES (?,?,?)",
               ("villainventada", "murcia", json.dumps({"municipio": "Villainventada", "contratos": FORMALES})))
    for i in range(3):
        db.execute("INSERT INTO contratos_menors_locales VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (f"m{i}", "villainventada", ORG, f"LIMPIEZAS MENORES {i} SL", 5000.0 + i, f"2025-0{i + 1}-10",
                    "Servicios", "Limpieza de cristales", "90911300", "2025", "", "murcia", "prueba", f"B1000000{i}"))
    db.commit()
    db.close()


def texto_pdf(ruta):
    try:
        import pypdfium2
        return "\n".join(p.get_textpage().get_text_range() for p in pypdfium2.PdfDocument(ruta))
    except ImportError:
        from pypdf import PdfReader
        return "\n".join(p.extract_text() for p in PdfReader(ruta).pages)


def main():
    d = temporal_pruebas.mkdtemp(prefix="informe_reglas_")
    ruta_db = os.path.join(d, "copia.db")
    base(ruta_db)

    cs = I.cargar_contratos(ruta_db, "murcia", "2024-10-10", "2026-10-10", codigos=CODIGOS)
    por_exp = {r["exp"]: r for r in cs if r["tipo"] == "formal"}
    ok(por_exp["EXP-2"]["aparte"] == I.RIMP.VENTAS_CESIONES, "R1: la venta de la parcela va aparte")
    ok(por_exp["EXP-3"]["aparte"] == I.RIMP.TECHOS_ACUERDO_MARCO, "R2: techo de acuerdo marco por el código de PLACE")
    ok(por_exp["EXP-4"]["aparte"] == I.RIMP.CONCESIONES_FACTURACION, "R3: concesión con importe = valor estimado")
    rep = [r for r in cs if r["tipo"] == "formal" and r["texto"] == "Servicio de limpieza del mercado de abastos"]
    ok(sorted(r["aparte"] for r in rep) == ["", I.RIMP.REPETIDOS_OTRO_ENLACE], "R5: el repetido cuenta una vez")
    ok(por_exp["EXP-1"]["aparte"] == "" and not por_exp["EXP-1"]["varias"], "el contrato normal suma")
    v = por_exp["EXP-7"]
    ok(v["varias"] and v["aparte"] == "" and v["nif"] == "" and v["nombre"] == I.RIMP.VARIAS_EMPRESAS
       and not v["sociedad"], "R4: varias empresas, sin nombre ni NIF de la primera")
    ok(por_exp["EXP-8"]["fallida"] and not por_exp["EXP-8"]["aparte"], "la desistida sigue siendo «fallida»")

    A = I.analizar(cs, [], sector="Limpieza")
    ok(abs(A["importe"] - (100000 + 30000 + 60000 + 5000 + 5001 + 5002)) < 0.01,
       f"suma solo lo que es gasto ({A['importe']:.2f})")
    ok(set(A["aparte"]) == {I.RIMP.VENTAS_CESIONES, I.RIMP.TECHOS_ACUERDO_MARCO, I.RIMP.CONCESIONES_FACTURACION,
                            I.RIMP.REPETIDOS_OTRO_ENLACE}, "cuatro bloques aparte en el sector")
    ok(A["varias"]["n"] == 1 and A["varias"]["importe"] == 60000, "R4 en su propia línea de la tabla")
    ok(all(a["nif"] != "B00000007" for a in A["ranking"]), "la primera adjudicataria de R4 no se lleva el importe")
    ok(A["fallidas"]["n"] == 1, "la desistida, aparte como siempre")

    sin = I.analizar(I.cargar_contratos(ruta_db, "murcia", "2024-10-10", "2026-10-10", reglas=False), [],
                     sector="Limpieza")
    ok(abs(sin["importe"] - (A["importe"] + 50000 + 800000 + 2000000 + 30000)) < 0.01 and not sin["aparte"]
       and not sin["varias"]["n"], "sin reglas todo suma como antes")

    sin_cod = I.cargar_contratos(ruta_db, "murcia", "2024-10-10", "2026-10-10", codigos={})
    e3 = [r for r in sin_cod if r["exp"] == "EXP-3"][0]
    ok(e3["aparte"] == "", "sin el código, un título que no EMPIEZA por «acuerdo marco» suma (regla prudente)")

    ruta_pdf = os.path.join(d, "informe.pdf")
    I.informe_pdf(ruta_pdf, A, "murcia", "2024-10-10", "2026-10-10", datetime(2026, 11, 4, 10, 0))
    t = " ".join(texto_pdf(ruta_pdf).split())
    ok("4 contratos del sector no se suman" in t, "«Lo más importante» dice cuántos no se suman")
    ok("ventas o cesiones" not in t or "venta o cesión de bienes" in t, "singular/plural de los bloques")
    ok("techo de gasto de acuerdo marco" in t and "contrato publicado dos veces" in t, "dice por qué")
    ok("Varias empresas (la fuente no dice cuánto lleva cada una)" in t, "fila de varias empresas en la tabla")
    ok("Tampoco se suman, porque no son gasto" in t, "la nota de método lo explica")
    ok("LIMPIEZAS INVENTADAS 7" not in t, "la primera adjudicataria de R4 no sale con su importe")

    print()
    print("TODO BIEN" if not FALLOS else f"FALLOS: {len(FALLOS)}", f"(ficheros en {d})")
    sys.exit(1 if FALLOS else 0)


if __name__ == "__main__":
    main()
