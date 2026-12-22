# encoding: utf-8
"""Prueba SIN RED de los plazos privados (29-11-2026): plazos_privados.py solo y, después, el panel
/admin/revision/plazos y POST /admin/plazos/revisar con la web montada en una carpeta temporal (base vacía).
Datos inventados: ningún nombre de persona.

    python backend/prueba_plazos_privados.py          (proceso pesado: importa la web; de uno en uno)
    python backend/prueba_plazos_privados.py --solo-modulo
"""
import io
import json
import os
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
from urllib.parse import urlencode

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
import plazos_privados as PLZ  # noqa: E402

mal, bien = [], [0]


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


CANDIDATO = {"municipio": "Villaprueba", "provincia": "toledo", "organismo": "Ayuntamiento de Villaprueba",
             "adjudicatario": "EMPRESA INVENTADA, S.L.", "nif": "B00000000", "n_contratos": 2, "suma": 29000.5,
             "regla": "r1", "contratos": [
                 {"fecha": "2026-06-09", "importe": 14500.25, "descripcion": "Suministro de prueba", "fuente": "PLACE",
                  "url": "https://contrataciondelestado.es/prueba1", "id": "1"},
                 {"fecha": "2026-06-09", "importe": 14500.25, "descripcion": "Suministro de prueba 2", "fuente": "PLACE",
                  "url": "", "id": "2"}]}


def modulo():
    d = temporal_pruebas.mkdtemp(prefix="plazos_")
    alm = PLZ.Almacen(os.path.join(d, "plazos.db"))
    comprobar(PLZ.sumar_dias("2026-11-16", 11) == "2026-11-27", "16-11 + 11 días = 27-11")
    comprobar(PLZ.fecha_larga("2026-11-27") == "27 de noviembre de 2026", "fecha larga")
    i = alm.nuevo("peticion", "Villaprueba (toledo) · 2 contratos", "2026-11-16", "2026-11-27", clave="h1")
    comprobar(isinstance(i, int), "nuevo plazo")
    comprobar(alm.nuevo("peticion", "otra", "2026-11-16", "2026-11-27", clave="h1") is None,
              "no se repite el mismo caso abierto")
    comprobar(alm.nuevo("peticion", "x", "2026-11-16", "2026-11-10") is None, "límite antes del inicio: no")
    comprobar(alm.nuevo("inventado", "x", "2026-11-16", "2026-11-20") is None, "tipo desconocido: no")
    comprobar(alm.nuevo("peticion", "", "2026-11-16", "2026-11-20") is None, "sin título: no")
    comprobar(alm.pendientes_de_aviso("2026-11-26") == [], "antes del límite no se avisa (petición: el mismo día)")
    pend = alm.pendientes_de_aviso("2026-11-27")
    comprobar(len(pend) == 1 and pend[0][1] == 0, f"el día del límite se avisa: {pend}")
    asunto, cuerpo = PLZ.texto_aviso(pend, "2026-11-27")
    comprobar("vence HOY" in cuerpo and "Villaprueba" in cuerpo and asunto == "Plazos: 1 aviso", f"aviso: {asunto}")
    alm.marcar_avisados(pend, "2026-11-27")
    comprobar(alm.pendientes_de_aviso("2026-11-28") == [], "avisado una sola vez")
    comprobar("VENCIDO" in PLZ.texto_aviso(pend, "2026-11-29")[1], "pasado el límite: VENCIDO")
    comprobar(alm.cambiar_estado(i, "respondido") and alm.lista() == [], "respondido: ya no está abierto")
    comprobar(alm.cambiar_estado(i, "abierto") and len(alm.pendientes_de_aviso("2026-11-28")) == 1,
              "reabrir vuelve a avisar")
    comprobar(alm.claves("peticion") == {"h1"}, "claves")
    comprobar(alm.borrar(i) and alm.lista(estados=None) == [], "borrar")
    asunto, cuerpo = PLZ.texto_peticion(CANDIDATO, "2026-12-10")
    comprobar("Ayuntamiento de Villaprueba" in asunto, f"asunto: {asunto}")
    comprobar("09-06-2026 · 14.500,25 € sin impuestos · Suministro de prueba" in cuerpo, "fila del contrato")
    comprobar("https://contrataciondelestado.es/prueba1" in cuerpo and "EMPRESA INVENTADA, S.L." in cuerpo, "enlace")
    comprobar("29.000,50 €" in cuerpo and "10 de diciembre de 2026" in cuerpo and "[FIRMA]" in cuerpo, "suma y fecha")
    for palabra in ("fraude", "ilegal", "irregular", "sospech", "fraccion", "delito", "corrupc"):
        comprobar(palabra not in cuerpo.lower(), f"lenguaje neutro: sale «{palabra}»")
    _, cuerpo = PLZ.texto_peticion(CANDIDATO, "2026-12-10", persona_fisica=True)
    comprobar("EMPRESA INVENTADA" not in cuerpo and "persona física" in cuerpo, "persona física: sin nombre")


def web():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="plazos_web_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", ADMIN_TOKEN="clave-de-prueba-" + "0" * 40)
    for v in ("RESEND_API_KEY", "AVISO_REVISION_EMAIL", "AVISO_COMENTARIOS_EMAIL", "EXCLUSION_CLAVE"):
        os.environ.pop(v, None)
    import app
    with app._db_lock:
        app._db.execute("INSERT INTO revision_candidatos (huella, regla, municipio, provincia, datos, estado, revisado) "
                        "VALUES (?,?,?,?,?,?,?)", ("huella-prueba", "r1", "Villaprueba", "toledo",
                                                   json.dumps(CANDIDATO), "caso", "2026-11-29 20:00:00"))
        app._db.commit()
    cookie = app._revision_cookie_nueva()
    env = lambda **k: dict({"HTTP_COOKIE": f"dp_rev={cookie}", "wsgi.url_scheme": "https"}, **k)
    code, _h, body = app._revision_wsgi("GET", "/admin/revision/plazos", {}, env())
    pagina = body.decode("utf-8")
    comprobar(code == 200 and "Casos sin petición de versión (1)" in pagina, f"panel: {code}")
    comprobar("Correo preparado" in pagina and "Suministro de prueba" in pagina, "correo preparado en el panel")
    code, _h, _b = app._revision_wsgi("GET", "/admin/revision/plazos", {}, {"wsgi.url_scheme": "https"})
    comprobar(b"Clave incorrecta" not in _b and b"clave" in _b.lower() and b"Casos sin" not in _b,
              "sin sesión: pide la clave")
    csrf = app._revision_csrf(cookie)

    def post(datos):
        cuerpo = urlencode(datos).encode()
        return app._revision_wsgi("POST", "/admin/revision/plazos/accion", {},
                                  env(CONTENT_LENGTH=str(len(cuerpo)), **{"wsgi.input": io.BytesIO(cuerpo)}))
    code, h, _ = post({"csrf": "malo", "accion": "peticion_nueva", "huella": "huella-prueba"})
    comprobar(code == 403, f"sin csrf: 403 ({code})")
    code, h, _ = post({"csrf": csrf, "accion": "peticion_nueva", "huella": "huella-prueba", "inicio": "2026-11-16",
                       "dias": "11"})
    comprobar(code == 303 and h["Location"].endswith("hecho=apuntado"), f"apuntar enviada: {code} {h}")
    abiertos = app._plazos_almacen().lista()
    comprobar(len(abiertos) == 1 and abiertos[0]["limite"] == "2026-11-27", f"plazo guardado: {abiertos}")
    pagina = app._revision_wsgi("GET", "/admin/revision/plazos", {}, env())[2].decode("utf-8")
    comprobar("Casos sin petición de versión (0)" in pagina and "Abiertos (1)" in pagina and "VENCIDO" in pagina,
              "el caso pasa a abiertos")
    code, h, _ = post({"csrf": csrf, "accion": "nuevo", "tipo": "peticion", "titulo": "Otro municipio de prueba",
                       "inicio": app._ahora_madrid().strftime("%Y-%m-%d"), "dias": "30"})   # vence dentro de 30 días: sin aviso
    comprobar(h.get("Location", "").endswith("hecho=apuntado"), "apuntar a mano")
    # aviso: sin configuración no sale y no se marca
    r = app._plazos_revisar()
    comprobar(r == {"avisos": 1, "aviso_correo": "no enviado: falta configuración"}, f"sin Resend: {r}")
    os.environ.update(RESEND_API_KEY="re_falsa", AVISO_REVISION_EMAIL="destino@example.org")
    enviados = []
    app._aviso_comentarios_enviar = lambda payload, key, tipo="": (enviados.append(payload) or (200, "{}"))
    r = app._plazos_revisar()
    comprobar(r == {"avisos": 1, "aviso_correo": "enviado"} and "Villaprueba" in enviados[0]["text"], f"aviso: {r}")
    comprobar("Villaprueba" not in json.dumps(r), "la respuesta no lleva títulos")
    comprobar(app._plazos_revisar() == {"avisos": 0, "aviso_correo": "no hace falta"}, "no se repite")
    comprobar(os.path.exists(os.path.join(os.environ["DATA_DIR"], "plazos.db")), "plazos.db aparte")
    with app._db_lock:
        tablas = {r[0] for r in app._db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    comprobar(not {"plazos", "plazos_avisos"} & tablas, "nada de plazos en cache.db")


modulo()
if "--solo-modulo" not in sys.argv:
    web()
print(f"{bien[0]} bien, {len(mal)} mal")
for m in mal:
    print("  MAL:", m)
print("TODO BIEN" if not mal else "HAY FALLOS")
sys.exit(1 if mal else 0)
