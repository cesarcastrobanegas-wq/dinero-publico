# encoding: utf-8
"""Revisión diaria del 15-12-2026: saltos de línea codificados en los menores («&#xD;»), /fondos-ue sin fechas ya
pasadas, rankings de empresas agrupados por NIF y noindex de fichas de empresa (gl/ca/eu y NIF de relleno).

    python backend/prueba_revision_15_12.py

Datos inventados. Importa app.py con la red cortada y DATA_DIR en una carpeta temporal (proceso pesado: de uno en uno).
"""
import os
import re
import sys
import tempfile
import unittest

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)


class Revision(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        os.environ.update(DATA_DIR=cls.tmp.name, HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9",
                          I18N_PUBLICADOS="gl,ca,eu")
        import threading
        import app
        cls.app = app
        for hilo in threading.enumerate():
            if hilo.name == "carga-place-menores":
                hilo.join(timeout=900)

    # ── a) «&#xD;» ──────────────────────────────────────────────────────────────────────────────────────────────
    def test_sin_saltos_codificados(self):
        f = self.app.sin_saltos_codificados
        self.assertEqual(f("el servicio de mudanza del archivo municipal.&#xD;"), "el servicio de mudanza del archivo municipal.")
        self.assertEqual(f("uno&#xD;&#xA;dos"), "uno dos")
        self.assertEqual(f("uno&amp;#xD;"), "uno")
        self.assertEqual(f("tres&#13;&#10;cuatro &#9; cinco"), "tres cuatro cinco")
        for igual in ("I+D &amp; más", "Calle Mayor &#38; Co", "", None, "sin nada"):
            self.assertEqual(f(igual), igual)

    def test_menores_guardar_limpiar_y_pintar(self):
        a = self.app
        a._guardar_contratos_menors_locales([{
            "id": "prueba-1512-a", "municipio": "Pueblo Ficticio", "provincia": "murcia", "fuente": "place-menores",
            "organisme": "", "adjudicatari": "OBRAS FICTICIAS SL", "nif": "B12345678", "import_num": 100.0,
            "data_adjudicacio": a.datetime.now().strftime("%Y-%m-%d"), "tipus_contracte": "Servicios",
            "descripcio": "el servicio de mudanza del archivo municipal.&#xD;", "codi_cpv": "", "exercici": ""}])
        with a._db_lock:
            a._db.execute("INSERT OR REPLACE INTO contratos_menors_locales (id, municipio, provincia, fuente, adjudicatari, "
                          "nif, import_num, descripcio, ts) VALUES (?,?,?,?,?,?,?,?,?)",
                          ("prueba-1512-b", "Pueblo Ficticio", "murcia", "place-menores", "OTRA FICTICIA SL", "B87654321",
                           50.0, "reparación de farolas&#xD;&#xA;", 1.0))
            a._db.commit()
            desc_a = a._db.execute("SELECT descripcio FROM contratos_menors_locales WHERE id='prueba-1512-a'").fetchone()
        self.assertEqual(desc_a[0], "el servicio de mudanza del archivo municipal.")
        fila = a._render_fila_contrato_menor({"id": "x", "adjudicatari": "OTRA FICTICIA SL", "nif": "B87654321",
                                              "descripcio": "reparación de farolas&#xD;", "import_num": 50.0,
                                              "fuente": "place-menores"})
        self.assertNotIn("#xD", fila)
        a._settings_set(a._SALTOS_MENORES_CLAVE, "")
        self.assertGreaterEqual(a._limpiar_saltos_menores(), 1)
        with a._db_lock:
            desc_b = a._db.execute("SELECT descripcio FROM contratos_menors_locales WHERE id='prueba-1512-b'").fetchone()
        self.assertEqual(desc_b[0], "reparación de farolas")
        self.assertEqual(a._limpiar_saltos_menores(), 0)                          # una vez

    # ── b) /fondos-ue ───────────────────────────────────────────────────────────────────────────────────────────
    def test_fondos_ue_sin_fechas_pasadas(self):
        a = self.app
        src = open(os.path.join(BASE_DIR, "app.py"), encoding="utf-8").read()
        self.assertIsNone(re.search(r"previst[oa]s? para (finales de )?(octubre|noviembre) de 2026", src))
        textos = ["Todavía no están las ayudas agrarias (PAC); las añadiremos más adelante, sin fecha cerrada.",
                  "Todavía no están FEDER y FSE+ 2021-2027; los añadiremos más adelante, sin fecha cerrada.",
                  "Todavía no está el Plan de Recuperación (Next Generation EU); lo añadiremos más adelante, sin "
                  "fecha cerrada."]
        for t in textos:
            self.assertIn(t[:60], src)
        for lang in ("gl", "ca", "eu"):
            cat = a._I18N_CATALOGOS.get(lang, {})
            for t in textos:
                self.assertTrue(cat.get(t), f"{lang}: sin traducir «{t[:40]}»")

    # ── c) rankings por NIF ─────────────────────────────────────────────────────────────────────────────────────
    def test_rankings_por_nif(self):
        a = self.app

        def c(emp, nif, imp):
            return {"empresa": emp, "nif": nif, "importe": "x", "importe_num": imp, "licitacion_id": emp + str(imp)}
        datos = [{"contratos": [c("LIMPIEZAS FICTICIAS, S.A.U.", "A12345674", 100.0),
                                c("Limpiezas Ficticias S.A.", "A12345674", 50.0),
                                c("LIMPIEZAS FICTICIAS SAU", "", 30.0),          # sin NIF: se suma a su único NIF
                                c("OBRAS FICTICIAS SL", "B11223344", 120.0),
                                c("Obras Ficticias SL", "B99887766", 10.0)]}]  # mismo nombre, otro NIF: aparte
        top_n, top_imp = a._calcular_rankings(datos)
        por_nif = {g["nif"]: g for g in top_imp}
        self.assertEqual(len(top_imp), 3)
        self.assertEqual((por_nif["A12345674"]["n"], por_nif["A12345674"]["importe"]), (3, 180.0))
        self.assertEqual(por_nif["A12345674"]["empresa"], "LIMPIEZAS FICTICIAS, S.A.U.")   # la variante con más importe
        self.assertEqual(top_imp[0]["nif"], "A12345674")
        self.assertEqual(por_nif["B99887766"]["n"], 1)
        self.assertNotIn("_nombres", top_imp[0])

    # ── 4) noindex de fichas de empresa ─────────────────────────────────────────────────────────────────────────
    def test_noindex_empresas(self):
        a = self.app
        self.assertTrue(a._i18n_ficha_de_datos("/empresa/B12345674"))
        self.assertTrue(a._i18n_sin_traduccion("/empresa/n-obras-ficticias"))
        self.assertFalse(a._i18n_ficha_de_datos("/rankings"))
        for relleno in ("B00000000", "A00000000", "A11111111", "B99999999", "B12345674"[:1] + "1234567" + "4"):
            self.assertTrue(a._nif_de_relleno(relleno), relleno)
        for normal in ("A13579246", "B11223344", "", "n-algo", "12345678Z"):
            self.assertFalse(a._nif_de_relleno(normal), normal)


if __name__ == "__main__":
    unittest.main(verbosity=2)
