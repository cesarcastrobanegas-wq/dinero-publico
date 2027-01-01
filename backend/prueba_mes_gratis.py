# encoding: utf-8
"""Prueba SIN RED del mes gratis de aviso diario (1-01-2027): empieza al confirmar, termina solo y pasa a semanal.

Recorre el camino entero por las páginas (pedir, confirmar, pasadas de envío con el reloj movido) en los dos modos:
avisos abiertos a todos y avisos EN PRUEBA (ALERTAS_SOLO_CORREOS) con solo el mes abierto, que
es como está Render (ALERTAS_MES_ABIERTO sin poner; con un 0 se cierra). Resend simulado; correos de dominios reservados.

    python backend/prueba_mes_gratis.py      (proceso pesado: importa la web; de uno en uno)
"""
import io
import os
import re
import shutil
import sys
import time
from datetime import timedelta

import temporal_pruebas

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
mal, bien = [], [0]
DIA = 86400


def comprobar(cond, texto):
    bien[0] += bool(cond)
    if not cond:
        mal.append(texto)
        print("MAL:", texto)


def almacen(ALR, d):
    alm = ALR.Almacen(os.path.join(d, "solo.db"))
    t0 = time.mktime((2027, 1, 13, 10, 0, 0, 0, 0, -1))              # miércoles
    pide = lambda c, t, **k: alm.alta(c, "es", "licitaciones", {"provincia": "murcia"}, "x", ahora=t, **k)
    r = pide("a@example.com", t0, mes=True)
    sid = r["suscriptor"]["id"]
    s = alm.suscriptor(sid)
    comprobar(alm.mes_gratis(sid, t0)["estado"] == "pedido" and alm.frecuencia(s, "licitaciones", t0) == "semanal",
              "sin confirmar, el mes no cuenta")
    alm.confirmar(r["alerta_id"], ahora=t0 + 60)
    m = alm.mes_gratis(sid, t0 + 61)
    comprobar(m["estado"] == "activo" and m["fin"] - m["inicio"] == 31 * DIA, "al confirmar empieza y dura 31 días")
    alm.confirmar(r["alerta_id"], ahora=t0 + 9 * DIA)
    comprobar(alm.mes_gratis(sid, t0 + 9 * DIA)["fin"] == m["fin"], "repetir el enlace no alarga el mes")
    comprobar(alm.frecuencia(s, "licitaciones", t0 + 30 * DIA) == "diaria" and alm.frecuencia(s, "contratos", t0 + 30 * DIA)
              == "semanal" and alm.frecuencia(s, "licitaciones", m["fin"]) == "semanal", "diaria el mes; semanal después")
    dia = lambda t: t - 10 * 3600
    lunes = lambda t: dia(t) - time.localtime(t).tm_wday * DIA
    toca = lambda t: [(p[0]["id"], p[0]["solo_prueba"]) for p in alm.pendientes(lunes(t), dia(t), t)]
    alm.marcar([r["alerta_id"]], t0 + 20 * DIA, enviado=True)
    comprobar(toca(t0 + 21 * DIA) == [(sid, True)], "durante el mes toca cada día, con el tope de los diarios")
    ult = t0 + 31 * DIA                                              # sábado 13-02: último envío del mes
    alm.marcar([r["alerta_id"]], ult, enviado=True)
    comprobar(toca(ult + DIA) == [], "acabado el mes, el domingo no toca")
    comprobar(toca(ult + 2 * DIA) == [(sid, False)], "y el lunes sale el semanal, sin contar como diario")
    alm.borrar_alerta(sid, r["alerta_id"])
    r2 = pide("a@example.com", ult + 3 * DIA, mes=True)
    alm.confirmar(r2["alerta_id"], ahora=ult + 3 * DIA)
    comprobar(alm.mes_gratis(sid, ult + 3 * DIA)["estado"] == "terminado", "un solo mes por persona")
    # pedirlo y volver a pedir la alerta normal sin confirmar: no queda mes
    r3 = pide("b@example.com", t0, mes=True)
    r4 = pide("b@example.com", t0 + 3600, mes=False)
    alm.confirmar(r4["alerta_id"], ahora=t0 + 3700)
    comprobar(r3["resultado"] == r4["resultado"] == "confirmar" and alm.mes_gratis(r4["suscriptor"]["id"], t0) is None,
              "si cambia la petición por la normal, no hay mes")
    # plazas: activos + pedidos + empresas en prueba
    r5 = pide("c@example.com", t0, mes=True)
    alm.prueba_poner("empresa@example.com", ahora=t0)
    comprobar(not alm.mes_hay_sitio(3, t0 + DIA) and alm.mes_hay_sitio(4, t0 + DIA) and alm.mes_hay_sitio(3, ult + DIA),
              "plazas: cuentan activos, pedidos y empresas en prueba; los terminados no")
    alm.limpiar(ahora=t0 + 8 * DIA)
    comprobar(alm.mes_gratis(r5["suscriptor"]["id"], t0) is None and alm.mes_gratis(sid, t0 + 8 * DIA), "sin confirmar en 7 días se borra; el resto no")
    alm.baja(sid)
    comprobar(alm.db.execute("SELECT count(*) FROM mes_gratis").fetchone()[0] == 0, "la baja borra también el mes")
    alm.db.close()


def web(app, ALR):
    real, madrid = time.time, app._ahora_madrid
    # hoy, pero un miércoles a las 10:00, para que «el lunes» quede siempre en el mismo sitio
    m = madrid()
    base = real() + (timedelta(days=(2 - m.weekday()) % 7).total_seconds() + (10 - m.hour) * 3600 - m.minute * 60)
    fijo = [base]
    ahora = lambda: fijo[0]
    ALR.time.time = ahora                                            # el mismo módulo time para la web y el almacén
    app._ahora_madrid = lambda ts=None: madrid(ahora() if ts is None else ts)
    app.time.sleep = lambda s: None
    enviados, avisos = [], []

    def enviar(alm_, payload, clase, sid, alertas=0, novedades=0):
        enviados.append((clase, payload))
        alm_.registrar_envio(clase, sid, 200, "", alertas, novedades)
        return True
    app._alertas_enviar = enviar
    app._avisar_alta_por_correo = lambda *a, **k: avisos.append(a)
    app._alertas_registrar_listas = lambda alm_, t: None
    app._alertas_items = lambda tipo, filtros: [{"id": "L1", "titulo": "Licitación inventada", "importe": None, "fecha": "", "detalle": "", "url": ""}]
    alm = app._alertas_almacen()
    alm.nuevos_desde = lambda lista, desde: {"L1"}
    txt = lambda r: (r[2].decode("utf-8") if isinstance(r[2], bytes) else r[2])
    post = lambda ruta, **k: app._alertas_post(ruta, {a: [b] for a, b in k.items()})

    def espera(n):
        for _ in range(100):
            if len(enviados) >= n:
                return
            __import__("threading").Event().wait(0.05)

    def camino(correo):
        enviados.clear(), avisos.clear()
        pag = txt(app._alertas_get("/alertas", {"tipo": ["licitaciones"], "provincia": ["murcia"], "mes": ["1"]}))
        comprobar("Empieza en cuanto confirmes" in pag and 'name="mes" value="1"' in pag and "laborables" not in pag, "la página ofrece el mes")
        post("/alertas/alta", tipo="licitaciones", provincia="murcia", mes="1", correo=correo)
        espera(1)
        comprobar(len(enviados) == 1 and enviados[0][0] == "confirmacion", f"sale la confirmación ({correo})")
        if not enviados:
            return None
        comprobar("aviso diario durante un mes y, después, un resumen semanal" in enviados[0][1]["text"], "y explica el mes")
        a, k = re.search(r"confirmar\?a=(\d+)&k=(\w+)", enviados[0][1]["text"]).groups()
        pag = txt(post("/alertas/confirmar", a=a, k=k))
        sid = alm.alerta(int(a))["suscriptor_id"]
        fin = madrid(alm.mes_gratis(sid)["fin"]).strftime("%d/%m/%Y")
        comprobar(f"empieza hoy y termina el {fin}" in pag, "la página de confirmar da la fecha de fin")
        comprobar(avisos and any("activado solo" in x for x in avisos[0][2]) and "[MES GRATIS DIARIO]" in avisos[0][1], "a César le llega hecho")
        gest = txt(app._alertas_get("/alertas/gestionar", {"s": [str(sid)], "k": [alm.firma("gestionar", sid)]}))
        comprobar(f"Mes gratis de aviso diario hasta el {fin}" in gest, "y «Tus alertas» también")
        dias = []
        for d in range(1, 46):
            fijo[0] = base + d * DIA
            enviados.clear()
            app._alertas_pasada(25)
            if [p for c, p in enviados if p["to"] == [correo]]:
                dias.append(d)
                pie = f"termina el {fin}" in enviados[0][1]["text"]
                comprobar(pie == (d < 31), f"día {d}: el pie del mes {'sale' if d < 31 else 'ya no sale'}")
        fijo[0] = base
        comprobar(dias == list(range(1, 31)) + [33, 40], f"30 avisos diarios y luego solo los lunes ({dias})")
        return sid

    comprobar(app.ALERTAS_MES_ABIERTO is True, "sin la variable, el mes está abierto")
    # 1) abiertos a todos
    app.ALERTAS_SOLO_CORREOS, app.ALERTAS_PUBLICAS, app.ALERTAS_MES_ABIERTO = frozenset(), True, False
    sid = camino("uno@example.com")
    panel = app._alertas_panel_html("cookie-de-prueba")
    panel = txt(panel) if isinstance(panel, tuple) else str(panel)
    comprobar("Mes gratis de aviso diario" in panel and "1 activos" in panel and "Abierto a todos" in panel, "el panel enseña los meses")
    alm.baja(sid)
    # sin plazas, abiertos a todos: ofrece el semanal
    os.environ["ALERTAS_TOPE_PRUEBA_DIA"] = "0"
    q = {"tipo": ["licitaciones"], "provincia": ["murcia"], "mes": ["1"]}
    pag = txt(app._alertas_get("/alertas", q))
    comprobar("no quedan plazas" in pag and "resumen semanal" in pag and 'name="correo"' in pag and 'name="mes"' not in pag, "sin plazas: semanal")
    # 2) como Render: en prueba. Cerrado el mes: el informe no lo ofrece y no se guarda nada
    app.ALERTAS_SOLO_CORREOS, app.ALERTAS_PUBLICAS = frozenset({"yo@example.com"}), False
    sol = dict(provincia="Murcia", sector="obras", cpv="")
    comprobar(app._informe_gratis_aviso_url(sol) == "", "en prueba y cerrado: el informe no ofrece el mes")
    app.ALERTAS_MES_ABIERTO = True
    comprobar("mes=1" in app._informe_gratis_aviso_url(sol), "en prueba y con el mes abierto: el informe lo ofrece")
    pag = txt(app._alertas_get("/alertas", q))
    comprobar("no quedan plazas" in pag and 'name="correo"' not in pag, "sin plazas y en prueba: sin formulario que no guardaría nada")
    os.environ.pop("ALERTAS_TOPE_PRUEBA_DIA")
    camino("dos@example.com")
    enviados.clear()
    comprobar(app._alertas_alta("tres@example.com", "es", "licitaciones", {"provincia": "murcia"}) == "fuera_de_prueba"
              and not enviados, "lo demás sigue en prueba")
    comprobar(app._alertas_mes_pedidas() == {"pedido": 0, "activo": 1, "terminado": 0}, "contador")
    ALR.time.time = real


def cuerpo(d):
    os.environ.update(DATA_DIR=d, HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9",
                      ALERTAS_ACTIVAS="1", RESEND_API_KEY="re_prueba_sin_red")
    for v in ("ALERTAS_SOLO_CORREOS", "ALERTAS_MES_ABIERTO", "ALERTAS_TOPE_PRUEBA_DIA", "FILTRO_FORMULARIO"):
        os.environ.pop(v, None)
    import alertas as ALR
    almacen(ALR, d)
    if "a" not in sys.argv[1:]:                                      # «... a» pasa solo el almacén (1 s)
        salida, sys.stdout = sys.stdout, io.StringIO()
        try:
            import app
        finally:
            sys.stdout = salida
        web(app, ALR)
    print(f"{bien[0]} bien, {len(mal)} mal", flush=True)
    os._exit(1 if mal else 0)


if __name__ == "__main__":
    if os.environ.get("_MES_GRATIS_HIJO"):
        cuerpo(os.environ["_MES_GRATIS_HIJO"])
    import subprocess
    d = temporal_pruebas.mkdtemp(prefix="mes_gratis_")
    try:
        codigo = subprocess.call([sys.executable, os.path.abspath(__file__)] + sys.argv[1:], env=dict(os.environ, _MES_GRATIS_HIJO=d))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    sys.exit(codigo)
