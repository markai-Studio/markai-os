# SPDX-License-Identifier: GPL-3.0-or-later
"""markai-libre · pantalla en el navegador, solo para este equipo.

Uso: python3 servidor.py      (abre el navegador solo)

Seguridad (el fallo de OpenClaw fue que una web cualquiera podía mandar órdenes al agente local):
- Escucha solo en 127.0.0.1: nadie de la red puede entrar.
- Código secreto nuevo en cada arranque. Va en la dirección que se abre y luego en cada petición.
- Se comprueba de qué web viene cada petición (Origin, Host y Sec-Fetch-Site). Si no es la propia pantalla, se rechaza.
- Las órdenes solo se aceptan en JSON, así una web de fuera no puede mandarlas con un formulario escondido.
- La página no se puede meter dentro de otra web: así nadie engaña al usuario para que pulse ✅.
"""
import hmac
import http.server
import itertools
import json
import os
import pathlib
import secrets
import shutil
import subprocess
import threading
import urllib.parse
import urllib.request
import webbrowser

RAIZ = pathlib.Path(__file__).parent
CONFIG = pathlib.Path(os.environ.get("MARKAI_CONFIG", RAIZ / "config.json"))
WEB = RAIZ / "web"
TOKEN = secrets.token_urlsafe(32)


def leer_config():
    try:
        return json.loads(CONFIG.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


# El agente lee modelo, carpeta y si hay IA grande al importarse: se fijan antes desde la configuración.
_config = leer_config()
os.environ.setdefault("MARKAI_MODELO", _config.get("modelo") or "qwen3.5:9b")
if _config.get("trabajo"):
    os.environ.setdefault("MARKAI_TRABAJO", _config["trabajo"])
os.environ["MARKAI_IA_GRANDE"] = "1" if _config.get("ia_grande") else "0"

import agente  # noqa: E402
import herramientas  # noqa: E402
import rutas  # noqa: E402
import equipo  # noqa: E402
import frenos  # noqa: E402


class Pantalla:
    """La versión «navegador» de agente.Terminal: guarda avisos y espera el ✅ que llega por la web."""

    def __init__(self):
        self.eventos = []
        self.pendientes = {}
        self.ids = itertools.count(1)
        self.cerrojo = threading.Lock()
        self.trabajando = False

    def avisar(self, tipo, texto, **datos):
        with self.cerrojo:
            self.eventos.append({"n": len(self.eventos), "tipo": tipo, "texto": texto, **datos})

    def aprobar(self, herramienta, args, motivo, leyo_de_fuera, modo="pantalla"):
        n = next(self.ids)
        espera = threading.Event()
        self.pendientes[n] = {"espera": espera, "ok": False}
        self.avisar("pide_ok", f"El agente quiere usar «{herramienta}» ({motivo})", id=n, modo=modo, herramienta=herramienta,
                    motivo=motivo, args={k: str(v)[:600] for k, v in args.items()},
                    avisos=agente.avisos_de_aprobacion(herramienta, leyo_de_fuera))
        espera.wait(timeout=600)  # sin respuesta en 10 minutos cuenta como «no»
        ok = self.pendientes.pop(n)["ok"]
        self.avisar("decision", "Aprobado" if ok else "No aprobado", id=n, ok=ok)
        return ok

    def responder(self, n, ok):
        if n in self.pendientes:
            self.pendientes[n]["ok"] = bool(ok)
            self.pendientes[n]["espera"].set()

    def trabajar(self, tarea):
        self.trabajando = True
        self.avisar("pedido", "(pedido con una contraseña: no se muestra)" if frenos.dicta_clave(tarea) else tarea)
        try:
            agente.trabajar(tarea, ui=self)
        except Exception as error:
            self.avisar("respuesta", f"Algo ha fallado: {error}")
        finally:
            self.trabajando = False
            self.avisar("listo", "")


PANTALLA = Pantalla()


def cuenta_claude():
    """Si el usuario entró con su cuenta de Claude en este equipo. No gasta nada ni ve ninguna clave."""
    if not shutil.which("claude"):
        return {"instalado": False, "dentro": False}
    try:
        datos = json.loads(subprocess.run(["claude", "auth", "status", "--json"], capture_output=True,
                                          text=True, timeout=15).stdout)
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        datos = {}
    return {"instalado": True, "dentro": bool(datos.get("loggedIn")), "correo": datos.get("email")}


def ia_en_uso():
    """La IA que está usando ahora (la elige sistema/ia y la deja en /etc/markai/ia.conf)."""
    if agente.MOTOR != "llama":
        return leer_config().get("modelo") or ""
    try:
        linea = next(l for l in pathlib.Path("/etc/markai/ia.conf").read_text().splitlines() if l.startswith("MODELO="))
    except (OSError, StopIteration):
        return ""
    archivo = pathlib.Path(linea.split("=", 1)[1]).stem
    nivel = next((n[1] for n in equipo.NIVELES if n[3] == archivo), "")
    return f"{nivel} ({archivo})" if nivel else archivo


def modelos_instalados():
    if agente.MOTOR == "llama":  # la IA de Markai OS: los archivos que hay en el equipo
        return equipo.instaladas()
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=3) as r:
            return [m["name"] for m in json.load(r).get("models", [])]
    except OSError:
        return []


class Manejador(http.server.BaseHTTPRequestHandler):
    server_version = "markai-libre"

    def log_message(self, *args):
        pass  # lo importante ya va al registro del agente

    # --- seguridad -------------------------------------------------------------------------
    def _propias(self):
        puerto = self.server.server_address[1]
        return {f"127.0.0.1:{puerto}", f"localhost:{puerto}"}

    def _permitido(self, con_token=True):
        """Rechaza lo que no venga de la propia pantalla. Devuelve el motivo si se rechaza."""
        if self.headers.get("Host") not in self._propias():
            return "host"  # protege contra webs que se hacen pasar por 127.0.0.1 (DNS rebinding)
        origen = self.headers.get("Origin")
        if origen and urllib.parse.urlsplit(origen).netloc not in self._propias():
            return "origen"
        if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
            return "sitio"
        if con_token and not hmac.compare_digest(self.headers.get("X-Markai-Token", ""), TOKEN):
            return "codigo"
        return None

    def _rechazar(self, motivo):
        frenos.registrar("pantalla_rechazo", motivo=motivo, ruta=self.path.split("?")[0],
                         origen=self.headers.get("Origin"), sitio=self.headers.get("Sec-Fetch-Site"))
        self._enviar(403, {"error": "No permitido"})

    def _enviar(self, codigo, cuerpo, tipo="application/json; charset=utf-8"):
        datos = json.dumps(cuerpo, ensure_ascii=False).encode() if isinstance(cuerpo, (dict, list)) else cuerpo
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; form-action 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(datos)

    # --- rutas ---------------------------------------------------------------------------------
    def do_GET(self):
        ruta = urllib.parse.urlsplit(self.path)
        if ruta.path in ("/app.js", "/estilo.css"):
            motivo = self._permitido(con_token=False)
            if motivo:
                return self._rechazar(motivo)
            tipo = "text/javascript" if ruta.path.endswith(".js") else "text/css"
            return self._enviar(200, (WEB / ruta.path[1:]).read_bytes(), f"{tipo}; charset=utf-8")
        if ruta.path == "/":
            motivo = self._permitido(con_token=False)
            codigo = urllib.parse.parse_qs(ruta.query).get("t", [""])[0]
            if motivo or not hmac.compare_digest(codigo, TOKEN):
                return self._rechazar(motivo or "codigo")
            return self._enviar(200, (WEB / "index.html").read_bytes(), "text/html; charset=utf-8")
        motivo = self._permitido()
        if motivo:
            return self._rechazar(motivo)
        if ruta.path == "/api/eventos":
            desde = int(urllib.parse.parse_qs(ruta.query).get("desde", ["0"])[0])
            return self._enviar(200, {"eventos": PANTALLA.eventos[desde:], "trabajando": PANTALLA.trabajando,
                                      "pausa": frenos.en_pausa()})
        if ruta.path == "/api/rutas":  # lo que ha aprendido, para verlo y borrarlo
            return self._enviar(200, {"rutas": [{"frase": f, **r} for f, r in sorted(rutas.aprendidas().items())
                                                if r["veces"] >= rutas.VECES_PARA_APRENDER]})
        if ruta.path == "/api/estado":
            config = leer_config()
            return self._enviar(200, {
                "config": config, "equipo": equipo.revisar(), "modelos": modelos_instalados(), "motor": agente.MOTOR,
                "ia_en_uso": ia_en_uso(),
                "claude": cuenta_claude(), "trabajo": str(agente.TRABAJO), "internet": agente.hay_internet(),
            })
        self._enviar(404, {"error": "No existe"})

    def do_HEAD(self):
        # El abridor de enlaces de Ubuntu pregunta antes con HEAD; mismas comprobaciones, sin cuerpo.
        self.do_GET()

    def do_POST(self):
        motivo = self._permitido()
        if motivo:
            return self._rechazar(motivo)
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self._rechazar("tipo")
        try:
            datos = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 100_000)) or b"{}")
        except json.JSONDecodeError:
            return self._enviar(400, {"error": "JSON roto"})
        ruta = self.path.split("?")[0]
        if ruta == "/api/pedido":
            if PANTALLA.trabajando:
                return self._enviar(409, {"error": "Ya estoy con una tarea"})
            texto = str(datos.get("texto", "")).strip()[:4000]
            if texto:
                threading.Thread(target=PANTALLA.trabajar, args=(texto,), daemon=True).start()
            return self._enviar(200, {"ok": True})
        if ruta == "/api/aprobar":
            PANTALLA.responder(int(datos.get("id", 0)), datos.get("ok") is True)
            return self._enviar(200, {"ok": True})
        if ruta == "/api/deshacer":  # el botón «Deshacer» (panel o aviso del escritorio)
            if PANTALLA.trabajando:
                return self._enviar(409, {"error": "Ya estoy con una tarea"})
            texto = herramientas.deshacer(agente.TRABAJO)
            frenos.registrar("deshacer", texto=texto)
            PANTALLA.avisar("respuesta", texto)
            return self._enviar(200, {"ok": True, "texto": texto})
        if ruta == "/api/rutas/olvidar":  # el ✕ de una ruta aprendida en el panel
            hecho = rutas.olvidar(str(datos.get("frase", "")))
            if hecho:
                frenos.registrar("ruta_olvidada", frase=str(datos.get("frase", ""))[:200])
            return self._enviar(200, {"ok": hecho})
        if ruta == "/api/pausa":
            frenos.pausar() if datos.get("pausa") else frenos.seguir()
            for n in list(PANTALLA.pendientes):  # en pausa, lo que esperaba ✅ queda en «no»
                if datos.get("pausa"):
                    PANTALLA.responder(n, False)
            return self._enviar(200, {"pausa": frenos.en_pausa()})
        if ruta == "/api/config":
            config = leer_config()
            config.update({k: datos[k] for k in ("nombre", "modelo", "ia_grande") if k in datos})
            config["listo"] = True
            CONFIG.write_text(json.dumps(config, ensure_ascii=False, indent=2))
            if agente.MOTOR == "llama" and "modelo" in datos:
                # Otra IA (o vacío: la que dé el equipo): se reinicia el motor, que la comprueba y la carga
                # (polkit solo deja esto)
                subprocess.run(["systemctl", "restart", "--no-block", "markai-ia.service"], timeout=30, check=False)
                threading.Thread(target=agente.calentar, daemon=True).start()
            elif config.get("modelo"):
                agente.MODELO = config["modelo"]
                threading.Thread(target=agente.calentar, daemon=True).start()  # la IA elegida, lista para el primer pedido
            os.environ["MARKAI_IA_GRANDE"] = "1" if config.get("ia_grande") else "0"
            frenos.registrar("config", **{k: config.get(k) for k in ("modelo", "ia_grande")})
            return self._enviar(200, {"ok": True})
        self._enviar(404, {"error": "No existe"})


def main():
    agente.TRABAJO.mkdir(parents=True, exist_ok=True)
    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("MARKAI_PUERTO", 0))), Manejador)
    direccion = f"http://127.0.0.1:{servidor.server_address[1]}/?t={TOKEN}"
    archivo = os.environ.get("MARKAI_TOKEN_ARCHIVO")
    if archivo:
        # Como servicio no hay terminal: la dirección con el código queda en un archivo que solo
        # pueden leer el agente y las personas del grupo markai (lo abre el icono del escritorio).
        ruta = pathlib.Path(archivo)
        ruta.unlink(missing_ok=True)
        ruta.touch(mode=0o640)
        ruta.write_text(direccion + "\n")
    print(f"markai-libre en marcha. Si no se abre solo, entra en:\n{direccion}\n(Ctrl+C para cerrar)", flush=True)
    if os.environ.get("MARKAI_SIN_NAVEGADOR") != "1":
        webbrowser.open(direccion)
    threading.Thread(target=agente.calentar, daemon=True).start()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
