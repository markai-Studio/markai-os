# SPDX-License-Identifier: GPL-3.0-or-later
"""recuerdo · lo de antes sobrevive a reiniciar (auditoría 22/11: «al reiniciar olvida la conversación y lo que estaba
haciendo»; tarea aprobada por JC).

Qué se guarda (en su carpeta de datos, ~/.local/share/markai/recuerdo.json, 0600; nunca en otro sitio):
  - la conversación reciente, corta: como mucho 8 parejas (pedido y respuesta), cada una recortada. Con su marca: si
    trajo algo de fuera (correo, web…) y si era privado. Lo de fuera NO se guarda entero: solo un trozo, y vuelve
    marcado como de fuera (los frenos lo siguen tratando igual que antes de reiniciar). Lo secreto (dinero, algo con
    forma de contraseña, tarjeta o clave) no se guarda nunca: esa pareja se salta.
  - lo que estaba a medias, uno solo:
      «datos»   la IA preguntó lo que faltaba («¿a nombre de quién va la cuenta de cobro?»): se vuelve a preguntar.
      «si»      una acción esperaba su «sí» (instalar, enviar, mover…): NUNCA se hace sola ni con el «sí» de antes. Al
                volver, primero «¿Sigo con lo de antes?» y, si dice que sí, se vuelve a preguntar la acción misma
                (los frenos deciden otra vez, como si fuera nueva).
      «pedido»  lo mismo, pero el turno había leído algo de fuera: no se guarda lo que armó (podía venir de ahí); se
                vuelve a pedir con sus palabras.
Límites: todo caduca a los 7 días y el archivo no pasa de 16 KB. «Olvida lo de antes» (o «+ Nueva») lo borra.
Al volver tras reiniciar, si había algo a medias, se pregunta UNA vez: «¿Sigo con lo de antes? (la cuenta de cobro…)».
Lo que no se puede seguir tras reiniciar (apagar, cerrar ventanas, la wifi…) no se guarda como tarea.
"""
import json
import os
import pathlib
import re
import sys
import time

import frenos
import herramientas
import rutas

CADUCA = 7 * 24 * 3600
MAX_PAREJAS = 8         # como la ventana del núcleo (nucleo.VENTANA, lupa 2)
MAX_LETRAS = 600       # cada pedido o respuesta
MAX_FUERA = 200        # lo que trajo algo de fuera: solo un trozo
MAX_ARCHIVO = 16_000   # bytes
VALE_PREGUNTA = 600    # segundos para contestar «¿Sigo con lo de antes?»

# Lo que se puede seguir tras reiniciar si esperaba su «sí» (se vuelve a preguntar). Apagar, reiniciar, cerrar ventanas,
# la wifi o el bluetooth, los programas abiertos, el taller… no tienen sentido (o no son seguros) al día siguiente.
REANUDABLES = {
    *(("archivos", a) for a in ("crear", "anadir", "mover", "copiar", "a_papelera", "agrupar", "imprimir", "organizar",
                                "comprimir", "descomprimir", "convertir", "reducir_foto", "agrandar_foto", "girar_foto",
                                "quitar_fondo")),
    ("paquetes", "instalar"), ("paquetes", "quitar"), ("paquetes", "actualizar"),
    ("comunicar", "enviar"), ("comunicar", "whatsapp"),
    ("web", "bajar"), ("web", "imagen"),
    ("sistema", "recordatorio"), ("sistema", "repetir"), ("sistema", "quitar_recordatorio"),
    *(("secretaria", a) for a in ("gasto", "ingreso", "cita", "pendiente", "hecho", "lista_agregar", "lista_quitar",
                                  "olvidar", "ficha", "ficha_dato", "ficha_datos", "contacto", "recordar")),
    ("memoria", "olvidar"),
}
_CLAVES_SECRETAS = re.compile(r"clave|contrase|password|passwd|token|llave|secret|pin\b", re.I)

# «olvida lo de antes», «olvida lo que estábamos haciendo», «borra la conversación»
OLVIDA = re.compile(r"(?:(?:markai|oye|por favor)\s+)?(?:olvida|olvidate de|olvidalo|borra|borrame|limpia)\s+(?:todo\s+)?"
                    r"(?:lo de antes|lo anterior|lo que (?:estabamos haciendo|hablamos|te dije antes|haciamos)"
                    r"|(?:la|nuestra|esta) conversacion(?: de antes)?|lo que (?:tenias|tienes|estabas haciendo) a medias)"
                    r"(?:\s+por favor)?")


def ruta():
    return pathlib.Path(frenos.DATOS) / "recuerdo.json"


def leer(archivo=None):
    try:
        d = json.loads((archivo or ruta()).read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _escribir(d, archivo=None):
    archivo = archivo or ruta()
    archivo.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    nuevo = archivo.with_suffix(".nuevo")
    fd = os.open(nuevo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(nuevo, archivo)


def borrar(archivo=None):
    try:
        (archivo or ruta()).unlink()
    except FileNotFoundError:
        pass


# ───────────── qué se guarda ─────────────
def _secreto(*textos):
    return any(frenos.tiene_secretos(str(t or "")) or frenos.dicta_clave(str(t or "")) for t in textos)


def _corto(texto, tope):
    texto = re.sub(r"\s+", " ", str(texto or "")).strip()
    return texto if len(texto) <= tope else texto[:tope].rsplit(" ", 1)[0] + "…"


def _sin_marcas(texto):
    """Sin las notas para la IA («<<DATOS DE FUERA>>…», el detalle): lo que se vio, en corto."""
    texto = re.sub(r"<<DETALLE>>.*?<<FIN DETALLE>>", " ", str(texto or ""), flags=re.S)
    return re.sub(r"<<[^>]*>>", " ", texto)


def pareja(pedido, respuesta, fuera, privado, t):
    """Una pareja lista para guardar, o None si no se debe guardar (secreta o con algo que parece una clave)."""
    if privado == "secreto" or _secreto(pedido, respuesta):
        return None
    if fuera:   # lo de fuera, solo un trozo y marcado: nunca entero
        respuesta = _corto(_sin_marcas(respuesta), MAX_FUERA)
    else:
        respuesta = _corto(respuesta, MAX_LETRAS)
    return {"t": t, "pedido": _corto(pedido, MAX_LETRAS), "respuesta": respuesta,
            "fuera": fuera if fuera in (True, "notas") else False, "privado": bool(privado)}


def _parejas(historial, marcas):
    h = [m for m in historial if isinstance(m, dict)]
    pares = [(h[i], h[i + 1]) for i in range(len(h) % 2, len(h) - 1, 2)]
    marcas = list(marcas)[-len(pares):] if pares else []
    marcas = [(False, False)] * (len(pares) - len(marcas)) + marcas
    return [(u.get("content", ""), a.get("content", ""), f, p) for (u, a), (f, p) in zip(pares, marcas)]


def _args_limpios(args):
    if not isinstance(args, dict):
        return None
    if any(_CLAVES_SECRETAS.search(str(k)) for k in args) or _secreto(json.dumps(args, ensure_ascii=False)):
        return None
    return {str(k): v for k, v in args.items() if isinstance(v, (str, int, float, bool))}


def etiqueta(texto, herramienta="", accion="", args=None):
    """Lo de antes, en pocas palabras, para «¿Sigo con lo de antes? (…)»."""
    args = args or {}
    if herramienta == "paquetes" and accion in ("instalar", "quitar") and args.get("nombre"):
        import catalogo
        return f"{'instalar' if accion == 'instalar' else 'quitar'} {catalogo.nombre_de(str(args['nombre']))}"
    if (herramienta, accion) == ("paquetes", "actualizar"):
        return "actualizar el sistema"
    if (herramienta, accion) == ("comunicar", "enviar") and args.get("para"):
        return f"el correo a {args['para']}"
    t = re.sub(r"\s+", " ", str(texto or "")).split(" · ")[-1].strip(" .!¡?¿")
    t = re.sub(r"^(?:(?:oye|markai|por favor|porfa)[, ]+)*(?:me )?(?:puedes |podrias |quiero que |necesito que )?"
               r"(?:hazme|haz|hagame|haga|crea|creame|crear|escribe|escribeme|escribir|redacta|redactame|prepara|preparame"
               r"|genera|generame|arma|armame|necesito|quiero)\s+", "", t, flags=re.I)
    t = re.sub(r"^una\b", "la", re.sub(r"^un\b", "el", t, flags=re.I), flags=re.I)
    return _corto(t, 70)


def estado_de(nucleo, ahora=None, antes=None):
    """Lo que se guarda del núcleo ahora: {"guardado", "conversacion": […], "tarea": {…} o None}."""
    ahora = time.time() if ahora is None else ahora
    viejos = {(c.get("pedido"), c.get("respuesta")): c.get("t") for c in (antes or {}).get("conversacion", [])
              if isinstance(c, dict)}
    conversacion = []
    for pedido, respuesta, fuera, privado in _parejas(nucleo.historial, nucleo.marcas)[-MAX_PAREJAS:]:
        c = pareja(pedido, respuesta, fuera, privado, ahora)
        if c:
            c["t"] = viejos.get((c["pedido"], c["respuesta"]), ahora)   # la caducidad cuenta desde que se dijo
            conversacion.append(c)
    # la pregunta de la IA que ya se ofreció tras reiniciar («¿Sigo con lo de antes?») no se vuelve a ofrecer
    ya = max(float((antes or {}).get("ya_preguntado") or 0), float(getattr(nucleo, "recuerdo_ya", 0) or 0))
    d = {"guardado": ahora, "conversacion": conversacion, "tarea": _tarea(nucleo, conversacion, ahora, ya)}
    if ya:
        d["ya_preguntado"] = ya
    return d


def _tarea(nucleo, conversacion, ahora, ya=0.0):
    p = nucleo.pendiente
    if p is not None and not getattr(p, "propia", False) and not getattr(p, "al_si", None) \
            and (p.herramienta, p.accion) in REANUDABLES and not _secreto(p.tarea):
        args = _args_limpios(p.args)
        # Revisión 24/11: lo pedido tras «Markai» (pudo ser la tele) y si pedía el botón siguen igual tras reiniciar
        marcas = {"por_palabra": bool(getattr(p, "por_palabra", False)),
                  "nivel": frenos.CON_OK if p.nivel == frenos.CON_OK else frenos.CON_VOZ}
        if p.leyo_de_fuera or args is None:   # lo armado tras leer de fuera no se guarda: se vuelve a pedir
            return {"tipo": "pedido", "pedido": _corto(p.tarea, MAX_LETRAS), "t": ahora,
                    "etiqueta": etiqueta(p.tarea), **marcas}
        return {"tipo": "si", "herramienta": p.herramienta, "accion": p.accion, "args": args,
                "tarea": _corto(p.tarea, MAX_LETRAS), "t": ahora,
                "etiqueta": etiqueta(p.tarea, p.herramienta, p.accion, args), **marcas}
    if not conversacion:
        return None
    pregunta_de_la_ia = getattr(sys.modules.get(type(nucleo).__module__), "pregunta_de_la_ia", None)
    ultima = conversacion[-1]
    if ultima["t"] <= ya or not pregunta_de_la_ia or not pregunta_de_la_ia(ultima["respuesta"]):
        return None
    # el pedido que empezó lo que pregunta: el primero de la racha de preguntas de la IA
    inicio = len(conversacion) - 1
    while inicio > 0 and pregunta_de_la_ia(conversacion[inicio - 1]["respuesta"]):
        inicio -= 1
    return {"tipo": "datos", "pedido": conversacion[inicio]["pedido"], "pregunta": ultima["respuesta"],
            "fuera": ultima["fuera"], "t": ultima["t"], "etiqueta": etiqueta(conversacion[inicio]["pedido"])}


def guardar_de(nucleo, archivo=None, ahora=None):
    """Se llama tras cada turno y al aparecer o quitarse una pregunta. Nunca tumba el núcleo."""
    try:
        d = estado_de(nucleo, ahora, leer(archivo))
        while len(json.dumps(d, ensure_ascii=False).encode()) > MAX_ARCHIVO and d["conversacion"]:
            d["conversacion"].pop(0)
        if not d["conversacion"] and not d["tarea"]:
            return borrar(archivo)
        _escribir(d, archivo)
    except Exception:   # sin disco o sin permisos: se sigue sin memoria, como antes
        pass


# ───────────── al volver ─────────────
def vigente(d, ahora=None):
    """Lo guardado sin lo caducado (7 días)."""
    ahora = time.time() if ahora is None else ahora
    conv = [c for c in d.get("conversacion", []) if isinstance(c, dict) and ahora - float(c.get("t", 0)) < CADUCA
            and isinstance(c.get("pedido"), str) and isinstance(c.get("respuesta"), str)]
    tarea = d.get("tarea") if isinstance(d.get("tarea"), dict) else None
    if tarea and (ahora - float(tarea.get("t", 0)) >= CADUCA or tarea.get("tipo") not in ("datos", "si", "pedido")):
        tarea = None
    if tarea and tarea["tipo"] == "si" and (tarea.get("herramienta"), tarea.get("accion")) not in REANUDABLES:
        tarea = None
    if tarea:   # lo que no se entiende, del lado seguro: un archivo tocado no baja el freno
        tarea = {**tarea, "por_palabra": tarea.get("por_palabra") is not False,
                 "nivel": frenos.CON_VOZ if tarea.get("nivel") == frenos.CON_VOZ else frenos.CON_OK} \
            if tarea["tipo"] in ("si", "pedido") else tarea
    return conv[-MAX_PAREJAS:], tarea


def restaurar(nucleo, archivo=None, ahora=None):
    """Al arrancar el núcleo: la conversación vuelve (con sus marcas) y lo que estaba a medias espera a la barra."""
    d = leer(archivo)
    if not d:
        return None
    conv, tarea = vigente(d, ahora)
    if not conv and not tarea:
        borrar(archivo)
        return None
    historial, marcas, horas = [], [], []
    for c in conv:
        historial += [{"role": "user", "content": c["pedido"]}, {"role": "assistant", "content": c["respuesta"]}]
        marcas.append((c.get("fuera") if c.get("fuera") in (True, "notas") else False, bool(c.get("privado"))))
        horas.append(float(c.get("t") or 0))
    nucleo.historial, nucleo.marcas, nucleo.horas = historial, marcas, horas
    # JC 30/11 (Asus, 2912): tras reiniciar, la IA volvía a apuntar lo de antes (la lista y los gastos salían mezclados).
    # Lo que vuelve queda marcado como ya hecho: la IA lo ve con esa nota (nucleo.pista_nuevo) y lo corto que se diga
    # luego no lo toma como «lo de justo antes» (recordado_t sigue en 0)
    nucleo.de_antes = list(historial)
    nucleo.lo_de_antes = tarea
    return tarea


def al_llegar(nucleo):
    """La barra llegó (tras reiniciar): si había algo a medias, una sola pregunta. Se quita de lo guardado al
    preguntar (si no contesta, no se vuelve a preguntar)."""
    tarea = getattr(nucleo, "lo_de_antes", None)
    if not tarea:
        return
    nucleo.lo_de_antes = None
    if tarea["tipo"] == "datos":
        nucleo.recuerdo_ya = float(tarea.get("t") or time.time())
    mod = sys.modules[type(nucleo).__module__]
    # lo que pedía el botón (lo muy delicado) también lo pide para seguir (revisión 24/11)
    nivel = frenos.CON_OK if tarea.get("nivel") == frenos.CON_OK else frenos.CON_VOZ
    p = mod.Pendiente(nucleo._id("t"), "markai", "configurar", {}, nivel, "")
    p.tarjeta = (f"¿Sigo con lo de antes? ({tarea.get('etiqueta') or 'lo que estábamos haciendo'})", None)
    p.caduca = time.monotonic() + VALE_PREGUNTA
    p.propia = True

    def si():
        return seguir(nucleo, tarea)

    def no():   # «no»: lo de antes ya no sirve; se olvida entero (también la conversación)
        olvidar(nucleo)
        return "Vale, lo dejo y olvido lo de antes."
    p.al_si, p.al_no = si, no
    nucleo._poner_pregunta(p)
    guardar_de(nucleo)   # ya preguntado: lo de antes deja de estar a medias en el archivo


def seguir(nucleo, tarea):
    """«Sí, sigue»: nunca se hace nada con el «sí» de antes. Lo que faltaba se vuelve a preguntar."""
    mod = sys.modules[type(nucleo).__module__]
    nucleo.de_antes = []   # quiere seguir con lo de antes: ya no es «lo de antes de reiniciar», es lo de ahora
    nucleo.horas = [time.time()] * len(getattr(nucleo, "horas", None) or [])   # y va a la IA (nucleo._hilo_para_ia)
    if tarea["tipo"] == "datos":
        # su pregunta otra vez; lo que conteste vuelve a la IA con la conversación de antes (ver ia_pregunto)
        nucleo.ia_pregunta = mod.pregunta_de_la_ia(tarea["pregunta"])
        nucleo.ia_pregunto = time.monotonic() + mod.IA_PREGUNTO_VALE if nucleo.ia_pregunta else 0.0
        return tarea["pregunta"]
    if tarea["tipo"] == "pedido":   # tras «Markai», vuelve como lo que es: los frenos piden el «sí» igual
        pedido = mod.TrasPalabra(tarea["pedido"]) if tarea.get("por_palabra") else tarea["pedido"]
        nucleo.cola.put_nowait(("pedido", pedido))
        return "Sigo."
    nucleo._fondo(_preguntar_otra_vez(nucleo, tarea))
    return "Sigo."


async def _preguntar_otra_vez(nucleo, tarea):
    h, a, args = tarea["herramienta"], tarea["accion"], dict(tarea.get("args") or {})
    if (h, a) not in herramientas.TABLA:
        return
    nombre, sale, cambia, _, _ = herramientas.TABLA[(h, a)]
    args = herramientas.argumentos(h, args, nucleo.trabajo)
    por_palabra = bool(tarea.get("por_palabra"))
    nivel, motivo = frenos.decidir(nombre, args, tarea.get("tarea", ""), nucleo.trabajo, False, sale, cambia,
                                   por_palabra=por_palabra)
    if nivel == frenos.BLOQUEADO:
        return nucleo.tarjeta(nucleo._id("t"), "aviso", mod_frase(nucleo, "bloqueado", motivo=motivo))
    if nivel == frenos.LIBRE:   # esperaba su «sí» antes de reiniciar: se pregunta otra vez, siempre
        nivel = frenos.CON_VOZ
    if tarea.get("nivel") == frenos.CON_OK:   # pedía el botón antes de reiniciar: lo sigue pidiendo
        nivel = frenos.CON_OK
    nucleo._preguntar(h, a, args, nivel, motivo, nombre, tarea.get("tarea", ""), por_palabra=por_palabra)


def mod_frase(nucleo, clave, **k):
    return sys.modules[type(nucleo).__module__].frase(clave, **k)


def olvidar(nucleo, id_t=None):
    """«Olvida lo de antes»: la conversación, lo que estaba a medias y el archivo. Lo apuntado en su libreta o su
    ficha no se toca (eso se quita con «olvida …» de lo que sea)."""
    nucleo.historial, nucleo.marcas, nucleo.ia_pregunto, nucleo.ia_pregunta = [], [], 0.0, ""
    nucleo.horas = []
    nucleo.lo_de_antes = None
    nucleo._dichos, nucleo.vistas_antes, nucleo.de_antes = [], [], []
    borrar()
    if id_t is not None:
        nucleo.tarjeta(id_t, "hecho", "Listo, olvidé lo de antes: la conversación y lo que estaba a medias.")


def es_olvidar(texto):
    return bool(OLVIDA.fullmatch(rutas.normal(texto).strip(" .!¡?¿")))
