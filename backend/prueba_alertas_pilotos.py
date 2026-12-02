# encoding: utf-8
"""Prueba SIN RED de las alertas solo para empresas piloto y del panel de la lista de espera (02-12-2026):
  - sin ALERTAS_PILOTOS ni ALERTAS_SOLO_CORREOS, las alertas siguen abiertas a todos (como hasta ahora);
  - con ALERTAS_PILOTOS=1: solo pueden usarlas los correos de las empresas pasadas a piloto (y los de
    ALERTAS_SOLO_CORREOS); las altas de cualquier otro correo dan «fuera_de_prueba» (ni se guardan ni se envían), la
    pasada solo escribe a los pilotos y la web no enseña enlaces ni formularios (ALERTAS_PUBLICAS = False);
  - devolver una empresa a la espera le quita las alertas en el acto;
  - el panel /admin/revision/lista-espera pide la sesión; con ella enseña quién se ha apuntado y sus botones; las
    acciones (pasar a piloto, devolver a la espera, borrar) piden el csrf;
  - el aviso por correo de una solicitud nueva enlaza al panel.
Correos de dominios reservados (example.com) y claves inventadas; ningún dato de nadie.

    python backend/prueba_alertas_pilotos.py      (proceso pesado: importa la web; de uno en uno)
"""
import io
import os
import sys
import tempfile
import time
from urllib.parse import urlencode

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
mal, bien = [], [0]


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


def main():
    data_dir = tempfile.mkdtemp(prefix="alertas_pilotos_")
    os.environ.update(DATA_DIR=data_dir, HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9",
                      LISTA_ESPERA_ACTIVA="1", ALERTAS_ACTIVAS="1", ALERTAS_PILOTOS="1",
                      ADMIN_TOKEN="clave-inventada-solo-para-la-prueba", RESEND_API_KEY="re_prueba_sin_red",
                      AVISO_COMENTARIOS_EMAIL="avisos@example.com")
    os.environ.pop("ALERTAS_SOLO_CORREOS", None)
    real = sys.stdout
    sys.stdout = io.StringIO()                       # app.py habla mucho al importar
    try:
        import app
    finally:
        sys.stdout = real
    LESP = app.LESP
    enviados = []
    app._aviso_comentarios_enviar = lambda payload, api_key, tipo="comentario": enviados.append((payload, tipo)) or (200, "{}")
    alertas_enviadas = []
    app._alertas_enviar = lambda *a, **k: alertas_enviadas.append(a)

    comprobar(app.ALERTAS_PILOTOS and not app.ALERTAS_PUBLICAS, "con ALERTAS_PILOTOS=1 la web no enseña las alertas")
    alm = app._lista_espera_almacen()
    piloto, _ = LESP.validar({"empresa": "Piloto de Prueba SL", "sector": "obras", "provincia": "Murcia",
                              "correo": "piloto@example.com", "consentimiento": "si"})
    espera, _ = LESP.validar({"empresa": "Espera de Prueba SL", "sector": "limpieza", "provincia": "Murcia",
                              "correo": "espera@example.com", "consentimiento": "si"})
    id_p, _ = alm.apuntar(piloto)
    id_e, _ = alm.apuntar(espera)

    # ── quién puede usar las alertas ─────────────────────────────────────────────────────────────────────────────
    comprobar(not app._alertas_correo_permitido("piloto@example.com"), "antes de pasarla a piloto: no puede")
    alm.poner_estado(id_p, "piloto")
    comprobar(app._alertas_correo_permitido("Piloto@Example.com"), "piloto: puede (sin distinguir mayúsculas)")
    comprobar(not app._alertas_correo_permitido("espera@example.com"), "en espera: no puede")
    comprobar(not app._alertas_correo_permitido("cualquiera@example.com"), "otro correo: no puede")
    comprobar(not app._alertas_correo_permitido("no-es-correo"), "correo mal escrito: no puede")
    filtros = {"muni": "Murcia", "provincia": "murcia"}
    comprobar(app._alertas_alta("cualquiera@example.com", "es", "contratos", filtros) == "fuera_de_prueba",
              "alta de otro correo: fuera_de_prueba (ni se guarda ni se envía)")
    comprobar(all(x.get("correo") != "cualquiera@example.com" for x in app._alertas_almacen().lista_suscriptores()),
              "nada guardado para el otro correo")
    r = app._alertas_alta("piloto@example.com", "es", "contratos", filtros)
    comprobar(r != "fuera_de_prueba", f"alta del piloto: se acepta ({r})")

    # con ALERTAS_SOLO_CORREOS también: los dos valen
    app.ALERTAS_SOLO_CORREOS = frozenset({"prueba@example.com"})
    comprobar(app._alertas_correo_permitido("prueba@example.com") and app._alertas_correo_permitido("piloto@example.com")
              and not app._alertas_correo_permitido("espera@example.com"), "pilotos + ALERTAS_SOLO_CORREOS")
    # sin ALERTAS_PILOTOS, solo ALERTAS_SOLO_CORREOS: como antes
    app.ALERTAS_PILOTOS = False
    comprobar(app._alertas_correo_permitido("prueba@example.com") and not app._alertas_correo_permitido("piloto@example.com"),
              "sin ALERTAS_PILOTOS: solo ALERTAS_SOLO_CORREOS, como antes")
    # sin ninguna de las dos: abiertas a todos, como antes
    app.ALERTAS_SOLO_CORREOS = frozenset()
    comprobar(app._alertas_correo_permitido("cualquiera@example.com"), "sin restricciones: abiertas a todos, como antes")
    app.ALERTAS_PILOTOS = True

    # la pasada solo escribe a los pilotos
    class Falso:
        def __init__(self, real):
            self.real = real

        def __getattr__(self, k):
            return getattr(self.real, k)

        def pendientes(self, *_a):
            return [({"id": 1, "correo": "piloto@example.com", "idioma": "es"}, []),
                    ({"id": 2, "correo": "espera@example.com", "idioma": "es"}, [])]
    original_almacen, original_registrar = app._alertas_almacen, app._alertas_registrar_listas
    app._alertas_almacen = lambda: Falso(original_almacen())
    app._alertas_registrar_listas = lambda *a: None
    try:
        res = app._alertas_pasada()
    finally:
        app._alertas_almacen, app._alertas_registrar_listas = original_almacen, original_registrar
    comprobar(res.get("sin_novedades") == 1 and res.get("pendientes") == 0,
              f"la pasada solo mira al piloto, no al que está en espera ({res})")

    # devolverla a la espera le quita las alertas en el acto
    alm.poner_estado(id_p, "espera")
    comprobar(not app._alertas_correo_permitido("piloto@example.com"), "devuelta a la espera: ya no puede")
    alm.poner_estado(id_p, "piloto")

    # ── panel ────────────────────────────────────────────────────────────────────────────────────────────────────
    def wsgi(metodo, ruta, cookie="", datos=None):
        cuerpo = urlencode(datos or {}).encode()
        environ = {"REQUEST_METHOD": metodo, "PATH_INFO": ruta, "HTTP_COOKIE": f"dp_rev={cookie}" if cookie else "",
                   "wsgi.input": io.BytesIO(cuerpo), "CONTENT_LENGTH": str(len(cuerpo)), "wsgi.url_scheme": "https"}
        code, h, b = app._revision_wsgi(metodo, ruta, {}, environ)
        return code, h, (b.decode("utf-8") if isinstance(b, bytes) else b)

    code, _h, b = wsgi("GET", "/admin/revision/lista-espera")
    comprobar("Piloto de Prueba SL" not in b and 'name="clave"' in b, "panel sin sesión: pide la clave")
    code, _h, b = wsgi("POST", "/admin/revision/lista-espera/accion", datos={"s": id_e, "accion": "piloto"})
    comprobar(code == 403 and not alm.es_piloto("espera@example.com"), f"acción sin sesión: 403 ({code})")
    cookie = app._revision_cookie_nueva()
    code, h, b = wsgi("GET", "/admin/revision/lista-espera", cookie)
    comprobar(code == 200 and "Piloto de Prueba SL" in b and "Espera de Prueba SL" in b, "panel: lista las dos")
    comprobar("espera@example.com" in b and "Murcia" in b and "Obras y construcción" in b, "panel: correo, provincia y sector")
    comprobar("SOLO PARA PILOTOS" in b, "panel: dice que las alertas son solo para pilotos")
    comprobar("noindex" in h.get("X-Robots-Tag", "") and "no-store" in h.get("Cache-Control", ""), "panel: noindex y sin caché")
    comprobar(b.count('value="piloto"') == 1 and b.count('value="espera"') == 1 and b.count('value="borrar"') == 2,
              "panel: botones de cada una")
    code, _h, _b = wsgi("POST", "/admin/revision/lista-espera/accion", cookie, {"s": id_e, "accion": "piloto", "csrf": "mal"})
    comprobar(code == 403 and not alm.es_piloto("espera@example.com"), "acción con csrf malo: 403")
    csrf = app._revision_csrf(cookie)
    code, h, _b = wsgi("POST", "/admin/revision/lista-espera/accion", cookie, {"s": id_e, "accion": "piloto", "csrf": csrf})
    comprobar(code == 303 and h["Location"].endswith("hecho=piloto") and alm.es_piloto("espera@example.com"),
              "pasar a piloto desde el panel")
    comprobar(app._alertas_correo_permitido("espera@example.com"), "recién pasada a piloto: ya puede usar las alertas")
    code, h, _b = wsgi("POST", "/admin/revision/lista-espera/accion", cookie, {"s": id_e, "accion": "espera", "csrf": csrf})
    comprobar(code == 303 and not alm.es_piloto("espera@example.com"), "devolver a la espera desde el panel")
    code, h, _b = wsgi("POST", "/admin/revision/lista-espera/accion", cookie, {"s": id_e, "accion": "borrar", "csrf": csrf})
    comprobar(code == 303 and alm.solicitud(id_e) is None, "borrar desde el panel")
    code, h, _b = wsgi("POST", "/admin/revision/lista-espera/accion", cookie, {"s": id_p, "accion": "otra", "csrf": csrf})
    comprobar(code == 303 and h["Location"].endswith("hecho=") and alm.es_piloto("piloto@example.com"),
              "acción que no existe: no cambia nada")
    code, _h, b = wsgi("GET", "/admin/revision", cookie)
    comprobar('href="/admin/revision/lista-espera"' in b, "la cola enlaza al panel")
    code, _h, b = wsgi("GET", "/admin/revision/alertas", cookie)
    comprobar("SOLO PARA PILOTOS" in b and "1 correo(s)" in b, "el panel de alertas dice cuántos pilotos hay")

    # apagado todo: el panel lo dice y no abre nada
    app.LISTA_ESPERA_ACTIVA = app.ALERTAS_PILOTOS = False
    code, _h, b = wsgi("GET", "/admin/revision/lista-espera", cookie)
    comprobar("APAGADA" in b and "Piloto de Prueba SL" not in b, "apagada: el panel no enseña la lista")
    code, h, _b = wsgi("POST", "/admin/revision/lista-espera/accion", cookie, {"s": id_p, "accion": "borrar", "csrf": csrf})
    comprobar(alm.solicitud(id_p) is not None, "apagada: el panel no borra")
    app.LISTA_ESPERA_ACTIVA = app.ALERTAS_PILOTOS = True

    # el aviso de una solicitud nueva enlaza al panel
    app._lista_espera_avisar(dict(piloto, id=id_p), "nueva")
    fin = time.time() + 5
    while not enviados and time.time() < fin:
        time.sleep(0.05)
    comprobar(enviados and "/admin/revision/lista-espera" in enviados[-1][0]["text"], "el aviso enlaza al panel")

    print(f"{bien[0]} comprobaciones bien, {len(mal)} mal")
    for m in mal[:60]:
        print("  MAL:", m)
    return 1 if mal else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
