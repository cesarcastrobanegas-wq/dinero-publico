# encoding: utf-8
"""Cola de revisión, 18-12-2026 (encargo de César):
  1. los candidatos de un caso ya publicado pasan solos a «Convertido en caso» (al subir la pasada semanal y al abrir
     el panel); cada caso de fraccionamiento publicado tiene su línea en _CASOS_COLA;
  2. compras periódicas (prensa y suscripciones, luz, combustible, alimentación) con categoría «periodica» y fuera de
     «los más claros»; obras, calderas, comedores y publicidad no cuentan;
  3. regla 2: un servicio o suministro de 40.000-48.400 € lleva el aviso de posible obra mal clasificada o IVA y sale
     de «los más claros» (las huellas no cambian);
  4. en «los más claros», las sociedades antes que las personas físicas.

    python backend/prueba_revision_18_12.py

Datos inventados salvo los municipios y las empresas de los casos ya publicados en /casos. Importa app.py con la red
cortada y DATA_DIR en una carpeta temporal (proceso pesado: de uno en uno).
"""
import datetime as dt
import gzip
import json
import os
import sqlite3
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
import unittest

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
import indicios_contratos as I  # noqa: E402


class Reglas(unittest.TestCase):
    """Sin la web: indicios_contratos.py."""

    def test_compras_periodicas(self):
        si = ["Suscripción anual a la base de datos jurídica", "Renovación de 40 suscripciones de prensa diaria",
              "Factura de supermercado del mes de octubre: alimentación", "Suministro de energía eléctrica a los puntos de consumo",
              "Adquisición de 10.000 litros de gasóleo para colegios", "Suministro de combustible de automoción",
              "Subministrament d'energia elèctrica a l'enllumenat"]
        no = ["Cambio de caldera de gasóleo a pellets", "Instalación de paneles de energía fotovoltaica",
              "Material de electricidad para instalaciones municipales", "Suministro de alimento para las especies del acuario",
              "Servicio de comedor escolar", "Publicidad institucional en el diario local", "Obras de pavimentación",
              "Mejora energética del alumbrado público alimentado por el cuadro"]
        for d in si:
            self.assertTrue(I.es_compra_periodica([d]), d)
        for d in no:
            self.assertFalse(I.es_compra_periodica([d]), d)
        self.assertFalse(I.es_compra_periodica([si[0], no[-2]]), "todos los contratos tienen que serlo")
        self.assertFalse(I.es_compra_periodica(["Campaña de publicidad institucional"], "DIARIO FICTICIO SL"))
        try:
            I.PUBLICIDAD_MEDIOS_ES_PERIODICA = True
            self.assertTrue(I.es_compra_periodica(["Campaña de publicidad institucional"], "DIARIO FICTICIO SL"))
        finally:
            I.PUBLICIDAD_MEDIOS_ES_PERIODICA = False

    def _cache(self, filas):
        ruta = os.path.join(temporal_pruebas.mkdtemp(prefix="indicios_"), "cache.db")
        db = sqlite3.connect(ruta)
        db.execute("CREATE TABLE contratos_menors_locales (id TEXT, municipio TEXT, provincia TEXT, organisme TEXT, "
                   "adjudicatari TEXT, nif TEXT, import_num REAL, data_adjudicacio TEXT, tipus_contracte TEXT, "
                   "descripcio TEXT, fuente TEXT)")
        db.executemany("INSERT INTO contratos_menors_locales VALUES (?,?,?,?,?,?,?,?,?,?,?)", filas)
        db.commit()
        db.close()
        return ruta

    def test_analizar(self):
        f = "2026-06-01"
        org = "Ayuntamiento de Pueblo Ficticio"
        filas = [
            # regla 2: suministro de 44.800 € (cabría como obra) y uno de 30.000 € (no)
            ("a1", "Pueblo Ficticio", "murcia", org, "CONTADORES FICTICIOS SL", "B11111111", 44800.0, f, "Suministros",
             "Contadores de agua", "place-menores"),
            ("a2", "Pueblo Ficticio", "murcia", org, "MOBILIARIO FICTICIO SL", "B22222222", 30000.0, f, "Suministros",
             "Mobiliario urbano", "place-menores"),
            # regla 2 periódica: suscripción de 20.000 €
            ("a3", "Pueblo Ficticio", "murcia", org, "EDITORIAL FICTICIA SA", "A33333333", 20000.0, f, "Servicios",
             "Suscripción anual a la base de datos jurídica", "place-menores"),
            # regla 1 periódica: dos facturas de combustible
            ("b1", "Pueblo Ficticio", "murcia", org, "GASOLEOS FICTICIOS SL", "B44444444", 14000.0, f, "Suministros",
             "Suministro de gasóleo de calefacción para colegios", "place-menores"),
            ("b2", "Pueblo Ficticio", "murcia", org, "GASOLEOS FICTICIOS SL", "B44444444", 14500.0, "2026-06-05",
             "Suministros", "Suministro de gasóleo de calefacción para el pabellón", "place-menores"),
            # regla 1 normal: dos obras de pavimentación
            ("c1", "Pueblo Ficticio", "murcia", org, "ASFALTOS FICTICIOS SL", "B55555555", 39000.0, f, "Obras",
             "Pavimentación de la calle Mayor", "place-menores"),
            ("c2", "Pueblo Ficticio", "murcia", org, "ASFALTOS FICTICIOS SL", "B55555555", 39500.0, f, "Obras",
             "Pavimentación de la calle Nueva", "place-menores"),
        ]
        cands, _stats = I.analizar(self._cache(filas), dt.date(2026, 12, 18))
        por = {c["adjudicatario"]: c for c in cands}
        a1 = por["CONTADORES FICTICIOS SL"]
        self.assertIn(I.AVISO_POSIBLE_OBRA, a1["avisos"])
        self.assertEqual(a1["puntos"].get("posible_obra_o_iva"), -15)
        self.assertNotIn(I.AVISO_POSIBLE_OBRA, por["MOBILIARIO FICTICIO SL"]["avisos"])
        self.assertEqual(por["EDITORIAL FICTICIA SA"]["categoria"], "periodica")
        self.assertEqual(por["GASOLEOS FICTICIOS SL"]["categoria"], "periodica")
        self.assertIn(I.AVISO_COMPRA_PERIODICA, por["GASOLEOS FICTICIOS SL"]["avisos"])
        self.assertEqual(por["ASFALTOS FICTICIOS SL"]["categoria"], "")
        # las huellas no dependen de los ajustes (lo ya decidido se conserva)
        self.assertEqual(a1["huella"], __import__("hashlib").sha256(b"menor-sobre-umbral-v1|a1").hexdigest()[:20])


class Panel(unittest.TestCase):
    """Con la web: marcar casos publicados y el orden de «los más claros»."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        os.environ.update(DATA_DIR=cls.tmp.name, HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9",
                          ADMIN_TOKEN="token-de-prueba-revision-18-12")
        import threading
        import app
        cls.app = app
        for hilo in threading.enumerate():
            if hilo.name == "carga-place-menores":
                hilo.join(timeout=900)

    def _cand(self, huella, municipio, adj, nif, desc, puntos=85, pf=False, regla="fraccionamiento-v2", **extra):
        c = {"huella": huella, "regla": regla, "categoria": "", "municipio": municipio, "provincia": "murcia",
             "organismo": f"Ayuntamiento de {municipio}", "adjudicatario": adj, "nif": nif, "persona_fisica": pf,
             "tipo": "obras", "umbral": 40000.0, "n_contratos": 2, "suma": 79000.0, "dias": 0, "pegados_al_umbral": 2,
             "desde": "2026-09-24", "hasta": "2026-09-24", "puntuacion": puntos, "puntos": {}, "avisos": [],
             "contratos": [{"id": huella + "-1", "fecha": "2026-09-24", "importe": 39500.0, "descripcion": desc,
                            "fuente": "place-menores"}]}
        c.update(extra)
        return c

    def _subir(self, cands):
        crudo = gzip.compress("\n".join(json.dumps(c, ensure_ascii=False) for c in cands).encode())
        return self.app._subir_revision_candidatos(crudo, forzar=True)

    def _estado(self, huella):
        with self.app._db_lock:
            return self.app._db.execute("SELECT estado, nota FROM revision_candidatos WHERE huella=?",
                                        (huella,)).fetchone()

    def test_1_casos_publicados_se_marcan_solos(self):
        a = self.app
        publicados = {c["slug"] for c in a._CASOS}
        # cada caso de fraccionamiento publicado tiene su línea (si se publica uno nuevo sin ella, esto falla)
        for lista in ("_CASOS_BORRADOR_20261014", "_CASOS_PUBLICAR_20261130", "_CASOS_PUBLICAR_20261214"):
            for c in getattr(a, lista):
                self.assertIn(c["slug"], a._CASOS_COLA, f"{c['slug']} sin línea en _CASOS_COLA")
        self.assertTrue(set(a._CASOS_COLA) <= publicados, "línea de un caso que no está publicado")
        code, r = self._subir([
            self._cand("caso0000000000000001", "O Pino", "COSMALCA S.L.", "B00000001", "Mellora de acceso"),
            self._cand("caso0000000000000002", "O Pino", "OTRA EMPRESA FICTICIA SL", "B00000002", "Pista agroforestal"),
            self._cand("caso0000000000000003", "Utrera", "NOMBRE INVENTADO", "***1234**", "Piscina municipal de prueba",
                       pf=True, regla="fraccionamiento-v2"),
            self._cand("caso0000000000000004", "Cehegín", "LIMCAMAR, S.L.", "B00000004", "Limpieza de colegios"),
        ])
        self.assertEqual(code, 200)
        self.assertEqual(r.get("marcados_caso_publicado"), 3, r)
        est, nota = self._estado("caso0000000000000001")
        self.assertEqual(est, "caso")
        self.assertIn("/casos/o-pino-mellora-accesos-cinco-contratos-mismo-dia", nota)
        self.assertEqual(self._estado("caso0000000000000002")[0], "pendiente")
        self.assertEqual(self._estado("caso0000000000000003")[0], "caso")
        # uno en seguimiento también pasa; uno descartado no se toca
        with a._db_lock:
            a._db.execute("UPDATE revision_candidatos SET estado='seguimiento', nota='mirar' WHERE huella='caso0000000000000004'")
            a._db.execute("UPDATE revision_candidatos SET estado='pendiente' WHERE huella='caso0000000000000001'")
            a._db.commit()
        self.assertEqual(a._revision_marcar_casos_publicados(), 2)
        est, nota = self._estado("caso0000000000000004")
        self.assertEqual(est, "caso")
        self.assertTrue(nota.startswith("mirar · Publicado: /casos/cehegin"), nota)
        self.assertEqual(a._revision_marcar_casos_publicados(), 0, "marca dos veces")

    def test_2_mas_claros_sociedades_antes(self):
        a = self.app
        with a._db_lock:
            a._db.execute("DELETE FROM revision_candidatos")
            a._db.commit()
        self._subir([
            self._cand("claro000000000000001", "Pueblo Ficticio", "NOMBRE INVENTADO UNO", "***1111**", "Obra uno", 95, pf=True),
            self._cand("claro000000000000002", "Pueblo Ficticio", "NOMBRE INVENTADO DOS", "***2222**", "Obra dos", 94, pf=True),
            self._cand("claro000000000000003", "Pueblo Ficticio", "SOCIEDAD FICTICIA SL", "B00000003", "Obra tres", 70),
            self._cand("claro000000000000004", "Pueblo Ficticio", "COMPRAS FICTICIAS SL", "B00000005", "Suscripción", 99,
                       categoria="periodica"),
            self._cand("claro000000000000005", "Pueblo Ficticio", "CONTADORES FICTICIOS SL", "B00000006", "Contadores",
                       99, regla="menor-sobre-umbral-v1", avisos=["posible obra mal clasificada o importe con IVA: ..."]),
            self._cand("claro000000000000006", "Pueblo Ficticio", "OTRA SOCIEDAD FICTICIA SL", "B00000007", "Ropa", 60,
                       regla="menor-sobre-umbral-v1"),
        ])
        r = a._revision_cola_html({"vista": ["semana"]}, "cookie-de-prueba")
        html = r[2].decode() if isinstance(r, tuple) else r
        html = html if isinstance(html, str) else html.decode()
        i3, i1, i2 = (html.find(f"claro00000000000000{n}") for n in (3, 1, 2))
        self.assertTrue(0 <= i3 < i1 < i2, (i3, i1, i2))
        self.assertNotIn("claro000000000000004", html, "una compra periódica entre los más claros")
        self.assertNotIn("claro000000000000005", html, "una posible obra mal clasificada entre los más claros")
        self.assertIn("claro000000000000006", html)
        # el filtro de categoría las encuentra
        r = a._revision_cola_html({"categoria": ["periodica"]}, "cookie-de-prueba")
        html = r[2].decode() if isinstance(r, tuple) else r
        self.assertIn("claro000000000000004", html)
        self.assertIn("Compras periódicas", html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
