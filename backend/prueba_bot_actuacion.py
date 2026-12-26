# encoding: utf-8
"""Prueba del arreglo del 20-12-2026: «actuación» no convierte una obra en un espectáculo. Sin red ni base de datos.
  python backend/prueba_bot_actuacion.py"""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import indicios_contratos as I  # noqa: E402

SI = ["Actuación musical fiestas patronales", "Actuación de Grupo Inventado el 4 de agosto", "Actuación kantaria",
      "Actuacións musicais das festas", "Actuaciones de la Banda Municipal de Música", "Servicios de orquesta para la feria",
      "Actuación grupo Ejemplo en la Caseta Municipal de Valverde del Camino", "Actuación en la Caseta Jardinillos",
      "5 actuaciones VI ciclo de danza", "Concierto de la actuación 3 del programa cultural"]
NO = ["Actuaciones de pavimentación y señalización de vías urbanas", "memoria fase 1 Actuación 2 abastecimiento",
      "Actuacións B3. Saneamento", "Actuacions de millora de l'arbrat", "Actuación I, 2025-2026",
      "Redacción de proyecto de la actuación MA_01", "Actuación de emergencia para reparar el colector",
      "Actuacións de emerxencia no depósito", "Actuaciones destinadas al arreglo de caminos rurales",
      "Suministro de material para actuaciones en las redes de saneamiento"]
fallos = [f"debía ser espectáculo: {d}" for d in SI if not I.es_espectaculo(d, "servicios")]
fallos += [f"NO debía ser espectáculo: {d}" for d in NO if I.es_espectaculo(d, "servicios")]
if I.es_espectaculo("Actuación en la plaza", "obras"):
    fallos.append("un contrato de obras no es un espectáculo por decir «actuación»")
# Regla 2: una emergencia que dice «actuación» sale de la cola como las demás emergencias.
fila = {"id": "x", "descripcio": "", "importe": 0, "adjudicatari": "Empresa Inventada SL", "organisme": "Ayuntamiento",
        "nif": "", "fuente": "place-menores", "municipio": "Pueblo", "provincia": "soria"}
muni = {"municipio": "Pueblo", "provincia": "soria"}
hoy = datetime.date(2026, 12, 20)
for texto, cat in (("Actuacións de emerxencia no depósito", None), ("Actuaciones de pavimentación", ""),
                   ("Actuación musical en la plaza", "espectaculos")):
    r = I.candidato_regla2(dict(fila, descripcio=texto), muni, "servicios", hoy, 30000.0)
    if (r["categoria"] if r else None) != cat:
        fallos.append(f"regla 2, {texto!r}: {r and r['categoria']!r} en vez de {cat!r}")
print("\n".join(fallos) or f"BIEN: {len(SI) + len(NO) + 4} comprobaciones")
sys.exit(1 if fallos else 0)
