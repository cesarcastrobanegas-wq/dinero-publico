# encoding: utf-8
"""Comprobación automática de la web después de cada despliegue (29-11-2026, flujo vigilar-despliegue.yml).

Solo usa lo público: /api/diagnostico-arranque (sin clave) y páginas que ve cualquier visitante. Comprueba:
  1. que la web responde 200 (con reintentos: justo tras un reinicio Render da 502 uno o dos minutos);
  2. que «arrancado_utc» es nuevo (posterior al que había antes del despliegue, o de hace menos de N minutos);
  3. que /, /ca/, /gl/ y /eu/ cargan y dicen la MISMA fecha en «Datos actualizados el …»;
  4. que /sitemap.xml carga y que las páginas más pesadas (/rankings, /casos, la ficha de Madrid y una búsqueda de
     empresa) llegan ENTERAS y con su contenido (30-12-2026). En estas cuatro, un 500 se avisa aunque al reintentar
     se arregle: un 502/503 es la web reiniciándose, pero un 500 es un fallo del programa;
  5. que «portadas» aparece en /api/diagnostico-arranque (se pide DESPUÉS de las portadas, que es cuando se llena).
Si todo va bien, no escribe a nadie. Si algo falla, manda UN correo por Resend (si el flujo tiene RESEND_API_KEY y
AVISO_DESPLIEGUE_EMAIL) y termina con código 1, para que el flujo salga en rojo (GitHub también avisa de eso).

Sin dependencias: solo la biblioteca estándar (urllib), para que corra igual en Actions y en el PC.

    python backend/vigilar_despliegue.py --reciente 45          # solo si arrancó hace menos de 45 min (si no, nada)
    python backend/vigilar_despliegue.py --esperar-desde "2026-11-29 17:48:40" --espera-max 60
    python backend/vigilar_despliegue.py --siempre               # comprueba ya, sin mirar cuándo arrancó

PRIVACIDAD: el repositorio y sus registros son públicos. No se imprime ni se envía ninguna clave ni la dirección de
destino; del contenido de las páginas solo se saca la fecha de datos y el código HTTP.
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

BASE = "https://dinero-publico.com"
IDIOMAS = ("", "ca/", "gl/", "eu/")
# (dirección, texto que solo sale si la página se ha montado bien). La prueba prueba_paginas_vigiladas.py pide estas
# mismas direcciones a la web de verdad, con datos inventados: si cambia un título, falla allí y no de madrugada.
PAGINAS = (
    ("/rankings", "Top 10 empresas"),
    ("/casos", "<title>Casos"),
    ("/?muni=Madrid&provincia=madrid", "Contratos públicos de Madrid"),
    ("/?q=ELECNOR+SERVICIOS+Y+PROYECTOS%2C+S.A.U.", "Búsqueda: ELECNOR SERVICIOS Y PROYECTOS"),
)
REMITENTE = "Dinero Público <avisos@dinero-publico.com>"
UA = "DineroPublico-vigilar-despliegue/1.0 (+https://dinero-publico.com)"
_RE_FECHA = re.compile(r'class="portada-actualizado">[^<]*?(\d{2}-\d{2}-\d{4})')
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


_RE_COMPROBAR = re.compile(r'href="(/static/comprobar\.css[^"]*)"')


def pedir(url, timeout=60, comprobado=False, pulsar=None):
    """(código HTTP, texto). Código 0 si no hubo respuesta. Nunca lanza.

    Si la web contesta con «Comprobando…» (freno D de fichas, 1-01-2027), hace lo que un navegador: pide la hoja de
    comprobación y repite una sola vez. Si sale el botón «Ver la ficha» (2-01-2027: GitHub entra desde fuera de España), lo
    pulsa; la web contesta con una redirección a la misma página."""
    req = urllib.request.Request(url, data=pulsar, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code != 429 or comprobado:
            return e.code, ""
        try:
            texto = e.read(20000).decode("utf-8", "replace")
        except Exception:
            texto = ""
        if 'name="ver_ficha"' in texto:
            return pedir(url, timeout, True, b"ver_ficha=1")
        hoja = _RE_COMPROBAR.search(texto)
        if not hoja:
            return e.code, ""
        pedir("/".join(url.split("/", 3)[:3]) + hoja.group(1), timeout, True)
        return pedir(url, timeout, True)
    except Exception:
        return 0, ""


def pedir_con_reintentos(url, pedir_fn=pedir, intentos=6, pausa=30, dormir=time.sleep):
    """Reintenta mientras la web no da 200 (502/503 de un reinicio, o sin respuesta)."""
    codigo, texto = 0, ""
    for i in range(intentos):
        codigo, texto = pedir_fn(url)
        if codigo == 200:
            break
        if i < intentos - 1:
            dormir(pausa)
    return codigo, texto


def comprobar_pagina(url, ruta, marca, pedir_fn=pedir, pausa=30, dormir=time.sleep):
    """Lista de fallos de una página: código, página cortada, sin su contenido, o un 500 aunque luego se arregle."""
    codigos = []

    def anotando(u):
        codigo, texto = pedir_fn(u)
        codigos.append(codigo)
        return codigo, texto
    codigo, texto = pedir_con_reintentos(url, anotando, intentos=3, pausa=pausa, dormir=dormir)
    if codigo != 200:
        return [f"{ruta} responde {codigo or 'sin respuesta'}"]
    fallos = []
    if 500 in codigos:
        fallos.append(f"{ruta} ha dado error 500 {codigos.count(500)} vez/veces antes de cargar")
    if not texto.rstrip().endswith("</html>"):
        fallos.append(f"{ruta} llega cortada o vacía")
    elif marca not in texto:
        fallos.append(f"{ruta} carga, pero sin su contenido")
    return fallos


def leer_arranque(texto):
    """datetime UTC de «arrancado_utc», o None."""
    try:
        valor = json.loads(texto).get("arrancado_utc", "")
        return datetime.strptime(valor, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except (ValueError, TypeError, AttributeError):
        return None


def comprobar(base=BASE, pedir_fn=pedir, dormir=time.sleep, pausa=30, desde=None, reciente_min=None, ahora=None):
    """Lista de fallos (textos cortos, sin datos personales). Vacía = todo bien.
    desde: datetime del arranque ANTERIOR (el nuevo tiene que ser posterior). reciente_min: el arranque tiene que ser
    de hace menos de esos minutos. Si no se da ninguno, no se mira la hora de arranque."""
    fallos = []
    ahora = ahora or datetime.now(timezone.utc)
    codigo, texto = pedir_con_reintentos(base + "/api/diagnostico-arranque", pedir_fn, pausa=pausa, dormir=dormir)
    if codigo != 200:
        return [f"/api/diagnostico-arranque responde {codigo or 'sin respuesta'} (tras varios intentos)"]
    arranque = leer_arranque(texto)
    if arranque is None:
        fallos.append("/api/diagnostico-arranque no trae «arrancado_utc» legible")
    elif desde is not None and arranque <= desde:
        fallos.append(f"«arrancado_utc» no ha cambiado ({arranque:%Y-%m-%d %H:%M:%S}): la web no se ha reiniciado")
    elif reciente_min is not None and (ahora - arranque).total_seconds() > reciente_min * 60:
        fallos.append(f"«arrancado_utc» es de hace más de {reciente_min} min ({arranque:%Y-%m-%d %H:%M:%S})")

    fechas = {}
    for lang in IDIOMAS:
        ruta = "/" + lang
        codigo, texto = pedir_con_reintentos(base + ruta, pedir_fn, intentos=3, pausa=pausa, dormir=dormir)
        if codigo != 200:
            fallos.append(f"{ruta} responde {codigo or 'sin respuesta'}")
            continue
        m = _RE_FECHA.search(texto)
        if not m:
            fallos.append(f"{ruta} no dice la fecha de datos («Datos actualizados el …»)")
        else:
            fechas[ruta] = m.group(1)
    if len(set(fechas.values())) > 1:
        fallos.append("las portadas no dicen la misma fecha de datos: "
                      + ", ".join(f"{r} {f}" for r, f in fechas.items()))

    codigo, texto = pedir_con_reintentos(base + "/sitemap.xml", pedir_fn, intentos=3, pausa=pausa, dormir=dormir)
    if codigo != 200 or not texto.strip():
        fallos.append(f"/sitemap.xml responde {codigo or 'sin respuesta'}" + (" (vacía)" if codigo == 200 else ""))
    for ruta, marca in PAGINAS:
        fallos += comprobar_pagina(base + ruta, ruta, marca, pedir_fn, pausa=pausa, dormir=dormir)

    codigo, texto = pedir_con_reintentos(base + "/api/diagnostico-arranque", pedir_fn, intentos=3, pausa=pausa,
                                         dormir=dormir)
    try:
        portadas = json.loads(texto).get("portadas") if codigo == 200 else None
    except ValueError:
        portadas = None
    if not isinstance(portadas, dict):
        fallos.append("«portadas» no aparece en /api/diagnostico-arranque")
    elif "error" in portadas:
        fallos.append(f"«portadas» da error en /api/diagnostico-arranque ({portadas.get('error')})")
    return fallos


def esperar_reinicio(desde, base=BASE, pedir_fn=pedir, espera_max_min=60, pausa=120, dormir=time.sleep,
                     reloj=time.time):
    """Espera a que «arrancado_utc» sea posterior a `desde`. True si ha pasado; False si no en espera_max_min."""
    fin = reloj() + espera_max_min * 60
    while True:
        codigo, texto = pedir_fn(base + "/api/diagnostico-arranque")
        arranque = leer_arranque(texto) if codigo == 200 else None
        if arranque is not None and arranque > desde:
            print(f"La web se ha reiniciado: arrancado_utc {arranque:%Y-%m-%d %H:%M:%S}.", flush=True)
            return True
        if reloj() >= fin:
            return False
        print(f"  todavía no ({codigo}); vuelvo a mirar en {pausa // 60} min", flush=True)
        dormir(pausa)


def enviar_aviso(fallos, motivo, api_key, destino, urlopen=urllib.request.urlopen):
    """Un correo por Resend con la lista de fallos. Devuelve el código HTTP (o 0). Nunca imprime clave ni destino."""
    cuerpo = (f"Comprobación automática de dinero-publico.com tras {motivo}.\n\n"
              f"Ha fallado lo siguiente:\n\n" + "\n".join(f"- {f}" for f in fallos)
              + "\n\nLo ha visto el flujo «Comprobación después de cada despliegue» de GitHub Actions; en su registro "
                "está el detalle. Este correo solo sale cuando algo falla.\n")
    datos = json.dumps({"from": REMITENTE, "to": [destino],
                        "subject": f"Web: {len(fallos)} fallo(s) tras {motivo}"[:150], "text": cuerpo}).encode()
    req = urllib.request.Request("https://api.resend.com/emails", data=datos, method="POST",
                                 headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
                                          "User-Agent": UA})
    try:
        with urlopen(req, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--esperar-desde", help="arrancado_utc de ANTES del despliegue: espera a que cambie y comprueba")
    g.add_argument("--reciente", type=int, help="solo si la web arrancó hace menos de estos minutos")
    g.add_argument("--siempre", action="store_true", help="comprobar ya, sin mirar cuándo arrancó")
    ap.add_argument("--espera-max", type=int, default=60, help="minutos de espera al reinicio (con --esperar-desde)")
    ap.add_argument("--motivo", default="un despliegue", help="texto para el asunto del correo")
    ap.add_argument("--base", default=BASE)
    a = ap.parse_args(argv)

    desde, reciente = None, None
    if a.esperar_desde:
        try:
            desde = datetime.strptime(a.esperar_desde, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        except ValueError:
            sys.exit("--esperar-desde tiene que ser AAAA-MM-DD HH:MM:SS (como arrancado_utc)")
        if not esperar_reinicio(desde, a.base, espera_max_min=a.espera_max):
            fallos = [f"la web no se ha reiniciado en {a.espera_max} min tras {a.motivo} "
                      f"(arrancado_utc sigue en {desde:%Y-%m-%d %H:%M:%S})"]
            return avisar(fallos, a.motivo)
    elif a.reciente is not None:
        codigo, texto = pedir_con_reintentos(a.base + "/api/diagnostico-arranque")
        arranque = leer_arranque(texto) if codigo == 200 else None
        if arranque is not None and (datetime.now(timezone.utc) - arranque).total_seconds() > a.reciente * 60:
            print(f"La web arrancó el {arranque:%Y-%m-%d %H:%M:%S} UTC, hace más de {a.reciente} min: "
                  "no hay despliegue nuevo que comprobar.")
            return 0
        reciente = a.reciente
    fallos = comprobar(a.base, desde=desde, reciente_min=reciente)
    if not fallos:
        print("Todo bien: web 200, portadas con la misma fecha de datos, /sitemap.xml, /rankings, /casos, la ficha de "
              "Madrid, una búsqueda de empresa y «portadas». "
              "No se envía ningún correo.")
        return 0
    return avisar(fallos, a.motivo)


def avisar(fallos, motivo):
    print("FALLOS:")
    for f in fallos:
        print(" -", f)
    api_key = os.environ.get("RESEND_API_KEY", "").strip()
    destino = os.environ.get("AVISO_DESPLIEGUE_EMAIL", "").strip()
    if api_key and destino:
        codigo = enviar_aviso(fallos, motivo, api_key, destino)
        print(f"Correo de aviso: {'enviado' if 200 <= codigo < 300 else f'NO enviado (HTTP {codigo})'}")
    else:
        print("Correo de aviso: NO enviado (faltan los secretos RESEND_API_KEY y AVISO_DESPLIEGUE_EMAIL en GitHub). "
              "El flujo sale en rojo y GitHub avisa por su cuenta.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
