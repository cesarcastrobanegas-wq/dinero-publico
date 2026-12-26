# encoding: utf-8
"""Prueba de los dos arreglos de la revisión diaria del 03-12-2026. Sin red: base vacía en una carpeta temporal.

1. Portadas por idioma: una portada guardada con otra versión de los datos (fecha «Datos actualizados el» y cifras)
   no se sirve a las personas, sí a los rastreadores pero se vuelve a montar; la portada va con «no-cache, private»,
   lleva el script que vuelve a pedir una pestaña vieja y el diagnóstico público dice de qué datos es cada portada.
2. Contratos menores: un adjudicatario con NIF de sociedad nunca sale como «Autónomo / Persona física», aunque su
   nombre (2-4 palabras sin forma social) esté guardado así; con NIF de persona física o sin NIF, como antes; y el
   enriquecimiento de menores ya no lo guarda así.

Nombres y NIF de la prueba: inventados (ninguna persona real).

    python backend/prueba_revision_03_12.py      (proceso pesado: importa la web; de uno en uno)
"""
import contextvars
import os
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

# NIF con forma válida, inventados: sociedad anónima, asociación, comunidad de propietarios y un DNI con su letra
NIF_SA, NIF_ASOC, NIF_COMUNIDAD = "A00000001", "G00000002", "H00000003"
DNI_PRUEBA = "00000000A"     # forma de DNI con la letra MAL a propósito: no es un DNI real
EMPRESA = "PRUEBAS INTEGRA"            # 2 palabras sin forma social: la regla antigua la tomaba por una persona


def main():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="revision_03_12_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", DINERO_HILOS_EN_POST_FORK="1")
    os.environ.pop("EXCLUSION_CLAVE", None)
    import app
    app._DISCO_CONFIABLE = True
    mal, bien = [], [0]

    def comprobar(cond, texto):
        if cond:
            bien[0] += 1
        else:
            mal.append(texto)

    # ── 1. Portadas ──────────────────────────────────────────────────────────────────────────────────────────────
    calentadas = []
    app._calentar_portada = lambda: calentadas.append(1)
    montajes = []

    def montar():
        montajes.append(1)
        return f"<!doctype html><html><head><title>p</title></head><body>montaje {len(montajes)}</body></html>"

    def pedir(lang, bot=False):
        def _una():
            app._I18N_IDIOMA.set(lang)
            app._BOT_PREFIERE_CACHE.set(bot)
            return app._pagina_cacheada("/", [], montar, headers={"Cache-Control": app._PORTADA_CACHE_CONTROL})
        code, hdrs, cuerpo = contextvars.copy_context().run(_una)
        return hdrs, cuerpo.decode("utf-8")

    def poner_version(v):
        with app._portada_cabecera_lock:
            app._portada_cabecera_memo.update(valor=v, ts=time.time())

    def esperar(n, max_s=10):
        fin = time.time() + max_s
        while len(montajes) < n and time.time() < fin:
            time.sleep(0.05)

    v1 = (3582, 100, 200, 5, 1.0, "29-11-2026")
    v2 = (3571, 101, 201, 5, 1.0, "03-12-2026")
    poner_version(v1)
    hdrs, html = pedir("ca")
    comprobar(len(montajes) == 1 and "montaje 1" in html, "la primera visita a /ca/ monta la portada")
    comprobar(hdrs.get("Cache-Control") == "no-cache, private", f"Cache-Control de la portada: {hdrs.get('Cache-Control')}")
    comprobar(app._paginas_cache[("ca", "/")].get("version") == v1, "la portada guardada lleva la versión de los datos")
    pedir("ca")
    comprobar(len(montajes) == 1, "con la misma versión se sirve la guardada")

    poner_version(v2)                    # se actualizan los datos (la portada en castellano ya los enseña)
    hdrs, html = pedir("ca")
    comprobar(len(montajes) == 2 and "montaje 2" in html,
              "con otra versión de los datos, /ca/ se vuelve a montar en la misma petición")
    comprobar(app._paginas_cache[("ca", "/")].get("version") == v2, "y se guarda con la versión nueva")

    poner_version(v1)
    hdrs, html = pedir("ca", bot=True)
    comprobar("montaje 2" in html, "un rastreador recibe la guardada aunque sea de otra versión")
    esperar(3)
    comprobar(len(montajes) == 3, "pero su visita la manda volver a montar")
    fin = time.time() + 5                # el montaje en segundo plano guarda la página justo después de montarla
    while app._paginas_cache[("ca", "/")].get("version") != v1 and time.time() < fin:
        time.sleep(0.05)
    comprobar(app._paginas_cache[("ca", "/")].get("version") == v1, "con la versión de ahora")

    # sin versión conocida (copia de arranque, cuenta aún sin hacer): se sirve como antes
    app._paginas_cache[("gl", "/")] = {"gz": app._gzip.compress(b"<html><head></head>gl</html>"), "ts": time.time(),
                                       "refrescando": False, "grupo": None, "dia": app._paginas_dia(),
                                       "version": None}
    n = len(montajes)
    hdrs, html = pedir("gl")
    comprobar(len(montajes) == n and "gl" in html, "una portada sin versión (copia de arranque) se sirve como antes")
    comprobar(app._portada_version_igual(None, v1) and app._portada_version_igual({"version": v1}, None),
              "sin versión no se compara")
    comprobar(not app._es_portada(("es", "/", ("rk_comunidad", "x"))) and app._es_portada(("eu", "/")),
              "solo la portada sin parámetros lleva versión")

    # cambio de cifras: las de los demás idiomas se dan por viejas y se calientan (ya existía, que siga)
    app._paginas_cache[("eu", "/")] = dict(app._paginas_cache[("ca", "/")])
    with app._portada_cabecera_lock:
        app._portada_cabecera_memo.update(valor=v1, ts=0.0)
    calentadas.clear()
    app._portada_cabecera(lambda: v2)
    esperar_cal = time.time() + 5
    while not calentadas and time.time() < esperar_cal:
        time.sleep(0.05)
    comprobar(calentadas, "al cambiar los datos se vuelven a montar las portadas de los demás idiomas")

    # diagnóstico público
    est = app._paginas_portadas_estado()
    comprobar(est.get("ca", {}).get("datos_del") == "29-11-2026" and est["ca"].get("municipios") == 3582,
              f"el diagnóstico dice de qué datos es cada portada: {est.get('ca')}")
    comprobar(est.get("gl", {}).get("datos_del") == "" and est["gl"].get("municipios") is None,
              "sin versión, el diagnóstico lo deja en blanco")

    # script de la pestaña vieja, en la portada de verdad
    js = app._PORTADA_VIEJA_JS
    comprobar('meta[name="dp-montada"]' in js and "location.reload()" in js and "sessionStorage" in js
              and "pageshow" in js and "visibilitychange" in js, "script que vuelve a pedir una pestaña vieja")
    comprobar(str(app._PORTADA_VIEJA_HORAS) + "*36e5" in js or f"H={app._PORTADA_VIEJA_HORAS}*36e5" in js,
              "con el umbral de horas")
    comprobar(app._PORTADA_VIEJA_HORAS * 3600 > app._PAGINAS_MAX_VIEJA,
              "el umbral es mayor que lo más viejo que la caché sirve a una persona (no recarga en bucle)")
    try:
        html_portada = app.render_landing_nacional_html(app._db_municipios_ligeros())
        comprobar(js in html_portada, "la portada lleva el script")
    except Exception as e:
        mal.append(f"no se pudo montar la portada real: {type(e).__name__}: {e}")
    code, hdrs, _ = app._route_get("/", {})
    comprobar(code == 200 and "private" in hdrs.get("Cache-Control", ""), f"/ responde con private: {hdrs.get('Cache-Control')}")

    # ── 2. Autónomos con NIF de sociedad ─────────────────────────────────────────────────────────────────────────
    app.ADMINISTRADORES_BORME = {}
    with app._db_lock:
        app._db.execute("DELETE FROM directores")
        app._db.commit()
    app._dir_cache_set(EMPRESA, "", EMPRESA.title(), app._CARGO_PERSONA_FISICA)   # como lo guardó la regla antigua

    for nif in (NIF_SA, NIF_ASOC, NIF_COMUNIDAD, "a00000001", " A00000001 "):
        comprobar(app._directivo_menor(EMPRESA, nif) == ("", ""), f"NIF de sociedad {nif!r}: nunca autónomo")
    comprobar(app._directivo_menor(EMPRESA, "") == (EMPRESA.title(), app._CARGO_PERSONA_FISICA),
              "sin NIF, como antes")
    comprobar(app._directivo_menor(EMPRESA, DNI_PRUEBA) == (EMPRESA.title(), app._CARGO_PERSONA_FISICA),
              "con NIF de persona física, como antes")
    for letra in "ABCDEFGHJNPQRSUVW":
        comprobar(app._RE_NIF_SOCIEDAD.match(letra + "0000000" + "1"), f"la letra {letra} es de sociedad")
    for letra in "KLMXYZ":
        comprobar(not app._RE_NIF_SOCIEDAD.match(letra + "0000000" + "A"), f"la letra {letra} no es de sociedad")

    # BORME por el NIF manda
    app.ADMINISTRADORES_BORME = {NIF_SA: {"nombre": "Administración Prueba", "cargo": "Administrador Único",
                                          "desde": "20200101", "fuente": "BORME-A-2020-1-1"}}
    comprobar(app._directivo_menor(EMPRESA, NIF_SA) == ("Administración Prueba", "Administrador Único"),
              "con NIF, el administrador del BORME se busca por el NIF")
    app.ADMINISTRADORES_BORME = {}

    fila = {"id": "prueba-0312", "municipio": "Madrid", "provincia": "madrid", "fuente": "place-menores",
            "adjudicatari": EMPRESA, "nif": NIF_SA, "import_num": 37011.71, "data_adjudicacio": "2026-11-23",
            "tipus_contracte": "Obras", "descripcio": "Obras de prueba"}
    html_fila = app._render_fila_contrato_menor(fila)
    comprobar("Autónomo / Persona física" not in html_fila and "Autónomo / persona física" not in html_fila,
              "la fila del contrato con NIF de sociedad no dice «autónomo»")
    comprobar(EMPRESA.title() not in html_fila, "ni pone el nombre de la empresa como si fuera su administrador")
    html_sin = app._render_fila_contrato_menor(dict(fila, nif=""))
    comprobar("Autónomo / Persona física" in html_sin, "sin NIF, la fila sigue como antes")

    # el enriquecimiento de menores ya no lo guarda como autónomo
    with app._db_lock:
        app._db.execute("DELETE FROM directores")
        app._db.execute("DELETE FROM contratos_menors_locales")
        for i, (adj, nif) in enumerate([(EMPRESA, NIF_SA), (EMPRESA, ""), ("OTRA PRUEBAS", NIF_ASOC),
                                         ("Persona Inventada Prueba", "")]):
            app._db.execute(
                "INSERT INTO contratos_menors_locales (id, municipio, provincia, fuente, organisme, adjudicatari, "
                "nif, import_num, data_adjudicacio, tipus_contracte, descripcio, codi_cpv, exercici, ts) VALUES "
                "(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (f"prueba-enr-{i}", "Madrid", "madrid", "place-menores", "Ayto", adj, nif, 1000, "2026-11-23",
                 "Obras", "x", "", 2026, 1))
        app._db.commit()
    app._borme_historico_cargado = lambda: True
    app.enriquecer_directivos_contratos_menores(None, presupuesto_minutos=1)
    with app._db_lock:
        pf = {c for (c,) in app._db.execute("SELECT clave FROM directores WHERE cargo = ?",
                                            (app._CARGO_PERSONA_FISICA,))}
    comprobar(app.normalizar(EMPRESA) not in pf and app.normalizar("OTRA PRUEBAS") not in pf
              and NIF_SA not in pf and NIF_ASOC not in pf,
              f"el enriquecimiento no guarda como autónomo a quien tiene NIF de sociedad: {sorted(pf)}")
    comprobar(app.normalizar("Persona Inventada Prueba") in pf,
              "sin NIF, un nombre de persona se sigue guardando como antes")

    print(f"{bien[0]} bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
