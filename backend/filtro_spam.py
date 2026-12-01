# encoding: utf-8
"""Filtro de spam de los comentarios (29-11-2026). Ejemplo real: el comentario del 28-11 en la ficha de Talamanca,
que ofrecía meter la web en el «Google Search Index» con un enlace de publicidad.

es_spam(texto, nombre) -> (True/False, motivo corto). Criterio, de más seguro a menos:
  1. frases típicas de venta de SEO o de publicidad («google search index», «backlinks», «seo services»...), siempre
     como palabras completas (30-11: «cialis» casaba dentro de «socialista»): spam;
  2. un enlace a un dominio que no es institucional ni de prensa conocida, junto con palabras de venta («click here»,
     «our website», «visítanos», «posicionamiento»...) o con el texto casi todo en inglés: spam;
  3. tres o más enlaces a dominios así en un texto en inglés: spam.
No cuentan como sospechosos: los dominios .es, .cat, .eus, .gal y .eu (ahí están casi todas las administraciones y la
prensa española), los de la Plataforma, los .org de las comunidades autónomas y la prensa conocida. Palabras normales
en contratación («oferta», «promoción», «ranking», «gratis», «descuento») NO son de venta (revisión del 30-11).

No borra nada: la web guarda el comentario con estado «spam», no avisa por correo y lo deja en /admin para revisarlo.
Sin dependencias.
"""
import re

# Frases que por sí solas delatan el spam de SEO o de publicidad (en minúsculas, sin tildes; como palabras completas).
_FRASES = (
    "google search index", "search engine index", "backlink", "backlinks", "seo service", "seo services",
    "seo agency", "seo expert", "guest post", "link building", "rank your website", "rank your site",
    "submit your site", "submit your website", "index your site", "index your website", "website traffic",
    "boost your traffic", "increase your traffic", "first page of google", "top of google", "buy followers",
    "casino online", "online casino", "crypto investment", "viagra", "cialis",
    "posicionamiento seo", "posicionamiento web", "agencia seo", "servicios seo", "enlaces de calidad",
    "primera pagina de google", "aparecer en google", "trafico a tu web",
)
_RE_FRASES = re.compile(r"\b(?:" + "|".join(re.escape(f) for f in _FRASES) + r")\b")
# Palabras de venta que, junto a un enlace no institucional, bastan. Nada que se use al hablar de contratos.
_VENTA = re.compile(r"\b(promote|promotion|traffic|ranking your|marketing services|discount code|cheap|buy now|"
                    r"click here|visit (?:our|my)|our website|my website|free trial|subscribe now|seo|"
                    r"visitanos|visita nuestra|nuestra web|haz clic|posicionamiento|seguidores)\b")
# Enlaces: con http(s):// o www. (sin distinguir mayúsculas), o un dominio suelto escrito en minúsculas (así
# «pleno.Me parece» no es un dominio).
_RE_ENLACE = re.compile(r"(?i:\b(?:https?://|www\.)[^\s<>\"']+)|\b[a-z0-9][a-z0-9-]{1,62}\.(?:com|net|org|info|biz|"
                        r"xyz|top|site|online|shop|store|io|co|me|ru|cn|click|link|live|pro|app)\b(?:/[^\s<>\"']*)?")
# Dominios que se citan de buena fe en una web de contratación pública.
_DOMINIOS_BUENOS = re.compile(
    r"(?i)(?:\.(?:es|cat|eus|gal|eu)|(?:^|\.)(?:gob|gov)\.[a-z]{2,3}|"
    r"(?:^|\.)(?:dinero-publico\.com|madrid\.org|larioja\.org|gobiernodecanarias\.org|"
    r"elpais\.com|lavanguardia\.com|efe\.com|elconfidencial\.com|eldiario\.es|"
    r"laverdad\.es|levante-emv\.com|lasprovincias\.es|elperiodic\.com|elperiodicodeaqui\.com|"
    r"elespanol\.com|murcia\.com|laopiniondemurcia\.es|valenciaplaza\.com|murciaplaza\.com|"
    r"madridiario\.es|telemadrid\.es|la7tv\.es|orm\.es|cmmedia\.es|apuntmedia\.es|rtve\.es|europapress\.es|"
    r"20minutos\.es|publico\.es|infolibre\.es|civio\.es|newtral\.es|maldita\.es|change\.org|wikipedia\.org))$")
_INGLES = re.compile(r"\b(the|and|your|you|our|we|with|for|this|that|website|site|business|please|get|is|are)\b")


def _sin_tildes(s):
    return s.lower().translate(str.maketrans("áéíóúüñàèìòùç", "aeiouunaeiouc"))


def _dominio(enlace):
    d = re.sub(r"(?i)^(?:https?://)?(?:www\.)?", "", enlace).split("/")[0].split("?")[0].split(":")[0]
    return d.lower().strip(".,;)")


def _en_ingles(t):
    palabras = re.findall(r"[a-z]+", t)
    return len(palabras) >= 6 and len(_INGLES.findall(t)) >= max(3, len(palabras) // 6)


def es_spam(texto, nombre=""):
    """(es_spam, motivo). El motivo es corto y no copia el texto del comentario."""
    t = _sin_tildes(f"{nombre or ''} {texto or ''}")
    m = _RE_FRASES.search(t)
    if m:
        return True, f"frase de spam («{m.group(0)}»)"
    malos = sorted({d for d in (_dominio(e) for e in _RE_ENLACE.findall(texto or "") + _RE_ENLACE.findall(nombre or ""))
                    if d and not _DOMINIOS_BUENOS.search(d)})
    if not malos:
        return False, ""
    if _VENTA.search(t):
        return True, f"enlace a {malos[0]} con palabras de venta"
    if _en_ingles(t):
        return True, (f"enlace a {malos[0]} en un texto en inglés" if len(malos) < 3
                      else f"{len(malos)} enlaces a dominios no institucionales en un texto en inglés")
    return False, ""
