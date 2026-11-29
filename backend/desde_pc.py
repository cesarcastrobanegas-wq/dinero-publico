# encoding: utf-8
"""Todo lo que se hace desde el PC de César, con una sola orden (29-11-2026, bloque 6 de las automatizaciones).

En este orden:
  1. git pull (solo si el repositorio está en main y sin cambios a medias);
  2. comprueba el token de administración contra la web (diagnóstico completo), sin enseñarlo;
  3. contratos menores de Alicante, Santa Cruz de Tenerife y Palma (menores_desde_pc.py: genera, tapa los DNI/NIE y
     lo comprueba). Si han cambiado, pregunta antes de guardarlos en main (git commit + push), porque eso reinicia la
     web; durante el refresco nocturno (05:00-12:30 UTC) no los sube salvo con --forzar-nocturno;
  4. Kohesio (Fondos UE): solo si los datos de la web tienen más de 30 días (subir_fondos_ue_pc.py, ~1 hora). La
     fecha la da la web (diagnóstico completo, «fondos_ue_cargas») o, si aún no la da, la marca que deja este script
     en %USERPROFILE%\\dinero_publico_privado\\kohesio_ultima_subida.txt.

El token: --token, --portapapeles (lo coge del portapapeles sin enseñarlo) o escribiéndolo sin que se vea. Si lleva
caracteres raros (un Ctrl+V en la consola mete uno de control), avisa antes de hacer nada.

    python backend/desde_pc.py                    (pide el token)
    python backend/desde_pc.py --portapapeles
    python backend/desde_pc.py --sin-kohesio      (todo menos Kohesio)
    python backend/desde_pc.py --solo-comprobar   (pull, token y edad de Kohesio; no genera ni sube nada)
"""
import argparse
import getpass
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(BASE_DIR)
sys.path.insert(0, BASE_DIR)
from subir_fondos_ue_pc import COMO_PEGAR, problema_token  # noqa: E402

DIAGNOSTICO = "https://dinero-publico.com/api/diagnostico-arranque"
PRIVADO = os.path.join(os.path.expanduser("~"), "dinero_publico_privado")
MARCA_KOHESIO = os.path.join(PRIVADO, "kohesio_ultima_subida.txt")
DIAS_KOHESIO = 30
FUENTES_MENORES = ["alicante", "santa_cruz", "palma"]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def titulo(texto):
    print(f"\n=== {texto} ===", flush=True)


def git(*args, run=subprocess.run):
    return run(["git", *args], cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", errors="replace")


def paso_pull(run=subprocess.run):
    """(True, texto) si el repositorio está en main, sin cambios a medias, y el pull ha ido bien."""
    rama = git("rev-parse", "--abbrev-ref", "HEAD", run=run).stdout.strip()
    if rama != "main":
        return False, f"El repositorio está en la rama «{rama}», no en main: cámbiate a main (git switch main)."
    sucio = [l for l in git("status", "--porcelain", "--untracked-files=no", run=run).stdout.splitlines() if l.strip()]
    if sucio:
        return False, f"Hay {len(sucio)} fichero(s) cambiados sin guardar: guárdalos o descártalos antes."
    r = git("pull", "--ff-only", run=run)
    if r.returncode != 0:
        return False, "git pull ha fallado: " + (r.stderr or r.stdout).strip()[:300]
    return True, (r.stdout.strip().splitlines() or ["hecho"])[-1]


def token_del_portapapeles(run=subprocess.run):
    try:
        r = run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"], capture_output=True, timeout=20)
        return r.stdout.decode("utf-8", "replace").strip()
    except Exception:
        return ""


def comprobar_token(token, get=None):
    """(diagnóstico completo, None) si el token vale; (None, motivo) si no. Nunca enseña el token."""
    problema = problema_token(token)
    if problema:
        return None, problema
    if get is None:
        import requests
        get = requests.get
    try:
        r = get(DIAGNOSTICO, headers={"X-Admin-Token": token}, timeout=60)
    except Exception as e:
        return None, f"La web no responde ({type(e).__name__}): prueba dentro de un rato."
    if r.status_code != 200:
        return None, f"La web responde {r.status_code}: prueba dentro de un rato."
    try:
        diag = r.json()
    except ValueError:
        return None, "La web no ha devuelto el diagnóstico."
    if "carga" not in diag:
        return None, "La web no reconoce el token (solo da el diagnóstico público): revisa que sea el actual."
    return diag, None


def edad_kohesio(diag, hoy, marca=MARCA_KOHESIO):
    """(días desde la última carga de Kohesio, de dónde sale la fecha) o (None, motivo) si no se sabe."""
    k = ((diag or {}).get("fondos_ue_cargas") or {}).get("kohesio") or {}
    if k.get("cargada_utc"):
        d = datetime.strptime(k["cargada_utc"][:10], "%Y-%m-%d").date()
        return (hoy - d).days, f"la web (cargada el {d:%d-%m-%Y})"
    if os.path.exists(marca):
        try:
            d = date.fromisoformat(open(marca, encoding="utf-8").read().strip()[:10])
            return (hoy - d).days, f"la marca del PC (subida el {d:%d-%m-%Y})"
        except ValueError:
            pass
    return None, "ni la web ni la marca del PC dicen cuándo se subió"


def en_nocturno(ahora_utc):
    """True entre las 05:00 y las 12:30 UTC: el refresco nocturno real. Guardar en main reinicia la web."""
    minutos = ahora_utc.hour * 60 + ahora_utc.minute
    return 5 * 60 <= minutos < 12 * 60 + 30


def _en_vivo(cmd):
    """Ejecuta y va enseñando la salida mientras sale (los generadores tardan minutos); devuelve código y salida."""
    from types import SimpleNamespace
    p = subprocess.Popen(cmd, cwd=RAIZ, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                         errors="replace")
    salida = []
    for linea in p.stdout:
        print(linea, end="", flush=True)
        salida.append(linea)
    return SimpleNamespace(returncode=p.wait(), stdout="".join(salida), stderr="")


def paso_menores(run=None, preguntar=input, ahora_utc=None, forzar=False, subir=None):
    """Genera los menores y, si han cambiado y César dice que sí, los guarda en main. Devuelve un texto de estado.
    `forzar`: subir aunque sea el horario del refresco nocturno. `run` solo para las pruebas."""
    cmd = [sys.executable, os.path.join(BASE_DIR, "menores_desde_pc.py"), *FUENTES_MENORES]
    if run is None:
        p, run = _en_vivo(cmd), subprocess.run
    else:
        p = run(cmd, cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", errors="replace")
        print(p.stdout[-4000:], end="", flush=True)
    if p.returncode != 0:
        return "error: menores_desde_pc.py ha fallado (no se ha guardado nada)"
    m = re.search(r"Han cambiado: ([a-z_, ]+)\. DNI/NIE tapados y comprobados", p.stdout)
    if not m:
        return "sin cambios"
    cambio = [f.strip() for f in m.group(1).split(",") if f.strip()]
    ficheros = [f"backend/contratos_menores_{f}.json.gz" for f in cambio]
    if en_nocturno(ahora_utc or datetime.now(timezone.utc)) and not forzar:
        return ("cambios sin subir: es el horario del refresco nocturno (05:00-12:30 UTC) y guardar en main reinicia "
                "la web. Vuelve a lanzarme por la tarde o usa --forzar-nocturno.")
    if subir is None:
        resp = preguntar(f"Han cambiado {', '.join(cambio)}. ¿Los guardo en main y los subo? Reinicia la web 1-2 min. "
                         "[s/N] ").strip().lower()
        subir = resp in ("s", "si", "sí")
    if not subir:
        return f"cambios sin subir ({', '.join(cambio)}): las órdenes para hacerlo a mano están arriba"
    # Revisión del 30-11: mientras se generaba ha podido entrar un auto-commit en main. Se trae antes de guardar y,
    # si aun así el push falla, se deshace el commit local (los ficheros siguen cambiados) para no bloquear el pull
    # de la siguiente vez.
    for args in (("pull", "--ff-only"), ("add", *ficheros),
                 ("commit", "-m", f"Contratos menores desde el PC ({', '.join(cambio)})")):
        r = git(*args, run=run)
        if r.returncode != 0:
            return f"error en git {args[0]}: " + (r.stderr or r.stdout).strip()[:300]
    r = git("push", run=run)
    if r.returncode != 0:
        git("reset", "--soft", "HEAD~1", run=run)
        return ("error en git push (deshecho el commit; los ficheros siguen cambiados, sin guardar): "
                + (r.stderr or r.stdout).strip()[:300])
    return f"subidos a main: {', '.join(cambio)} (la web se reinicia en 1-2 min)"


def paso_kohesio(token, dias, forzar_edad=False, forzar_nocturno=False, sin=False, ahora_utc=None, subir_fn=None,
                 marca=MARCA_KOHESIO, preguntar=input):
    if sin:
        return "no se mira (--sin-kohesio)"
    if dias is not None and dias <= DIAS_KOHESIO and not forzar_edad:
        return f"no hace falta: tiene {dias} días (se sube a partir de {DIAS_KOHESIO + 1}; --forzar-kohesio)"
    if en_nocturno(ahora_utc or datetime.now(timezone.utc)) and not forzar_nocturno:
        return "toca subirlo, pero es el horario del refresco nocturno: vuelve a lanzarme por la tarde"
    if dias is None and not forzar_edad:
        resp = preguntar("No sé cuándo se subió Kohesio por última vez. ¿Lo subo ahora? Tarda alrededor de una hora. "
                         "[s/N] ").strip().lower()
        if resp not in ("s", "si", "sí"):
            return "no subido (edad desconocida y has dicho que no)"
    if subir_fn is None:
        import subir_fondos_ue_pc
        subir_fn = subir_fondos_ue_pc.main
    print("Subiendo Kohesio y las demás fuentes de Fondos UE (tarda alrededor de una hora)...", flush=True)
    try:
        subir_fn(["--token", token])
    except SystemExit as e:
        return f"no se ha completado: {e.code}" if e.code not in (None, 0) else "hecho"
    os.makedirs(os.path.dirname(marca), exist_ok=True)
    with open(marca, "w", encoding="utf-8") as f:
        f.write(date.today().isoformat() + "\n")
    return "hecho: Fondos UE subidos con Kohesio"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--token", help="token de administración (OJO: queda en el historial de la consola; mejor "
                                    "--portapapeles o sin nada, y se pide sin que se vea)")
    ap.add_argument("--portapapeles", action="store_true", help="coger el token del portapapeles")
    ap.add_argument("--sin-kohesio", action="store_true", help="no mirar Kohesio")
    ap.add_argument("--forzar-nocturno", action="store_true",
                    help="subir menores y Kohesio aunque sea el horario del refresco nocturno (05:00-12:30 UTC)")
    ap.add_argument("--forzar-kohesio", action="store_true", help="subir Kohesio aunque tenga menos de 30 días")
    ap.add_argument("--solo-comprobar", action="store_true", help="pull, token y edad de Kohesio; nada más")
    a = ap.parse_args(argv)
    resumen = {}

    titulo("1. git pull")
    ok, texto = paso_pull()
    print(texto)
    if not ok:
        return 1
    resumen["git pull"] = texto

    titulo("2. Token")
    if a.token:
        token = a.token.strip()
    elif a.portapapeles:
        token = token_del_portapapeles()
    else:
        print(COMO_PEGAR)
        token = getpass.getpass("Token de administración (no se ve al escribir): ").strip()
    diag, motivo = comprobar_token(token)
    if motivo:
        print(motivo)
        return 1
    print("El token vale (la web da el diagnóstico completo).")
    resumen["token"] = "vale"
    dias, origen = edad_kohesio(diag, date.today())
    print(f"Kohesio: {f'{dias} días' if dias is not None else 'edad desconocida'} según {origen}.")
    if a.solo_comprobar:
        return 0

    titulo("3. Contratos menores de Alicante, Santa Cruz de Tenerife y Palma")
    resumen["menores"] = paso_menores(forzar=a.forzar_nocturno)
    print(resumen["menores"])

    titulo("4. Kohesio (Fondos UE)")
    resumen["kohesio"] = paso_kohesio(token, dias, forzar_edad=a.forzar_kohesio, forzar_nocturno=a.forzar_nocturno,
                                      sin=a.sin_kohesio)
    print(resumen["kohesio"])

    titulo("Resumen")
    for k, v in resumen.items():
        print(f"  {k}: {v}")
    return 1 if any(str(v).startswith("error") for v in resumen.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
