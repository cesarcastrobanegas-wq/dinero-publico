# encoding: utf-8
"""Sube a la web el fichero PRIVADO de caducidades del PC (29-11-2026, bloque 5 de las automatizaciones).

El fichero vive en el PC, fuera del repositorio: %USERPROFILE%\\dinero_publico_privado\\caducidades.txt. Una línea
por cada cosa que caduca, SOLO con su nombre y su fecha, nunca con el valor del token o de la clave:

    2027-01-10 | Token COPIAS_TOKEN (GitHub, repositorio de copias) | renovar en GitHub > Settings > Tokens
    2027-xx-xx | Dominio dinero-publico.com (DonDominio)

La web lo guarda en sus plazos privados (plazos.db, en el disco de Render) y el aviso diario (plazos-diario.yml)
escribe a César 30 y 7 días antes de cada fecha. Cuando renueves algo, cambia la fecha en el fichero y vuelve a
subirlo. Si una línea parece llevar el valor de un secreto, no se sube nada.

    python backend/subir_caducidades.py                      (pide el token sin que se vea)
    python backend/subir_caducidades.py --portapapeles       (lo coge del portapapeles, sin enseñarlo)
    python backend/subir_caducidades.py --comprobar          (solo lee el fichero y dice qué subiría)
"""
import argparse
import getpass
import json
import os
import subprocess
import sys
from datetime import date

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
import plazos_privados as PLZ  # noqa: E402
from subir_fondos_ue_pc import COMO_PEGAR, problema_token  # noqa: E402

URL = "https://dinero-publico.com/admin/caducidades"
FICHERO = os.path.join(os.path.expanduser("~"), "dinero_publico_privado", "caducidades.txt")
PLANTILLA = """# Caducidades de Dinero Público: SOLO nombre y fecha, NUNCA el valor del token o de la clave.
# Una línea por cosa:  AAAA-MM-DD | nombre | nota opcional
# Las líneas que empiezan por # no cuentan. Para subirlo: python backend/subir_caducidades.py
2027-01-10 | Token COPIAS_TOKEN (GitHub, repositorio de copias) | renovar en GitHub > Settings > Developer settings
# AAAA-MM-DD | Dominio dinero-publico.com (DonDominio) | mira la fecha en el panel de DonDominio y quita la #
"""
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def token_del_portapapeles():
    """El texto del portapapeles de Windows (sin enseñarlo), o '' si no se puede leer."""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"], capture_output=True,
                           timeout=20)
        return r.stdout.decode("utf-8", "replace").strip()
    except Exception:
        return ""


def obtener_token(a):
    if a.token:
        return a.token.strip()
    if a.portapapeles:
        return token_del_portapapeles()
    print(COMO_PEGAR)
    return getpass.getpass("Token de administración (no se ve al escribir): ").strip()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--fichero", default=FICHERO)
    ap.add_argument("--token", help="token de administración (OJO: queda en el historial de la consola; mejor "
                                    "--portapapeles o sin nada, y se pide sin que se vea)")
    ap.add_argument("--portapapeles", action="store_true", help="coger el token del portapapeles")
    ap.add_argument("--comprobar", action="store_true", help="solo leer el fichero, sin subir nada")
    ap.add_argument("--vaciar", action="store_true", help="si el fichero no trae ninguna línea, quitar todas de la web")
    a = ap.parse_args(argv)
    if not os.path.exists(a.fichero):
        os.makedirs(os.path.dirname(a.fichero), exist_ok=True)
        with open(a.fichero, "w", encoding="utf-8") as f:
            f.write(PLANTILLA)
        print(f"No existía {a.fichero}: lo he creado con la plantilla. Ábrelo, revisa las fechas y vuelve a lanzarme.")
        return 2
    with open(a.fichero, encoding="utf-8-sig") as f:            # vale también «UTF-8 con BOM» (Bloc de notas)
        texto = f.read()
    items, errores = PLZ.leer_caducidades(texto)
    if errores:
        print("El fichero tiene problemas (no se sube nada):")
        for e in errores:
            print(" -", e)
        return 1
    if not items and not a.vaciar:
        print("El fichero no trae ninguna línea con fecha: no hay nada que subir. Si quieres quitar todas las "
              "caducidades de la web, vuelve a lanzarme con --vaciar.")
        return 1
    hoy = date.today()
    print(f"{len(items)} caducidades en {a.fichero}:")
    for _clave, nombre, fecha, _nota in sorted(items, key=lambda x: x[2]):
        dias = (date.fromisoformat(fecha) - hoy).days
        print(f"  {PLZ.fecha_corta(fecha)}  ({'CADUCADO' if dias < 0 else f'faltan {dias} días'})  {nombre}")
    if a.comprobar:
        print("--comprobar: no se sube nada.")
        return 0
    token = obtener_token(a)
    problema = problema_token(token)
    if problema:
        print(problema)
        return 1
    import requests
    try:
        r = requests.post(URL, data={"texto": texto, "vaciar": "si" if a.vaciar else ""},
                          headers={"X-Admin-Token": token}, timeout=60)
    except requests.RequestException as e:
        print(f"Sin respuesta de la web ({type(e).__name__}). No ha cambiado nada.")
        return 1
    try:
        cuerpo = r.json()
    except ValueError:
        cuerpo = {}
    if r.status_code == 403:
        print("La web dice que el token no vale (403). No ha cambiado nada.")
        return 1
    if r.status_code != 200:
        print(f"La web no lo ha aceptado (HTTP {r.status_code}): {json.dumps(cuerpo, ensure_ascii=False)}")
        return 1
    print(f"Subido: {cuerpo.get('nuevos', 0)} nuevas, {cuerpo.get('cambiados', 0)} cambiadas, "
          f"{cuerpo.get('borrados', 0)} quitadas, {cuerpo.get('iguales', 0)} sin cambios. "
          "El aviso llegará 30 y 7 días antes de cada fecha y el mismo día.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
