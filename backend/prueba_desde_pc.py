# encoding: utf-8
"""Prueba SIN RED de backend/desde_pc.py (29-11-2026, bloque 6): git, la web y las subidas, de mentira.
También comprueba que el diagnóstico completo de app.py trae «fondos_ue_cargas» (sin importar la web: con ast).

    python backend/prueba_desde_pc.py
"""
import ast
import os
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
from datetime import date, datetime, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
import desde_pc as D  # noqa: E402

mal, bien = [], [0]
TOKEN = "a1" * 32


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


class R:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


def git_falso(rama="main", sucio="", pull=R(0, "Already up to date.\n"), resto=None):
    llamadas = []

    def run(cmd, **k):
        llamadas.append(cmd)
        if cmd[:2] == ["git", "rev-parse"]:
            return R(0, rama + "\n")
        if cmd[:2] == ["git", "status"]:
            return R(0, sucio)
        if cmd[:2] == ["git", "pull"]:
            return pull
        if cmd[0] == "git":
            return (resto or {}).get(cmd[1], R(0, ""))
        return R(0, "")
    run.llamadas = llamadas
    return run


# 1. git pull
ok, t = D.paso_pull(git_falso())
comprobar(ok, f"pull en main: {t}")
ok, t = D.paso_pull(git_falso(rama="wip/algo"))
comprobar(not ok and "wip/algo" in t, f"no en main: {t}")
ok, t = D.paso_pull(git_falso(sucio=" M backend/app.py\n"))
comprobar(not ok and "1 fichero" in t, f"con cambios a medias: {t}")
ok, t = D.paso_pull(git_falso(pull=R(1, "", "fatal: Not possible to fast-forward")))
comprobar(not ok and "fast-forward" in t, f"pull que falla: {t}")


# 2. token
class Resp:
    def __init__(self, code, datos):
        self.status_code, self._d = code, datos

    def json(self):
        if self._d is None:
            raise ValueError
        return self._d


vistos = []
get = lambda url, headers=None, timeout=None: (vistos.append(headers) or Resp(200, {"arrancado_utc": "x", "carga": {}}))
diag, motivo = D.comprobar_token(TOKEN, get=get)
comprobar(diag and motivo is None and vistos[0] == {"X-Admin-Token": TOKEN}, f"token bueno: {motivo}")
diag, motivo = D.comprobar_token(TOKEN, get=lambda *a, **k: Resp(200, {"arrancado_utc": "x", "completo": "solo..."}))
comprobar(diag is None and "no reconoce el token" in motivo and TOKEN not in motivo, f"token que no vale: {motivo}")
diag, motivo = D.comprobar_token("abc\x16def", get=get)
comprobar(diag is None and "de control" in motivo and "abc" not in motivo, f"carácter raro: {motivo}")
diag, motivo = D.comprobar_token(TOKEN, get=lambda *a, **k: Resp(502, None))
comprobar(diag is None and "502" in motivo, f"web caída: {motivo}")

# 3. edad de Kohesio
hoy = date(2026, 12, 29)
marca = os.path.join(temporal_pruebas.mkdtemp(prefix="desde_pc_"), "kohesio_ultima_subida.txt")
d, o = D.edad_kohesio({"fondos_ue_cargas": {"kohesio": {"cargada_utc": "2026-11-29 18:00:00", "filas": 28061}}}, hoy,
                      marca)
comprobar(d == 30 and "la web" in o, f"edad por la web: {d} {o}")
d, o = D.edad_kohesio({"carga": {}}, hoy, marca)
comprobar(d is None, f"sin dato ni marca: {d} {o}")
open(marca, "w").write("2026-11-20\n")
d, o = D.edad_kohesio({"carga": {}}, hoy, marca)
comprobar(d == 39 and "marca" in o, f"edad por la marca: {d} {o}")

# 4. horario nocturno
comprobar(D.en_nocturno(datetime(2026, 11, 30, 5, 0, tzinfo=timezone.utc)), "05:00 UTC: nocturno")
comprobar(D.en_nocturno(datetime(2026, 11, 30, 12, 29, tzinfo=timezone.utc)), "12:29 UTC: nocturno")
comprobar(not D.en_nocturno(datetime(2026, 11, 30, 12, 30, tzinfo=timezone.utc)), "12:30 UTC: ya no")
comprobar(not D.en_nocturno(datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)), "18:00 UTC: no")
TARDE = datetime(2026, 11, 30, 17, 0, tzinfo=timezone.utc)
MANANA = datetime(2026, 11, 30, 8, 0, tzinfo=timezone.utc)

# 5. menores
SALIDA_CAMBIO = "...\nHan cambiado: alicante, palma. DNI/NIE tapados y comprobados.\nPara guardarlos...\n"
run = git_falso()
orig = run
def run_menores(cmd, **k):
    if cmd[0] == sys.executable:
        run_menores.fuentes = cmd[2:]
        return R(0, SALIDA_CAMBIO)
    return orig(cmd, **k)
t = D.paso_menores(run=run_menores, ahora_utc=TARDE, subir=True)
comprobar(run_menores.fuentes == ["alicante", "santa_cruz", "palma"], f"las tres fuentes: {run_menores.fuentes}")
comandos = [c[:2] for c in orig.llamadas]
comprobar(comandos == [["git", "pull"], ["git", "add"], ["git", "commit"], ["git", "push"]] and "alicante, palma" in t,
          f"trae main, guarda y sube los que cambian: {comandos} {t}")
comprobar(orig.llamadas[1][2:] == ["backend/contratos_menores_alicante.json.gz",
                                   "backend/contratos_menores_palma.json.gz"], f"ficheros: {orig.llamadas[1]}")
# push rechazado (entró un auto-commit): se deshace el commit local para no bloquear el siguiente pull
run_rechazo = git_falso(resto={"push": R(1, "", "rejected: fetch first")})
def run_menores_rechazo(cmd, **k):
    return R(0, SALIDA_CAMBIO) if cmd[0] == sys.executable else run_rechazo(cmd, **k)
t = D.paso_menores(run=run_menores_rechazo, ahora_utc=TARDE, subir=True)
comprobar(t.startswith("error en git push") and run_rechazo.llamadas[-1] == ["git", "reset", "--soft", "HEAD~1"],
          f"push rechazado: deshace el commit ({t})")
orig.llamadas.clear()
t = D.paso_menores(run=run_menores, ahora_utc=MANANA, subir=True)
comprobar("refresco nocturno" in t and not orig.llamadas, f"en el nocturno no sube: {t}")
t = D.paso_menores(run=run_menores, ahora_utc=TARDE, preguntar=lambda q: "n")
comprobar("sin subir" in t and not orig.llamadas, f"si dice que no, no sube: {t}")
t = D.paso_menores(run=lambda c, **k: R(0, "\nNinguna fuente ha cambiado: no hay nada que guardar.\n"),
                   ahora_utc=TARDE, subir=True)
comprobar(t == "sin cambios", f"sin cambios: {t}")
t = D.paso_menores(run=lambda c, **k: R(1, "fallo"), ahora_utc=TARDE, subir=True)
comprobar(t.startswith("error"), f"si falla el generador: {t}")

# 6. Kohesio
subidas = []
t = D.paso_kohesio(TOKEN, 12, ahora_utc=TARDE, subir_fn=lambda a: subidas.append(a), marca=marca)
comprobar("no hace falta" in t and not subidas, f"12 días: no sube ({t})")
t = D.paso_kohesio(TOKEN, 31, ahora_utc=MANANA, subir_fn=lambda a: subidas.append(a), marca=marca)
comprobar("nocturno" in t and not subidas, f"31 días en el nocturno: espera ({t})")
t = D.paso_kohesio(TOKEN, 31, ahora_utc=TARDE, subir_fn=lambda a: subidas.append(a), marca=marca)
comprobar(t.startswith("hecho") and subidas == [["--token", TOKEN]] and
          open(marca).read().strip() == date.today().isoformat(), f"31 días: sube y deja la marca ({t})")
t = D.paso_kohesio(TOKEN, None, ahora_utc=TARDE, subir_fn=lambda a: subidas.append(a), marca=marca,
                   preguntar=lambda q: "n")
comprobar("has dicho que no" in t and len(subidas) == 1, f"edad desconocida: pregunta ({t})")
def falla(a):
    sys.exit("La web no ha aceptado la subida (HTTP 409). No ha cambiado nada.")
t = D.paso_kohesio(TOKEN, 40, ahora_utc=TARDE, subir_fn=falla, marca=marca)
comprobar("no se ha completado" in t and "409" in t, f"subida que falla: {t}")
comprobar(D.paso_kohesio(TOKEN, 40, sin=True) == "no se mira (--sin-kohesio)", "--sin-kohesio")

# 7. app.py: el diagnóstico completo trae «fondos_ue_cargas»
arbol = ast.parse(open(os.path.join(BASE_DIR, "app.py"), encoding="utf-8").read())
funcs = {n.name: n for n in ast.walk(arbol) if isinstance(n, ast.FunctionDef)}
claves = [k.value for n in ast.walk(funcs["_diagnostico_arranque"]) if isinstance(n, ast.Dict)
          for k in n.keys if isinstance(k, ast.Constant)]
comprobar("fondos_ue_cargas" in claves and "_fondos_ue_cargas" in funcs, "diagnóstico con fondos_ue_cargas")
publico = [k.value for n in ast.walk(funcs["_diagnostico_arranque_publico"]) if isinstance(n, ast.Dict)
           for k in n.keys if isinstance(k, ast.Constant)]
comprobar("fondos_ue_cargas" not in publico, "y no en el público")

print(f"{bien[0]} bien, {len(mal)} mal")
for m in mal:
    print("  MAL:", m)
print("TODO BIEN" if not mal else "HAY FALLOS")
sys.exit(1 if mal else 0)
