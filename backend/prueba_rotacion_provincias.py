# encoding: utf-8
"""Prueba SIN RED de la rotación nocturna de provincias (29-12-2026): se saca de actualizar-diario.yml el guion REAL del
paso «Recorrer las provincias», se ejecuta con bash con la web, el reloj y las esperas simulados, y se comprueba que una
provincia que falla va la primera la noche siguiente, sin frenar a las demás ni repetirse la misma noche.

    python backend/prueba_rotacion_provincias.py      (ligera: no importa la web; necesita bash)
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
mal, bien = [], [0]

# Cada provincia cuesta 50 minutos de reloj simulado: caben 6 en los 260 min de la noche.
SIMULADO = r"""
date() { if [ "${1:-}" = "+%s" ]; then echo "$(<"$HOME/reloj")"; else echo "00:00:00"; fi; }
sleep() { :; }
esperar_web() { :; }
mostrar_log() { :; }
get_error() { echo prueba; }
get_jobid() { printf '%s' "$1"; }
post_web() {
  local a prov=""
  for a in "$@"; do case "$a" in provincia=*) prov="${a#provincia=}" ;; esac; done
  if [ -z "$prov" ]; then printf 'otro'; return 0; fi
  echo "$prov" >> "$HOME/lanzadas"
  echo $(( $(<"$HOME/reloj") + 3000 )) > "$HOME/reloj"
  case " $NO_LANZA " in *" $prov "*) return 1 ;; esac
  printf '%s' "$prov"
}
get_status() {
  case " $SE_PIERDE " in *" $1 "*) echo not_found; return ;; esac
  case " $DA_ERROR " in *" $1 "*) echo error; return ;; esac
  echo done
}
"""


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


def guion():
    with open(os.path.join(RAIZ, ".github", "workflows", "actualizar-diario.yml"), encoding="utf-8") as f:
        t = f.read().replace("\r\n", "\n")
    paso = t.split("- name: Recorrer las provincias", 1)[1].split("        run: |\n", 1)[1]
    lineas = []
    for li in paso.split("\n"):
        if li.strip() and not li.startswith(" " * 10):
            break
        lineas.append(li[10:])
    s = "\n".join(lineas)
    assert s.count("source .github/scripts/refresco_comun.sh") == 1
    return s.replace("source .github/scripts/refresco_comun.sh", "source ./comun.sh; source ./simulado.sh")


def preparar(d, bash):
    """Carpeta propia con el guion real y lo simulado; devuelve escribe, lee, rot y noche."""
    def escribe(n, s):
        with open(os.path.join(d, n), "w", encoding="utf-8", newline="\n") as f:
            f.write(s)

    def lee(n):
        p = os.path.join(d, n)
        if not os.path.exists(p):
            return []
        with open(p, encoding="utf-8") as f:
            return f.read().split("\n")[:-1]

    with open(os.path.join(RAIZ, ".github", "scripts", "refresco_comun.sh"), encoding="utf-8") as f:
        escribe("comun.sh", f.read().replace("\r\n", "\n"))
    escribe("simulado.sh", SIMULADO)
    escribe("paso.sh", guion())
    rot = "rotacion-provincias/"
    os.mkdir(os.path.join(d, rot))

    def noche(pierde="", error="", no_lanza="", prov="todas", lista=""):
        escribe("lanzadas", "")
        escribe("reloj", "1000000\n")
        escribe("env", "")
        r = subprocess.run([bash, "-c", 'export HOME="$PWD"; exec bash paso.sh'], cwd=d, capture_output=True, timeout=300, env=dict(
            os.environ, GITHUB_ENV="env", BASE_URL="http://x", ADMIN_TOKEN="x", PROVINCIA_INPUT=prov, LISTA_INPUT=lista,
            SOLO_FONDOS_UE="false", SE_PIERDE=pierde, DA_ERROR=error, NO_LANZA=no_lanza))
        sal = (r.stdout + r.stderr).decode("utf-8", "replace")
        return r.returncode, lee("lanzadas"), lee(rot + "siguiente.txt"), lee(rot + "pendientes.txt"), sal
    return escribe, lee, rot, noche


def caso_real(escribe, lee, rot, noche):
    # --- el caso real del 28 y 29-12: valenciana se pierde por un reinicio y la noche acaba bastante después
    escribe(rot + "siguiente.txt", "valenciana\n")
    cod, l, sig, pen, sal = noche(pierde="valenciana")
    comprobar(cod == 1 and l[0] == "valenciana" and len(l) == 6, f"noche 1: {cod} {l} {sal[-300:]}")
    comprobar(pen == ["valenciana 1"], f"noche 1: valenciana pendiente ({pen})")
    cod, l2, sig2, pen, _ = noche()
    comprobar(cod == 0 and l2[0] == "valenciana", f"noche 2: valenciana va la primera ({l2})")
    comprobar(l2[1] == sig[0], f"noche 2: después sigue la rotación donde estaba ({l2[1]}, {sig})")
    comprobar(pen == [], f"noche 2: ya no está pendiente ({pen})")
    cod, l3, _, _, _ = noche()
    comprobar(l3[0] == sig2[0] and not set(l3) & set(l2), f"noche 3: rotación normal ({l3})")


def sin_fallos(escribe, lee, rot, noche):
    # --- sin fallos, igual que antes: tres noches seguidas sin repetir ninguna
    escribe(rot + "siguiente.txt", "murcia\n")
    vistas = []
    for _ in range(3):
        vistas += noche()[1]
    comprobar(len(vistas) == len(set(vistas)) == 18, f"rotación sin fallos: {len(vistas)} y {len(set(vistas))}")


def dos_fallan(escribe, lee, rot, noche):
    # --- fallan dos (una ni se lanza, otra da error): van las dos primeras, en orden
    escribe(rot + "siguiente.txt", "avila\n")
    _, _, sig, pen, _ = noche(error="leon", no_lanza="burgos")
    comprobar(pen == ["burgos 1", "leon 1"], f"dos pendientes ({pen})")
    _, l, _, pen, _ = noche()
    comprobar(l[:3] == ["burgos", "leon", sig[0]] and pen == [], f"las dos primero ({l}, {pen})")


def falla_siempre(escribe, lee, rot, noche):
    # --- una que falla siempre: no frena a las demás y a la tercera deja de ir la primera
    escribe(rot + "siguiente.txt", "avila\n")
    noche(error="avila")
    _, l, sig, pen, _ = noche(error="avila")
    comprobar(l[0] == "avila" and len(l) == 6 and pen == ["avila 2"], f"segunda vez ({l}, {pen})")
    _, l, _, pen, sal = noche(error="avila")
    comprobar(l[0] == "avila" and l[1] == sig[0] and pen == [] and "deja de ir la primera" in sal, f"tercera vez ({l}, {pen})")
    _, l, _, _, _ = noche()
    comprobar(l[0] != "avila", f"cuarta: ya no va la primera ({l})")


def coincide_turno(escribe, lee, rot, noche):
    # --- la pendiente coincide con el turno de la rotación: una sola vez por noche, y el turno avanza
    escribe(rot + "siguiente.txt", "huesca\n")
    escribe(rot + "pendientes.txt", "teruel 1\nnoexiste 1\nteruel 1\n")
    _, l, _, pen, _ = noche()
    comprobar(l.count("teruel") == 1 and l[0] == "teruel" and l[1:3] == ["huesca", "zaragoza"], f"sin repetir ({l})")
    comprobar(pen == [], f"fuera los nombres que ya no existen ({pen})")


def a_mano(escribe, lee, rot, noche):
    # --- los disparos a mano no tocan ni el turno ni las pendientes
    escribe(rot + "siguiente.txt", "soria\n")
    escribe(rot + "pendientes.txt", "teruel 1\n")
    for kw in ({"prov": "leon"}, {"lista": "leon teruel"}):
        cod, l, sig, pen, _ = noche(error="leon", **kw)
        comprobar(cod == 1 and l[0] == "leon" and sig == ["soria"] and pen == ["teruel 1"] and lee("env") == [], f"a mano {kw}: {l} {sig} {pen}")


def main():
    bash = shutil.which("bash")
    if os.name == "nt":                                   # el bash de Git, no el de WSL (System32)
        git = shutil.which("git")
        for sub in ("bin", os.path.join("usr", "bin")):
            c = os.path.join(os.path.dirname(os.path.dirname(git or "")), sub, "bash.exe")
            if os.path.exists(c):
                bash = c
                break
    assert bash, "hace falta bash"
    def corre(escenario):
        with tempfile.TemporaryDirectory(prefix="rotacion_") as d:
            escenario(*preparar(d, bash))

    with ThreadPoolExecutor(2) as ex:                     # cada escenario en su carpeta; de dos en dos
        list(ex.map(corre, (caso_real, sin_fallos, dos_fallan, falla_siempre, coincide_turno, a_mano)))

    print(f"{bien[0]} comprobaciones bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    if not mal:
        print("TODO BIEN")
    sys.exit(1 if mal else 0)


if __name__ == "__main__":
    main()
