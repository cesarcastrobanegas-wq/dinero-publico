# encoding: utf-8
"""Prueba SIN RED de Licito y /preguntas-frecuentes (21-12-2026):
- static/licito.js (con node): al menos 3 frases distintas por respuesta llegan a la suya, y lo que no está en el
  archivo da «no lo sé» (licito_frases_prueba.py);
- el chat no envía ni guarda nada: el único fetch es el de /licito.json, sin cookies ni almacenamiento;
- las respuestas son las del archivo, sin notas internas;
- la web: burbuja en las páginas públicas, /licito.json, /preguntas-frecuentes (con FAQPage), línea en el Aviso legal,
  mapa del sitio, y nada de esto con LICITO_ACTIVO=0.

    python backend/prueba_licito.py      (proceso pesado: importa la web; de uno en uno)
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
mal, bien = [], [0]


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


def main():
    import licito
    import licito_frases_prueba as F
    d = licito.datos()
    js_ruta = os.path.join(BASE_DIR, "static", "licito.js")
    js = open(js_ruta, encoding="utf-8").read()

    # ── las respuestas ─────────────────────────────────────────────────────────────────────────────────────────
    ids = [p["id"] for p in d["preguntas"]]
    comprobar(len(ids) == 40 and len(set(ids)) == 40, f"40 respuestas ({len(ids)})")
    todo = json.dumps(d, ensure_ascii=False)
    for nota in ("[REVISAR", "[Code", "Licito NO", "PR #154"):
        comprobar(nota not in todo, f"sin la nota interna «{nota}»")
    for p in d["preguntas"]:
        comprobar(p["texto"] and all(len(x) > 3 for x in p["texto"]), f"{p['id']}: tiene texto")
        comprobar(all(s in ids for s in p["sigue"]), f"{p['id']}: los SIGUE existen")
        comprobar(len(F.FRASES.get(p["id"], [])) >= 3, f"{p['id']}: al menos 3 frases de prueba")
    comprobar(any("guarda ni envía a nadie lo que escribes" in x for x in
                  next(p for p in d["preguntas"] if p["id"] == "P-41")["texto"]), "P-41 tal cual")
    comprobar("datos de un municipio" not in " ".join(next(p for p in d["preguntas"] if p["id"] == "P-21")["texto"])
              and "la empresa que más gana en ese organismo y su baja mediana" in
              " ".join(next(p for p in d["preguntas"] if p["id"] == "P-21")["texto"]),
              "P-21 con la frase del #154 (fusionado el 22-12)")

    # plazos decididos por César (26-12-2026) y salida a contacto cuando no sabe
    comprobar("en 2 o 3 días laborables" in " ".join(next(p for p in d["preguntas"] if p["id"] == "P-22")["texto"]),
              "P-22: informe en 2 o 3 días laborables")
    comprobar("en un máximo de 72 horas" in " ".join(d["persona"]), "correos: máximo 72 horas")
    comprobar("contacto@dinero-publico.com" in d["no_lo_se"] and "enlazar(D.no_lo_se)" in js, "si no sabe, manda a contacto")

    # ── el chat no envía ni guarda nada ────────────────────────────────────────────────────────────────────────
    comprobar(js.count("fetch(") == 1 and 'fetch("/licito.json"' in js, "un solo fetch, el de las respuestas")
    for prohibido in ("localStorage", "sessionStorage", "document.cookie", "XMLHttpRequest", "sendBeacon", "gtag(",
                      "dataLayer", "WebSocket", "indexedDB"):
        comprobar(prohibido not in js, f"el chat no usa {prohibido}")
    comprobar("anthropic" not in js.lower() and "openai" not in js.lower() and "api." not in js, "sin API de IA")

    # ── elegir la respuesta (node) ─────────────────────────────────────────────────────────────────────────────
    if not shutil.which("node"):
        mal.append("no está node: no se pueden probar las frases")
    else:
        casos = [(k, f) for k, fs in F.FRASES.items() for f in fs] + [("NO_LO_SE", f) for f in F.NO_LO_SE]
        prog = ("require(process.argv[1]);const D=JSON.parse(require('fs').readFileSync(0,'utf8'));"
                "const C=D.__casos;delete D.__casos;console.log(JSON.stringify(C.map(f=>LicitoElegir.elegir(D,f))))")
        entrada = dict(d, __casos=[f for _k, f in casos])
        out = subprocess.run(["node", "-e", prog, js_ruta], input=json.dumps(entrada), capture_output=True,
                             text=True, encoding="utf-8")
        res = json.loads(out.stdout) if out.returncode == 0 else []
        comprobar(len(res) == len(casos), f"node contesta ({out.stderr[:200]})")
        tipos = {"persona": "PERSONA", "datos_personales": "DATOS_PERSONALES", "no_lo_se": "NO_LO_SE"}
        for (k, f), r in zip(casos, res):
            got = r.get("id") or tipos.get(r["tipo"], r["tipo"])
            comprobar(got == k, f"«{f}» -> {r} (esperado {k})")
        print(f"  frases probadas: {len(casos)}")

    # ── la web ─────────────────────────────────────────────────────────────────────────────────────────────────
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="licito_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", DINERO_HILOS_EN_POST_FORK="1", I18N_PUBLICADOS="gl,ca,eu")
    os.environ.pop("LICITO_ACTIVO", None)
    import app

    def get(ruta):
        ruta_sin_q, _, query = ruta.partition("?")
        code, h, body = app._route_get_i18n(ruta_sin_q, app.parse_qs(query), gzip_ok=False, query_string=query)
        return code, dict(h), body.decode("utf-8") if isinstance(body, bytes) else body

    comprobar(app.LICITO_ACTIVO, "encendido por defecto")
    code, h, t = get("/licito.json")
    comprobar(code == 200 and "json" in h.get("Content-Type", "") and json.loads(t)["preguntas"], f"/licito.json ({code})")
    code, h, t = get("/static/licito.js")
    comprobar(code == 200 and "javascript" in h.get("Content-Type", "") and "LicitoElegir" in t, f"/static/licito.js ({code})")
    for ruta in ("/", "/convocatorias", "/aviso-legal", "/quien-soy", "/casos", "/preguntas-frecuentes"):
        code, _h, t = get(ruta)
        comprobar(code == 200 and 'id="licito-boton"' in t and "/static/licito.js?v=" in t, f"{ruta}: burbuja ({code})")
    # 2-01-2027: la píldora «Firma la petición» va a la izquierda de la burbuja, con hueco, en escritorio y en móvil
    css = app._LICITO_CSS
    for que, ancho_b, trozo in (("escritorio", r"#licito-boton\{position:fixed;right:(\d+)px;bottom:calc\((\d+)px.*?width:(\d+)px", css),
                                ("móvil", r"#licito-boton\{right:(\d+)px;bottom:calc\((\d+)px.*?width:(\d+)px", css)):
        b = re.search(ancho_b, trozo, re.S)
        p = re.findall(r"\.peticion-flotante\{(?:box-sizing:border-box;height:36px;)?right:(\d+)px;bottom:calc\((\d+)px", css)[que == "móvil"]
        derecha, abajo, lado = map(int, b.groups())
        comprobar(int(p[0]) - (derecha + lado) >= 10, f"{que}: la píldora pisa la burbuja ({p} {b.groups()})")
        comprobar(abs(int(p[1]) + 18 - (abajo + lado / 2)) <= 1, f"{que}: la píldora no va centrada con la burbuja")
    comprobar(css.count("env(safe-area-inset-bottom,0px)") >= 8, "modo app: falta el margen de abajo del teléfono")
    code, _h, t = get("/aviso-legal")
    comprobar('id="licito"' in t and "Licito funciona en tu navegador: no guarda ni envía a nadie lo que escribes." in t,
              "aviso legal: la línea de Licito")
    code, h, t = get("/preguntas-frecuentes")
    n_faq = t.count('class="faq-item"')
    comprobar(code == 200 and n_faq == 40, f"/preguntas-frecuentes: las 40 ({n_faq})")
    comprobar('"@type": "FAQPage"' in t and t.count('"@type": "Question"') == 40, "datos estructurados FAQPage")
    comprobar('<a href="/quien-soy#colabora">/quien-soy#colabora</a>' in t, "enlaces dentro de las respuestas")
    comprobar('<meta name="robots" content="index, follow">' in t, "indexable en castellano")
    code, _h, t = get("/gl/preguntas-frecuentes")
    comprobar(code == 200 and 'content="noindex' in t, f"/gl/: solo en castellano, con noindex ({code})")
    _c, _h, mapa = get("/sitemap.xml")
    comprobar(f"{app.SITE_URL}/preguntas-frecuentes</loc>" in mapa, "en el mapa del sitio")
    _c, _h, t = get("/")
    comprobar('href="/preguntas-frecuentes"' in t, "enlace en el pie")
    comprobar(not app._ruta_con_cupo_hora("/licito.json"), "/licito.json fuera del cupo por hora (como /sw.js)")

    app.LICITO_ACTIVO = False
    code, _h, t = get("/metodologia")          # una que no se ha pedido antes (la portada queda en la caché de páginas)
    comprobar("licito-boton" not in t and "right:84px" not in t and 'href="/preguntas-frecuentes"' not in t, "apagado: sin burbuja ni enlace")
    code, _h, _t = get("/preguntas-frecuentes")
    comprobar(code == 404, f"apagado: /preguntas-frecuentes 404 ({code})")
    code, _h, t = get("/aviso-legal")
    comprobar('id="licito"' not in t, "apagado: aviso legal como antes")

    print(f"{bien[0]} comprobaciones bien, {len(mal)} mal")
    for m in mal[:40]:
        print("  MAL:", m)
    sys.exit(1 if mal else 0)


if __name__ == "__main__":
    main()
