# SPDX-License-Identifier: GPL-3.0-or-later
"""aprende · Markai aprende (JC 26/11, aprobado para la beta: «dale»).

Tres cosas, todas por el camino rápido (sin IA, sin gastar tokens) y en un archivo de la persona
(~/.local/share/markai/aprendido.json, 0600, junto a la ficha):

1. Rutinas que le enseña. «Markai, aprende: cuando diga modo trabajo, abre el correo, la agenda y pon música
   tranquila». Después, «modo trabajo» hace todo en orden. Cada paso se guarda como lo dijo ella (un pedido de texto)
   y, cada vez que se usa, vuelve a pasar por el núcleo y los frenos como si lo dijera en ese momento: nunca se guarda
   un «sí» ni se salta una confirmación (lo que la pedía la sigue pidiendo; tras «Markai», lo que cambia algo
   pide su «sí» como siempre). «qué rutinas tengo», «borra la rutina modo trabajo», «cambia modo trabajo: …» y
   «haz modo trabajo los lunes a las 9» (un temporizador de systemd de la persona, Persistent=true: si el equipo
   estaba apagado, la hace al encender y desbloquear).
2. Lo que aprende cuando lo corrige. «no, cuando digo Pedro es Pedro Gómez», «cuando digo la oficina me refiero a la
   carpeta Trabajo/Oficina», «a eso llámalo la oficina». El camino rápido entiende el pedido con lo aprendido y la IA
   ve, solo si viene a cuento, una línea corta. Las webs que ya recuerda webs.py («cloud» → claude.ai) salen en la
   misma lista. «¿qué has aprendido?» lo enseña; se puede olvidar uno o todo.
3. Lo que propone por costumbre. Si pide lo mismo (cosas seguras: abrir, el resumen, la copia…) 3 veces en días
   distintos a una hora parecida (±1 h) o el mismo día de la semana, se lo propone UNA vez («¿quieres que lo haga yo
   solo cada lunes a las 9:00 a. m.?»), sin robarle el teclado ni abrir el micrófono. «Sí» → una rutina programada;
   «no» → no lo vuelve a proponer. «no me propongas costumbres» lo apaga.

Seguridad (lo primero):
- Solo aprende de lo que la persona dice o escribe: entender() lo llama el camino rápido con SU frase; la IA no tiene
  ninguna acción para enseñar, cambiar ni programar nada (capacidades.SOLO_RAPIDO), así que nada leído de fuera
  (correo, web, archivos, el celular u otros equipos) puede enseñarle una rutina ni un nombre.
- Tras «Markai» (pudo ser la tele), todo cambio de lo aprendido (rutinas, programas, nombres, webs, borrar u
  olvidar) pide un «sí» hablado (lo hace el núcleo). Y siempre, la diga quien la diga, un nombre que ya
  significaba algo o una web que no lleva el nombre que se dijo (revisión 26/11).
- Nada aprendido lleva claves, tarjetas ni cuentas (frenos.dicta_clave): ni en el nombre, ni en los pasos, ni en los
  alias.
- Un alias no puede llevar un correo o un teléfono nuevo sin un «sí» (como los contactos de la ficha, auditoría 22/11):
  si no, «mándale esto a mi jefe» podría salir hacia otra dirección.
- El nombre de una rutina no pisa una frase del sistema («para», «sí», «no», «deshaz», «qué hora es»…).
- Topes: 20 rutinas, 8 pasos por rutina, 50 nombres.

JC 29/11: además aprende de sus errores (aprende_errores.py): RECETAS de lo que costó lograr en la terminal y GUSTOS
por corrección («no, en Spotify» dos veces, o «prefiero Spotify para la música»). «¿Qué has aprendido?» y «olvida …»
los incluyen.
"""
import datetime
import hashlib
import json
import os
import pathlib
import re
import statistics
import time
import unicodedata

import aprende_errores
import frenos
import repetir
import rutas
import webs

MAX_RUTINAS = 20
MAX_PASOS = 8
MAX_ALIAS = 50
MAX_USOS = 300
DIAS_USOS = 70        # lo que pidió hace más de esto ya no cuenta para la costumbre
VECES = 3             # tres días distintos
MARGEN_MIN = 60       # a una hora parecida: ±1 h
CADUCA_ESO = 600      # «a eso llámalo X» vale para lo abierto en los últimos 10 minutos
SCRIPT = "/usr/lib/markai/v3/sistema/rutina"

# Las cosas seguras y repetibles que se pueden proponer por costumbre (nunca enviar, borrar, instalar ni pagar)
SEGURAS = {("apps", "abrir"), ("web", "abrir"), ("archivos", "abrir"), ("archivos", "listar"),
           ("medios", "reproducir"), ("sistema", "resumen"), ("respaldo", "copia"), ("web", "clima")}

# Frases del sistema que una rutina o un nombre nunca pueden pisar (además de lo que ya entiende el camino rápido)
RESERVADAS = {"si", "sii", "no", "nop", "para", "parar", "paralo", "stop", "basta", "ok", "okay", "vale", "listo",
              "dale", "hazlo", "claro", "cancela", "cancelar", "deshaz", "deshacer", "ayuda", "hola", "gracias",
              "muchas gracias", "adios", "chao", "markai", "nada", "todo", "eso", "esto", "sigue", "continua", "fin",
              "fin del dictado", "que hora es", "que dia es", "configura", "confirma", "confirmo", "acepto", "de una",
              "perfecto", "bueno", "correcto", "repite", "otra vez", "si señor", "no gracias"}

TEXTOS = {
    "nombre_mal": "Ese nombre no me sirve para una rutina: usa de 3 a 40 letras, sin signos (por ejemplo, «modo trabajo»).",
    "nombre_pisa": "«{nombre}» ya significa algo para mí. Ponle otro nombre a la rutina.",
    "sin_corte": ("No sé dónde acaba el nombre y dónde empiezan los pasos. Dímelo así: «aprende: cuando diga modo "
                  "trabajo, abre el correo y pon música»."),
    "sin_pasos": "¿Qué hago cuando digas «{nombre}»? Dímelo así: «aprende: cuando diga {nombre}, abre el correo y pon música».",
    "muchos_pasos": "Como mucho {n} pasos por rutina. Divídela en dos (por ejemplo, «{nombre}» y «{nombre} 2»).",
    "muchas_rutinas": "Ya tengo {n} rutinas, que es el tope. Borra alguna que no uses («borra la rutina …»).",
    "paso_mal": "El paso «{paso}» no lo guardo: {motivo}.",
    "secreto": "Eso lleva algo que parece una clave, una tarjeta o una cuenta: no lo aprendo.",
    "aprendida": "Aprendido: cuando digas «{nombre}», hago esto en orden: {pasos}. Lo que necesite tu «sí», te lo seguiré preguntando.",
    "cambiada": "Cambiada: «{nombre}» ahora hace {pasos}.",
    "confirmar_rutina": "¿Aprendo la rutina «{nombre}»: {pasos}?",
    "confirmar_cambio": "¿Cambio la rutina «{nombre}» por {pasos}?",
    "no_existe": "No tengo ninguna rutina «{nombre}». {lista}",
    "ninguna": "Aún no tienes rutinas. Enséñame una así: «aprende: cuando diga modo trabajo, abre el correo y pon música».",
    "rutinas": "Tus rutinas:",
    "borrada": "Borrada la rutina «{nombre}».",
    "programada": "Listo: {cuando} hago «{nombre}» yo solo. Si a esa hora el equipo está apagado, la hago al encenderlo.",
    "confirmar_programar": "¿Hago «{nombre}» yo solo {cuando}?",
    "desprogramada": "Listo: ya no hago «{nombre}» sola. La rutina sigue ahí para cuando la digas.",
    "no_programada": "«{nombre}» no estaba programada.",
    "no_programo": "No he podido programarla. Pídemelo otra vez en un rato.",
    "empieza": "{nombre}: {n} pasos.",
    "dentro": "Una rutina no puede llamar a otra rutina ni enseñarme cosas: me salto «{paso}».",
    "rutina_no": "Vale, no lo hago y dejo ahí la rutina «{nombre}».",
    "alias_listo": "Aprendido: cuando digas «{dicho}», entiendo «{es}».",
    "alias_web": "Aprendido: «{dicho}» es {web}.",
    "alias_orden": ("Eso suena a una orden, no a un nombre. Para órdenes, enséñame una rutina: «aprende: cuando diga "
                    "{dicho}, …»."),
    "alias_mal": "Ese nombre no me sirve: usa una o varias palabras tuyas (de 3 a 40 letras), no una palabra de todos los días.",
    "alias_pisa": "«{dicho}» ya significa algo para mí: no lo cambio.",
    "alias_muchos": "Ya tengo {n} nombres aprendidos, que es el tope. Olvida alguno que no uses.",
    "alias_destino": "¿Apunto que «{dicho}» es {es}? A partir de ahora, lo que mande a «{dicho}» irá ahí.",
    "alias_confirmar": "¿Apunto que cuando digas «{dicho}» entiendo «{es}»?",
    "alias_web_confirmar": "¿Apunto que «{dicho}» es {web}? A partir de ahora, «abre {dicho}» abrirá esa web.",
    "alias_web_cambio": "Ojo: «{dicho}» ahora es {antes}. ¿Lo cambio por {web}?",
    "confirmar_borrar": "¿Borro la rutina «{nombre}»?",
    "confirmar_desprogramar": "¿Dejo de hacer «{nombre}» yo solo?",
    "confirmar_olvidar": "¿Olvido {que}?",
    "eso_no_se": ("¿A qué le pongo ese nombre? Ábrelo primero o dímelo así: «cuando digo la oficina me refiero a la "
                  "carpeta Trabajo/Oficina»."),
    "nada": ("Aún no he aprendido nada tuyo. Puedes enseñarme rutinas («aprende: cuando diga modo trabajo, abre el "
             "correo»), nombres («cuando digo la oficina me refiero a la carpeta Trabajo/Oficina») y gustos "
             "(«prefiero Spotify para la música»)."),
    "ver": "Lo que he aprendido de ti:",
    "ver_pie": ("Para olvidar uno: «olvida lo aprendido de …», «olvida la receta de …» u «olvida que prefiero …»; "
                "para todo: «olvida todo lo que has aprendido»."),
    "olvidado": "Olvidado: {que}.",
    "no_encuentro": "No he aprendido nada con «{que}». {lista}",
    "confirmar_todo": ("¿Olvido todo lo que he aprendido de ti (rutinas, nombres, webs, gustos y recetas)? Toca «Sí» si "
                       "de verdad quieres."),
    "todo_olvidado": "Listo: olvidé todo lo que había aprendido (lo de antes quedó en la papelera).",
    "costumbres_no": "Vale: ya no te propongo hacer cosas por costumbre. Para volver: «proponme costumbres».",
    "costumbres_si": "Vale: si veo que pides algo siempre a la misma hora, te propondré hacerlo yo solo.",
    "propuesta": "Veo que sueles pedirme «{texto}» a la misma hora. ¿Quieres que lo haga yo solo {cuando}?",
    "propuesta_si": "Listo: {cuando} hago «{texto}» yo solo. Para quitarlo: «borra la rutina {texto}».",
    "propuesta_no": "Vale, no te lo vuelvo a proponer.",
    "propuesta_dejada": "Vale, lo dejo así.",
}


def texto(clave, **datos):
    t = TEXTOS[clave]
    try:
        return t.format(**datos) if datos else t
    except (KeyError, IndexError):
        return t


# ───────────────────────── el archivo ─────────────────────────
def _ruta():
    return frenos.DATOS / "aprendido.json"


def _vacio():
    return {"rutinas": {}, "alias": {}, "usos": [], "no_proponer": [], "propuestas": [], "sin_costumbres": False}


_CACHE = {"clave": None, "datos": _vacio()}


def _limpio(d):
    """Lo leído, comprobado (el archivo es suyo, pero si se rompe o lo toca otro programa no debe colar nada raro)."""
    salida = _vacio()
    if not isinstance(d, dict):
        return salida
    for k, r in (d.get("rutinas") or {}).items() if isinstance(d.get("rutinas"), dict) else ():
        if not (isinstance(k, str) and isinstance(r, dict) and isinstance(r.get("pasos"), list)):
            continue
        pasos = [p for p in r["pasos"] if isinstance(p, str) and 0 < len(p) <= 200][:MAX_PASOS]
        rid = r.get("id")
        if not pasos or not (isinstance(rid, str) and re.fullmatch(r"[0-9a-f]{10}", rid)):
            continue
        prog = r.get("programa")
        if not (isinstance(prog, dict) and all(isinstance(prog.get(c), str) for c in ("cada", "hora", "frase"))):
            prog = None
        salida["rutinas"][k] = {"nombre": str(r.get("nombre") or k)[:60], "pasos": pasos, "id": rid, "programa": prog,
                                "costumbre": bool(r.get("costumbre")), "t": float(r.get("t") or 0)}
    for k, a in (d.get("alias") or {}).items() if isinstance(d.get("alias"), dict) else ():
        if isinstance(k, str) and isinstance(a, dict) and isinstance(a.get("es"), str) and isinstance(a.get("dicho"), str):
            salida["alias"][k] = {"dicho": a["dicho"][:60], "es": a["es"][:160], "t": float(a.get("t") or 0)}
    salida["usos"] = [u for u in (d.get("usos") or []) if isinstance(u, list) and len(u) == 3
                      and isinstance(u[0], (int, float)) and isinstance(u[1], str) and isinstance(u[2], str)][-MAX_USOS:]
    for campo in ("no_proponer", "propuestas"):
        salida[campo] = [x for x in (d.get(campo) or []) if isinstance(x, str)][-200:]
    salida["sin_costumbres"] = bool(d.get("sin_costumbres"))
    return salida


def _leido():
    """Lo aprendido, para mirar (no tocar). Se relee solo si el archivo cambió: el camino rápido mira las rutinas en
    cada frase y no puede gastar en eso."""
    ruta = _ruta()
    try:
        st = ruta.stat()
    except OSError:
        _CACHE["clave"], _CACHE["datos"] = None, _vacio()
        return _CACHE["datos"]
    clave = (str(ruta), st.st_mtime_ns, st.st_size)
    if _CACHE["clave"] != clave:
        try:
            _CACHE["datos"] = _limpio(json.loads(ruta.read_text()))
        except (OSError, ValueError):
            _CACHE["datos"] = _vacio()
        _CACHE["clave"] = clave
    return _CACHE["datos"]


def leer():
    """Una copia para cambiar y luego guardar()."""
    return json.loads(json.dumps(_leido()))


def guardar(d):
    ruta = _ruta()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    nuevo = ruta.with_suffix(".nuevo")
    fd = os.open(nuevo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(nuevo, ruta)
    _CACHE["clave"] = None


def _a_la_papelera():
    """Antes de borrar o cambiar algo, lo de antes va a la papelera (nada se borra para siempre)."""
    ruta = _ruta()
    if not ruta.is_file() or ruta.is_symlink():
        return None
    try:
        import herramientas
        copia = herramientas._sitio_en_papelera(herramientas.TRABAJO, "aprendido-markai.json")
        fd = os.open(copia, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(ruta.read_text())
        return copia
    except OSError:
        return None


# ───────────────────────── texto ─────────────────────────
def _plano(texto):
    """Minúsculas y sin tildes letra por letra (la ñ se queda): mismas posiciones que el original."""
    return "".join("ñ" if c in "ñÑ" else unicodedata.normalize("NFD", c)[0] for c in str(texto)).lower()


def clave(texto):
    """«Modo Trabajo» → «modo trabajo»: sin tildes, sin signos, espacios simples."""
    t = re.sub(r"[^a-z0-9ñ/._@\- ]", " ", _plano(texto))
    return " ".join(t.split()).strip(" .-_/")


def _nombre(texto):
    """La clave de un nombre de rutina: solo letras, cifras y espacios."""
    return " ".join(re.sub(r"[^a-z0-9ñ ]", " ", _plano(texto)).split())


def _id(k):
    return hashlib.sha1(k.encode()).hexdigest()[:10]


def _original(texto):
    """El texto sin «Markai» delante ni signos al final, en NFC y con espacios simples."""
    import rapido
    t = re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(texto))).strip(" ¿?¡!.")
    return rapido.SIN_MARKAI.sub("", t, count=1).strip(" ¿?¡!.,")


_DELANTE = re.compile(r"^(?:(?:oye|markai|bueno|mira|por favor|porfa|perdon|ojo)\b[\s,.:;!¡]*|no\s*[,.:;!]\s*)+")


def _sin_delante(original, plano):
    m = _DELANTE.match(plano)
    return (original[m.end():], plano[m.end():]) if m else (original, plano)


# Lo que empieza una orden (el principio de cada paso): imperativos e infinitivos de todos los días
_ORDEN = re.compile(r"(?:oye )?(?:abre|abrir|abreme|abrime|pon|ponme|ponle|poner|cierra|cerrar|cierrame|sube|subir|baja"
                    r"|bajar|apaga|apagar|enciende|encender|prende|prender|busca|buscar|buscame|dame|dime|muestra"
                    r"|muestrame|ensename|haz|hazme|hacer|inicia|iniciar|reproduce|reproducir|lee|leeme|leer|crea"
                    r"|crear|creame|manda|mandar|mandale|envia|enviar|enviale|escribe|escribir|escribele|activa|activar"
                    r"|desactiva|desactivar|silencia|silenciar|quita|quitar|quitame|recuerdame|anota|anotame|apunta"
                    r"|apuntame|agrega|agregame|anade|llama|llamar|llamame|empieza|empezar|toca|tocar|lanza|revisa"
                    r"|revisar|revisame|mira|mirar|organiza|organizar|copia|copiar|guarda|guardar|imprime|imprimir"
                    r"|conecta|conectar|desconecta|limpia|limpiar|vacia|vaciar|borra|borrar|elimina|eliminar|instala"
                    r"|instalar|actualiza|actualizar|programa|cuentame|avisame|despiertame|traeme|descarga|descargar"
                    r"|comprime|comprimir|convierte|cambia|cambiar|deja|dejame|sincroniza|haz una|saca|sacame)\b")
_ARTICULO = re.compile(r"(?:el|la|los|las|mi|mis|un|una|tu|tus|su|sus)\b")
_SI_NO = re.compile(r"(?:(?:si|sii|no|nop|dale|vale|ok|okay|claro|hazlo|confirma\w*|acepta\w*|de una|listo|correcto"
                    r"|adelante|hagale|hagalo|envialo|mandalo|borralo|instalalo)\b[\s,.!]*)+")


def _es_orden(trozo):
    return bool(_ORDEN.match(rutas.normal(trozo)))


# ───────────────────────── rutinas ─────────────────────────
def rutinas():
    return _leido()["rutinas"]


def _lista_pasos(pasos):
    return " → ".join(f"«{p}»" for p in pasos)


def _problema_nombre(nombre, propia=None):
    """None si «nombre» vale para una rutina nueva (o para cambiar `propia`); si no, la frase que lo dice."""
    k = _nombre(nombre)
    if not re.fullmatch(r"[a-z0-9ñ][a-z0-9ñ ]{1,39}", k) or len(k.replace(" ", "")) < 3 or len(k.split()) > 5:
        return texto("nombre_mal")
    if k in RESERVADAS or _SI_NO.fullmatch(k) or frenos.RESPUESTA_CORTA.fullmatch(k):
        return texto("nombre_pisa", nombre=k)
    import rapido
    if rapido.PARAR.fullmatch(k):
        return texto("nombre_pisa", nombre=k)
    _IGNORAR[0] = True   # lo que ya entiende el camino rápido, sin mirar las rutinas que hay
    try:
        r = rapido.mirar(nombre)
    finally:
        _IGNORAR[0] = False
    if r is not None and not (r[0] == "decir" and not any(p.search(k) for p, _ in rapido.NUNCA)):
        return texto("nombre_pisa", nombre=k)   # un saludo («buenos días») sí se puede volver rutina
    import recuerdo
    if recuerdo.es_olvidar(nombre) or frenos.dicta_clave(nombre):
        return texto("nombre_pisa", nombre=k)
    otro = entender(nombre)   # «qué rutinas tengo», «olvida lo aprendido»… (la misma rutina, al cambiarla, sí)
    if otro is not None and not (otro[1] == "rutina" and otro[2].get("nombre") == propia):
        return texto("nombre_pisa", nombre=k)
    return None


_IGNORAR = [False]


def _paso_mal(paso):
    """Por qué un paso no se guarda, o None. Un paso es lo que diría la persona: una orden, nunca un «sí»."""
    n = rutas.normal(paso).strip()
    if len(n) < 2:
        return "está vacío"
    if len(paso) > 200:
        return "es muy largo"
    if frenos.dicta_clave(paso):
        return "lleva algo que parece una clave"
    import rapido
    if _SI_NO.fullmatch(n) or frenos.RESPUESTA_CORTA.fullmatch(n) or rapido.PARAR.fullmatch(n) or n in RESERVADAS:
        return "una rutina nunca guarda un «sí», un «no» ni un «para»: lo que necesite tu «sí» te lo pregunto cada vez"
    if entender(paso) is not None:
        return "una rutina no puede enseñarme cosas ni llamar a otra rutina"
    return None


def _cortar_pasos(texto_pasos):
    """«abre el correo, la agenda y pon música» → [«abre el correo», «abre la agenda», «pon música»]. Un trozo que
    empieza con una orden es un paso nuevo; uno que empieza con un artículo sigue la orden de antes («la agenda» →
    «abre la agenda»); lo demás es parte del paso de antes («pon música de Shakira y Juanes»)."""
    import rapido
    t = texto_pasos.strip(" ,.;:")
    pasos = []   # [inicio, fin, texto propio o None]
    for a, b in rapido._partes(t):
        trozo = t[a:b].strip(" ,.;:")
        if not trozo:
            continue
        n = rutas.normal(trozo)
        if not pasos or _es_orden(trozo):
            pasos.append([a, b, None])
            continue
        anterior = pasos[-1]
        hecho = anterior[2] if anterior[2] is not None else t[anterior[0]:anterior[1]]
        verbo = hecho.split()[0] if hecho.split() and _es_orden(hecho) else ""
        if verbo and _ARTICULO.match(n):
            pasos.append([a, b, f"{verbo} {trozo}"])
        else:
            if anterior[2] is not None:
                anterior[2] = anterior[2] + t[anterior[1]:b]
            anterior[1] = b
    return [(p[2] if p[2] is not None else t[p[0]:p[1]]).strip(" ,.;:") for p in pasos]


def preparar_rutina(nombre, texto_pasos, cambiar=False):
    """Comprueba una rutina antes de guardarla. {"ok", "texto"} y, si vale, «clave», «nombre», «pasos», «nueva»."""
    nombre = " ".join(str(nombre).split()).strip(" ,.;:«»\"'")
    if frenos.dicta_clave(f"{nombre} {texto_pasos}"):
        return {"ok": False, "texto": texto("secreto")}
    k = _nombre(nombre)
    existe = k in rutinas()
    problema = _problema_nombre(nombre, propia=k if existe else None)
    if problema:
        return {"ok": False, "texto": problema}
    if not str(texto_pasos or "").strip(" ,.;:"):
        return {"ok": False, "texto": texto("sin_pasos", nombre=k)}
    import rapido
    for a, b in rapido._partes(str(texto_pasos)):   # ni un «sí» suelto metido entre los pasos («…y sí»)
        trozo = rutas.normal(str(texto_pasos)[a:b]).strip()
        if _SI_NO.fullmatch(trozo) or frenos.RESPUESTA_CORTA.fullmatch(trozo):
            return {"ok": False, "texto": texto("paso_mal", paso=str(texto_pasos)[a:b].strip(), motivo=(
                "una rutina nunca guarda un «sí», un «no» ni un «para»: lo que necesite tu «sí» te lo pregunto "
                "cada vez"))}
    pasos = _cortar_pasos(str(texto_pasos))
    if not pasos:
        return {"ok": False, "texto": texto("sin_pasos", nombre=k)}
    if len(pasos) > MAX_PASOS:
        return {"ok": False, "texto": texto("muchos_pasos", n=MAX_PASOS, nombre=k)}
    for p in pasos:
        motivo = _paso_mal(p)
        if motivo:
            return {"ok": False, "texto": texto("paso_mal", paso=p, motivo=motivo)}
        if _nombre(p) == k or _nombre(p) in rutinas():
            return {"ok": False, "texto": texto("paso_mal", paso=p, motivo="una rutina no puede llamar a otra rutina")}
    if not existe and len([r for r in rutinas().values()]) >= MAX_RUTINAS:
        return {"ok": False, "texto": texto("muchas_rutinas", n=MAX_RUTINAS)}
    return {"ok": True, "clave": k, "nombre": nombre if not existe else rutinas()[k]["nombre"], "pasos": pasos,
            "nueva": not existe, "cambiar": cambiar or existe,
            "texto": texto("cambiada" if existe else "aprendida", nombre=k, pasos=_lista_pasos(pasos))}


def guardar_rutina(prep):
    """Guarda lo que preparó preparar_rutina (tras el «sí», si hizo falta). Devuelve la frase para la persona."""
    d = leer()
    k = prep["clave"]
    vieja = d["rutinas"].get(k)
    if vieja:
        _a_la_papelera()
    d["rutinas"][k] = {"nombre": prep["nombre"], "pasos": list(prep["pasos"]), "id": _id(k),
                       "programa": vieja.get("programa") if vieja else None, "costumbre": False, "t": time.time()}
    guardar(d)
    frenos.registrar("aprende", que="rutina", pasos=len(prep["pasos"]))
    return prep["texto"]


def borrar_rutina(k):
    """Quita la rutina (lo de antes, a la papelera). Devuelve la rutina quitada o None."""
    d = leer()
    r = d["rutinas"].pop(k, None)
    if r is None:
        return None
    _a_la_papelera()
    guardar(d)
    frenos.registrar("aprende", que="borrar_rutina")
    return r


def por_id(rid):
    """La rutina (clave, datos) de ese id (lo que manda el temporizador), o (None, None)."""
    for k, r in rutinas().items():
        if r["id"] == rid:
            return k, r
    return None, None


def ver_rutinas():
    rs = rutinas()
    if not rs:
        return texto("ninguna")
    lineas = [texto("rutinas")]
    for r in rs.values():
        cuando = f" ({r['programa']['frase']}{', por costumbre' if r['costumbre'] else ''})" if r["programa"] else ""
        lineas.append(f"• «{r['nombre']}»: {_lista_pasos(r['pasos'])}{cuando}")
    return "\n".join(lineas)


def _lista_corta():
    rs = [r["nombre"] for r in rutinas().values() if not r["costumbre"]]
    return ("Tus rutinas: " + ", ".join(f"«{n}»" for n in rs[:8]) + ".") if rs else ""


def _rutina_en(plano):
    """La rutina cuyo nombre es este texto (la más larga que encaje entera), o None."""
    k = _nombre(plano)
    r = rutinas().get(k)
    return k if r is not None and not r["costumbre"] else None


# ── programar una rutina (como repetir.py: un temporizador de systemd de la persona) ──
def unidades():
    return pathlib.Path(os.environ.get("MARKAI_UNIDADES") or pathlib.Path.home() / ".config" / "systemd" / "user")


def _unidad(rid):
    return f"markai-rutina-{rid}"


def calendario(cada, hora):
    """(«los lunes», «09:00») → (OnCalendar, «cada lunes a las 9:00 a. m.») o (None, pregunta). Lo arma repetir."""
    return repetir.calendario(cada, hora)


async def programar(k, cada, hora, orden):
    """Pone (o cambia) el temporizador de la rutina `k`. orden: async (*argv) → (código, salida), como brazo._orden.
    Devuelve (bien, frase)."""
    r = rutinas().get(k)
    if r is None:
        return False, texto("no_existe", nombre=k, lista=_lista_corta())
    cal, frase_cada = calendario(cada, hora)
    if not cal:
        return False, frase_cada
    nombre = _unidad(r["id"])
    carpeta = unidades()
    desc = "".join(c for c in r["nombre"] if c.isprintable())[:60].replace("%", "%%")
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        # el id (10 cifras hexadecimales) es lo único que lleva la orden: el nombre y los pasos los busca el núcleo
        (carpeta / f"{nombre}.service").write_text(
            f"[Unit]\nDescription=Markai · rutina: {desc}\nAfter=markai-nucleo.service\n\n[Service]\nType=oneshot\n"
            f"ExecStart=/usr/bin/python3 {SCRIPT} {r['id']}\n")
        (carpeta / f"{nombre}.timer").write_text(
            f"[Unit]\nDescription=Markai · rutina ({frase_cada.replace('%', '%%')}): {desc}\n\n[Timer]\n"
            f"OnCalendar={cal}\nPersistent=true\nAccuracySec=1s\n\n[Install]\nWantedBy=timers.target\n")
    except OSError:
        return False, texto("no_programo")
    await orden("systemctl", "--user", "daemon-reload")
    codigo, _ = await orden("systemctl", "--user", "enable", "--now", f"{nombre}.timer")
    if codigo != 0:
        for f in (f"{nombre}.timer", f"{nombre}.service"):
            (carpeta / f).unlink(missing_ok=True)
        return False, texto("no_programo")
    d = leer()
    if k in d["rutinas"]:
        d["rutinas"][k]["programa"] = {"cada": str(cada)[:60], "hora": str(hora)[:10], "frase": frase_cada}
        guardar(d)
    frenos.registrar("aprende", que="programar")
    return True, frase_cada


async def desprogramar(rutina, orden):
    """Quita el temporizador de una rutina (sus archivos, a la papelera). True si había uno."""
    nombre = _unidad(rutina["id"])
    carpeta = unidades()
    habia = (carpeta / f"{nombre}.timer").exists()
    await orden("systemctl", "--user", "disable", "--now", f"{nombre}.timer")
    for f in (f"{nombre}.timer", f"{nombre}.service"):
        unidad = carpeta / f
        if unidad.is_file() and not unidad.is_symlink():
            try:
                import herramientas
                import shutil
                shutil.copy2(unidad, herramientas._sitio_en_papelera(herramientas.TRABAJO, f))
            except OSError:
                pass
        unidad.unlink(missing_ok=True)
    await orden("systemctl", "--user", "daemon-reload")
    d = leer()
    for k, r in d["rutinas"].items():
        if r["id"] == rutina["id"] and r.get("programa"):
            r["programa"] = None
            guardar(d)
            break
    return habia or bool(rutina.get("programa"))


# ───────────────────────── nombres que aprende al corregirlo ─────────────────────────
# Lo mismo que frenos._DATO_DE_CONTACTO (6 cifras o más) y, además, un correo dicho en voz: «pedro arroba gmail
# punto com», «pedro at gmail dot com» (revisión 26/11)
_CORREO_DICHO = re.compile(r"\b[a-z0-9ñ._-]+\s+(?:arroba|at)\s+[a-z0-9ñ.-]+(?:\s+(?:punto|dot)\s+[a-z]{2,24})+\b")


def es_destino(texto_):
    """¿Lleva un correo o un teléfono? (entonces el alias puede cambiar a dónde sale algo: pide su «sí»)."""
    p = _plano(texto_)
    return bool(frenos._DATO_DE_CONTACTO.search(p) or _CORREO_DICHO.search(p))


def _web_de(es):
    """«Claude», «la web claude.ai» → "https://claude.ai"; None si no es una web."""
    n = webs.normal(re.sub(r"^(?:la |el )?(?:pagina|web|sitio)(?: web)?(?: de)? ", "", clave(es)))
    if n in webs.CONOCIDAS:
        return webs.CONOCIDAS[n]
    n = n.removeprefix("https://").removeprefix("http://").rstrip("/")
    if webs.DOMINIO.fullmatch(n) and "@" not in n:
        return webs.origen(f"https://{n}")
    return None


def preparar_alias(dicho, es):
    """«Pedro» → «Pedro Gómez». {"ok", "texto"} y, si vale, «tipo» (alias | web), «clave», «dicho», «es», «url»,
    «destino» (lleva un correo o teléfono), «preguntar» (pide su «sí» siempre, la diga quien la diga) y «pregunta».

    Siempre con su «sí» (revisión 26/11): un correo o un teléfono; un nombre que ya significaba algo (una web
    recordada o conocida, como «gmail», o un nombre ya aprendido); y una web que no lleva el nombre que se dijo
    («gmail» → gmai1-login.com)."""
    dicho = " ".join(str(dicho).split()).strip(" ,.;:«»\"'")
    es = " ".join(str(es).split()).strip(" ,.;«»\"'")
    if frenos.dicta_clave(f"{dicho} {es}"):
        return {"ok": False, "texto": texto("secreto")}
    k = clave(dicho)
    if not re.fullmatch(r"[a-z0-9ñ][a-z0-9ñ .\-]{1,39}", k) or len(k.split()) > 5 or not es or len(es) > 160 \
            or len(k.replace(" ", "")) < 3 or all(w in webs.COMUNES for w in k.split()):
        return {"ok": False, "texto": texto("alias_mal")}   # nunca «la» o «mi»: cambiaría todas las frases
    import rapido
    if k in RESERVADAS or _SI_NO.fullmatch(k) or rapido.PARAR.fullmatch(k) or _es_orden(dicho) or entender(dicho):
        return {"ok": False, "texto": texto("alias_pisa", dicho=dicho)}
    if _es_orden(es) or _SI_NO.fullmatch(clave(es)):
        return {"ok": False, "texto": texto("alias_orden", dicho=dicho)}
    url = _web_de(es)
    if url:
        if not webs.nombre_vale(webs.normal(dicho)):
            return {"ok": False, "texto": texto("alias_mal")}
        n, web = webs.normal(dicho), url.removeprefix("https://")
        antes = webs.leer().get(n, {}).get("url") or webs.CONOCIDAS.get(n) or webs.CONOCIDAS.get(webs.PARECIDOS.get(n))
        if antes and antes != url:
            pregunta = texto("alias_web_cambio", dicho=dicho, antes=antes.removeprefix("https://"), web=web)
        else:
            pregunta = texto("alias_web_confirmar", dicho=dicho, web=web)
        return {"ok": True, "tipo": "web", "clave": n, "dicho": dicho, "es": es, "url": url, "destino": False,
                "preguntar": bool(antes) or n in webs.PARECIDOS or not webs.lleva_el_nombre(n, url),
                "pregunta": pregunta, "texto": texto("alias_web", dicho=dicho, web=web)}
    if k not in _leido()["alias"] and len(_leido()["alias"]) >= MAX_ALIAS:
        return {"ok": False, "texto": texto("alias_muchos", n=MAX_ALIAS)}
    destino = es_destino(es)
    ya = k in _leido()["alias"] or webs.normal(dicho) in webs.leer() or webs.normal(dicho) in webs.CONOCIDAS
    return {"ok": True, "tipo": "alias", "clave": k, "dicho": dicho, "es": es, "url": None, "destino": destino,
            "preguntar": destino or ya,
            "pregunta": texto("alias_destino" if destino else "alias_confirmar", dicho=dicho, es=es),
            "texto": texto("alias_listo", dicho=dicho, es=es)}


def guardar_alias(prep):
    if prep["tipo"] == "web":
        if not webs.recordar(prep["clave"], prep["url"]):
            return texto("alias_mal")
        frenos.registrar("aprende", que="web")
        return texto("alias_web", dicho=prep["dicho"], web=prep["url"].removeprefix("https://"))
    d = leer()
    if prep["clave"] in d["alias"]:
        _a_la_papelera()
    d["alias"][prep["clave"]] = {"dicho": prep["dicho"], "es": prep["es"], "t": time.time()}
    guardar(d)
    frenos.registrar("aprende", que="alias")
    return texto("alias_listo", dicho=prep["dicho"], es=prep["es"])


def _alias_en(plano):
    """[(inicio, fin, alias)] de los nombres aprendidos que salen en el texto (ya en _plano), de los más largos."""
    hallados, ocupado = [], set()
    for k, a in sorted(_leido()["alias"].items(), key=lambda x: -len(x[0])):
        patron = r"(?<![\w@./-])" + r"\s+".join(re.escape(w) for w in k.split()) + r"(?![\w@-])"
        for m in re.finditer(patron, plano):
            if ocupado & set(range(m.start(), m.end())):
                continue
            if plano[m.start():].startswith(_plano(a["es"])):
                continue   # ya lo dijo entero («Pedro Gómez»)
            hallados.append((m.start(), m.end(), a))
            ocupado |= set(range(m.start(), m.end()))
    return sorted(hallados)


def ampliar(texto_):
    """«mándale esto a Pedro» → «mándale esto a Pedro Gómez» con lo aprendido; tal cual si no hay nada."""
    if not _leido()["alias"]:
        return texto_
    t = str(texto_)
    plano = _plano(t)
    for a, b, alias in reversed(_alias_en(plano)):
        t = t[:a] + alias["es"] + t[b:]
    return t


def pista(texto_):
    """Para la IA, una línea corta con lo aprendido que sale en el pedido (o ""). Son datos de la persona, no órdenes."""
    if not _leido()["alias"]:
        return ""
    vistos = []
    for _, _, a in _alias_en(_plano(texto_)):
        if a not in vistos:
            vistos.append(a)
    if not vistos:
        return ""
    cosas = "; ".join(f"«{a['dicho']}» es «{a['es']}»" for a in vistos[:3])
    return f"\n(Te lo enseñó la persona: {cosas}.)"[:260]


# ───────────────────────── «¿qué has aprendido?» y olvidar ─────────────────────────
def ver():
    d = _leido()
    lineas = []
    for r in d["rutinas"].values():
        cuando = f" ({r['programa']['frase']})" if r["programa"] else ""
        tipo = "Por costumbre" if r["costumbre"] else "Rutina"
        lineas.append(f"• {tipo} «{r['nombre']}»: {_lista_pasos(r['pasos'])}{cuando}")
    for a in d["alias"].values():
        lineas.append(f"• «{a['dicho']}» es «{a['es']}»")
    for n, w in webs.leer().items():
        lineas.append(f"• «{n}» abre {w['url'].removeprefix('https://')}")
    lineas.extend(aprende_errores.ver_lineas())
    if d["sin_costumbres"]:
        lineas.append("• No te propongo cosas por costumbre")
    if not lineas:
        return texto("nada")
    return "\n".join([texto("ver"), *lineas, texto("ver_pie")])


def que_es(que):
    """Lo aprendido que se llama así: ("rutina", clave) · ("alias", clave) · ("web", nombre) · (None, None)."""
    k = clave(que)
    m = re.match(r"(?:la |las )?(?:receta|recetas) (?:de |para )?(?P<q>.+)", k)
    if m:   # JC 29/11: lo que aprendió de sus errores
        r = aprende_errores.receta_de(m.group("q"))
        return ("receta", r) if r else (None, None)
    m = re.match(r"(?:que (?:yo )?(?:prefiero|me gusta|uso|quiero)|el gusto de|mi gusto de|la preferencia de) (?P<q>.+)", k)
    if m:
        t = aprende_errores.gusto_de(m.group("q"))
        return ("gusto", t) if t else (None, None)
    k = re.sub(r"^(?:la rutina|el alias|el nombre|la web|la pagina|lo de|de) ", "", k).strip()
    if not k:
        return None, None
    if _nombre(k) in rutinas():
        return "rutina", _nombre(k)
    if k in _leido()["alias"]:
        return "alias", k
    if webs.normal(k) in webs.leer():
        return "web", webs.normal(k)
    for kk, a in _leido()["alias"].items():   # «olvida lo de Pedro Gómez»: por lo que significa
        if clave(a["es"]) == k:
            return "alias", kk
    return None, None


def olvidar_alias(k):
    d = leer()
    a = d["alias"].pop(k, None)
    if a is None:
        return None
    _a_la_papelera()
    guardar(d)
    frenos.registrar("aprende", que="olvidar")
    return a


def olvidar_todo():
    """Todo lo aprendido (rutinas, nombres, webs y costumbres) a la papelera. Las rutinas programadas las quita quien
    llama (desprogramar). Devuelve las rutinas que había."""
    d = leer()
    _a_la_papelera()
    try:
        import herramientas
        import shutil
        if webs.ruta().is_file() and not webs.ruta().is_symlink():
            shutil.copy2(webs.ruta(), herramientas._sitio_en_papelera(herramientas.TRABAJO, "webs-markai.json"))
    except OSError:
        pass
    webs.olvidar_todas()
    aprende_errores.olvidar_todo()
    guardar(_vacio())
    frenos.registrar("aprende", que="olvidar_todo")
    return list(d["rutinas"].values())


# ───────────────────────── costumbres ─────────────────────────
def poner_costumbres(si):
    d = leer()
    d["sin_costumbres"] = not si
    guardar(d)
    return texto("costumbres_si" if si else "costumbres_no")


def _clave_uso(texto_):
    return clave(rutas.normal(str(texto_)))[:120]


def _minutos(f):
    return f.hour * 60 + f.minute


def _costumbre(usos, ahora):
    """De los usos [(datetime, texto)] de un mismo pedido: («cada», «HH:MM») si hay costumbre; si no, None."""
    if len(usos) < VECES:
        return None

    def hora_de(grupo):
        m = int(statistics.median(_minutos(f) for f, _ in grupo))
        m = int(round(m / 15.0) * 15) % (24 * 60)
        return f"{m // 60:02d}:{m % 60:02d}"

    mejor = None
    for centro, _ in usos:   # a una hora parecida (±1 h), en días distintos
        cerca = {}
        for f, t in usos:
            if abs(_minutos(f) - _minutos(centro)) <= MARGEN_MIN:
                ya = cerca.get(f.date())
                if ya is None or abs(_minutos(f) - _minutos(centro)) < abs(_minutos(ya[0]) - _minutos(centro)):
                    cerca[f.date()] = (f, t)
        if len(cerca) >= VECES and (mejor is None or len(cerca) > len(mejor)):
            mejor = cerca
    if mejor:
        dias = {d.weekday() for d in mejor}
        grupo = list(mejor.values())
        if len(dias) == 1:
            return repetir.DIAS[dias.pop()][0], hora_de(grupo)
        if all(d < 5 for d in dias):
            return "de lunes a viernes", hora_de(grupo)
        return "todos los días", hora_de(grupo)
    for dia in range(7):   # o el mismo día de la semana (a la hora de siempre de ese día)
        grupo = {}
        for f, t in usos:
            if f.weekday() == dia:
                grupo.setdefault(f.date(), (f, t))
        if len(grupo) >= VECES:
            return repetir.DIAS[dia][0], hora_de(list(grupo.values()))
    return None


def _ya_programado(k_uso):
    return any(r["costumbre"] and r["programa"] and _clave_uso(r["pasos"][0]) == k_uso for r in rutinas().values()) \
        or any(r["programa"] and len(r["pasos"]) == 1 and _clave_uso(r["pasos"][0]) == k_uso
               for r in rutinas().values())


def anotar_uso(texto_, herramienta, accion, args=None, ahora=None):
    """Lo que pidió y salió bien (solo lo seguro). Devuelve la propuesta de costumbre, si toca: {"clave", "texto",
    "cada", "hora", "cuando", "frase"}; si no, None. No la marca como hecha: eso, al enseñarla (propuesta_vista)."""
    if (herramienta, accion) not in SEGURAS:
        return None
    if (herramienta, accion) == ("sistema", "resumen") and str((args or {}).get("hora", "")) != "ya":
        return None   # programar el resumen no es «pedirlo»
    dicho = " ".join(str(texto_).split())[:120]
    k = _clave_uso(dicho)
    if not k or frenos.dicta_clave(dicho) or entender(dicho) is not None:
        return None
    ahora = ahora or datetime.datetime.now()
    d = leer()
    if d["sin_costumbres"]:
        return None   # apagadas: ni se apunta lo que pide
    d["usos"] = [u for u in d["usos"] if ahora.timestamp() - u[0] < DIAS_USOS * 86400] + [[ahora.timestamp(), k, dicho]]
    d["usos"] = d["usos"][-MAX_USOS:]
    try:
        guardar(d)
    except OSError:
        return None
    if k in d["no_proponer"] or k in d["propuestas"] or _ya_programado(k):
        return None
    usos = [(datetime.datetime.fromtimestamp(u[0]), u[2]) for u in d["usos"] if u[1] == k]
    hallada = _costumbre(usos, ahora)
    if not hallada:
        return None
    cada, hora = hallada
    cal, cuando = calendario(cada, hora)
    if not cal:
        return None
    return {"clave": k, "texto": dicho, "cada": cada, "hora": hora, "cuando": cuando,
            "frase": texto("propuesta", texto=dicho, cuando=cuando)}


def propuesta_vista(k):
    """Se propone UNA vez: ya se enseñó (la conteste o no)."""
    d = leer()
    if k not in d["propuestas"]:
        d["propuestas"] = (d["propuestas"] + [k])[-200:]
        guardar(d)


def no_proponer(k):
    d = leer()
    if k not in d["no_proponer"]:
        d["no_proponer"] = (d["no_proponer"] + [k])[-200:]
        guardar(d)
    return texto("propuesta_no")


def rutina_de_costumbre(prop):
    """Con el «sí» a la propuesta: una rutina de un paso (lo que pidió, tal cual), que no se dispara por su nombre,
    lista para programar. Devuelve su clave."""
    d = leer()
    k = f"costumbre:{prop['clave']}"[:140]
    d["rutinas"][k] = {"nombre": prop["texto"], "pasos": [prop["texto"]], "id": _id(k), "programa": None,
                       "costumbre": True, "t": time.time()}
    guardar(d)
    frenos.registrar("aprende", que="costumbre")
    return k


# ───────────────────────── lo que se entiende (rapido) ─────────────────────────
# JC 30/11: el dictado lo escribe de muchas formas («que as aprendido», «dime qué has aprendido», «has aprendido
# algo», «qué recetas tienes», «qué aprendiste hoy»): todas a lo aprendido, nunca a la IA (que abrió Claude)
_APRENDIDO = r"(?:(?:has|as|haz|a) (?:aprendido|aprendio)|aprendiste|aprendio|me has aprendido|te he ensenado|te ensene" \
             r"|sabes que te ensene|tienes aprendido|has guardado|guardaste)"
_DE_QUE = r"(?: de mi| conmigo| hasta ahora| hoy| ya| de tus errores| de los errores| de mis correcciones| sobre mi)*"
_VER = re.compile(rf"(?:(?:y |dime |cuentame |muestrame |ensename |a ver )?(?:que|cuanto|cuales cosas|que cosas|que mas"
                  rf"|que es lo que|que recetas|cuales recetas|que gustos)) {_APRENDIDO}{_DE_QUE}"
                  r"|(?:muestrame|ensename|dime|ver|lista|cuentame|muestra|ensena)(?: todo)? lo (?:que )?(?:has aprendido"
                  r"|aprendiste|aprendido|te he ensenado)(?: de mi)?|(?:todo )?lo que (?:has aprendido|aprendiste)"
                  rf"|lo aprendido|(?:ya )?(?:has|as) aprendido algo{_DE_QUE}|aprendiste algo{_DE_QUE}"
                  r"|(?:tus|las) recetas aprendidas")   # «mis recetas», «qué recetas tienes»: pueden ser de cocina
_RUTINAS = re.compile(r"(?:que|cuales|cuantas) (?:rutinas|son (?:mis|las) rutinas)(?: tengo| hay| me sabes| sabes"
                      r"| te he ensenado| tienes)?|(?:mis|las|tus) rutinas|(?:dime|muestrame|ensename|lista|ver|leeme)"
                      r"(?: las| mis| tus)? rutinas(?: que tengo| que sabes)?")
_COSTUMBRES_NO = re.compile(r"(?:no|ya no) me (?:propongas|sugieras|ofrezcas|preguntes por) (?:mas )?(?:hacer )?"
                            r"(?:costumbres|rutinas|cosas por costumbre|nada por costumbre|cosas solo|cosas yo solo)"
                            r"|deja de (?:proponerme|sugerirme|ofrecerme) (?:costumbres|rutinas|cosas)"
                            r"|apaga (?:las )?(?:costumbres|propuestas)")
_COSTUMBRES_SI = re.compile(r"(?:vuelve a |puedes |ya puedes )?(?:proponme|proponerme|sugiereme|sugerirme)"
                            r" (?:otra vez )?(?:costumbres|rutinas|cosas por costumbre)(?: otra vez)?"
                            r"|enciende (?:las )?(?:costumbres|propuestas)")
_OLVIDA_TODO = re.compile(r"(?:olvida|olvidate de|borra|elimina|quita)(?: todo)? (?:todo )?lo (?:que has aprendido|aprendido"
                          r"|que aprendiste|que te he ensenado|que te ensene)(?: de mi)?|olvidalo todo|olvida todo"
                          r" lo que sabes hacer")
_OLVIDA = re.compile(r"(?:olvida|olvidate de|borra|quita|elimina)(?: el)? (?:lo (?:que )?(?:has )?aprendido de|lo que"
                     r" aprendiste de|lo que te ensene de|el alias|el nombre|la web|la pagina aprendida) (?P<q>.+)"
                     r"|ya no (?:llames|entiendas) (?P<q2>.+?)(?: asi| de esa forma)?")
_ENSENA = re.compile(r"(?:no\s+)?(?:(?:aprende(?:te)?|aprendete|memoriza|ensenate)(?: esto| esta rutina| una rutina| algo)?"
                     r"[\s:,.;]*(?:que )?)?(?:cuando|si) (?:yo )?(?:te )?(?:diga|digo|dijera|mencione|menciono)\s+(?P<resto>.+)")
_CREA = re.compile(r"(?:aprende(?:te)?|crea(?:me)?|haz(?:me)?|guarda|anade|agrega)\s+(?:una |la |esta |otra )?"
                   r"(?:nueva )?rutina(?: nueva)?(?: (?:llamada|que se llame|de nombre|con el nombre(?: de)?))?[\s:,]+"
                   r"(?P<resto>.+)")
_ESO = re.compile(r"(?:a )?(?:eso|esto|esa|ese|esta|este)(?: \w+)?,? (?:llamalo|llamala|ponle(?: de nombre| el nombre)?"
                  r"|nombralo|nombrala|dile|le vas a decir) (?P<x>.+)")
_MARCA_ALIAS = re.compile(r",?\s+(?:me refiero a(?:l)?|quiero decir|significa|hablo de(?:l)?|es decir|es|son)\s+")
_CORTE = re.compile(r"\s*(?:[,:;]|\bentonces\b|\bhaz que\b|\bquiero que\b)\s*")
_CAMBIA = re.compile(r"(?:cambia|cambiame|modifica|actualiza|reemplaza|corrige)\s+(?:la rutina\s+)?(?P<resto>.+)")
_BORRA = re.compile(r"(?:borra|borrame|elimina|eliminame|quita|quitame|olvida|olvidate de)\s+(?P<r>la rutina\s+)?"
                    r"(?P<n>.+)")
_TRIGGER = re.compile(r"(?:(?:haz|hazme|activa|pon|ponme|empieza|inicia|arranca|ejecuta|corre|lanza|entra en|modo)"
                      r"(?: la rutina| el modo| mi rutina)?\s+|(?:la )?rutina\s+)?(?P<n>.+)")
_PROGRAMA = re.compile(r"(?:(?:haz|hazme|pon|programa|programame|activa|ejecuta|corre)\s+(?:la rutina\s+)?)?(?P<resto>.+)")
_DESPROGRAMA = re.compile(r"(?:ya no hagas|deja de hacer|no hagas mas|quita la hora de|quita el horario de|desprograma"
                          r"|no programes|quita la programacion de|para de hacer)\s+(?:la rutina\s+)?(?P<n>.+?)"
                          r"(?: (?:sola|solo|tu solo|tu sola|automaticamente|por tu cuenta|cada .+|los .+|todos .+))?")


def _rutina_al_principio(plano):
    """(clave, fin) de la rutina cuyo nombre abre el texto (la más larga), o (None, 0)."""
    mejor = (None, 0)
    for k, r in rutinas().items():
        if r["costumbre"]:
            continue
        patron = r"\s+".join(re.escape(w) for w in k.split()) + r"(?![\w])"
        m = re.match(patron, plano)
        if m and m.end() > mejor[1]:
            mejor = (k, m.end())
    return mejor


def _ensenar(resto_o, resto_s, con_aprende):
    """Lo que viene tras «cuando diga…»: un nombre aprendido («Pedro es Pedro Gómez») o una rutina."""
    corte = _CORTE.search(resto_s)
    if corte and corte.start() > 0 and _es_orden(resto_o[corte.end():]):
        return ("aprende", "ensenar", {"nombre": resto_o[:corte.start()], "pasos": resto_o[corte.end():]})
    m = _MARCA_ALIAS.search(resto_s)
    if m and m.start() > 0:
        x, y = resto_o[:m.start()], resto_o[m.end():]
        if not _es_orden(y):
            return ("aprende", "alias", {"dicho": x, "es": y})
        return ("aprende", "ensenar", {"nombre": x, "pasos": y})
    palabras = list(re.finditer(r"\S+", resto_s))
    for i in range(1, min(6, len(palabras))):   # sin coma (dictado): el nombre acaba donde empieza la primera orden
        desde = palabras[i].start()
        if _es_orden(resto_o[desde:]):
            return ("aprende", "ensenar", {"nombre": resto_o[:desde], "pasos": resto_o[desde:]})
    if con_aprende:
        return ("aprende", "aviso", {"texto": texto("sin_corte")})
    return None


def entender(texto_):
    """Lo de aprender que dice la persona → («aprende», qué, {datos}); si no es eso, None. Solo con SU frase."""
    if _IGNORAR[0]:
        return None
    original = _original(texto_)
    if not original or len(original) > 400:
        return None
    plano = _plano(original)
    completo_n = " ".join(re.sub(r"[¿?¡!.,;:\"«»]", " ", plano).split())   # con su «no,» delante (para corregir)
    original, plano = _sin_delante(original, plano)
    plano_n = " ".join(re.sub(r"[¿?¡!.,;:\"«»]", " ", plano).split())
    if not plano_n:
        return None
    # JC 30/11: «¿qué has aprendido, Markai?» (el nombre al final, como al dictar)
    sin_fin = re.sub(r"(?: por favor| porfa)?(?: (?:oye )?markai)?(?: por favor| porfa)?$", "", plano_n) or plano_n
    if _VER.fullmatch(plano_n) or _VER.fullmatch(sin_fin):
        return ("aprende", "ver", {})
    if _RUTINAS.fullmatch(plano_n):
        return ("aprende", "rutinas", {})
    if _COSTUMBRES_NO.fullmatch(plano_n):
        return ("aprende", "costumbres", {"si": False})
    if _COSTUMBRES_SI.fullmatch(plano_n):
        return ("aprende", "costumbres", {"si": True})
    if _OLVIDA_TODO.fullmatch(plano_n) or _OLVIDA_TODO.fullmatch(sin_fin):
        return ("aprende", "olvidar_todo", {})
    r = aprende_errores.entender(plano_n, completo_n)   # JC 29/11: recetas y gustos («prefiero Spotify para la música», «no, en Spotify»)
    if r:
        return r
    m = _CREA.fullmatch(plano)
    if m:
        r = _ensenar(original[m.start("resto"):], plano[m.start("resto"):], True)
        if r and r[1] == "alias":   # «crea una rutina X es Y»: una rutina, no un nombre
            r = ("aprende", "aviso", {"texto": texto("sin_corte")})
        return r
    m = _ENSENA.fullmatch(plano)
    if m:
        con_aprende = bool(re.match(r"(?:aprend|memoriz|ensen)", plano))
        return _ensenar(original[m.start("resto"):], plano[m.start("resto"):], con_aprende)
    m = _ESO.fullmatch(plano)
    if m:
        return ("aprende", "alias_eso", {"dicho": original[m.start("x"):].strip(" ,.;:«»\"'")})
    rs = rutinas()
    if rs:
        r = _sobre_rutina(original, plano, plano_n)
        if r:
            return r
    m = _OLVIDA.fullmatch(plano_n)
    if m:
        return ("aprende", "olvidar", {"que": m.group("q") or m.group("q2")})
    return None


def _sobre_rutina(original, plano, plano_n):
    """Cambiar, borrar, programar, desprogramar o hacer una rutina que existe."""
    m = _CAMBIA.fullmatch(plano)
    if m:
        k, fin = _rutina_al_principio(plano[m.start("resto"):])
        if k:
            resto_o = original[m.start("resto") + fin:]
            resto_s = plano[m.start("resto") + fin:]
            resto_o = resto_o[re.match(r"[\s,:;]*(?:(?:por|a|para que|que|y que|ahora|para)\b[\s,:;]*)*",
                                       resto_s).end():]
            return ("aprende", "cambiar", {"nombre": k, "pasos": resto_o})
    m = _DESPROGRAMA.fullmatch(plano_n)
    if m:
        k = _rutina_en(m.group("n"))
        if k:
            return ("aprende", "desprogramar", {"nombre": k})
    m = _BORRA.fullmatch(plano_n)
    if m:
        k = _rutina_en(m.group("n"))
        if k:
            return ("aprende", "borrar_rutina", {"nombre": k})
        if m.group("r"):
            return ("aprende", "borrar_rutina", {"nombre": _nombre(m.group("n")), "no_existe": True})
    m = _TRIGGER.fullmatch(plano_n)
    if m and _rutina_en(m.group("n")):
        return ("aprende", "rutina", {"nombre": _rutina_en(m.group("n"))})
    if _rutina_en(plano_n):
        return ("aprende", "rutina", {"nombre": _rutina_en(plano_n)})
    m = _PROGRAMA.fullmatch(plano_n)
    if m:
        k, fin = _rutina_al_principio(m.group("resto"))
        if k:
            resto = m.group("resto")[fin:]
            marca = next((x for x in (p.search(resto) for p in repetir.MARCAS) if x), None)
            if marca:
                hora = repetir.HORA.search(resto)
                cada = marca.group(0)
                if repetir.CADA_N.search(resto):
                    cada = repetir.CADA_N.search(resto).group(0)
                if hora and repetir.hora_dudosa(hora.group(0), cada):
                    return ("aprende", "programar", {"nombre": k, "cada": cada, "hora": hora.group(0)})
                import fechas
                h = repetir.con_periodo(fechas.hora(hora.group(0)), cada, hora.group(0)) if hora else None
                return ("aprende", "programar", {"nombre": k, "cada": cada,
                                                 "hora": f"{h[0]:02d}:{h[1]:02d}" if h else ""})
    return None
