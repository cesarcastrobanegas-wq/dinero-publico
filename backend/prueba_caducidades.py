# encoding: utf-8
"""Prueba SIN RED de las caducidades (29-11-2026, bloque 5): el lector del fichero privado (y su freno a los valores
de secretos), la sincronización, los avisos 30 y 7 días antes, POST /admin/caducidades con la web montada en una
carpeta temporal y subir_caducidades.py --comprobar. Los «secretos» de la prueba se montan al vuelo: en el repositorio
no hay nada con forma de token.

    python backend/prueba_caducidades.py          (proceso pesado: importa la web; de uno en uno)
    python backend/prueba_caducidades.py --solo-modulo
"""
import io
import json
import os
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
from contextlib import redirect_stdout

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
import plazos_privados as PLZ  # noqa: E402

mal, bien = [], [0]


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


BUENO = """# comentario
2027-01-10 | Token COPIAS_TOKEN (GitHub, repositorio de copias) | renovar en GitHub
2027-03-15 | Dominio dinero-publico.com (DonDominio)

2026-12-20 | clave-de-resend-del-panel-de-avisos-por-correo | sin valor, solo el nombre
"""
FALSO_GH = "gh" + "p_" + "a1B2" * 9
FALSO_HEX = "9f" * 20 + "c3" * 6
FALSO_RE = "r" + "e_" + "Zx9" * 6


def modulo():
    items, errores = PLZ.leer_caducidades(BUENO)
    comprobar(errores == [] and len(items) == 3, f"fichero bueno: {items} {errores}")
    comprobar(items[0][0] == "cad-token-copias-token-github-repositorio-de-copias" and items[0][2] == "2027-01-10",
              f"clave y fecha: {items[0]}")
    comprobar(not PLZ.parece_secreto("clave-de-resend-del-panel-de-avisos-por-correo"),
              "un nombre largo con guiones no es un secreto")
    for falso in (FALSO_GH, FALSO_HEX, FALSO_RE):
        it, er = PLZ.leer_caducidades(f"2027-01-10 | Token | {falso}")
        comprobar(it == [] and er and "secreto" in er[0] and falso not in er[0], f"valor de secreto frenado: {er}")
    _, er = PLZ.leer_caducidades("10-01-2027 | Token\n2027-01-10\n2027-01-10 | A\n2027-02-10 | A")
    comprobar(len(er) == 3 and all(e.startswith("línea ") for e in er), f"líneas mal y repetidas: {er}")
    alm = PLZ.Almacen(os.path.join(temporal_pruebas.mkdtemp(prefix="cad_"), "plazos.db"))
    manual = alm.nuevo("caducidad", "Apuntada a mano", "2026-11-29", "2027-06-01")
    c = alm.sincronizar("caducidad", [(k, n, f, nota) for k, n, f, nota in items], "2026-11-29")
    comprobar(c == {"nuevos": 3, "cambiados": 0, "borrados": 0, "iguales": 0}, f"primera subida: {c}")
    c = alm.sincronizar("caducidad", [(k, n, f, nota) for k, n, f, nota in items], "2026-11-29")
    comprobar(c["iguales"] == 3 and c["nuevos"] == c["cambiados"] == c["borrados"] == 0, f"misma subida: {c}")
    p = alm.pendientes_de_aviso("2026-12-10")
    comprobar([(x["titulo"][:4], d) for x, d in p] == [("clav", 30)], f"30 días antes: {p}")
    alm.marcar_avisados(p, "2026-12-10")
    p = alm.pendientes_de_aviso("2026-12-13")
    vistos = sorted((x["titulo"][:5], d) for x, d in p)
    comprobar(vistos == [("Token", 30), ("clave", 7)], f"13-12: 7 días de la clave y 30 del token: {vistos}")
    asunto, cuerpo = PLZ.texto_aviso(p, "2026-12-13")
    comprobar("Caducidad" in cuerpo and "Token COPIAS_TOKEN" in cuerpo and "dentro de 28 días" in cuerpo
              and asunto == "Plazos: 2 avisos", f"texto del aviso: {asunto} {cuerpo[:200]}")
    alm.marcar_avisados(p, "2026-12-13")
    comprobar(alm.pendientes_de_aviso("2026-12-19") == [], "sin más avisos hasta otra fecha")
    p = alm.pendientes_de_aviso("2026-12-20")
    comprobar([(x["titulo"][:5], d) for x, d in p] == [("clave", 0)], f"el día que caduca, tercer aviso: {p}")
    comprobar("vence HOY" in PLZ.texto_aviso(p, "2026-12-20")[1], "texto: vence hoy")
    alm.marcar_avisados(p, "2026-12-20")
    # subir el fichero con una fecha ya muy cerca: los avisos que tocan a la vez salen en UNA línea
    otro = PLZ.Almacen(os.path.join(temporal_pruebas.mkdtemp(prefix="cad2_"), "plazos.db"))
    otro.sincronizar("caducidad", [("cad-x", "Token X", "2026-12-03", "")], "2026-12-01")
    p = otro.pendientes_de_aviso("2026-12-01")
    asunto, cuerpo = PLZ.texto_aviso(p, "2026-12-01")
    comprobar(len(p) == 2 and cuerpo.count("Token X") == 1 and asunto == "Plazos: 1 aviso",
              f"30 y 7 a la vez: una sola línea ({len(p)} avisos, {cuerpo.count('Token X')} líneas, {asunto})")
    comprobar(PLZ.leer_caducidades("﻿# comentario\n2027-01-10 | Token | nota")[1] == [], "fichero con BOM")
    # renovar la clave (fecha nueva) y quitar el dominio del fichero
    token, _dominio, clave = items
    renovada = (clave[0], clave[1], "2027-12-20", clave[3])
    c = alm.sincronizar("caducidad", [token, renovada], "2026-12-14")
    comprobar(c == {"nuevos": 0, "cambiados": 1, "borrados": 1, "iguales": 1}, f"renovada una y quitada otra: {c}")
    p = [(x, d) for x, d in alm.pendientes_de_aviso("2027-11-20") if x["clave"] == clave[0]]
    comprobar([(x["clave"], d) for x, d in p] == [(clave[0], 30)],
              f"la renovada se vuelve a avisar con su fecha nueva: {[(x['clave'], d) for x, d in p]}")
    comprobar(any(x["id"] == manual for x in alm.lista(tipo="caducidad")), "la apuntada a mano no se borra")


def script():
    import subir_caducidades as SC
    d = temporal_pruebas.mkdtemp(prefix="cad_pc_")
    f = os.path.join(d, "caducidades.txt")
    salida = io.StringIO()
    with redirect_stdout(salida):
        r = SC.main(["--fichero", f, "--comprobar"])
    comprobar(r == 2 and os.path.exists(f) and "plantilla" in salida.getvalue(), "crea la plantilla si no existe")
    plantilla = open(f, encoding="utf-8").read()
    comprobar(PLZ.leer_caducidades(plantilla) == ([("cad-token-copias-token-github-repositorio-de-copias",
                                                    "Token COPIAS_TOKEN (GitHub, repositorio de copias)", "2027-01-10",
                                                    "renovar en GitHub > Settings > Developer settings")], []),
              "la plantilla trae COPIAS_TOKEN 10-01-2027 y el dominio comentado")
    salida = io.StringIO()
    with redirect_stdout(salida):
        r = SC.main(["--fichero", f, "--comprobar"])
    comprobar(r == 0 and "10-01-2027" in salida.getvalue() and "no se sube nada" in salida.getvalue(),
              f"--comprobar: {salida.getvalue()}")
    with open(f, "a", encoding="utf-8") as fh:
        fh.write(f"2027-05-01 | Otro token | {FALSO_GH}\n")
    salida = io.StringIO()
    with redirect_stdout(salida):
        r = SC.main(["--fichero", f, "--token", "x"])
    comprobar(r == 1 and "secreto" in salida.getvalue() and FALSO_GH not in salida.getvalue(),
              "con un valor de secreto no sube nada ni lo enseña")


def web():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="cad_web_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", ADMIN_TOKEN="clave-de-prueba-" + "0" * 40)
    os.environ.pop("EXCLUSION_CLAVE", None)
    import app
    tok = os.environ["ADMIN_TOKEN"]
    code, _h, _b = app._route_post("/admin/caducidades", {"texto": [BUENO]})
    comprobar(code == 403, f"sin clave: 403 ({code})")
    code, _h, body = app._route_post("/admin/caducidades", {"token": [tok], "texto": [BUENO + f"2027-01-01 | X | "
                                                                                              f"{FALSO_HEX}\n"]})
    r = json.loads(body)
    comprobar(code == 400 and r["cambiado"] is False and FALSO_HEX not in body.decode(), f"con secreto: 400 {r}")
    comprobar(app._plazos_almacen().lista(tipo="caducidad") == [], "y no ha cambiado nada")
    code, _h, body = app._route_post("/admin/caducidades", {"token": [tok], "texto": [BUENO]})
    r = json.loads(body)
    comprobar(code == 200 and r == {"nuevos": 3, "cambiados": 0, "borrados": 0, "iguales": 0, "cambiado": True,
                                    "lineas": 3}, f"subida buena: {r}")
    comprobar(len(app._plazos_almacen().lista(tipo="caducidad")) == 3, "tres caducidades abiertas")
    cookie = app._revision_cookie_nueva()
    pagina = app._revision_wsgi("GET", "/admin/revision/plazos", {}, {"HTTP_COOKIE": f"dp_rev={cookie}",
                                                                       "wsgi.url_scheme": "https"})[2].decode("utf-8")
    code, _h, body = app._route_post("/admin/caducidades", {"token": [tok], "texto": ["# todo comentado\n"]})
    comprobar(code == 400 and len(app._plazos_almacen().lista(tipo="caducidad")) == 3,
              "un fichero sin líneas no borra nada sin --vaciar")
    code, _h, body = app._route_post("/admin/caducidades", {"token": [tok], "texto": ["# todo comentado\n"],
                                                            "vaciar": ["si"]})
    comprobar(code == 200 and json.loads(body)["borrados"] == 3 and app._plazos_almacen().lista(tipo="caducidad") == [],
              "con --vaciar se quitan todas")
    app._route_post("/admin/caducidades", {"token": [tok], "texto": [BUENO]})
    comprobar("Token COPIAS_TOKEN" in pagina and "Renovada" in pagina and "caducidades.txt" in pagina,
              "el panel enseña las caducidades")


modulo()
script()
if "--solo-modulo" not in sys.argv:
    web()
print(f"{bien[0]} bien, {len(mal)} mal")
for m in mal:
    print("  MAL:", m)
print("TODO BIEN" if not mal else "HAY FALLOS")
sys.exit(1 if mal else 0)
