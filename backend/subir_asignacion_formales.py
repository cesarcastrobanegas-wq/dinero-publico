"""Sube a la web, DESDE EL PC, los contratos municipales nuevos que calcula generar_asignacion_place.py (carpeta prov/):
un POST /admin/asignacion-formales?provincia=X por provincia, con el token de administración en la cabecera
X-Admin-Token. La web lo guarda en su disco (no en el repositorio: llevan adjudicatarios) y lo aplica al momento con la
fusión aditiva de siempre (gana lo ya guardado; idempotente por la huella de cada fichero).

Sin --de-verdad solo enseña lo que subiría (nada sale a la red). Antes de subir de verdad (06-12-2026):
  1. bajar una copia ACTUAL de producción (/admin/cache-db) y regenerar con --base esa copia, para que no se repita
     nada de lo que la web ya tenga;
  2. no hacerlo durante el refresco nocturno (~05:00-12:30 UTC);
  3. OK de César.

Uso (desde backend/):
    python subir_asignacion_formales.py CARPETA_SALIDA/prov                 # solo enseña
    python subir_asignacion_formales.py CARPETA_SALIDA/prov --de-verdad [--provincia madrid]
La respuesta de la web trae solo recuentos (nunca nombres)."""
import argparse
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.request

WEB = "https://dinero-publico.com"
RUTA_TOKEN = os.path.join(os.path.expanduser("~"), "dinero_publico_privado", "admin_token.txt")


def resumen(ruta):
    with gzip.open(ruta, "rt", encoding="utf-8") as f:
        munis = json.load(f)["municipios"]
    return len(munis), sum(len(cs) for cs in munis.values())


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("carpeta", help="la carpeta prov/ del generador")
    ap.add_argument("--de-verdad", action="store_true", help="subir (sin esto solo se enseña)")
    ap.add_argument("--provincia", default="", help="solo esta provincia")
    ap.add_argument("--web", default=WEB)
    ap.add_argument("--pausa", type=float, default=20, help="segundos entre provincias (la web aplica cada una al llegar)")
    a = ap.parse_args()
    ficheros = sorted(f for f in os.listdir(a.carpeta) if f.endswith(".json.gz")
                      and (not a.provincia or f == f"{a.provincia}.json.gz"))
    if not ficheros:
        print("No hay ficheros que subir.")
        return 1
    total = 0
    for f in ficheros:
        n_m, n_c = resumen(os.path.join(a.carpeta, f))
        total += n_c
        print(f"  {f[:-8]:<22} {n_m:5} municipios {n_c:8,} contratos  {os.path.getsize(os.path.join(a.carpeta, f)) / 1e6:6.2f} MB")
    print(f"TOTAL: {total:,} contratos en {len(ficheros)} provincias")
    if not a.de_verdad:
        print("Solo enseñado. Para subir: --de-verdad (ver las condiciones al principio del fichero).")
        return 0
    token = open(RUTA_TOKEN, encoding="utf-8-sig").read().strip()
    fallos = 0
    for i, f in enumerate(ficheros):
        prov = f[:-8]
        cuerpo = open(os.path.join(a.carpeta, f), "rb").read()
        req = urllib.request.Request(f"{a.web}/admin/asignacion-formales?provincia={prov}", data=cuerpo, method="POST",
                                     headers={"Content-Type": "application/gzip", "X-Admin-Token": token})
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                print(f"  {prov}: {r.status} {r.read().decode('utf-8', 'replace')[:300]}", flush=True)
        except urllib.error.HTTPError as e:
            fallos += 1
            print(f"  {prov}: ERROR {e.code} {e.read().decode('utf-8', 'replace')[:300]}", flush=True)
            if e.code == 403:
                print("  Token no válido: paro.")
                return 2
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            fallos += 1
            print(f"  {prov}: ERROR de red ({type(e).__name__}); se puede repetir solo esta provincia con --provincia")
        if i < len(ficheros) - 1:
            time.sleep(a.pausa)
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
