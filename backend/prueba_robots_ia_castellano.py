# encoding: utf-8
"""robots.txt, 18-12-2026: los buscadores de IA (OAI-SearchBot, Claude-SearchBot, PerplexityBot, Amzn-SearchBot...)
solo pueden rastrear la versión en castellano; Googlebot y bingbot quedan igual; los de entrenamiento (GPTBot,
ClaudeBot, CCBot, Google-Extended...) siguen fuera del todo; /privado/ (#142), /admin/ y los bloqueos de siempre siguen
para todos.

El robots.txt se lee de dos maneras: como Google (gana la regla más larga; «*» y «$») y como los robots que aplican la
primera regla que casa. Las dos tienen que dar lo mismo.

    python backend/prueba_robots_ia_castellano.py   (proceso pesado: importa la web; de uno en uno)
"""
import io
import os
import re
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
import threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)


def grupos(robots):
    """[(set de user-agents en minúsculas, [(allow?, patrón)])] en el orden del fichero."""
    out, agentes, reglas, en_reglas = [], set(), [], False
    for linea in robots.splitlines():
        linea = linea.split("#", 1)[0].strip()
        if not linea or ":" not in linea:
            continue
        k, v = (x.strip() for x in linea.split(":", 1))
        k = k.lower()
        if k == "user-agent":
            if en_reglas:
                out.append((agentes, reglas))
                agentes, reglas, en_reglas = set(), [], False
            agentes.add(v.lower())
        elif k in ("allow", "disallow"):
            en_reglas = True
            if v:
                reglas.append((k == "allow", v))
    if agentes:
        out.append((agentes, reglas))
    return out


def reglas_de(gs, agente):
    agente = agente.lower()
    for ags, reglas in gs:
        if agente in ags:
            return reglas
    for ags, reglas in gs:
        if "*" in ags:
            return reglas
    return []


def casa(patron, ruta):
    rx = re.escape(patron).replace(r"\*", ".*")
    if rx.endswith(r"\$"):
        rx = rx[:-2] + "$"
    return re.match(rx, ruta) is not None


def permitido_google(reglas, ruta):
    mejor = None
    for allow, pat in reglas:
        if casa(pat, ruta):
            clave = (len(pat), allow)        # la más larga; empate, Allow
            if mejor is None or clave > mejor[0]:
                mejor = (clave, allow)
    return True if mejor is None else mejor[1]


def permitido_primera(reglas, ruta):
    for allow, pat in reglas:
        if casa(pat, ruta):
            return allow
    return True


def main():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="robots_ia_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9")
    import app
    for hilo in threading.enumerate():
        if hilo.name == "carga-place-menores":
            hilo.join(timeout=1800)
    env = {"REQUEST_METHOD": "GET", "PATH_INFO": "/robots.txt", "QUERY_STRING": "", "wsgi.input": io.BytesIO(b""),
           "HTTP_USER_AGENT": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36",
           "HTTP_X_FORWARDED_FOR": "192.0.2.1"}
    robots = b"".join(app.app(env, lambda s, h, e=None: None)).decode("utf-8")
    gs = grupos(robots)
    mal = []

    def debe(agente, ruta, esperado):
        reglas = reglas_de(gs, agente)
        g, p = permitido_google(reglas, ruta), permitido_primera(reglas, ruta)
        if g != esperado or p != esperado:
            mal.append(f"{agente} {ruta}: Google={g}, primera regla={p}, esperaba {esperado}")

    castellano = ["/", "/?muni=Xativa&provincia=valencia", "/empresa/A82018474", "/casos", "/casos/o-pino-x",
                  "/convocatorias", "/rankings", "/entidad?id=1", "/sueldos-concejales", "/europa", "/eurovision"]
    otros = [f"/{l}{r}" for l in ("gl", "ca", "eu") for r in ("", "/", "/?muni=Xativa&provincia=valencia",
                                                             "/empresa/A82018474", "/casos", "/rankings")]
    siempre_fuera = ["/admin/revision", "/privado/administrador?m=x", "/gl/privado/administrador", "/ca/privado/x",
                     "/?muni=Xativa&provincia=valencia&pag=3", "/rankings?pag_alc=2", "/convocatorias?muni=x",
                     "/gl/rankings?provincia=x"]
    for bot in app._ROBOTS_IA_SOLO_CASTELLANO:
        for r in castellano:
            debe(bot, r, True)
        for r in otros + siempre_fuera:
            debe(bot, r, False)
    for bot in ("Googlebot", "bingbot", "Applebot", "DuckDuckBot", "YandexBot"):
        for r in castellano + otros:
            debe(bot, r, True)
        for r in siempre_fuera:
            debe(bot, r, False)
    for bot in ("GPTBot", "ClaudeBot", "CCBot", "Google-Extended", "Applebot-Extended", "meta-externalagent",
                "anthropic-ai", "Bytespider"):
        for r in castellano + otros:
            debe(bot, r, False)
    # los de entrenamiento siguen en el primer grupo, el de «Disallow: /» (como espera prueba_cupo_bots)
    primero = robots.split("\n\n")[0]
    for bot in ("GPTBot", "ClaudeBot", "CCBot", "Google-Extended"):
        if f"User-agent: {bot}\n" not in primero:
            mal.append(f"{bot} no está en el grupo «Disallow: /»")
    for bot in app._ROBOTS_IA_SOLO_CASTELLANO + ("Googlebot", "bingbot"):
        if bot in primero:
            mal.append(f"{bot} está en el grupo «Disallow: /»")
    for b in ("ChatGPT-User", "Claude-User", "Perplexity-User"):
        if b in robots:
            mal.append(f"{b} (lee una página a petición de una persona) aparece en robots.txt")
    if robots.count("Sitemap: ") != 3:
        mal.append("han cambiado las líneas Sitemap")

    if mal:
        print(f"FALLOS: {len(mal)}")
        for m in mal[:40]:
            print("  - " + m)
        return 1
    print("TODO BIEN: buscadores de IA solo en castellano; Google y Bing igual; entrenamiento fuera; /privado/ y "
          "/admin/ cerrados para todos")
    return 0


if __name__ == "__main__":
    r = main()
    sys.stdout.flush()
    os._exit(r)
