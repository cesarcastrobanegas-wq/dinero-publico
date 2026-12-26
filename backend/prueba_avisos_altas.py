# encoding: utf-8
"""Prueba SIN RED del aviso a César de las altas confirmadas (14-12-2026): alertas por correo (/alertas) y filtro de
licitaciones (/filtro-licitaciones) no avisaban; comentarios, informe gratis y lista de espera sí.
  - pedir una alerta (sin confirmar) NO avisa; confirmarla avisa una vez, al destino de los comentarios, con
    «responder a» la persona, tipo «alta-alerta»; volver a pulsar el mismo enlace no repite el aviso;
  - lo mismo en el filtro de licitaciones (tipo «alta-filtro»), con el perfil resumido en el cuerpo;
  - sin RESEND_API_KEY no se lanza nada y queda registrado como no enviado; el tope por hora corta los avisos.
Resend simulado: no sale nada a la red. Correos de dominios reservados (example.com), ningún dato de nadie.

    python backend/prueba_avisos_altas.py      (proceso pesado: importa la web; de uno en uno)
"""
import io
import os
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


PERFIL = {"descripcion": "Pyme de limpieza inventada", "sector_texto": "Limpieza de edificios", "cpvs": ["909"],
          "provincias": ["murcia"], "trabajadores": 5, "facturacion": "150k-300k", "clasificacion": [], "ute": True,
          "experiencia_publica": False, "certificados": [], "tipos": ["servicios"], "anio_constitucion": 2012}


def main():
    data_dir = temporal_pruebas.mkdtemp(prefix="avisos_altas_")
    os.environ.update(DATA_DIR=data_dir, HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9",
                      ALERTAS_ACTIVAS="1", FILTRO_FORMULARIO="1", RESEND_API_KEY="re_prueba_sin_red",
                      AVISO_COMENTARIOS_EMAIL="avisos@example.com")
    for v in ("ALERTAS_SOLO_CORREOS", "SOCIOS_SOLO_CORREOS"):
        os.environ.pop(v, None)
    real = sys.stdout
    sys.stdout = io.StringIO()                       # app.py habla mucho al importar
    try:
        import app
    finally:
        sys.stdout = real
    avisos = []
    app._aviso_comentarios_enviar = lambda payload, api_key, tipo="comentario": avisos.append((payload, tipo)) or (200, "{}")
    app._alertas_enviar = lambda *a, **k: None       # correos a la persona (confirmación): no salen
    app._socios_enviar = lambda *a, **k: None
    app._alertas_registrar_listas = lambda alm, ahora: None
    app._filtro_licitaciones_abiertas = lambda: []

    def esperar(n, maximo=5):
        fin = time.time() + maximo
        while len(avisos) < n and time.time() < fin:
            time.sleep(0.05)
        time.sleep(0.2)

    def post(ruta, **campos):
        code, _h, body = app._route_post_i18n(ruta, {k: [v] for k, v in campos.items()})
        return code, body.decode("utf-8") if isinstance(body, bytes) else body

    # ── alertas ─────────────────────────────────────────────────────────────────────────────────────────────────
    alm = app._alertas_almacen()
    code, _b = post("/alertas/alta", tipo="licitaciones", provincia="murcia", correo="persona@example.com", idioma="es")
    comprobar(code in (302, 303), f"alerta: el alta redirige a «revisa tu correo» ({code})")
    aid = alm.db.execute("SELECT max(id) FROM alertas").fetchone()[0]
    comprobar(aid is not None, "alerta: se ha guardado la petición")
    esperar(1, maximo=1)
    comprobar(not avisos, "alerta: pedirla sin confirmar NO avisa")
    if aid is not None:
        firma = alm.firma("confirmar", str(aid))
        code, b = post("/alertas/confirmar", a=str(aid), k=firma)
        comprobar(code == 200 and "Alerta activada" in b, f"alerta: confirmada ({code})")
        esperar(1)
        comprobar(len(avisos) == 1, f"alerta: un aviso al confirmar ({len(avisos)})")
        if avisos:
            payload, tipo = avisos[0]
            comprobar(tipo == "alta-alerta", f"alerta: tipo del aviso ({tipo})")
            comprobar(payload["to"] == ["avisos@example.com"], "alerta: destino = el de los comentarios")
            comprobar(payload.get("reply_to") == "persona@example.com", "alerta: responder a la persona")
            comprobar(payload["from"] == app._avisos_remitente(), "alerta: mismo remitente que los comentarios")
            comprobar(payload["subject"].startswith("Nueva alerta confirmada"), f"alerta: asunto ({payload['subject']})")
            comprobar("persona@example.com" in payload["text"] and "Cuándo:" in payload["text"]
                      and "/admin/revision/alertas" in payload["text"], "alerta: cuerpo")
        code, b = post("/alertas/confirmar", a=str(aid), k=firma)
        esperar(2, maximo=1)
        comprobar(len(avisos) == 1, f"alerta: el mismo enlace otra vez no repite el aviso ({len(avisos)})")
    code, _b = post("/alertas/confirmar", a=str(aid or 1), k="firma-falsa")
    esperar(2, maximo=1)
    comprobar(len(avisos) == 1, "alerta: un enlace falso no avisa")

    # ── filtro de licitaciones ──────────────────────────────────────────────────────────────────────────────────
    soc = app._socios_almacen()
    r = soc.alta("empresa@example.com", PERFIL)
    comprobar(r["resultado"] == "confirmar", f"filtro: alta pendiente ({r['resultado']})")
    pid = r["perfil"]["id"]
    firma = soc.firma("confirmar", pid, app.SOC.huella(soc.a_confirmar(r["perfil"])))
    n0 = len(avisos)
    code, b = post(app.FFORM.RUTA + "/confirmar", p=str(pid), k=firma)
    comprobar(code == 200, f"filtro: confirmado ({code})")
    esperar(n0 + 1)
    comprobar(len(avisos) == n0 + 1, f"filtro: un aviso al confirmar ({len(avisos) - n0})")
    if len(avisos) > n0:
        payload, tipo = avisos[-1]
        comprobar(tipo == "alta-filtro", f"filtro: tipo del aviso ({tipo})")
        comprobar(payload.get("reply_to") == "empresa@example.com", "filtro: responder a la empresa")
        comprobar(payload["subject"].startswith("Nueva alta confirmada"), f"filtro: asunto ({payload['subject']})")
        comprobar("Sector: Limpieza de edificios" in payload["text"] and "Provincias: " in payload["text"],
                  "filtro: el perfil va resumido en el cuerpo")
    code, b = post(app.FFORM.RUTA + "/confirmar", p=str(pid), k=firma)
    esperar(n0 + 2, maximo=1)
    comprobar(len(avisos) == n0 + 1, "filtro: el mismo enlace otra vez no repite el aviso")

    # ── sin clave de Resend y tope por hora ─────────────────────────────────────────────────────────────────────
    n0 = len(avisos)
    os.environ.pop("RESEND_API_KEY")
    comprobar(app._avisar_alta_por_correo("alta-alerta", "x", ["x"]) is False, "sin RESEND_API_KEY: no se lanza")
    comprobar(any(a["tipo"] == "alta-alerta" and not a["enviado"] for a in app._avisos_ultimos(5)),
              "sin RESEND_API_KEY: queda registrado como no enviado")
    os.environ["RESEND_API_KEY"] = "re_prueba_sin_red"
    app._avisos_altas.clear()
    lanzados = sum(app._avisar_alta_por_correo("alta-alerta", "x", ["x"]) for _ in range(app._AVISOS_ALTAS_MAX_HORA + 5))
    comprobar(lanzados == app._AVISOS_ALTAS_MAX_HORA, f"tope por hora ({lanzados})")
    esperar(n0 + lanzados)

    print(f"{bien[0]}/{bien[0] + len(mal)} comprobaciones bien")
    for m in mal:
        print("  MAL:", m)
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
