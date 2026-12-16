"""Las actualizaciones de Markai por internet (beta pública, 25/11): el manifiesto firmado (v3/brazo/canal.py), el brazo
(verbo markai.actualizar), el aviso de la sesión (v3/sistema/novedades), markai-actualizar --del-canal y publicar.sh.
Todo con una llave de usar y tirar (nunca la de verdad) y un servidor https local con su propio certificado.

Casos de JC: firma mala, hash malo, versión vieja (bajada), manifiesto repetido viejo, sin internet, conexión de pago,
URL que no sea https y descarga a medias. Y: el canal apagado de fábrica. Revisión 25/11: el manifiesto caduca (y un
equipo que solo ve caducados lo dice) y va con su firma en un solo archivo (nunca una firma a medias).
   python3 -m unittest v3/sistema/prueba_canal.py
"""
import base64
import hashlib
import http.server
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request

RAIZ = pathlib.Path(__file__).resolve().parents[2]
ACT = RAIZ / "sistema" / "actualizacion"
sys.path.insert(0, str(RAIZ / "v3" / "nucleo"))
sys.path.insert(0, str(RAIZ / "v3" / "brazo"))
import canal  # noqa: E402
import reglas  # noqa: E402
import sistema as sistema_brazo  # noqa: E402
from verbos import Auditoria, Brazo, Llamador  # noqa: E402

_cargador = importlib.machinery.SourceFileLoader("novedades", str(RAIZ / "v3" / "sistema" / "novedades"))
_spec = importlib.util.spec_from_loader("novedades", _cargador)
novedades = importlib.util.module_from_spec(_spec)
_cargador.exec_module(novedades)

CAMINO = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"   # el openssl de Homebrew antes que LibreSSL
os.environ["PATH"] = CAMINO + ":" + os.environ.get("PATH", "")


def openssl_ed25519():
    d = tempfile.mkdtemp()
    try:
        return shutil.which("openssl") is not None and subprocess.run(
            ["openssl", "genpkey", "-algorithm", "ed25519", "-out", f"{d}/k"], capture_output=True).returncode == 0
    finally:
        shutil.rmtree(d, True)


HAY_OPENSSL = openssl_ed25519()


def correr(argv):
    return subprocess.run(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode


def sha256sum():
    return shutil.which("sha256sum") is not None


# ───────────────────────── llaves, archivos firmados y el servidor https ─────────────────────────
# El canal apagado («[por decidir]»): una empresa o una ISO de pruebas lo pueden dejar así
APAGADO = "URL_BASE=[por decidir]\n"

class Banco:
    """Una carpeta con: un par de llaves de prueba (y otra que no es), un certificado https para 127.0.0.1, un .sh
    firmado como los de hacer-actualizacion.sh y el servidor que los sirve."""

    def __init__(self):
        self.d = pathlib.Path(tempfile.mkdtemp(prefix="markai-canal-"))
        self.privada, self.publica = self.llaves("buena")
        self.otra_privada, self.otra_publica = self.llaves("otra")
        self.web = self.d / "web"
        self.web.mkdir()
        self.especial = {}   # ruta → función(handler) para respuestas raras (a medias, redirección…)
        self._certificado()
        self._servir()

    def llaves(self, nombre):
        privada, publica = self.d / f"{nombre}.key", self.d / f"{nombre}.pem"
        subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", str(privada)], check=True,
                       capture_output=True)
        subprocess.run(["openssl", "pkey", "-in", str(privada), "-pubout", "-out", str(publica)], check=True,
                       capture_output=True)
        return privada, publica

    def _certificado(self):
        self.cert, self.cert_llave = self.d / "web.pem", self.d / "web.key"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
                        "-nodes", "-days", "1", "-subj", "/CN=127.0.0.1", "-addext",
                        "subjectAltName=IP:127.0.0.1,DNS:localhost", "-keyout", str(self.cert_llave),
                        "-out", str(self.cert)], check=True, capture_output=True)

    def _servir(self):
        banco = self

        class Atiende(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path in banco.especial:
                    return banco.especial[self.path](self)
                f = banco.web / self.path.removeprefix("/markai/")
                if not self.path.startswith("/markai/") or "/" in self.path[8:] or not f.is_file():
                    self.send_error(404)
                    return
                datos = f.read_bytes()
                self.send_response(200)
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)

        contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contexto.load_cert_chain(self.cert, self.cert_llave)
        self.servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Atiende)
        self.servidor.socket = contexto.wrap_socket(self.servidor.socket, server_side=True)
        self.base = f"https://127.0.0.1:{self.servidor.server_address[1]}/markai"
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()

    def cerrar(self):
        self.servidor.shutdown()
        self.servidor.server_close()
        shutil.rmtree(self.d, True)

    # lo que usa el equipo para bajar: el bajar_https de verdad, fiándose solo de este certificado
    def bajar(self, url, destino, tope, espera=20):
        contexto = ssl.create_default_context(cafile=str(self.cert))
        abrir = urllib.request.build_opener(urllib.request.HTTPSHandler(context=contexto), sistema_brazo._SoloHttps,
                                            urllib.request.ProxyHandler({})).open
        return sistema_brazo.bajar_https(url, destino, tope, espera, abrir=abrir)

    # ---------- lo que se publica ----------
    def sh(self, version="1.2", carga="echo hola\n", privada=None, fecha=None, nombre=None):
        """Un .sh firmado igual que hacer-actualizacion.sh (sha256 de todo lo de antes + fecha, Ed25519)."""
        f = self.web / (nombre or f"markai-{version}.sh")
        cuerpo = f"#!/bin/bash\nset -euo pipefail\nVERSION={version}\n{carga}exit 0\n__CARGA__\nQUJD\n".encode()
        f.write_bytes(cuerpo)
        fecha = fecha or int(time.time())
        m = self.d / "mensaje-sh"
        m.write_text(f"markai-actualizacion\nfecha={fecha}\nsha256={hashlib.sha256(cuerpo).hexdigest()}\n")
        subprocess.run(["bash", str(ACT / "firmar.sh"), str(m), str(self.d / "firma-sh")], check=True,
                       env={**os.environ, "MARKAI_FIRMA_LLAVE": str(privada or self.privada)})
        with f.open("a") as x:
            x.write(f"#FIRMA fecha={fecha} sig={base64.b64encode((self.d / 'firma-sh').read_bytes()).decode()}\n")
        return f

    def publicar(self, sh, notas="arreglos de la barra", minima="0", privada=None, publica=None, dias=None,
                 reserva=None):
        """Con publicar.sh de verdad (la llave de prueba por MARKAI_FIRMA_LLAVE): deja ultima.json en la web."""
        entorno = {**os.environ, "MARKAI_FIRMA_LLAVE": str(privada or self.privada),
                   "MARKAI_FIRMA_PUBLICA": str(publica or self.publica),
                   "MARKAI_FIRMA_RESERVA": str(reserva or self.d / "sin-reserva.pem")}
        entorno.pop("MARKAI_CADUCA_DIAS", None)
        if dias is not None:
            entorno["MARKAI_CADUCA_DIAS"] = str(dias)
        return subprocess.run(["bash", str(ACT / "publicar.sh"), str(sh), self.base, notas, minima, str(self.web)],
                              capture_output=True, text=True, env=entorno)

    def manifiesto_a_mano(self, privada=None, **cambios):
        """Un ultima.json escrito a mano (lo que publicar.sh nunca dejaría salir) y firmado con `privada`."""
        ahora = int(time.time())
        m = {"formato": 2, "version": "1.2", "fecha": ahora, "caduca": ahora + 30 * 86400,
             "archivo": f"{self.base}/markai-1.2.sh", "sha256": "0" * 64, "tamano": 10, "minima": "0",
             "notas": "arreglos"}
        if "fecha" in cambios and "caduca" not in cambios and isinstance(cambios["fecha"], int):
            m["caduca"] = cambios["fecha"] + 30 * 86400
        m.update(cambios)
        m = {k: v for k, v in m.items() if v is not QUITAR}
        self.firmar_manifiesto(json.dumps(m).encode(), privada)
        return m

    def firma_de(self, datos, privada=None):
        (self.d / "mensaje-m").write_bytes(canal.mensaje(datos))
        subprocess.run(["bash", str(ACT / "firmar.sh"), str(self.d / "mensaje-m"), str(self.d / "firma-m")],
                       check=True, env={**os.environ, "MARKAI_FIRMA_LLAVE": str(privada or self.privada)})
        return base64.b64encode((self.d / "firma-m").read_bytes()).decode()

    def firmar_manifiesto(self, datos, privada=None):
        """Deja en la web el sobre (ultima.json) con estos bytes de manifiesto y su firma con `privada`."""
        self.poner_sobre(datos, self.firma_de(datos, privada))

    def poner_sobre(self, datos, firma):
        (self.web / "ultima.json").write_text(
            json.dumps({"manifiesto": datos.decode(), "firma": firma}, ensure_ascii=False))

    def sobre(self):
        """(bytes del manifiesto, firma) de lo que hay en la web."""
        return canal.abrir_sobre((self.web / "ultima.json").read_bytes())

    def buscar(self, puesta="", fecha_vista=0, publica=None, ahora=None):
        carpeta = tempfile.mkdtemp(dir=self.d)
        return canal.buscar(self.base, carpeta, self.bajar, correr, str(publica or self.publica),
                            canal.instalada(puesta), fecha_vista, ahora)


QUITAR = object()   # manifiesto_a_mano(campo=QUITAR): sin ese campo


@unittest.skipUnless(HAY_OPENSSL and sha256sum(), "hace falta openssl con Ed25519 y sha256sum")
class ConBanco(unittest.TestCase):
    def setUp(self):
        self.b = Banco()
        self.addCleanup(self.b.cerrar)

    def publicada(self, version="1.2", **k):
        sh = self.b.sh(version)
        r = self.b.publicar(sh, **k)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        return sh

    def rechazo(self, motivo, **k):
        with self.assertRaises(canal.Rechazo) as e:
            self.b.buscar(**k)
        self.assertEqual(e.exception.motivo, motivo, str(e.exception))
        return e.exception


# ───────────────────────── el manifiesto ─────────────────────────
class Manifiesto(ConBanco):
    def test_publicado_se_acepta_y_el_archivo_cuadra(self):
        sh = self.publicada(notas="la barra se cierra con Esc")
        m = self.b.buscar(puesta="1.1 abc123")
        self.assertEqual((m["version"], m["notas"], m["minima"]), ("1.2", "la barra se cierra con Esc", "0"))
        self.assertEqual(m["archivo"], f"{self.b.base}/{sh.name}")
        self.assertEqual(m["tamano"], sh.stat().st_size)
        destino = self.b.d / "bajado.sh"
        canal.bajar_archivo(m, str(destino), self.b.bajar)
        self.assertEqual(destino.read_bytes(), sh.read_bytes())
        self.assertEqual(canal.version_del_sh(destino.read_text()), "1.2")

    def test_firma_mala(self):
        self.publicada()
        datos, firma = self.b.sobre()
        self.b.poner_sobre(datos.replace(b"arreglos de la barra", b"arreglos de la barro"), firma)
        self.rechazo("firma")   # una letra cambiada
        self.b.firmar_manifiesto(datos, privada=self.b.otra_privada)
        self.rechazo("firma")   # firmado con otra llave
        self.b.poner_sobre(datos, "no es una firma")
        self.rechazo("firma")
        self.b.poner_sobre(datos, "")
        self.rechazo("firma")   # sin firma: no se mira nada más
        (self.b.web / "ultima.json").write_bytes(datos)
        self.rechazo("formato")   # el manifiesto suelto, sin sobre (como antes del 25/11): no vale
        (self.b.web / "ultima.json").unlink()
        self.rechazo("web")

    def test_un_solo_archivo(self):
        """Revisión 25/11: el manifiesto y su firma van juntos; se baja un archivo y se sube de una vez."""
        self.publicada()
        self.assertEqual(sorted(p.name for p in self.b.web.iterdir()), ["markai-1.2.sh", "ultima.json"])
        sobre = json.loads((self.b.web / "ultima.json").read_text())
        self.assertEqual(set(sobre), {"manifiesto", "firma"})
        self.assertRegex(sobre["firma"], canal.FIRMA_B64.pattern)
        self.assertEqual(canal.leer(sobre["manifiesto"].encode())["version"], "1.2")
        for raro in (b"[]", b'{"manifiesto": "x"}', b'{"manifiesto": 1, "firma": "x"}',
                     b'{"manifiesto": "x", "firma": "y", "otro": 1}', b"\xff", b"x" * (canal.TOPE_MANIFIESTO + 1)):
            with self.subTest(raro=raro[:20]):
                with self.assertRaises(canal.Rechazo) as e:
                    canal.abrir_sobre(raro)
                self.assertEqual(e.exception.motivo, "formato")

    def test_caducado_no_se_pone(self):
        """Revisión 25/11 (canal congelado): pasada su «caduca», un manifiesto firmado de verdad ya no vale."""
        self.publicada("1.2")
        m = self.b.buscar(puesta="1.1")
        self.assertEqual(m["caduca"] - m["fecha"], 30 * 86400, "publicar.sh: 30 días de fábrica")
        e = self.rechazo("caducado", puesta="1.1", ahora=m["caduca"] + 1)
        self.assertEqual(e.manifiesto["version"], "1.2", "firmado: su fecha se puede apuntar igual")
        self.rechazo("caducado", puesta="1.2", ahora=m["caduca"] + 1)   # también sin nada nuevo: se sabe que no se mueve
        self.assertEqual(self.b.buscar(puesta="1.1", ahora=m["caduca"])["version"], "1.2")
        ahora = int(time.time())
        self.b.manifiesto_a_mano(fecha=ahora - 40 * 86400)   # uno viejo, firmado de verdad, servido otra vez
        self.rechazo("caducado", puesta="1.1")

    def test_la_firma_de_un_sh_no_vale_para_el_manifiesto(self):
        """El mensaje firmado empieza distinto («markai-manifiesto» / «markai-actualizacion»)."""
        datos = json.dumps({"x": 1}).encode()
        m = self.b.d / "m"
        m.write_text(f"markai-actualizacion\nfecha=1\nsha256={hashlib.sha256(datos).hexdigest()}\n")
        subprocess.run(["bash", str(ACT / "firmar.sh"), str(m), str(self.b.d / "f")], check=True,
                       env={**os.environ, "MARKAI_FIRMA_LLAVE": str(self.b.privada)})
        self.b.poner_sobre(datos, base64.b64encode((self.b.d / "f").read_bytes()).decode())
        self.rechazo("firma")

    def test_hash_malo(self):
        sh = self.publicada()
        m = self.b.buscar()
        bueno = sh.read_bytes()
        sh.write_bytes(bueno.replace(b"echo hola", b"echo malo"))   # mismo tamaño, otro contenido
        destino = self.b.d / "bajado.sh"
        with self.assertRaises(canal.Rechazo) as e:
            canal.bajar_archivo(m, str(destino), self.b.bajar)
        self.assertEqual(e.exception.motivo, "hash")
        self.assertFalse(destino.exists(), "lo que no vale no se queda en el disco")
        sh.write_bytes(bueno + b"# un poco mas\n")   # más largo de lo firmado: ni se termina de bajar
        with self.assertRaises(canal.Rechazo) as e:
            canal.bajar_archivo(m, str(destino), self.b.bajar)
        self.assertEqual(e.exception.motivo, "tope")
        self.assertFalse(destino.exists())

    def test_version_vieja_no_se_pone(self):
        self.publicada("1.2")
        for puesta in ("1.2 abc", "1.3 abc", "2.0 x", "1.2.0 x"):
            with self.subTest(puesta=puesta):
                e = self.rechazo("vieja", puesta=puesta)
                self.assertEqual(e.manifiesto["version"], "1.2", "firmado: su fecha se puede apuntar igual")
        for puesta in ("1.1 abc", "1.1.9 x", "", "2411 abc", "prueba abc"):   # las de antes del canal: más viejas
            with self.subTest(puesta=puesta):
                self.assertEqual(self.b.buscar(puesta=puesta)["version"], "1.2")

    def test_version_minima(self):
        self.publicada("1.5", minima="1.2")
        self.rechazo("minima", puesta="1.1 abc")
        self.assertEqual(self.b.buscar(puesta="1.2 abc")["version"], "1.5")

    def test_manifiesto_repetido_viejo(self):
        self.publicada("1.3")
        nuevo = self.b.buscar(puesta="1.1")
        # alguien vuelve a servir un manifiesto de antes, firmado de verdad (fecha más vieja)
        self.b.manifiesto_a_mano(version="1.2", fecha=nuevo["fecha"] - 86400)
        self.rechazo("repetido", puesta="1.1", fecha_vista=nuevo["fecha"])
        self.assertEqual(self.b.buscar(puesta="1.1", fecha_vista=nuevo["fecha"] - 86400)["version"], "1.2")

    def test_url_que_no_es_https(self):
        for archivo in (f"http://127.0.0.1/markai-1.2.sh", "ftp://x/y.sh", "https://usuario:clave@x/y.sh",
                        "https:///sin-servidor.sh", "https://x/y z.sh", "file:///etc/passwd"):
            with self.subTest(archivo=archivo):
                self.b.manifiesto_a_mano(archivo=archivo)   # aunque esté firmado
                self.rechazo("formato")
        # y bajar_https nunca baja de http, ni siquiera tras una redirección desde https
        self.assertEqual(self.b.bajar("http://127.0.0.1:9/x", str(self.b.d / "x1"), 100), "web")

        def a_http(h):
            h.send_response(302)
            h.send_header("Location", "http://127.0.0.1:9/markai-1.2.sh")
            h.end_headers()
        self.b.especial["/markai/redirige.sh"] = a_http
        self.assertEqual(self.b.bajar(f"{self.b.base}/redirige.sh", str(self.b.d / "x2"), 100), "web")
        self.assertFalse((self.b.d / "x2").exists())
        # publicar.sh tampoco deja salir una URL base que no sea https
        r = subprocess.run(["bash", str(ACT / "publicar.sh"), str(self.b.sh()), "http://ejemplo.com/markai", "x", "0",
                            str(self.b.d)], capture_output=True, text=True,
                           env={**os.environ, "MARKAI_FIRMA_LLAVE": str(self.b.privada),
                                "MARKAI_FIRMA_PUBLICA": str(self.b.publica)})
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((self.b.d / "ultima.json").exists())

    def test_descarga_a_medias(self):
        sh = self.publicada()
        m = self.b.buscar()
        datos = sh.read_bytes()

        def corta_con_largo(h):   # dice el tamaño entero y corta a la mitad
            h.send_response(200)
            h.send_header("Content-Length", str(len(datos)))
            h.end_headers()
            h.wfile.write(datos[: len(datos) // 2])
            h.wfile.flush()
            h.close_connection = True

        def corta_sin_largo(h):   # sin decir el tamaño: llega menos y se acaba «bien»
            h.send_response(200)
            h.send_header("Connection", "close")
            h.end_headers()
            h.wfile.write(datos[: len(datos) // 2])
            h.close_connection = True
        for nombre, f, motivos in (("con largo", corta_con_largo, {"red", "a_medias"}),
                                   ("sin largo", corta_sin_largo, {"a_medias"})):
            with self.subTest(nombre):
                self.b.especial[f"/markai/{sh.name}"] = f
                destino = self.b.d / f"medias-{len(nombre)}.sh"
                with self.assertRaises(canal.Rechazo) as e:
                    canal.bajar_archivo(m, str(destino), self.b.bajar)
                self.assertIn(e.exception.motivo, motivos)
                self.assertFalse(destino.exists(), "nada a medias en el disco")

    def test_sin_internet(self):
        """Nadie contesta (sin red, sin DNS o la web caída): «red», y no queda nada bajado."""
        carpeta = tempfile.mkdtemp(dir=self.b.d)
        with self.assertRaises(canal.Rechazo) as e:
            canal.buscar("https://127.0.0.1:9/markai", carpeta, self.b.bajar, correr, str(self.b.publica), (0,), 0)
        self.assertEqual(e.exception.motivo, "red")
        self.assertEqual(os.listdir(carpeta), [])

    def test_campos_raros(self):
        for cambio in ({"version": "1"}, {"version": "1.2; rm -rf /"}, {"fecha": "1764000000"}, {"tamano": -1},
                       {"tamano": canal.TOPE_ARCHIVO + 1}, {"sha256": "A" * 64}, {"notas": ""},
                       {"notas": "x" * 300}, {"notas": "hola\nmundo"}, {"minima": "1"}, {"formato": 1},
                       {"formato": 3}, {"otro": 1}, {"caduca": QUITAR}, {"caduca": "1800000000"},
                       {"caduca": int(time.time()) - 1, "fecha": int(time.time())},
                       {"caduca": int(time.time()) + canal.VIGENCIA_MAX + 3600}):
            with self.subTest(cambio=cambio):
                self.b.manifiesto_a_mano(**cambio)
                self.rechazo("formato")


class CanalApagado(unittest.TestCase):
    def test_de_fabrica_la_seccion_de_markai_os(self):
        # JC 26/11: el canal ya tiene su sitio (la sección de Markai OS en la web de Markai Studio)
        conf = (ACT / "actualizaciones.conf").read_text()
        self.assertEqual(canal.url_base(conf), "https://markaistudio.com/markai-os/actualizaciones")
        self.assertIsNone(canal.url_base(APAGADO))
        self.assertEqual(canal.POR_DECIDIR, "[por decidir]")
        for texto in ("", "URL_BASE=", "URL_BASE=http://web.com/markai", "URL_BASE=ftp://x", "URL_BASE=https://"):
            self.assertIsNone(canal.url_base(texto), texto)
        self.assertEqual(canal.url_base('# hola\nURL_BASE="https://web.com/markai/"\n'), "https://web.com/markai")

    def test_apagado_no_baja_nada(self):
        bajadas = []
        que, m = novedades.mirar({}, time.time(), APAGADO, "", lambda: "ok",
                                 lambda *a: bajadas.append(a), correr)
        self.assertEqual((que, m, bajadas), ("apagado", None, []))


class LaRed(unittest.TestCase):
    """NetworkManager: Metered (1 sí, 3 «parece que sí») y Connectivity (4 completa)."""

    def test_de_pago_y_sin_internet(self):
        self.assertEqual(canal.red("u 1\n", "u 4\n"), "medida")
        self.assertEqual(canal.red("u 3", "u 4"), "medida")      # p. ej. el celular compartiendo datos
        self.assertEqual(canal.red("u 2", "u 4"), "ok")
        self.assertEqual(canal.red("u 4", "u 4"), "ok")
        self.assertEqual(canal.red("u 2", "u 1"), "sin_red")
        self.assertEqual(canal.red("u 2", "u 2"), "sin_red")     # portal cautivo
        self.assertEqual(canal.red("", ""), "ok")                # sin NetworkManager: lo dirá la descarga

    def test_con_red_de_pago_o_sin_red_no_se_baja_nada(self):
        conf = "URL_BASE=https://web.com/markai"
        for red in ("medida", "sin_red"):
            bajadas, estado = [], {}
            que, _ = novedades.mirar(estado, 1e9, conf, "", lambda r=red: r, lambda *a: bajadas.append(a), correr)
            self.assertEqual((que, bajadas), (red, []))
            self.assertNotIn("mirado", estado, "se vuelve a mirar en cuanto haya buena conexión")

    def test_las_ordenes_de_networkmanager(self):
        self.assertEqual(canal.ORDEN_METERED[-1], "Metered")
        self.assertEqual(canal.ORDEN_CONECTIVIDAD[-1], "Connectivity")
        self.assertEqual(canal.ORDEN_METERED[:2], ["busctl", "get-property"])


# ───────────────────────── el aviso de la sesión ─────────────────────────
class Novedades(ConBanco):
    def mirar(self, estado, ahora=None, puesta="1.1 abc", forzar=False):
        return novedades.mirar(estado, ahora or time.time(), f"URL_BASE={self.b.base}", puesta, lambda: "ok",
                               self.b.bajar, correr, llave=str(self.b.publica), forzar=forzar)

    def test_ofrece_una_vez_y_no_da_la_lata(self):
        self.publicada(notas="la barra se cierra con Esc.")
        estado, ahora = {}, time.time()
        que, m = self.mirar(estado, ahora)
        self.assertEqual(que, "ofrecer")
        self.assertEqual(novedades.texto_nueva(m),
                         "Hay una actualización de Markai (la barra se cierra con Esc). ¿La pongo?")
        self.assertEqual(self.mirar(estado, ahora + 3600)[0], "pronto", "como mucho una vez cada 20 horas")
        self.assertEqual(self.mirar(estado, ahora + 21 * 3600)[0], "ya_ofrecida", "la misma, no al día siguiente")
        self.assertEqual(self.mirar(estado, ahora + 4 * 86400)[0], "ofrecer", "a los 3 días, otra vez")
        self.assertEqual(self.mirar(estado, ahora + 9 * 86400, puesta="1.2 abc")[0], "vieja", "ya puesta: nada")

    def test_apunta_la_fecha_y_no_acepta_una_vieja(self):
        self.publicada("1.3")
        estado = {}
        self.assertEqual(self.mirar(estado)[0], "ofrecer")
        fecha = estado["fecha"]
        self.b.manifiesto_a_mano(version="1.2", fecha=fecha - 10)
        self.assertEqual(self.mirar(estado, forzar=True)[0], "repetido")
        self.assertEqual(estado["fecha"], fecha)

    def test_firma_mala_no_se_ofrece(self):
        self.publicada()
        self.b.poner_sobre(self.b.sobre()[0], base64.b64encode(b"x" * 64).decode())
        estado = {}
        self.assertEqual(self.mirar(estado), ("firma", None))
        self.assertNotIn("fecha", estado)

    def test_canal_congelado_lo_dice_con_suavidad(self):
        """Revisión 25/11: si lleva más de una semana viendo solo manifiestos caducados, lo apunta y lo dice una vez."""
        self.publicada("1.2")
        caduca = canal.leer(self.b.sobre()[0])["caduca"]
        estado, t = {}, caduca + 10
        self.assertEqual(self.mirar(estado, t, puesta="1.2 x")[0], "caducado")
        self.assertEqual(estado["caducado_desde"], t)
        self.assertFalse(novedades.sin_novedades(estado, t))
        self.assertEqual(self.mirar(estado, t + 3 * 86400, puesta="1.2 x")[0], "caducado")
        self.assertEqual(estado["caducado_desde"], t, "desde la primera vez")
        self.assertFalse(novedades.sin_novedades(estado, t + 3 * 86400), "unos días: aún no")
        self.assertTrue(novedades.sin_novedades(estado, t + 8 * 86400), "más de una semana: se dice")
        self.assertFalse(novedades.sin_novedades(estado, t + 9 * 86400), "y no cada día")
        self.assertTrue(novedades.sin_novedades(estado, t + 40 * 86400), "como mucho una vez al mes")
        # uno al día (aunque no traiga nada nuevo) y el aviso se olvida
        self.assertEqual(self.mirar(estado, caduca - 10, puesta="1.2 x", forzar=True)[0], "vieja")
        self.assertNotIn("caducado_desde", estado)
        self.assertFalse(novedades.sin_novedades(estado, t + 80 * 86400))
        texto = novedades.frase("markai_sin_novedades")
        self.assertIn("No he podido comprobar si hay novedades de Markai", texto)

    def test_sin_red_no_cuenta_como_congelado(self):
        estado = {}
        que, _ = novedades.mirar(estado, 1e10, "URL_BASE=https://127.0.0.1:9/markai", "1.1", lambda: "ok",
                                 self.b.bajar, correr, llave=str(self.b.publica))
        self.assertEqual(que, "red")
        self.assertNotIn("caducado_desde", estado)

    def test_cuenta_como_fue_una_sola_vez(self):
        estado = {}
        t = json.dumps({"version": "1.2", "estado": "hecho", "cuando": 1000})
        self.assertEqual(novedades.texto_terminada(t, estado), "Listo: Markai quedó actualizado a la versión 1.2. "
                         "Para terminar hay que reiniciar. ¿Reinicio ahora?")
        # JC 07/12: si salió bien, se ofrece reiniciar (pregunta «reiniciar» al núcleo); si no, no
        self.assertTrue(novedades.hecha(t))
        self.assertFalse(novedades.hecha(json.dumps({"version": "1.3", "estado": "deshecho", "cuando": 2000})))
        self.assertFalse(novedades.hecha("no json"))
        self.assertIsNone(novedades.texto_terminada(t, estado), "ya contado")
        self.assertIn("dejé Markai como estaba", novedades.texto_terminada(
            json.dumps({"version": "1.3", "estado": "deshecho", "cuando": 2000}), estado))
        self.assertIsNone(novedades.texto_terminada(
            json.dumps({"version": "1.4", "estado": "poniendo", "cuando": 3000}), estado), "aún no terminó")
        for raro in ("", "no json", json.dumps({"version": "1.4; x", "estado": "hecho", "cuando": 4000})):
            self.assertIsNone(novedades.texto_terminada(raro, estado))


# ───────────────────────── el brazo (root) ─────────────────────────
class SistemaDePrueba:
    """Lo justo del sistema del brazo, de verdad donde importa: bajar (https local), openssl y markai-actualizar
    --comprobar con la llave de prueba. Lo que lanzaría (markai-actualizar --del-canal) solo se apunta."""

    def __init__(self, banco, conf, puesta="1.1 abc", metered="u 4", conectividad="u 4"):
        self.b, self.estado = banco, pathlib.Path(tempfile.mkdtemp(dir=banco.d))
        self.archivos = {canal.CONF: conf, canal.INSTALADA: puesta}
        self.metered, self.conectividad = metered, conectividad
        self.guardado, self.lanzadas, self.bajadas, self.activas = {}, [], [], set()
        self.reserva = banco.d / "sin-reserva.pem"   # la llave de reserva de markai-actualizar (26/11)

    def correr(self, argv, espera=30):
        if argv[:2] == ["busctl", "get-property"]:
            return 0, self.metered if argv[-1] == "Metered" else self.conectividad
        if argv[0] == "openssl":
            argv = [x.replace(canal.LLAVE, str(self.b.publica)) for x in argv]
        if argv[0] == "/usr/sbin/markai-actualizar":
            argv = ["bash", str(ACT / "markai-actualizar"), *argv[1:]]
        p = subprocess.run(argv, capture_output=True, text=True,
                           env={**os.environ, "MARKAI_FIRMA_PUBLICA": str(self.b.publica),
                                "MARKAI_FIRMA_RESERVA": str(self.reserva)})
        return p.returncode, p.stdout + p.stderr

    def bajar(self, url, destino, tope, espera=600, agente=None):
        self.bajadas.append(url)
        return self.b.bajar(url, destino, tope)

    def archivo(self, ruta):
        if ruta in self.archivos:
            return self.archivos[ruta]
        try:
            return pathlib.Path(ruta).read_text(errors="replace")[:65536]
        except OSError:
            return ""

    def carpeta_nueva(self, nombre):
        ruta = self.estado / nombre
        shutil.rmtree(ruta, ignore_errors=True)
        ruta.mkdir(mode=0o700)
        return str(ruta)

    def borrar_carpeta(self, ruta):
        shutil.rmtree(ruta, ignore_errors=True)

    def guardar(self, nombre, datos):
        self.guardado[nombre] = json.loads(json.dumps(datos))

    def leer(self, nombre):
        return self.guardado.get(nombre)

    def activa(self, unidad):
        return unidad in self.activas

    def lanzar(self, unidad, argv, propiedades=()):
        self.lanzadas.append((unidad, argv))
        return True


class ElBrazo(ConBanco):
    def setUp(self):
        super().setUp()
        self.sis = SistemaDePrueba(self.b, f"URL_BASE={self.b.base}\n")
        d = pathlib.Path(tempfile.mkdtemp(dir=self.b.d))
        self.brazo = Brazo(self.sis, Auditoria(str(d / "auditoria.log")))
        self.yo = Llamador(uid=1000, es_nucleo=True, autorizado=True, sesion_activa=True, bloqueada=False)

    def poner(self, version="1.2", llamador=None):
        args = json.dumps({"version": version})
        ficha, no = self.brazo.permiso(llamador or self.yo, "markai.actualizar", args)
        if no:
            return no
        return self.brazo.hacer(llamador or self.yo, "markai.actualizar", args, ficha)

    def test_todo_bien_lo_lanza_de_fondo(self):
        self.publicada("1.2")
        r = self.poner("1.2")
        self.assertTrue(r["ok"], r)
        self.assertIn("Empiezo a poner la actualización de Markai 1.2", r["texto"])
        (unidad, argv), = self.sis.lanzadas
        self.assertEqual(unidad, "markai-actualizar-canal")
        self.assertEqual(argv[:2], ["/usr/sbin/markai-actualizar", "--del-canal"])
        self.assertEqual(argv[3], "1.2")
        self.assertTrue(pathlib.Path(argv[2]).read_bytes().startswith(b"#!/bin/bash"), "lo bajado se queda para él")
        self.assertEqual(self.sis.guardado["canal"]["version"], "1.2")

    def test_sin_si_ni_con_la_pantalla_bloqueada(self):
        self.publicada("1.2")
        r = self.brazo.hacer(self.yo, "markai.actualizar", json.dumps({"version": "1.2"}), "ficha-falsa")
        self.assertEqual(r["motivo"], "sin_ficha")
        bloqueada = Llamador(uid=1000, es_nucleo=True, autorizado=True, sesion_activa=True, bloqueada=True)
        self.assertEqual(self.poner("1.2", bloqueada)["motivo"], "bloqueada")
        self.assertEqual((self.sis.lanzadas, self.sis.bajadas), ([], []))
        for malo in ({"version": "1.2; rm -rf /"}, {"version": "1"}, {"version": "1.2", "url": "https://x"}, {}):
            with self.assertRaises(reglas.ArgumentosMalos):
                reglas.leer_args("markai.actualizar", json.dumps(malo))

    def test_canal_apagado(self):
        self.sis.archivos[canal.CONF] = APAGADO
        r = self.poner("1.2")
        self.assertEqual(r["motivo"], "sin_canal")
        self.assertEqual(self.sis.bajadas, [])

    def test_conexion_de_pago_y_sin_internet(self):
        self.publicada("1.2")
        self.sis.metered = "u 1"
        r = self.poner("1.2")
        self.assertEqual(r["motivo"], "medida")
        self.assertIn("cobra por datos", r["texto"])
        self.sis.metered, self.sis.conectividad = "u 4", "u 1"
        self.assertEqual(self.poner("1.2")["motivo"], "sin_red")
        self.assertEqual((self.sis.bajadas, self.sis.lanzadas), ([], []))

    def test_firma_mala(self):
        self.publicada("1.2")
        self.b.firmar_manifiesto(self.b.sobre()[0], privada=self.b.otra_privada)
        r = self.poner("1.2")
        self.assertEqual(r["motivo"], "firma")
        self.assertIn("firma de Markai Studio", r["texto"])
        self.assertEqual(self.sis.lanzadas, [])

    def test_sh_con_firma_mala_aunque_el_manifiesto_sea_bueno(self):
        """El .sh lo firmó otra llave pero el manifiesto (bueno) trae su sha256: markai-actualizar --comprobar lo para."""
        sh = self.b.sh("1.2", privada=self.b.otra_privada)
        r = self.b.publicar(sh)
        self.assertNotEqual(r.returncode, 0, "publicar.sh ya no lo deja salir")
        self.b.manifiesto_a_mano(sha256=hashlib.sha256(sh.read_bytes()).hexdigest(), tamano=sh.stat().st_size)
        r = self.poner("1.2")
        self.assertEqual(r["motivo"], "firma")
        self.assertEqual(self.sis.lanzadas, [])

    def test_hash_malo(self):
        sh = self.publicada("1.2")
        sh.write_bytes(sh.read_bytes().replace(b"echo hola", b"echo malo"))
        r = self.poner("1.2")
        self.assertEqual(r["motivo"], "hash")
        self.assertEqual(self.sis.lanzadas, [])
        self.assertEqual(list(self.sis.estado.iterdir()), [], "nada bajado se queda")

    def test_version_vieja(self):
        self.publicada("1.2")
        self.sis.archivos[canal.INSTALADA] = "1.2 abc"
        self.assertEqual(self.poner("1.2")["motivo"], "vieja")
        self.sis.archivos[canal.INSTALADA] = "1.4 abc"
        self.assertEqual(self.poner("1.2")["motivo"], "vieja", "nunca hacia atrás")
        self.assertEqual(self.sis.lanzadas, [])

    def test_el_sh_dice_otra_version(self):
        """El .sh firmado de verdad pero de otra versión (la que escribiría en /etc/markai/actualizacion)."""
        sh = self.b.sh("1.1", nombre="markai-1.2.sh")
        self.b.manifiesto_a_mano(sha256=hashlib.sha256(sh.read_bytes()).hexdigest(), tamano=sh.stat().st_size)
        self.assertEqual(self.poner("1.2")["motivo"], "firma")
        self.assertEqual(self.sis.lanzadas, [])

    def test_manifiesto_repetido_viejo(self):
        self.publicada("1.3")
        self.sis.archivos[canal.INSTALADA] = "1.3 abc"
        self.assertEqual(self.poner("1.3")["motivo"], "vieja")
        visto = self.sis.guardado["canal"]["fecha"]   # el brazo apunta la fecha del último bueno que vio
        self.sis.archivos[canal.INSTALADA] = "1.1 abc"   # (p. ej. tras --deshacer)
        self.b.manifiesto_a_mano(version="1.2", fecha=visto - 3600)
        self.assertEqual(self.poner("1.2")["motivo"], "repetido")
        self.assertEqual(self.sis.lanzadas, [])

    def test_caducado_no_se_pone(self):
        ahora = int(time.time())
        sh = self.b.sh("1.2")
        self.b.manifiesto_a_mano(fecha=ahora - 31 * 86400, caduca=ahora - 86400,
                                 sha256=hashlib.sha256(sh.read_bytes()).hexdigest(), tamano=sh.stat().st_size)
        r = self.poner("1.2")
        self.assertEqual(r["motivo"], "caducado")
        self.assertIn("No he podido comprobar si hay novedades de Markai", r["texto"])
        self.assertEqual(self.sis.lanzadas, [])
        self.assertEqual(self.sis.bajadas, [f"{self.b.base}/ultima.json"], "ni se baja el .sh")

    def test_si_cambio_la_version_no_pone_otra(self):
        self.publicada("1.3")
        r = self.poner("1.2")   # la persona vio la 1.2
        self.assertEqual(r["motivo"], "cambio")
        self.assertEqual(self.sis.lanzadas, [])

    def test_url_que_no_es_https(self):
        self.b.manifiesto_a_mano(archivo="http://127.0.0.1/markai-1.2.sh")
        self.assertEqual(self.poner("1.2")["motivo"], "firma")
        self.assertEqual(self.sis.bajadas, [f"{self.b.base}/ultima.json"], "un solo archivo")

    def test_descarga_a_medias(self):
        sh = self.publicada("1.2")
        datos = sh.read_bytes()

        def corta(h):
            h.send_response(200)
            h.send_header("Connection", "close")
            h.end_headers()
            h.wfile.write(datos[:100])
            h.close_connection = True
        self.b.especial[f"/markai/{sh.name}"] = corta
        r = self.poner("1.2")
        self.assertEqual(r["motivo"], "a_medias")
        self.assertEqual(self.sis.lanzadas, [])

    def test_sin_internet(self):
        self.publicada("1.2")
        self.sis.archivos[canal.CONF] = "URL_BASE=https://127.0.0.1:9/markai"
        r = self.poner("1.2")
        self.assertEqual(r["motivo"], "red")
        self.assertIn("¿Hay internet?", r["texto"])

    def test_ya_poniendose(self):
        self.sis.activas.add("markai-actualizar-canal")
        r = self.poner("1.2")
        self.assertTrue(r["ok"])
        self.assertEqual(self.sis.bajadas, [])


# ───────────────────────── markai-actualizar --del-canal ─────────────────────────
class DelCanal(unittest.TestCase):
    """Pone la actualización por el camino de siempre y, si falla a medias, la deshace (--deshacer)."""

    def correr(self, modo):
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-delcanal-"))
        self.addCleanup(shutil.rmtree, d, True)
        texto = (ACT / "markai-actualizar").read_text()
        funciones = "".join(re.search(rf"^{n}\(\) \{{\n.*?^\}}\n", texto, re.S | re.M).group(0)
                            for n in ("estado_canal", "del_canal"))
        falso = d / "falso.sh"   # hace de markai-actualizar: apunta cómo lo llamaron y contesta según el caso
        falso.write_text(f'echo "$*" >> {d}/llamadas\n'
                         'if [[ ${2:-} == --deshacer ]]; then echo "» Listo: volvió la versión anterior"; exit 0; fi\n'
                         f'case {modo} in\n'
                         '  bien) printf "\\n» 3/3 · Las carpetas\\n\\n» Listo: Markai quedó actualizado (1.2).\\n";;\n'
                         '  final) printf "\\n» 2/3 · Guardando\\n\\n» 3/3 · Las carpetas\\n"; exit 1;;\n'
                         '  volvio) echo "Algo salió mal al poner la versión nueva: dejé la de antes, como estaba."; exit 1;;\n'
                         '  antes) echo "No pude descargar los programas. ¿Hay internet?"; exit 1;;\n'
                         'esac\n')
        guion = (f'set -euo pipefail\nCANAL={d}/run\nORDEN=(bash {falso})\n{funciones}'
                 f'touch {d}/act.sh\ndel_canal {d}/act.sh 1.2\n')
        r = subprocess.run(["bash", "-c", guion], capture_output=True, text=True)
        llamadas = (d / "llamadas").read_text().splitlines() if (d / "llamadas").exists() else []
        estado = json.loads((d / "run" / "estado.json").read_text())
        self.assertEqual(oct((d / "run" / "estado.json").stat().st_mode & 0o777), "0o644", "la sesión lo lee")
        return r.returncode, estado, llamadas, d

    def test_bien(self):
        codigo, estado, llamadas, d = self.correr("bien")
        self.assertEqual((codigo, estado["estado"], estado["version"]), (0, "hecho", "1.2"))
        self.assertEqual(llamadas, [f"{d}/act.sh"])

    def test_falla_a_medias_y_se_deshace(self):
        codigo, estado, llamadas, d = self.correr("final")
        self.assertEqual((codigo, estado["estado"]), (1, "deshecho"))
        self.assertEqual(llamadas, [f"{d}/act.sh", f"{d}/act.sh --deshacer"])

    def test_la_plantilla_ya_volvio_sola(self):
        codigo, estado, llamadas, _ = self.correr("volvio")
        self.assertEqual((codigo, estado["estado"], len(llamadas)), (1, "deshecho", 1), "sin deshacer dos veces")

    def test_falla_antes_de_tocar_nada(self):
        codigo, estado, llamadas, _ = self.correr("antes")
        self.assertEqual((codigo, estado["estado"], len(llamadas)), (1, "fallo", 1))

    def test_solo_root_y_los_textos_que_mira(self):
        texto = (ACT / "markai-actualizar").read_text()
        self.assertIn('[[ $EUID == 0 && $# == 3 && -f $2 ]]', texto)
        self.assertLess(texto.index("--del-canal ]]"), texto.index('[[ $EUID == 0 ]] || { echo "Escríbelo con sudo'))
        plantilla = (ACT / "plantilla.sh").read_text()
        # del_canal reconoce los pasos por lo que dice plantilla.sh: si cambian allí, esta prueba avisa
        self.assertIn('dice "3/3 · ', plantilla)
        self.assertIn('dice "Listo: Markai quedó actualizado', plantilla)
        self.assertIn("dejé la de antes, como estaba", plantilla)


# ───────────────────────── publicar.sh (en el Mac) ─────────────────────────
class Publicar(ConBanco):
    def test_hace_el_manifiesto_y_lo_comprueba(self):
        sh = self.b.sh("1.2")
        r = self.b.publicar(sh, notas="la barra se cierra con Esc", minima="1.0")
        self.assertEqual(r.returncode, 0, r.stderr)
        m = canal.leer(self.b.sobre()[0])
        self.assertEqual(m["sha256"], hashlib.sha256(sh.read_bytes()).hexdigest())
        self.assertEqual((m["version"], m["minima"], m["tamano"]), ("1.2", "1.0", sh.stat().st_size))
        self.assertTrue(m["archivo"].startswith("https://"))
        self.assertLessEqual(abs(m["fecha"] - time.time()), 60)
        self.assertEqual(m["caduca"] - m["fecha"], 30 * 86400)
        comprobar = [sys.executable, "-I", str(RAIZ / "v3/brazo/canal.py"), "comprobar", str(self.b.web / "ultima.json")]
        self.assertEqual(subprocess.run(comprobar + [str(self.b.publica)]).returncode, 0)
        self.assertNotEqual(subprocess.run(comprobar + [str(self.b.otra_publica)], capture_output=True).returncode, 0)
        self.assertFalse((self.b.web / "ultima.json.firma").exists(), "ya no hay firma aparte")
        self.assertRegex(r.stdout, r"primero markai-1\.2\.sh a .* y después ultima\.json")

    def test_dias_de_caducidad(self):
        sh = self.b.sh("1.2")
        self.assertEqual(self.b.publicar(sh, dias=7).returncode, 0)
        m = canal.leer(self.b.sobre()[0])
        self.assertEqual(m["caduca"] - m["fecha"], 7 * 86400)
        for malo in (0, 91, "x", -1):
            with self.subTest(dias=malo):
                (self.b.web / "ultima.json").unlink()
                self.assertNotEqual(self.b.publicar(sh, dias=malo).returncode, 0)
                self.assertFalse((self.b.web / "ultima.json").exists())
                self.b.publicar(sh)   # vuelve a dejar uno bueno para el siguiente

    def test_no_publica_lo_que_un_equipo_no_aceptaria(self):
        for nombre, sh, notas, k in (
                ("versión sin puntos", self.b.sh("2411"), "x", {}),
                ("notas vacías", self.b.sh("1.2"), "", {}),
                ("mínima rara", self.b.sh("1.2"), "x", {"minima": "uno"}),
                ("sin la llave", self.b.sh("1.2"), "x", {"privada": self.b.d / "no-existe"}),
                ("otra llave", self.b.sh("1.2"), "x", {"privada": self.b.otra_privada})):
            with self.subTest(nombre):
                r = self.b.publicar(sh, notas=notas, **k)
                self.assertNotEqual(r.returncode, 0)
                self.assertFalse((self.b.web / "ultima.json").exists(), nombre)

    def test_no_lee_la_llave(self):
        """Solo firmar.sh toca la llave (lo mismo que firma los .sh); publicar.sh no la nombra."""
        texto = (ACT / "publicar.sh").read_text()
        self.assertNotIn("pkeyutl -sign", texto)
        self.assertNotIn("MARKAI_FIRMA_LLAVE", texto)
        self.assertIn('bash "$A/firmar.sh"', texto)
        self.assertIn('bash "$R/sistema/actualizacion/firmar.sh"', (ACT / "hacer-actualizacion.sh").read_text())
        self.assertNotIn("pkeyutl -sign", (ACT / "hacer-actualizacion.sh").read_text())


# ───────────────────────── la llave de reserva (JC 26/11) ─────────────────────────
class LlaveDeReserva(ConBanco):
    """El manifiesto (y el .sh) valen si los firma la llave principal o la de reserva; otra, no. Sin reserva.pem, solo
    la principal. Llaves de usar y tirar."""

    def setUp(self):
        super().setUp()
        self.res_privada, self.res_publica = self.b.llaves("reserva")
        self.las_dos = [str(self.b.publica), str(self.res_publica)]

    def buscar(self, llaves):
        return canal.buscar(self.b.base, tempfile.mkdtemp(dir=self.b.d), self.b.bajar, correr, llaves,
                            canal.instalada("1.1 abc"), 0)

    def test_por_defecto_las_dos_del_sistema(self):
        self.assertEqual(canal.LLAVES, ("/usr/share/markai/firma/actualizaciones.pem",
                                        "/usr/share/markai/firma/reserva.pem"))
        self.assertIn("canal.LLAVES", (RAIZ / "v3/brazo/verbos.py").read_text())
        self.assertIn("llave=canal.LLAVES", (RAIZ / "v3/sistema/novedades").read_text())
        self.assertEqual(canal.llaves_de(["a.pem", str(self.b.d / "no-existe.pem")]), ["a.pem"],
                         "la principal siempre; la de reserva, solo si está")

    def test_el_manifiesto_con_las_dos(self):
        sin_reserva = [str(self.b.publica), str(self.b.d / "no-existe.pem")]
        for nombre, privada, con_las_dos, solo_principal in (
                ("firma con la principal", self.b.privada, True, True),
                ("firma con la de reserva", self.res_privada, True, False),
                ("firma con otra", self.b.otra_privada, False, False)):
            with self.subTest(nombre):
                self.b.manifiesto_a_mano(privada=privada)
                for llaves, vale in ((self.las_dos, con_las_dos), (sin_reserva, solo_principal)):
                    if vale:
                        self.assertEqual(self.buscar(llaves)["version"], "1.2")
                    else:
                        with self.assertRaises(canal.Rechazo) as e:
                            self.buscar(llaves)
                        self.assertEqual(e.exception.motivo, "firma")
                comprobar = [sys.executable, "-I", str(RAIZ / "v3/brazo/canal.py"), "comprobar",
                             str(self.b.web / "ultima.json")]
                self.assertEqual(subprocess.run(comprobar + self.las_dos, capture_output=True).returncode == 0,
                                 con_las_dos, "canal.py comprobar con las dos")
                self.assertEqual(subprocess.run(comprobar + sin_reserva, capture_output=True).returncode == 0,
                                 solo_principal, "sin reserva.pem, solo la principal")

    def test_publicar_firmando_con_la_de_reserva(self):
        """MARKAI_FIRMA_LLAVE=/Volumes/markai-reserva/reserva.key delante de publicar.sh (la llave de prueba aquí)."""
        sh = self.b.sh("1.2", privada=self.res_privada)
        r = self.b.publicar(sh, privada=self.res_privada, reserva=self.res_publica)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertEqual(self.buscar(self.las_dos)["version"], "1.2")
        (self.b.web / "ultima.json").unlink()
        r = self.b.publicar(sh, privada=self.res_privada)   # el Mac sin firma-reserva.pem: no sale
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((self.b.web / "ultima.json").exists())

    def test_el_brazo_acepta_la_de_reserva(self):
        from unittest import mock
        sis = SistemaDePrueba(self.b, f"URL_BASE={self.b.base}\n")
        d = pathlib.Path(tempfile.mkdtemp(dir=self.b.d))
        brazo = Brazo(sis, Auditoria(str(d / "auditoria.log")))
        yo = Llamador(uid=1000, es_nucleo=True, autorizado=True, sesion_activa=True, bloqueada=False)

        def poner():
            args = json.dumps({"version": "1.2"})
            ficha, no = brazo.permiso(yo, "markai.actualizar", args)
            return no or brazo.hacer(yo, "markai.actualizar", args, ficha)
        sh = self.b.sh("1.2", privada=self.res_privada)
        self.assertEqual(self.b.publicar(sh, privada=self.res_privada, reserva=self.res_publica).returncode, 0)
        # el equipo sin la de reserva: no lo pone
        self.assertEqual(poner()["motivo"], "firma")
        self.assertEqual(sis.lanzadas, [])
        # con la de reserva en el equipo (el manifiesto y el .sh firmados con ella): lo lanza
        sis.reserva = self.res_publica
        with mock.patch.object(canal, "LLAVES", (canal.LLAVE, str(self.res_publica))):
            r = poner()
        self.assertTrue(r["ok"], r)
        self.assertEqual(sis.lanzadas[0][1][:2], ["/usr/sbin/markai-actualizar", "--del-canal"])


# ───────────────────────── todo en su sitio ─────────────────────────
class EnSuSitio(unittest.TestCase):
    def test_la_actualizacion_y_la_iso_lo_llevan(self):
        hacer = (ACT / "hacer-actualizacion.sh").read_text()
        plantilla = (ACT / "plantilla.sh").read_text()
        montar = (RAIZ / "sistema" / "montar-sistema.sh").read_text()
        for texto in (hacer, montar):
            self.assertIn("canal", re.search(r"\{fichas,reglas,verbos,sistema[^}]*\}", texto).group(0))
            self.assertIn("novedades", texto)
        self.assertIn("actualizaciones.conf", hacer)
        self.assertIn('"$C"/brazo/{fichas,reglas,verbos,sistema,canal,formas_root,fuentes_oficiales}.py', plantilla)
        self.assertIn("alarma,actualizaciones,copias,novedades,rutina}", plantilla)
        for u in ("markai-novedades.timer", "markai-novedades.path"):
            self.assertIn(u, re.search(r'^\s*NUEVAS_UNIDADES="([^"]+)"', plantilla, re.M).group(1))
            self.assertIn(f"usr/lib/systemd/user/{u}", plantilla)
            self.assertIn(u, re.search(r'^UNIDADES="([^"]+)"', montar, re.M).group(1))
        # la URL: solo se pone la que trae la actualización si no había o seguía la de fábrica
        self.assertIn("grep -qxF 'URL_BASE=[por decidir]'", plantilla)
        self.assertIn("[[ -f /etc/markai/actualizaciones.conf ]]", montar)

    def test_el_temporizador(self):
        t = (RAIZ / "v3/sistema/markai-novedades.timer").read_text()
        self.assertIn("Persistent=true", t)
        self.assertIn("OnCalendar=daily", t)
        # JC 11/12: la 1.1 no le salió sola en dos días (un solo intento, de 20 min a 2 h 20 tras entrar)
        self.assertIn("OnStartupSec=3min", t)
        self.assertIn("OnUnitActiveSec=1h", t)
        self.assertNotIn("RandomizedDelaySec=2h", t)
        nucleo = (RAIZ / "v3/nucleo/nucleo.py").read_text()
        self.assertIn('if (herramienta, accion) == ("paquetes", "actualizar"):', nucleo)
        self.assertIn('"/usr/lib/markai/v3/sistema/novedades", "--ya"', nucleo.replace('programa, "--ya"', '"/usr/lib/markai/v3/sistema/novedades", "--ya"'))
        self.assertIn("ExecStart=/usr/bin/python3 -I /usr/lib/markai/v3/sistema/novedades",
                      (RAIZ / "v3/sistema/markai-novedades.service").read_text())
        self.assertIn("PathChanged=/run/markai-actualizar/estado.json",
                      (RAIZ / "v3/sistema/markai-novedades.path").read_text())

    def test_el_nucleo_lo_pregunta_y_el_brazo_lo_hace(self):
        nucleo = (RAIZ / "v3/nucleo/nucleo.py").read_text()
        self.assertIn('msg.get("pregunta") in ("copia", "markai", "reiniciar")', nucleo)
        self.assertIn('"markai.actualizar": "markai.actualizar"', (RAIZ / "v3/nucleo/brazo.py").read_text())
        self.assertEqual(reglas.VERBOS["markai.actualizar"][:2], (True, True), "con ficha: solo tras el «sí»")
        self.assertEqual(canal.VERSION.pattern,
                         re.search(r'VERSION_MARKAI = re.compile\(r"([^"]+)"\)', nucleo).group(1))


if __name__ == "__main__":
    unittest.main()
