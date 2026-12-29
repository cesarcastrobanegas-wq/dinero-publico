# encoding: utf-8
"""Particulares que venden, alquilan o ceden un inmueble a una administración (RGPD, 15-12-2026).

Cuando un ayuntamiento compra, alquila, expropia o permuta un inmueble, una finca o un terreno a una PERSONA FÍSICA,
el «adjudicatario» del contrato es un particular: no un autónomo que trabaja para la administración, sino alguien
que vende su casa o su solar. Su nombre, junto al precio y a veces a la dirección del inmueble, no aporta nada a la
transparencia del gasto que no aporte ya el contrato sin el nombre, y es un dato personal (art. 5.1.c RGPD,
minimización).

Regla (decisión de César, 15-12-2026): en esos contratos el adjudicatario se muestra como «Particular (persona
física)», sin nombre ni NIF, en todas las páginas, idiomas, rankings, buscador, informes y datos que se descargan; y
la dirección que pueda llevar el objeto («... sito en <calle> nº ...») se cambia por «[dirección omitida]».

Un contrato entra en la regla si:
  1. el objeto habla de comprar, adquirir, alquilar, arrendar, permutar, expropiar, ceder el uso o constituir una
     servidumbre / derecho de superficie / usufructo SOBRE un bien inmueble (inmueble, local, finca, solar, terreno,
     parcela, vivienda, casa, edificio, nave, piso, bajo, garaje, cochera, corral, pajar, bodega, huerto, era, monte,
     cueva, plaza de aparcamiento, «sito en», referencia catastral...), y
  2. el adjudicatario NO es claramente una persona jurídica: ni NIF de sociedad/entidad, ni forma jurídica (S.L.,
     S.A., cooperativa...), ni palabra de entidad (ayuntamiento, fundación, banco, parroquia...). Las comunidades de
     bienes y las herencias («Herederos de ...», NIF E) cuentan como particulares: su nombre es el de personas.

28-12-2026 (caso visto por César en un pueblo de Cáceres): entran también
  - ejidos, dehesas, montes, pastos, cotos y cortijos, y las formas en catalán («arrendament», «alienació», «finca»...);
  - lo que la administración VENDE o CEDE (regla R1 de reglas_importes: bloque «Ingresos por ventas y cesiones») si es
    un inmueble, un aprovechamiento del campo, la caza o una sepultura, lo diga como lo diga el título. Los negocios
    (bares, quioscos, puestos de mercado, atracciones...) NO: quien explota un bien público se sigue publicando.

29-12-2026 (caso visto en Almuñécar): también la concesión del USO PRIVATIVO DE UN VIAL (un trozo de calle o de camino
junto a una casa). Solo si el vial es lo que se cede: un quiosco, un bar o un puesto en la calle siguen a la vista.

Ni este módulo ni sus pruebas imprimen o guardan un nombre: solo recuentos. No importa la web (lo usan también los
generadores y enmascarar_nif.py).
"""
import hashlib
import re
import unicodedata

try:                                   # bajo gunicorn la app es un paquete («backend.app»)
    from . import reglas_importes as RIMP
except ImportError:
    import reglas_importes as RIMP

# Cambiar VERSION cuando cambie la regla: la web vuelve a repasar una vez todo lo guardado al arrancar
VERSION = "2026-12-29"
ETIQUETA = "Particular (persona física)"
# Traducciones (las mismas que i18n; aquí para que el módulo no dependa de la web)
ETIQUETA_I18N = {"es": ETIQUETA, "gl": "Particular (persoa física)", "ca": "Particular (persona física)",
                 "eu": "Partikularra (pertsona fisikoa)"}
DIRECCION_OMITIDA = "[dirección omitida]"
NOMBRE_OMITIDO = "[nombre omitido]"

CLAVES_NOMBRE = ("empresa", "adjudicatario", "adjudicatari", "adjudicataria", "adj", "beneficiario")
CLAVES_NIF = ("nif", "nif_adjudicatario", "cif")
CLAVES_OBJETO = ("titulo", "descripcio", "descripcion", "objeto", "objecte")
# Campos con el nombre de una persona ligada al adjudicatario (enriquecimiento antiguo): se vacían
CLAVES_PERSONA_EXTRA = ("directivo", "cargo")


def _plano(t):
    t = unicodedata.normalize("NFKD", t or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


# ── 1. Objeto: operación sobre un inmueble ───────────────────────────────────────────────────────────────────────
# El inmueble tiene que ser LO QUE se compra, alquila, vende... (el complemento directo), no el destino: «adquisición
# de material para la casa de cultura» o «compra de uniformes para la limpieza de edificios» NO entran. Entre el verbo
# y el bien solo pueden ir palabras de relleno (artículos, números, «a título oneroso», «del aprovechamiento de»...).
_VERBO = (r"(?:adquisicion(?:es)?|adquirir|compra(?:[ -]?venta)?s?|comprar|arrendamientos?|arrendar|alquiler(?:es)?|"
          r"alquilar|arriendos?|subarriendo|permuta|expropiacion(?:es)?|justiprecio|ocupacion temporal|"
          r"cesion (?:de )?uso|cesion temporal|usufructo|derecho de superficie|servidumbres?|ventas?|vender|"
          r"enajenacion(?:es)?|enajenar|"
          r"adquisicio|arrendaments?|lloguers?|llogar|compravenda|alienaci(?:o|ons)|venda)")
_RELLENO = (r"(?:de|del|la|el|los|las|un|una|unos|unas|al|a|en|y|e|o|u|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|"
            r"diez|varios|varias|diversos|diversas|siguientes?|titulo|oneroso|onerosa|gratuito|pleno|dominio|"
            r"parcial|parte|porcion(?:es)?|aprovechamiento|agricolas?|pastos|uso|regimen|sobre|nuevo|nueva|"
            r"d|l|dels|els|les|i|per|"
            r"concurso|abierto|negociado|simultanea|"
            r"(?:por|a favor) (?:el |este |del )?ayuntamiento(?: de (?:la |el |los |las )?\w+)?|"
            r"directa|mediante|procedimiento|directo|privado|privada|contrato|n|no|num|\d+(?:[.,]\d+)?)")
_BIEN = (r"(?:(?:siguientes? )?bien(?:es)?(?: inmuebles?)?\b|inmuebles?|fincas?|solar(?:es)?|terrenos?|parcelas?|"
         r"viviendas?|casas?|edificios?|edificaci(?:on|ones)|naves?|pisos?|bajos? comercial(?:es)?|garajes?|"
         r"cocheras?|corral(?:es)?|pajar(?:es)?|huertos?|huertas?|cuevas?|almacen(?:es)?|trasteros?|"
         r"plazas? de (?:garaje|aparcamiento)|locale?s?|rusticas?|urbanas?|cuota indivisa|participacion indivisa|"
         r"(?:ejidos?|dehesas?|montes?|pastos|pastizal(?:es)?|cotos?|cortijos?|caserios?|finques|parcel\W?l(?:a|es)|"
         r"terrenys?|habitatges?|naus?|locals|immobles?|edificis?|garatges?)\b|"
         r"\d+(?:[.,]\d+)? ?(?:m2|m²|metros cuadrados|ha|hectareas))")
_RE_OBJETO = re.compile(r"\b" + _VERBO + r"\b(?:\W+" + _RELLENO + r"\b){0,7}\W+" + _BIEN)
_RE_VERBO = re.compile(r"\b" + _VERBO + r"\b")
# Con un verbo en el objeto, la referencia catastral basta
_RE_CATASTRAL = re.compile(r"\breferencia catastral\b|\bpoligono \d+.{0,12}\bparcelas? \d+")
# No son inmuebles aunque lo parezca
_RE_NO_INMUEBLE = re.compile(r"\bcasas? (?:de globos|hinchables?|de bolas|de juegos)\b|\bcastillos? hinchables?\b")
# El adjudicatario no es quien vende o alquila: notarías, registros, tasaciones, gestorías, asesoría...
_RE_SERVICIO_AJENO = re.compile(r"\b(?:notari[ao]s?|notarial(?:es)?|escrituras?|registros? de la propiedad|"
                                r"inscripci(?:on|ones)|tasaci(?:on|ones)|valoraci(?:on|ones)|honorarios|minutas?|"
                                r"aranceles?|gestoria|asesoramiento|asistencia tecnica|asistencia externa|"
                                r"mediaci(?:on|ones)|redacci(?:on|ones)|direccion de obra|proyecto de|"
                                r"seguro|poliza|anuncios?|anunci|publicaci(?:on|ones)|boletin|trabajos|"
                                r"suministro (?:de )?(?:luz|electricidad|agua|gas)|consumo)\b")


def objeto_es_inmueble(objeto):
    """¿El objeto del contrato es comprar/alquilar/vender/expropiar... un inmueble?"""
    t = _plano(objeto)
    if not t or not _RE_VERBO.search(t):
        return False
    if _RE_NO_INMUEBLE.search(t) or _RE_SERVICIO_AJENO.search(t):
        return False
    return bool(_RE_OBJETO.search(t) or _RE_CATASTRAL.search(t))


# ── 1 bis. Lo que la administración vende o cede (28-12-2026) ────────────────────────────────────────────────────
_RE_SEPULTURA = re.compile(r"\b(?:panteon(?:es)?|sepulturas?|sepultures|nichos?|ninxols?|columbarios?|"
                           r"derechos? funerarios?|unidades de enterramiento)\b")
_RE_CAMPO = re.compile(r"\b(?:pastos?|pastures?|dehesas?|ejidos?|montes?|rastrojeras?|cultivos?|rusticas?|rustegues|"
                       r"agricolas?|agrari[ao]s?|labor|corcho|lenas?|madera|pinar(?:es)?|olivar(?:es)?|huert[ao]s?|"
                       r"apicolas?|colmenas?|colmenar(?:es)?|prados?|tierras|poligono \d+|caza|cinegetic[ao]s?|"
                       r"cotos?|corzos?|jabali(?:es)?|recechos?)\b")
_RE_NEGOCIO = re.compile(r"\b(?:bar|bares|bars|cafeterias?|cafe|quioscos?|kioscos?|quiosc|cantinas?|restaurantes?|"
                         r"restaurants?|chiringuitos?|puestos?|parad[ae]s?|mercados?|mercadillos?|mercats?|barras?|"
                         r"terrazas?|ferias?|fira|atracciones|casetas?|hotel|hostal|albergues?|camping|piscinas?|"
                         r"tanatorios?|gimnasio|playas?|platja|hamacas|discoteca|taxis?|tiendas?|botiga|churrerias?|"
                         r"negocio|hospederias?|guarderias?|empreses|empresas?|empresarial(?:es)?|industrial(?:es)?|oficinas?|vivero|estacion|antenas?|"
                         r"telecomunicaciones|fotovoltaic[ao]s?|residencia|clinica|farmacia|peluqueria)\b")
_RE_PROPIEDAD = re.compile(r"\b(?:viviendas?|habitatges?|solar(?:es|s)?|parcelas?|parcel\W?l(?:a|es)|naves?|naus?|"
                           r"local(?:es|s)?|fincas?|finques|terrenos?|terrenys?|inmuebles?|immobles?|edificios?|"
                           r"edificis?|casas?|pisos?|garajes?|garatges?|trasteros?|cortijos?|caserios?|corral(?:es)?|"
                           r"sobrantes?)\b")


def objeto_es_bien_cedido(objeto, tipo_place=""):
    """¿La administración vende o cede (R1) un inmueble, un aprovechamiento del campo, la caza o una sepultura? No, si
    es para un negocio abierto al público: ahí el adjudicatario explota un bien público y su nombre interesa."""
    if not objeto or not RIMP.es_venta_cesion({"titulo": objeto, "tipo_place": tipo_place}):
        return False
    t = _plano(objeto)
    if _RE_SERVICIO_AJENO.search(t):
        return False
    if _RE_SEPULTURA.search(t):
        return True
    return not _RE_NEGOCIO.search(t) and bool(_RE_CAMPO.search(t) or _RE_PROPIEDAD.search(t))


# ── 1 ter. Uso privativo de un vial (29-12-2026) ─────────────────────────────────────────────────────────────────
_RE_USO_VIAL = re.compile(r"\buso privativo\W+(?:(?:de|del|un|una|el|la|bien|dominio|publico|municipal|demanial|tramo|parte)"
                          r"\W+){0,8}(?:vial|viales|camino|callejon|calle)\b")


def objeto_es_uso_de_vial(objeto):
    """¿Se cede el uso privativo de un vial, y no para un negocio?"""
    t = _plano(objeto)
    return bool(_RE_USO_VIAL.search(t)) and not (_RE_NEGOCIO.search(t) or _RE_SERVICIO_AJENO.search(t))


# ── 2. Adjudicatario: ¿persona física? ───────────────────────────────────────────────────────────────────────────
# NIF de persona jurídica o entidad (letra inicial) — la E (comunidad de bienes, herencia) NO cuenta como jurídica
_RE_NIF_JURIDICA = re.compile(r"^(?:ES)?[ABCDFGHJNPQRSUVW]\d{7}[0-9A-J]$")
_RE_FORMA = re.compile(
    r"(?:\bs\.? ?l\.? ?(?:u|l|p|n|ne)?\.?$|\bs\.? ?a\.? ?(?:u|l|t)?\.?$|\bs\.?\s?coop|\bsociedad\b|\bcooperativa\b|"
    r"\bsl\b|\bsa\b|\bslu\b|\bsau\b|\bsll\b|\bslp\b|\bscl\b|\bsat\b|\bs\.a\.t\.|\bltd\b|\bgmbh\b|\bs\.?r\.?l\.?\b|"
    r"\bunipersonal\b|\blimitada\b|\banonima\b)")
_RE_ENTIDAD = re.compile(
    r"\b(?:ayuntamiento|ajuntament|concello|udala|diputacion|diputacio|deputacion|cabildo|consell|mancomunidad|"
    r"comarca|consorcio|gobierno|generalitat|xunta|junta de|ministerio|consejeria|conselleria|estado|"
    r"administrador de infraestructuras|adif|sepes|sareb|banco|banca|bank|bankia|caixa|caja|cajamar|kutxa|"
    r"ibercaja|unicaja|abanca|bbva|santander|sabadell|fundacion|fundacio|asociacion|associacio|federacion|club|"
    r"parroquia|obispado|arzobispado|diocesis|iglesia|cofradia|hermandad|congregacion|orden|monasterio|convento|"
    r"comunidad de regantes|comunidad de propietarios|comunidad de usuarios|junta vecinal|entidad local|"
    r"universidad|colegio|camara|confederacion|mutua|inmobiliaria|promociones|construcciones|inversiones|"
    r"gestion|grupo|holding|patrimonio|patrimonial|servicios|energia|electrica|iberdrola|endesa|naturgy|"
    r"telefonica|renfe|correos|empresa|compania|cia|corporacion|instituto|institut|agencia|entidad publica|"
    r"cazadores|cacadors|societat|s\.?a\.?t\.?|sat)\b")
_NOMBRES_NO_PERSONA = ("no localizada", "desierto", "desierta", "varias empresas", "—", "-", "")


def adjudicatario_es_particular(nombre, nif=""):
    """¿El adjudicatario es (o puede ser) una persona física? En la duda, sí: la regla solo se aplica a contratos de
    inmuebles, donde el adjudicatario casi siempre es el propietario."""
    n = (nombre or "").strip()
    if _plano(n) in _NOMBRES_NO_PERSONA or n == ETIQUETA:
        return False
    crudo = re.sub(r"[\s.\-]", "", (nif or "").upper())
    if crudo and _RE_NIF_JURIDICA.match(crudo):
        return False
    t = _plano(n)
    if _RE_FORMA.search(t) or _RE_ENTIDAD.search(t):
        # «Herederos de ...» o una comunidad de bienes: personas
        return bool(re.search(r"\bherederos?\b|\bherencia\b|\bc\.? ?b\.?$|\bcomunidad de bienes\b", t))
    return True


def es_particular_inmueble(nombre, nif, objeto, tipo_place=""):
    return adjudicatario_es_particular(nombre, nif) and (objeto_es_inmueble(objeto)
                                                         or objeto_es_bien_cedido(objeto, tipo_place)
                                                         or objeto_es_uso_de_vial(objeto))


# ── 3. Dirección dentro del objeto ───────────────────────────────────────────────────────────────────────────────
_RE_DIRECCION = re.compile(
    r"(?i)\b(?:sit[oa]s?|situad[oa]s?|ubicad[oa]s?|localizad[oa]s?)\s+en\s+"
    r"|\ben\s+(?:la\s+|el\s+)?(?:c/|c\.|calle|cl\.?|avda\.?|avenida|av\.|plaza|pza\.?|pl\.|camino|carretera|ctra\.?|"
    r"paseo|pº|travesia|travesía|trv\.?|ronda|partida|paraje|pol[ií]gono|barrio|urbanizaci[oó]n|pasaje|callej[oó]n|"
    r"cuesta|glorieta|rambla|carrer|r[uú]a|lugar)\b"
    r"|\breferencia catastral\b|\bref\.? catastral\b|\bpol[ií]gono\s+\d+")
_RE_FIN_DIRECCION = re.compile(r"(?i)\s*(?:\(|,\s*(?:para|con destino|destinad|a fin|que|por)\b|\s+(?:para|con destino a|destinad[oa]s? a|a fin de)\b|\.(?!\s*\d)(?:\s|$)|$)")


def quitar_direccion(objeto):
    """Ver _quitar_una_direccion. Hasta que no cambie nada: un segundo repaso nunca encuentra otra dirección."""
    for _ in range(5):
        nuevo = _quitar_una_direccion(objeto)
        if nuevo == objeto:
            break
        objeto = nuevo
    return objeto


def _quitar_una_direccion(objeto):
    """«Adquisición de inmueble sito en Calle Mayor nº 3 de X, para ...» -> «Adquisición de inmueble sito en [dirección
    omitida], para ...». Devuelve el texto (igual si no hay dirección)."""
    if not isinstance(objeto, str) or not objeto:
        return objeto
    m = _RE_DIRECCION.search(objeto)
    if not m:
        return objeto
    ini = m.end() if re.match(r"(?i)sit|ubic|local", m.group(0)) else m.start()
    fin = _RE_FIN_DIRECCION.search(objeto, ini)
    fin = fin.start() if fin else len(objeto)
    if fin <= ini:
        return objeto
    # Todos los espacios seguidos, de una vez: con .replace("  ", " ") tres espacios quedaban en dos, el repaso siguiente
    # volvía a «cambiar» el contrato y el flujo semanal lo tomaba por un particular sin tapar (20-12 y 27-12-2026)
    return re.sub(r" {2,}", " ", objeto[:ini].rstrip() + " " + DIRECCION_OMITIDA + objeto[fin:])


# ── 3 bis. Nombre dentro del objeto (29-12-2026) ─────────────────────────────────────────────────────────────────
_NO_CUENTAN = {"del", "los", "las", "don", "dona", "herederos", "herencia", "hermanos", "hnos", "viuda"}
_RE_PERSONAJE = re.compile(r"(?i)\bcasa natal de(?:\s+\w+)?\s*$")      # la casa natal de alguien ilustre: no es el dueño
_RE_TRATO = re.compile(r"(?i)(?:\b(?:d|fco|dª|dña|don|doña|mª|m|sr|sra)\b[.ª]*\s*)+$")


def quitar_nombre(objeto, nombre):
    """«Arrendamiento inmueble Ana Pérez Gil para ...» -> «Arrendamiento inmueble [nombre omitido] para ...», si son
    palabras del adjudicatario: dos o más seguidas, en cualquier orden y con una palabra suelta en medio como mucho."""
    if not isinstance(objeto, str) or not objeto or not nombre:
        return objeto
    propias = {w for w in re.findall(r"\w+", _plano(nombre)) if len(w) > 2 and w not in _NO_CUENTAN}
    if len(propias) < 2:
        return objeto
    pal = [(m.start(), m.end(), _plano(m.group()) in propias, _plano(m.group())) for m in re.finditer(r"\w+", objeto)]
    tramos, i = [], 0
    while i < len(pal):
        if not pal[i][2]:
            i += 1
            continue
        j = i
        while True:
            if j + 1 < len(pal) and pal[j + 1][2]:
                j += 1
            elif j + 2 < len(pal) and pal[j + 2][2]:
                j += 2
            else:
                break
        if len({w for _, _, suya, w in pal[i:j + 1] if suya}) >= 2:
            ini = pal[i][0]
            trato = _RE_TRATO.search(objeto, 0, ini)
            if not _RE_PERSONAJE.search(objeto, 0, ini):
                tramos.append((trato.start() if trato else ini, pal[j][1]))
        i = j + 1
    for ini, fin in reversed(tramos):
        objeto = objeto[:ini] + NOMBRE_OMITIDO + objeto[fin:]
    return objeto


# Títulos que ya estaban guardados con el adjudicatario tapado pero con el nombre dentro del propio título: al no saber
# ya el nombre, se reconocen por la huella del título entero. {huella: título sin el nombre}
_TITULOS_CON_NOMBRE = {
    "0041c01a226876c1d53692fc": "Contracte d'arrendament de la [nombre omitido].",
    "00d4d08f8953a39601ddca93": "[nombre omitido]:  Compra finques números 5996 y 6009 de ARTES. Notari de MANRESA,DON FRANCISCO DE BORJA MORGADES DE OLIVAR,",
    "03d4b8f76fb9e97a1c0b4955": "alquiler vivienda Plaza de Españanº3, [nombre omitido]",
    "2bd65344e8643295e6f62e3c": "ARRENDAMIENTO LOCAL DESTINADO A CONSULTORIO MEDICO EN PATIÑO A FAVOR DE [nombre omitido] (1/9/22 AL 31/12/22)",
    "2c3985b701f6cccb626a28f4": "[nombre omitido], LLOGUER TERRENY EL VIVER, 1R TRIMESTRE 2022",
    "2ca0ff6c54ce810375b4197c": "Contrato patrimonial arrendamiento inmuebles [nombre omitido] para aparcamiento de vehículos.",
    "2e6ef40afe7e899b4c0e5d6f": "[nombre omitido] - Lloguer local C/ Tarragona 39 Maig",
    "34a2050f83993b4bb9797a93": "X2020002133 ARRENDAMENT [nombre omitido] SETEMBRE 21",
    "3e498a365cc02e26d3e202bc": "Contrato patrimonial - Arrendamiento inmueble hnos. [nombre omitido] para acopio contenedores municipales.",
    "41c567862832d8be3c6b7f09": "[nombre omitido] 01/01/21 A 08/04",
    "486c65abf9db21cf50a34b98": "ARRENDAMIENTO LOCAL DESTINADO A CONSULTORIO MEDICO EN PATIÑO A FAVOR DE [nombre omitido] (1/9/22 AL 31/12/22).",
    "48bccc0cf28365e96bf881b1": "[nombre omitido], LLOGUER TERRENY RUSTIC EL VIVER, 2T 2022 ( ABRIL A JUNY 22)",
    "4e4a7dc8db8f33f618c37c99": "Arrendament de la finca [nombre omitido] per a destinar-la a aparcament públic municipal",
    "506683dba065c378cc514467": "Contrato patrimonial arrendamiento inmuebles [nombre omitido] para aparcamiento de vehículos,",
    "50e63c0590472c1801cd6325": "Servicio alquiler edificio [nombre omitido] para realización evento de la Aldes",
    "572aba890d5893387810d28d": "Contrato Mayor - Contrato patrimonial \"Arrendamiento inmueble [nombre omitido] para aparcamiento vehículos\"",
    "58797b834db696e037a720c7": "Adquisición terrenos junto  a recinto ferial para aparcamiento de vehículos a [nombre omitido], parcela 5.438, pol 036",
    "5f3ec8083cc8050b6b3efa22": "[nombre omitido], LLOGUER FINCA COLINDANT ESCOLA 21 ABRIL",
    "6e057cd5bb6ab84f5ba1d07c": "X2020002133 ARRENDAMENT [nombre omitido] JULIOL",
    "70b48692d1552b5f66810566": "X2020002133 ARRENDAMENT [nombre omitido] 2021 AGOST",
    "7bc98763bf45bf47299b76b2": "[nombre omitido] - LLOGUER LOCAL C/TARRAGONA AGOST",
    "7d758995311fdebf2d4917c2": "[nombre omitido] DESEMBRE 2021",
    "8213f588456be9644ea8f1ec": "Contrato menor de servicio de alquiler nave Paseo de las Huertas &quot;La Fragua&quot; días 26,27 y 28 abril para la recreación de la Batalla a [nombre omitido].",
    "83ae3c3352d2621019c109e3": "ARRENDAMIENTO LOCAL DESTINADO A CONSULTORIO MEDICO EN PATIÑO A FAVOR DE [nombre omitido] (1/1/23 AL 31/8/27)",
    "882ccc491bd10c3d89885e16": "X2024002371 [nombre omitido] -LLOGUER SOLAR C.CAPELLES",
    "8fc3bc863d758c8b8f3ed206": "Contrato patrimonial - arrendamiento inmueble de [nombre omitido], para aparcamiento de vehículos.",
    "902fe614853a645c4fdab027": "[nombre omitido] - COMPRA VENDA SOLAR C/ LA CREU",
    "92ae62d1dc869c3a7ae7cd4d": "Contrato Mayor - Contrato patrimonial \"Arrendamiento inmueble [nombre omitido] para aparcamiento vehículos\"",
    "945f901d6ce865a9751beaf3": "Adjudicacion contrato [nombre omitido] (A la compra) Vivienda de mayores segun albaranes 44, 48, 51 y 52 (presup. 2022)",
    "9af3c4bbe4658048d386c06c": "[nombre omitido], LLOGUER TERRENYS EL VIVER, 1R TRIMESTRE 2023",
    "a1a91ee1901c0af5fca99914": "[nombre omitido], LLOGUER TERRENY EL VIVER, ZONA APARCAMENT I RESIDUS, 1T 2024",
    "a1cc74a2f03ce18850e6c3de": "Contrato menor de servicio de alquiler nave Paseo de las Huertas nº 43 \"La Fragua\" los días 24,25 y 26 abril para la recreación de la Batalla a [nombre omitido], cofinanciado con Diputación AB",
    "a1f15bb57433350a0f743f73": "Contrato Mayor - Contrato patrimonial \"Arrendamiento inmuebles [nombre omitido] para aparcamiento vehículos\"",
    "aadda9a3e7cf23a07914df1b": "Adjudicacion contrato [nombre omitido] (A la compra) Vivienda de mayores segun albaran 1 (presup. 2023)",
    "ad72a50885270e7233312dd0": "[nombre omitido]: LLOGUER NAVERA I AIGUA FESTA DE LA VEREMA",
    "afd387bba72033b0f0f405d5": "Orden de pedido [nombre omitido] (A la compra) Vivienda de Mayores (Según albaranes !3, 14,15)",
    "b4a51d709448a4976b50a678": "X2020002133 ARRENDAMENT [nombre omitido] OCTUBRE 21",
    "b9a99c81cebf5667c594f1e2": "[nombre omitido], LLOGUER TERRENY EL VIVER PER PARQUING, 2T 2023",
    "c261e40eeab2a55bff7468d2": "ARRENDAMIENTO LOCAL DESTINADO A CONSULTORIO MEDICO EN PATIÑO A FAVOR DE [nombre omitido] (1/1/23 AL 31/8/27)",
    "cb32f14f345582786e914e1b": "[nombre omitido], LLOGUER TERRENYS EL VIVER, 4T 2024",
    "cb3d7de08445b129fa40a41e": "arrendamiento inmueble Plaza de España nº 4 1ºC [nombre omitido], adjudicación directa",
    "d4eaff910d65986ac5702f35": "[nombre omitido] - Lloguer local C/ Tarragona 39 baix",
    "dd5306e45279dbf33ff7d5c9": "ARRENDAMIENTO LOCAL DESTINADO A CONSULTORIO MEDICO EN PATIÑO A FAVOR DE [nombre omitido], DEL 1/1/22 AL 31/8/22.",
    "e3280d73cfb0b3c696d2d433": "Arrendamiento inmueble de hermanos [nombre omitido] para aparcamiento vehículos.",
    "ebad30bb20a89c2424f1fb99": "Contrato menor de servicio de alquiler nave Paseo de las Huertas nº 43 &quot;La Fragua&quot; los días 25,26 y 27 abril para la recreación de la Batalla a [nombre omitido], cofinanciado con Diputación AB",
    "ec01a62de0b65f093a94f84c": "Contrato Mayor - Contrato patrimonial \"Arrendamiento inmueble [nombre omitido] para aparcamiento vehículos\"",
    "f1b5af6e6f3de54224d666ad": "[nombre omitido], LLOGUER TERRENY EL VIVER, 3T 2022",
    "f82f93c6803d79ffc926c1f2": "Contracte [nombre omitido] redacció memòria adquisició immoble per a Gimnas Pla Inversions 2022",
}


def _titulo_sin_nombre(objeto):
    if not isinstance(objeto, str) or not objeto:
        return objeto
    return _TITULOS_CON_NOMBRE.get(hashlib.sha256(objeto.encode("utf-8")).hexdigest()[:24], objeto)


# ── 4. Aplicar a un contrato (dict) o a un JSON entero ───────────────────────────────────────────────────────────
def _campo(d, claves):
    for k in claves:
        v = d.get(k)
        if isinstance(v, str) and v:
            return k, v
    return None, ""


def anonimizar_contrato(d, objeto_padre=""):
    """En el sitio. Si el dict es un contrato (o un lote) de un particular sobre un inmueble: nombre -> ETIQUETA, NIF
    vacío, directivo/cargo vacíos y dirección del objeto omitida. Devuelve True si lo ha cambiado."""
    kn, nombre = _campo(d, CLAVES_NOMBRE)
    if not kn:
        return False
    if nombre == ETIQUETA:
        # Ya anonimizado: que no quede la dirección (un repaso anterior con otra versión de la regla)
        ko, objeto = _campo(d, CLAVES_OBJETO)
        if ko:
            nuevo = _titulo_sin_nombre(quitar_direccion(objeto))
            if nuevo != objeto:
                d[ko] = nuevo
                return True
        return False
    _, nif = _campo(d, CLAVES_NIF)
    ko, objeto = _campo(d, CLAVES_OBJETO)
    if not es_particular_inmueble(nombre, nif, objeto or objeto_padre, d.get("tipo_place") or ""):
        return False
    for k in CLAVES_NOMBRE:
        if isinstance(d.get(k), str) and d[k]:
            d[k] = ETIQUETA
    for k in CLAVES_NIF:
        if k in d and d[k]:
            d[k] = ""
    for k in CLAVES_PERSONA_EXTRA:
        if k in d and d[k]:
            d[k] = ""
    if ko:
        d[ko] = _titulo_sin_nombre(quitar_direccion(quitar_nombre(objeto, nombre)))
    d["particular_inmueble"] = True
    return True


def anonimizar_json(o):
    """En el sitio, a cualquier profundidad (fichas, entidades, ficheros de menores). Los lotes heredan el objeto
    del contrato si no traen el suyo. Devuelve cuántos contratos ha cambiado."""
    n, pila = 0, [(o, "")]
    while pila:
        x, padre = pila.pop()
        if isinstance(x, dict):
            if anonimizar_contrato(x, padre):
                n += 1
            _, obj = _campo(x, CLAVES_OBJETO)
            for v in x.values():
                if isinstance(v, (dict, list)):
                    pila.append((v, obj or padre))
        elif isinstance(x, list):
            pila.extend((v, padre) for v in x if isinstance(v, (dict, list)))
    return n


# Prefiltro barato sobre el texto crudo (JSON) de una ficha o de un fichero, para no recorrer los contratos de todas al
# leerlas: un verbo y un bien dentro del MISMO texto entre comillas. Lo que pasa el filtro se mira con la regla de verdad.
_RE_CRUDO = re.compile(
    r'(?i)"[^"]{0,400}?(?:adquisici|adquirir|compra|arrend|alquil|arriendo|permuta|expropia|justiprecio|usufructo|'
    r'servidumbre|superficie|lloguer|llogar|compravenda|alienaci|venda|demanial|cesi[oó]n|ocupaci[oó]n temporal|venta|vender|enajena|privativ)[^"]{0,400}?'
    r'(?:vial|camino|calle|inmueble|finca|solar|terreno|p[aà]rcel|ap[ií]col|vivienda|casa|edific|nave|piso|bajo|garaje|cochera|corral|pajar|huert|'
    r'finques|parcel|terreny|habitatge|nau|immoble|garatge|ejido|dehesa|monte|pasto|coto|cortijo|caser|caza|'
    r'cineg|corzo|jabal|cultivo|agr[ií]cola|agrari|labor|corcho|leña|madera|pinar|olivar|colmen|prado|tierra|sobrante|'
    r'pante[oó]n|sepult|nicho|n[ií]nxol|columbari|funerari|enterramiento|cueva|almac|trastero|aparcamiento|local|r[uú]stica|urbana|indivisa|m2|m²|metros|hect|catastral|bien)')


def puede_tener(crudo):
    """¿Puede haber en este texto crudo algún contrato de la regla? (rápido; False = seguro que no)"""
    # Código 50 de PLACE (contrato patrimonial): puede ser una cesión sin ningún verbo («Pastos del monte X»)
    return bool(crudo) and ('"tipo_place": "50"' in crudo or bool(_RE_CRUDO.search(crudo)))
