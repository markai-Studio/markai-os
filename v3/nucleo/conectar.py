# SPDX-License-Identifier: GPL-3.0-or-later
"""conectar · «conecta mi IA de Groq / Gemini / Claude / OpenAI» después de instalar (06/11: hasta hoy solo se podía
en el instalador).

El agente abre la página donde la persona saca su clave y le enseña un campo propio en la barra (como la contraseña
del wifi): la clave va de ese campo al llavero del sistema y nunca pasa por el modelo, el historial ni el registro.
Se comprueba pidiendo la lista de modelos (no gasta cuota ni dinero). Las mismas reglas que el instalador
(sistema/debian/calamares/eleccion-instalador.py): lista cerrada de proveedores y de páginas, y la de pago con tope.
"""
import json
import os
import pathlib
import re
import subprocess
import urllib.error
import urllib.request

import puente
from idioma import frase

GRATIS = {"groq": "Groq", "gemini": "Gemini"}
DE_PAGO = {"claude": "Claude", "openai": "OpenAI"}
VOZ = {"elevenlabs": "ElevenLabs"}   # la voz natural, con la cuenta de la persona (JC 13/11)
PAGINAS = {
    "groq": "https://console.groq.com/keys",
    "gemini": "https://aistudio.google.com/apikey",
    "claude": "https://console.anthropic.com/settings/keys",
    "openai": "https://platform.openai.com/api-keys",
    "elevenlabs": "https://elevenlabs.io/app/settings/api-keys",
}
URLS = {
    "groq": "https://api.groq.com/openai/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "claude": "https://api.anthropic.com/v1",
    "openai": "https://api.openai.com/v1",
}
FORMA_LLAVE = re.compile(r"^[A-Za-z0-9_\-.:]{16,300}$")
TOPE_MES = 5.0  # la de pago sin tope escrito: 5 al mes, para que nada cobre sin verse
CONFIG = pathlib.Path(os.environ.get("XDG_CONFIG_HOME", pathlib.Path.home() / ".config")) / "markai"


def datos_a_gemini(carpeta=None):
    """¿Dijo que sí a que sus datos personales vayan a Gemini gratis (que aprende de lo que recibe)? True, False o
    None (aún no se le preguntó: como «no»). JC 17/11: se pregunta una vez. Las cuentas de su libreta y lo que parezca
    una contraseña o una tarjeta no van nunca, diga lo que diga (nucleo.SECRETO)."""
    try:
        valor = json.loads((pathlib.Path(carpeta or CONFIG) / "privacidad.json").read_text()).get("datos_a_gemini")
    except (OSError, ValueError, AttributeError):
        return None
    return valor if isinstance(valor, bool) else None


def guardar_datos_a_gemini(si, carpeta=None):
    carpeta = pathlib.Path(carpeta or CONFIG)
    ruta = carpeta / "privacidad.json"
    try:
        datos = json.loads(ruta.read_text())
        datos = datos if isinstance(datos, dict) else {}
    except (OSError, ValueError):
        datos = {}
    datos["datos_a_gemini"] = bool(si)
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(datos))
    ruta.chmod(0o600)


def proveedor_de(texto):
    """«claude», «anthropic» → claude; «chatgpt» → openai… o None."""
    t = texto.lower()
    for clave, palabras in (("elevenlabs", ("eleven", "11labs", "11 labs")), ("groq", ("groq", "grok", "grog", "groc")), ("gemini", ("gemini", "gimini", "gemeni", "jemini", "yemini", "geminy", "google")),
                            ("claude", ("claude", "anthropic")), ("openai", ("openai", "chatgpt", "gpt"))):
        if any(p in t for p in palabras):
            return clave
    return None


def comprobar(proveedor, llave):
    """(True | False | None, modelos): vale · la rechazan · no se pudo saber (sin internet)."""
    cabeceras = {"Authorization": f"Bearer {llave}", "User-Agent": "markai-libre"}
    if proveedor == "claude":
        cabeceras.update({"x-api-key": llave, "anthropic-version": "2023-06-01"})
    try:
        pedido = urllib.request.Request(URLS[proveedor] + "/models", headers=cabeceras)
        with urllib.request.urlopen(pedido, timeout=10) as r:
            datos = json.loads(r.read(2_000_000) or b"{}")
            return True, [m.get("id", "") for m in datos.get("data", []) if isinstance(m, dict)]
    except urllib.error.HTTPError as e:
        return (False if e.code in (401, 403) else None), []
    except (OSError, ValueError):
        return None, []


def modelos_de_pago(proveedor, hay):
    """Uno barato y rápido de los que de verdad tiene la cuenta, y uno más listo detrás."""
    preferidos = {"claude": ["haiku", "sonnet"], "openai": ["mini", "gpt"]}[proveedor]
    elegidos = []
    for trozo in preferidos:
        candidatos = sorted((m for m in hay if trozo in m and not re.search(
            r"embed|audio|tts|transcri|realtime|search|image|moderation", m)), reverse=True)
        if candidatos and candidatos[0] not in elegidos:
            elegidos.append(candidatos[0])
    return elegidos or {"claude": ["claude-haiku-5-5", "claude-sonnet-5-5"], "openai": ["gpt-5-mini"]}[proveedor]


def llavero_abierto():
    """Lo mismo que puente.llavero_abierto, sin asyncio: ¿hay llavero por defecto y está abierto?"""
    try:
        r = subprocess.run(["busctl", "--user", "get-property", "org.freedesktop.secrets",
                            "/org/freedesktop/secrets/aliases/default", "org.freedesktop.Secret.Collection", "Locked"],
                           capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0 and r.stdout.strip() == "b false"


def estado_llavero():
    """«abierto», «cerrado» (existe pero está bloqueado: al guardar, KDE pide la contraseña de la cartera) o «no_hay»
    (sin Secret Service o sin cartera: guardar sacaría el asistente de crear una, visto con la entrada automática)."""
    try:
        r = subprocess.run(["busctl", "--user", "get-property", "org.freedesktop.secrets",
                            "/org/freedesktop/secrets/aliases/default", "org.freedesktop.Secret.Collection", "Locked"],
                           capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return "no_hay"
    if r.returncode != 0:
        return "no_hay"
    return {"b false": "abierto", "b true": "cerrado"}.get(r.stdout.strip(), "no_hay")


def _en_el_llavero(nombre, llave, secret_tool, espera=60):
    r = subprocess.run([secret_tool, "store", f"--label=Markai · {nombre}", "servicio", "markai", "proveedor", nombre],
                       input=llave.encode(), capture_output=True, timeout=espera)
    if r.returncode != 0:
        return False
    leida = subprocess.run([secret_tool, "lookup", "servicio", "markai", "proveedor", nombre], capture_output=True,
                           timeout=30)
    return leida.returncode == 0 and leida.stdout.decode().strip() == llave


def guardar(nombre, llave, secret_tool="secret-tool", abierto=None, propias=None):
    """Dónde quedó la llave: «llavero», «archivo» o None (no se pudo).
    CONTRATO: las llaves van al llavero, nunca a archivos. Auditoría 22/11: antes, con el llavero cerrado, iba callada
    a un archivo en claro. Ahora: abierto → llavero. Cerrado (desde el 19/11 se entra con contraseña y la cartera se
    abre sola; si no, existe pero bloqueada) → se intenta igual: KDE pide la contraseña de la cartera, justo cuando la
    persona está conectando su llave. Solo si eso no se puede (sin cartera, o no la abre) → el archivo propio (0600),
    y quien llama se lo DICE a la persona (frase «llave_en_archivo»); markai-llavero la pasa al llavero al entrar.
    `abierto`: en las pruebas, una función → True (abierto) / False (sin llavero)."""
    estado = estado_llavero() if abierto is None else ("abierto" if abierto() else "no_hay")
    if estado in ("abierto", "cerrado"):
        try:
            if _en_el_llavero(nombre, llave, secret_tool, espera=60 if estado == "abierto" else 120):
                # M3: sin la llave, solo el nombre; si otro día el llavero no se abre, se le dice a la persona
                puente.apuntar_en_llavero(nombre, pathlib.Path(propias).with_name(puente.EN_LLAVERO.name)
                                          if propias else None)
                puente.LLAVERO_CERRADO.discard(nombre)
                return "llavero"
        except (OSError, subprocess.TimeoutExpired):
            pass
        if estado == "abierto":
            return None
    return "archivo" if puente.guardar_propia(nombre, llave, propias) else None


def guardar_en_llavero(nombre, llave, secret_tool="secret-tool", abierto=None, propias=None):
    """Como guardar(), solo sí/no (el correo lo usa así)."""
    return guardar(nombre, llave, secret_tool, abierto, propias) is not None


def apuntar_proveedor(proveedor, modelos=None, carpeta=None):
    """Deja la elección en proveedores.json (lo que lee el puente). La de pago va primero; las gratis, en el orden
    de serie. Devuelve la lista nueva."""
    carpeta = pathlib.Path(carpeta or CONFIG)
    ruta = carpeta / "proveedores.json"
    try:
        lista = json.loads(ruta.read_text())
        lista = [p for p in lista if isinstance(p, dict)] if isinstance(lista, list) else []
    except (OSError, ValueError):
        lista = []
    if proveedor in DE_PAGO:
        lista = [p for p in lista if p.get("nombre") != "propia"]
        lista.insert(0, {"nombre": "propia", "url": URLS[proveedor], "llave": "propia", "modelos": modelos or []})
        cuenta = carpeta / "cuenta.json"
        try:
            datos = json.loads(cuenta.read_text())
        except (OSError, ValueError):
            datos = {}
        if "tope_mes" not in datos:
            datos["tope_mes"] = TOPE_MES
            carpeta.mkdir(parents=True, exist_ok=True)
            cuenta.write_text(json.dumps(datos))
    elif not any(p.get("nombre") == proveedor for p in lista):
        lista.append({"nombre": proveedor})
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(lista, ensure_ascii=False, indent=1))
    return lista


def conectar(proveedor, llave, secret_tool="secret-tool", carpeta=None, abierto=None, propias=None):
    """→ (ok, texto para la persona). Nunca devuelve ni registra la llave."""
    llave = llave.strip()
    if proveedor in VOZ:
        return conectar_voz(proveedor, llave, secret_tool, carpeta, abierto, propias)
    if proveedor not in URLS:
        return False, "No conozco esa IA. Puedo conectar Groq, Gemini, Claude u OpenAI."
    if not FORMA_LLAVE.match(llave):
        return False, "Eso no parece una clave. Cópiala entera de la página y pégala otra vez."
    valida, hay = comprobar(proveedor, llave)
    if valida is False:
        return False, "Esa clave no vale (la rechazan). Revisa que la copiaste entera."
    nombre = "propia" if proveedor in DE_PAGO else proveedor
    try:
        donde = guardar(nombre, llave, secret_tool, abierto, propias)
    except (OSError, subprocess.TimeoutExpired):
        donde = None
    if not donde:
        return False, "No he podido guardarla en tu equipo. Prueba otra vez en un momento."
    apuntar_proveedor(proveedor, modelos_de_pago(proveedor, hay) if proveedor in DE_PAGO else None, carpeta)
    nombre_bonito = {**GRATIS, **DE_PAGO}[proveedor]
    aviso = "" if valida else " (no pude comprobarla ahora: la probaré cuando haya internet)"
    en_archivo = f" {frase('llave_en_archivo')}" if donde == "archivo" else ""
    if proveedor in DE_PAGO:
        tope = f"{TOPE_MES:.0f}"
        return True, (f"Listo: ya uso tu {nombre_bonito}{aviso}. Ahora puedo hacer tareas largas, de hasta 40 pasos. "
                      f"Tiene un tope de {tope} dólares al mes para que nada cobre sin verse.{en_archivo}")
    extra = " Ojo: Gemini gratis aprende de lo que le mandas." if proveedor == "gemini" else ""
    return True, (f"Listo: ya uso {nombre_bonito}{aviso}. Ahora respondo más rápido y puedo hacer tareas de varios "
                  f"pasos.{extra}{en_archivo}")


def conectar_voz(proveedor, llave, secret_tool="secret-tool", carpeta=None, abierto=None, propias=None):
    """ElevenLabs: se comprueba pidiendo la lista de voces (no gasta saldo) y se elige una en español."""
    import voz_nube
    if not FORMA_LLAVE.match(llave):
        return False, "Eso no parece una clave. Cópiala entera de la página y pégala otra vez."
    valida, voz = voz_nube.elegir_voz(llave)
    if valida is False:
        return False, "Esa clave no vale (la rechazan). Revisa que la copiaste entera y que tiene permiso de voces."
    if not voz:
        return False, "No pude ver tus voces de ElevenLabs ahora (¿hay internet?). Prueba otra vez en un momento."
    try:
        donde = guardar(proveedor, llave, secret_tool, abierto, propias)
    except (OSError, subprocess.TimeoutExpired):
        donde = None
    if not donde:
        return False, "No he podido guardarla en tu equipo. Prueba otra vez en un momento."
    voz_nube.apuntar(voz, carpeta)
    return True, ("Listo: desde ahora hablo con voz natural (ElevenLabs). Gasta de tu saldo de ElevenLabs; lo privado,"
                  " como tu correo, lo sigo diciendo con mi voz de siempre."
                  + (f" {frase('llave_en_archivo')}" if donde == "archivo" else ""))


def recargar(el_puente):
    """Que el puente use ya la lista nueva y la llave nueva (sin reiniciar nada)."""
    el_puente.proveedores = puente.cargar_proveedores()
    el_puente._llaves.clear()
