# encoding: utf-8
"""Caja «Comparado con municipios de tamaño parecido» de la ficha de municipio (26-12-2026, idea de LinkedIn).

Este módulo solo calcula: recibe filas ya leídas y devuelve datos; ni base de datos, ni red, ni web. app.py lo llama
UNA vez por noche desde el hilo del Índice (_parecidos_si_toca), guarda el resultado en DATA_DIR y la ficha solo lo lee.

Con quién se compara: los 10 municipios más cercanos en población. Primero los de su comunidad cuya población esté entre
2/3 y 3/2 de la suya (sin ese límite, Murcia capital se compararía con pueblos solo por ser de su Región); si no llegan
a 10, se completa con los más cercanos del resto de España. La cercanía es de proporción, no de resta: 500 y 1.000
habitantes están tan lejos como 50.000 y 100.000.

Indicadores (todos con la ventana de 5 años del proyecto, ver alcance.py):
  gasto    importe adjudicado en contratos FORMALES por habitante, con las reglas de importes R1-R8. Sin los menores:
           el 45 % de los municipios no tiene ninguno en las fuentes y en los pueblos pesan un tercio del importe
           (medido con la copia del 05-11-2026), así que sumarlos haría parecer que gasta más quien más publica.
           Sin concesiones (las pagan sobre todo los usuarios) ni préstamos (es dinero que entra y se devuelve): decisión
           de César del 26-12-2026, solo para esta caja; el importe total de la ficha no cambia (ver no_es_gasto).
           Sin ningún contrato formal localizado no es 0 €: es «sin datos».
  menores  % de contratos menores sobre el total (en número). Sin ningún menor en las fuentes, «sin datos» y no 0 %;
           con menos de MIN_CONTRATOS contratos, también (con tres contratos, uno más cambia 25 puntos).
  deuda    deuda viva por habitante (Ministerio de Hacienda). 0 € sí es un dato.
  Los dos primeros no se comparan («datos incompletos») si sabemos que a la ficha le falta más de MAX_FALTAN de sus
  contratos formales (municipios_incompletos.json): ni tienen puesto ni entran en la mediana de los demás.
  indice   Índice de Transparencia. Los de «muestra pequeña» enseñan su nota pero ni tienen puesto ni entran en la
           mediana (decisión de César del 09-10-2026: no tienen posición en ningún sitio).

El puesto va de mayor a menor (1.º = el valor más alto, ni mejor ni peor) y los empates comparten puesto; se compara el
valor redondeado, que es el que se ve. Con menos de MIN_CON_DATO parecidos con dato no hay mediana ni puesto."""
import bisect
import math
import re
import statistics

try:
    from .reglas_importes import TIPOS_CONCESION, TIPOS_GASTO, normal
except ImportError:
    from reglas_importes import TIPOS_CONCESION, TIPOS_GASTO, normal

VERSION = 3               # súbase si cambia el cálculo: el fichero guardado se rehace
CUANTOS = 10
FACTOR = 1.5              # «parecido» dentro de la comunidad: entre 1/FACTOR y FACTOR veces su población
MIN_CON_DATO = 5
MIN_CONTRATOS = 20        # el mismo mínimo que el ranking del Índice
MAX_FALTAN = 0.1          # licitaciones localizadas sin cargar / (contratos formales cargados + esas)
INDICADORES = ("gasto", "menores", "deuda", "indice")
DECIMALES = {"gasto": 0, "menores": 1, "deuda": 0, "indice": 1}


_RE_PRESTAMO = re.compile(
    r"\b(?:operaci\w+|contrat\w+|concert\w+|concierto|concesion|formalizacion|poliza|linea|apertura)\b.{0,60}?"
    r"\b(?:prestamos?|creditos?|endeudamiento|endeudadiento)\b"
    r"|^(?:prestamos?|creditos?|endeudamiento)\b|\boperaci\w+ (?:de )?tesoreria\b")
# prestar bicicletas o libros, llevar la contabilidad de la deuda, asesorar o cobrar: servicios que se pagan
_RE_NO_PRESTAMO = re.compile(
    r"\b(?:bici\w*|libros?|bibliotecas?|asesor\w*|consultoria|plataforma|software|licencias?|gestion|seguro|"
    r"recaudacion|(?:servicio|suministro)\b.{0,60}\b(?:prestamo|credito)s?|sistema (?:municipal |publico )?de prestamo|"
    r"tarjetas?|creditos? "
    r"(?:de carbono|fotovoltaic\w*|horari\w*|formativ\w*))\b")
_RE_CONCESION = re.compile(r"^(?:contrat\w+ (?:de |para )?(?:la )?)?concesion (?:administrativa )?(?:de |del |para )(?:la |el |los |las )?"
                           r"(?:servicios?|obras?|gestion|explotacion)\b")


def no_es_gasto(c):
    """«concesion», «prestamo» o "" si el contrato suma como gasto en la caja. El código de PLACE manda; sin código, el título."""
    tipo = str(c.get("tipo_place") or "")
    if tipo in TIPOS_CONCESION:
        return "concesion"
    t = normal(c.get("titulo"))
    if tipo not in ("1", "3") and _RE_PRESTAMO.search(t) and not _RE_NO_PRESTAMO.search(t):
        return "prestamo"
    if tipo not in TIPOS_GASTO and _RE_CONCESION.search(t):
        return "concesion"
    return ""


def _cercanos(orden, logs, i, cuantos, vale=lambda j: True, tope=math.inf):
    """Hasta `cuantos` índices de `orden` (por población), los más cercanos a la posición i por proporción."""
    out, a, b = [], i - 1, i + 1
    while len(out) < cuantos and (a >= 0 or b < len(orden)):
        da = logs[i] - logs[a] if a >= 0 else math.inf
        db = logs[b] - logs[i] if b < len(orden) else math.inf
        if min(da, db) > tope:
            break
        if da <= db:
            j, a = a, a - 1
        else:
            j, b = b, b + 1
        if vale(j):
            out.append(orden[j])
    return out


def elegir(filas):
    """{clave: [claves de los parecidos]}. filas: dicts con clave, comunidad y habitantes (> 0)."""
    def ordenar(fs):
        fs = sorted(fs, key=lambda f: (f["habitantes"], f["clave"]))
        return fs, [math.log(f["habitantes"]) for f in fs]
    por_com = {}
    for f in filas:
        por_com.setdefault(f["comunidad"], []).append(f)
    todos, logs_t = ordenar(filas)
    pos_t = {f["clave"]: i for i, f in enumerate(todos)}
    out = {}
    for com, fs in por_com.items():
        fs, logs = ordenar(fs)
        for i, f in enumerate(fs):
            suyos = _cercanos(fs, logs, i, CUANTOS, tope=math.log(FACTOR) + 1e-9)
            if len(suyos) < CUANTOS:
                suyos = suyos + _cercanos(todos, logs_t, pos_t[f["clave"]], CUANTOS - len(suyos),
                                          vale=lambda j: todos[j]["comunidad"] != com)
            out[f["clave"]] = [x["clave"] for x in suyos]
    return out


def valores(f):
    """{indicador: valor o None} de una fila con habitantes, importe_formales, n_gasto, n_menores, deuda, indice."""
    h = f["habitantes"]
    n = f["n_gasto"] + f["n_menores"]
    crudo = {
        "gasto": f["importe_formales"] / h if f["n_gasto"] and f["importe_formales"] > 0 else None,
        "menores": 100.0 * f["n_menores"] / n if f["n_menores"] and n >= MIN_CONTRATOS else None,
        "deuda": f["deuda"] / h if f["deuda"] is not None else None,
        "indice": f["indice"],
    }
    return {k: None if v is None else round(v, DECIMALES[k]) for k, v in crudo.items()}


def incompleto(f):
    faltan = f.get("faltan") or 0
    return faltan > 0 and faltan / (f["n_gasto"] + faltan) > MAX_FALTAN


def comparar(propio, otros, decimales):
    """(mediana de los otros, puesto, de cuántos, hay empate) o (None, None, None, False) si faltan datos."""
    otros = sorted(v for v in otros if v is not None)
    if len(otros) < MIN_CON_DATO:
        return None, None, None, False
    mediana = round(statistics.median(otros), decimales)
    if propio is None:
        return mediana, None, None, False
    mayores = len(otros) - bisect.bisect_right(otros, propio)
    return mediana, 1 + mayores, len(otros) + 1, propio in otros


def calcular(filas):
    """{clave: {"p": [claves], "c": cuántos de su comunidad, "h": [mín., máx. de población],
    "i": {indicador: [valor, mediana, puesto, de cuántos, empate, muestra pequeña]}}}, y "x": 1 si los contratos están
    incompletos."""
    filas = [f for f in filas if (f.get("habitantes") or 0) > 0]
    por_clave = {f["clave"]: f for f in filas}
    vals = {k: valores(f) for k, f in por_clave.items()}
    cojos = {k for k, f in por_clave.items() if incompleto(f)}
    for k in cojos:
        vals[k].update(gasto=None, menores=None)
    out = {}
    for clave, parecidos in elegir(filas).items():
        f, suyo, ind = por_clave[clave], vals[clave], {}
        for k in INDICADORES:
            otros = [vals[p][k] for p in parecidos if k != "indice" or por_clave[p]["en_ranking"]]
            pequena = k == "indice" and suyo[k] is not None and not f["en_ranking"]
            mediana, puesto, de, empate = comparar(None if pequena else suyo[k], otros, DECIMALES[k])
            ind[k] = [suyo[k], mediana, puesto, de, int(empate), int(pequena)]
        habs = [por_clave[p]["habitantes"] for p in parecidos]
        if not habs or all(ind[k][0] is None for k in INDICADORES):
            continue
        out[clave] = {"p": parecidos, "c": sum(por_clave[p]["comunidad"] == f["comunidad"] for p in parecidos),
                      "h": [min(habs), max(habs)], "i": ind}
        if clave in cojos:
            out[clave]["x"] = 1
    return out
