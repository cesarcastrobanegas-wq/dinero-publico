# encoding: utf-8
"""Prueba del periodo en la cabecera de la ficha (noche del 16-12-2026). Sin red: base vacía en una carpeta temporal.

1. Bajo las cifras de la ficha de un municipio sale de qué periodo son los contratos formales: «desde septiembre de
   2021», o desde el primer mes si es posterior (MM/AAAA); los anteriores ya guardados y los que no tienen fecha se
   dicen aparte con su número. Las fechas imposibles (año 0013, 2926) no cuentan como fecha.
2. El título de los contratos menores lleva sus años (· 2021-2026), sin años imposibles; y la frase del reparto
   («en los últimos N años») tampoco los usa.
3. Traducciones gl/ca/eu. 4. En el listado de varios municipios no sale la línea.

Nombres de la prueba: inventados.

    python backend/prueba_ficha_periodo.py      (proceso pesado: importa la web; de uno en uno)
"""
import contextvars
import os
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)


def main():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="ficha_periodo_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", DINERO_HILOS_EN_POST_FORK="1")
    os.environ.pop("EXCLUSION_CLAVE", None)
    import app
    mal, bien = [], [0]

    def comprobar(cond, texto):
        if cond:
            bien[0] += 1
        else:
            mal.append(texto)

    def en(lang, f, *a, **k):
        def _f():
            app._I18N_IDIOMA.set(lang)
            return f(*a, **k)
        return contextvars.copy_context().run(_f)

    P = app._periodo_formales_html
    c = lambda f: {"fecha": f, "empresa": "EMPRESA INVENTADA SL", "importe_num": 1.0}
    h = en("es", P, [c("2021-09-03"), c("2024-01-01")])
    comprobar("Contratos formales desde septiembre de 2021." in h and "Además" not in h and "sin fecha" not in h, h)
    h = en("es", P, [c("2022-03-10"), c("2025-01-01")])
    comprobar("Contratos formales desde 03/2022." in h, f"empieza después: {h}")
    h = en("es", P, [c("2019-05-01"), c("2020-01-01"), c("2023-01-01"), c(""), c("0013-12-08")])
    comprobar("desde septiembre de 2021" in h and "Además, 2 anteriores que ya estaban guardados." in h
              and "2 sin fecha." in h, f"anteriores y sin fecha (la fecha 0013 cuenta como sin fecha): {h}")
    h = en("es", P, [c("2020-01-01"), c("2023-01-01"), c("")])
    comprobar("Además, 1 anterior que ya estaba guardado." in h and "1 sin fecha." in h, f"singulares: {h}")
    comprobar(en("es", P, [c(""), c("0013-01-01")]) == "" and en("es", P, []) == "", "sin ninguna fecha, nada")

    M = app._periodo_menores_txt
    comprobar(M([{"data_adjudicacio": "2021-10-01"}, {"data_adjudicacio": "2026-03-01"},
                 {"data_adjudicacio": "2926-09-24"}, {"data_adjudicacio": ""}]) == " · 2021-2026", "años de los menores")
    comprobar(M([{"data_adjudicacio": "2024-10-01"}]) == " · 2024" and M([]) == "", "un año y ninguno")
    menores = [{"adjudicatari": "EMPRESA INVENTADA SL", "nif": "B00000001", "data_adjudicacio": f"20{a}-05-01"}
               for a in (22, 23, 24)] * 8 + [{"adjudicatari": "EMPRESA INVENTADA SL", "nif": "B00000001",
                                              "data_adjudicacio": "2926-09-24"}]
    rep = en("es", app._concentracion_html, [], menores)
    comprobar("2022-2024" in rep and "2926" not in rep, f"el reparto no usa años imposibles: {rep[:300]}")

    for lang, trozo in (("gl", "setembro de 2021"), ("ca", "setembre de 2021"), ("eu", "2021eko iraileaz")):
        t = en(lang, P, [c("2019-05-01"), c("2023-01-01"), c("")])
        comprobar(trozo in t and "Además" not in t and "sin fecha" not in t, f"traducido en {lang}: {t}")

    datos = [{"municipio": "Pueblo Inventado", "provincia": "murcia", "total_contratos": 2,
              "contratos": [c("2019-05-01"), c("2023-01-01")]}]
    h = en("es", app.render_html, datos, muni_filter="Pueblo Inventado")
    comprobar("ficha-periodo" in h and "Además, 1 anterior" in h, "la ficha de un municipio lleva la línea")
    h = en("es", app.render_html, datos + [{"municipio": "Otro Inventado", "provincia": "murcia", "total_contratos": 1,
                                            "contratos": [c("2023-01-01")]}])
    comprobar("ficha-periodo" not in h, "el listado de varios municipios no la lleva")

    print(f"{bien[0]} bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    sys.exit(1 if mal else 0)


if __name__ == "__main__":
    main()
