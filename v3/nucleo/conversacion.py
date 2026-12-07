# SPDX-License-Identifier: GPL-3.0-or-later
"""El modo conversación (JC 30/11, diseño aprobado en la lupa «2-conversacion»): tras «Markai, hablemos» o «modo
conversación», el micro se vuelve a abrir solo después de cada respuesta, sin decir «Markai», hasta que la persona lo
termine o se calle.

Aquí solo el estado y las frases (sin asyncio ni E/S, para probarlo a pelo). El núcleo hace lo demás:
- abre el micro cuando Markai calla de verdad (_esperar_que_calle), con el pitido, desde el flujo de fondo del oído;
- lo oído en este modo cuenta como «tras la palabra» (pudo ser la tele): los frenos piden el botón para lo grave;
- se acaba con «para», «termina», «eso es todo», «salir del modo conversación», dos vueltas seguidas sin voz, a los
  5 minutos, al bloquear la pantalla, al pulsar la ✕ de la píldora o al cerrar la barra.
Fase 2 (no aquí): interrumpir a Markai hablando, con cancelación de eco medida.
"""
import re
import time

TOPE = 300.0             # 5 minutos en total, como tope duro (el gasto de la nube por vuelta queda acotado)
ESPERA = 7.0             # segundos para empezar a hablar en cada vuelta
ESPERA_PREGUNTA = 10.0   # si Markai acabó preguntando, un poco más para pensar la respuesta
SILENCIOS = 2            # vueltas seguidas sin voz que lo terminan (≈15 s callado)
SIN_ENTENDER = 2         # JC 01/12 (2912e): vueltas seguidas en que Markai no entendió o solo repreguntó: se acaba
#   (la persona habla con otra gente, no con Markai)

# Lo que lo enciende (ya normalizado por rutas.normal: sin tildes, sin signos y sin «Markai»). Por código, nunca la IA.
_MODO_N = r"modo (?:de )?conversacion"
_MODO = r"(?:el )?" + _MODO_N
EMPIEZA = re.compile(
    r"(?:oye )?(?:"
    r"(?:activa|activar|enciende|prende|pon|ponte en|entra en|entremos en|pasa a|pasemos a|abre|inicia|empieza|quiero)"
    r" " + _MODO +
    r"|" + _MODO +
    r"|hablemos(?: un rato| un poco)?|vamos a hablar(?: un rato| un poco)?|conversemos(?: un rato| un poco)?"
    r"|quiero (?:hablar|conversar)(?: contigo)?(?: un rato| un poco)?"
    r")(?: markai)?(?: por favor)?(?: markai)?")
# Lo que lo termina estando dentro (rapido.PARAR también: «para», «basta», «cancela»…)
TERMINA = re.compile(
    r"(?:ya )?(?:"
    r"termina|terminamos|terminar|hemos terminado|eso es todo|eso seria todo|es todo|nada mas|ya esta"
    r"|gracias(?: por todo| eso es todo| markai)|adios|chao|hasta luego|deja de escuchar(?:me)?|no me escuches"
    r"|(?:salir|sal|salte|salgamos|quita|quitar|desactiva|apaga|termina|cierra|fin)(?: del?| el)? " + _MODO_N +
    r")(?: markai)?(?: por favor)?(?: gracias)?(?: markai)?")
SALIR = re.compile(r"(?:salir|sal|salte|salgamos|quita|quitar|desactiva|apaga|termina|cierra|fin)(?: del?| el)? "
                   + _MODO_N + r"(?: por favor)?")

# Lo que dice (cortito, sin tecnicismos). La voz lo lee tal cual.
EMPEZADO = "Vale, hablemos. Después de cada respuesta te escucho sin que digas Markai. Di «para» cuando quieras terminar."
YA_ESTABA = "Ya estamos hablando: te escucho después de cada respuesta."
NO_ESTABA = "No estamos en modo conversación."
SIN_MICRO = "Para hablar sin decir Markai necesito el micrófono, y ahora no lo tengo."
SIN_BARRA = "Ahora no puedo mostrarte en pantalla que te escucho, así que no lo activo."
FIN_PALABRA = "Vale, me quedo esperando a que digas Markai."
FIN_SIN_PALABRA = "Vale, dejo de escucharte. Toca la esfera cuando me necesites."
FIN_TOPE = "Llevamos un rato; dejo de escucharte. Di Markai si quieres seguir."
FIN_NO_ENTIENDE = "Creo que no hablas conmigo; dejo de escucharte. Di Markai cuando me necesites."
# JC 01/12 (2912e): en este modo se oye todo lo que se dice en la sala. Lo que no es un pedido claro no se contesta con
# un consejo: va al final del mensaje para la IA (línea «Contexto»)
PISTA_IA = ("modo conversación: te oye sin que diga Markai y puede estar hablando con otra persona; si lo que dijo no "
            "es un pedido o una pregunta clara para ti, contesta solo «¿Me lo dices otra vez?», sin consejos ni "
            "opiniones que no pidió")

_NO_ENTENDI = re.compile(r"\b(?:no (?:te |lo )?(?:he |ha |hemos )?(?:entend|entiend|comprend|capt|oí|oi\b|escuch)|me lo (?:repites|dices otra"
                         r"|puedes repetir)|(?:puedes|podrías|podrias) repetir|a qu[eé] te refieres|qu[eé] quieres decir"
                         r"|no (?:s[eé]|tengo claro) (?:a )?qu[eé] (?:te refieres|quieres)|otra vez\?)", re.I)


def empieza(normal):
    return bool(EMPIEZA.fullmatch(normal))


def termina(normal, parar=None):
    """¿Termina el modo? `parar`: rapido.PARAR (se pasa para no importar rapido aquí)."""
    return bool(TERMINA.fullmatch(normal) or (parar is not None and parar.fullmatch(normal)))


def es_pregunta(texto):
    return str(texto or "").rstrip().rstrip("»\"' ").endswith("?")


_REPREGUNTA = re.compile(r"\b(?:a qu[eé] te refieres|qu[eé] quieres decir|c[oó]mo dices|me lo (?:repites|dices otra vez)"
                        r"|puedes repetir|qu[eé] dijiste|no te (?:entend|o[ií])|perd[oó]n)|^\W*(?:c[oó]mo|qu[eé])\W*$", re.I)


def sin_entender(texto, hizo=False):
    """¿La respuesta de Markai fue que no entendió, o solo una repregunta corta («¿A qué te refieres?»)? Si hizo algo
    con sus herramientas en ese turno, no."""
    texto = str(texto or "").strip()
    if hizo or not texto:
        return False
    if _NO_ENTENDI.search(texto):
        return True
    # auditoría 03/12: «¿A quién se lo envío?» o «¿Qué le digo?» son preguntas normales de una tarea, no «no entendí»
    # (dos seguidas apagaban la conversación). Solo las de no haber entendido
    frases = [f for f in re.split(r"(?<=[.!?])\s+", texto) if f.strip()]
    return len(frases) == 1 and es_pregunta(texto) and len(texto.split()) <= 12 and bool(_REPREGUNTA.search(texto))


class Conversacion:
    """El estado del modo. `reloj` se cambia en las pruebas (el tope de 5 min sin esperar 5 min)."""

    def __init__(self, reloj=time.monotonic):
        self.reloj = reloj
        self.activa = False
        self.inicio = 0.0
        self.silencios = 0     # vueltas seguidas sin voz
        self.sin_entender = 0  # vueltas seguidas en que Markai no entendió (ver respondio)
        self.vueltas = 0       # veces que se abrió el micro (para el registro)
        self.oyendo = False    # el micro está abierto para esta vuelta
        self.motivo_fin = ""

    def empezar(self):
        if self.activa:
            return False
        self.activa, self.inicio, self.silencios, self.vueltas, self.oyendo = True, self.reloj(), 0, 0, False
        self.sin_entender = 0
        self.motivo_fin = ""
        return True

    def terminar(self, motivo):
        if not self.activa:
            return False
        self.activa, self.oyendo, self.motivo_fin = False, False, motivo
        return True

    def restante(self):
        return max(0.0, self.inicio + TOPE - self.reloj()) if self.activa else 0.0

    def caducada(self):
        return self.activa and self.reloj() - self.inicio >= TOPE

    def abrir(self, ultimo_dicho=""):
        """Se abre el micro en esta vuelta: devuelve los segundos para empezar a hablar."""
        self.oyendo = True
        self.vueltas += 1
        return ESPERA_PREGUNTA if es_pregunta(ultimo_dicho) else ESPERA

    def oyo(self, voz):
        """Acabó la vuelta: con voz (un pedido) o sin ella. True si toca terminar por silencio."""
        self.oyendo = False
        self.silencios = 0 if voz else self.silencios + 1
        return self.activa and self.silencios >= SILENCIOS

    def respondio(self, entendio):
        """Markai contestó a lo oído en una vuelta. True si toca terminar: SIN_ENTENDER seguidas sin entender."""
        self.sin_entender = 0 if entendio else self.sin_entender + 1
        return self.activa and self.sin_entender >= SIN_ENTENDER
