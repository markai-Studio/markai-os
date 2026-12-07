#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""eleccion-instalador.py · el ayudante de las páginas de Markai del instalador (solo en la sesión en vivo, como root).

En Calamares 3.3 las páginas QML solo pueden leer el almacén común, no escribir en él (Global.insert no existe).
Así que las páginas mandan lo elegido aquí, a 127.0.0.1, y el paso «markai» lo lee de /run/markai-eleccion.json.
Lo arranca 1085-markai-instalador. Lista cerrada: solo acepta claves y valores conocidos; lo demás se descarta.

  POST {"clave": "equipo"|"uso"|"correo", "valor": …}      guarda lo elegido (como en v2)
  POST {"clave": "wifi", "valor": {"red": "…", "clave": "…"}}  conecta con NetworkManager → {"ok": bool}
  POST {"clave": "abrir", "valor": "groq"|"gemini"|"claude"|"openai"}  abre la página de llaves en el navegador
  POST {"clave": "ia", "valor": {"modo": "gratis"|"propia"|"luego", "proveedor": …, "llave": …, "url": …,
        "tope_mes": n}}                                    comprueba la llave (una petición barata) → {"valida": …}
  GET  /red            ¿hay internet? y las redes wifi que se ven → {"conectado", "nombre", "redes": […]}
  GET  /portapapeles   la llave copiada en el navegador (solo si parece una llave) → {"llave": "…"}

Las llaves nunca van al registro ni a /run/markai-eleccion.json: van solas a /run/markai-llaves.json (0600, en
memoria: /run se borra al apagar) y el paso «markai» las deja en la casa de la persona para su llavero.
"""
import http.server
import json
import os
import pathlib
import pwd
import re
import subprocess
import urllib.error
import urllib.request

ARCHIVO = pathlib.Path(os.environ.get("MARKAI_ELECCION", "/run/markai-eleccion.json"))
LLAVES = pathlib.Path(os.environ.get("MARKAI_LLAVES", "/run/markai-llaves.json"))
USOS = {"casa", "trabajo", "creatividad", "ocio", "tecnico"}
# Dónde se crea cada llave (lista cerrada: el navegador solo abre estas páginas)
PAGINAS = {
    "groq": "https://console.groq.com/keys",
    "gemini": "https://aistudio.google.com/apikey",
    "claude": "https://console.anthropic.com/settings/keys",
    "openai": "https://platform.openai.com/api-keys",
}
# Cómo se comprueba cada llave: pedir la lista de modelos (no gasta cuota ni dinero)
PROVEEDORES = {
    "groq": "https://api.groq.com/openai/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "claude": "https://api.anthropic.com/v1",
    "openai": "https://api.openai.com/v1",
}
GRATIS = {"groq", "gemini"}
PROPIAS = {"claude", "openai", "otro"}
FORMA_LLAVE = re.compile(r"^[A-Za-z0-9_\-.:]{16,300}$")
FORMA_CORREO = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z]{2,}$")
USUARIO_VIVO = os.environ.get("MARKAI_USUARIO_VIVO", "invitado")


def orden(*argv, espera=20, entrada=None):
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=espera, input=entrada)
        return r.returncode, r.stdout
    except (OSError, subprocess.TimeoutExpired):
        return None, ""


# ---------- internet ----------
def estado_red():
    _, conectividad = orden("nmcli", "-t", "-f", "CONNECTIVITY", "general", espera=10)
    conectividad = conectividad.strip()
    nombre, uuid = "", ""
    _, activas = orden("nmcli", "-t", "-f", "NAME,UUID,TYPE", "connection", "show", "--active")
    for linea in activas.splitlines():
        partes = re.split(r"(?<!\\):", linea)
        if len(partes) == 3 and partes[2] in ("802-11-wireless", "802-3-ethernet"):
            nombre = "cable" if partes[2] == "802-3-ethernet" else partes[0].replace("\\:", ":")
            uuid = partes[1]
            break
    # Con una red wifi o de cable activa se da por buena aunque la comprobación de internet de NetworkManager diga
    # «limited» o «unknown» (Asus, 07/11: conectado en la sesión en vivo, el paso 4 volvía a pedir la clave).
    _, dispositivos = orden("nmcli", "-t", "-f", "TYPE,STATE", "device")
    enlazado = any(l.split(":", 1)[0] in ("wifi", "ethernet") and l.split(":", 1)[1].startswith("connected")
                   for l in dispositivos.splitlines() if ":" in l)
    conectado = conectividad == "full" or (bool(nombre) and enlazado and conectividad != "none")
    redes = {}
    _, lista = orden("nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", "auto")
    for linea in lista.splitlines():
        campos = re.split(r"(?<!\\):", linea)
        if len(campos) < 4 or not campos[1]:
            continue
        red = campos[1].replace("\\:", ":")
        senal = int(campos[2]) if campos[2].isdigit() else 0
        if red not in redes or senal > redes[red]["senal"]:
            redes[red] = {"red": red, "senal": senal, "segura": campos[3] not in ("", "--"), "usada": campos[0] == "*"}
    # Por su UUID (el nombre del perfil lo pone la red de al lado: «id», «uuid»… engañarían a nmcli) y con su SSID
    recordar = conectado and nombre not in ("", "cable") and bool(uuid) and not clave_en_el_sistema(uuid)
    ssid = _campo(uuid, "802-11-wireless.ssid") if recordar else ""
    return {"conectado": conectado, "nombre": nombre, "recordar": recordar, "ssid": ssid or nombre,
            "redes": sorted(redes.values(), key=lambda r: -r["senal"])[:12]}


def _campo(uuid, campo, *antes):
    _, valor = orden(*antes, "nmcli", "-s", "-g", campo, "connection", "show", "uuid", uuid, espera=15)
    return valor.strip()


def clave_en_el_sistema(uuid):
    """¿La clave del wifi activo está guardada en el sistema (psk-flags 0), para que networkcfg la copie al equipo
    instalado? Asus 08/11: el perfil lo creó el wifi de Plasma, el instalador lo dio por bueno y, tras instalar, el
    equipo arrancó sin la clave. Si está en la cartera de la persona de la sesión en vivo, se le pide a ella (nmcli como
    esa persona) y se guarda en el sistema; si no se puede, la página pide la clave una vez."""
    if _campo(uuid, "802-11-wireless-security.key-mgmt") not in ("wpa-psk", "sae"):
        return True  # abierta (o de empresa, que no se toca)
    if _campo(uuid, "802-11-wireless-security.psk-flags").startswith("0") and _campo(
            uuid, "802-11-wireless-security.psk"):
        return True
    try:
        uids = sorted(int(d.name) for d in pathlib.Path("/run/user").iterdir() if d.name.isdigit() and int(d.name) >= 1000)
    except OSError:
        uids = []
    for uid in uids:
        try:
            persona = pwd.getpwuid(uid).pw_name
        except KeyError:
            continue
        clave = _campo(uuid, "802-11-wireless-security.psk", "runuser", "-u", persona, "--")
        if 8 <= len(clave) <= 63:
            codigo, _ = orden("nmcli", "connection", "modify", "uuid", uuid, "wifi-sec.psk", clave, "wifi-sec.psk-flags",
                              "0", espera=15)
            del clave
            return codigo == 0
    return False


def conectar_wifi(valor):
    if not isinstance(valor, dict):
        return None
    red, clave = str(valor.get("red", "")), str(valor.get("clave", ""))
    if not 0 < len(red) <= 32 or len(clave) > 63 or "\n" in clave:
        return None
    # Si la red ya tiene un perfil (lo creó el wifi de Plasma en la sesión en vivo), su clave está en la cartera de
    # la persona y este programa (root) no la ve: «connect» reutilizaba ese perfil sin clave y fallaba aunque la
    # clave fuera buena (Asus, 07/11). Se le pone la clave al propio perfil, guardada en el sistema (psk-flags 0:
    # así el paso networkcfg la copia al equipo instalado y no la vuelve a pedir), y se levanta.
    _, perfiles = orden("nmcli", "-t", "-f", "NAME,TYPE", "connection", "show")
    existe = any(l.rsplit(":", 1) == [red.replace(":", "\\:"), "802-11-wireless"] for l in perfiles.splitlines())
    if existe and clave:
        codigo, _ = orden("nmcli", "connection", "modify", red, "wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", clave,
                          "wifi-sec.psk-flags", "0", espera=15)
        if codigo == 0:
            codigo, _ = orden("nmcli", "--wait", "40", "connection", "up", red, espera=45)
            if codigo == 0:
                return {"ok": True}
    argv = ["nmcli", "--wait", "40", "device", "wifi", "connect", red]
    if clave:
        argv += ["password", clave]  # en la sesión en vivo, de una sola persona; nunca va al registro
    codigo, _ = orden(*argv, espera=45)
    if codigo == 0 and clave:  # que el equipo instalado también la tenga
        orden("nmcli", "connection", "modify", red, "wifi-sec.psk-flags", "0", espera=15)
    return {"ok": codigo == 0}


# ---------- la IA ----------
def comprobar_llave(proveedor, llave, url):
    """True: vale · False: la rechazan · None: no se pudo saber (sin internet o el proveedor no contesta)."""
    cabeceras = {"Authorization": f"Bearer {llave}", "User-Agent": "MarkaiOS-instalador"}
    if proveedor == "claude":
        cabeceras.update({"x-api-key": llave, "anthropic-version": "2023-06-01"})
    try:
        with urllib.request.urlopen(urllib.request.Request(url + "/models", headers=cabeceras), timeout=10) as r:
            datos = json.loads(r.read(2_000_000) or b"{}")
            return True, [m.get("id", "") for m in datos.get("data", []) if isinstance(m, dict)]
    except urllib.error.HTTPError as e:
        return (False if e.code in (401, 403) else None), []
    except (OSError, ValueError):
        return None, []


def elegir_modelos(proveedor, hay):
    """Para la llave propia: un modelo barato y rápido de los que de verdad tiene la cuenta (si se pudo mirar)."""
    preferidos = {"claude": ["haiku", "sonnet"], "openai": ["mini", "gpt"], "otro": [""]}.get(proveedor, [""])
    for trozo in preferidos:
        candidatos = sorted((m for m in hay if trozo in m and not re.search(
            r"embed|audio|tts|transcri|realtime|search|image|moderation", m)), reverse=True)
        if candidatos:
            return candidatos[:2]
    return {"claude": ["claude-haiku-5-5"], "openai": ["gpt-5-mini"]}.get(proveedor, [])


def guardar_ia(valor):
    if not isinstance(valor, dict) or valor.get("modo") not in ("gratis", "propia", "luego"):
        return None
    modo = valor["modo"]
    if modo == "luego":
        quitar_llaves()
        return {"valida": None}, {"modo": "luego"}
    proveedor = str(valor.get("proveedor", ""))
    llave = str(valor.get("llave", "")).strip()
    if (modo == "gratis" and proveedor not in GRATIS) or (modo == "propia" and proveedor not in PROPIAS):
        return None
    if not FORMA_LLAVE.match(llave):
        return {"valida": False}, None
    url = PROVEEDORES.get(proveedor) or str(valor.get("url", "")).strip().rstrip("/")
    if not re.match(r"^https://[A-Za-z0-9.\-]+(:\d+)?(/[A-Za-z0-9._~/\-]*)?$", url):
        return {"valida": False, "url": False}, None
    valida, hay = comprobar_llave(proveedor, llave, url)
    if valida is False:
        return {"valida": False}, None
    eleccion = {"modo": modo, "proveedor": proveedor, "comprobada": bool(valida)}
    if modo == "propia":
        modelos = elegir_modelos(proveedor, hay)
        if not modelos:  # otro proveedor sin poder mirar sus modelos: no se puede dejar lista; después, con Markai
            return {"valida": None, "sin_modelos": True}, None
        eleccion.update({"url": url, "modelos": modelos})
        try:
            tope = float(str(valor.get("tope_mes", "")).replace(",", "."))
            eleccion["tope_mes"] = max(0.0, min(tope, 10_000.0))
        except ValueError:
            eleccion["tope_mes"] = 5.0  # sin tope escrito: 5 al mes, para que nada cobre sin verse
    nombre = "propia" if modo == "propia" else proveedor
    guardar_llave(nombre, llave)
    return {"valida": valida}, eleccion


def guardar_llave(nombre, llave):
    """Vale la última elección (una sola llave): si la persona cambia de opción, la anterior se olvida."""
    LLAVES.touch(mode=0o600, exist_ok=True)
    os.chmod(LLAVES, 0o600)
    LLAVES.write_text(json.dumps({nombre: llave}))


def quitar_llaves():
    LLAVES.unlink(missing_ok=True)


# ---------- el navegador y el portapapeles de la persona (sesión en vivo) ----------
def en_sesion(*argv, espera=10):
    """Una orden dentro de la sesión del invitado (su navegador, su portapapeles), nunca como root."""
    return orden("systemd-run", "--quiet", "--user", f"--machine={USUARIO_VIVO}@.host", "--collect", "--pipe",
                 "--wait", *argv, espera=espera)


def abrir_pagina(proveedor):
    if proveedor not in PAGINAS:
        return None
    # Sin --wait: el navegador sigue abierto
    codigo, _ = orden("systemd-run", "--quiet", "--user", f"--machine={USUARIO_VIVO}@.host", "--collect",
                      "xdg-open", PAGINAS[proveedor])
    return {"ok": codigo == 0}


def leer_portapapeles():
    _, texto = en_sesion("busctl", "--user", "--json=short", "call", "org.kde.klipper", "/klipper",
                         "org.kde.klipper.klipper", "getClipboardContents")
    try:
        llave = json.loads(texto)["data"][0].strip()
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        llave = ""
    return {"llave": llave if FORMA_LLAVE.match(llave) else ""}  # solo si parece una llave: nada más sale de aquí


# ---------- lo elegido (sin llaves) ----------
def limpiar(clave, valor):
    if clave == "uso" and isinstance(valor, list):
        return [u for u in valor if u in USOS]
    if clave == "equipo" and isinstance(valor, dict):
        return {"terceros": valor.get("terceros") is True,
                "efectos": valor.get("efectos") if valor.get("efectos") in ("completos", "ligeros") else "ligeros"}
    if clave == "correo" and isinstance(valor, str):
        correo = valor.strip()
        return correo if correo == "" or FORMA_CORREO.match(correo) else None
    return None


def apuntar(clave, valor):
    try:
        todo = json.loads(ARCHIVO.read_text())
    except (OSError, ValueError):
        todo = {}
    todo[clave] = valor
    ARCHIVO.write_text(json.dumps(todo, ensure_ascii=False))


class Receptor(http.server.BaseHTTPRequestHandler):
    def responder(self, codigo, datos=None):
        cuerpo = json.dumps(datos).encode() if datos is not None else b""
        self.send_response(codigo)
        if datos is not None:
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self):
        if self.path == "/red":
            return self.responder(200, estado_red())
        if self.path == "/portapapeles":
            return self.responder(200, leer_portapapeles())
        self.responder(404)

    def do_POST(self):
        try:
            datos = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 4096)))
            clave, valor = datos.get("clave"), datos.get("valor")
        except (ValueError, AttributeError):
            return self.responder(400)
        if clave == "wifi":
            r = conectar_wifi(valor)
            return self.responder(200, r) if r else self.responder(400)
        if clave == "abrir":
            r = abrir_pagina(valor)
            return self.responder(200, r) if r else self.responder(400)
        if clave == "ia":
            r = guardar_ia(valor)
            if r is None:
                return self.responder(400)
            respuesta, eleccion = r
            if eleccion is not None:
                apuntar("ia", eleccion)
            return self.responder(200, respuesta)
        valor = limpiar(clave, valor)
        if valor is None:
            return self.responder(400)
        apuntar(clave, valor)
        self.responder(204)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    os.umask(0o077)  # lo que se escribe aquí, solo para root
    http.server.ThreadingHTTPServer(("127.0.0.1", 8771), Receptor).serve_forever()
