# encoding: utf-8
"""Prueba SIN RED del origen de las visitas (29-12-2026): cada visita se suma una vez, por origen y tipo de página de
entrada, separando lo que parecen personas de lo que parecen programas (una página por visita, madrugada). Ni la IP ni la
dirección de la que se viene llegan a la memoria ni a la base. IP de los rangos de documentación.

    python backend/prueba_origen_visitas.py      (proceso pesado: importa la web; de uno en uno)
"""
import collections
import io
import os
import re
import sys
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Mobile Safari/537.36"
mal, bien = [], [0]


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


def main():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="origen_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", DINERO_HILOS_EN_POST_FORK="1")
    import app
    DIA, NOCHE = datetime(2027, 1, 12, 12, 0), datetime(2027, 1, 12, 3, 0)

    def limpia():
        app._visitas_pend.clear()
        app._origen_estado.update(dia="", visitas={})

    def cuenta():
        c = collections.Counter()
        for (_d, clase, nombre), v in app._visitas_pend.items():
            if clase == "origen":
                c[nombre] += v[0]
        return {k: n for k, n in c.items() if n}

    def visita(pasos, ip="192.0.2.10", cuando=DIA, ua=UA):
        """pasos: [(segundo, aviso)]"""
        with app._visitas_lock:
            for seg, tipo in pasos:
                app._origen_anotar({"HTTP_X_FORWARDED_FOR": ip, "HTTP_USER_AGENT": ua}, tipo, cuando, ahora_s=1_000_000 + seg)

    E = "origen:google:empresa"
    casos = [
        ("una página sin leer: programa", [(0, E)], DIA, "programa|google|empresa"),
        ("una página leída, de Google y de día: persona", [(0, E), (15, "leida")], DIA, "gente|google|empresa"),
        ("una página leída de madrugada: programa", [(0, E), (15, "leida")], NOCHE, "programa|google|empresa"),
        ("una página leída, directa: dudosa", [(0, "origen:directo:portada"), (15, "leida")], DIA, "dudosa|directo|portada"),
        ("una página leída, de otra web: dudosa", [(0, "origen:otros:casos"), (15, "leida")], DIA, "dudosa|otros|casos"),
        ("pasa a otra página: persona, aunque venga directa", [(0, "origen:directo:municipio"), (8, "sigue")], DIA, "gente|directo|municipio"),
        ("pasa a otra página de madrugada: persona", [(0, E), (8, "sigue")], NOCHE, "gente|google|empresa"),
        ("dos páginas en menos de 2 segundos: programa", [(0, E), (1, "sigue")], DIA, "programa|google|empresa"),
        ("demasiadas páginas: programa", [(0, E)] + [(3 * i, "sigue") for i in range(1, 100)], DIA, "programa|google|empresa"),
        ("vuelve a entrar desde fuera a los 10 minutos: la misma visita", [(0, E), (600, "origen:facebook:casos")], DIA, "programa|google|empresa"),
        ("«sigue» y «leida» de una visita que no se conoce: nada", [(0, "sigue"), (5, "leida")], DIA, None),
    ]
    for texto, pasos, cuando, esperado in casos:
        limpia()
        visita(pasos, cuando=cuando)
        comprobar(cuenta() == ({esperado: 1} if esperado else {}), f"{texto} ({cuenta()})")
    limpia()
    visita([(0, E), (1801, "origen:x:portada")])
    comprobar(cuenta() == {"programa|google|empresa": 1, "programa|x|portada": 1}, f"a los 30 minutos es otra visita ({cuenta()})")
    limpia()
    visita([(0, E)])
    visita([(0, E)], ip="192.0.2.11")
    visita([(0, E)], ua=UA + " Otro")
    comprobar(sum(cuenta().values()) == 3 and len(app._origen_estado["visitas"]) == 3, "otra conexión u otro navegador: otra visita")

    # ── nada que identifique a nadie: ni en memoria ni en la base; se olvida a los 30 minutos y la clave cambia cada día ──
    limpia()
    visita([(0, E)], ip="192.0.2.77")
    estado = repr(app._origen_estado)
    comprobar("192.0.2" not in estado and "Android" not in estado and "Chrome" not in estado, "en memoria no hay IP ni navegador")
    comprobar(all(isinstance(k, bytes) and len(k) == 8 and set(v) == {"origen", "pagina", "noche", "leida", "paginas", "ultima"}
                  for k, v in app._origen_estado["visitas"].items()), "en memoria: solo un resumen y lo necesario para clasificar")
    visita([(1900, E)], ip="192.0.2.78")
    comprobar(len(app._origen_estado["visitas"]) == 1, "la visita se borra de la memoria a los 30 minutos")
    sal = app._origen_estado["sal"]
    visita([(1901, E)], ip="192.0.2.78", cuando=datetime(2027, 1, 13, 0, 1))
    comprobar(app._origen_estado["sal"] != sal and len(app._origen_estado["visitas"]) == 1, "cada día, clave nueva y memoria vacía")
    viejo, app._ORIGEN_MAX_VISITAS = app._ORIGEN_MAX_VISITAS, 1
    visita([(1902, E)], ip="192.0.2.79", cuando=datetime(2027, 1, 13, 0, 1))
    app._ORIGEN_MAX_VISITAS = viejo
    comprobar(len(app._origen_estado["visitas"]) == 1, "la memoria tiene un tope")

    # ── de punta a punta: POST /api/evento, volcado y panel ──
    limpia()

    def manda(tipo, ip="192.0.2.90", ua=UA):
        env = {"REQUEST_METHOD": "POST", "PATH_INFO": "/api/evento", "QUERY_STRING": "", "HTTP_USER_AGENT": ua,
               "HTTP_REFERER": "https://www.google.es/search?q=secreto", "HTTP_X_FORWARDED_FOR": ip,
               "CONTENT_LENGTH": str(len(tipo)), "wsgi.input": io.BytesIO(tipo.encode())}
        estado = []
        app.app(env, lambda s, h, e=None: estado.append(s))
        return estado[0][:3]
    comprobar({manda(t) for t in (E, "origen:google:inventada", "origen:https://sitio.example/a:empresa", "origen::")} == {"204"},
              "siempre 204")
    manda(E, ip="192.0.2.91", ua="curl/8.0")
    comprobar(cuenta() == {"programa|google|empresa": 1}, f"solo cuentan los avisos de la lista y de navegadores ({cuenta()})")
    app._origen_estado["visitas"].update({k: dict(v, noche=False, ultima=v["ultima"] - 60) for k, v in app._origen_estado["visitas"].items()})
    app._visitas_volcar()                    # ya en la base: el cambio de clase tiene que descontarla igual
    manda("sigue")
    app._visitas_volcar()
    with app._db_lock:
        filas = app._db.execute("SELECT nombre, peticiones FROM visitas_dia WHERE clase='origen'").fetchall()
        todo = " ".join(str(f) for f in app._db.execute("SELECT * FROM visitas_dia").fetchall())
    comprobar(dict(filas) == {"programa|google|empresa": 0, "gente|google|empresa": 1}, f"la base cambia de clase la visita ({filas})")
    comprobar("192.0.2.9" not in todo.replace("192.0.2.0/24", "") and "secreto" not in todo and "google.es" not in todo,
              "en la base no hay IP entera ni la dirección de la que viene")
    _c, _h, panel = app._visitas_pagina({"dias": ["7"]}, autorizado=True)
    panel = panel.decode("utf-8") if isinstance(panel, bytes) else panel
    comprobar(re.search(r"<h2>Visitas: ¿personas o programas\?</h2>.*?<td>[\d-]{10}</td><td>1</td><td>0</td><td>0</td><td>1</td><td>0 %</td>", panel, re.S),
              "panel: tabla de personas y programas por día")
    comprobar(panel.index("Visitas: ¿personas o programas?") < panel.index("Navegadores que ejecutan la página, por día"), "panel: esa tabla, la primera")
    comprobar("<td>Google</td><td>1</td><td>0</td><td>0</td><td>1</td>" in panel and "<td>Ficha de empresa</td><td>1</td>" in panel,
              "panel: por origen y por página de entrada")

    # ── la página: solo manda dos palabras de una lista cerrada ──
    r = app._route_get_i18n("/aviso-legal", {}, gzip_ok=False, query_string="")
    t = r[2].decode("utf-8") if isinstance(r[2], bytes) else r[2]
    js = t[t.index("function dpOrigen()"):t.index("}, 1000);")]
    comprobar("return 'origen:' + o + ':' + t;" in js and "dpVisible >= 10 && dpGestoHecho" in js, "la página manda origen y tipo de página")
    comprobar("document.cookie" not in js and "localStorage" not in js and "sessionStorage" not in js, "sin guardar nada en el navegador")
    for o in {m for m in re.findall(r"\['(\w+)', /", js)} | {"directo", "otros"}:
        comprobar(any(k == o for k, _e in app._ORIGENES), f"origen «{o}» de la página: está en la lista del servidor")
    for p in set(re.findall(r"[?:] '(\w+)'", js.split("var t = ")[1].split(";")[0])):
        comprobar(any(k == p for k, _e in app._ORIGEN_PAGINAS), f"página «{p}»: está en la lista del servidor")

    print(f"{bien[0]} comprobaciones bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    if not mal:
        print("TODO BIEN")
    sys.exit(1 if mal else 0)


if __name__ == "__main__":
    main()
