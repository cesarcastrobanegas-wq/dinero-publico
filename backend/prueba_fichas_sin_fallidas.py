# encoding: utf-8
"""Licitaciones que no llegaron a contrato (desiertas, desistidas, con renuncia) fuera de las cifras (06-12-2026).

Comprueba, con un municipio y una entidad INVENTADOS y la red cortada, que una licitación de PLACE con código de
resultado 3/4/5/6/7 y sin adjudicatario:
  1. no cuenta en Contratos, Empresas únicas, Importe total ni en el reparto entre empresas de la ficha;
  2. sale en la ficha, en el bloque «Licitaciones que no llegaron a contrato», con su motivo y no «Resuelto»;
  3. no cuenta en los rankings de empresas, ni en el Índice (n_contratos y adjudicatario), ni en el buscador
     (_totales_ficha) ni en los recuentos de la portada (_db_municipios_ligeros);
  4. sigue GUARDADA: lo que hay en la base no cambia, y una ficha leída sin ellas se guarda con ellas;
  5. si un lote se adjudicó (hay empresa), sí es un contrato;
  6. en la ficha de entidad, lo mismo (cifras y bloque).

    python backend/prueba_fichas_sin_fallidas.py      (proceso pesado: importa la web; de uno en uno)
"""
import json
import os
import re
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
import time
import unittest

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

MUNI, PROV = "Villafalsa de Prueba", "soria"
BLOQUE = "Licitaciones que no llegaron a contrato"


# como llegan del feed de PLACE y se guardan: con "&amp;" (07-12-2026)
URL_PLACE_GUARDADA = ("https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&amp;"
                      "idEvl=inventado%2BAbC%3D")


def contrato(n, empresa, importe, rc="9", estado="RES", nif="B00000000"):
    return {"titulo": f"Contrato inventado {n}", "organo": "Ayuntamiento de Villafalsa", "empresa": empresa,
            "nif": nif, "importe": f"{importe:,.2f}", "importe_num": float(importe), "importe_tipo": "adjudicado",
            "estado": estado, "resultado_code": rc, "licitacion_id": f"EXP-{n}", "url": f"https://ejemplo.invalid/{n}",
            "fuente": "PLACE", "directivo": "", "cargo": ""}


CONTRATOS = [
    contrato(1, "EMPRESA INVENTADA UNO SL", 100_000),
    contrato(2, "EMPRESA INVENTADA DOS SA", 50_000),
    contrato(3, "EMPRESA INVENTADA UNO SL", 25_000),
    # desistida: una concesión enorme por su presupuesto
    dict(contrato(4, "No localizada", 900_000_000, rc="4"), nif="", importe_tipo="presupuesto",
         titulo="Concesión inventada de abastecimiento"),
    dict(contrato(5, "No localizada", 300_000, rc="3"), nif="", importe_tipo="presupuesto",
         titulo="Obra inventada desierta", url=URL_PLACE_GUARDADA),
    dict(contrato(6, "No localizada", 70_000, rc="5"), nif="", importe_tipo="presupuesto",
         titulo="Servicio inventado con renuncia"),
    # lote adjudicado aunque el código sea de desistimiento: hay empresa, es un contrato
    contrato(7, "EMPRESA INVENTADA TRES SL", 10_000, rc="4"),
    # adjudicado sin adjudicatario identificado (no es fallida)
    dict(contrato(8, "No localizada", 5_000, rc="9"), nif=""),
]
REALES_IMPORTE = 100_000 + 50_000 + 25_000 + 10_000 + 5_000


def setUpModule():
    global app
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="sin_fallidas_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", DINERO_HILOS_EN_POST_FORK="1")
    import app as _app
    app = _app
    datos = {"municipio": MUNI, "provincia": PROV, "contratos": [dict(c) for c in CONTRATOS],
             "total_contratos": len(CONTRATOS), "timestamp": time.time()}
    with app._db_lock:
        app._db.execute("INSERT OR REPLACE INTO municipios (municipio, data, ts, provincia) VALUES (?,?,?,?)",
                        (app.clave_municipio(MUNI, PROV), json.dumps(datos), time.time(), PROV))
        app._db.commit()


def guardado():
    with app._db_lock:
        fila = app._db.execute("SELECT data FROM municipios WHERE municipio=?",
                               (app.clave_municipio(MUNI, PROV),)).fetchone()
    return json.loads(fila[0])


def stats(html_):
    bar = html_.split('class="stats-bar">', 1)[1][:2000]
    out = {}
    for v, lab in re.findall(r'<div class="stat"><span>([^<]+)</span>([^<]+)</div>', bar):
        out.setdefault(lab.strip(), v)
    return out


def ficha():
    d = app._db_get_municipio(MUNI, PROV, sin_fallidas=True)
    h = app.render_html([d], muni_filter=MUNI, provincia=PROV)
    return h if isinstance(h, str) else h[0]


class Separacion(unittest.TestCase):
    def test_helper(self):
        d = app._sin_fallidas({"contratos": CONTRATOS, "total_contratos": 8})
        self.assertEqual([c["licitacion_id"] for c in d["licitaciones_fallidas"]], ["EXP-4", "EXP-5", "EXP-6"])
        self.assertEqual(d["total_contratos"], 5)
        self.assertEqual(app._sin_fallidas(d), d, "idempotente")
        self.assertTrue(app._es_licitacion_fallida({"resultado_code": "7", "empresa": "Desierto"}))
        self.assertFalse(app._es_licitacion_fallida({"resultado_code": "4", "empresa": "EMPRESA INVENTADA TRES SL"}))
        self.assertFalse(app._es_licitacion_fallida({"resultado_code": "", "empresa": "No localizada"}))

    def test_lectura_por_defecto_sin_cambios(self):
        d = app._db_get_municipio(MUNI, PROV)
        self.assertEqual(len(d["contratos"]), 8)
        self.assertNotIn("licitaciones_fallidas", d)


class Ficha(unittest.TestCase):
    def test_cifras(self):
        s = stats(ficha())
        self.assertEqual(s.get("Contratos"), "5")
        self.assertEqual(s.get("Empresas únicas"), "3")
        self.assertEqual(s.get("Importe total"), app.fmt_eur(str(float(REALES_IMPORTE))))

    def test_bloque_con_motivo(self):
        h = ficha()
        self.assertIn(BLOQUE, h)
        bloque = h.split(BLOQUE, 1)[1].split("</details>", 1)[0]
        for t in ("Concesión inventada de abastecimiento", "Obra inventada desierta", "Servicio inventado con renuncia"):
            self.assertIn(t, bloque)
        for m in ("Desistida", "Desierta", "Renuncia"):
            self.assertIn(f"<b>{m}</b>", bloque)
        self.assertNotIn("Resuelto", bloque)
        self.assertIn(app.fmt_eur(str(900_000_000.0)), bloque)
        # el enlace a PLACE sale con "&amp;" una sola vez (antes salía "&amp;amp;" y no abría la ficha)
        self.assertIn('href="https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&amp;'
                      'idEvl=inventado%2BAbC%3D"', bloque)
        self.assertNotIn("&amp;amp;", bloque)
        # y fuera del bloque no están: ni en la tabla de contratos ni en las cifras
        resto = h.replace(h.split(BLOQUE, 1)[1].split("</details>", 1)[0], "")
        self.assertNotIn("Concesión inventada de abastecimiento", resto)

    def test_reparto_entre_empresas(self):
        d = app._db_get_municipio(MUNI, PROV, sin_fallidas=True)
        h = app._concentracion_html(d["contratos"], [])
        self.assertNotIn("900.000.000", h)

    def test_sin_fallidas_no_hay_bloque(self):
        self.assertEqual(app._licitaciones_fallidas_html([], "el ayuntamiento"), "")


class Calculos(unittest.TestCase):
    def test_rankings(self):
        datos = app._db_municipios_ligeros(PROV)
        self.assertEqual(datos[0]["total_contratos"], 5)
        top_n, top_imp = app._calcular_rankings(datos)
        self.assertNotIn("No localizada", [g["empresa"] for g in top_n + top_imp])
        self.assertEqual(sum(len(d["contratos"]) for d in datos), 5)

    def test_totales_buscador(self):
        n, imp = app._totales_ficha(app.clave_municipio(MUNI, PROV))
        self.assertEqual(n, 5)
        self.assertAlmostEqual(imp, REALES_IMPORTE)

    def test_indice(self):
        clave = app.clave_municipio(MUNI, PROV)
        pob = {clave: {"municipio": MUNI, "provincia": PROV, "poblacion": 1000}}
        from unittest import mock
        with mock.patch.dict(app.POBLACION, pob, clear=True):
            filas = app._calcular_indice_transparencia()
        f = next(f for f in filas if f["municipio"] == MUNI)
        self.assertEqual(f["n_contratos"], 5)
        det = str(f["componentes"]["adjudicatario"]["detalle"])
        self.assertTrue(det.startswith("4/5 "), det)   # 4 de 5 con adjudicatario (el n.º 8 no está identificado)


class Guardado(unittest.TestCase):
    def test_se_guarda_entero(self):
        d = app._db_get_municipio(MUNI, PROV, sin_fallidas=True)
        self.assertEqual(len(d["contratos"]), 5)
        app._db_set_municipio(MUNI, d, PROV)
        g = guardado()
        self.assertEqual(len(g["contratos"]), 8)
        self.assertEqual(g["total_contratos"], 8)
        self.assertNotIn("licitaciones_fallidas", g)


class Entidad(unittest.TestCase):
    def test_ficha_entidad(self):
        app._entidades_tablas()
        app._guardar_contratos_entidad("ent-inventada", "mancomunidad", "Mancomunidad Inventada", PROV,
                                       [dict(c) for c in CONTRATOS])
        with app._db_lock:
            n, imp = app._db.execute("SELECT n, importe FROM entidades_locales WHERE clave='ent-inventada'").fetchone()
        self.assertEqual(n, 5)
        h, code = app.render_entidad_html({"id": ["ent-inventada"]})
        self.assertEqual(code, 200)
        self.assertIn(BLOQUE, h)
        cab = h.split('class="stats-row"', 1)[1].split("</div>\n  <div", 1)[0]
        self.assertIn(">5</span>", cab)
        self.assertNotIn("900.000.000", cab)


if __name__ == "__main__":
    unittest.main(verbosity=2)
