# encoding: utf-8
"""Licito, el ayudante de Dinero Público (encargo de César del 21-12-2026).

Las respuestas son las de «INFORMES CODE/LICITO - preguntas y respuestas (21-12-2026).txt», revisado por César: las
preguntas P-xx están en licito_preguntas.json, copiadas TAL CUAL (sin las notas internas [REVISAR], [Code: …] ni
«(Licito NO da precios…)»), y lo demás (apartados 1, 8 y 9 del archivo) aquí abajo, también tal cual.

SIN IA y sin API de pago: el navegador compara lo que se escribe con las palabras clave (static/licito.js) y contesta
con el texto fijo. NO GUARDA NI ENVÍA NADA de lo que se escribe: el chat no hace ninguna petición con el texto (solo
se descarga, una vez, el fichero de respuestas) y no usa cookies ni almacenamiento del navegador.

Palabras clave: las CLAVES del archivo, más algunas variantes que se escriben a menudo (EXTRA, abajo) para que tres
formas distintas de preguntar lleguen a la misma respuesta (prueba_licito.py). Las respuestas no cambian.
"""
import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))
CONTACTO = "contacto@dinero-publico.com"

BIENVENIDA = ("Hola, soy Licito, el ayudante de Dinero Público. Pregúntame lo que quieras sobre la web, los datos, "
              "el informe gratis o las alertas.")

# Apartado 1: botones del principio
BOTONES_INICIO = [("¿Qué es Dinero Público?", "P-01"), ("Quiero el informe gratis", "P-20"),
                  ("Avisarme por correo", "P-25"), ("He visto un error", "P-12"),
                  ("Hablar con una persona", "PERSONA")]

# Apartado 9: «no lo sé», con sus botones
NO_LO_SE = ("Uy, esa no me la sé todavía. ¿Me lo preguntas con otras palabras? También puedes escribir a "
            "contacto@dinero-publico.com o elegir uno de estos temas:")
BOTONES_NO_LO_SE = [("El informe gratis", "P-20"), ("Las alertas", "P-25"), ("Los datos", "P-10"),
                    ("Un error", "P-12"), ("Hablar con una persona", "PERSONA")]

PERSONA = [
    "Te ayudo a que te contesten:",
    "✉ Escribe a contacto@dinero-publico.com. Para que te podamos ayudar a la primera, cuenta:",
    "1) qué necesitas, en una o dos frases;",
    "2) el enlace de la página de la que hablas, si es de una página concreta;",
    "3) si es un error: qué pone y qué debería poner, con el documento oficial si lo tienes;",
    "4) si es sobre el informe gratis o las alertas: el correo con el que te apuntaste.",
    "Se contestan por orden de llegada, en un máximo de 72 horas.",
    "💬 Si es sobre los datos de un municipio, también puedes dejarlo en los comentarios de su ficha.",
    "⚖ Si es sobre tus datos personales, indica qué derecho quieres ejercer (acceso, supresión, oposición…).",
]
PERSONA_CLAVES = ["persona", "humano", "contactar", "hablar con alguien", "telefono", "email", "correo de contacto",
                  "queja", "hablar con una persona", "contacto", "atencion al cliente", "llamar",
                  # 26-12-2026: cuánto se tarda en contestar un correo
                  "contestais", "me contestais", "cuando contestais", "tardais en contestar", "respondeis",
                  "me respondeis", "tardais en responder", "esperando respuesta", "no me contestan", "os he escrito"]
ASUNTO_CORREO = "Consulta desde Licito"

TE_HA_SERVIDO = "¿Te ha servido?"
DESPEDIDA_CORTA = "¡A ti! Si te surge otra duda, aquí estoy."     # «Sí, gracias» -> la misma de GRACIAS

# Apartado 8: conversación (lo que no es una pregunta). (id, disparadores, texto, botones)
CONVERSACION = [
    ("SALUDO", ["hola", "buenas", "buenos dias", "buenas tardes", "buenas noches", "que tal", "ey", "hey"],
     "¡Hola! Soy Licito. ¿En qué te ayudo?", "inicio"),
    ("GRACIAS", ["gracias", "genial", "perfecto", "ok", "vale", "guay", "muchas gracias"],
     "¡A ti! Si te surge otra duda, aquí estoy.", None),
    ("DESPEDIDA", ["adios", "hasta luego", "chao", "nada mas", "hasta pronto", "agur"],
     "¡Hasta pronto! Y si la web te ha servido, compártela: cuanta más gente mira, mejor.", None),
    ("IA", ["eres humano", "eres un robot", "eres ia", "eres una ia", "chatgpt", "persona real", "eres una persona",
            "inteligencia artificial", "eres un bot"],
     "Soy un asistente automático con respuestas preparadas: no soy una persona ni una inteligencia artificial. Si "
     "quieres hablar con alguien, escribe a contacto@dinero-publico.com.", None),
    ("LICITO", ["quien eres", "que eres", "licito", "como te llamas"],
     "Soy Licito, el ayudante de Dinero Público. Contesto las dudas más comunes sobre la web, los datos, el informe "
     "gratis y las alertas. Lo que no sé, te digo a quién preguntárselo.", None),
    ("INSULTO", ["idiota", "imbecil", "gilipollas", "estupido", "tonto", "subnormal", "mierda", "cabron", "puta",
                 "joder", "basura de web", "inutil"],
     "Prefiero que hablemos con respeto. Si tienes una queja sobre la web, escríbela a contacto@dinero-publico.com "
     "y se te contestará.", None),
    ("OPINION", ["que opinas", "tu opinion", "quien roba", "roba mas", "es corrupto", "son corruptos", "es un ladron",
                 "ladrones", "mejor partido", "a quien voto", "que piensas de"],
     "Eso no te lo puedo contestar: Dinero Público no da opiniones sobre ayuntamientos, partidos ni personas. Lo que "
     "sí puedo hacer es decirte dónde ver sus datos oficiales.", "municipio"),
    ("MUNICIPIO", ["cuanto ha gastado", "cuanto gasta", "que contratos tiene", "contratos de", "cuanto debe",
                   "deuda de", "gasto de", "cuanto cobra el alcalde de", "datos de mi pueblo", "buscar un municipio",
                   "buscar una empresa", "busco una empresa", "contratos de una empresa", "por su cif", "por cif",
                   "por su nif", "mi competencia", "la competencia", "en que se gasta", "en que gasta"],
     "Licito no consulta datos concretos, pero los tienes en la web: escribe el municipio o la empresa en el buscador "
     "de la portada.", "buscador"),
    ("LEGAL", ["es legal", "puedo recurrir", "que dice la ley", "recurso", "demandar", "abogado", "ilegal",
               "es delito", "me pueden multar"],
     "No puedo darte asesoramiento legal. Para eso, lo mejor es un abogado o el servicio de orientación jurídica "
     "gratuita de tu Colegio de Abogados.", None),
]
DATOS_PERSONALES = ("No hace falta que me des tus datos: no los guardo ni puedo usarlos. Si quieres que te contestemos, "
                    "escribe a contacto@dinero-publico.com.")
BOTON_MUNICIPIO = ("Buscar un municipio", "/")
BOTON_BUSCADOR = ("Ir al buscador", "/")

# Variantes de las claves (ver arriba): solo añaden formas de preguntar; no cambian ninguna respuesta.
EXTRA = {
    "P-01": ["que hace esta web", "en que consiste", "dinero publico que es", "para que vale"],
    "P-02": ["quien hace", "quien hace la web", "quien la hace", "quien hay detras", "quien es el dueño", "quien ha hecho", "propietario", "quien la ha hecho"],
    "P-03": ["web oficial", "es del estado", "web del gobierno", "web publica", "es oficial"],
    "P-04": ["sois de algun partido", "de que partido", "sois de izquierdas", "sois de derechas", "politicos"],
    "P-05": ["como puedo ayudar", "quiero colaborar", "quiero apoyar", "hacer una donacion", "dar dinero"],
    "P-06": ["en que idiomas", "cambiar el idioma", "otro idioma", "en catalan", "en gallego", "en euskera"],
    "P-07": ["hay app", "hay aplicacion", "instalar la app", "descargar la app", "app movil"],
    "P-08": ["redes sociales", "en facebook", "en instagram", "en twitter", "en tiktok", "en youtube"],
    "P-10": ["de donde sacais", "de donde salen", "son fiables", "fuentes de datos", "de donde vienen"],
    "P-11": ["cada cuanto", "se actualiza", "estan actualizados", "datos antiguos", "ultima actualizacion"],
    "P-12": ["dato mal", "esta mal", "hay un error", "dato erroneo", "dato incorrecto", "he visto un error"],
    "P-13": ["pocos contratos", "no salen contratos", "no aparecen contratos", "sin contratos", "faltan contratos",
             "mi ayuntamiento no", "mi pueblo no"],
    "P-14": ["contrato menor", "contratos menores", "que es un menor", "a dedo"],
    "P-15": ["con iva o sin iva", "que importe", "importe de los contratos", "lleva iva", "el importe"],
    "P-16": ["los casos", "que son los casos", "acusais", "seccion casos"],
    "P-17": ["trabajo en el ayuntamiento", "soy alcalde", "soy concejal", "soy funcionario", "derecho de replica",
             "nuestra version"],
    "P-18": ["quiero denunciar", "denunciar algo", "donde denuncio", "algo irregular", "irregularidad", "corrupcion",
             "fraude", "chanchullo", "a quien acudo"],
    "P-19": ["indice de transparencia", "mala nota", "por que esta nota", "nota de transparencia", "puntuacion de mi"],
    "P-19b": ["salen los sueldos", "sueldo del alcalde", "sueldo de los concejales", "cuanto cobra un concejal", "lo que cobra", "sueldos",
              "cuanto cobran"],
    "P-20": ["informe gratis", "pedir el informe", "quiero el informe", "como pido el informe", "informe para mi empresa",
             "solicitar informe"],
    "P-21": ["que trae el informe", "que incluye el informe", "que hay en el informe", "contenido del informe",
             "que sale en el informe", 
             "llegar en el informe", "llega en el informe", "que lleva el informe", "bajar la oferta", "se baja la oferta", "baja mediana", "que baja hay que hacer"],
    "P-22": ["cuanto tarda", "cuando llega", "cuando me llega", "cuantos dias", "tiempo de entrega", "tarda el informe"],
    "P-23": ["no me ha llegado", "no me llega", "no recibo", "no he recibido", "no llega el correo", "spam"],
    "P-24": ["cuanto cuesta", "es gratis", "hay que pagar", "precio", "tarifas", "de pago", "cuanto vale", 
             "va a costar", "costar", "cuesta algo", "cuesta dinero"],
    "P-25": ["avisame de", "subvenciones nuevas", "licitaciones nuevas", "alertas", "avisarme", "avisos por correo", "recibir avisos", "suscribirme", "alerta por correo", 
             "aviseis", "que me aviseis", "me avisais", "me avisas", "avisos diarios"],
    "P-26": ["licitaciones de mi sector", "buscar licitaciones", "encontrar licitaciones", "licitaciones abiertas",
             "concursos publicos", "oportunidades", 
             "alguna licitacion", "hay licitaciones", "licitacion de", "licitaciones de", "que licitaciones hay"],
    "P-27": ["licitaciones de cataluña", "licitaciones de catalunya", "pais vasco", "licitaciones de navarra", "euskadi"],
    "P-28": ["sirve el cpv", "codigo cpv", "que es el cpv", "que es cpv", "cpv"],
    "P-29": ["preparar una oferta", "me presento", "me ayudais", "asesorar", "asesoramiento", "presentarme a una licitacion", 
             "presentar la oferta", "necesito clasificacion", "clasificacion para presentarme", "que necesito para presentarme"],
    "P-30": ["camara de comercio", "somos una asociacion", "asociacion de empresas", "federacion empresarial", "gremio"],
    "P-31": ["soy periodista", "soy investigador", "usar los datos", "reutilizar los datos", "citar la fuente", "prensa"],
    "P-35": ["subvenciones", "ayudas", "subvenciones abiertas", "ayudas para autonomos", "ayudas para pymes"],
    "P-36": ["seccion de fondos", "fondos ue", "fondos europeos", "next generation", "plan de recuperacion", "feder"],
    "P-40": ["datos mios", "que datos mios", "que datos guardais", "mis datos", "privacidad", "proteccion de datos", "datos personales"],
    "P-41": ["guardas lo que escribo", "guardas la conversacion", "lees lo que escribo", "es privado el chat",
             "se guarda lo que escribo"],
    "P-42": ["me doy de baja", "doy de baja", "cancelar mis alertas", "darme de baja", "dar de baja", "cancelar alertas", "no quiero mas correos", "borrar mi correo", "baja", 
             "borro mis datos", "borrar mis datos", "borreis mis datos", "eliminar mis datos"],
    "P-43": ["ejerzo", "ejercer mis derechos", "derechos de proteccion", "mis derechos", "derecho de acceso", "derecho de supresion", "reclamar a la aepd", "aepd", "rgpd"],
    "P-44": ["salgo como administrador", "aparezco como administrador", "quitar mi nombre", "borrar mi nombre",
             "mi nombre aparece", "sale mi nombre"],
    "P-45": ["soy autonomo", "persona fisica", "sale mi dni", "mi dni", "autonomo"],
    "P-46": ["cookies", "usais cookies", "rastreo", "google analytics", "anuncios"],
}


def preguntas():
    with open(os.path.join(BASE, "licito_preguntas.json"), encoding="utf-8") as f:
        return json.load(f)


def datos():
    """Lo que descarga el navegador (/licito.json): respuestas, claves y textos de la conversación."""
    pr = preguntas()
    for p in pr:
        p["claves"] = p["claves"] + [c for c in EXTRA.get(p["id"], []) if c not in p["claves"]]
    return {
        "version": 1, "contacto": CONTACTO, "asunto": ASUNTO_CORREO, "bienvenida": BIENVENIDA,
        "inicio": BOTONES_INICIO, "no_lo_se": NO_LO_SE, "botones_no_lo_se": BOTONES_NO_LO_SE,
        "persona": PERSONA, "persona_claves": PERSONA_CLAVES, "te_ha_servido": TE_HA_SERVIDO,
        "despedida_corta": DESPEDIDA_CORTA, "conversacion": CONVERSACION, "datos_personales": DATOS_PERSONALES,
        "boton_municipio": BOTON_MUNICIPIO, "boton_buscador": BOTON_BUSCADOR, "preguntas": pr,
    }
