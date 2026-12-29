# encoding: utf-8
"""Ficheros de datos del repositorio sin particulares de contratos de inmuebles (15-12-2026, RGPD).

Comprueba que ningún fichero de datos del repositorio lleva el nombre, NIF o dirección de un particular en un contrato
de inmueble (ver particulares_inmuebles.py), y que la web NO vuelve a aplicar los ficheros reescritos solo para eso
(_huella_ya_aplicada): volver a pasarlos añadiría contratos ya archivados o reemplazaría por la lista vieja lo que
haya entrado después. Sin datos reales: las huellas de la prueba son inventadas.

    python backend/prueba_ficheros_sin_particulares.py

La parte ConApp importa app.py con la red cortada y DATA_DIR en una carpeta temporal. Proceso pesado: de uno en uno.
"""
import glob
import gzip
import hashlib
import json
import os
import re
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import particulares_inmuebles as P  # noqa: E402

FICHEROS_GRANDES_APARTE = ("contratos_menores_",)   # se cargan por la purga del arranque, no viven en git así


class Ficheros(unittest.TestCase):
    def test_ningun_particular_en_los_ficheros(self):
        vistos = 0
        for ruta in sorted(glob.glob(os.path.join(AQUI, "*.json.gz")) + glob.glob(os.path.join(AQUI, "*", "*.json.gz"))):
            if os.path.basename(ruta).startswith(FICHEROS_GRANDES_APARTE):
                continue
            try:
                with gzip.open(ruta, "rt", encoding="utf-8") as f:
                    datos = json.load(f)
            except (OSError, ValueError):
                continue
            vistos += 1
            self.assertEqual(P.anonimizar_json(datos), 0, os.path.basename(ruta))
        self.assertGreater(vistos, 45)       # 29-12-2026: también las carpetas (backfill_formales_place_prov: 43 ficheros)
        self.assertGreaterEqual(len(glob.glob(os.path.join(AQUI, "backfill_formales_place_prov", "*.json.gz"))), 43)

    def test_huellas_nuevas_son_las_de_los_ficheros(self):
        src = open(os.path.join(AQUI, "app.py"), encoding="utf-8").read()
        m = re.search(r"_HUELLAS_SOLO_ANONIMIZADAS = \{(.*?)\n\}", src, re.S)
        tabla = dict(re.findall(r'"([\w:]+)": \("\w+", "(\w+)"\)', m.group(1)))
        fichero = {"backfill_galicia_place_sha": "backfill_galicia_place", "backfill_ajuntament_place_sha":
                   "backfill_ajuntament_place", "backfill_nombres_place_sha": "backfill_nombres_place",
                   "correccion_formales_5anios_sha": "correcciones_formales_5anios"}
        for ruta in glob.glob(os.path.join(AQUI, "backfill_formales_place_prov", "*.json.gz")):     # 29-12-2026
            prov = os.path.basename(ruta)[:-len(".json.gz")]
            if prov != "ceuta":              # no llevaba ningún particular: no se ha reescrito
                fichero["backfill_formales_place_sha::" + prov] = "backfill_formales_place_prov/" + prov
        self.assertEqual(set(tabla), set(fichero))
        for clave, nueva in tabla.items():
            with open(os.path.join(AQUI, fichero[clave] + ".json.gz"), "rb") as f:
                self.assertEqual(hashlib.sha256(f.read()).hexdigest()[:16], nueva, clave)
        # Las cinco funciones que aplican esos ficheros pasan por _huella_ya_aplicada
        self.assertEqual(src.count("if fila and _huella_ya_aplicada("), 5)


class ConApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        os.environ.update(DATA_DIR=cls.tmp.name, HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9")
        import threading
        import app
        cls.app = app
        for hilo in threading.enumerate():
            if hilo.name == "carga-place-menores":
                hilo.join(timeout=900)

    def test_huella_ya_aplicada(self):
        a = self.app
        a._HUELLAS_SOLO_ANONIMIZADAS["prueba_inventada_sha"] = ("aaaa000000000001", "bbbb000000000002")
        try:
            f = a._huella_ya_aplicada
            self.assertTrue(f("prueba_inventada_sha", "cccc000000000003", "cccc000000000003"))   # misma huella
            self.assertFalse(f("prueba_inventada_sha", "cccc000000000003", "bbbb000000000002"))  # otra vieja: se aplica
            self.assertFalse(f("prueba_inventada_sha", "aaaa000000000001", "dddd000000000004"))  # fichero distinto
            self.assertFalse(f("otra_clave_sha", "aaaa000000000001", "bbbb000000000002"))       # clave sin entrada
            self.assertIsNone(a._settings_get("prueba_inventada_sha"))
            self.assertTrue(f("prueba_inventada_sha", "aaaa000000000001", "bbbb000000000002"))   # vieja -> nueva
            self.assertEqual(a._settings_get("prueba_inventada_sha"), "bbbb000000000002")       # y se anota
        finally:
            a._HUELLAS_SOLO_ANONIMIZADAS.pop("prueba_inventada_sha", None)


if __name__ == "__main__":
    unittest.main(verbosity=2)
