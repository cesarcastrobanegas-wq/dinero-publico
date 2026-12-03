# encoding: utf-8
"""
Limitación del tratamiento (art. 18 RGPD) de ADMINISTRADORES del BORME: el nombre de una persona deja de verse en la web
pública (todas las páginas, respuestas JSON e idiomas) sin borrarlo de los datos. Mismo principio que
cargos_suprimidos.py (exclusión de Valdeprados): el fichero limitaciones_rgpd.json NO guarda nombres, fechas ni
referencias; cada entrada es una huella HMAC-SHA256 del nombre normalizado con la clave secreta EXCLUSION_CLAVE (en
Render y en el PC; nunca en el repositorio). Las referencias de cada caso se guardan fuera del repositorio.

Cómo se aplica (app.py):
  1. Al cargar el fichero de administradores del BORME, se buscan los nombres cuya huella está en la lista (solo en
     memoria) y se arma una expresión que los encuentra en cualquier orden de palabras, con o sin tildes, en
     mayúsculas o minúsculas y también escritos como \\u00e1 en JSON.
  2. El filtro de salida (el mismo que tapa DNI/NIE) cambia ese nombre por «Nombre no mostrado» en cualquier respuesta,
     venga de donde venga (fichas de municipio, ficha de empresa, buscador, Índice, API, páginas en caché...).
  3. La celda del administrador no enlaza al anuncio del BORME de esa persona.
La sociedad y sus contratos siguen visibles. Sin EXCLUSION_CLAVE no se puede aplicar (se avisa en el registro).

Uso (con EXCLUSION_CLAVE puesta; el nombre se pide por teclado y no queda en el historial):
  python backend/limitaciones_rgpd.py anadir        añade la huella del nombre que se escriba
  python backend/limitaciones_rgpd.py quitar        quita la huella (al levantarse la limitación)
"""
import hashlib
import hmac
import itertools
import json
import os
import re
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
import cargos_suprimidos as _cs   # noqa: E402  (misma normalización y misma clave)

FICHERO = os.path.join(BASE_DIR, "limitaciones_rgpd.json")
AMBITO = "administrador_borme"
REEMPLAZO = {"es": "Nombre no mostrado", "ca": "Nom no mostrat", "gl": "Nome non mostrado", "eu": "Izena ez da erakusten"}


def huella(nombre, clave=None):
    """HMAC-SHA256 (hex) del nombre normalizado. Lanza cargos_suprimidos.SinClave si no hay clave."""
    clave = clave or _cs._clave()
    if not clave:
        raise _cs.SinClave(f"falta la variable de entorno {_cs.CLAVE_ENV}")
    # palabras ordenadas: la misma huella para «Apellido Apellido, Nombre» y «Nombre Apellido Apellido»
    palabras = " ".join(sorted(_cs._norm(nombre).replace(",", " ").split()))
    return hmac.new(clave, ("dp-limitacion-v1|" + AMBITO + "|" + palabras).encode("utf-8"), hashlib.sha256).hexdigest()


def cargar(ruta=None):
    """Conjunto de huellas. Fichero ausente o ilegible = ninguna (no rompe el arranque; se avisa si está roto).
    LIMITACIONES_RGPD_FILE (variable de entorno) cambia el fichero: solo para las pruebas."""
    ruta = ruta or os.environ.get("LIMITACIONES_RGPD_FILE") or FICHERO
    try:
        with open(ruta, encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        return frozenset()
    except (OSError, ValueError) as e:
        print(f"[limitacion] ERROR: no se pudo leer {ruta} ({type(e).__name__}: {e})", file=sys.stderr, flush=True)
        return frozenset()
    return frozenset(e["huella"] for e in (d.get("entradas", []) if isinstance(d, dict) else [])
                     if isinstance(e, dict) and isinstance(e.get("huella"), str) and e.get("ambito") == AMBITO)


def nombres_limitados(nombres, huellas):
    """De un iterable de nombres (los del fichero del BORME), los que tienen la huella en la lista. Solo en memoria."""
    if not huellas:
        return set()
    clave = _cs._clave()
    if not clave:
        _cs._avisar_sin_clave(len(huellas))
        return set()
    vistos, out = set(), set()
    for n in nombres:
        k = " ".join(sorted(_cs._norm(n).replace(",", " ").split()))
        if not k or k in vistos:
            continue
        vistos.add(k)
        if huella(n, clave) in huellas:
            out.add(n)
    return out


_VARIANTES = {"a": "aáàäâ", "e": "eéèëê", "i": "iíìïî", "o": "oóòöô", "u": "uúùüû", "n": "nñ", "c": "cç"}


def _letra(c):
    v = _VARIANTES.get(c)
    if not v:
        return re.escape(c)
    # también la forma escapada de JSON (á...) de las letras con tilde
    escapes = "|".join(re.escape(f"\\u{ord(x):04x}") for x in v[1:] + v[1:].upper())
    return f"(?:[{v}{v.upper()}]|{escapes})"


def expresion(nombres):
    """Regex (str) que encuentra cualquiera de los nombres: palabras en cualquier orden (hasta 5), separadas por
    espacios, comas o &nbsp;, sin distinguir mayúsculas ni tildes. None si no hay nombres."""
    alternativas = set()
    for n in nombres:
        palabras = _cs._norm(n).replace(",", " ").split()
        if not palabras:
            continue
        ordenes = itertools.permutations(palabras) if len(palabras) <= 5 else [palabras]
        for orden in ordenes:
            alternativas.add(r"[\s, ]+".join("".join(_letra(c) for c in p) for p in orden))
    if not alternativas:
        return None
    return r"(?<![\w])(?:" + "|".join(sorted(alternativas, key=len, reverse=True)) + r")(?![\w])"


def compilar(nombres):
    e = expresion(nombres)
    return re.compile(e, re.IGNORECASE) if e else None


def tapar(texto, rx, lang="es"):
    """(texto, cuántos) con cada aparición cambiada por «Nombre no mostrado» en el idioma de la página."""
    if rx is None or not texto:
        return texto, 0
    return rx.subn(REEMPLAZO.get(lang, REEMPLAZO["es"]), texto)


def _guardar(entradas, ruta):
    tmp = ruta + ".nuevo"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"entradas": entradas}, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, ruta)


def anadir(nombre, ruta=FICHERO):
    h = huella(nombre)
    d = json.load(open(ruta, encoding="utf-8")) if os.path.exists(ruta) else {"entradas": []}
    entradas = d.get("entradas", [])
    if any(e.get("huella") == h for e in entradas):
        return False
    entradas.append({"huella": h, "ambito": AMBITO, "medida": "ocultar_nombre"})
    _guardar(entradas, ruta)
    return True


def quitar(nombre, ruta=FICHERO):
    h = huella(nombre)
    d = json.load(open(ruta, encoding="utf-8")) if os.path.exists(ruta) else {"entradas": []}
    entradas = [e for e in d.get("entradas", []) if e.get("huella") != h]
    if len(entradas) == len(d.get("entradas", [])):
        return False
    _guardar(entradas, ruta)
    return True


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] not in ("anadir", "quitar"):
        sys.exit(__doc__)
    if not _cs._clave():
        print(f"Falta la variable de entorno {_cs.CLAVE_ENV}.", file=sys.stderr)
        sys.exit(2)
    nombre = input("Nombre tal como sale en el BORME: ").strip()
    hecho = (anadir if argv[0] == "anadir" else quitar)(nombre)
    print("Hecho." if hecho else "No había nada que cambiar.")


if __name__ == "__main__":
    main()
