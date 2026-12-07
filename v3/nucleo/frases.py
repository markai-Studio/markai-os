# SPDX-License-Identifier: GPL-3.0-or-later
"""frases · el catálogo de frases humanas y el filtro final.

Dentro, todo el detalle va al registro; fuera, solo una frase de este catálogo (textos en v3/idiomas/es.json).
`limpiar()` es la red de seguridad: si a un texto para la persona se le cuela algo técnico («Errno», «Traceback»,
«Connection refused»…), esa frase se quita y, si no queda nada, sale la frase genérica. El original va al registro.
"""
import logging
import re

from idioma import TEXTOS, frase

registro = logging.getLogger("markai.nucleo")

# Lo que nunca puede leer ni oír una persona (sensible a mayúsculas: «error» en español sí vale; «Error» como
# nombre de excepción, no).
PROHIBIDO = re.compile(
    r"Errno|errno|Traceback|urlopen|Connection|connection (?:refused|reset|closed)|refused|HTTP|https?://(?:127\.|localhost)"
    r"|\bNone\b|NoneType|Exception|\bError\b|\w+Error\b|\bOSError|localhost|127\.0\.0\.1|:\d{4,5}\b|\bjson\b|JSON"
    r"|\bsocket\b|timed out|Timeout|\bssl\b|SSL|\bstatus \d{3}|\b[45]\d\d (?:Too|Service|Bad|Not|Unauthorized|Forbidden)"
    r"|Too Many Requests|Service Unavailable|Internal Server|\bFile \"|line \d+, in |<\w+ object at 0x|0x[0-9a-f]{6,}"
    r"|\{\s*\"|\bstderr\b|\bstdout\b|\bpid\b|ECONN\w*|ENOENT|EACCES|Permission denied|No such file"
)

# Fin de frase: punto, cierre de pregunta o exclamación, puntos suspensivos o salto de línea.
# revisión VM 02/12: «a las 9:00 a. m.» se decía en tres trozos («a.» / «m.» / …): «a. m.», «p. m.» no cortan.
FIN_FRASE = re.compile(r"(?<!\b[ap]\.)(?<=[.!?…])\s+(?![ap]\.(?:\s|$))|\n+")


def tiene_prohibido(texto):
    return bool(PROHIBIDO.search(texto or ""))


def limpiar(texto, generica="algo_fallo"):
    """Texto para la persona sin nada técnico. Quita las frases que lo lleven; si no queda nada, la genérica."""
    if not isinstance(texto, str) or not texto.strip():
        return frase(generica)
    if not tiene_prohibido(texto):
        return texto
    registro.warning("texto técnico tapado: %r", texto[:500])
    buenas = [f for f in FIN_FRASE.split(texto) if f.strip() and not tiene_prohibido(f)]
    return " ".join(buenas) if buenas else frase(generica)


def limpiar_trozo(texto):
    """Para lo que se va escribiendo palabra a palabra: cada palabra técnica se cambia por «…»."""
    if not tiene_prohibido(texto):
        return texto
    registro.warning("trozo técnico tapado: %r", texto[:300])
    return " ".join("…" if tiene_prohibido(p) else p for p in texto.split(" "))


def respuesta(clave):
    """Respuesta ya escrita («¿qué puedes hacer?», saludos…)."""
    return TEXTOS.get("respuestas", {}).get(clave, "")


__all__ = ["frase", "limpiar", "limpiar_trozo", "tiene_prohibido", "respuesta", "FIN_FRASE"]
