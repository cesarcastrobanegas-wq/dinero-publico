# encoding: utf-8
"""Prueba de la caja «Comparado con municipios de tamaño parecido» (26-12-2026). Sin red y con datos inventados.

1. municipios_parecidos: a quién se elige, valores, mediana, puesto, empates y faltas de dato.
2. app.py: se calcula una vez por noche, se guarda y se recupera, y la ficha lo pinta en los cuatro idiomas sin
   enlaces a otras fichas, sin JavaScript y sin CSS nuevo.

    python backend/prueba_municipios_parecidos.py      (la parte 2 importa la web: proceso pesado)
"""
import contextvars
import gzip
import json
import os
import sys
import temporal_pruebas

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
import municipios_parecidos as MPAR  # noqa: E402

mal, bien = [], [0]


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


def fila(clave, hab, com="a", n_gasto=30, importe=None, n_menores=70, deuda=0.0, indice=50.0, en_ranking=True):
    return dict(clave=clave, comunidad=com, habitantes=hab, n_gasto=n_gasto,
                importe_formales=hab * 100.0 if importe is None else importe, n_menores=n_menores, deuda=deuda,
                indice=indice, en_ranking=en_ranking)


def modulo():
    # 12 de su comunidad con tamaño parecido: los 10 más cercanos, todos de ella
    fs = [fila(f"a{i}", 1000 + 10 * i) for i in range(13)] + [fila("b0", 1000, "b")]
    e = MPAR.elegir(fs)
    comprobar(e["a0"] == [f"a{i}" for i in range(1, 11)], f"los 10 más cercanos de su comunidad: {e['a0']}")
    comprobar("a6" not in e["a6"] and len(set(e["a6"])) == 10, "nunca él mismo ni repetidos")
    # ciudad sola en su comunidad: se completa con las más cercanas de España, no con pueblos suyos
    fs = ([fila("ciudad", 400000), fila("vecina", 300000)] + [fila(f"p{i}", 2000 + i) for i in range(20)]
          + [fila(f"g{i}", 350000 + 10000 * i, "b") for i in range(12)])
    e = MPAR.elegir(fs)["ciudad"]
    comprobar(e[0] == "vecina" and len(e) == 10 and all(x[0] == "g" for x in e[1:]), f"completa con el resto: {e}")
    # proporción y no resta: a 1.000 le queda más cerca 1.400 que 650
    comprobar(MPAR.elegir([fila("x", 1000), fila("y", 650), fila("z", 1400)])["x"][0] == "z", "cercanía por proporción")

    v = MPAR.valores(fila("x", 1000, importe=1234567.0, n_gasto=1, n_menores=2, deuda=0.0))
    comprobar(v["gasto"] == 1235 and v["deuda"] == 0 and v["menores"] is None, f"valores: {v}")
    v = MPAR.valores(fila("x", 1000, importe=0.0, n_gasto=0, n_menores=0, deuda=None, indice=None))
    comprobar(all(x is None for x in v.values()), f"sin contratos ni deuda no es 0: {v}")
    comprobar(MPAR.valores(fila("x", 1000, n_gasto=30, n_menores=0))["menores"] is None, "sin menores visibles no es 0 %")

    comprobar(MPAR.comparar(5, [1, 2, 3, 4, 6, 7, 8, 9, 10, 11], 0) == (6, 7, 11, False),
              f"mediana y puesto: {MPAR.comparar(5, [1, 2, 3, 4, 6, 7, 8, 9, 10, 11], 0)}")
    comprobar(MPAR.comparar(9, [1, 2, 3, 9, 9, 10], 1)[1:] == (2, 7, True), "empate comparte puesto")
    comprobar(MPAR.comparar(9, [1, 2, 3, None, None, 10], 1) == (None, None, None, False), "con 4 datos no se compara")
    comprobar(MPAR.comparar(None, [1, 2, 3, 4, 5], 1) == (3, None, None, False), "sin dato propio, solo la mediana")

    fs = [fila(f"a{i}", 1000 + i, indice=40.0 + i, en_ranking=i % 2 == 0) for i in range(11)]
    r = MPAR.calcular(fs)
    comprobar(r["a1"]["i"]["indice"] == [41.0, 45.0, None, None, 0, 1], f"muestra pequeña sin puesto: {r['a1']['i']}")
    comprobar(r["a0"]["i"]["indice"][2:4] == [6, 6], f"la muestra pequeña no cuenta entre los demás: {r['a0']['i']}")
    for tipo, titulo, esperado in (
            ("22", "Servicio de estacionamiento regulado", "concesion"), ("31", "Centro deportivo", "concesion"),
            ("", "Concesión del servicio de abastecimiento de agua potable", "concesion"),
            ("2", "Concesión del servicio de limpieza", ""), ("2", "Servicio de limpieza viaria", ""),
            ("8", "Concertación de operación de crédito a largo plazo 2022. Tramitación anticipada", "prestamo"),
            ("", "Operación de préstamo a largo plazo para financiar las obras del auditorio", "prestamo"),
            ("", "Contratación, por el sistema de lotes, de un préstamo a largo plazo", "prestamo"),
            ("", "Operación de tesorería", "prestamo"), ("", "Servicio de préstamo de bicicleta pública", ""),
            ("2", "Gestión del sistema de préstamo municipal de bicicletas", ""), ("3", "Obras. Remanente de tesorería", ""),
            ("2", "Servicio de pago mediante tarjeta de crédito", "")):
        r1 = MPAR.no_es_gasto({"tipo_place": tipo, "titulo": titulo})
        comprobar(r1 == esperado, f"no_es_gasto: {titulo!r} ({tipo}) -> {r1!r}")
    fs = [fila(f"a{i}", 1000 + i, importe=1000.0 * (1000 + i) if i == 1 else None) for i in range(11)]
    fs[1]["faltan"], fs[2]["faltan"] = 10, 3
    r2 = MPAR.calcular(fs)
    comprobar(r2["a1"].get("x") == 1 and r2["a1"]["i"]["gasto"] == [None, 100, None, None, 0, 0]
              and r2["a1"]["i"]["deuda"][2], f"datos incompletos sin puesto: {r2['a1']}")
    comprobar(r2["a0"]["i"]["gasto"][3] == 10 and "x" not in r2["a2"], "el incompleto no cuenta; con pocos que faltan, sí")
    comprobar(r["a0"]["h"] == [1001, 1010] and r["a0"]["c"] == 10, "población y comunidad")


def web():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="parecidos_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", DINERO_HILOS_EN_POST_FORK="1")
    os.environ.pop("EXCLUSION_CLAVE", None)
    # base vacía ya puesta: sin ella la app espera 60 s por si es un disco lento y luego no se fía del disco (no guarda)
    open(os.path.join(os.environ["DATA_DIR"], "cache.db"), "wb").close()
    import app

    def en(lang, f, *a, **k):
        def _f():
            app._I18N_IDIOMA.set(lang)
            return f(*a, **k)
        return contextvars.copy_context().run(_f)

    filas = [{"municipio": p["municipio"], "provincia": p["provincia"], "habitantes": p["poblacion"],
              "comunidad_autonoma": app.COMUNIDAD_AUTONOMA_POR_PROVINCIA[p["provincia"]], "n_contratos": 100,
              "n_formales": 40, "gasto_formales": (40, 1000.0 * i), "indice": 50.0 + i % 40, "en_ranking": True}
             for i, p in enumerate(app.POBLACION.values(), 1)]
    comprobar(app._parecidos_html("Archena", "murcia") == "", "sin calcular, no hay caja")
    with open(app.PARECIDOS_INCOMPLETOS_FILE, encoding="utf-8") as f:
        comprobar(json.load(f)["municipios"] == {}, "lista de incompletos vacía: todos cargados el 1-01-2027")
    # Madrid, incompleto de mentira: así se sigue probando el aviso
    app.PARECIDOS_INCOMPLETOS_FILE = os.path.join(os.environ["DATA_DIR"], "incompletos.json")
    with open(app.PARECIDOS_INCOMPLETOS_FILE, "w", encoding="utf-8") as f:
        json.dump({"municipios": {"madrid": 5000}}, f)
    veces = []
    real = app._parecidos_calcular
    app._parecidos_calcular = lambda fs: veces.append(1) or real(fs)
    app._parecidos_si_toca(filas)
    app._parecidos_si_toca(filas)
    comprobar(len(veces) == 1, f"una vez por noche: {len(veces)}")
    app._PARECIDOS["ts"] -= 86400
    app._parecidos_si_toca(filas)
    comprobar(len(veces) == 2, "a la noche siguiente se rehace")
    comprobar(len(app._PARECIDOS["datos"]) > 8000, f"todos los municipios: {len(app._PARECIDOS['datos'])}")
    # un fallo deja lo de la noche anterior
    app._PARECIDOS["ts"] -= 86400
    app._parecidos_si_toca([{}])
    comprobar(app._PARECIDOS["error"] and len(app._PARECIDOS["datos"]) > 8000, "un fallo no borra lo anterior")
    # un reinicio lo lee del disco; de otra versión no se usa
    app._PARECIDOS.update(datos={}, ts=0.0)
    app._parecidos_cargar()
    comprobar(len(app._PARECIDOS["datos"]) > 8000 and app._PARECIDOS["ts"] > 0, "se recupera del disco")
    guardado = dict(app._PARECIDOS)
    app._PARECIDOS.update(datos={}, ts=0.0)
    with gzip.open(app.PARECIDOS_FILE, "wt", encoding="utf-8") as f:
        json.dump({"version": -1, "ts": 1, "datos": {"x": "{}"}}, f)
    app._parecidos_cargar()
    comprobar(not app._PARECIDOS["datos"], "otra versión no se usa")
    app._PARECIDOS.update(guardado)

    h = en("es", app._parecidos_html, "Archena", "murcia")
    comprobar("Comparado con municipios de tamaño parecido" in h and h.count("<li>") == 4 and h.count("Fuente:") == 4,
              f"cuatro indicadores con su fuente: {h[:300]}")
    comprobar("Los datos no son acusaciones; sirven para hacer preguntas." in h, "la frase de siempre")
    comprobar("?muni=" not in h and "<script" not in h and "<style" not in h, "sin enlaces a fichas, JS ni CSS")
    comprobar(len(gzip.compress(h.encode())) < 1500, f"pesa poco: {len(gzip.compress(h.encode()))} bytes")
    for lang, trozo in (("gl", "municipios da súa comunidade"), ("ca", "Comparat amb municipis"), ("eu", "Antzeko tamainako")):
        t = en(lang, app._parecidos_html, "Archena", "murcia")
        comprobar(trozo in t and "Los datos no son" not in t and "Contratos de los últimos" not in t and "{" not in t,
                  f"traducida en {lang}: {t[:200]}")

    for muni, organo, si in (("Zaragoza", "Gobierno de Zaragoza", 1), ("Zaragoza", "Alcaldía del Ayuntamiento de Zaragoza", 1),
                             ("Zaragoza", "Delegación Territorial del Gobierno de Zaragoza", 0),
                             ("Zaragoza", "Presidencia de la Diputación Provincial de Zaragoza", 0),
                             ("Las Rozas de Madrid", "Junta de Gobierno del Ayuntamiento Las Rozas", 1),
                             ("Las Rozas de Madrid", "Alcaldía del Ayuntamiento de Rozas de Puerto Real", 0),
                             ("San Vicente del Raspeig", "Junta de Gobierno del Ayuntamiento de San Vicente Raspeig", 1),
                             ("Jerez de la Frontera", "Junta de Gobierno Local del Ayuntamiento de Jerez", 1),
                             ("Jerez de la Frontera", "Alcaldía del Ayuntamiento de Jerez de los Caballeros", 0)):
        comprobar(bool(app._regex_anclado(muni).search(app.normalizar(organo))) == bool(si), f"órgano {organo} -> {muni}")
    comprobar(app._cp_esperado_anclaje("Las Rozas de Madrid") == "28" and "39" in str(
        app._cp_esperado_anclaje("Las Rozas de Valdearroyo") or "39"), "código postal de Las Rozas")
    comprobar("datos incompletos" in en("es", app._parecidos_html, "Madrid", "madrid"), "Madrid, incompleto")
    c = {"fecha": "2024-01-01", "empresa": "EMPRESA INVENTADA SL", "importe_num": 1.0}
    datos = [{"municipio": "Archena", "provincia": "murcia", "total_contratos": 1, "contratos": [c]}]
    tit = "Comparado con municipios de tamaño parecido"
    comprobar(tit in en("es", app.render_html, datos, muni_filter="Archena"), "la ficha lleva la caja")
    comprobar(tit not in en("es", app.render_html, datos, muni_filter="Archena", page=2), "solo en la primera página")
    comprobar(tit not in en("es", app.render_html, datos), "el listado no la lleva")


modulo()
if "--rapida" not in sys.argv:
    web()
print(f"{bien[0]} bien, {len(mal)} mal")
for m in mal:
    print("  MAL:", m)
sys.exit(1 if mal else 0)
