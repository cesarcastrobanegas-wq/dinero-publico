# encoding: utf-8
"""Informe gratis generado solo al confirmar (10-12-2026). Datos INVENTADOS, red cortada, Resend interceptado.

  1. informe_gratis_auto sin la web: provincia y sector del formulario -> los del informe; «Toda España» y las vascas
     van a mano; un sector del formulario que abarca varios del informe sale con todos juntos (13-12-2026); con datos
     suficientes «Pendiente de revisar», con pocos «Revisar a mano» (con PDF para mirarlo).
  2. En la web: al confirmar el correo se genera el informe (cola de un solo hilo) y NO sale ningún correo con informe;
     el panel enseña el estado y los botones «Ver informe», «Enviar» y «Volver a generar»; el PDF solo con sesión.
  3. «Enviar»: sin csrf no hace nada; con csrf manda UN correo con el PDF adjunto, el enlace de baja y las cabeceras
     List-Unsubscribe, en el idioma de la persona; un segundo clic no manda otro; si Resend falla, sigue sin enviar;
     sin RESEND_API_KEY no sale nada.
  4. Baja: borra la fila y su PDF; la limpieza borra los PDF sin solicitud.

    python backend/prueba_informe_gratis_auto.py      (proceso pesado: importa la web; de uno en uno)
"""
import base64
import io
import os
import re
import sqlite3
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
import time
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

MAL, BIEN = [], [0]
PERSONA_FISICA = "NOMBRE DE PERSONA FISICA INVENTADA"


def comprobar(cond, texto):
    if cond:
        BIEN[0] += 1
    else:
        MAL.append(texto)
        print("  MAL:", texto, flush=True)


def contratos_inventados(n=40, empresas=8):
    out = []
    for i in range(n):
        e = i % empresas
        out.append({"titulo": f"Servicio de limpieza de dependencias municipales {i}", "empresa": f"LIMPIEZAS INVENTADAS {e} SL",
                    "nif": f"B9000000{e}", "importe_num": 10000.0 + 500 * i, "fecha": f"2026-{1 + i % 10:02d}-15",
                    "organo": "Ayuntamiento de Villainventada", "licitacion_id": f"INV-{i}", "fuente": "PLACE",
                    "url": f"https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&amp;idEvl=inv{i}",
                    "importe_tipo": "adjudicado", "resultado_code": "8", "cargo": "", "directivo": ""})
    out.append({"titulo": "Servicio de limpieza del consultorio", "empresa": PERSONA_FISICA, "nif": "",
                "importe_num": 4000.0, "fecha": "2026-03-03", "organo": "Ayuntamiento de Villainventada",
                "licitacion_id": "INV-PF", "fuente": "PLACE", "importe_tipo": "adjudicado", "resultado_code": "8",
                "cargo": "Persona física", "directivo": ""})
    return out


def contratos_sanidad_social(n=40, empresas=8):
    """Mitad sanitarios (Sanidad y material sanitario), mitad sociales (Formación, educación y servicios sociales):
    ninguno de los dos llega solo a MIN_CONTRATOS; juntos sí (el caso de «Sanidad y servicios sociales»)."""
    out = []
    for i in range(n):
        e = i % empresas
        titulo = (f"Suministro de material sanitario para el consultorio {i}" if i % 2 else
                  f"Servicio de ayuda a domicilio para mayores {i}")
        out.append({"titulo": titulo, "empresa": f"SERVICIOS INVENTADOS {e} SL", "nif": f"B9100000{e}",
                    "importe_num": 8000.0 + 300 * i, "fecha": f"2026-{1 + i % 10:02d}-10",
                    "organo": "Ayuntamiento de Villasocial", "licitacion_id": f"SOC-{i}", "fuente": "PLACE",
                    "importe_tipo": "adjudicado", "resultado_code": "8", "cargo": "", "directivo": ""})
    # 13-12-2026 (informe de Kifi10): lo que NO es sanidad ni servicios sociales aunque lo pareciera por palabras
    for j, (titulo, empresa) in enumerate((("Transporte escolar de alumnos de la Consejería de Educación", "AUTOCARES X SL"),
                                           ("Plataforma informática de gestión de servicios sociales", "INFORMATICA X SL"),
                                           ("Obras de reforma del centro de servicios sociales", "CONSTRUCCIONES X SL"),
                                           ("Servicio de gestión de colonias felinas", "FELINOS X SL"))):
        out.append({"titulo": titulo, "empresa": empresa, "nif": f"B9200000{j}", "importe_num": 900000.0,
                    "fecha": "2026-05-05", "organo": "Ayuntamiento de Villasocial", "licitacion_id": f"NO-{j}",
                    "fuente": "PLACE", "importe_tipo": "adjudicado", "resultado_code": "8", "cargo": "", "directivo": ""})
    return out


def base_sola(ruta):
    db = sqlite3.connect(ruta)
    db.execute("CREATE TABLE municipios (municipio TEXT, provincia TEXT, data TEXT)")
    db.execute("CREATE TABLE contratos_menors_locales (id TEXT, municipio TEXT, organisme TEXT, adjudicatari TEXT, "
               "import_num REAL, data_adjudicacio TEXT, tipus_contracte TEXT, descripcio TEXT, codi_cpv TEXT, "
               "exercici TEXT, ts TEXT, provincia TEXT, fuente TEXT, nif TEXT)")
    import json
    db.execute("INSERT INTO municipios VALUES (?,?,?)", ("villainventada", "murcia",
                                                         json.dumps({"contratos": contratos_inventados()})))
    db.execute("INSERT INTO municipios VALUES (?,?,?)", ("pocodato", "soria",
                                                         json.dumps({"contratos": contratos_inventados(4, 2)})))
    db.execute("INSERT INTO municipios VALUES (?,?,?)", ("villasocial", "almeria",
                                                         json.dumps({"contratos": contratos_sanidad_social()})))
    db.commit()
    db.close()


def parte_1():
    import informe_gratis_auto as G
    pv = {"murcia", "soria", "almeria", "a_coruna", "baleares", "santa_cruz_tenerife", "las_palmas", "pais_vasco"}
    comprobar(G.provincia_clave("Murcia", pv) == ("murcia", ""), "Murcia -> murcia")
    comprobar(G.provincia_clave("A Coruña", pv)[0] == "a_coruna", "A Coruña -> a_coruna")
    comprobar(G.provincia_clave("Illes Balears", pv)[0] == "baleares", "Illes Balears -> baleares")
    comprobar(G.provincia_clave("Santa Cruz de Tenerife", pv)[0] == "santa_cruz_tenerife", "Tenerife")
    comprobar(G.provincia_clave("Las Palmas", pv)[0] == "las_palmas", "Las Palmas")
    for p in ("Álava", "Bizkaia", "Gipuzkoa", "Toda España"):
        comprobar(G.provincia_clave(p, pv)[0] is None, f"{p}: a mano")
    comprobar(G.sector_informe({"sector": "limpieza"}) == (["Limpieza"], ""), "limpieza -> Limpieza")
    comprobar(G.sector_informe({"sector": "obras"})[0] == ["Construcción y obra civil"], "obras")
    comprobar(G.sector_informe({"sector": "otros", "cpv": "90911200"})[0] == ["Limpieza"], "el CPV manda")
    comprobar(G.sector_informe({"sector": "otros", "cpv": "99"})[0] == [], "«Otro sector» con CPV que no casa: a mano")
    comprobar(G.sector_informe({"sector": "otros"})[0] == [], "«Otro sector» sin CPV: a mano")
    # 13-12-2026: los que abarcan varios salen con todos (sus CPV sumados), no a mano
    # 13-12-2026 (revisión del informe de Kifi10): los que abarcan varios tienen su propia regla (A_MEDIDA)
    comprobar(G.sector_informe({"sector": "sanidad"}) == (["Sanidad y servicios sociales"], ""),
              f"sanidad -> regla propia ({G.sector_informe({'sector': 'sanidad'})})")
    comprobar(G.sector_informe({"sector": "sanidad", "cpv": "99"})[0] == ["Sanidad y servicios sociales"],
              "CPV que no casa: la regla del sector del formulario")
    for cod in ("suministros", "consultoria", "formacion", "medio_ambiente"):
        comprobar(G.sector_informe({"sector": cod})[0] == [G.A_MEDIDA[cod]["nombre"]], f"{cod}: regla propia")
    import informe_mercado as IM0
    san = G.A_MEDIDA["sanidad"]
    for cpv, titulo, esperado in (("", "Servicio de ayuda a domicilio", True),
                                  ("", "Gestión del centro de día para personas mayores", True),
                                  ("85121000", "Servicio médico", True), ("85310000", "Servicios sociales", True),
                                  ("33140000", "Material sanitario", True),
                                  ("85200000", "Gestión de colonias felinas", False),
                                  ("80100000", "Escuela infantil", False), ("60130000", "Transporte escolar", False),
                                  ("", "Transporte escolar de la Consejería de Educación", False),
                                  ("", "Plataforma informática de servicios sociales", False),
                                  ("", "Obras de reforma del centro social", False),
                                  ("", "Hotel de Asociaciones Sociosanitarias", False),
                                  ("", "Servicio de colonias felinas", False)):
        comprobar(IM0.a_medida_encaja(san, cpv, titulo) is esperado, f"sanidad: «{titulo}» ({cpv}) -> {esperado}")
    form = G.A_MEDIDA["formacion"]
    comprobar(not IM0.a_medida_encaja(form, "", "Servicio de información turística") and
              not IM0.a_medida_encaja(form, "", "Servicio de promoción en la feria"),
              "formación: «información» y «promoción» no casan (palabra entera)")
    cons = G.A_MEDIDA["consultoria"]
    comprobar(not IM0.a_medida_encaja(cons, "", "Redacción del proyecto y ejecución de las obras del parque") and
              not IM0.a_medida_encaja(cons, "79710000", "Vigilancia") and
              IM0.a_medida_encaja(cons, "", "Redacción del proyecto de urbanización del sector 3"),
              "consultoría: sin obras ni seguridad, con redacción de proyecto")
    import informe_mercado as IM
    import lista_espera as LE
    for codigo, etiqueta, _p in LE.SECTORES:
        ss = G.sectores_del_formulario(codigo)
        comprobar(all(x in IM.NOMBRES_SECTOR for x in ss) and len(set(ss)) == len(ss) and
                  (bool(ss) or codigo == "otros"), f"{etiqueta}: sectores del informe válidos ({ss})")

    d = temporal_pruebas.mkdtemp(prefix="ig_auto_solo_")
    ruta = os.path.join(d, "copia.db")
    base_sola(ruta)
    ahora = datetime(2026, 12, 10, 10, 0)
    lic = [{"id": "L1", "titulo": "Servicio de limpieza del polideportivo", "organo": "Ayuntamiento de Villainventada",
            "fin_plazo": "2026-12-20 14:00", "presupuesto": 40000, "cpv": "90911200", "cpvs": ["90911200"],
            "url": "https://ejemplo.test/a", "provincia": "murcia"},
           {"id": "L2", "titulo": "Limpieza que cierra mañana", "organo": "X", "fin_plazo": "2026-12-11 10:00",
            "presupuesto": 1000, "cpv": "90911200", "cpvs": ["90911200"], "url": "", "provincia": "murcia"},
           {"id": "L3", "titulo": "Limpieza en otra provincia", "organo": "X", "fin_plazo": "2026-12-20 10:00",
            "presupuesto": 1000, "cpv": "90911200", "cpvs": ["90911200"], "url": "", "provincia": "soria"}]
    r = G.generar({"provincia": "Murcia", "sector": "limpieza"}, ruta, lic, ahora, os.path.join(d, "1.pdf"),
                  provincias_validas=pv, hasta="2026-12-10")
    comprobar(r["estado"] == G.PENDIENTE and os.path.exists(r["pdf"]), f"Murcia limpieza: pendiente de revisar ({r})")
    comprobar(r["abiertas"] == 1, "solo la licitación de su provincia que no cierra ya")
    comprobar(r["contratos"] >= 40 and r["sociedades"] == 8, f"contratos y sociedades ({r['contratos']}, {r['sociedades']})")
    r = G.generar({"provincia": "Soria", "sector": "limpieza"}, ruta, lic, ahora, os.path.join(d, "2.pdf"),
                  provincias_validas=pv, hasta="2026-12-10")
    comprobar(r["estado"] == G.A_MANO and "pocos datos" in r["nota"] and os.path.exists(r["pdf"]),
              f"Soria con pocos datos: a mano, con PDF para mirarlo ({r['nota']})")
    r = G.generar({"provincia": "Toda España", "sector": "limpieza"}, ruta, lic, ahora, os.path.join(d, "3.pdf"),
                  provincias_validas=pv)
    comprobar(r["estado"] == G.A_MANO and not r["pdf"] and not os.path.exists(os.path.join(d, "3.pdf")),
              "Toda España: a mano y sin PDF")
    # «Sanidad y servicios sociales» sin CPV (la solicitud de Kifi10): los dos sectores juntos, pendiente de revisar
    r = G.generar({"provincia": "Almería", "sector": "sanidad"}, ruta, lic, ahora, os.path.join(d, "4.pdf"),
                  provincias_validas=pv, hasta="2026-12-10")
    comprobar(r["estado"] == G.PENDIENTE and os.path.exists(r["pdf"]) and r["contratos"] == 40
              and r["sociedades"] == 8, f"Almería sanidad: sanitarios + sociales, sin autobuses, informática, obras "
                                        f"ni colonias felinas; pendiente de revisar ({r})")
    comprobar(r["sector"] == "Sanidad y servicios sociales", f"la nota lleva el sector ({r['nota']})")
    lic_al = [{"id": "F1", "titulo": "Servicio de gestión de colonias felinas", "organo": "X", "presupuesto": 9000,
               "fin_plazo": "2026-12-20 14:00", "cpv": "85200000", "cpvs": ["85200000"], "url": "", "provincia": "almeria"},
              {"id": "F2", "titulo": "Servicio de ayuda a domicilio", "organo": "X", "presupuesto": 9000,
               "fin_plazo": "2026-12-20 14:00", "cpv": "85310000", "cpvs": ["85310000"], "url": "", "provincia": "almeria"}]
    r2 = G.generar({"provincia": "Almería", "sector": "sanidad"}, ruta, lic_al, ahora, os.path.join(d, "4b.pdf"),
                   provincias_validas=pv, hasta="2026-12-10")
    comprobar(r2["abiertas"] == 1, f"licitaciones: la ayuda a domicilio sí, las colonias felinas no ({r2['abiertas']})")
    try:
        from pypdf import PdfReader
        texto = " ".join((pg.extract_text() or "") for pg in PdfReader(r["pdf"]).pages)
        comprobar(f"Sanidad y servicios sociales en {IM.nombre_provincia('almeria')}" in " ".join(texto.split()),
                  "título con el sector del formulario")
        comprobar("AUTOCARES" not in texto and "FELINOS" not in texto and "CONSTRUCCIONES X" not in texto,
                  "en el PDF no salen autobuses, colonias felinas ni la constructora")
        comprobar("del sectores" not in texto, "sin la errata «del sectores»")
    except ImportError:
        pass
    for prov in ("Toda España", "Bizkaia"):
        r = G.generar({"provincia": prov, "sector": "sanidad"}, ruta, lic, ahora, os.path.join(d, "5.pdf"),
                      provincias_validas=pv)
        comprobar(r["estado"] == G.A_MANO and not r["pdf"], f"{prov} con sanidad: sigue a mano")
    r = G.generar({"provincia": "Soria", "sector": "sanidad"}, ruta, lic, ahora, os.path.join(d, "6.pdf"),
                  provincias_validas=pv, hasta="2026-12-10")
    comprobar(r["estado"] == G.A_MANO and "pocos datos" in r["nota"], "sanidad con pocos datos: a mano")


def parte_2():
    data_dir = temporal_pruebas.mkdtemp(prefix="ig_auto_web_")
    os.environ.update(DATA_DIR=data_dir, HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9",
                      RESEND_API_KEY="re_prueba_sin_red", AVISO_COMENTARIOS_EMAIL="avisos@example.com",
                      ADMIN_TOKEN="clave-de-prueba-ig-auto", I18N_PUBLICADOS="gl,ca,eu",
                      DINERO_HILOS_EN_POST_FORK="1")
    real = sys.stdout
    sys.stdout = io.StringIO()
    try:
        import app
    finally:
        sys.stdout = real
    app.INFORME_GRATIS_ACTIVO = True
    app._DISCO_CONFIABLE = True
    enviados = []
    respuesta = {"codigo": 200}

    def falso_envio(payload, api_key, tipo="comentario"):
        enviados.append((payload, tipo))
        return respuesta["codigo"], "{}"
    app._aviso_comentarios_enviar = falso_envio

    def con_informe():
        return [p for p, _t in enviados if p.get("attachments")]

    def post(ruta, ip, **campos):
        marca = app._IP_PETICION.set(ip)
        try:
            return app._route_post_i18n(ruta, {k: [v] for k, v in campos.items()})
        finally:
            app._IP_PETICION.reset(marca)

    def wsgi(metodo, ruta, query="", cuerpo=b"", cookie=""):
        captura = {}
        environ = {"REQUEST_METHOD": metodo, "PATH_INFO": ruta, "QUERY_STRING": query,
                   "CONTENT_LENGTH": str(len(cuerpo)), "wsgi.input": io.BytesIO(cuerpo), "HTTP_COOKIE": cookie,
                   "wsgi.url_scheme": "http", "REMOTE_ADDR": "192.0.2.50", "HTTP_USER_AGENT": "prueba"}
        partes = app._app_wsgi(environ, lambda estado, cab, exc=None: captura.update(estado=estado, cab=dict(cab)))
        return int(captura["estado"].split()[0]), captura["cab"], b"".join(partes)

    # fichas inventadas en la base de la web
    app._db_set_municipio("Villainventada", {"municipio": "Villainventada", "contratos": contratos_inventados(),
                                             "total_contratos": 41, "timestamp": time.time()}, "murcia")
    alm = app._informe_gratis_almacen()

    def solicitar(correo, provincia, sector, ip, idioma_ruta="", cpv=""):
        n_antes = len(enviados)
        post(f"{idioma_ruta}/informe-gratis", ip, nombre="Persona Inventada", empresa="Empresa Inventada SL",
             correo=correo, provincia=provincia, sector=sector, cpv=cpv, comentario="", privacidad="si")
        fin = time.time() + 5
        while len(enviados) <= n_antes and time.time() < fin:
            time.sleep(0.05)
        sid = max(s["id"] for s in alm.lista() if s["correo"] == correo.lower())
        post(f"{idioma_ruta}/informe-gratis/confirmar", ip, s=str(sid), k=alm.firma("confirmar", sid))
        return sid

    s1 = solicitar("uno@example.com", "Murcia", "limpieza", "192.0.2.11", idioma_ruta="/ca")
    s2 = solicitar("dos@example.com", "Toda España", "limpieza", "192.0.2.12")
    s3 = solicitar("tres@example.com", "Murcia", "otros", "192.0.2.13")
    s4 = solicitar("cuatro@example.com", "Murcia", "sanidad", "192.0.2.14")
    app._INFORME_GRATIS_COLA.join()
    time.sleep(0.3)                     # los correos de aviso y «recibido» van en hilos aparte
    e1, e2, e3 = alm.solicitud(s1), alm.solicitud(s2), alm.solicitud(s3)
    comprobar(e1["informe_estado"] == "pendiente_revisar" and os.path.exists(app._informe_gratis_pdf(s1)),
              f"al confirmar se genera solo: pendiente de revisar ({e1['informe_estado']}: {e1['informe_nota']})")
    comprobar(e2["informe_estado"] == "revisar_a_mano" and not os.path.exists(app._informe_gratis_pdf(s2)),
              f"Toda España: revisar a mano ({e2['informe_nota']})")
    comprobar(e3["informe_estado"] == "revisar_a_mano" and "Otro sector" in e3["informe_nota"],
              f"«Otro sector» sin CPV: a mano ({e3['informe_nota']})")
    e4 = alm.solicitud(s4)
    comprobar(e4["informe_estado"] == "pendiente_revisar" and os.path.exists(app._informe_gratis_pdf(s4))
              and "Sanidad y servicios sociales" in e4["informe_nota"],
              f"«Sanidad y servicios sociales»: todos sus sectores, pendiente de revisar ({e4['informe_nota']})")
    comprobar(not con_informe(), "NADA se envía solo: ningún correo con informe tras confirmar")
    comprobar(not any(e1["informe_enviado"] or e["informe_enviado"] for e in (e2, e3)), "nadie marcado como enviado")
    comprobar({t for _p, t in enviados} <= {"informe-gratis-confirmacion", "informe-gratis-aviso",
                                            "informe-gratis-recibido"}, f"solo los correos de siempre ({ {t for _p, t in enviados} })")
    aviso = [p for p, t in enviados if t == "informe-gratis-aviso"][0]
    comprobar("NO se envía nada hasta que pulses «Enviar»" in aviso["text"], "el aviso a César lo dice")

    # panel
    code, _h, b = wsgi("GET", "/admin/revision/interesados/informe", query=f"s={s1}")
    comprobar(not b.startswith(b"%PDF"), "el PDF sin sesión: no")
    cookie_val = app._revision_cookie_nueva()
    cookie = f"dp_rev={cookie_val}"
    csrf = app._revision_csrf(cookie_val)
    code, _h, b = wsgi("GET", "/admin/revision/interesados", cookie=cookie)
    t = b.decode("utf-8")
    comprobar(code == 200 and "Pendiente de revisar" in t and "Revisar a mano" in t, "el panel enseña los estados")
    comprobar("Ver informe" in t and 'value="enviar_informe"' in t and 'value="regenerar"' in t, "botones del panel")
    code, h, b = wsgi("GET", "/admin/revision/interesados/informe", query=f"s={s1}", cookie=cookie)
    comprobar(code == 200 and h.get("Content-Type") == "application/pdf" and b.startswith(b"%PDF"), "Ver informe")
    try:
        from pypdf import PdfReader
        texto_pdf = " ".join((pg.extract_text() or "") for pg in PdfReader(io.BytesIO(b)).pages)
        comprobar("Limpieza" in texto_pdf and PERSONA_FISICA not in texto_pdf, "PDF del sector, sin la persona física")
        comprobar("INFORME DE MUESTRA" not in texto_pdf, "no lleva la marca de muestra")
    except ImportError:
        pass

    # enviar
    code, _h, _b = wsgi("POST", "/admin/revision/interesados/accion", cuerpo=f"s={s1}&accion=enviar_informe".encode(),
                        cookie=cookie)
    comprobar(code == 403 and not con_informe(), "Enviar sin csrf: 403 y nada sale")
    respuesta["codigo"] = 422
    code, h, _b = wsgi("POST", "/admin/revision/interesados/accion",
                       cuerpo=f"s={s1}&accion=enviar_informe&csrf={csrf}".encode(), cookie=cookie)
    comprobar("fallo_envio" in h.get("Location", ""), "si Resend no lo acepta, el panel lo dice")
    comprobar(alm.solicitud(s1)["informe_estado"] == "pendiente_revisar" and not alm.solicitud(s1)["informe_enviado"],
              "si Resend falla, sigue sin enviar y se puede volver a pulsar")
    respuesta["codigo"] = 200
    antes = len(con_informe())
    code, h, _b = wsgi("POST", "/admin/revision/interesados/accion",
                       cuerpo=f"s={s1}&accion=enviar_informe&csrf={csrf}".encode(), cookie=cookie)
    comprobar("informe_enviado" in h.get("Location", ""), "Enviar: aviso de enviado")
    nuevos = con_informe()[antes:]
    comprobar(len(nuevos) == 1, f"Enviar manda UN correo ({len(nuevos)})")
    p = nuevos[-1]
    adj = p["attachments"][0]
    comprobar(adj["filename"].endswith(".pdf") and base64.b64decode(adj["content"]).startswith(b"%PDF"),
              "el PDF va adjunto")
    comprobar(p["to"] == ["uno@example.com"], "a la persona")
    comprobar(re.search(r"/informe-gratis/baja\?s=\d+&k=[0-9a-f]+", p["text"]) and "List-Unsubscribe" in p["headers"],
              "con el enlace de baja y List-Unsubscribe")
    comprobar("El teu informe de contractació pública" in p["subject"], f"en su idioma ({p['subject']})")
    e1 = alm.solicitud(s1)
    comprobar(e1["informe_estado"] == "enviado" and e1["informe_enviado"], "queda «Enviado»")
    code, h, _b = wsgi("POST", "/admin/revision/interesados/accion",
                       cuerpo=f"s={s1}&accion=enviar_informe&csrf={csrf}".encode(), cookie=cookie)
    comprobar(len(con_informe()) == antes + 1 and "no_enviable" in h.get("Location", ""), "un segundo clic no manda otro")

    # sin RESEND_API_KEY
    os.environ["RESEND_API_KEY"] = ""
    alm.poner_informe(s2, "revisar_a_mano", "prueba")
    os.makedirs(app._informe_gratis_dir(), exist_ok=True)
    with open(app._informe_gratis_pdf(s2), "wb") as f:
        f.write(b"%PDF-1.4 prueba")
    n = len(con_informe())
    comprobar(app._informe_gratis_enviar_informe(s2) == "sin_resend" and len(con_informe()) == n,
              "sin RESEND_API_KEY no sale nada")
    os.environ["RESEND_API_KEY"] = "re_prueba_sin_red"

    # volver a generar (a mano -> sigue a mano, sin enviar)
    code, h, _b = wsgi("POST", "/admin/revision/interesados/accion",
                       cuerpo=f"s={s3}&accion=regenerar&csrf={csrf}".encode(), cookie=cookie)
    app._INFORME_GRATIS_COLA.join()
    comprobar(alm.solicitud(s3)["informe_estado"] == "revisar_a_mano" and len(con_informe()) == n,
              "volver a generar: no envía nada")
    # la solicitud de Kifi10 (13-12-2026): se quedó «Revisar a mano» con el código anterior y sin PDF; «Volver a
    # generar» la deja «Pendiente de revisar» con el informe de todos sus sectores, sin enviar nada
    app._informe_gratis_borrar_pdf(s4)
    alm.poner_informe(s4, "revisar_a_mano", "el sector del formulario abarca varios del informe y no hay CPV")
    code, h, _b = wsgi("POST", "/admin/revision/interesados/accion",
                       cuerpo=f"s={s4}&accion=regenerar&csrf={csrf}".encode(), cookie=cookie)
    app._INFORME_GRATIS_COLA.join()
    e4 = alm.solicitud(s4)
    comprobar(e4["informe_estado"] == "pendiente_revisar" and os.path.exists(app._informe_gratis_pdf(s4))
              and len(con_informe()) == n and not e4["informe_enviado"],
              f"varios sectores: «Volver a generar» -> pendiente de revisar, sin enviar ({e4['informe_nota']})")
    code, _h, b = wsgi("GET", "/admin/revision/interesados", cookie=cookie)
    t = b.decode("utf-8", "replace")
    comprobar(f'/admin/revision/interesados/informe?s={s4}"' in t, "el panel enseña «Ver informe» de esa solicitud")
    comprobar(app._informe_gratis_encolar(s1) is False, "un informe enviado no se vuelve a generar")

    # baja y limpieza
    code, _h, _b = wsgi("POST", "/informe-gratis/baja-correo", query=f"s={s2}&k={alm.firma('baja', s2)}")
    comprobar(alm.solicitud(s2) is None and not os.path.exists(app._informe_gratis_pdf(s2)), "baja: fila y PDF fuera")
    with open(os.path.join(app._informe_gratis_dir(), "999.pdf"), "wb") as f:
        f.write(b"%PDF")
    comprobar(app._informe_gratis_pdfs_huerfanos() == 1 and os.path.exists(app._informe_gratis_pdf(s1)),
              "la limpieza borra los PDF sin solicitud y deja los demás")


def main():
    parte_1()
    parte_2()
    print(f"{BIEN[0]} bien, {len(MAL)} mal")
    for m in MAL:
        print("  MAL:", m)
    print("TODO BIEN" if not MAL else "HAY FALLOS")
    sys.exit(1 if MAL else 0)


if __name__ == "__main__":
    main()
