# encoding: utf-8
"""
Informe gratis de contratación pública para empresas (09-12-2026, encargo de César). Almacén y reglas; la web (app.py)
pone el formulario de /informe-gratis, los correos (confirmación, «recibido» y el aviso a César), las páginas de
confirmar y de baja, el panel /admin/revision/interesados y el apartado de la política de privacidad.

Los datos van en un fichero PROPIO (informe_gratis.db, en DATA_DIR: /var/data en Render), nunca en el repositorio ni en
cache.db (que se descarga en GitHub Actions y se copia a otro repositorio).

Qué se guarda: nombre, empresa, correo, provincia, sector y/o CPV principal, el comentario (si lo hay), el idioma, las
fechas (alta, confirmación, informe enviado) y, de cada casilla marcada, la fecha y el TEXTO EXACTO que se aceptó
(prueba del consentimiento, art. 7.1 RGPD). La dirección IP NO se guarda: el límite por IP va solo en memoria y con
una huella que cambia en cada arranque.

Reglas:
  - Sin la casilla de privacidad (la 1) no se guarda nada. La 2 (aviso del servicio) es opcional y va aparte.
  - Doble confirmación: la solicitud nace «pendiente»; hasta que se pulsa el enlace del correo no se avisa a César ni
    se envía nada más. Las pendientes se borran solas a los 7 días.
  - Conservación: 12 meses desde la confirmación; después se borra la fila entera.
  - Baja = borrar la fila entera (enlace de un clic en cada correo, o desde el panel a petición).
  - Contra robots: campo trampa, como mucho ALTAS_MAX_IP_HORA solicitudes por IP y hora, ALTAS_MAX_HORA en total, y
    no se repite el correo de confirmación a la misma dirección antes de REENVIO_ESPERA_S.
  - Los enlaces de los correos van firmados con una clave que se genera sola y vive en informe_gratis.db.
"""
import collections
import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time

try:
    from . import lista_espera as _LE
except ImportError:
    import lista_espera as _LE

RUTA = "/informe-gratis"
TEXTO_VERSION = "2026-12-09"
PENDIENTE_CADUCA_S = 7 * 86400
CONSERVACION_S = 365 * 86400
REENVIO_ESPERA_S = 600
ALTAS_MAX_HORA = 30
ALTAS_MAX_IP_HORA = 5
MAX_NOMBRE = 80
MAX_EMPRESA = 120
MAX_COMENTARIO = 1000

# Los mismos sectores y provincias que la lista de espera y la plantilla de informes de muestra.
SECTORES = _LE.SECTORES
SECTOR_ETIQUETA = _LE.SECTOR_ETIQUETA
PROVINCIAS = _LE.PROVINCIAS

_RE_CPV = re.compile(r"\d{2,8}(?:-\d)?")
_CAMPOS = ("id", "creado", "nombre", "empresa", "correo", "provincia", "sector", "cpv", "comentario", "idioma",
           "estado", "confirmado", "informe_enviado", "privacidad_texto", "privacidad_ts", "aviso_servicio",
           "aviso_texto", "aviso_ts", "ultimo_correo", "informe_estado", "informe_nota", "informe_ts")
_ESQUEMA = """
CREATE TABLE IF NOT EXISTS ajustes (clave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE IF NOT EXISTS solicitudes (
    id INTEGER PRIMARY KEY AUTOINCREMENT, creado REAL NOT NULL, nombre TEXT NOT NULL, empresa TEXT NOT NULL,
    correo TEXT NOT NULL, provincia TEXT NOT NULL, sector TEXT NOT NULL DEFAULT '', cpv TEXT NOT NULL DEFAULT '',
    comentario TEXT NOT NULL DEFAULT '', idioma TEXT NOT NULL DEFAULT 'es', estado TEXT NOT NULL DEFAULT 'pendiente',
    confirmado REAL, informe_enviado REAL, privacidad_texto TEXT NOT NULL, privacidad_ts REAL NOT NULL,
    aviso_servicio INTEGER NOT NULL DEFAULT 0, aviso_texto TEXT, aviso_ts REAL, ultimo_correo REAL);
CREATE INDEX IF NOT EXISTS idx_ig_correo ON solicitudes (correo);
CREATE TABLE IF NOT EXISTS envios (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, clase TEXT NOT NULL, solicitud_id INTEGER,
    codigo INTEGER, detalle TEXT);
"""


def correo_valido(correo):
    return _LE.correo_valido(correo)


def correo_tapado(correo):
    return _LE.correo_tapado(correo)


def _limpio(txt, maximo):
    return " ".join(str(txt or "").replace("\x00", "").split())[:maximo]


def validar(params, idioma_valido=("es",)):
    """(datos, errores). `params` es lo de parse_qs (listas) o un dict de textos. `errores`: lista de claves de campo
    (empresa, correo, provincia, sector, cpv, privacidad). Si llega relleno el campo trampa «web» (oculto a las
    personas), datos["trampa"] = True y quien llame no debe guardar ni enviar nada."""
    def p(k):
        v = params.get(k, "")
        return (v[0] if isinstance(v, list) and v else v if isinstance(v, str) else "") or ""
    cpv = p("cpv").strip().replace(" ", "")
    datos = {"nombre": _limpio(p("nombre"), MAX_NOMBRE), "empresa": _limpio(p("empresa"), MAX_EMPRESA),
             "correo": p("correo").strip()[:120], "provincia": _limpio(p("provincia"), 40),
             "sector": p("sector").strip(), "cpv": cpv[:10], "comentario": _limpio(p("comentario"), MAX_COMENTARIO),
             "privacidad": p("privacidad") == "si", "aviso_servicio": p("aviso_servicio") == "si",
             "idioma": p("idioma") if p("idioma") in idioma_valido else "es", "trampa": bool(p("web").strip())}
    errores = []                                          # el nombre es opcional (26-12-2026: menos campos)
    if len(datos["empresa"]) < 2:
        errores.append("empresa")
    if not correo_valido(datos["correo"]):
        errores.append("correo")
    else:
        datos["correo"] = correo_valido(datos["correo"])
    if datos["provincia"] not in PROVINCIAS:
        errores.append("provincia")
    if datos["cpv"] and not _RE_CPV.fullmatch(datos["cpv"]):
        errores.append("cpv")
    if datos["sector"] and datos["sector"] not in SECTOR_ETIQUETA:
        errores.append("sector")
    elif not datos["sector"] and not datos["cpv"]:
        errores.append("sector")                      # hace falta uno de los dos: sector de la lista o CPV
    if not datos["privacidad"]:
        errores.append("privacidad")
    return datos, errores


class Almacen:
    def __init__(self, ruta):
        self.ruta = ruta
        self.lock = threading.RLock()
        self.db = sqlite3.connect(ruta, check_same_thread=False, timeout=30)
        with self.lock:
            self.db.executescript(_ESQUEMA)
            # 10-12-2026: el informe se genera solo al confirmar (informe_gratis_auto.py) y espera a César en el panel
            for col in ("informe_estado TEXT NOT NULL DEFAULT ''", "informe_nota TEXT NOT NULL DEFAULT ''",
                        "informe_ts REAL"):
                try:
                    self.db.execute(f"ALTER TABLE solicitudes ADD COLUMN {col}")
                except sqlite3.OperationalError:
                    pass
            if not self._ajuste("clave_firma"):
                self.db.execute("INSERT INTO ajustes VALUES ('clave_firma', ?)", (secrets.token_hex(32),))
            self.db.commit()
        self._clave = self._ajuste("clave_firma").encode()
        self._sal_ip = secrets.token_bytes(16)           # cambia en cada arranque: la huella no sirve fuera de él
        self._altas = collections.deque()                # horas de las últimas altas (tope global), solo en memoria
        self._altas_ip = {}                              # huella de IP -> deque de horas, solo en memoria

    def _ajuste(self, clave):
        fila = self.db.execute("SELECT valor FROM ajustes WHERE clave=?", (clave,)).fetchone()
        return fila[0] if fila else ""

    # ── firmas de los enlaces ───────────────────────────────────────────────────────────────────────────────────
    def firma(self, accion, identificador):
        return hmac.new(self._clave, f"{accion}|{int(identificador)}".encode(), hashlib.sha256).hexdigest()[:32]

    def firma_valida(self, accion, identificador, firma):
        try:
            return hmac.compare_digest((firma or "").encode(), self.firma(accion, identificador).encode())
        except (TypeError, ValueError):
            return False

    # ── altas ───────────────────────────────────────────────────────────────────────────────────────────────────
    def _huella_ip(self, ip):
        return hashlib.sha256(self._sal_ip + (ip or "").encode()).hexdigest()[:16]

    def _cupo(self, ip, ahora):
        """True si cabe otra alta (y la anota). Topes: por IP y en total, en la última hora."""
        while self._altas and ahora - self._altas[0] > 3600:
            self._altas.popleft()
        if len(self._altas) >= ALTAS_MAX_HORA:
            return "tope"
        h = self._huella_ip(ip)
        cola = self._altas_ip.setdefault(h, collections.deque())
        while cola and ahora - cola[0] > 3600:
            cola.popleft()
        if len(cola) >= ALTAS_MAX_IP_HORA:
            return "tope_ip"
        cola.append(ahora)
        self._altas.append(ahora)
        if len(self._altas_ip) > 5000:                   # que la tabla en memoria no crezca sin fin
            for k in [k for k, c in self._altas_ip.items() if not c or ahora - c[-1] > 3600]:
                del self._altas_ip[k]
        return ""

    def alta(self, datos, privacidad_texto, aviso_texto, ip="", ahora=None):
        """Guarda una solicitud pendiente de confirmar. Devuelve (solicitud | None, motivo):
        "nueva" (enviar el correo de confirmación), "repetida" (había otra pendiente con ese correo: se actualiza y se
        vuelve a enviar), "espera" (actualizada, pero el último correo salió hace menos de REENVIO_ESPERA_S: no se
        reenvía), "tope" o "tope_ip" (no se guarda nada). No valida: llamar antes a validar()."""
        ahora = time.time() if ahora is None else ahora
        with self.lock:
            motivo = self._cupo(ip, ahora)
            if motivo:
                return None, motivo
            campos = (datos["nombre"], datos["empresa"], datos["provincia"], datos["sector"], datos["cpv"],
                      datos["comentario"], datos.get("idioma", "es"), privacidad_texto, ahora,
                      1 if datos["aviso_servicio"] else 0, aviso_texto if datos["aviso_servicio"] else None,
                      ahora if datos["aviso_servicio"] else None)
            fila = self.db.execute("SELECT id, ultimo_correo FROM solicitudes WHERE correo=? AND estado='pendiente' "
                                   "ORDER BY id DESC LIMIT 1", (datos["correo"],)).fetchone()
            if fila:
                self.db.execute("UPDATE solicitudes SET nombre=?, empresa=?, provincia=?, sector=?, cpv=?, comentario=?, "
                                "idioma=?, privacidad_texto=?, privacidad_ts=?, aviso_servicio=?, aviso_texto=?, "
                                "aviso_ts=?, creado=? WHERE id=?", campos + (ahora, fila[0]))
                self.db.commit()
                sid = fila[0]
                motivo = "espera" if fila[1] and ahora - fila[1] < REENVIO_ESPERA_S else "repetida"
            else:
                cur = self.db.execute(
                    "INSERT INTO solicitudes (nombre, empresa, provincia, sector, cpv, comentario, idioma, "
                    "privacidad_texto, privacidad_ts, aviso_servicio, aviso_texto, aviso_ts, creado, correo) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", campos + (ahora, datos["correo"]))
                self.db.commit()
                sid, motivo = cur.lastrowid, "nueva"
            return self._solicitud(sid), motivo

    def anotar_correo(self, sid, ahora=None):
        with self.lock:
            self.db.execute("UPDATE solicitudes SET ultimo_correo=? WHERE id=?",
                            (time.time() if ahora is None else ahora, sid))
            self.db.commit()

    # ── confirmación, informe enviado y baja ─────────────────────────────────────────────────────────────────────
    def confirmar(self, sid, ahora=None):
        """Confirma la dirección. Devuelve (solicitud, ya_estaba) o (None, False) si no existe o ha caducado."""
        ahora = time.time() if ahora is None else ahora
        with self.lock:
            s = self._solicitud(sid)
            if not s:
                return None, False
            if s["estado"] != "pendiente":
                return s, True
            if ahora - s["creado"] > PENDIENTE_CADUCA_S:
                return None, False
            self.db.execute("UPDATE solicitudes SET estado='confirmada', confirmado=? WHERE id=?", (ahora, sid))
            self.db.commit()
            return self._solicitud(sid), False

    def marcar_enviado(self, sid, enviado=True, ahora=None):
        ahora = time.time() if ahora is None else ahora
        with self.lock:
            cur = self.db.execute("UPDATE solicitudes SET informe_enviado=? WHERE id=? AND estado='confirmada'",
                                  (ahora if enviado else None, sid))
            self.db.commit()
            return cur.rowcount > 0

    # ── informe generado solo (10-12-2026) ──────────────────────────────────────────────────────────────────────
    def poner_informe(self, sid, estado, nota="", ahora=None):
        """Anota el estado del informe (ver informe_gratis_auto). Solo en solicitudes confirmadas y nunca pisa
        «enviado». Devuelve True si cambió."""
        with self.lock:
            cur = self.db.execute(
                "UPDATE solicitudes SET informe_estado=?, informe_nota=?, informe_ts=? WHERE id=? AND "
                "estado='confirmada' AND informe_estado NOT IN ('enviado', 'enviando')",
                (estado, str(nota or "")[:300], time.time() if ahora is None else ahora, sid))
            self.db.commit()
            return cur.rowcount > 0

    def tomar_para_enviar(self, sid):
        """Paso previo al envío del informe: lo pasa a «enviando» SOLO si está confirmada, sin enviar y con el informe
        hecho («pendiente_revisar» o «revisar_a_mano»). Así dos clics seguidos no mandan dos correos. Devuelve el
        estado que tenía (para devolverlo si el envío falla) o "" si no se puede enviar."""
        with self.lock:
            s = self._solicitud(sid)
            if (not s or s["estado"] != "confirmada" or s["informe_enviado"]
                    or s["informe_estado"] not in ("pendiente_revisar", "revisar_a_mano")):
                return ""
            self.db.execute("UPDATE solicitudes SET informe_estado='enviando' WHERE id=?", (sid,))
            self.db.commit()
            return s["informe_estado"]

    def informe_enviado(self, sid, ahora=None):
        ahora = time.time() if ahora is None else ahora
        with self.lock:
            self.db.execute("UPDATE solicitudes SET informe_estado='enviado', informe_enviado=?, informe_ts=? "
                            "WHERE id=?", (ahora, ahora, sid))
            self.db.commit()

    def devolver_estado(self, sid, estado):
        """Si el envío falla, la solicitud vuelve al estado que tenía (se puede volver a pulsar «Enviar»)."""
        with self.lock:
            self.db.execute("UPDATE solicitudes SET informe_estado=? WHERE id=? AND informe_estado='enviando'",
                            (estado, sid))
            self.db.commit()

    def ids(self):
        with self.lock:
            return {r[0] for r in self.db.execute("SELECT id FROM solicitudes")}

    def borrar(self, sid):
        with self.lock:
            cur = self.db.execute("DELETE FROM solicitudes WHERE id=?", (sid,))
            self.db.commit()
            return cur.rowcount > 0

    # ── consultas ───────────────────────────────────────────────────────────────────────────────────────────────
    def _solicitud(self, sid):
        f = self.db.execute(f"SELECT {', '.join(_CAMPOS)} FROM solicitudes WHERE id=?", (sid,)).fetchone()
        return dict(zip(_CAMPOS, f)) if f else None

    def solicitud(self, sid):
        with self.lock:
            return self._solicitud(sid)

    def lista(self, limite=2000):
        with self.lock:
            filas = self.db.execute(f"SELECT {', '.join(_CAMPOS)} FROM solicitudes ORDER BY creado DESC LIMIT ?",
                                    (limite,)).fetchall()
        return [dict(zip(_CAMPOS, f)) for f in filas]

    def resumen(self):
        with self.lock:
            r = dict(self.db.execute("SELECT estado, count(*) FROM solicitudes GROUP BY estado").fetchall())
            r["informe_enviado"] = self.db.execute(
                "SELECT count(*) FROM solicitudes WHERE informe_enviado IS NOT NULL").fetchone()[0]
            r["aviso_servicio"] = self.db.execute(
                "SELECT count(*) FROM solicitudes WHERE aviso_servicio=1 AND estado='confirmada'").fetchone()[0]
        return r

    # ── registro de envíos (sin la dirección) ───────────────────────────────────────────────────────────────────
    def registrar_envio(self, clase, sid, codigo, detalle="", ahora=None):
        with self.lock:
            self.db.execute("INSERT INTO envios (ts, clase, solicitud_id, codigo, detalle) VALUES (?,?,?,?,?)",
                            (time.time() if ahora is None else ahora, clase, sid, codigo, str(detalle or "")[:200]))
            self.db.execute("DELETE FROM envios WHERE id <= (SELECT max(id) FROM envios) - 1000")
            self.db.commit()

    def envios(self, limite=50):
        with self.lock:
            filas = self.db.execute("SELECT ts, clase, solicitud_id, codigo, detalle FROM envios ORDER BY id DESC "
                                    "LIMIT ?", (limite,)).fetchall()
        return [dict(zip(("ts", "clase", "solicitud_id", "codigo", "detalle"), f)) for f in filas]

    # ── limpieza ────────────────────────────────────────────────────────────────────────────────────────────────
    def limpiar(self, ahora=None):
        """Borra las pendientes de más de 7 días y las confirmadas de más de 12 meses. Devuelve {pendientes, viejas}."""
        ahora = time.time() if ahora is None else ahora
        with self.lock:
            a = self.db.execute("DELETE FROM solicitudes WHERE estado='pendiente' AND creado < ?",
                                (ahora - PENDIENTE_CADUCA_S,)).rowcount
            b = self.db.execute("DELETE FROM solicitudes WHERE estado='confirmada' AND confirmado < ?",
                                (ahora - CONSERVACION_S,)).rowcount
            self.db.execute("DELETE FROM envios WHERE ts < ?", (ahora - CONSERVACION_S,))
            self.db.commit()
        return {"pendientes": a, "viejas": b}


# ── exportar ─────────────────────────────────────────────────────────────────────────────────────────────────────
_COLUMNAS_CSV = (("id", "id"), ("estado", "estado"), ("alta_utc", "creado"), ("confirmado_utc", "confirmado"),
                 ("informe_enviado_utc", "informe_enviado"), ("nombre", "nombre"), ("empresa", "empresa"),
                 ("correo", "correo"), ("provincia", "provincia"), ("sector", "sector"), ("cpv", "cpv"),
                 ("comentario", "comentario"), ("idioma", "idioma"), ("privacidad_utc", "privacidad_ts"),
                 ("privacidad_texto", "privacidad_texto"), ("aviso_servicio", "aviso_servicio"),
                 ("aviso_utc", "aviso_ts"), ("aviso_texto", "aviso_texto"))


def _celda(v):
    """Texto seguro para una hoja de cálculo: entre comillas y sin fórmulas (una celda que empieza por = + - @ se
    abriría en Excel como fórmula)."""
    v = "" if v is None else str(v)
    if v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        v = "'" + v
    return '"' + v.replace('"', '""') + '"'


def csv_texto(filas):
    """CSV separado por «;» (lo que espera Excel en español), con BOM para que abra bien los acentos. Horas en UTC."""
    fecha = lambda ts: time.strftime("%Y-%m-%d %H:%M", time.gmtime(ts)) if ts else ""
    lineas = [";".join(c for c, _ in _COLUMNAS_CSV)]
    for f in filas:
        valores = []
        for col, campo in _COLUMNAS_CSV:
            v = f.get(campo)
            if col.endswith("_utc"):
                v = fecha(v)
            elif campo == "sector":
                v = SECTOR_ETIQUETA.get(v, v)
            elif campo == "aviso_servicio":
                v = "sí" if v else "no"
            valores.append(_celda(v))
        lineas.append(";".join(valores))
    return "﻿" + "\r\n".join(lineas) + "\r\n"
