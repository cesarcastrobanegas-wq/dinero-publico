# encoding: utf-8
"""Prueba (sin red) de que las actualizaciones diarias de Hacienda y población no tocan su fichero si los datos son los
mismos (31-12-2026): así el flujo nocturno no guarda nada en main y la web no se reinicia.

    python backend/prueba_sin_reinicio_diario.py
"""
import json
import os
import re
import subprocess
import sys
import temporal_pruebas  # noqa: E402

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
from guardar_si_cambia import guardar_si_cambia  # noqa: E402

bien, mal = 0, []


def comprobar(cond, texto):
    global bien
    if cond:
        bien += 1
    else:
        mal.append(texto)


def bytes_de(ruta):
    with open(ruta, "rb") as f:
        return f.read()


carpeta = temporal_pruebas.mkdtemp(prefix="sin_reinicio_")
git = lambda *a: subprocess.run(["git", "-C", carpeta, *a], capture_output=True, text=True)  # noqa: E731
git("init", "-q")
git("config", "user.email", "prueba@example.com")
git("config", "user.name", "prueba")
git("config", "core.autocrlf", "false")
# con los dos ficheros de verdad: otra fecha y los mismos datos -> ni un byte distinto y nada que guardar en git
for nombre in ("poblacion.json", "hacienda_eell.json"):
    with open(os.path.join(BASE_DIR, nombre), encoding="utf-8") as f:
        datos = json.load(f)
    ruta = os.path.join(carpeta, nombre)
    comprobar(guardar_si_cambia(ruta, datos), f"{nombre}: la primera vez no lo guarda")
    git("add", nombre)
    git("commit", "-q", "-m", nombre)
    antes = bytes_de(ruta)
    otro = dict(datos, generado="2099-01-01 00:00:00")
    comprobar(not guardar_si_cambia(ruta, otro), f"{nombre}: con los mismos datos dice que ha guardado")
    comprobar(bytes_de(ruta) == antes, f"{nombre}: ha tocado el fichero")
    git("add", nombre)
    comprobar(git("diff", "--cached", "--quiet").returncode == 0, f"{nombre}: git ve cambios")
    # un solo dato distinto -> se guarda, con la fecha nueva
    otro = json.loads(json.dumps(otro))
    grupo = otro["municipios"] if "municipios" in otro else otro["deuda_viva"]["municipios"]
    clave = next(iter(grupo))
    grupo[clave]["prueba"] = 1
    comprobar(guardar_si_cambia(ruta, otro), f"{nombre}: un dato nuevo no se guarda")
    with open(ruta, encoding="utf-8") as f:
        comprobar(json.load(f) == otro, f"{nombre}: lo guardado no es lo nuevo")
    git("add", nombre)
    comprobar(git("diff", "--cached", "--quiet").returncode == 1, f"{nombre}: git no ve el dato nuevo")
    # un municipio menos también es un cambio
    del grupo[clave]
    comprobar(guardar_si_cambia(ruta, otro), f"{nombre}: un municipio menos no se guarda")
# fichero roto o vacío: se vuelve a escribir
ruta = os.path.join(carpeta, "roto.json")
with open(ruta, "w", encoding="utf-8") as f:
    f.write('{"generado": ')
comprobar(guardar_si_cambia(ruta, {"generado": "x", "a": 1}), "un fichero roto no se rehace")
comprobar(not guardar_si_cambia(ruta, {"generado": "y", "a": 1}), "tras rehacerlo, se vuelve a escribir")
comprobar(guardar_si_cambia(ruta, {"generado": "y", "a": (1, 2)}), "no ve un cambio de tipo")
comprobar(not guardar_si_cambia(ruta, {"generado": "z", "a": (1, 2)}), "una tupla cuenta como distinta de su lista")
# los dos guiones usan la función y ninguno escribe el fichero por su cuenta
for guion in ("actualizar_poblacion.py", "actualizar_deuda_y_liquidaciones.py"):
    with open(os.path.join(BASE_DIR, guion), encoding="utf-8") as f:
        t = f.read()
    comprobar("guardar_si_cambia(OUT_FILE, salida)" in t and not re.search(r"open\(OUT_FILE, *[\"']w", t),
              f"{guion}: no pasa por guardar_si_cambia")
# el flujo solo guarda (y solo avisa de reinicio) si git ve cambios
with open(os.path.join(BASE_DIR, "..", ".github", "workflows", "actualizar-diario.yml"), encoding="utf-8") as f:
    flujo = f.read()
for nombre in ("poblacion.json", "hacienda_eell.json"):
    i = flujo.index(f"git add backend/{nombre}")
    trozo = flujo[i:i + 1200]
    comprobar(0 < trozo.find("git diff --cached --quiet") < trozo.find("git commit") < trozo.find("WEB_REINICIO_PENDIENTE=1"),
              f"{nombre}: el flujo ya no mira si hay cambios antes de guardar")
for t in mal:
    print("MAL", t)
print(f"{bien} bien, {len(mal)} mal")
sys.exit(1 if mal else 0)
