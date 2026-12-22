# encoding: utf-8
"""Prueba SIN RED del aviso diario de las «empresas en prueba» (21-12-2026).

  - la lista del panel: apunta correos válidos de un texto (comas, espacios o líneas), sin repetir, y los quita;
  - una empresa en prueba recibe sus alertas de licitaciones y subvenciones cada día (solo si hay novedades); las de
    contratos siguen semanales; el resto de personas sigue con el resumen de los lunes;
  - en la pasada van primero los avisos diarios de prueba, con su tope (ALERTAS_TOPE_PRUEBA_DIA): los que no caben no
    se marcan y salen al día siguiente; el tope general sigue mandando;
  - el correo de confirmación dice «un aviso diario» a una empresa en prueba y «los lunes» a las demás;
  - la baja borra también el correo de la lista.
Resend simulado: no sale nada a la red. Correos de dominios reservados (example.com), ningún dato de nadie.

    python backend/prueba_aviso_diario.py      (proceso pesado: importa la web; de uno en uno)
"""
import io
import os
import shutil
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
mal, bien = [], [0]


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)
        print("MAL:", texto)


def alta_activa(alm, correo, tipo, ahora):
    r = alm.alta(correo, "es", tipo, {"provincia": "murcia"}, f"{tipo} en Murcia", ahora=ahora)
    alm.confirmar(r["alerta_id"], ahora=ahora)
    return alm._suscriptor("correo", correo)["id"], r["alerta_id"]


def almacen(ALR, d):
    alm = ALR.Almacen(os.path.join(d, "solo_almacen.db"))
    comprobar(alm.prueba_poner("uno@example.com, DOS@example.com\nno-es-correo  tres@example.com; uno@example.com") == 3,
              "prueba_poner: tres correos válidos, en minúsculas y sin repetir")
    comprobar(alm.prueba_poner("uno@example.com") == 0, "volver a apuntar el mismo no lo repite")
    comprobar([e["correo"] for e in alm.lista_prueba()] == ["dos@example.com", "tres@example.com", "uno@example.com"],
              "lista del panel")
    comprobar(alm.prueba_quitar("TRES@example.com") and not alm.en_prueba("tres@example.com"), "quitar de la lista")

    lunes = time.mktime((2026, 12, 21, 9, 0, 0, 0, 0, -1))           # lunes 21-12-2026
    martes = lunes + 86400
    inicio_semana, inicio_dia_martes = lunes - 9 * 3600, martes - 9 * 3600
    s_gratis, a_gratis = alta_activa(alm, "gratis@example.com", "licitaciones", lunes - 7 * 86400)
    s_uno, a_uno = alta_activa(alm, "uno@example.com", "licitaciones", lunes - 7 * 86400)
    s_dos, a_dos = alta_activa(alm, "dos@example.com", "contratos", lunes - 7 * 86400)
    alm.marcar([a_gratis, a_uno, a_dos], lunes, enviado=True)        # el lunes se mandó a todos
    s = alm.suscriptor(s_uno)
    comprobar(alm.frecuencia(s, "licitaciones") == "diaria" and alm.frecuencia(s, "contratos") == "semanal",
              "empresa en prueba: licitaciones a diario, contratos semanal")
    comprobar(alm.frecuencia(alm.suscriptor(s_gratis), "licitaciones") == "semanal", "los demás, semanal")
    pend = alm.pendientes(inicio_semana, inicio_dia_martes)
    ids = [p[0]["id"] for p in pend]
    comprobar(ids == [s_uno], f"el martes solo toca la empresa en prueba con licitaciones ({ids})")
    comprobar(pend and pend[0][0]["solo_prueba"] is True, "va marcada como aviso de prueba")
    # el lunes siguiente tocan todos; la de prueba ya no va «solo por prueba»
    lunes2 = lunes + 7 * 86400
    pend2 = alm.pendientes(lunes2 - 9 * 3600, lunes2 - 9 * 3600)
    comprobar(sorted(p[0]["id"] for p in pend2) == sorted([s_gratis, s_uno, s_dos]), "el lunes siguiente, todos")
    comprobar(not any(p[0]["solo_prueba"] for p in pend2), "el lunes no cuenta como aviso de prueba")
    alm.registrar_envio(ALR.CLASE_PRUEBA, s_uno, 200, "", ahora=martes)
    alm.registrar_envio("novedades", s_gratis, 200, "", ahora=martes)
    comprobar(alm.envios_desde(inicio_dia_martes, ALR.CLASE_PRUEBA) == 1 and alm.envios_desde(inicio_dia_martes) == 2,
              "envíos de prueba contados aparte")
    comprobar(alm.resumen()["en_prueba"] == 2, "resumen del panel")
    alm.baja(s_uno)
    comprobar(not alm.en_prueba("uno@example.com"), "la baja borra el correo de la lista")
    alm.db.close()


def pasada(app, ALR):
    from datetime import datetime, timedelta
    alm = app._alertas_almacen()
    ahora = time.time()
    hoy = datetime.now()
    martes = hoy + timedelta(days=(1 - hoy.weekday()) % 7)          # la pasada cree que es martes, a esta hora
    app._ahora_madrid = lambda: martes
    inicio_dia = ahora - (hoy - hoy.replace(hour=0, minute=0, second=0, microsecond=0)).total_seconds()
    inicio_semana = inicio_dia - 86400
    ayer = inicio_dia - 3600                                         # el lunes por la noche: ya se mandó la semanal
    personas = []
    for i in range(4):
        sid, aid = alta_activa(alm, f"prueba{i}@example.com", "licitaciones", ayer - 86400)
        alm.marcar([aid], ayer, enviado=True)
        personas.append(sid)
    alm.prueba_poner(" ".join(f"prueba{i}@example.com" for i in range(4)))
    # la semanal de alguien normal, que no toca hasta el lunes (revisada hoy mismo)
    sid_n, aid_n = alta_activa(alm, "normal@example.com", "licitaciones", ayer - 86400)
    alm.marcar([aid_n], ayer, enviado=True)

    enviados = []

    def enviar(alm_, payload, clase, sid, alertas=0, novedades=0):
        enviados.append((clase, sid))
        alm_.registrar_envio(clase, sid, 200, "", alertas, novedades)
        return True

    app._alertas_enviar = enviar
    app._alertas_registrar_listas = lambda alm_, ahora_: None
    app._alertas_items = lambda tipo, filtros: [{"id": "L1", "titulo": "Licitación inventada"}]
    app._alertas_correo_novedades = lambda alm_, s, secciones: ({"to": [s["correo"]]}, 1)
    alm.nuevos_desde = lambda lista, desde: {"L1"}
    app.time.sleep = lambda s: None
    os.environ["ALERTAS_TOPE_PRUEBA_DIA"] = "3"
    r = app._alertas_pasada(max_correos=25)
    comprobar(r["enviados_prueba"] == 3 and r["prueba_para_manana"] == 1,
              f"tope de prueba 3: salen 3 y 1 queda para mañana ({r})")
    comprobar(all(c == ALR.CLASE_PRUEBA for c, _ in enviados) and len(enviados) == 3, "con la clase de prueba")
    comprobar(sid_n not in [s for _, s in enviados], "la semanal de los demás no sale un día cualquiera")
    quedo = [s for s in personas if s not in [x for _, x in enviados]]
    comprobar(len(quedo) == 1 and quedo[0] in [p[0]["id"] for p in alm.pendientes(inicio_semana, inicio_dia)],
              "la que no cupo sigue pendiente (no se ha marcado)")
    r2 = app._alertas_pasada(max_correos=25)
    comprobar(r2["enviados_prueba"] == 0 and r2["prueba_para_manana"] == 1, "una segunda pasada el mismo día no la manda")
    os.environ["ALERTAS_TOPE_PRUEBA_DIA"] = "60"
    r3 = app._alertas_pasada(max_correos=25)
    comprobar(r3["enviados_prueba"] == 1, "con tope 60, sale la que faltaba")
    # confirmación: «un aviso diario» para la empresa en prueba
    alm.prueba_poner("nueva@example.com")
    rr = alm.alta("nueva@example.com", "es", "subvenciones", {"provincia": "murcia"}, "subvenciones en Murcia")
    p = app._alertas_en_idioma("es", app._alertas_correo_confirmacion, alm, rr["suscriptor"], rr["alerta_id"])
    comprobar("un aviso diario" in p["text"], "la confirmación dice «un aviso diario» a la empresa en prueba")
    rr2 = alm.alta("otra@example.com", "es", "subvenciones", {"provincia": "murcia"}, "subvenciones en Murcia")
    p2 = app._alertas_en_idioma("es", app._alertas_correo_confirmacion, alm, rr2["suscriptor"], rr2["alerta_id"])
    comprobar("los lunes" in p2["text"], "y «los lunes» a los demás")
    r = app._alertas_panel_html("cookie-de-prueba", "prueba_poner-2")
    cuerpo = r[2].decode("utf-8") if isinstance(r, tuple) else str(r)
    comprobar("Empresas en prueba (aviso diario)" in cuerpo and "nueva@example.com" in cuerpo
              and "Quitar de la lista" in cuerpo and "2 correo(s) nuevo(s)" in cuerpo, "el panel enseña la lista")
    comprobar("avisos diarios hoy 4 de 60" in cuerpo, "el panel cuenta los avisos diarios de hoy y el tope")


def cuerpo(d):
    os.environ.update(DATA_DIR=d, HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9",
                      ALERTAS_ACTIVAS="1", RESEND_API_KEY="re_prueba_sin_red")
    for v in ("ALERTAS_SOLO_CORREOS", "FILTRO_FORMULARIO"):
        os.environ.pop(v, None)
    import alertas as ALR
    almacen(ALR, d)
    real = sys.stdout
    sys.stdout = io.StringIO()                       # app.py habla mucho al importar
    try:
        import app
    finally:
        sys.stdout = real
    pasada(app, ALR)
    print(f"{bien[0]} bien, {len(mal)} mal")
    sys.exit(1 if mal else 0)


def main():
    """La web abre su cache.db al importarse y Windows no deja borrarla hasta que el proceso termina: la prueba corre
    en un proceso hijo y este borra la carpeta temporal al acabar, salga como salga (no deja nada en Temp)."""
    if os.environ.get("_AVISO_DIARIO_HIJO"):
        return cuerpo(os.environ["_AVISO_DIARIO_HIJO"])
    import subprocess
    d = temporal_pruebas.mkdtemp(prefix="aviso_diario_")
    try:
        codigo = subprocess.call([sys.executable, os.path.abspath(__file__)], env=dict(os.environ, _AVISO_DIARIO_HIJO=d))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("carpeta temporal borrada" if not os.path.exists(d) else f"AVISO: no se pudo borrar {d}")
    sys.exit(codigo)


if __name__ == "__main__":
    main()
