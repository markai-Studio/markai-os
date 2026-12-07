# SPDX-License-Identifier: GPL-3.0-or-later
"""fotos_sistema · «vuelve como estaba antes de instalar los controladores» (JC 24/11).

La foto la guarda el brazo (root) solo, antes de instalar controladores, actualizar el sistema o poner una actualización
de Markai (y a mano: «haz una foto del sistema», como mucho una por hora): la lista de programas con sus versiones.
Aquí:
  1. «vuelve como estaba…» → el brazo MIRA (foto.ver, sin permiso) y dice qué haría: quitar, volver a poner, bajar de
     versión. Ese plan, con su huella, se guarda en PLANES: lo ha dicho el brazo, no la IA.
  2. La pregunta «¿Vuelvo el sistema a como estaba?» enseña ese plan; con el «sí», el brazo vuelve a calcularlo y solo
     sigue si sale exactamente el mismo (foto.volver con la huella). Antes de tocar nada, guarda otra foto: la vuelta
     también se puede deshacer.
Lo básico del sistema (arranque, núcleo, systemd…) y la seguridad (cortafuegos, ssh, AppArmor, parches automáticos) nunca
se quitan ni se bajan de versión; lo que ya no está en las fuentes se dice, no se inventa. Si el plan quita algo que trae
el sistema o baja algo de versión (un parche que se pierde), solo con el botón de la pantalla (revisión 24/11).
"""
import re

import frenos
from herramientas import Resultado

PLANES = {}   # (foto, huella) → (el plan en palabras, tal como lo dio el brazo; ¿pide el botón?)
TIPOS = ("controladores", "actualizar", "markai", "manual", "volver")


def tipo_de(texto):
    """«antes de instalar los controladores» → controladores; «la actualización de Markai» → markai…"""
    t = frenos._normal(texto or "")
    if re.search(r"controlador|driver|draiver|nvidia|grafica", t):
        return "controladores"
    if re.search(r"actualiz|update", t):
        return "markai" if "markai" in t else "actualizar"
    if re.search(r"(?:la|una) (?:vuelta|restauracion)|volver", t):
        return "volver"
    return ""


async def ejecutar(args, brazo):
    que = str(args.get("que", "") or "").lower()
    try:
        r = await brazo.hacer("respaldo.punto_restauracion", {"que": que})
    except Exception:
        r = {"ok": False}
    texto = str(r.get("texto") or "")
    if not r.get("ok"):
        return Resultado(texto or "Eso solo lo puedo hacer en el equipo instalado.", ok=False,
                         motivo=str(r.get("motivo") or "no_disponible"))
    datos = r.get("datos") or {}
    if que == "tomar" or datos.get("nada") or not (datos.get("foto") and datos.get("plan")):
        return Resultado(texto)
    PLANES[(str(datos["foto"]), str(datos["plan"]))] = (str(datos.get("resumen") or texto)[:400],
                                                        datos.get("boton") is not False)   # en la duda, el botón
    return Resultado(texto, datos={"confirmar": {
        "herramienta": "respaldo", "accion": "volver_sistema",
        "args": {"foto": str(datos["foto"]), "plan": str(datos["plan"])}, "texto": "vuelve el sistema como estaba"}})


# ───────────────────────── frases (camino rápido, sin IA) ─────────────────────────
_SIS = r"(?:el |mi )?(?:sistema|computador|equipo|pc|compu|portatil)"
TOMA = re.compile(rf"(?:haz|hazme|toma|tomale|saca|sacale|guarda|crea|creame)(?: una)? (?:foto|instantanea|punto de "
                  rf"restauracion|copia)(?: de como esta)? (?:del|de el|de mi|al) (?:sistema|computador|equipo|pc)"
                  rf"|(?:guarda|guardame) como esta {_SIS}|(?:haz|crea|creame)(?: un)? punto de restauracion")
VUELVE = re.compile(rf"(?:vuelve|devuelve|deja|regresa|restaura|pon|ponme)(?: {_SIS})? (?:a )?como estaba"
                    rf"(?: {_SIS})?(?: antes)?(?: de (?P<que>.+))?"
                    rf"|(?:vuelve|regresa) atras (?:el |mi )?(?:sistema|computador|equipo)"
                    rf"|restaura {_SIS}"
                    r"|(?:deshaz|quita|revierte|devuelve) (?:la |las |lo de la )?(?:ultima )?(?:actualizacion(?:es)?|"
                    r"instalacion) (?P<que2>(?:de|del) (?:sistema|markai|los controladores|los drivers|la grafica))")
VER = re.compile(r"(?:que|cuales) fotos (?:del sistema|de sistema) (?:hay|tengo|tienes|guardaste)"
                 r"|(?:tienes|hay) (?:alguna )?foto del sistema")


def entender(t):
    if TOMA.fullmatch(t):
        return ("hacer", "respaldo", "punto_restauracion", {"que": "tomar"})
    if VER.fullmatch(t):
        return ("hacer", "respaldo", "punto_restauracion", {"que": "ver"})
    m = VUELVE.fullmatch(t)
    if m:
        que = m.group("que") or m.group("que2") or ""
        # «vuelve como estaba» sin decir de qué ni del sistema es deshacer lo último de Markai (no esto)
        if not que and not re.search(r"sistema|computador|equipo|\bpc\b|compu|portatil", t):
            return None
        return ("hacer", "respaldo", "punto_restauracion", {"que": tipo_de(t) or "ver"})
    return None


# ───────────────────────── frenos ─────────────────────────
# Tras leer algo de fuera, solo si la persona lo pidió de verdad con sus palabras (revisión 24/11: antes bastaba
# «sistema», «equipo» o «foto» en cualquier frase)
_PIDE = re.compile(r"punto de restauracion|(?:fotos?|instantanea) (?:del|de el|de mi|al) (?:sistema|computador|equipo|pc)"
                   r"|como estaba|(?:guarda|guardame) como esta"
                   r"|(?:restaura|revierte|regresa|vuelve atras) (?:el |mi )?(?:sistema|computador|equipo)"
                   r"|(?:deshaz|quita|revierte) (?:la |las )?(?:ultima )?(?:actualizacion|instalacion)")


def freno(herramienta, args, tarea, trabajo, leyo_de_fuera):
    t = frenos._normal(tarea)
    if leyo_de_fuera and not _PIDE.search(t):
        return frenos.BLOQUEADO, "quiere tocar el sistema, que tú no pediste, después de leer contenido de fuera"
    if herramienta == "foto_sistema":
        return frenos.LIBRE, ""   # guardarla o mirar qué cambiaría no quita nada
    if herramienta == "volver_foto":
        guardado = PLANES.get((str(args.get("foto", "")), str(args.get("plan", ""))))
        if guardado is None:
            return frenos.BLOQUEADO, "primero tengo que mirar qué cambiaría; dime «vuelve el sistema como estaba»"
        plan, boton = guardado
        return (frenos.CON_OK if boton else frenos.CON_VOZ), plan
    return None
