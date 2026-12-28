# encoding: utf-8
"""Prueba SIN RED y sin importar la web de los ajustes del 27-12-2026 en indicios_contratos.py. Contratos INVENTADOS.

    python backend/prueba_indicios_27_12.py      (menos de un segundo)
"""
import datetime as dt
import os
import sqlite3
import sys

import temporal_pruebas

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import indicios_contratos as I  # noqa: E402

mal = []


def comprobar(cond, texto):
    if not cond:
        mal.append(texto)


ruta = os.path.join(temporal_pruebas.mkdtemp(prefix="indicios_"), "cache.db")
con = sqlite3.connect(ruta)
con.execute("CREATE TABLE contratos_menors_locales (id TEXT, municipio TEXT, provincia TEXT, organisme TEXT, "
            "adjudicatari TEXT, nif TEXT, import_num REAL, data_adjudicacio TEXT, tipus_contracte TEXT, descripcio TEXT, "
            "fuente TEXT)")
FILAS = [  # (empresa, importe, fecha, tipo, objeto)
    ("Alfa", 39900, "2026-03-01", "Servicios", "Instalación de alumbrado público en la calle Mayor"),
    ("Beta", 39900, "2026-03-01", "Servicios", "Servicio de ludoteca municipal"),
    ("Gamma", 39900, "2026-03-01", "Servicios", "Redacción del proyecto de rehabilitación del mercado"),
    ("Delta", 95000, "2026-03-01", "Obras", "Pavimentación de la calle Nueva"),
    ("Epsilon", 14600, "2026-03-01", "Servicios", "Dinamización de la cabalgata de Reyes"),
    ("Epsilon", 14600, "2026-03-20", "Servicios", "Dinamización de la cabalgata de Reyes"),
    ("Zeta", 14600, "2026-03-01", "Servicios", "Dinamización juvenil del barrio norte"),
    ("Zeta", 14500, "2026-03-20", "Servicios", "Dinamización juvenil del barrio norte"),
    ("Eta", 14060, "2026-03-01", "Suministros", "Suministro de energía eléctrica para las instalaciones deportivas"),
    ("Eta", 14394, "2026-03-01", "Suministros", "Suministro de energía eléctrica para el alumbrado público"),
    ("Theta", 14060, "2026-03-01", "Suministros", "Suministro de energía eléctrica e instalación de paneles fotovoltaicos"),
    ("Theta", 14394, "2026-03-01", "Suministros", "Suministro de energía eléctrica y montaje de paneles fotovoltaicos"),
]
con.executemany("INSERT INTO contratos_menors_locales VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                [(str(i), "Villainventada", "burgos", "Ayuntamiento de Villainventada", f"{e} Inventada, S.L.",
                  f"B99{sum(map(ord, e)):06d}", imp, f, t, d, "place-menores") for i, (e, imp, f, t, d) in enumerate(FILAS)])
con.commit()
con.close()
cands, _s = I.analizar(ruta, dt.date(2026, 12, 27))
C = {c["adjudicatario"].split()[0]: c for c in cands}
comprobar(len(C) == 8, f"candidatos: {sorted(C)}")
comprobar(I.AVISO_POSIBLE_OBRA in C["Alfa"]["avisos"] and C["Alfa"]["puntos"].get("posible_obra_o_iva") == -15
          and C["Alfa"]["puntuacion"] < 70, "instalación por menos de 40.000 €: posible obra, bajo 70")
comprobar(I.AVISO_POSIBLE_OBRA not in C["Beta"]["avisos"] and C["Beta"]["puntuacion"] >= 70, "ludoteca: sigue arriba")
comprobar(I.AVISO_POSIBLE_OBRA not in C["Gamma"]["avisos"], "redactar un proyecto no es una obra")
comprobar(I.AVISO_POSIBLE_OBRA not in C["Delta"]["avisos"], "una obra declarada no lleva el aviso")
comprobar(I.AVISO_PUBLICACION_REPETIDA in C["Epsilon"]["avisos"], "mismo objeto e importe en otro día: aviso")
comprobar(I.AVISO_PUBLICACION_REPETIDA not in C["Zeta"]["avisos"]
          and C["Zeta"]["puntuacion"] == C["Epsilon"]["puntuacion"] + 10, "distinto importe: sin aviso ni resta")
comprobar(C["Eta"]["categoria"] == "periodica", "luz de un edificio y del alumbrado: compra periódica")
comprobar(C["Theta"]["categoria"] == "", "luz con paneles: no es una compra periódica")
print("TODO BIEN: ajustes del 27-12 en la cola" if not mal else "\n".join("MAL: " + m for m in mal))
sys.exit(1 if mal else 0)
