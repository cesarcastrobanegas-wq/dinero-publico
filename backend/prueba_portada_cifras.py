# encoding: utf-8
"""Prueba de las cifras de la portada (revisión de la noche del 16-12-2026). Sin red: base vacía en una carpeta temporal.

1. Empresas únicas: por NIF, como el reparto de la ficha. La misma empresa escrita de dos formas con el mismo NIF
   cuenta una vez; un nombre sin NIF que en otro contrato lleva NIF cuenta en ese NIF; sin NIF, por nombre.
2. Municipios: «Ezkio» e «Itsaso» (dos fichas de un mismo municipio, Ezkio-Itsaso) cuentan una vez.
3. Nota bajo las cifras: dice el periodo (con el porcentaje de formales desde septiembre de 2021 si no son todos),
   que las empresas van por NIF y que el importe es de los formales; con sus traducciones gl/ca/eu.
4. La portada se monta con una versión guardada antigua (6 valores, sin el porcentaje) y con la nueva (7).

Nombres y NIF de la prueba: inventados.

    python backend/prueba_portada_cifras.py      (proceso pesado: importa la web; de uno en uno)
"""
import contextvars
import os
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)


def main():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="portada_cifras_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", DINERO_HILOS_EN_POST_FORK="1")
    os.environ.pop("EXCLUSION_CLAVE", None)
    import app
    mal, bien = [], [0]

    def comprobar(cond, texto):
        if cond:
            bien[0] += 1
        else:
            mal.append(texto)

    # 1. Empresas
    datos = [{"municipio": "Pueblo A", "contratos": [
        {"empresa": "OBRAS PRUEBA, S.L.", "nif": "B00000001", "importe_num": 10.0, "fecha": "2022-01-01"},
        {"empresa": "Obras Prueba SL", "nif": "b-00000001", "importe_num": 5.0, "fecha": "2023-01-01"},
        {"empresa": "OBRAS PRUEBA, S.L.", "nif": "", "importe_num": 1.0, "fecha": "2020-05-01"},
        {"empresa": "SERVICIOS INVENTADOS SA", "nif": "", "importe_num": 1.0, "fecha": "2024-01-01"},
        {"empresa": "", "nif": "", "importe_num": 1.0},
    ]}, {"municipio": "Pueblo B", "contratos": [
        {"empresa": "OTRA INVENTADA SL", "nif": "B00000002", "importe_num": 2.0, "fecha": "2025-01-01"},
        {"empresa": "OTRA INVENTADA, S.L.", "nif": "B00000002", "importe_num": 2.0, "fecha": "2025-02-01"},
    ]}]
    comprobar(app._n_empresas_unicas(datos) == 3,
              f"empresas por NIF: B00000001, B00000002 y la que no tiene NIF -> 3 (salió {app._n_empresas_unicas(datos)})")
    viejo = len({app.normalizar(c["empresa"]) for d in datos for c in d["contratos"] if c["empresa"]})
    comprobar(viejo == 5, f"la cuenta antigua por nombre daba 5 (salió {viejo})")
    for no in app._EMPRESA_NO_ATRIBUIBLE[:1]:
        d2 = [{"municipio": "X", "contratos": [{"empresa": no, "nif": ""}]}]
        comprobar(app._n_empresas_unicas(d2) == 0, "un adjudicatario no atribuible no cuenta")

    # 2. Municipios
    base = [{"municipio": "Ezkio"}, {"municipio": "Itsaso"}, {"municipio": "Itsasondo"}, {"municipio": "Pueblo C"}]
    comprobar(app._n_municipios_reales(base) == 3, f"Ezkio + Itsaso = 1 municipio (salió {app._n_municipios_reales(base)})")
    comprobar(app._n_municipios_reales([{"municipio": "Ezkio"}, {"municipio": "Pueblo C"}]) == 2,
              "con una sola de las partes, cuenta 1")
    comprobar(app._n_municipios_reales(base + [{"municipio": "Región de Murcia"}]) == 3,
              "las fichas especiales siguen fuera")

    # 3. Nota
    def en(lang, f, *a):
        def _f():
            app._I18N_IDIOMA.set(lang)
            return f(*a)
        return contextvars.copy_context().run(_f)

    n96 = en("es", app._portada_nota_cifras_html, 96.9)
    comprobar("de los formales, el 96 % también" in n96 and "por su NIF" in n96 and "contratos formales" in n96,
              f"nota con porcentaje: {n96}")
    n100 = en("es", app._portada_nota_cifras_html, 100.0)
    comprobar("Contratos adjudicados desde septiembre de 2021." in n100, f"nota sin porcentaje: {n100}")
    nn = en("es", app._portada_nota_cifras_html, None)
    comprobar("Contratos menores desde septiembre de 2021." in nn and "adjudicados" not in nn,
              f"sin fechas, la nota no dice nada de los formales: {nn}")
    for lang, trozo in (("gl", "setembro de 2021"), ("ca", "setembre de 2021"), ("eu", "2021eko iraileaz")):
        for pct in (96.0, 100.0):
            t = en(lang, app._portada_nota_cifras_html, pct)
            comprobar(trozo in t and "septiembre" not in t, f"nota traducida en {lang}: {t}")
        comprobar(en(lang, app._t, "Importe de los contratos formales") != "Importe de los contratos formales",
                  f"«Importe de los contratos formales» traducido en {lang}")

    # 4. Portada con versión guardada vieja y nueva
    for v in ((8132, 10, 20, 3, 1.0, "16-12-2026"), (8132, 10, 20, 3, 1.0, 97.2, "16-12-2026")):
        with app._portada_cabecera_lock:
            app._portada_cabecera_memo.update(valor=v, ts=__import__("time").time())
        try:
            h = en("es", app.render_landing_nacional_html, [])
            comprobar("Importe de los contratos formales" in h and "8.132" in h, f"portada con versión de {len(v)} valores")
            if len(v) == 7:
                comprobar("el 97 % también" in h, "la portada lleva la nota con el porcentaje")
            comprobar(app._portada_version_fecha(v) == "16-12-2026", "la fecha sigue siendo el último valor")
        except Exception as e:
            mal.append(f"portada con versión de {len(v)} valores: {type(e).__name__}: {e}")

    # 5. 17-12-2026: la portada de verdad se monta con las fichas REDUCIDAS de la base (_db_municipios_ligeros), sin la
    # fecha de cada contrato. En producción la nota salió «Contratos adjudicados desde septiembre de 2021» (todos).
    for muni, prov, contratos in (
            ("Archena", "murcia", [{"empresa": "OBRAS PRUEBA, S.L.", "nif": "B00000001", "importe_num": 10.0,
                                    "fecha": "2019-03-01", "estado": "ADJ"},
                                   {"empresa": "OBRAS PRUEBA, S.L.", "nif": "B00000001", "importe_num": 10.0,
                                    "fecha": "2022-03-01", "estado": "ADJ"}]),
            ("Abanilla", "murcia", [{"empresa": "OTRA INVENTADA SL", "nif": "B00000002", "importe_num": 1.0,
                                     "fecha": f"2023-0{k}-01", "estado": "ADJ"} for k in range(1, 9)]
                                   + [{"empresa": "SIN FECHA INVENTADA SL", "nif": "B00000003", "importe_num": 1.0,
                                       "estado": "ADJ"}])):
        app._db_set_municipio(muni, {"municipio": muni, "total_contratos": len(contratos), "contratos": contratos,
                                     "timestamp": __import__("time").time()}, prov)
    ligeros = app._db_municipios_ligeros()
    ff = {d["municipio"]: d.get("fechas_formales") for d in ligeros}
    comprobar(ff.get("Archena") == [2, 1] and ff.get("Abanilla") == [8, 8], f"recuentos de fechas en las fichas reducidas: {ff}")
    comprobar(all("fecha" not in c for d in ligeros for c in d["contratos"]), "los contratos reducidos siguen sin fecha")
    with app._portada_cabecera_lock:
        app._portada_cabecera_memo.update(valor=None, ts=0)
    h = en("es", app.render_landing_nacional_html, ligeros)
    comprobar("de los formales, el 90 % también" in h, "portada desde la base: 9 de 10 formales desde sept. 2021 -> 90 %")
    comprobar("Contratos adjudicados desde septiembre de 2021" not in h, "portada desde la base: no dice que todos")

    print(f"{bien[0]} bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    sys.exit(1 if mal else 0)


if __name__ == "__main__":
    main()
