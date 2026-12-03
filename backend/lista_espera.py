# encoding: utf-8
"""
Lista de espera de empresas (02-12-2026, encargo de César): «Pide gratis un informe de muestra de tu sector /
apúntate como empresa piloto». Almacén y reglas; la web (app.py) pone el formulario, la página de gracias, el aviso
por correo a César y (PR siguiente) el panel /admin/revision/lista-espera.

Los datos van en un fichero PROPIO (lista_espera.db, en DATA_DIR: /var/data en Render), nunca en el repositorio ni en
cache.db (que se descarga en GitHub Actions y se copia a otro repositorio).

Qué se guarda (solo lo que pide el formulario): nombre de la empresa, sector, provincia, correo de contacto, la fecha
de alta y la del consentimiento con la versión del texto aceptado (prueba del art. 7.1 RGPD). Ni IP, ni nombre de
persona, ni teléfono. Sin precios ni pagos.

Reglas:
  - Sin la casilla de consentimiento marcada no se guarda nada.
  - El mismo correo para la misma empresa no crea otra fila: se actualizan sector y provincia (y la fecha).
  - Estado: «espera» al apuntarse; «piloto» cuando César la pasa a empresa piloto desde el panel.
  - Conservación: las que siguen en «espera» se BORRAN a los 12 meses de apuntarse (lo dice el texto informativo).
  - Baja = borrar la fila entera.
  - Tope de altas por hora (formulario público): pasado el tope, no se guarda ni se avisa.
"""
import re
import sqlite3
import threading
import time

RUTA = "/empresas/piloto"
CONSENTIMIENTO_VERSION = "2026-12-02"
CONSERVACION_S = 365 * 86400
ALTAS_MAX_HORA = 30
MAX_EMPRESA = 120

# (clave, etiqueta, prefijos CPV): los mismos sectores que usa la plantilla de informes de muestra.
SECTORES = (
    ("obras", "Obras y construcción", ("45",)),
    ("limpieza", "Limpieza", ("9091", "9061", "9062", "9063")),
    ("informatica", "Informática y servicios digitales", ("72", "48", "302")),
    ("mantenimiento", "Mantenimiento e instalaciones", ("50", "4531", "4533")),
    ("suministros", "Suministros y material", ("03", "15", "18", "19", "22", "30", "31", "33", "34", "39", "44")),
    ("consultoria", "Consultoría, ingeniería y asesoría", ("71", "73", "79")),
    ("sanidad", "Sanidad y servicios sociales", ("85",)),
    ("transporte", "Transporte", ("60", "63")),
    ("formacion", "Formación, cultura y ocio", ("80", "92")),
    ("medio_ambiente", "Jardinería, residuos y medio ambiente", ("77", "905", "9071")),
    ("otros", "Otro sector", ()),
)
SECTOR_ETIQUETA = {c: e for c, e, _p in SECTORES}

PROVINCIAS = (
    "A Coruña", "Álava", "Albacete", "Alicante", "Almería", "Asturias", "Ávila", "Badajoz", "Barcelona", "Bizkaia",
    "Burgos", "Cáceres", "Cádiz", "Cantabria", "Castellón", "Ceuta", "Ciudad Real", "Córdoba", "Cuenca", "Gipuzkoa",
    "Girona", "Granada", "Guadalajara", "Huelva", "Huesca", "Illes Balears", "Jaén", "La Rioja", "Las Palmas", "León",
    "Lleida", "Lugo", "Madrid", "Málaga", "Melilla", "Murcia", "Navarra", "Ourense", "Palencia", "Pontevedra",
    "Salamanca", "Santa Cruz de Tenerife", "Segovia", "Sevilla", "Soria", "Tarragona", "Teruel", "Toledo", "Valencia",
    "Valladolid", "Zamora", "Zaragoza", "Toda España",
)

_RE_CORREO = re.compile(r"[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9\-]{1,63}(?:\.[A-Za-z0-9\-]{1,63})+")
_CAMPOS = ("id", "alta", "empresa", "sector", "provincia", "correo", "consentimiento", "consentimiento_ts", "estado",
           "piloto_desde")
_ESQUEMA = """
CREATE TABLE IF NOT EXISTS solicitudes (
    id INTEGER PRIMARY KEY AUTOINCREMENT, alta REAL NOT NULL, empresa TEXT NOT NULL, sector TEXT NOT NULL,
    provincia TEXT NOT NULL, correo TEXT NOT NULL, consentimiento TEXT NOT NULL, consentimiento_ts REAL NOT NULL,
    estado TEXT NOT NULL DEFAULT 'espera', piloto_desde REAL, UNIQUE (correo, empresa));
CREATE INDEX IF NOT EXISTS idx_solicitudes_correo ON solicitudes (correo);
"""


def correo_valido(correo):
    correo = (correo or "").strip().lower()
    return correo if len(correo) <= 120 and _RE_CORREO.fullmatch(correo) else ""


def correo_tapado(correo):
    usuario, _, dominio = (correo or "").partition("@")
    return f"{usuario[:2]}***@{dominio}" if dominio else "***"


def _limpio(txt, maximo):
    txt = " ".join(str(txt or "").replace("\x00", "").split())
    return txt[:maximo]


def validar(params):
    """(datos, errores). `params` es lo de parse_qs (listas) o un dict de textos. `errores` es una lista de claves:
    empresa, sector, provincia, correo, consentimiento. El campo «web» es una trampa (oculto para las personas): si
    llega relleno, datos["trampa"] = True y quien llame no debe guardar nada."""
    p = lambda k: (params.get(k, [""])[0] if isinstance(params.get(k), list) else params.get(k, "")) or ""
    datos = {"empresa": _limpio(p("empresa"), MAX_EMPRESA), "sector": p("sector").strip(),
             "provincia": _limpio(p("provincia"), 40), "correo": p("correo").strip()[:120],
             "consentimiento": p("consentimiento") == "si", "trampa": bool(p("web").strip())}
    errores = []
    if len(datos["empresa"]) < 2:
        errores.append("empresa")
    if datos["sector"] not in SECTOR_ETIQUETA:
        errores.append("sector")
    if datos["provincia"] not in PROVINCIAS:
        errores.append("provincia")
    if not correo_valido(datos["correo"]):
        errores.append("correo")
    else:
        datos["correo"] = correo_valido(datos["correo"])
    if not datos["consentimiento"]:
        errores.append("consentimiento")
    return datos, errores


class Almacen:
    def __init__(self, ruta):
        self.ruta = ruta
        self._lock = threading.Lock()
        self._db = sqlite3.connect(ruta, check_same_thread=False)
        self._db.executescript(_ESQUEMA)
        self._db.commit()
        self._altas = []                        # horas de las últimas altas (tope por hora), solo en memoria

    def _fila(self, f):
        return dict(zip(_CAMPOS, f)) if f else None

    def apuntar(self, datos, ahora=None):
        """Guarda la solicitud. Devuelve (id, "nueva" | "actualizada" | "tope"). No valida: llamar antes a validar()."""
        ahora = time.time() if ahora is None else ahora
        with self._lock:
            self._altas = [t for t in self._altas if ahora - t < 3600]
            if len(self._altas) >= ALTAS_MAX_HORA:
                return None, "tope"
            self._altas.append(ahora)
            fila = self._db.execute("SELECT id FROM solicitudes WHERE correo=? AND empresa=?",
                                    (datos["correo"], datos["empresa"])).fetchone()
            if fila:
                self._db.execute("UPDATE solicitudes SET sector=?, provincia=?, alta=?, consentimiento=?, "
                                 "consentimiento_ts=? WHERE id=?",
                                 (datos["sector"], datos["provincia"], ahora, CONSENTIMIENTO_VERSION, ahora, fila[0]))
                self._db.commit()
                return fila[0], "actualizada"
            cur = self._db.execute(
                "INSERT INTO solicitudes (alta, empresa, sector, provincia, correo, consentimiento, consentimiento_ts) "
                "VALUES (?,?,?,?,?,?,?)", (ahora, datos["empresa"], datos["sector"], datos["provincia"],
                                           datos["correo"], CONSENTIMIENTO_VERSION, ahora))
            self._db.commit()
            return cur.lastrowid, "nueva"

    def solicitud(self, sid):
        with self._lock:
            return self._fila(self._db.execute(f"SELECT {', '.join(_CAMPOS)} FROM solicitudes WHERE id=?",
                                               (sid,)).fetchone())

    def lista(self, limite=1000):
        with self._lock:
            filas = self._db.execute(f"SELECT {', '.join(_CAMPOS)} FROM solicitudes ORDER BY alta DESC LIMIT ?",
                                     (limite,)).fetchall()
        return [self._fila(f) for f in filas]

    def resumen(self):
        with self._lock:
            filas = self._db.execute("SELECT estado, count(*) FROM solicitudes GROUP BY estado").fetchall()
        return dict(filas)

    def poner_estado(self, sid, estado, ahora=None):
        if estado not in ("espera", "piloto"):
            return False
        ahora = time.time() if ahora is None else ahora
        with self._lock:
            cur = self._db.execute("UPDATE solicitudes SET estado=?, piloto_desde=? WHERE id=?",
                                   (estado, ahora if estado == "piloto" else None, sid))
            self._db.commit()
            return cur.rowcount > 0

    def borrar(self, sid):
        with self._lock:
            cur = self._db.execute("DELETE FROM solicitudes WHERE id=?", (sid,))
            self._db.commit()
            return cur.rowcount > 0

    def correos_piloto(self):
        with self._lock:
            return frozenset(c for (c,) in self._db.execute(
                "SELECT DISTINCT correo FROM solicitudes WHERE estado='piloto'").fetchall())

    def es_piloto(self, correo):
        correo = correo_valido(correo)
        if not correo:
            return False
        with self._lock:
            return self._db.execute("SELECT 1 FROM solicitudes WHERE correo=? AND estado='piloto' LIMIT 1",
                                    (correo,)).fetchone() is not None

    def limpiar(self, ahora=None):
        """Borra las solicitudes que llevan más de 12 meses en espera. Devuelve cuántas."""
        ahora = time.time() if ahora is None else ahora
        with self._lock:
            cur = self._db.execute("DELETE FROM solicitudes WHERE estado='espera' AND alta < ?",
                                   (ahora - CONSERVACION_S,))
            self._db.commit()
            return cur.rowcount
