# encoding: utf-8
"""Regla de homónimos de PLACE (homonimos_place.py), con datos INVENTADOS y sin red (09-12-2026).

    python backend/prueba_homonimos_place.py        (ligera: no importa la web)
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import homonimos_place as H  # noqa: E402

URL = "https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&amp;idEvl={}"


def k(n, **kw):
    c = {"titulo": f"Contrato inventado {n}", "organo": "Ayuntamiento de Cieza", "empresa": "EMPRESA INVENTADA SL",
         "importe_num": 1000.0 * n, "url": URL.format(f"inv{n}"), "fuente": "PLACE"}
    c.update(kw)
    return c


class Senales(unittest.TestCase):
    def test_dir3(self):
        self.assertEqual(H.provincia_por_dir3("L01300190"), "murcia")       # Cieza (Murcia): INE 30019
        self.assertEqual(H.provincia_por_dir3("l01390220"), "cantabria")    # minúsculas
        self.assertIsNone(H.provincia_por_dir3("L02000030"))                # diputación: no decide
        self.assertIsNone(H.provincia_por_dir3("L0130019"))                 # mal formado
        self.assertIsNone(H.provincia_por_dir3(""))

    def test_cp(self):
        self.assertEqual(H.provincia_por_cp("30530"), "murcia")
        self.assertEqual(H.provincia_por_cp("48001"), "pais_vasco")
        self.assertIsNone(H.provincia_por_cp("3053"))
        self.assertIsNone(H.provincia_por_cp("99999"))

    def test_nombre(self):
        self.assertEqual(H.provincia_por_nombre_organo("Junta de Gobierno del Ayuntamiento de Cieza (Murcia)"), "murcia")
        self.assertEqual(H.provincia_por_nombre_organo("Ayuntamiento de Moya (Las Palmas)"), "las_palmas")
        self.assertEqual(H.provincia_por_nombre_organo("Ajuntament de Torrent (Valencia/València)"), "valencia")
        self.assertIsNone(H.provincia_por_nombre_organo("Ayuntamiento de Cieza (Organismo Autónomo)"))
        self.assertIsNone(H.provincia_por_nombre_organo("Ayuntamiento de Cieza"))

    def test_nuts(self):
        self.assertEqual(H.provincia_por_nuts("ES620"), "murcia")
        self.assertEqual(H.provincia_por_nuts("ES13"), "cantabria")
        self.assertIsNone(H.provincia_por_nuts("ES52"))                     # comunidad de varias provincias
        self.assertIsNone(H.provincia_por_nuts(""))


class Orden(unittest.TestCase):
    def test_dir3_manda_sobre_cp_y_nuts(self):
        c = k(1, dir3_organo="L01300190", cp="39000", nuts_ejecucion="ES130")
        self.assertEqual(H.provincia_del_organo(c), ("murcia", H.SENAL_DIR3))

    def test_padre(self):
        c = k(1, dir3_organo="LA0000001", dir3_padres=["L02000030", "L01390220"])
        self.assertEqual(H.provincia_del_organo(c), ("cantabria", H.SENAL_DIR3_PADRE))

    def test_cp_antes_que_nombre(self):
        c = k(1, cp="39300", organo="Ayuntamiento de Cieza (Murcia)")
        self.assertEqual(H.provincia_del_organo(c), ("cantabria", H.SENAL_CP))

    def test_nuts_solo_al_final(self):
        self.assertEqual(H.provincia_del_organo(k(1, nuts_ejecucion="ES620")), ("murcia", H.SENAL_NUTS))
        self.assertEqual(H.provincia_del_organo(k(1)), (None, None))

    def test_es_de_otra(self):
        self.assertTrue(H.es_de_otra_provincia(k(1, cp="39300"), "murcia"))
        self.assertFalse(H.es_de_otra_provincia(k(1, cp="30530"), "murcia"))
        self.assertIsNone(H.es_de_otra_provincia(k(1), "murcia"))


class Plan(unittest.TestCase):
    def fichas(self):
        return {
            ("cieza", "murcia"): [k(1, cp="30530"), k(2), k(3), k(4, fuente="BORM", cp="39300")],
            ("cieza", "cantabria"): [k(3), k(5, dir3_organo="L01390220")],
        }

    def test_sin_evidencia_no_mueve_nada(self):
        self.assertEqual(H.plan_reubicacion(self.fichas()), [])

    def test_con_evidencia(self):
        ev = {"inv2": {"dir3_organo": "L01390220"},            # de Cantabria, guardado en Murcia
              "inv3": {"cp": "39300"},                         # en las dos fichas: sobra el de Murcia
              "inv5": {"dir3_organo": "L01300190"}}            # lo que trae el contrato manda sobre la evidencia
        plan = H.plan_reubicacion(self.fichas(), ev)
        mov = {(p["de"], p["contrato"]["url"][-4:]): p for p in plan}
        self.assertEqual(set(mov), {("murcia", "inv2"), ("murcia", "inv3")})
        self.assertEqual(mov[("murcia", "inv2")]["a"], "cantabria")
        self.assertTrue(mov[("murcia", "inv2")]["destino_existe"])
        self.assertFalse(mov[("murcia", "inv2")]["ya_en_destino"])
        self.assertTrue(mov[("murcia", "inv3")]["ya_en_destino"])
        self.assertEqual(mov[("murcia", "inv3")]["senal"], H.SENAL_CP)

    def test_otras_fuentes_no(self):
        plan = H.plan_reubicacion({("cieza", "murcia"): [k(4, fuente="BORM", cp="39300")]})
        self.assertEqual(plan, [])

    def test_destino_sin_ficha(self):
        plan = H.plan_reubicacion({("moya", "cuenca"): [k(1, organo="Ayuntamiento de Moya", cp="35420")]})
        self.assertEqual(len(plan), 1)
        self.assertEqual(plan[0]["a"], "las_palmas")
        self.assertFalse(plan[0]["destino_existe"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
