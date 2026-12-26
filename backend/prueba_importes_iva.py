# encoding: utf-8
"""19-12-2026: de cada contrato de PLACE se guarda el presupuesto y el importe, sin y con IVA, sin cambiar nada de lo
que se enseña. Datos inventados. Uso: python backend/prueba_importes_iva.py (proceso pesado: importa la web)."""
import os
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="importes_iva_"), HTTP_PROXY="http://127.0.0.1:9",
                  HTTPS_PROXY="http://127.0.0.1:9")
import app  # noqa: E402
import actualizar_contratos_menores_place as G  # noqa: E402

mal = []


def debe(nombre, hay, esperado):
    if hay != esperado:
        mal.append(f"{nombre}: {hay!r}, se esperaba {esperado!r}")


def lote(n, nif, nombre, sin, con):
    return (f"<cac:TenderResult><cbc:ResultCode>8</cbc:ResultCode><cac:WinningParty><cac:PartyIdentification>"
            f"<cbc:ID schemeName=\"NIF\">{nif}</cbc:ID></cac:PartyIdentification><cac:PartyName><cbc:Name>{nombre}"
            f"</cbc:Name></cac:PartyName></cac:WinningParty><cac:AwardedTenderedProject>"
            f"<cbc:ProcurementProjectLotID>{n}</cbc:ProcurementProjectLotID><cac:LegalMonetaryTotal>"
            f"<cbc:TaxExclusiveAmount currencyID=\"EUR\">{sin}</cbc:TaxExclusiveAmount>"
            + (f"<cbc:PayableAmount currencyID=\"EUR\">{con}</cbc:PayableAmount>" if con else "")
            + "</cac:LegalMonetaryTotal></cac:AwardedTenderedProject></cac:TenderResult>")


def entrada(presup, presup_iva, *lotes):
    return ("<title>Obra de prueba</title><link href=\"https://x/detalle?idEvl=AbCdEf%2FGhIjKlMn%3D\"/>"
            f"<summary type=\"text\">Id licitación: 1/2026; Órgano de Contratación: Alcaldía del Ayuntamiento de Prueba; "
            f"Importe: {presup} EUR; Estado: RES</summary><cbc-place-ext:ContractFolderStatusCode>RES"
            "</cbc-place-ext:ContractFolderStatusCode><cac:ProcurementProject><cac:BudgetAmount>"
            f"<cbc:EstimatedOverallContractAmount currencyID=\"EUR\">{presup}</cbc:EstimatedOverallContractAmount>"
            f"<cbc:TotalAmount currencyID=\"EUR\">{presup_iva}</cbc:TotalAmount><cbc:TaxExclusiveAmount "
            f"currencyID=\"EUR\">{presup}</cbc:TaxExclusiveAmount></cac:BudgetAmount></cac:ProcurementProject>"
            + "".join(lotes))


def iva(c):
    return tuple(c.get(k) for k in app.CAMPOS_IVA_PLACE)


# Formales: una adjudicataria; dos (una con dos lotes); lo adjudicado no fiable; sin importe con IVA
una = app._entry_to_contratos(entrada(1000, 1210, lote(1, "B00000001", "UNA SL", 900, 1089)))
debe("una", [(c["importe_num"], iva(c)) for c in una], [(900.0, (1000.0, 1210.0, 900.0, 1089.0))])
dos = app._entry_to_contratos(entrada(1000, 1210, lote(1, "B00000001", "UNA SL", 300, 363),
                                      lote(2, "B00000002", "DOS SL", 200, 242), lote(3, "B00000001", "UNA SL", 400, 484)))
debe("dos", [(c["importe_num"], iva(c)) for c in dos],
     [(700.0, (1000.0, 1210.0, 700.0, 847.0)), (200.0, (1000.0, 1210.0, 200.0, 242.0))])
unitario = app._entry_to_contratos(entrada(1000, 1210, lote(1, "B00000001", "UNA SL", 3, 3.63)))
debe("precio unitario: se sigue enseñando el presupuesto", [(c["importe_num"], c["importe_tipo"], iva(c)) for c in unitario],
     [(1000.0, "presupuesto", (1000.0, 1210.0, 3.0, 3.63))])
sin_iva = app._entry_to_contratos(entrada(1000, 1210, lote(1, "B00000001", "UNA SL", 900, "")))
debe("sin importe con IVA", iva(sin_iva[0]), (1000.0, 1210.0, 900.0, None))

# Histórico: solo añade, casa por el importe y no toca lo que ya lo tiene ni lo que no es de PLACE
import generar_importes_iva_place as H  # noqa: E402
for entry in (entrada(1000, 1210, lote(1, "B00000001", "UNA SL", 900, 1089)),
              entrada(1000, 1210, lote(1, "B00000001", "UNA SL", 300, 363), lote(2, "B00000002", "DOS SL", 200, 242))):
    nuevos = app._entry_to_contratos(entry)
    viejos = [{k: v for k, v in c.items() if k not in app.CAMPOS_IVA_PLACE} for c in nuevos]
    lic = {app._clave_idevl(nuevos[0]["url"]): H.fila(app, entry)}
    debe("histórico: tocados", app._rellenar_iva_place(viejos, lic), len(nuevos))
    debe("histórico = analizador", viejos, nuevos)
    debe("histórico: segunda vez", app._rellenar_iva_place(viejos, lic), 0)
ajeno = [{"fuente": "PSCP", "url": nuevos[0]["url"], "importe_num": 300.0}]
debe("otra fuente", (app._rellenar_iva_place(ajeno, lic), len(ajeno[0])), (0, 3))
iguales = [dict(viejos[0], importe_num=555.0)]
for k in app.CAMPOS_IVA_PLACE:
    iguales[0].pop(k, None)
app._rellenar_iva_place(iguales, lic)
debe("empresa que no casa por importe: solo el presupuesto", iva(iguales[0]), (1000.0, 1210.0, None, None))

# Menores: el generador lee los cuatro importes y la tabla los guarda; el importe que se enseña, igual que antes
r = G.parsear(entrada(1500, 1815, lote(1, "B00000001", "UNA SL", 1400, 1694)))
debe("menor", (r["sin_iva"], r["con_iva"], r["pres_sin_iva"], r["pres_con_iva"]), (1400.0, 1694.0, 1500.0, 1815.0))
fila = {"id": "place-menores::prueba1", "municipio": "Prueba", "provincia": "madrid", "fuente": "place-menores",
        "organisme": "x", "adjudicatari": "UNA SL", "nif": "B00000001", "import_num": 1400.0, "import_con_iva": 1694.0,
        "presupuesto_sin_iva": 1500.0, "presupuesto_con_iva": 1815.0, "data_adjudicacio": "2026-01-10",
        "tipus_contracte": "Obras", "descripcio": "Obra", "codi_cpv": "", "exercici": "2026"}
sql = ("SELECT import_num, import_con_iva, presupuesto_sin_iva, presupuesto_con_iva FROM contratos_menors_locales "
       "WHERE id='place-menores::prueba1'")
app._guardar_contratos_menors_locales([dict(fila)])
debe("tabla", app._db.execute(sql).fetchone(), (1400.0, 1694.0, 1500.0, 1815.0))
vieja = {k: v for k, v in fila.items() if not k.startswith("presupuesto") and k != "import_con_iva"}
app._guardar_contratos_menors_locales([dict(vieja, import_num=1401.0)])
debe("un fichero sin los campos no los borra", app._db.execute(sql).fetchone(), (1401.0, 1694.0, 1500.0, 1815.0))

print("\n".join(["FALLOS:"] + mal) if mal else "TODO BIEN: presupuesto e importe con IVA guardados; lo demás, igual")
sys.stdout.flush()
os._exit(1 if mal else 0)
