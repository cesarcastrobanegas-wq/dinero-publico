"""Prueba (sin red) de las fechas y los importes del TSV de Gijón: el formato de antes, el de diciembre de 2026 y textos que no valen."""
import actualizar_contratos_menores_gijon as G

casos = {"09/07/18": "2018-07-09", "09-JUL-18": "2018-07-09", "31-DEC-25": "2025-12-31", "01-JAN-26": "2026-01-01",
         "15-ago-24": "2024-08-15", " 27-MAY-24 ": "2024-05-27", "31-FEB-24": "", "": "", None: "", "09-XXX-18": "",
         "JUL-18": "", "2024-05-27": ""}
mal = [(t, G._fecha(t), v) for t, v in casos.items() if G._fecha(t) != v]
importes = {"60": 60.0, "10.41": 10.41, "1234.5": 1234.5, ".96": 0.96, "1.234,56": 1234.56, "60,00": 60.0, "1.234": None,
            "1.234.567": None, "": None, None: None, "x": None, "-5.10": -5.1}
mal += [(t, G._num(t), v) for t, v in importes.items() if G._num(t) != v]
casos.update({f"importe {k}": v for k, v in importes.items()})
print(f"{len(casos) - len(mal)} bien, {len(mal)} mal", *mal)
raise SystemExit(bool(mal))
