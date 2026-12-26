# encoding: utf-8
"""Prueba sin red (21-12-2026): en /rankings, un administrador solo se enseña con el anuncio del BORME (o si es un
autónomo); sin él, «sin administrador», como en la ficha de la empresa. Base vacía en una carpeta temporal, rankings
inventados (nombres de prueba) y la revisión diaria de privacidad pasada sobre la página que sale.

    python backend/prueba_rankings_borme.py      (proceso pesado: importa la web; de uno en uno, ~2 min)
"""
import io
import os
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="rankings_borme_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", FRENO_AUTOMATICOS="0")
    import app
    import revision_privacidad as rp
    for hilo in threading.enumerate():
        if hilo.name == "carga-place-menores":
            hilo.join(timeout=1800)
    mal, bien = [], [0]

    def comprobar(cond, texto):
        if cond:
            bien[0] += 1
        else:
            mal.append(texto)

    con_borme = {"PRUEBA CON BORME SL"}
    original = app._borme_fuente_html

    def fuente(empresa, nif="", b=None):
        if empresa in con_borme:
            return ('<span class="noloc-nota">Según el BORME. <a href="https://www.boe.es/diario_borme/txt.php?'
                    'id=BORME-A-2026-1-28">anuncio ↗</a></span>')
        return ""
    app._borme_fuente_html = fuente
    g = lambda emp, nombre, cargo, nif="B00000001": {"empresa": emp, "directivo": nombre, "cargo": cargo, "nif": nif,
                                                     "n": 9, "importe": 1000.0, "provincia": "murcia"}
    filas = [g("PRUEBA CON BORME SL", "NOMBRE CON BORME", "Administrador único"),
             g("PRUEBA SIN BORME SL", "NOMBRE SIN BORME", "Administrador único", "B00000002"),
             g("PERSONA AUTONOMA", "PERSONA AUTONOMA", app._CARGO_PERSONA_FISICA, ""),
             g("PRUEBA SIN NADIE SL", "", "", "B00000003")]
    comprobar("diario_borme" in (app._rk_fuente_administrador(filas[0]) or ""), "con BORME: falta el anuncio")
    comprobar(app._rk_fuente_administrador(filas[1]) is None, "sin BORME: se enseña el nombre")
    comprobar(app._rk_fuente_administrador(filas[2]) == "", "autónomo: no se enseña")
    comprobar(app._rk_fuente_administrador(filas[3]) is None, "sin administrador: algo que enseñar")

    # La página entera, con esas filas en el ranking nacional y en el de cada provincia.
    app._rankings_empresas_cacheado = lambda provincia=None: (list(filas), list(filas))
    env = {"REQUEST_METHOD": "GET", "PATH_INFO": "/rankings", "QUERY_STRING": "", "HTTP_X_FORWARDED_FOR": "192.0.2.5",
           "HTTP_USER_AGENT": "Mozilla/5.0 Chrome/131.0", "wsgi.input": io.BytesIO(b""), "CONTENT_LENGTH": "0"}
    res = {}
    cuerpo = b"".join(app.app(env, lambda e, c, x=None: res.update(estado=e)))
    pag = cuerpo.decode("utf-8", "replace")
    comprobar(res.get("estado", "")[:3] == "200", f"/rankings da {res.get('estado')}")
    comprobar("NOMBRE CON BORME" in pag, "falta el administrador con anuncio del BORME")
    comprobar("NOMBRE SIN BORME" not in pag, "sale el administrador sin anuncio del BORME")
    hall = [h for h in rp.revisar_pagina("/rankings", pag) if h["tipo"] == "administrador-sin-borme"]
    comprobar(not hall, f"la revisión de privacidad sigue avisando: {hall}")
    app._borme_fuente_html = original

    print(f"{bien[0]} bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    sys.exit(1 if mal else 0)


if __name__ == "__main__":
    main()
