# encoding: utf-8
"""Prueba del 14-12-2026 (comentarios de un usuario): cabecera del móvil con menú «☰» e idioma compacto aparte, página de
espera sin el registro interno y con barra de progreso, y POST /buscar que enseña al momento la ficha guardada.

    python backend/prueba_movil_busqueda.py      (proceso pesado: importa la web; de uno en uno)

No descarga nada: el trabajo de cada municipio (_job_run) se sustituye por uno de mentira."""
import os
import re
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
import threading
import time

bien, mal = [0], []


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)
        print("MAL:", texto)


def main():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="movil_busqueda_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", I18N_PUBLICADOS="gl,ca,eu")
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import app

    def get(ruta):
        code, h, body = app._route_get_i18n(ruta.split("?")[0], {}, gzip_ok=False)
        return code, h, body.decode("utf-8") if isinstance(body, bytes) else body

    # ── 1. cabecera ─────────────────────────────────────────────────────────────────────────────────────────────────
    _c, _h, html = get("/casos")
    cab = html[html.find("<header>"):html.find("</header>")]
    barra = cab[cab.find('<div class="movil-barra">'):]
    menu = barra[barra.find('<details class="mb-menu">'):]
    idioma = barra[barra.find('<details class="mb-idioma">'):barra.find('<details class="mb-menu">')]
    secciones = ["Rankings", "Sueldos Alcaldes", "Sueldos Concejales", "Fondos UE", "Convocatorias abiertas", "Casos"]
    comprobar('<div class="movil-barra">' in cab, "la barra del móvil está en la cabecera")
    comprobar("☰" in menu and all(f">{s}</a>" in menu for s in secciones), "el menú ☰ lleva las 6 secciones")
    comprobar(not any(x in menu for x in ("Galego", "Català", "Euskara", "Castellano")), "el menú no lleva idiomas")
    comprobar("ES ▾" in idioma and all(x in idioma for x in ("Castellano", "Galego", "Català", "Euskara")),
              "el selector compacto «ES ▾» lleva los 4 idiomas")
    comprobar(not any(f">{s}</a>" in idioma for s in secciones), "el selector de idioma no lleva secciones")
    nav = cab[cab.find('<nav class="header-nav">'):cab.find("</nav>")]
    comprobar(all(f">{s}</a>" in nav for s in secciones) and "pwa-install-btn" in nav and "🔍" in nav,
              "en escritorio, la fila de siempre con las 6 secciones, la lupa y el botón de instalar")
    comprobar('<nav class="idiomas"' in cab, "en escritorio, las pestañas de idioma de siempre")
    css = get("/static/style.css")[2]
    comprobar(re.search(r"@media \(min-width:701px\)\{[^}]*\}?[^@]*\.movil-barra\{display:none;\}", css) is not None,
              "en escritorio la barra del móvil no se ve")
    comprobar("header .header-nav,header .idiomas{display:none;}" in css, "en el móvil se ocultan la fila y los idiomas")
    _c, _h, gl = get("/gl/casos")
    comprobar("GL ▾" in gl and 'aria-label="Seccións"' in gl and 'aria-label="Idioma"' in gl,
              "en gallego: «GL ▾» y textos traducidos")

    # ── 2. página de espera ─────────────────────────────────────────────────────────────────────────────────────────
    esp = app.spinner_page("job-x", "Archena", "murcia")
    comprobar('id="log"' not in esp and "sp-log" not in esp and "d.log.map" not in esp,
              "la página de espera ya no enseña el registro interno")
    comprobar('role="progressbar"' in esp and 'id="barra"' in esp and 'id="fase"' in esp,
              "barra de progreso y mensaje de fase")
    comprobar("Comprobando las empresas adjudicatarias" in esp and "Descargando los contratos de las fuentes oficiales"
              in esp, "mensajes sencillos por fase")
    comprobar('window.location.href="/?muni=Archena' in esp and 'getElementById("err")' in esp,
              "al acabar abre la ficha y los errores se siguen enseñando")

    # ── 3. POST /buscar ─────────────────────────────────────────────────────────────────────────────────────────────
    llamadas, soltar = [], threading.Event()

    def job_falso(job_id, municipio, provincia="murcia"):
        llamadas.append((job_id, municipio, provincia))
        soltar.wait(10)
    app._job_run = job_falso

    def post(muni, prov, **extra):
        campos = {"municipio": [muni], "provincia": [prov]}
        campos.update({k: [v] for k, v in extra.items()})
        code, h, body = app._route_post_i18n("/buscar", campos)
        return code, h, body.decode("utf-8") if isinstance(body, bytes) else (body or "")

    def guardar(muni, prov, horas):
        app._db_set_municipio(muni, {"municipio": muni, "contratos": [], "total_contratos": 0,
                                     "timestamp": time.time() - horas * 3600}, prov)
        app._cache_invalidate(muni, prov)

    guardar("Archena", "murcia", 30)                      # guardada hace 30 h: más de las 6 de RESULT_CACHE_TTL
    t0 = time.time()
    code, h, body = post("Archena", "murcia")
    comprobar(code in (302, 303) and "muni=Archena" in h.get("Location", ""), f"ficha antigua: a la ficha al momento ({code})")
    comprobar(time.time() - t0 < 1, f"y rápido ({time.time() - t0:.2f} s)")
    time.sleep(0.3)
    comprobar(len(llamadas) == 1 and llamadas[0][1:] == ("Archena", "murcia") and llamadas[0][0].startswith("fondo-"),
              f"se refresca por detrás: {llamadas}")
    code, h, _b = post("Archena", "murcia")
    time.sleep(0.2)
    comprobar(code in (302, 303) and len(llamadas) == 1, "dos búsquedas seguidas: un solo refresco")
    guardar("Blanca", "murcia", 30)
    guardar("Abanilla", "murcia", 30)
    post("Blanca", "murcia")
    time.sleep(0.2)
    code, h, _b = post("Abanilla", "murcia")
    time.sleep(0.2)
    comprobar(code in (302, 303) and len(llamadas) == app.BUSCAR_REFRESCO_FONDO_MAX == 2,
              f"como mucho {app.BUSCAR_REFRESCO_FONDO_MAX} a la vez; la tercera ficha se enseña igual: {len(llamadas)}")
    comprobar(app._refresco_fondo_estado["repetidos"] >= 1 and app._refresco_fondo_estado["sin_hueco"] >= 1,
              f"contadores: {app._refresco_fondo_estado}")
    soltar.set()
    time.sleep(0.5)
    comprobar(not app._refresco_fondo and not any(k.startswith("fondo-") for k in app._jobs),
              "al acabar, el refresco por detrás se borra de la lista")

    guardar("Beniel", "murcia", 1)                        # reciente: como siempre, a la ficha sin refrescar nada
    n = len(llamadas)
    code, h, _b = post("Beniel", "murcia")
    time.sleep(0.2)
    comprobar(code in (302, 303) and len(llamadas) == n, "ficha reciente: a la ficha, sin refresco")

    soltar.clear()
    code, h, body = post("Aledo", "murcia")              # sin ficha: la página de espera de siempre
    comprobar(code == 200 and 'role="progressbar"' in body, f"sin ficha: página de espera ({code})")
    code, h, body = post("Archena", "murcia", force="1")
    comprobar(code == 200 and 'role="progressbar"' in body, "«Actualizar» (force): página de espera")
    app.BUSCAR_FICHA_GUARDADA = False
    guardar("Alguazas", "murcia", 30)
    code, h, body = post("Alguazas", "murcia")
    comprobar(code == 200 and 'role="progressbar"' in body, "con BUSCAR_FICHA_GUARDADA=0, como antes")
    soltar.set()


main()
print(f"{bien[0]} bien, {len(mal)} mal")
for m in mal:
    print("  MAL:", m)
print("TODO BIEN" if not mal else "HAY FALLOS")
