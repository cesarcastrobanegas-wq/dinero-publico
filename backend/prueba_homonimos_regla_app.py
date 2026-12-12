# encoding: utf-8
"""Regla de homónimos por los datos del órgano, dentro de la web (09-12-2026). Datos INVENTADOS, red cortada.

  1. Con HOMONIMOS_REGLA_ORGANO=1, al leer una entrada de PLACE se guardan el DIR3 del órgano, el de sus padres y el
     NUTS del lugar de ejecución; _cp_de_otra_provincia decide por ellos en un homónimo.
  2. La reubicación de lo guardado: el contrato de Cantabria guardado en Cieza (Murcia) pasa a Cieza (Cantabria); el
     que ya estaba en las dos solo se quita de la mala; lo quitado se ARCHIVA; una sola vez por versión.
  3. Con la regla apagada (como en producción) no se mueve nada y _cp_de_otra_provincia hace lo de siempre.

    python backend/prueba_homonimos_regla_app.py     (proceso pesado: importa la web; de uno en uno)
"""
import json
import os
import sys
import tempfile
import time
import unittest

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

URL = "https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&amp;idEvl={}"
CARPETA = tempfile.mkdtemp(prefix="homonimos_")
EVIDENCIA = os.path.join(CARPETA, "evidencia.json")


def k(n, **kw):
    c = {"titulo": f"Contrato inventado {n}", "organo": "Ayuntamiento de Cieza", "empresa": "EMPRESA INVENTADA SL",
         "nif": "B00000000", "importe": "1.000,00 €", "importe_num": 1000.0 * n, "estado": "ADJ",
         "licitacion_id": f"INV-{n}", "url": URL.format(f"inv{n}"), "fuente": "PLACE", "directivo": "", "cargo": "",
         "resultado_code": "9", "importe_tipo": "adjudicado", "fecha": "2025-05-0" + str(n % 9 + 1)}
    c.update(kw)
    return c


ENTRADA = """<entry><id>x/1</id><link href="https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&amp;idEvl=nuevo1"/>
<title>Obra inventada</title><summary type="text">Id licitación: INV-9; Órgano de Contratación: Ayuntamiento de Cieza; Importe: 1000 EUR; Estado: ADJ</summary>
<cac-place-ext:ContractFolderStatus><cbc-place-ext:ContractFolderStatusCode>ADJ</cbc-place-ext:ContractFolderStatusCode>
<cac-place-ext:LocatedContractingParty><cac:Party><cac:PartyIdentification><cbc:ID schemeName="DIR3">L01390220</cbc:ID></cac:PartyIdentification>
<cac:PartyName><cbc:Name>Ayuntamiento de Cieza</cbc:Name></cac:PartyName></cac:Party>
<cac-place-ext:ParentLocatedParty><cac:PartyIdentification><cbc:ID schemeName="DIR3">L02000039</cbc:ID></cac:PartyIdentification>
<cac:PartyName><cbc:Name>Ayuntamientos</cbc:Name></cac:PartyName></cac-place-ext:ParentLocatedParty></cac-place-ext:LocatedContractingParty>
<cac:ProcurementProject><cac:RealizedLocation><cbc:CountrySubentityCode>ES130</cbc:CountrySubentityCode></cac:RealizedLocation></cac:ProcurementProject>
</cac-place-ext:ContractFolderStatus></entry>"""


def setUpModule():
    global app
    os.environ.update(DATA_DIR=CARPETA, HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9",
                      DINERO_HILOS_EN_POST_FORK="1", HOMONIMOS_REGLA_ORGANO="1", HOMONIMOS_EVIDENCIA=EVIDENCIA)
    with open(EVIDENCIA, "w", encoding="utf-8") as f:
        json.dump({"inv2": {"dir3_organo": "L01390220"}, "inv3": {"cp": "39407"}}, f)
    import app as _app
    app = _app


def guardar(nombre, prov, contratos):
    datos = {"municipio": nombre, "provincia": prov, "contratos": contratos, "total_contratos": len(contratos),
             "timestamp": time.time()}
    app._db_set_municipio(nombre, datos, provincia=prov)


def leer(prov):
    with app._db_lock:
        fila = app._db.execute("SELECT data FROM municipios WHERE municipio=?",
                               (app.clave_municipio("Cieza", prov),)).fetchone()
    return [c["licitacion_id"] for c in json.loads(fila[0])["contratos"]]


class Regla(unittest.TestCase):
    def test_1_lectura_del_xml(self):
        d = app._datos_organo_place(ENTRADA, app._re_tag_block("LocatedContractingParty", ENTRADA))
        self.assertEqual(d["dir3_organo"], "L01390220")
        self.assertEqual(d["dir3_padres"], ["L02000039"])
        self.assertEqual(d["nuts_ejecucion"], "ES130")
        filas = app._entry_to_contratos(ENTRADA)
        self.assertTrue(filas)
        self.assertEqual(filas[0].get("dir3_organo"), "L01390220")

    def test_2_decide_el_dir3(self):
        c = k(1, dir3_organo="L01390220")          # sin CP: antes era «ambiguo» y se descartaba en los dos
        self.assertTrue(app._cp_de_otra_provincia(c, "Cieza", "murcia"))
        self.assertFalse(app._cp_de_otra_provincia(c, "Cieza", "cantabria"))
        c = k(1, organo="Ayuntamiento de Cieza (Murcia)")
        self.assertFalse(app._cp_de_otra_provincia(c, "Cieza", "murcia"))
        self.assertTrue(app._cp_de_otra_provincia(c, "Cieza", "cantabria"))

    def test_3_reubicacion(self):
        # En una carpeta nueva la web no se fía del disco y no reubica nada (bien hecho); aquí el disco es de prueba
        app._DISCO_CONFIABLE = True
        # Por si la web ya la pasó al arrancar (base vacía) y dejó el sello: se quita para probarla con fichas
        with app._db_lock:
            app._db.execute("DELETE FROM settings WHERE clave=?", (app._MIGRACION_HOMONIMOS_ORGANO[0],))
            app._db.commit()
        guardar("Cieza", "murcia", [k(1, cp="30530"), k(2), k(3), k(4)])
        guardar("Cieza", "cantabria", [k(3, cp="39407"), k(5, dir3_organo="L01390220")])
        app.HOMONIMOS_REGLA_ORGANO = False
        self.assertEqual(app._homonimos_reubicar_por_organo(), {}, "apagada no hace nada")
        self.assertEqual(leer("murcia"), ["INV-1", "INV-2", "INV-3", "INV-4"])
        app.HOMONIMOS_REGLA_ORGANO = True
        r = app._homonimos_reubicar_por_organo()
        self.assertEqual(r, {("cieza", "murcia", "cantabria"): (2, 5000.0)})
        self.assertEqual(leer("murcia"), ["INV-1", "INV-4"])
        self.assertEqual(sorted(leer("cantabria")), ["INV-2", "INV-3", "INV-5"])
        with app._db_lock:
            archivados = app._db.execute("SELECT COUNT(*) FROM contratos_formales_archivo WHERE provincia='murcia' "
                                         "AND id LIKE '%idEvl=inv%'").fetchone()[0]
        self.assertEqual(archivados, 2, "lo quitado se archiva, no se borra")
        self.assertEqual(app._homonimos_reubicar_por_organo(), {}, "una sola vez por versión")

    def test_4_apagada_como_siempre(self):
        app.HOMONIMOS_REGLA_ORGANO = False
        try:
            c = k(1, dir3_organo="L01390220")      # sin CP y Cieza tiene rival en PLACE: descartado en los dos
            self.assertTrue(app._cp_de_otra_provincia(c, "Cieza", "murcia"))
            self.assertTrue(app._cp_de_otra_provincia(c, "Cieza", "cantabria"))
        finally:
            app.HOMONIMOS_REGLA_ORGANO = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
