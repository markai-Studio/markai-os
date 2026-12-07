# SPDX-License-Identifier: GPL-3.0-or-later
"""bienvenida · la bienvenida de la primera vez, la guía siempre a mano y un consejo al día (JC, 26/11).

- La bienvenida: 5 pasos a pantalla completa (la dibuja la cara: v3/cara/qml/Bienvenida.qml) la primera vez que la
  persona entra, después del saludo hablado del primer arranque y sin pisarse con él. Se apunta en sus ajustes
  (`bienvenida_vista`, `bienvenida_dia`) y no vuelve a salir sola; «enséñame la bienvenida otra vez» la vuelve a abrir.
- La guía: los temas del paso 2 (ejemplos de verdad, que el núcleo entiende por el camino rápido). La abren «guía»,
  «¿qué puedes hacer?», «ayúdame», el lanzador «Guía de Markai» del inicio y v3/sistema/guia. Tocar una frase la manda
  como un pedido normal: pasa por los frenos como cualquier otro.
- Un consejo al día durante la primera semana tras la bienvenida, como aviso que no roba el teclado. «no más consejos»
  los apaga (`consejos: false`); «dame consejos» los vuelve a encender una semana más.

Los textos están en v3/idiomas/es.json («guia»). Nada de esto lo ve la IA: va solo por el camino rápido
(capacidades.SOLO_RAPIDO), sin gastar el tope de tokens por juego de la IA del equipo.
"""
import datetime
import os
import pathlib
import re

from idioma import TEXTOS

# ── lo que dice la persona (ya en forma normal: rutas.normal, sin tildes ni signos) ──
_POR_FAVOR = r"(?: por favor| porfa)?"
GUIA = re.compile(r"(?:(?:abre|abreme|abrir|muestrame|ensename|ver|pon|ponme|dame|quiero ver|llevame a)(?: la| tu)? )?"
                  r"guia(?: de markai| de uso| rapida)?" + _POR_FAVOR)
BIENVENIDA = re.compile(r"(?:(?:ensename|muestrame|pon|ponme|repite|repiteme|abre|abreme|quiero ver|vuelve a (?:ensenarme"
                        r"|mostrarme|poner|abrir))(?: otra vez| de nuevo)? (?:la )?bienvenida(?: otra vez| de nuevo)?"
                        r"|(?:otra vez|de nuevo) la bienvenida)" + _POR_FAVOR)
CONSEJOS_NO = re.compile(r"(?:no (?:me des |quiero )?mas consejos|ya no (?:me des |quiero )?(?:mas )?consejos"
                         r"|(?:deja|para) de darme consejos|(?:quita|quitame|apaga|desactiva) (?:los )?consejos"
                         r"|sin consejos|no quiero consejos)" + _POR_FAVOR)
CONSEJOS_SI = re.compile(r"(?:dame consejos|(?:vuelve a darme|quiero|activa|enciende|pon) (?:los )?consejos"
                         r"|(?:vuelve|vuelvas) a darme consejos)" + _POR_FAVOR)


def entender(t):
    """«guía» / «enséñame la bienvenida otra vez» / «no más consejos» / «dame consejos» → la orden, o None."""
    if GUIA.fullmatch(t):
        return "guia"
    if BIENVENIDA.fullmatch(t):
        return "bienvenida"
    if CONSEJOS_NO.fullmatch(t):
        return "consejos_no"
    if CONSEJOS_SI.fullmatch(t):
        return "consejos_si"
    return None


# ── los textos (es.json → «guia») ──
def textos():
    return TEXTOS.get("guia", {})


def frases_de_ejemplo():
    """Todas las frases que se pueden tocar (temas del paso 2 y botones del paso 5) y las de los consejos."""
    g = textos()
    salida = [f for tema in g.get("temas", []) for f in tema.get("frases", [])]
    salida += [c["frase"] for c in g.get("conectar", []) if c.get("frase")]
    return salida + list(g.get("consejos", []))


def datos(palabra=False, nivel="equipo", oido=False):
    """Lo que la cara necesita para dibujar la bienvenida y la guía (todo texto fijo de es.json, nunca de fuera)."""
    g = textos()
    return {"pasos": g.get("pasos", []), "llamar": g.get("llamar", {}), "temas": g.get("temas", []),
            "niveles": g.get("niveles", []), "nivel_aqui": g.get("nivel_aqui", ""), "nivel_pista": g.get("nivel_pista", ""),
            "seguridad": g.get("seguridad", []), "seguridad_pie": g.get("seguridad_pie", ""),
            "conectar": g.get("conectar", []), "palabra": bool(palabra), "nivel": nivel, "oido": bool(oido)}


# ── cuándo sale sola ──
def en_vivo(cmdline="/proc/cmdline"):
    """La sesión en vivo del USB: allí no hay bienvenida (como el saludo: manda «Instalar Markai OS»)."""
    try:
        return "boot=live" in pathlib.Path(cmdline).read_text().split()
    except OSError:
        return False


def saludo_pendiente(estado=None, unidades=("/usr/lib/systemd/user", "/etc/systemd/user")):
    """¿Va a sonar todavía el saludo del primer arranque? (está instalado y aún no saludó: ~/.local/state/markai/saludado).
    Entonces la bienvenida espera a que el saludo llegue (el núcleo la abre tras su anuncio)."""
    estado = pathlib.Path(estado or os.environ.get("XDG_STATE_HOME") or pathlib.Path.home() / ".local/state") / "markai"
    instalado = any(pathlib.Path(d, "markai-saludo.service").exists() for d in unidades)
    return instalado and not (estado / "saludado").exists()


def toca(ajuste, cmdline="/proc/cmdline"):
    """¿Hay que enseñar la bienvenida sola? Una sola vez por persona y nunca en la sesión en vivo."""
    return ajuste("bienvenida_vista") is not True and not en_vivo(cmdline)


# ── el consejo del día ──
DIAS = 7   # la primera semana


def consejo_de_hoy(ajuste, hoy=None):
    """El consejo que toca hoy (texto, número) o None: uno al día, los 7 días siguientes a la bienvenida (o a «dame
    consejos»), nunca el mismo día que la bienvenida, nunca dos el mismo día, y se acaba con la lista."""
    if ajuste("consejos") is False:
        return None
    hoy = hoy or datetime.date.today()
    desde = ajuste("consejos_desde") or ajuste("bienvenida_dia")
    try:
        dias = (hoy - datetime.date.fromisoformat(str(desde))).days
    except ValueError:
        return None
    if not 1 <= dias <= DIAS or ajuste("consejo_dia") == hoy.isoformat():
        return None
    lista = textos().get("consejos", [])
    n = ajuste("consejo_n")
    n = n if isinstance(n, int) and n >= 0 else 0
    if n >= len(lista):
        return None
    g = textos()
    texto = g.get("consejo", "«{frase}»").format(frase=lista[n])
    return f"{texto} {g.get('consejo_pie', '')}".strip(), n
