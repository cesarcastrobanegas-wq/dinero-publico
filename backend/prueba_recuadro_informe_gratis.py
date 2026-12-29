# encoding: utf-8
"""Prueba SIN RED del recuadro del informe gratis (21-12-2026): en /convocatorias (licitaciones) y en cada ficha de
empresa, un aviso con un botón a /informe-gratis que abre el formulario con la provincia y el sector ya elegidos.
26-12-2026: «¿Es tu empresa?» en la ficha, con el NIF de la SOCIEDAD (nunca un DNI ni un NIE) que rellena el nombre;
bloque arriba de la portada, enlace en el menú y en el pie, robots.txt y recuento de clics.

Web montada en una carpeta temporal con empresas y NIF INVENTADOS.

    python backend/prueba_recuadro_informe_gratis.py      (proceso pesado: importa la web; de uno en uno)
"""
import os
import re
import sqlite3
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


def main():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="recuadro_ig_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", DINERO_HILOS_EN_POST_FORK="1")
    os.environ.pop("INFORME_GRATIS_ACTIVO", None)
    import app

    def get(ruta):
        ruta_sin_q, _, query = ruta.partition("?")
        code, h, body = app._route_get_i18n(ruta_sin_q, app.parse_qs(query), gzip_ok=False, query_string=query)
        return code, dict(h), body.decode("utf-8") if isinstance(body, bytes) else body

    # ── funciones sueltas ──────────────────────────────────────────────────────────────────────────────────────
    comprobar(app._ig_sector_de_cpv("45") == "obras", "CPV 45 -> obras")
    comprobar(app._ig_sector_de_cpv("90910000") == "limpieza", "CPV 9091… -> limpieza")
    comprobar(app._ig_sector_de_cpv("72") == "informatica", "división 72 -> informática")
    comprobar(app._ig_sector_de_cpv("90") == "", "división 90 (limpieza y residuos) -> ninguno")
    comprobar(app._ig_sector_de_cpv("") == "", "sin CPV -> ninguno")
    comprobar(app._ig_provincia_etiqueta("murcia") == "Murcia", "murcia -> Murcia")
    comprobar(app._ig_provincia_etiqueta("<script>") == "", "provincia rara -> ninguna")
    comprobar(app._informe_gratis_url("murcia", "limpieza") == "/informe-gratis?provincia=murcia&sector=limpieza",
              f"URL con provincia y sector ({app._informe_gratis_url('murcia', 'limpieza')})")
    comprobar(app._informe_gratis_url("x", "otros") == "/informe-gratis", "URL sin datos válidos -> sin parámetros")

    # ── apagado: nada ──────────────────────────────────────────────────────────────────────────────────────────
    comprobar(not app.INFORME_GRATIS_ACTIVO, "por defecto está apagado")
    _c, _h, t = get("/convocatorias?zona=p:murcia&sector=45")
    comprobar("ig-recuadro" not in t, "apagado: sin recuadro en convocatorias")

    app.INFORME_GRATIS_ACTIVO = True
    # ── convocatorias ───────────────────────────────────────────────────────────────────────────────────────────
    code, _h, t = get("/convocatorias?zona=p:murcia&sector=45")
    comprobar(code == 200 and 'class="ig-recuadro"' in t, f"convocatorias: recuadro ({code})")
    comprobar("¿Tienes una empresa?" in t and "Te enviamos gratis un PDF con las licitaciones abiertas" in t and "nif=" not in t,
              "convocatorias: el texto encargado, sin NIF")
    comprobar('href="/informe-gratis?provincia=murcia&amp;sector=obras"' in t, "convocatorias: botón con Murcia y obras")
    comprobar(t.index('class="ig-recuadro"') < t.index('class="fue-card"') < t.rindex('class="ig-recuadro"')
              and t.count('class="ig-recuadro"') == 2 and "¿No has encontrado lo que buscas?" in t,
              "convocatorias: antes de la tabla y al final")
    comprobar(all(t.count(f'data-dp-evento="{ev}"') == 1 for ev in ("informe_gratis_conv", "informe_gratis_conv_fin")),
              "convocatorias: cada aviso cuenta sus clics aparte")
    comprobar(t.count(".ig-recuadro{") == 1 + t.count("@media (max-width:560px){.ig-recuadro{"), "convocatorias: estilos una sola vez")
    # 28-12-2026: PDF de ejemplo, enlazado desde los avisos y el formulario
    code, h, pdf = app._route_get_i18n("/static/informe-ejemplo.pdf", {}, gzip_ok=False, query_string="")
    comprobar(code == 200 and dict(h)["Content-Type"] == "application/pdf" and pdf[:5] == b"%PDF-", f"PDF de ejemplo ({code})")
    comprobar('href="/static/informe-ejemplo.pdf"' in t and 'data-dp-evento="informe_gratis_ejemplo"' in t
              and "/static/informe-ejemplo.pdf" in get("/informe-gratis")[2], "enlace al ejemplo en el aviso y en el formulario")
    comprobar("«Otros»" in get("/informe-gratis/revisa")[2] and "«Promociones»" in get("/informe-gratis/revisa")[2],
              "revisa tu correo: también «Otros» y «Promociones»")
    for lang, txt in (("gl", "«Outros»"), ("ca", "«Altres»"), ("eu", "«Bestelakoak»")):
        comprobar(txt in get(f"/{lang}/informe-gratis/revisa")[2], f"{lang}: revisa tu correo traducido")
        t2 = get(f"/{lang}/convocatorias")[2]
        comprobar("¿No has encontrado" not in t2 and "Te enviamos gratis" not in t2 and "Ver un ejemplo" not in t2, f"{lang}: avisos traducidos")
    _c, _h, t = get("/convocatorias")
    comprobar('href="/informe-gratis"' in t and "ig-recuadro" in t, "convocatorias sin filtros: botón sin parámetros")
    if app.SUBVENCIONES_PUBLICAS:
        _c, _h, t = get("/convocatorias?tab=subvenciones")
        comprobar('class="ig-recuadro"' not in t, "subvenciones: sin recuadro (solo licitaciones)")
    # nada fijo ni flotante: no tapa nada en el móvil
    css = app._IG_RECUADRO_CSS
    comprobar("position:fixed" not in css and "position:sticky" not in css and "position:absolute" not in css,
              "el recuadro va en el flujo de la página (no tapa nada)")
    comprobar("@media (max-width:560px)" in css, "en el móvil el botón ocupa el ancho")

    # ── formulario con provincia y sector ──────────────────────────────────────────────────────────────────────
    code, _h, t = get("/informe-gratis?provincia=murcia&sector=limpieza")
    comprobar(code == 200 and '<option value="Murcia" selected>' in t, f"formulario: Murcia elegida ({code})")
    comprobar('<option value="limpieza" selected>' in t, "formulario: limpieza elegida")
    code, _h, t = get("/informe-gratis?provincia=%3Cscript%3E&sector=nada&nombre=Alguien&correo=a%40example.com")
    comprobar(code == 200 and " selected>" not in t, "formulario: lo que no es válido se ignora")
    comprobar("Alguien" not in t and "a@example.com" not in t, "formulario: nombre y correo de la dirección se ignoran")

    # ── ficha de empresa: provincia y sector de sus contratos ──────────────────────────────────────────────────
    real = sqlite3.connect(app.DB_FILE)
    esquemas = [sql for (sql,) in real.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name IN ('municipios', 'contratos_menors_locales')")]
    real.close()
    db_real, app.DB_FILE = app.DB_FILE, os.path.join(os.environ["DATA_DIR"], "solo_inventadas.db")
    con = sqlite3.connect(app.DB_FILE)
    for sql in esquemas:
        con.execute(sql)
    filas = [(f"prueba-B99000315-{i}", "Villaprueba", "burgos", "rpc-girona", "Ayuntamiento de Villaprueba",
              "Limpiezas Inventadas, S.L.", "B99000315", 1000.0 + i, f"2026-0{1 + i % 9}-1{i % 9}", "Servicios",
              f"Servicio de limpieza de edificios municipales {i}", time.time()) for i in range(6)]
    filas += [(f"prueba-B99000326-{i}", "Villaprueba", "burgos", "rpc-girona", "Ayuntamiento de Villaprueba",
               "Cosas Varias Inventadas, S.L.", "B99000326", 500.0 + i, f"2026-0{1 + i % 9}-1{i % 9}", "Servicios",
               f"Cosa número {i}", time.time()) for i in range(3)]
    con.executemany("INSERT INTO contratos_menors_locales (id, municipio, provincia, fuente, organisme, adjudicatari,"
                    " nif, import_num, data_adjudicacio, tipus_contracte, descripcio, ts)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", filas)
    con.commit()
    con.close()
    app._empresas_construir()
    app.DB_FILE = db_real
    # 29-12-2026: en la ficha, las licitaciones abiertas de su provincia bajo el nombre y el informe en un enlace debajo
    def pon_licitaciones(burgos, soria):
        with app._db_lock:
            app._db.execute("DELETE FROM licitaciones")
            app._db.executemany("INSERT INTO licitaciones (id, estado, fin_plazo, provincia, titulo) VALUES (?,?,?,?,?)",
                                [(f"b{i}", "PUB", "2999-01-01 10:00", "burgos", "x") for i in range(burgos)]
                                + [(f"s{i}", "PUB", "2999-01-01 10:00", "soria", "x") for i in range(soria)]
                                + [("vieja", "PUB", "2020-01-01 10:00", "burgos", "x"), ("dup", "DUP", "2999-01-01 10:00", "burgos", "x")])
            app._db.commit()
        app._lic_provincia_memo.update(ts=0.0, n={})
    pon_licitaciones(0, 0)
    code, _h, t = get("/empresa/B99000315")
    comprobar(code == 200 and "lic-ficha" not in t, "sin licitaciones: la ficha sale sin aviso")
    pon_licitaciones(0, 1)
    t = get("/empresa/B99000315")[2]
    comprobar("<b>1 licitación abierta ahora en toda España</b>" in t and 'class="lic-ver" href="/convocatorias"' in t
              and ">Ver la licitación</a>" in t and "Es la provincia" not in t, "sin ninguna en su provincia: las de toda España")
    pon_licitaciones(3, 1)
    code, _h, t = get("/empresa/B99000315")
    comprobar("<b>3 licitaciones abiertas ahora en Burgos</b>" in t and ">Ver las 3 licitaciones</a>" in t
              and 'class="lic-ver" href="/convocatorias?zona=p:burgos" data-dp-evento="ficha_licitaciones"' in t,
              "ficha: las abiertas de su provincia, sin las cerradas ni las repetidas")
    comprobar("3 convocatorias" in get("/convocatorias?zona=p:burgos")[2], "el número es el mismo que el de la lista a la que lleva")
    comprobar(t.count('class="lic-ficha"') == 1 and 'class="ig-recuadro"' not in t and "¿Es tu empresa?" not in t, "ficha: un aviso, sin el antiguo")
    comprobar("position:" not in app._LIC_FICHA_CSS and "f5b700" not in app._LIC_FICHA_CSS and "@media (max-width:560px)" in app._LIC_FICHA_CSS,
              "ficha: nada fijo ni con colores de anuncio")
    for lang, txt in (("gl", "3 licitacións abertas agora en Burgos"), ("ca", "3 licitacions obertes ara a Burgos"),
                      ("eu", "Orain irekitako lizitazioak: 3 (Burgos)")):
        t2 = get(f"/{lang}/empresa/B99000315")[2]
        comprobar(txt in t2 and "¿Las prefieres" not in t2 and "Es la provincia" not in t2 and f'href="/{lang}/convocatorias?zona=p:burgos"' in t2,
                  f"{lang}: aviso traducido")
    comprobar('href="/informe-gratis?nif=B99000315&amp;provincia=burgos&amp;sector=limpieza" rel="nofollow"' in t,
              "ficha: botón con el NIF, la provincia y el sector de sus contratos, sin seguir")
    comprobar("¿Las prefieres en un PDF, con quién gana y cuánto baja la oferta?" in t and ">Pedir el informe gratis</a>" in t, "ficha: el informe, debajo")
    comprobar(t.index("NIF B99000315</p>") < t.index('class="lic-ficha"') < t.index('class="stats-row"'), "ficha: bajo el nombre, antes de las cifras")
    comprobar("empresa-informe-gratis" not in t, "ficha: sin la línea antigua del final")
    _c, _h, t = get("/empresa/B99000326")
    comprobar('href="/informe-gratis?nif=B99000326&amp;provincia=burgos"' in t, "ficha sin sector claro: NIF y provincia")

    # ── NIF en la dirección: solo de sociedad ──────────────────────────────────────────────────────────────────
    for persona in ("0" * 8 + "T", "X" + "0" * 7 + "T", "***0000**", "", "<script>"):
        comprobar("nif" not in app._informe_gratis_url("burgos", "", persona), f"NIF «{persona}»: fuera de la dirección")
        comprobar(app._informe_gratis_empresa_nombre(persona) == "", f"NIF «{persona}»: no se busca")
    _c, _h, t = get("/informe-gratis?nif=B99000315&provincia=burgos&sector=limpieza")
    comprobar('name="empresa" maxlength="120" required autocomplete="organization" value="Limpiezas Inventadas, S.L."' in t
              and '<option value="Burgos" selected>' in t, "formulario: nombre de la empresa y provincia puestos")
    _c, _h, t = get("/informe-gratis?nif=B12345674")
    comprobar('autocomplete="organization" value=""' in t, "formulario: NIF que no tenemos, vacío")

    # ── portada, menú y pie ────────────────────────────────────────────────────────────────────────────────────
    _c, _h, t = get("/")
    cuerpo = t[t.index("<body"):]
    comprobar("Te hacemos GRATIS un informe de tu sector: licitaciones abiertas, quién gana y cuánto se baja la oferta." in cuerpo
              and ">Pide tu informe gratis</a>" in cuerpo, "portada: el texto y el botón encargados")
    comprobar(cuerpo.index('class="ig-portada"') < cuerpo.index('class="hero-panel"'), "portada: antes del titular")
    comprobar(".main:has(> .emp-bloque) > .ig-portada{order:-2;}" in open(app.__file__, encoding="utf-8").read(),
              "portada: lo primero también en el móvil")
    comprobar(cuerpo.count('data-dp-evento="informe_gratis_menu"') == 3, "enlace en el menú, en el ☰ del móvil y en el pie")
    for lang, txt in (("gl", "Pide o teu informe gratuíto"), ("ca", "Demana el teu informe gratuït"),
                      ("eu", "Eskatu zure doako txostena")):
        _c, _h, t = get(f"/{lang}/")
        comprobar(txt in t and f'href="/{lang}/informe-gratis"' in t, f"{lang}: portada traducida")

    # ── clics y robots.txt ─────────────────────────────────────────────────────────────────────────────────────
    comprobar(all(t.count("closest('[data-dp-evento]')") == 1 for t in (get("/")[2], get("/empresa/B99000326")[2],
                                                                       get("/convocatorias")[2])),
              "cada página avisa de los clics, una sola vez")
    comprobar("function dpGesto(" in get("/convocatorias")[2], "cada página avisa del primer gesto")
    for ev in ["gesto"] + [p + k for k, _et in app._INFORME_GRATIS_EVENTOS for p in ("", "visto_", "visto_")]:
        comprobar(app._visitas_evento({"HTTP_USER_AGENT": "Mozilla/5.0 (Windows NT 10.0) Chrome/130.0 Safari/537.36",
                                       "HTTP_X_FORWARDED_FOR": "192.0.2.44"}, ev), f"{ev}: se cuenta")
    _c, _h, panel = app._visitas_pagina({"dias": ["7"]}, autorizado=True)
    panel = panel.decode("utf-8") if isinstance(panel, bytes) else panel
    comprobar("Informe gratis: clics hacia /informe-gratis" in panel
              and all(re.search(re.escape(app.esc(et)) + r"</td><td>1</td><td>1</td><td>2</td><td>50,0</td>", panel) for _k, et in app._INFORME_GRATIS_EVENTOS),
              "panel de visitas: cada llamada con su clic, a cuántos se les ha enseñado y el porcentaje")
    _c, _h, t = get("/robots.txt")
    comprobar(t.count("Disallow: /informe-gratis?nif=\n") == 2 and "Disallow: /ca/informe-gratis?nif=\n" in t
              and "Disallow: /informe-gratis\n" not in t, "robots.txt: cerrado con NIF, abierto a secas")

    app.INFORME_GRATIS_ACTIVO = False
    _c, _h, t = get("/empresa/B99000315")
    comprobar("ig-recuadro" not in t and "informe_gratis_empresa" not in t and 'class="lic-ficha"' in t,
              "apagado: en la ficha, solo las licitaciones")

    print(f"{bien[0]} comprobaciones bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    sys.exit(1 if mal else 0)


if __name__ == "__main__":
    main()
