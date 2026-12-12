# encoding: utf-8
"""Textos guardados con entidades HTML («&amp;», «&quot;», «&#39;»...) sin «&amp;amp;» en las fichas (09-12-2026).

PLACE (feed de menores y formales), Getafe, la PSCP y otras fuentes dejan en la base los textos como llegan, con
«&amp;» en vez de «&». En la ficha de Fortuna salía «LALUMIER EVENTOS &amp;amp; COMUNICACIÓN» en el enlace de la
empresa y en el título del enlace al Registro Mercantil. El arreglo está en esc(): primero descodifica las entidades
completas y luego escapa una sola vez. Esta prueba usa nombres INVENTADOS y la red cortada:

  1. esc() y texto_sin_entidades(): «&amp;» → «&amp;» una vez; dobles («&amp;lt;»); «&GT» sin punto y coma intacto;
     lo que viene como «&lt;script&gt;» sale escapado (no se abre ningún hueco);
  2. fila de contrato menor: enlace de la empresa, título del enlace al Registro Mercantil y objeto;
  3. ficha completa de un municipio con un contrato formal (empresa, título y enlace a PLACE);
  4. nombre de empresa enlazado (rankings, ficha de empresa) y fila de fondos UE.

    python backend/prueba_entidades_fichas.py      (proceso pesado: importa la web; de uno en uno)
"""
import json
import os
import sys
import tempfile
import time
import unittest

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

MUNI, PROV = "Villafalsa de las Entidades", "soria"
EMPRESA_GUARDADA = "EVENTOS INVENTADOS &amp; COMUNICACIÓN, S.L."      # como en la base (Fortuna, 09-12-2026)
EMPRESA_HTML = "EVENTOS INVENTADOS &amp; COMUNICACIÓN, S.L."          # como debe salir en el HTML: una sola vez
URL_PLACE_GUARDADA = ("https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&amp;"
                      "idEvl=entidades%2BAbC%3D")

FORMAL = {"titulo": "Arrendamiento de carrozas para el desfile &lt;Batalla inventada&gt;",
          "organo": "Ayuntamiento de Villafalsa &amp; Pedanías", "empresa": "INGENIERÍA INVENTADA &#8211; ARQUITECTURA SL",
          "nif": "B00000001", "importe": "12,345.00", "importe_num": 12345.0, "importe_tipo": "adjudicado",
          "estado": "RES", "resultado_code": "9", "licitacion_id": "EXP-ENT-1", "url": URL_PLACE_GUARDADA,
          "fuente": "PLACE", "directivo": "", "cargo": ""}


def setUpModule():
    global app
    os.environ.update(DATA_DIR=tempfile.mkdtemp(prefix="entidades_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", DINERO_HILOS_EN_POST_FORK="1")
    import app as _app
    app = _app
    datos = {"municipio": MUNI, "provincia": PROV, "contratos": [dict(FORMAL)], "total_contratos": 1,
             "timestamp": time.time()}
    with app._db_lock:
        app._db.execute("INSERT OR REPLACE INTO municipios (municipio, data, ts, provincia) VALUES (?,?,?,?)",
                        (app.clave_municipio(MUNI, PROV), json.dumps(datos), time.time(), PROV))
        app._db.commit()


class Esc(unittest.TestCase):
    def test_una_sola_vez(self):
        self.assertEqual(app.esc(EMPRESA_GUARDADA), EMPRESA_HTML)
        self.assertEqual(app.esc("A & B"), "A &amp; B")
        self.assertEqual(app.esc(app.esc("A & B")), "A &amp; B", "esc dos veces ya no estropea el texto")
        self.assertEqual(app.esc(URL_PLACE_GUARDADA).count("&amp;"), 1)
        self.assertNotIn("&amp;amp;", app.esc(URL_PLACE_GUARDADA))

    def test_entidades_varias(self):
        self.assertEqual(app.texto_sin_entidades("D&#39;ASSEGURANCES"), "D'ASSEGURANCES")
        self.assertEqual(app.texto_sin_entidades("&quot;Evento&quot;"), '"Evento"')
        self.assertEqual(app.texto_sin_entidades("sistema&amp;lt;s"), "sistema<s", "doble codificación")
        self.assertEqual(app.texto_sin_entidades("ING &#8211; ARQ"), "ING – ARQ")
        self.assertEqual(app.texto_sin_entidades("línea&#xD;siguiente"), "línea\rsiguiente")

    def test_sin_punto_y_coma_no_se_toca(self):
        for t in ("M&GT SERVICIOS SL", "R&COPY SL", "A&amp B", "H&J FITNESS", "R&D; SL"):
            self.assertEqual(app.texto_sin_entidades(t), t)
        self.assertEqual(app.esc("M&GT SERVICIOS SL"), "M&amp;GT SERVICIOS SL")

    def test_sin_hueco(self):
        self.assertEqual(app.esc("&lt;script&gt;alert(1)&lt;/script&gt;"), "&lt;script&gt;alert(1)&lt;/script&gt;")
        self.assertEqual(app.esc('&quot; onmouseover=&quot;x'), "&quot; onmouseover=&quot;x")
        self.assertNotIn("<", app.esc("&amp;lt;b&amp;gt;"))

    def test_vacios(self):
        self.assertEqual(app.esc(None), "")
        self.assertEqual(app.esc(0), "")
        self.assertEqual(app.esc(12), "12")


class FilaMenor(unittest.TestCase):
    def fila(self):
        r = {"id": "ent-menor-1", "municipio": MUNI, "provincia": PROV, "fuente": "place-menores", "nif": "",
             "adjudicatari": EMPRESA_GUARDADA, "import_num": 10180.0, "data_adjudicacio": "2026-05-06",
             "tipus_contracte": "Servicios", "organisme": "Ayuntamiento de Villafalsa",
             "descripcio": "Contrato menor para &quot;Evento inventado&quot; d&#39;estiu", "codi_cpv": "", "exercici": "2026"}
        return app._render_fila_contrato_menor(r)

    def test_empresa_y_registro(self):
        h = self.fila()
        self.assertNotIn("&amp;amp;", h)
        self.assertNotIn("&amp;quot;", h)
        self.assertNotIn("&amp;#39;", h)
        self.assertIn(EMPRESA_HTML, h)
        self.assertIn(f"Buscar {EMPRESA_HTML} en el", h, "título del enlace al Registro Mercantil")

    def test_objeto(self):
        h = self.fila()
        self.assertIn("&quot;Evento inventado&quot; d&#x27;estiu", h)


class FichaMunicipio(unittest.TestCase):
    def test_contrato_formal(self):
        d = app._db_get_municipio(MUNI, PROV, sin_fallidas=True)
        h = app.render_html([d], muni_filter=MUNI, provincia=PROV)
        h = h if isinstance(h, str) else h[0]
        self.assertNotIn("&amp;amp;", h)
        self.assertNotIn("&amp;lt;", h)
        self.assertNotIn("&amp;#8211;", h)
        self.assertIn("INGENIERÍA INVENTADA – ARQUITECTURA SL", h)
        self.assertIn("&lt;Batalla inventada&gt;", h)
        self.assertIn('href="https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&amp;'
                      'idEvl=entidades%2BAbC%3D"', h)


class OtrosSitios(unittest.TestCase):
    def test_nombre_de_empresa_enlazado(self):
        h = app._empresa_nombre_html(EMPRESA_GUARDADA, "B00000002")
        self.assertIn(f">{EMPRESA_HTML}</a>", h)

    def test_buscador_json(self):
        # el buscador avanzado pinta con textContent y a.href: aquí no vale escapar, hay que dar el texto plano
        j = app._contrato_json(dict(FORMAL, empresa=EMPRESA_GUARDADA), MUNI)
        self.assertEqual(j["empresa"], "EVENTOS INVENTADOS & COMUNICACIÓN, S.L.")
        self.assertEqual(j["titulo"], "Arrendamiento de carrozas para el desfile <Batalla inventada>")
        self.assertEqual(j["url"], URL_PLACE_GUARDADA.replace("&amp;", "&"))
        r = app.api_buscar("directivo", "zz", [{"municipio": MUNI, "contratos": []}])
        self.assertEqual(r.get("grupos"), [])

    def test_fondos_ue(self):
        f = {"id": "ent-ue-1", "fuente": "kohesio", "provincia": PROV, "municipio": MUNI, "nuts_code": "",
             "titulo": "Proyecto &quot;inventado&quot; de I+D", "beneficiario": "LABORATORIO INVENTADO &amp; CIA SL",
             "nif": "", "rol": "", "importe_num": 1000.0, "fecha_inicio": "2024-01-01", "fecha_fin": "", "url": ""}
        try:
            h = app._render_fila_fondo_ue(f)
        except KeyError as e:          # si la fila necesita otro campo, que lo diga claro
            self.fail(f"falta el campo {e} en la fila inventada")
        self.assertNotIn("&amp;amp;", h)
        self.assertNotIn("&amp;quot;", h)
        self.assertIn("LABORATORIO INVENTADO &amp; CIA SL", h)


if __name__ == "__main__":
    unittest.main(verbosity=2)
