# encoding: utf-8
"""Reglas de importes R1-R8 de los contratos formales (07-12-2026, aprobadas por César el 07-12).

Qué cifra SUMA como gasto de un ayuntamiento (o entidad) y de una empresa, y qué se enseña aparte. Lo guardado no
cambia: las reglas se aplican al LEER para enseñar o calcular (app._sin_fallidas, como las licitaciones que no
llegaron a contrato del #107), y al guardar se deshacen (app._con_fallidas).

  R1  Ventas y cesiones de bienes municipales (tipo «Patrimonial», código 50 de PLACE, o el título lo dice:
      enajenación, venta, cesión onerosa, derecho de superficie, concesión demanial...). Es dinero que COBRA el
      ayuntamiento: va al bloque «Ingresos del ayuntamiento por ventas y cesiones» y no suma al gasto. Las compras de
      inmuebles y los alquileres en los que la administración es la inquilina («Patrimonial» también) sí suman, y
      también la «venta de entradas, billetes o abonos»: es un servicio que paga el ayuntamiento (Arroyomolinos).
  R2  Acuerdos marco y sistemas dinámicos al crearse (código 1 o 2 de PLACE; sin código, el título dice «acuerdo
      marco», «homologación» o «sistema dinámico» y no dice «basado», «derivado», «en base a»...). Su importe es un
      techo: se enseña como «techo de gasto» y no suma. Los contratos basados en ellos (códigos 3 y 4) sí suman.
  R3  Concesiones (tipos 21, 22, 31 y 32 de PLACE) cuyo importe es el valor estimado, es decir, lo que facturará el
      concesionario a los usuarios, y sin un presupuesto distinto que pague el ayuntamiento: bloque aparte, no suman.
  R4  Varias adjudicatarias y PLACE no dice cuánto lleva cada una (el importe es el presupuesto entero): el total
      sí suma en el ayuntamiento, pero no se atribuye a la primera empresa: se enseña como «Varias empresas» y no
      cuenta en la ficha ni en el ranking de ninguna. Si se sabe el presupuesto de cada lote, se reparte por lote al
      leer el XML (app._entry_to_contratos), y entonces ya no hay nada que hacer aquí.
  R5  El mismo contrato publicado con otro enlace (mismo objeto, mismo importe al céntimo, misma empresa y mismo
      expediente, sin contar «Fase N»; si a uno le falta el expediente, la misma fecha) se cuenta una vez: se queda
      el más antiguo. Dos expedientes distintos nunca son el mismo contrato.
  R6  Prórrogas publicadas aparte: suman (son gasto de más), con la etiqueta «prórroga».
  R7  Adhesiones a contratos de centrales de compras (acuerdos marco, contratos derivados, federaciones, diputaciones)
      cuyo importe es el presupuesto del contrato entero al que se adhiere la entidad, no lo que le toca a ella: el
      título dice «adhesión» y nombra el contrato de la central, el importe es un presupuesto (no una adjudicación a la
      entidad) y no es una «adhesión específica» (en la que la entidad tramita su propio contrato con su propio
      importe). Como R2: es un techo, se enseña aparte y no suma (añadida el 07-12-2026 por el caso de Capdepera:
      62,5 M€ del contrato derivado de electricidad de toda la federación).
  R8  Adhesión publicada por lotes con el MISMO importe en todos ellos (expediente «X», «X-Lot 2», «X-Lot 3»...):
      ese importe es lo que le toca a la entidad, repetido en cada lote. Cuenta UNA vez como gasto (el primer lote) y
      los demás van al bloque de lotes repetidos (caso de Maó, 07-12-2026). Una adhesión sin lotes sigue en R7.

Índice de Transparencia (opción B, decisión de César del 07-12-2026): mide si se publica, no cuánto se gasta, así que
solo quita los repetidos con otro enlace (R5); el resto de bloques cuenta como contrato publicado y R4 no borra la
empresa (ver contratos_indice).

Los códigos de PLACE (tipo_place, sistema_place, valor_estimado_num, presupuesto_licitacion_num, n_adjudicatarios)
los guarda app._entry_to_contratos en lo nuevo y los rellena en lo ya guardado app._aplicar_tipos_place con el fichero
de generar_tipos_contrato_place.py. Sin código (otras fuentes, o licitaciones anteriores a los ZIP), solo valen las
reglas por el título, que son más prudentes.

Sin dependencias de la app: prueba en prueba_reglas_importes.py, con datos inventados y sin red."""
import re
import unicodedata

# Bloques aparte (claves de la ficha leída para enseñar o calcular)
VENTAS_CESIONES = "ventas_cesiones"              # R1
TECHOS_ACUERDO_MARCO = "techos_acuerdo_marco"    # R2
CONCESIONES_FACTURACION = "concesiones_facturacion"  # R3
REPETIDOS_OTRO_ENLACE = "repetidos_otro_enlace"  # R5
ADHESIONES_CENTRALES = "adhesiones_centrales"    # R7
LOTES_IMPORTE_REPETIDO = "lotes_importe_repetido"  # R8
BLOQUES_APARTE = (VENTAS_CESIONES, TECHOS_ACUERDO_MARCO, CONCESIONES_FACTURACION, REPETIDOS_OTRO_ENLACE,
                  ADHESIONES_CENTRALES, LOTES_IMPORTE_REPETIDO)
# Bloques que no son un contrato más (el mismo contrato u otro lote con el mismo importe): fuera también del índice de
# empresas; en la ficha, una línea de nota en lugar de una tabla
BLOQUES_REPETICION = (REPETIDOS_OTRO_ENLACE, LOTES_IMPORTE_REPETIDO)

VARIAS_EMPRESAS = "Varias empresas"              # R4: lo que se enseña en lugar de la primera adjudicataria
CLAVE_ORIGINAL_R4 = "_r4"                        # en la copia leída: empresa, nif, directivo y cargo guardados
CLAVE_PRORROGA = "_prorroga"                     # en la copia leída: R6
CLAVES_DE_LECTURA = (CLAVE_ORIGINAL_R4, CLAVE_PRORROGA)

TIPOS_GASTO = {"1", "2", "3"}                    # suministros, servicios, obras
TIPOS_CONCESION = {"21", "22", "31", "32"}
TIPO_PATRIMONIAL = "50"
SISTEMAS_TECHO = {"1", "2"}                      # acuerdo marco, sistema dinámico (al crearse)
SISTEMAS_BASADOS = {"3", "4"}
MARGEN_VALOR_ESTIMADO = 0.01                     # R3: el importe es el valor estimado (±1 %)


def normal(s):
    """Minúsculas, sin tildes ni signos, espacios simples."""
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode("ascii").lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


# Comienzo habitual de un título antes del objeto («Contrato de», «Expediente para la», «Procedimiento abierto de»...)
_INICIO = r"^(?:(?:contrato|contracte|expediente|expedient|procedimiento|procediment|licitacion|licitacio|subasta|concurso)\s+(?:\w+\s+){0,2}?(?:de|del|para|per)\s+(?:la\s+|el\s+|les\s+|los\s+|las\s+)?)?(?:la\s+|el\s+)?"
_RE_VENTA_CESION = re.compile(
    _INICIO + r"(?:enajenacion|alienacio|venta|venda|cesion onerosa|cessio onerosa|cesion de uso onerosa"
    r"|(?:constitucion|constitucio)\s+(?:de\s+|d\s+)?(?:un\s+)?(?:derecho|dret)\s+(?:de\s+)?superficie"
    r"|(?:derecho|dret)\s+de\s+superficie|concesion demanial|concessio demanial"
    r"|otorgamiento de (?:una |la )?concesion demanial|adjudicacion de (?:la )?concesion demanial)\b")
# Dentro de «Patrimonial» (código 50) también van las COMPRAS de inmuebles y los alquileres en los que la
# administración es la INQUILINA: eso sí es gasto (medido el 07-12-2026: «Adquisición de 53 viviendas...», «Arrendamiento
# de un inmueble para oficinas de la Diputación...»). Se reconocen por el título y suman.
_RE_GASTO_PATRIMONIAL = re.compile(
    _INICIO + r"(?:adquisicion|adquisicio|compra|adquirir|erosketa)\b"
    r"|\b(?:arrendamiento|alquiler|arrendament|lloguer)\b.*\b(?:para|destinad\w*|con destino|per a)\b.*"
    r"\b(?:oficinas?|sede|dependencias|archivo|almacen|deposito|uso municipal|servicios? municipal\w*"
    r"|aparcamiento publico|policia|juzgado|centro de salud|centro social|escuela|colegio|biblioteca"
    r"|vivienda social|realojo|ubicar|albergar|instalar (?:el|la|los|las) (?:servicio|oficina|sede))\b")
# «Homologación» solo cuando es de proveedores (no el certificado de homologación de un vehículo, 07-12-2026)
_RE_TECHO = re.compile(r"\b(?:acuerdo marco|acuerdos marco|acord marc|acords marc|esparru akordio"
                       r"|(?:acuerdo|acord|sistema|procedimiento|procediment|expediente) de homologacion?"
                       r"|homologacion de (?:proveedores|empresas|profesionales|servicios|suministradores)"
                       r"|homologacio de (?:proveidors|empreses|professionals|serveis)"
                       r"|sistema dinamico|sistema dinamic)\b")
# Por el título solo es el acuerdo AL CREARSE si el título EMPIEZA por él (tras un número de expediente o «Contrato
# de...»): «Acuerdo marco para...». Si lo nombra después («Asfaltado de la avenida X - acuerdo marco 2021», «Lote 2
# ampliación de acera Acuerdo Marco 2024-2026»), es una obra o un encargo DENTRO del acuerdo (revisión a mano de
# Navarra, 07-12-2026).
_RE_TECHO_AL_INICIO = re.compile(r"^(?:\S*\d\S*\s+){0,3}" + _INICIO[1:] + r"(?:" + _RE_TECHO.pattern + r")")
_RE_BASADO = re.compile(r"\b(?:basado|basada|basados|basadas|basat|basats|bassat|basada|derivado|derivada|derivat|derivats"
                        r"|en base a|en base al|al amparo|a l empara|adhesion|adhesio|lote derivado"
                        r"|contrato especifico|contracte especific|invitacion|segunda licitacion"
                        # Revisión a mano del 07-12-2026 (Cataluña y Navarra, sin códigos de PLACE): el contrato de la
                        # entidad DENTRO de un acuerdo marco ajeno o un encargo del acuerdo, con su propio importe
                        r"|mitjancant|mediante|a traves|en el marco|en el ambit|encargo|encarrec|encargos"
                        r"|destinacio a les entitats locals|destino a las entidades locales|entitats locals de catalunya"
                        r"|destinacio als ens locals|destino a los entes locales"
                        r"|acm|ccdl|localret|no inclos|no incluido|no incluidos|fuera del"
                        # número de expediente de un acuerdo marco de la ACM o del CCDL: «(Exp. 2019.08)»
                        r"|exp 20\d\d \d\d)\b")
_RE_ADHESION = re.compile(r"\b(?:adhesion|adhesio|adhesiones|adhesions|adherirse|adherir se)\b")
_RE_CONTRATO_CENTRAL = re.compile(
    r"\b(?:centrale?s? de (?:compras|compres|contratacion|contractacio)|femp|felib|fmc|federacio|federacion"
    r"|acuerdos? marco|acords? marc|convenio marco|conveni marc|contrato derivado|contracte derivat|derivado|derivat"
    r"|sistema dinamico|sistema dinamic|contratacion centralizada|contractacio centralitzada|diputacion|diputacio)\b")
_RE_ADHESION_ESPECIFICA = re.compile(r"\b(?:adhesion|adhesio) especific")
# «Venta de entradas, billetes o abonos»: es el servicio de venderlas, que PAGA el ayuntamiento (revisión del
# 07-12-2026, Arroyomolinos: «Venta de entradas mediante gestión multicanal»), no una venta de bienes
# Solo si el título EMPIEZA por ello: «Autorización para la explotación de un quiosco y venta de tickets» sigue siendo una
# autorización demanial (Chiclana, medido el 07-12-2026)
_RE_VENTA_ENTRADAS = re.compile(_INICIO + r"(?:(?:servicio|servei|gestion|gestio)\s+(?:de\s+|d\s+)?(?:la\s+)?)?"
                                r"(?:venta|venda|vendes|ventas)\s+(?:de\s+|d\s+)?(?:las\s+|los\s+|les\s+|els\s+)?"
                                r"(?:entradas|entrades|billetes|bitllets|abonos|abonaments|tickets|tiquets|localidades"
                                r"|localitats)\b")
_RE_LOTE = re.compile(r"\s+(?:lot|lote|lots|lotes)\s*\d+$")
_RE_PRORROGA_TITULO = re.compile(r"\bprorroga\b|\bprorrogues\b|\bprorrogacion\b")
_RE_PRORROGA_EXPEDIENTE = re.compile(r"(?:^|[\s_/.\-])PRO\s?-?\d{1,2}$|PR[OÓ]RROGA", re.I)


def _f(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _importe(c):
    return _f(c.get("importe_num"))


def es_venta_cesion(c):
    """R1."""
    tipo = str(c.get("tipo_place") or "")
    if tipo in TIPOS_GASTO:
        return False
    t = normal(c.get("titulo"))
    if _RE_VENTA_ENTRADAS.search(t):
        return False                    # el servicio de vender entradas: gasto
    if _RE_GASTO_PATRIMONIAL.search(t) and not _RE_VENTA_CESION.search(t):
        return False                    # compra o alquiler como inquilina: gasto, aunque sea «Patrimonial»
    return tipo == TIPO_PATRIMONIAL or bool(_RE_VENTA_CESION.search(t))


def es_techo_acuerdo_marco(c):
    """R2."""
    sistema = str(c.get("sistema_place") or "")
    if sistema in SISTEMAS_TECHO:
        return True
    if sistema:                 # 0 (no aplica), 3 o 4 (basados): el código manda
        return False
    t = normal(c.get("titulo"))
    return bool(_RE_TECHO_AL_INICIO.search(t)) and not _RE_BASADO.search(t)


def es_concesion_facturacion(c):
    """R3."""
    if str(c.get("tipo_place") or "") not in TIPOS_CONCESION:
        return False
    ve, imp = _f(c.get("valor_estimado_num")), _importe(c)
    if ve <= 0 or imp <= 0 or abs(imp - ve) > MARGEN_VALOR_ESTIMADO * ve:
        return False
    pres = _f(c.get("presupuesto_licitacion_num"))
    return pres <= 0 or abs(pres - ve) <= MARGEN_VALOR_ESTIMADO * ve


def es_adhesion_central(c):
    """R7."""
    if c.get("importe_tipo") != "presupuesto" or _importe(c) <= 0:
        return False
    t = normal(c.get("titulo"))
    return (bool(_RE_ADHESION.search(t)) and bool(_RE_CONTRATO_CENTRAL.search(t))
            and not _RE_ADHESION_ESPECIFICA.search(t))


def bloque_aparte(c):
    """El bloque al que va el contrato por R1, R2, R7 o R3 (en ese orden), o "" si suma como gasto."""
    if es_venta_cesion(c):
        return VENTAS_CESIONES
    if es_techo_acuerdo_marco(c):
        return TECHOS_ACUERDO_MARCO
    if es_adhesion_central(c):
        return ADHESIONES_CENTRALES
    if es_concesion_facturacion(c):
        return CONCESIONES_FACTURACION
    return ""


def es_prorroga(c):
    """R6."""
    return bool(_RE_PRORROGA_TITULO.search(normal(c.get("titulo")))
                or _RE_PRORROGA_EXPEDIENTE.search(str(c.get("licitacion_id") or "").strip()))


def varias_sin_reparto(c):
    """R4: número de adjudicatarias si son varias y el importe es el presupuesto entero; si no, 0."""
    try:
        n = int(c.get("n_adjudicatarios") or 0)
    except (TypeError, ValueError):
        n = 0
    return n if n > 1 and c.get("importe_tipo") == "presupuesto" else 0


def _url_base(c):
    return str(c.get("url") or "").replace("&amp;", "&").split("#")[0]


def _clave_repeticion(c):
    """R5: (objeto, importe al céntimo, empresa) o None si no se puede comparar."""
    imp = _importe(c)
    titulo = normal(c.get("titulo"))
    empresa = str(c.get("nif") or "").strip().upper() or normal(c.get("empresa"))
    if imp <= 0 or len(titulo) < 12 or not empresa or empresa in ("no localizada", "desierto"):
        return None
    return (titulo[:120], round(imp * 100), empresa)


_RE_FASE = re.compile(r"\b(?:fase|fase n|fase num)\s*\d+\b")


# Fuentes cuyo licitacion_id no es un expediente: en la de Navarra es el código de la entidad (el mismo en todos los
# contratos de una ficha, medido el 07-12-2026 en las 236 fichas de Navarra)
_FUENTES_SIN_EXPEDIENTE = {"NAVARRA"}


def _expediente_base(c):
    """Expediente normalizado y sin «Fase N» (la PSCP publica las fases de un mismo contrato por separado)."""
    if str(c.get("fuente") or "").upper() in _FUENTES_SIN_EXPEDIENTE:
        return ""
    return " ".join(_RE_FASE.sub(" ", normal(c.get("licitacion_id"))).split())


def _mismo_contrato(a, b):
    """R5: además de la clave, el mismo expediente (sin «Fase N»). Con dos expedientes distintos NUNCA es el mismo
    contrato (medido el 07-12-2026: los basados de un acuerdo marco para varias entidades salen el mismo día, con el
    mismo título e importe y un expediente cada uno). Solo si a uno le falta el expediente, vale la misma fecha (o que
    a uno le falte la fecha)."""
    if _url_base(a) == _url_base(b):
        return False            # lotes o adjudicatarias de la misma licitación: no es una repetición
    ea, eb = _expediente_base(a), _expediente_base(b)
    if ea and eb:
        return ea == eb
    fa, fb = str(a.get("fecha") or "")[:10], str(b.get("fecha") or "")[:10]
    return not fa or not fb or fa == fb


def _expediente_sin_lote(c):
    """(expediente sin «-Lot N», True si lo tenía)."""
    e = normal(c.get("licitacion_id"))
    sin = _RE_LOTE.sub("", e)
    return sin, sin != e


def _lotes_adhesion(contratos, bloques):
    """R8: cambia `bloques` en su sitio. Las adhesiones de R7 del mismo expediente (sin «-Lot N») con el mismo importe
    al céntimo en TODOS sus registros, y al menos uno marcado como lote: el primero (el más antiguo y, a igual fecha,
    el primero de la ficha) suma y los demás van a LOTES_IMPORTE_REPETIDO."""
    grupos = {}
    for i, c in enumerate(contratos):
        if bloques[i] == ADHESIONES_CENTRALES:
            base, con_lote = _expediente_sin_lote(c)
            if base:
                grupos.setdefault(base, []).append((i, con_lote))
    for miembros in grupos.values():
        if len(miembros) < 2 or not any(con_lote for _, con_lote in miembros):
            continue
        if len({round(_importe(contratos[i]) * 100) for i, _ in miembros}) != 1:
            continue
        orden = sorted((i for i, _ in miembros), key=lambda i: (str(contratos[i].get("fecha") or "9999"), i))
        bloques[orden[0]] = ""
        for i in orden[1:]:
            bloques[i] = LOTES_IMPORTE_REPETIDO


def separar(contratos):
    """Aplica R1-R8 a los contratos de una ficha (que ya vienen sin las licitaciones fallidas). Devuelve un dict con
    "contratos" (los que suman, con R4 y R6 aplicados en COPIAS) y una lista por cada bloque de BLOQUES_APARTE.
    No modifica nada de lo recibido."""
    out = {"contratos": []}
    for b in BLOQUES_APARTE:
        out[b] = []
    bloques = [bloque_aparte(c) for c in contratos]
    _lotes_adhesion(contratos, bloques)
    prorrogas = [False if b else es_prorroga(c) for c, b in zip(contratos, bloques)]
    # R5: el más antiguo manda (los que no tienen fecha, detrás); el orden de la ficha se respeta en la salida
    candidatos = [i for i in range(len(contratos)) if not bloques[i] and not prorrogas[i]]
    candidatos.sort(key=lambda i: (str(contratos[i].get("fecha") or "9999"), i))
    vistos, repetidos = {}, set()
    for i in candidatos:
        c = contratos[i]
        k = _clave_repeticion(c)
        if k is None:
            continue
        previos = vistos.setdefault(k, [])
        if any(_mismo_contrato(p, c) for p in previos):
            repetidos.add(i)
        else:
            previos.append(c)
    for i, c in enumerate(contratos):
        b = bloques[i]
        if b:
            out[b].append(c)
            continue
        if i in repetidos:
            out[REPETIDOS_OTRO_ENLACE].append(c)
            continue
        n = varias_sin_reparto(c)
        prorroga = prorrogas[i]
        if n or prorroga:
            c = dict(c)
            if n:
                c[CLAVE_ORIGINAL_R4] = {k: c.get(k) for k in ("empresa", "nif", "directivo", "cargo")}
                c.update(empresa=VARIAS_EMPRESAS, nif="", directivo="", cargo="")
            if prorroga:
                c[CLAVE_PRORROGA] = True
        out["contratos"].append(c)
    return out


def restaurar(c):
    """Lo contrario de lo que separar() cambia en un contrato (R4 y R6), para GUARDAR. Devuelve el mismo dict si no
    hay nada que deshacer."""
    if not isinstance(c, dict) or not any(k in c for k in CLAVES_DE_LECTURA):
        return c
    out = {k: v for k, v in c.items() if k not in CLAVES_DE_LECTURA}
    out.update(c.get(CLAVE_ORIGINAL_R4) or {})
    return out


def contratos_indice(d):
    """Contratos que cuentan para el Índice de Transparencia en una ficha ya leída con las reglas (app._sin_fallidas):
    opción B, decisión de César del 07-12-2026. El Índice mide si el ayuntamiento PUBLICA, no cuánto gasta: una venta,
    un techo de acuerdo marco o una concesión también son contratos publicados. Solo se quitan los repetidos con otro
    enlace (R5) y, con R4, la empresa vuelve a ser la publicada (para «adjudicatario» y «directivo»). Medido el 07-12
    sobre la copia del 05-11 con el #109: cambian 33 municipios, ninguno más de 0,6 puntos (con todas las reglas, 5.460
    y hasta 36 puntos en pueblos cuyo único contrato era una venta o el bar de la piscina)."""
    out = [restaurar(c) for c in d.get("contratos") or []]
    for b in BLOQUES_APARTE:
        if b != REPETIDOS_OTRO_ENLACE:
            out.extend(d.get(b) or [])
    return out


def suma(c):
    """Lo que suma un contrato suelto como gasto según R1-R3 y R7 (R5 y R8 necesitan la ficha entera: ver separar)."""
    return 0.0 if bloque_aparte(c) else _importe(c)
