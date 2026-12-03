# encoding: utf-8
"""
Sube los ficheros del sector público no municipal al disco de la web (decisión de César del 03-12-2026: viven en el
disco de Render, como los administradores del BORME; NUNCA en el repositorio, que es público).

Antes: generar_sector_publico_place.py menores/formales/exportar --salida DIR (deja DIR/sector_publico/*.json.gz).
Este script sube a POST /admin/sector-publico, de uno en uno, solo los ficheros que han cambiado desde la última subida
(lo apunta en DIR/sector_publico/.subidos.json: nombre y huella, sin datos) y quita de la web los que ya no se generan
(meses que han salido de la ventana de 5 años). Primero la lista de órganos.
  - Si un fichero trae más de un 20 % menos registros que el que hay, la web responde 409 y no lo cambia (--forzar para
    aceptarlo, después de mirar por qué).
  - Si la web se está reiniciando (502/503/504...), reintenta durante 5 minutos.
El token NO se guarda en ningún sitio: se pide sin que se vea al escribir (o --token).

    python backend/subir_sector_publico.py --carpeta DIR/sector_publico            (pide el token)
    python backend/subir_sector_publico.py --carpeta DIR/sector_publico --mirar    (dice qué subiría, sin subir)
"""
import argparse
import getpass
import hashlib
import json
import os
import re
import sys
import time

URL = "https://dinero-publico.com/admin/sector-publico"
_REINTENTABLES = {502, 503, 504, 520, 521, 522, 523, 524}
RE_FICHERO = re.compile(r"^sector_publico_(organos|(menores|formales)_\d{4}-\d{2})\.json\.gz$")
REGISTRO = ".subidos.json"
COMO_PEGAR = ("En la consola de Windows, pega con clic DERECHO (Ctrl+V no pega aquí: mete un carácter de control); "
              "en Windows Terminal, con Ctrl+Shift+V.")


def problema_token(token):
    """Texto con el problema del token, o None si vale. Nunca incluye el token ni ningún trozo suyo."""
    if not token:
        return "Falta el token de administración."
    raros = [c for c in token if not (33 <= ord(c) <= 126)]
    if raros:
        return (f"El token tiene {len(raros)} carácter(es) que no son letras, cifras ni signos. La web lo rechazaría "
                f"con un 400 vacío. " + COMO_PEGAR)
    return None


def huella(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(1 << 20), b""):
            h.update(trozo)
    return h.hexdigest()


def plan(carpeta):
    """(subir, quitar, registro): ficheros nuevos o cambiados (órganos primero) y los que ya no están en la carpeta."""
    ruta_reg = os.path.join(carpeta, REGISTRO)
    registro = {}
    if os.path.exists(ruta_reg):
        with open(ruta_reg, encoding="utf-8") as f:
            registro = json.load(f)
    presentes = sorted((n for n in os.listdir(carpeta) if RE_FICHERO.match(n)),
                       key=lambda n: (0 if n == "sector_publico_organos.json.gz" else 1, n))
    huellas = {n: huella(os.path.join(carpeta, n)) for n in presentes}
    subir = [n for n in presentes if registro.get(n) != huellas[n]]
    quitar = sorted(n for n in registro if n not in huellas)
    return subir, quitar, registro, huellas


def enviar(url, token, datos=b"", espera_max=300, pausa=30, requests_mod=None):
    import requests
    rq = requests_mod or requests
    fin = time.time() + espera_max
    while True:
        try:
            r = rq.post(url, data=datos, timeout=600,
                        headers={"Content-Type": "application/gzip", "X-Admin-Token": token})
            codigo = r.status_code
        except rq.RequestException as e:
            codigo, r = 0, None
            print(f"  sin respuesta ({type(e).__name__})", flush=True)
        if codigo in _REINTENTABLES or codigo == 0:
            if time.time() >= fin:
                return codigo, "la web sigue sin responder tras 5 minutos"
            print(f"  HTTP {codigo}: ¿la web se está reiniciando? Reintento en {pausa} s", flush=True)
            time.sleep(pausa)
            continue
        try:
            return codigo, r.json()
        except ValueError:
            return codigo, r.text[:500]


def main(argv=None, requests_mod=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--carpeta", required=True, help="carpeta sector_publico/ que deja generar_sector_publico_place.py")
    ap.add_argument("--token", help="token de administración (si no, se pide sin que se vea)")
    ap.add_argument("--url", default=URL)
    ap.add_argument("--mirar", action="store_true", help="decir qué se subiría y quitaría, sin hacerlo")
    ap.add_argument("--forzar", action="store_true", help="aceptar ficheros con muchos menos registros (409)")
    a = ap.parse_args(argv)
    subir, quitar, registro, huellas = plan(a.carpeta)
    print(f"{len(subir)} ficheros para subir, {len(quitar)} para quitar de la web.", flush=True)
    if a.mirar:
        for n in subir:
            print("  subir ", n)
        for n in quitar:
            print("  quitar", n)
        return 0
    if not subir and not quitar:
        return 0
    token = (a.token or getpass.getpass("Token de administración (no se ve al escribir): ")).strip()
    problema = problema_token(token)
    if problema:
        sys.exit(problema)
    ruta_reg = os.path.join(a.carpeta, REGISTRO)
    fallos = 0

    def apuntar():
        with open(ruta_reg + ".nuevo", "w", encoding="utf-8") as f:
            json.dump(registro, f, indent=0, sort_keys=True)
        os.replace(ruta_reg + ".nuevo", ruta_reg)

    for n in subir:
        with open(os.path.join(a.carpeta, n), "rb") as f:
            datos = f.read()
        url = f"{a.url}?fichero={n}" + ("&forzar=si" if a.forzar else "")
        codigo, cuerpo = enviar(url, token, datos, requests_mod=requests_mod)
        print(f"  {n}: HTTP {codigo} {json.dumps(cuerpo, ensure_ascii=False) if not isinstance(cuerpo, str) else cuerpo}",
              flush=True)
        if codigo == 200:
            registro[n] = huellas[n]
            apuntar()
        else:
            fallos += 1
            if codigo == 403:
                sys.exit("La web no acepta el token (403). No se sube nada más.")
    for n in quitar:
        codigo, cuerpo = enviar(f"{a.url}?fichero={n}&borrar=si", token, requests_mod=requests_mod)
        print(f"  quitar {n}: HTTP {codigo} {cuerpo}", flush=True)
        if codigo in (200, 404):
            registro.pop(n, None)
            apuntar()
        else:
            fallos += 1
    if fallos:
        sys.exit(f"{fallos} ficheros sin subir o quitar: repetir (solo se reintentan esos).")
    print("Hecho.")
    return 0


if __name__ == "__main__":
    main()
