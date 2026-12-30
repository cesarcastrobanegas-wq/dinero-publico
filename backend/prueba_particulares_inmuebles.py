# encoding: utf-8
"""Particulares de contratos de inmuebles: sin nombre, sin NIF y sin dirección (15-12-2026, RGPD).

Todos los nombres, NIF, direcciones y pueblos de esta prueba son INVENTADOS. El repositorio es público: nunca poner
aquí un caso real.

    python backend/prueba_particulares_inmuebles.py

La parte ConApp importa app.py con la red cortada (proxy a un puerto cerrado) y DATA_DIR en una carpeta temporal con
un cache.db vacío, para no tocar el local. Proceso pesado: de uno en uno.
"""
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
import unittest

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

import particulares_inmuebles as P  # noqa: E402

NOMBRE = "Persona Inventada Ejemplo"
NOMBRE2 = "Otra Persona Ficticia"
CALLE = "Calle Inventada nº 99"
ETI = P.ETIQUETA


def contrato(titulo, empresa=NOMBRE, nif="", **extra):
    c = dict(titulo=titulo, empresa=empresa, nif=nif, importe="1.000,00 €", importe_num=1000.0,
             cargo="Autónomo / Persona física", directivo="", licitacion_id="X-1", fuente="PLACE")
    c.update(extra)
    return c


class Regla(unittest.TestCase):
    def test_objeto_si(self):
        for t in (f"Adquisición a título oneroso de inmueble de propiedad particular sito en {CALLE} de Pueblo Ficticio",
                  "Adquisición bien inmueble sito en Plaza Inventada 3",
                  "Arrendamiento de local para oficinas municipales",
                  "Compra de solar en la localidad",
                  "Adquisición 72,04 m2 para vial",
                  "Enajenación de 13 parcelas del patrimonio municipal del suelo",
                  "Arrendamiento del aprovechamiento agrícola de las fincas rústicas",
                  "Constituye el objeto del contrato la compraventa de los siguientes inmuebles: 1) Finca registral",
                  "Adquisición del siguiente bien: - Referencia catastral: 0000000AA0000A0000AA",
                  "Arrendamiento tres plazas de garaje en la calle Ficticia",
                  "Alquiler de vivienda para participantes del proyecto"):
            self.assertTrue(P.objeto_es_inmueble(t), t)

    def test_objeto_no(self):
        for t in ("Adquisición de material para la casa de cultura",
                  "Compra de uniformes para el personal de limpieza de edificios",
                  "Adquisición de caldera para vivienda del Ayuntamiento sita en calle Ficticia",
                  "Alquiler de autobús para desplazamiento a unas bodegas",
                  "alquiler casa de globos para las fiestas",
                  "Colocación de barras para la venta de bebidas durante las fiestas de las Eras",
                  "Servicios notariales: escritura de compraventa de finca",
                  "Tasación para la adquisición de terrenos",
                  "Concesión del servicio de bar en el pabellón municipal",
                  "Suministro de luz de la nave alquilada",
                  ""):
            self.assertFalse(P.objeto_es_inmueble(t), t)

    def test_campo_y_catalan(self):                            # 28-12-2026
        for t in ("Arrendamiento del Ejido y de la Dehesa Boyal", "Arrendamiento del coto de caza",
                  "Alienació de la finca registral 9", "Arrendament d'habitatge",
                  "Adquisición directa por el Ayuntamiento de Ficticio de la vivienda sita en C/ Inventada 9",
                  "Arrendamiento mediante concurso de fincas rústicas"):
            self.assertTrue(P.objeto_es_inmueble(t), t)
        for t in ("Alquiler de montera", "Compra de cotonetes", "Lloguer de material nàutic", "Limpieza del monte",
                  "Adquisición por el Ayuntamiento de Ficticio de material para las viviendas"):
            self.assertFalse(P.objeto_es_inmueble(t), t)

    def test_lo_que_vende_o_cede(self):                        # 28-12-2026: bloque «Ingresos por ventas y cesiones»
        for t, tipo in (("Aprovechamiento de pastos del Monte nº 99", "50"), ("Subasta coto de caza X99999", "50"),
                        ("Enajenación por lotes de dos solares", ""), ("Concesión demanial de sepulturas", ""),
                        ("Arrendamiento del Ejido y de la Dehesa Boyal", "50")):
            self.assertTrue(P.es_particular_inmueble(NOMBRE, "", t, tipo), t)
            self.assertFalse(P.es_particular_inmueble("GANADOS FICTICIOS SL", "", t, tipo), t)
            self.assertTrue(P.puede_tener(json.dumps({"titulo": t, "tipo_place": tipo}, ensure_ascii=False)), t)
        for t, tipo in (("Concesión demanial del bar de la piscina", "50"), ("Arrendamiento Quiosco del Parque", "50"),
                        ("Concesión del puesto nº 9 del Mercado de Abastos", "50"), ("Enajenación de un vehículo", "50"),
                        ("Aprovechamiento de pastos: limpieza del camino", "2")):
            self.assertFalse(P.es_particular_inmueble(NOMBRE, "", t, tipo), t)

    def test_segundo_repaso_no_cambia_nada(self):              # 28-12-2026: paró el flujo semanal dos semanas
        for t in ("alquiler del local ubicado en calle Ficticia nº.   99  9º b, para el año 2026",
                  "Arrendamiento de local en calle Ficticia 9. Otro local en plaza Inventada 8"):
            c = contrato(t)
            self.assertTrue(P.anonimizar_contrato(c))
            self.assertFalse(P.anonimizar_contrato(c), c["titulo"])
            self.assertNotIn("9º b", c["titulo"])

    def test_uso_de_un_vial(self):                             # 29-12-2026: caso de Almuñécar
        vial = "Concesión Administrativa de Uso Privativo de un Bien de Dominio Público “Vial de uso público”"
        self.assertTrue(P.es_particular_inmueble("NOMBRE INVENTADO PRUEBA", "", vial))
        self.assertTrue(P.es_particular_inmueble("NOMBRE INVENTADO PRUEBA", "", "Concesión uso privativo vial bajo"))
        self.assertTrue(P.puede_tener('{"titulo": "%s"}' % vial))
        self.assertFalse(P.es_particular_inmueble("EMPRESA INVENTADA S.L.", "", vial))
        for negocio in ("Concesión demanial para la explotación de tres espacios de restauración en el Mercado Municipal",
                        "Concesión del uso privativo de la vía pública, para explotación de quiosco de helados",
                        "Uso privativo de un tramo de calle para terraza de bar"):
            self.assertFalse(P.es_particular_inmueble("NOMBRE INVENTADO PRUEBA", "", negocio), negocio)

    def test_nombre_dentro_del_objeto(self):                   # 29-12-2026
        n = "INVENTADO PRUEBA, NOMBRE"
        for antes, despues in (
                ("Arrendamiento inmueble Mª Nombre Inventado Prueba para aparcamiento",
                 "Arrendamiento inmueble [nombre omitido] para aparcamiento"),
                ("Inventado Otro Prueba, lloguer terreny", "[nombre omitido], lloguer terreny"),
                ("Arrendamiento de local en la calle Prueba", "Arrendamiento de local en la calle Prueba"),
                ("Adquisición de la casa natal de Nombre Inventado Prueba",
                 "Adquisición de la casa natal de Nombre Inventado Prueba")):
            self.assertEqual(P.quitar_nombre(antes, n), despues)
        d = {"empresa": n, "titulo": "Arrendamiento inmueble Nombre Inventado Prueba, sito en Calle Falsa 3"}
        self.assertTrue(P.anonimizar_contrato(d))
        self.assertNotIn("nventado", json.dumps(d))
        self.assertFalse(P.anonimizar_contrato(d))             # un segundo repaso no cambia nada
        for limpio in P._TITULOS_CON_NOMBRE.values():
            self.assertEqual(P._titulo_sin_nombre(P.quitar_direccion(limpio)), limpio)

    def test_adjudicatario(self):
        self.assertTrue(P.adjudicatario_es_particular(NOMBRE, ""))
        self.assertTrue(P.adjudicatario_es_particular(NOMBRE, "***4567**"))
        self.assertTrue(P.adjudicatario_es_particular("Herederos de " + NOMBRE, "E12345678"))
        self.assertTrue(P.adjudicatario_es_particular("Hermanos Ficticios C.B.", ""))
        for no in (("INMUEBLES INVENTADOS SL", ""), ("Ficticia, S.A.", ""), ("Cualquiera", "B12345678"),
                   ("Banco Inventado", ""), ("Parroquia de San Ficticio", ""), ("No localizada", ""), (ETI, "")):
            self.assertFalse(P.adjudicatario_es_particular(*no), no)

    def test_direccion(self):
        q = P.quitar_direccion
        self.assertEqual(q(f"Adquisición de inmueble sito en {CALLE} de Pueblo Ficticio, para ampliación"),
                         "Adquisición de inmueble sito en [dirección omitida], para ampliación")
        self.assertEqual(q(f"Adquisición de finca en calle Ficticia Nº 10 de Pueblo."),
                         "Adquisición de finca [dirección omitida].")
        self.assertEqual(q("Adquisición de inmueble particular a título oneroso"),
                         "Adquisición de inmueble particular a título oneroso")
        una = q(f"Arrendamiento de vivienda sita en {CALLE}")
        self.assertEqual(q(una), una)                                     # idempotente

    def test_ficha_con_lotes(self):
        d = {"contratos": [contrato(f"Adquisición de inmueble sito en {CALLE}", directivo="Alguien"),
                           contrato("Arrendamiento de fincas rústicas", empresa="Lote", lotes=[
                               {"empresa": NOMBRE2, "nif": "***1234**", "importe_num": 10.0}]),
                           contrato("Suministro de material de oficina"),
                           contrato("Compra de solar", empresa="SOLARES FICTICIOS SL", nif="B12345678")]}
        crudo = json.dumps(d, ensure_ascii=False)
        self.assertTrue(P.puede_tener(crudo))
        self.assertEqual(P.anonimizar_json(d), 3)          # contrato 1, contrato 2 («Lote» parece persona) y su lote
        c = d["contratos"]
        self.assertEqual((c[0]["empresa"], c[0]["nif"], c[0]["cargo"], c[0]["directivo"]), (ETI, "", "", ""))
        self.assertNotIn(CALLE, c[0]["titulo"])
        self.assertEqual(c[1]["lotes"][0]["empresa"], ETI)
        self.assertEqual(c[2]["empresa"], NOMBRE)              # no es un inmueble: autónomo, como siempre
        self.assertEqual(c[3]["empresa"], "SOLARES FICTICIOS SL")
        txt = json.dumps(d, ensure_ascii=False)
        self.assertNotIn(NOMBRE2, txt)
        self.assertEqual(P.anonimizar_json(d), 0)              # idempotente

    def test_prefiltro(self):
        self.assertFalse(P.puede_tener(json.dumps({"titulo": "Suministro de material", "x": "inmueble"})))
        self.assertFalse(P.puede_tener(""))

    def test_menor(self):
        r = {"adjudicatari": NOMBRE, "nif": "***4567**", "descripcio": f"Alquiler de local en {CALLE}"}
        self.assertTrue(P.anonimizar_contrato(r))
        self.assertEqual((r["adjudicatari"], r["nif"]), (ETI, ""))
        self.assertNotIn("Inventada", r["descripcio"])

    def test_enmascarar_nif_ficheros(self):
        tmp = temporal_pruebas.mkdtemp()
        try:
            ruta = os.path.join(tmp, "contratos_menores_prueba.json.gz")
            with gzip.open(ruta, "wt", encoding="utf-8") as f:
                json.dump({"registros": [{"adjudicatari": NOMBRE, "nif": "", "descripcio": "Arrendamiento de nave"},
                                         {"adjudicatari": NOMBRE2, "nif": "", "descripcio": "Reparación de farola"}]}, f)
            script = os.path.join(BASE_DIR, "enmascarar_nif.py")
            r = subprocess.run([sys.executable, script, "--comprobar", ruta], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)                  # queda uno
            subprocess.run([sys.executable, script, "--aplicar", ruta], capture_output=True, text=True, check=True)
            r = subprocess.run([sys.executable, script, "--comprobar", ruta], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout)
            with gzip.open(ruta, "rt", encoding="utf-8") as f:
                regs = json.load(f)["registros"]
            self.assertEqual([x["adjudicatari"] for x in regs], [ETI, NOMBRE2])
            self.assertNotIn(NOMBRE, r.stdout + r.stderr)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class ConApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)   # app deja abierto cache.db
        os.environ.update(DATA_DIR=cls.tmp.name, HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9",
                          I18N_PUBLICADOS="gl,ca,eu")
        import threading
        import app
        cls.app = app
        for hilo in threading.enumerate():
            if hilo.name == "carga-place-menores":
                hilo.join(timeout=900)

    def _ficha(self):
        return {"municipio": "Pueblo Ficticio", "provincia": "zaragoza", "total_contratos": 2, "timestamp": 1.0,
                "contratos": [contrato(f"Adquisición de inmueble sito en {CALLE}"),
                              contrato("Reparación de caminos", empresa=NOMBRE2)]}

    def test_purga_lectura_y_guardado(self):
        a = self.app
        # Lo que había en la base ANTES de la regla (escrito a mano, sin pasar por el guardado)
        with a._db_lock:
            a._db.execute("INSERT OR REPLACE INTO municipios (municipio, data, ts, provincia) VALUES (?,?,?,?)",
                          ("pueblo ficticio", json.dumps(self._ficha(), ensure_ascii=False), 1.0, "zaragoza"))
            a._db.execute("INSERT OR REPLACE INTO contratos_menors_locales (id, municipio, provincia, fuente, adjudicatari, "
                          "nif, import_num, descripcio, ts) VALUES (?,?,?,?,?,?,?,?,?)",
                          ("prueba-pinm-1", "Pueblo Ficticio", "zaragoza", "place-menores", NOMBRE, "***4567**", 500.0,
                           f"Alquiler de local en {CALLE}", 1.0))
            a._db.commit()
        # Al leer UNA ficha ya sale anonimizado aunque la purga no haya pasado
        a._PINM_PENDIENTE["si"] = True
        d = a._db_get_municipio("pueblo ficticio")
        self.assertEqual(d["contratos"][0]["empresa"], ETI)
        self.assertEqual(d["contratos"][1]["empresa"], NOMBRE2)
        # Purga: borra el nombre de la base
        r = a._purgar_particulares_inmuebles(forzar=True)
        self.assertEqual(r.get("municipios_contratos"), 1)
        self.assertEqual(r.get("contratos_menors_locales"), 1)
        with a._db_lock:
            crudo = a._db.execute("SELECT data FROM municipios WHERE municipio='pueblo ficticio'").fetchone()[0]
            menor = a._db.execute("SELECT adjudicatari, nif, descripcio FROM contratos_menors_locales "
                                  "WHERE id='prueba-pinm-1'").fetchone()
        self.assertNotIn(NOMBRE + '"', crudo)
        self.assertNotIn("Inventada", crudo)
        self.assertEqual(menor[:2], (ETI, ""))
        self.assertNotIn("Inventada", menor[2])
        self.assertFalse(a._PINM_PENDIENTE["si"])                  # tras el repaso, las lecturas no pagan el prefiltro
        self.assertEqual(a._purgar_particulares_inmuebles()["hecho_antes"], P.VERSION)   # una vez por versión
        self.assertEqual(a._purgar_particulares_inmuebles(forzar=True).get("municipios_contratos", 0), 0)
        # Guardar una ficha nueva (refresco de PLACE) también lo anonimiza
        a._db_set_municipio("Pueblo Ficticio", self._ficha(), provincia="zaragoza")
        with a._db_lock:
            crudo = a._db.execute("SELECT data FROM municipios WHERE municipio='pueblo ficticio'").fetchone()[0]
        self.assertNotIn(CALLE, crudo)
        self.assertIn(ETI, crudo)

    def test_entidades(self):
        a = self.app
        a._entidades_tablas()
        a._guardar_contratos_entidad("zaragoza:entidad-ficticia", "mancomunidad", "Mancomunidad Ficticia", "zaragoza",
                                     [dict(contrato(f"Arrendamiento de local sito en {CALLE}"), url="https://x/1")])
        with a._db_lock:
            crudo = a._db.execute("SELECT data FROM entidades_locales WHERE clave='zaragoza:entidad-ficticia'").fetchone()[0]
        self.assertNotIn(NOMBRE, crudo)
        self.assertNotIn("Inventada", crudo)
        # Mismo contrato con nombre otra vez (refresco): no se duplica (la huella es la URL)
        a._guardar_contratos_entidad("zaragoza:entidad-ficticia", "mancomunidad", "Mancomunidad Ficticia", "zaragoza",
                                     [dict(contrato(f"Arrendamiento de local sito en {CALLE}"), url="https://x/1")])
        self.assertEqual(len(a._db_get_entidad_local("zaragoza:entidad-ficticia")["contratos"]), 1)

    def test_pintar_en_cuatro_idiomas(self):
        a = self.app
        c = contrato(f"Adquisición de inmueble sito en {CALLE}")
        esperado = {"es": "Particular (persona física)", "gl": "Particular (persoa física)",
                    "ca": "Particular (persona física)", "eu": "Partikularra (pertsona fisikoa)"}
        for lang, txt in esperado.items():
            tok = a._I18N_IDIOMA.set(lang)
            try:
                fila = a._render_fila_contrato(dict(c))
                menor = a._render_fila_contrato_menor({"id": "m", "adjudicatari": NOMBRE, "nif": "***4567**",
                                                       "descripcio": f"Alquiler de local en {CALLE}",
                                                       "import_num": 100.0, "fuente": "place-menores",
                                                       "municipio": "Pueblo Ficticio", "provincia": "zaragoza"})
            finally:
                a._I18N_IDIOMA.reset(tok)
            for html_ in (fila, menor):
                self.assertNotIn(NOMBRE, html_)
                self.assertNotIn("Inventada", html_)
                self.assertNotIn("4567", html_)
                self.assertIn(txt, html_)
                self.assertNotIn("/empresa/", html_)

    def test_rankings_y_empresas(self):
        a = self.app
        self.assertIn(ETI, a._EMPRESA_NO_ATRIBUIBLE)
        self.assertEqual(a._empresa_url(ETI, ""), "")
        top_n, top_imp = a._calcular_rankings([{"contratos": [
            dict(contrato("Compra de solar"), empresa=ETI, importe_num=9e9),
            contrato("Obras", empresa="OBRAS FICTICIAS SL", nif="B12345678")]}])
        self.assertNotIn(ETI, [g["empresa"] for g in top_imp])


if __name__ == "__main__":
    unittest.main(verbosity=2)
