# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de las piezas de sistema de v3 que no necesitan el instalador entero (sin red, sin llavero de verdad).

  - eleccion-instalador.py: lista cerrada de lo que acepta, la llave solo en su archivo 0600 y nunca en la elección,
    el proveedor «otro» solo con https, OpenRouter no existe.
  - llavero: pasa las llaves al llavero (un secret-tool falso), borra el archivo solo si todas quedaron; si falla, lo deja.
  - ia: hilos = núcleos físicos − 1, mínimo 1.
Correr: python3 -m unittest v3/sistema/prueba_instalador.py
"""
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

AQUI = pathlib.Path(__file__).resolve().parent
RAIZ = AQUI.parent.parent


def cargar(nombre, ruta):
    cargador = importlib.machinery.SourceFileLoader(nombre, str(ruta))
    spec = importlib.util.spec_from_loader(nombre, cargador)
    modulo = importlib.util.module_from_spec(spec)
    cargador.exec_module(modulo)
    return modulo


class Receptor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = pathlib.Path(self.tmp.name)
        os.environ["MARKAI_ELECCION"] = str(d / "eleccion.json")
        os.environ["MARKAI_LLAVES"] = str(d / "llaves.json")
        self.e = cargar("eleccion", RAIZ / "sistema/debian/calamares/eleccion-instalador.py")

    def tearDown(self):
        self.tmp.cleanup()

    def test_lista_cerrada(self):
        self.assertEqual(self.e.limpiar("uso", ["casa", "malo"]), ["casa"])
        self.assertIsNone(self.e.limpiar("otra", 1))
        self.assertEqual(self.e.limpiar("correo", "lucia@ejemplo.com"), "lucia@ejemplo.com")
        self.assertIsNone(self.e.limpiar("correo", "no es un correo"))
        self.assertIsNone(self.e.abrir_pagina("https://cualquier.cosa"))
        self.assertNotIn("openrouter", self.e.PAGINAS)
        self.assertIsNone(self.e.guardar_ia({"modo": "gratis", "proveedor": "openrouter", "llave": "x" * 30}))
        self.assertIsNone(self.e.conectar_wifi({"red": "", "clave": "x"}))

    def test_llave_aparte_y_privada(self):
        with mock.patch.object(self.e, "comprobar_llave", return_value=(True, [])):
            respuesta, eleccion = self.e.guardar_ia({"modo": "gratis", "proveedor": "groq", "llave": "gsk_" + "a" * 40})
        self.assertEqual(respuesta, {"valida": True})
        self.assertNotIn("gsk_", json.dumps(eleccion))
        self.assertEqual(json.loads(self.e.LLAVES.read_text()), {"groq": "gsk_" + "a" * 40})
        self.assertEqual(stat.S_IMODE(self.e.LLAVES.stat().st_mode), 0o600)
        # «Más tarde» olvida la llave
        self.e.guardar_ia({"modo": "luego"})
        self.assertFalse(self.e.LLAVES.exists())

    def test_llave_rechazada_no_se_guarda(self):
        with mock.patch.object(self.e, "comprobar_llave", return_value=(False, [])):
            respuesta, eleccion = self.e.guardar_ia({"modo": "gratis", "proveedor": "gemini", "llave": "A" * 39})
        self.assertEqual(respuesta, {"valida": False})
        self.assertIsNone(eleccion)
        self.assertFalse(self.e.LLAVES.exists())

    def test_propia_con_tope_y_modelo(self):
        hay = ["claude-sonnet-5-5", "claude-haiku-5-5"]
        with mock.patch.object(self.e, "comprobar_llave", return_value=(True, hay)):
            _, eleccion = self.e.guardar_ia({"modo": "propia", "proveedor": "claude", "llave": "sk-ant-" + "b" * 40,
                                             "tope_mes": "7,5"})
        self.assertEqual(eleccion["tope_mes"], 7.5)
        self.assertEqual(eleccion["modelos"], ["claude-haiku-5-5"])
        self.assertEqual(json.loads(self.e.LLAVES.read_text()), {"propia": "sk-ant-" + "b" * 40})

    def test_red_ya_conectada(self):
        """Asus, 07/11: conectado en la sesión en vivo, el paso «Internet» no puede volver a pedir la clave aunque
        NetworkManager diga «limited» (su comprobación de internet falló)."""
        salidas = {("nmcli", "-t", "-f", "CONNECTIVITY", "general"): "limited\n",
                   ("nmcli", "-t", "-f", "NAME,UUID,TYPE", "connection", "show", "--active"): "Casa:u-1:802-11-wireless\n",
                   ("nmcli", "-t", "-f", "TYPE,STATE", "device"): "wifi:connected\nloopback:connected (externally)\n"}
        with mock.patch.object(self.e, "orden", lambda *a, **k: (0, salidas.get(a, ""))):
            r = self.e.estado_red()
        self.assertTrue(r["conectado"])
        self.assertEqual(r["nombre"], "Casa")

    def test_clave_de_la_cartera_al_sistema(self):
        """Asus, 08/11: el perfil activo lo creó Plasma con la clave en la cartera: tras instalar, el equipo arrancó sin
        wifi. Se pide la clave como la persona de la sesión en vivo y se guarda en el sistema; si no sale, se pide."""
        llamadas = []
        def orden(*a, **k):
            llamadas.append(a)
            campo = a[a.index("-g") + 1] if "-g" in a else ""
            if campo.endswith("key-mgmt"):
                return 0, "wpa-psk\n"
            if campo.endswith("psk-flags"):
                return 0, "1 (agent-owned)\n"
            if campo.endswith(".psk"):
                return 0, ("la-clave-buena\n" if a[0] == "runuser" else "")
            return 0, ""
        with mock.patch.object(self.e, "orden", orden), \
                mock.patch.object(self.e.pathlib.Path, "iterdir", lambda _: iter([pathlib.Path("/run/user/1000")])), \
                mock.patch.object(self.e.pwd, "getpwuid", lambda uid: mock.Mock(pw_name="markai")):
            self.assertTrue(self.e.clave_en_el_sistema("u-1"))
            self.assertIn(("nmcli", "connection", "modify", "uuid", "u-1", "wifi-sec.psk", "la-clave-buena",
                           "wifi-sec.psk-flags", "0"), llamadas)
            self.assertEqual(llamadas[-2][:4], ("runuser", "-u", "markai", "--"))
            llamadas.clear()
            sin = lambda *a, **k: (0, "") if a[0] == "runuser" else orden(*a, **k)
            with mock.patch.object(self.e, "orden", sin):
                self.assertFalse(self.e.clave_en_el_sistema("u-1"))  # la página la pide una vez

    def test_clave_a_un_perfil_que_ya_existe(self):
        """El perfil lo creó el wifi de Plasma con la clave en la cartera de la persona: se le pone la clave al
        perfil (guardada en el sistema) en vez de «connect», que fallaba con la clave buena."""
        llamadas = []
        def orden(*a, **k):
            llamadas.append(a)
            if a[:5] == ("nmcli", "-t", "-f", "NAME,TYPE", "connection"):
                return 0, "Casa:802-11-wireless\nCable:802-3-ethernet\n"
            return 0, ""
        with mock.patch.object(self.e, "orden", orden):
            self.assertEqual(self.e.conectar_wifi({"red": "Casa", "clave": "buena-clave"}), {"ok": True})
        self.assertIn(("nmcli", "connection", "modify", "Casa", "wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk",
                       "buena-clave", "wifi-sec.psk-flags", "0"), llamadas)
        self.assertFalse([a for a in llamadas if "connect" in a and "device" in a])

    def test_otro_solo_https(self):
        r, _ = self.e.guardar_ia({"modo": "propia", "proveedor": "otro", "url": "http://malo/v1", "llave": "c" * 30})
        self.assertFalse(r["valida"])
        with mock.patch.object(self.e, "comprobar_llave", return_value=(None, [])):
            r, eleccion = self.e.guardar_ia({"modo": "propia", "proveedor": "otro", "url": "https://ia.ejemplo/v1",
                                             "llave": "c" * 30})
        self.assertTrue(r.get("sin_modelos"))  # sin red no se puede dejar lista: se hace después
        self.assertIsNone(eleccion)


class Llavero(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = pathlib.Path(self.tmp.name)
        self.archivo = d / "markai" / "llaves-pendientes.json"
        self.archivo.parent.mkdir()
        self.archivo.write_text(json.dumps({"llaves": [{"proveedor": "groq", "llave": "gsk_falsa123"}]}))
        self.guardado = d / "guardado.txt"
        self.falso = d / "secret-tool"
        # secret-tool falso: store guarda lo que llega por la entrada; lookup lo devuelve
        self.falso.write_text(f"""#!/bin/sh
[ -n "$FALLAR" ] && exit 1
case "$1" in store) cat > "{self.guardado}" ;; lookup) cat "{self.guardado}" ;; esac
""")
        self.falso.chmod(0o755)
        self.entorno = {**os.environ, "XDG_CONFIG_HOME": str(d), "MARKAI_SECRET_TOOL": str(self.falso),
                        "XDG_DATA_HOME": str(d / "datos")}
        self.marca = d / "datos" / "markai" / "llaves-en-llavero.json"

    def tearDown(self):
        self.tmp.cleanup()

    def correr(self, **extra):
        return subprocess.run([sys.executable, str(AQUI / "llavero")], env={**self.entorno, **extra},
                              capture_output=True, text=True)

    def test_guarda_y_borra(self):
        r = self.correr()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.guardado.read_text(), "gsk_falsa123")
        self.assertFalse(self.archivo.exists())
        self.assertNotIn("gsk_falsa123", r.stderr + r.stdout)  # la llave nunca al registro
        # revisión 22/11 (M3): se apunta qué hay en el llavero (sin la llave), para avisar si otro día no se abre
        self.assertEqual(json.loads(self.marca.read_text()), {"proveedores": ["groq"]})
        self.assertEqual(self.marca.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("gsk_falsa123", self.marca.read_text())

    def test_si_falla_se_queda(self):
        r = self.correr(FALLAR="1")
        self.assertEqual(r.returncode, 1)
        self.assertTrue(self.archivo.exists())
        self.assertFalse(self.marca.exists())

    def test_si_no_se_lee_igual_no_se_borra(self):
        """M3: el archivo solo se borra si la llave se lee de vuelta del llavero igual que se guardó."""
        self.falso.write_text("#!/bin/sh\ncase \"$1\" in store) cat > /dev/null ;; lookup) echo otra ;; esac\n")
        r = self.correr()
        self.assertEqual(r.returncode, 1)
        self.assertTrue(self.archivo.exists())
        self.assertFalse(self.marca.exists())

    def test_pasa_al_llavero_las_que_quedaron_en_claro(self):
        """Auditoría 22/11: las llaves guardadas en un archivo con el llavero cerrado pasan a él y el archivo se va."""
        propias = pathlib.Path(self.tmp.name) / "datos" / "markai" / "llaves.json"
        propias.parent.mkdir(parents=True)
        propias.write_text(json.dumps({"llaves": [{"proveedor": "gemini", "llave": "AIza_falsa456"}]}))
        self.archivo.unlink()
        r = self.correr(XDG_DATA_HOME=str(propias.parents[1]))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.guardado.read_text(), "AIza_falsa456")
        self.assertFalse(propias.exists())
        self.assertEqual(json.loads(self.marca.read_text()), {"proveedores": ["gemini"]})
        self.assertNotIn("AIza_falsa456", r.stderr + r.stdout)
        unidad = (AQUI / "markai-llavero.service").read_text()
        self.assertIn("ConditionPathExists=|%h/.local/share/markai/llaves.json", unidad)


class PasoMarkai(unittest.TestCase):
    """El paso «markai» de Calamares, con un libcalamares falso y un disco de destino falso."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.raiz = pathlib.Path(self.tmp.name)
        falso = type(sys)("libcalamares")
        falso.utils = type(sys)("utils")
        falso.utils.debug = lambda *a: None
        falso.utils.target_env_call = lambda orden: 0
        sys.modules["libcalamares"] = falso
        self.m = cargar("paso_markai", RAIZ / "sistema/debian/calamares/modulos/markai/main.py")
        self.m.en_destino = lambda *orden: True

    def tearDown(self):
        self.tmp.cleanup()
        sys.modules.pop("libcalamares", None)

    def _casas(self):
        for base in ("etc/skel", "home/ana"):
            for n in ("Escritorio", "Descargas", "Plantillas", "Público", "Documentos", "Música", "Imágenes", "Vídeos",
                      ".config"):
                (self.raiz / base / n).mkdir(parents=True)
        (self.raiz / "etc/xdg").mkdir()
        (self.raiz / "etc/xdg/user-dirs.defaults").write_text("DOWNLOAD=Descargas\n")
        (self.raiz / "home/ana/Documentos/carta.txt").write_text("hola")

    def test_carpetas_en_ingles(self):
        """JC 15/12 (una ISO, dos idiomas): con el sistema en inglés, Downloads, Documents…; nada con algo dentro."""
        self._casas()
        self.m.carpetas_en_ingles(self.raiz, "ana", {"LANG": "en_US.UTF-8"})
        casa = self.raiz / "home/ana"
        self.assertTrue((casa / "Downloads").is_dir() and not (casa / "Descargas").exists())
        self.assertEqual((casa / "Documentos/carta.txt").read_text(), "hola")   # tenía algo: se queda igual
        dirs = (casa / ".config/user-dirs.dirs").read_text()
        self.assertIn('XDG_DOWNLOAD_DIR="$HOME/Downloads"', dirs)
        self.assertIn('XDG_DOCUMENTS_DIR="$HOME/Documentos"', dirs)
        self.assertTrue((self.raiz / "etc/skel/Documents").is_dir())
        self.assertIn("DOWNLOAD=Downloads", (self.raiz / "etc/xdg/user-dirs.defaults").read_text())

    def test_carpetas_en_italiano(self):
        self._casas()
        self.m.carpetas_en_ingles(self.raiz, "ana", {"LANG": "it_IT.UTF-8"})
        casa = self.raiz / "home/ana"
        self.assertTrue((casa / "Scaricati").is_dir() and (casa / "Immagini").is_dir())
        self.assertIn('XDG_DOWNLOAD_DIR="$HOME/Scaricati"', (casa / ".config/user-dirs.dirs").read_text())
        self.assertEqual((casa / ".config/user-dirs.locale").read_text(), "it_IT\n")

    def test_carpetas_en_espanol_no_cambian(self):
        self._casas()
        self.m.carpetas_en_ingles(self.raiz, "ana", {"LANG": "es_CO.UTF-8"})
        self.assertTrue((self.raiz / "home/ana/Descargas").is_dir())
        self.assertFalse((self.raiz / "home/ana/.config/user-dirs.dirs").exists())
        self.assertEqual((self.raiz / "etc/xdg/user-dirs.defaults").read_text(), "DOWNLOAD=Descargas\n")

    def test_formatos_siguen_al_idioma(self):
        """JC 22/11 (Asus con teclado italiano): Calamares puso los formatos de Italia con el sistema en español."""
        (self.raiz / "etc/default").mkdir(parents=True)
        (self.raiz / "etc/default/locale").write_text('LANG=es_CO.UTF-8\nLC_TIME="it_IT.UTF-8"\nLC_NUMERIC=it_IT.UTF-8\n'
                                                      'LC_PAPER=C.UTF-8\n\nLC_MONETARY=es_CO.UTF-8\n')
        self.m.formatos_del_idioma(self.raiz)
        self.assertEqual((self.raiz / "etc/default/locale").read_text(),
                         "LANG=es_CO.UTF-8\nLC_TIME=es_CO.UTF-8\nLC_NUMERIC=es_CO.UTF-8\nLC_PAPER=C.UTF-8\n\n"
                         "LC_MONETARY=es_CO.UTF-8\n")
        (self.raiz / "etc/default/locale").write_text("LANG=it_IT.UTF-8\nLC_TIME=it_IT.UTF-8\n")
        self.m.formatos_del_idioma(self.raiz)   # el sistema en italiano: no se toca
        self.assertEqual((self.raiz / "etc/default/locale").read_text(), "LANG=it_IT.UTF-8\nLC_TIME=it_IT.UTF-8\n")
        # y se llama en el paso, después de poner el español del país
        texto = (RAIZ / "sistema/debian/calamares/modulos/markai/main.py").read_text()
        self.assertLess(texto.index("    espanol_del_pais(raiz,"), texto.index("    formatos_del_idioma(raiz)"))

    def test_entrada_sin_invitado(self):
        # Lo que escribe live-config (0085-sddm) en la sesión en vivo, por si llegara al disco
        (self.raiz / "etc/sddm.conf.d").mkdir(parents=True)
        (self.raiz / "etc/sddm.conf").write_text("[Autologin]\nUser=invitado\nSession=plasma.desktop\n")
        (self.raiz / "etc/sddm.conf.d/markai.conf").write_text("[Theme]\nCurrent=markai\n")
        (self.raiz / "var/lib/sddm").mkdir(parents=True)
        (self.raiz / "var/lib/sddm/state.conf").write_text("[Last]\nUser=invitado\n")
        self.m.limpiar_entrada(self.raiz, "lucia")
        self.assertNotIn("invitado", (self.raiz / "etc/sddm.conf").read_text())
        self.assertIn("Session=plasma.desktop", (self.raiz / "etc/sddm.conf").read_text())
        self.assertEqual((self.raiz / "etc/sddm.conf.d/markai.conf").read_text(), "[Theme]\nCurrent=markai\n")
        estado = (self.raiz / "var/lib/sddm/state.conf").read_text()
        self.assertIn("User=lucia", estado)
        self.assertNotIn("invitado", estado)
        self.assertTrue((self.raiz / "etc/markai/instalado").exists())

    def test_entrada_siempre_con_contrasena(self):
        """JC 19/11: al reiniciar entraba sin pedir la contraseña (la casilla del instalador o kcm escriben la entrada
        automática). El equipo instalado siempre la pide; el tema y la sesión se quedan."""
        (self.raiz / "etc/sddm.conf.d").mkdir(parents=True)
        (self.raiz / "etc/sddm.conf").write_text("[Autologin]\nUser=lucia\nSession=plasma\nRelogin=false\n\n"
                                                 "[General]\nNumlock=on\n")
        (self.raiz / "etc/sddm.conf.d/kde_settings.conf").write_text("[Autologin]\nRelogin=false\nSession=plasma\n"
                                                                     "User=lucia\n\n[Theme]\nCurrent=markai\n")
        (self.raiz / "etc/sddm.conf.d/markai.conf").write_text("[Theme]\nCurrent=markai\nUser=lucia\n")
        (self.raiz / "etc/group").write_text("sudo:x:27:lucia\nautologin:x:120:lucia\nnopasswdlogin:x:121:ana,lucia\n")
        llamadas = []
        self.m.en_destino = lambda *orden: llamadas.append(orden) or True
        self.m.limpiar_entrada(self.raiz, "lucia")
        for nombre in ("etc/sddm.conf", "etc/sddm.conf.d/kde_settings.conf"):
            texto = (self.raiz / nombre).read_text()
            self.assertNotIn("User=", texto, nombre)
            self.assertNotIn("Relogin", texto, nombre)
            self.assertIn("Session=plasma", texto, nombre)
        self.assertIn("Numlock=on", (self.raiz / "etc/sddm.conf").read_text())
        self.assertIn("Current=markai", (self.raiz / "etc/sddm.conf.d/kde_settings.conf").read_text())
        self.assertIn("User=lucia", (self.raiz / "etc/sddm.conf.d/markai.conf").read_text(),
                      "fuera de [Autologin] no se toca")
        self.assertIn(("gpasswd", "-d", "lucia", "autologin"), llamadas)
        self.assertIn(("gpasswd", "-d", "lucia", "nopasswdlogin"), llamadas)
        self.assertNotIn(("gpasswd", "-d", "lucia", "sudo"), llamadas)

    def test_el_instalador_no_propone_entrar_sin_contrasena(self):
        texto = (RAIZ / "sistema/debian/marca-sistema.sh").read_text()
        self.assertIn('c["doAutologin"] = False', texto)
        self.assertIn("doAutologin: false", (RAIZ / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text())

    def test_persona_con_llave(self):
        # La lista de serie viene del puente del sistema instalado: aquí, el del repositorio
        destino = self.raiz / "usr/lib/markai/v3/nucleo"
        destino.mkdir(parents=True)
        for vecino in ("puente.py", "capacidades.py", "gasto.py"):  # el puente importa a sus vecinos
            (destino / vecino).write_text((RAIZ / "v3/nucleo" / vecino).read_text())
        llaves = pathlib.Path(self.tmp.name) / "llaves.json"
        llaves.write_text(json.dumps({"gemini": "AIza" + "x" * 35}))
        original = self.m.leer_json
        self.m.leer_json = lambda ruta: original(llaves) if "llaves" in str(ruta) else original(ruta)
        eleccion = {"ia": {"modo": "gratis", "proveedor": "gemini"}, "correo": "lucia@ejemplo.com"}
        with mock.patch("pathlib.Path.unlink"):
            self.m.preparar_persona(self.raiz, "lucia", "Lucía", eleccion)
        config = self.raiz / "home/lucia/.config/markai"
        cuenta = json.loads((config / "cuenta.json").read_text())
        self.assertEqual(cuenta, {"nombre": "Lucía", "correo": "lucia@ejemplo.com"})
        lista = json.loads((config / "proveedores.json").read_text())
        self.assertEqual(lista[0]["nombre"], "gemini")
        self.assertTrue(lista[-1].get("local"))
        self.assertNotIn("AIza", (config / "proveedores.json").read_text() + (config / "cuenta.json").read_text())
        pendiente = config / "llaves-pendientes.json"
        self.assertEqual(stat.S_IMODE(pendiente.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(config.stat().st_mode), 0o700)
        self.assertEqual(json.loads(pendiente.read_text())["llaves"][0]["proveedor"], "gemini")


class Saludo(unittest.TestCase):
    """El saludo habla por el núcleo: espera a la voz, pide un «anuncio» y solo se marca hecho si el núcleo lo atiende."""

    def correr(self, atiende):
        import socket
        import threading
        tmp = tempfile.TemporaryDirectory()
        d = pathlib.Path(tmp.name)
        ruta = str(d / "nucleo.sock")
        servidor = socket.socket(socket.AF_UNIX)
        servidor.bind(ruta)
        servidor.listen(1)
        recibido = []

        def nucleo_falso():
            c, _ = servidor.accept()
            f = c.makefile("rwb")
            recibido.append(json.loads(f.readline()))  # hola
            f.write(b'{"tipo": "listo", "partes": {"voz": true}}\n'); f.flush()
            recibido.append(json.loads(f.readline()))  # anuncio
            if atiende:
                f.write(b'{"tipo": "estado", "estado": "hablo"}\n'); f.flush()
            c.close()
        hilo = threading.Thread(target=nucleo_falso, daemon=True)
        hilo.start()
        (d / "config/markai").mkdir(parents=True)
        (d / "config/markai/cuenta.json").write_text('{"nombre": "Lucía"}')
        r = subprocess.run([sys.executable, str(AQUI / "saludo")], capture_output=True, text=True, timeout=40,
                           env={**os.environ, "MARKAI_SOCKET": ruta, "XDG_CONFIG_HOME": str(d / "config"),
                                "XDG_STATE_HOME": str(d / "estado")})
        hecho = (d / "estado/markai/saludado").exists()
        servidor.close()
        tmp.cleanup()
        return r, recibido, hecho

    def test_saluda_y_marca(self):
        r, recibido, hecho = self.correr(atiende=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(recibido[1]["tipo"], "anuncio")
        self.assertIn("Lucía", recibido[1]["texto"])
        self.assertTrue(hecho)

    def test_sin_anuncio_no_marca(self):
        r, _, hecho = self.correr(atiende=False)
        self.assertEqual(r.returncode, 0)
        self.assertFalse(hecho)  # se intentará en la próxima entrada


class Hilos(unittest.TestCase):
    def test_nucleos_menos_uno(self):
        texto = (AQUI / "ia").read_text().split("\nsys.path.insert", 1)[0]  # sin importar equipo (no está aquí)
        espacio = {}
        exec(texto + "\n" + (AQUI / "ia").read_text().split("def nucleos_fisicos", 1)[1].split("\ndef servir", 1)[0]
             .replace("():", "def nucleos_fisicos():", 1), espacio)
        with mock.patch.dict(espacio, {"nucleos_fisicos": lambda: 2}):
            self.assertEqual(espacio["hilos"](), 2)  # con 2, los dos: con uno la IA no terminaba (Asus, 06/11)
        with mock.patch.dict(espacio, {"nucleos_fisicos": lambda: 1}):
            self.assertEqual(espacio["hilos"](), 1)
        with mock.patch.dict(espacio, {"nucleos_fisicos": lambda: 8}):
            self.assertEqual(espacio["hilos"](), 7)


class LoQueInstala(unittest.TestCase):
    """Revisión 20/11: montar-sistema.sh no copiaba palabra.py ni sus modelos, y el oído (que la importa) no arrancaba:
    sin dictado. Lo que el oído importa de su carpeta y los modelos que nombran esas piezas tienen que instalarse."""

    @staticmethod
    def instalados():
        """Los archivos de v3/sistema que copia montar-sistema.sh (con las llaves {a,b} desplegadas)."""
        import re
        texto = (RAIZ / "sistema/montar-sistema.sh").read_text()
        hay = set()
        for m in re.finditer(r'v3/sistema/([\w./-]*)(\{[^}]*\})?([\w./-]*)', texto.replace('"', "")):
            antes, llaves, despues = m.group(1), m.group(2), m.group(3)
            for medio in (llaves[1:-1].split(",") if llaves else [""]):
                hay.add(antes + medio + despues)
        return hay

    def test_lo_que_importa_el_oido(self):
        import ast
        hay = self.instalados()
        self.assertIn("oido", hay)
        piezas = {"oido"}
        pendientes = ["oido"]
        while pendientes:   # el oído y lo que importan sus piezas, si está en esta carpeta
            ruta = AQUI / pendientes.pop()
            for nodo in ast.walk(ast.parse(ruta.read_text())):
                nombres = [a.name for a in nodo.names] if isinstance(nodo, ast.Import) else \
                    [nodo.module] if isinstance(nodo, ast.ImportFrom) and nodo.module else []
                for n in nombres:
                    if (AQUI / f"{n}.py").exists() and f"{n}.py" not in piezas:
                        piezas.add(f"{n}.py")
                        pendientes.append(f"{n}.py")
        self.assertIn("palabra.py", piezas)
        self.assertIn("vad.py", piezas)
        for pieza in piezas:
            self.assertIn(pieza, hay, f"el oído importa {pieza} y montar-sistema.sh no lo instala")

    def test_los_modelos_que_usan(self):
        import re
        hay = self.instalados()
        for pieza in ("palabra.py", "vad.py"):
            for modelo in set(re.findall(r'"([\w.-]+\.(?:onnx|npz))"', (AQUI / pieza).read_text())):
                self.assertTrue(f"modelos/{modelo}" in hay, f"{pieza} usa modelos/{modelo} y no se instala")
                self.assertTrue((AQUI / "modelos" / modelo).is_file(), modelo)
        # con su licencia al lado
        for licencia in ("LICENCIA-openwakeword.txt", "LICENCIA-silero-vad.txt",
                         "LICENCIA-canary.txt", "LICENCIA-sherpa-onnx.txt"):   # el dictado sin internet (25/11)
            self.assertIn(f"modelos/{licencia}", hay)


class Licencias(unittest.TestCase):
    """Beta pública (25/11): código GPL-3.0-or-later, arte CC BY-SA 4.0, créditos y marca, dentro de la ISO."""
    DOCS = ("LICENSE", "LICENSE-ARTE", "CREDITOS.md", "MARCA.md")

    def test_gpl3_oficial(self):
        import hashlib
        # la huella de https://www.gnu.org/licenses/gpl-3.0.txt (la misma que /usr/share/common-licenses/GPL-3)
        self.assertEqual(hashlib.sha256((RAIZ / "LICENSE").read_bytes()).hexdigest(),
                         "3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986")

    def test_la_iso_los_lleva(self):
        iso = (RAIZ / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text()
        for doc in self.DOCS:
            self.assertTrue((RAIZ / doc).is_file(), doc)
        self.assertIn("for f in LICENSE LICENSE-ARTE CREDITOS.md MARCA.md; do", iso)
        self.assertIn("config/includes.chroot/usr/share/doc/markai/$f", iso)
        self.assertIn('cmp -s "$C/usr/share/doc/markai/$f"', iso)   # y la comprobación final lo mira
        self.assertIn("/usr/share/doc/markai/paquetes.txt", iso)    # la versión de cada paquete, para sus fuentes

    def test_creditos_con_oferta_de_fuentes(self):
        creditos = (RAIZ / "CREDITOS.md").read_text()
        for algo in ("Qwen3.5-2B", "llama.cpp", "openWakeWord", "Silero", "u2netp", "OFL", "Calamares",
                     "basado en Ubuntu", "Código fuente", "apt-get source"):
            self.assertIn(algo, creditos)

    def test_metadatos_sin_licencia_privativa(self):
        """Sin «License», KDE enseña «Proprietary»: todos los metadatos propios la dicen, y es la nuestra."""
        buenas = {"GPL-3.0-or-later", "CC-BY-SA-4.0"}
        hay = [p for p in (RAIZ / "sistema").rglob("metadata.json")] + \
              [p for p in (RAIZ / "sistema").rglob("metadata.desktop")]
        self.assertGreaterEqual(len(hay), 6)
        for p in hay:
            if p.suffix == ".json":
                licencia = json.loads(p.read_text())["KPlugin"].get("License")
            else:
                licencia = next((l.split("=", 1)[1] for l in p.read_text().splitlines() if l.startswith("License=")), None)
            self.assertIn(licencia, buenas, p)
        self.assertIn('"License": "CC-BY-SA-4.0"', (RAIZ / "sistema/debian/tema/crear-tema.sh").read_text())  # fondos


class EfiReserva(unittest.TestCase):
    """Beta 26/11: con Secure Boot, el sistema instalado decía «Access Denied» por la ruta de reserva de UEFI, porque
    Calamares dejaba GRUB (firmado solo por Canonical) como EFI/BOOT/BOOTX64.EFI. Tiene que ser shim (firmado por
    Microsoft), con GRUB y mmx64.efi al lado. Doble arranque (28/11): nunca la EFI/BOOT de otro sistema."""
    SCRIPT = RAIZ / "sistema/debian/calamares/efi-reserva.sh"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = pathlib.Path(self.tmp.name)
        self.raiz = self.base / "raiz"
        self.esp = self.raiz / "boot/efi/EFI"
        self.guarda = self.base / "guarda"

    def tearDown(self):
        self.tmp.cleanup()

    def poner(self, ruta, contenido):
        f = self.esp / ruta
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(contenido)

    def lanzar(self, *args, env=None):
        entorno = {**os.environ, "EFI_RESERVA_GUARDA": str(self.guarda),
                   "EFI_RESERVA_SYS": str(self.base / "sin-efi"), **(env or {})}
        r = subprocess.run(["sh", str(self.SCRIPT), *args], capture_output=True, text=True, timeout=30, env=entorno)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def correr(self, *extra, antes=True, entre=None, env=None):
        """Como en el instalador: «antes» (antes de grub-install), lo que haga grub-install (entre) y el paso de después."""
        salida = self.lanzar("antes", str(self.raiz), env=env) if antes else ""
        if entre:
            entre()
        return salida + self.lanzar(str(self.raiz), *(extra or ("markai",)), env=env)

    def foto(self, carpeta):
        return {p.name: p.read_bytes() for p in (self.esp / carpeta).iterdir()}

    def markai(self, carpeta="markai"):
        """Lo que deja grub-install de Ubuntu en la carpeta de Markai."""
        for n, c in (("shimx64.efi", b"SHIM-MARKAI"), ("grubx64.efi", b"GRUB-MARKAI"), ("mmx64.efi", b"MOK-MARKAI"),
                     ("grub.cfg", b"CFG-MARKAI"), ("BOOTX64.CSV", b"CSV")):
            self.poner(f"{carpeta}/{n}", c)

    def grub_install_de_ubuntu(self, carpeta="BOOT"):
        """Lo que hace grub-install de Ubuntu sin --no-extra-removable: su shim y fbx64.efi en la ruta de reserva."""
        def hacer():
            self.markai()
            self.poner(f"{carpeta}/BOOTX64.EFI", b"SHIM-MARKAI")
            self.poner(f"{carpeta}/fbx64.efi", b"FB-MARKAI")
            self.poner(f"{carpeta}/mmx64.efi", b"MOK-MARKAI")
        return hacer

    def es_nuestra(self, carpeta="BOOT"):
        marca = (self.esp / carpeta / "markai.txt").read_text()
        huella = hashlib.sha256((self.esp / carpeta / "BOOTX64.EFI").read_bytes()).hexdigest()
        return f"BOOTX64.EFI {huella}\n" == marca

    def test_shim_en_la_ruta_de_reserva(self):
        self.markai()
        self.poner("Microsoft/Boot/bootmgfw.efi", b"WIN")
        self.correr()
        boot = self.esp / "BOOT"
        self.assertEqual((boot / "BOOTX64.EFI").read_bytes(), b"SHIM-MARKAI")
        self.assertEqual((boot / "grubx64.efi").read_bytes(), b"GRUB-MARKAI")
        self.assertEqual((boot / "mmx64.efi").read_bytes(), b"MOK-MARKAI")
        self.assertEqual((boot / "grub.cfg").read_bytes(), b"CFG-MARKAI")
        self.assertTrue(self.es_nuestra())   # la marca guarda la huella de lo que se puso
        self.assertEqual((self.esp / "markai/shimx64.efi").read_bytes(), b"SHIM-MARKAI")   # lo de la placa, intacto
        self.assertEqual((self.esp / "Microsoft/Boot/bootmgfw.efi").read_bytes(), b"WIN")
        self.assertEqual(sorted(p.name for p in boot.iterdir()),
                         ["BOOTX64.EFI", "grub.cfg", "grubx64.efi", "markai.txt", "mmx64.efi"])   # sin restos «.nuevo»
        self.correr()   # dos veces da lo mismo (la segunda, «nuestra»)
        self.assertEqual((boot / "BOOTX64.EFI").read_bytes(), b"SHIM-MARKAI")
        self.assertTrue(self.es_nuestra())

    def test_sin_shim_deja_grub(self):
        self.poner("markai/grubx64.efi", b"GRUB")
        self.correr()
        self.assertEqual((self.esp / "BOOT/BOOTX64.EFI").read_bytes(), b"GRUB")
        self.assertTrue(self.es_nuestra())

    def test_sin_efi_no_hace_nada(self):
        self.assertIn("BIOS", self.correr())
        self.assertFalse((self.raiz / "boot").exists())
        self.assertFalse((self.guarda / "estado").exists())

    def test_particion_efi_recien_formateada(self):
        """La ESP nueva (de «Borrar el disco» o creada en «Manual») está montada pero vacía en el «antes»: es libre,
        y lo que grub-install copie después a EFI/BOOT no la vuelve ajena."""
        (self.raiz / "boot/efi").mkdir(parents=True)
        montada = {"EFI_RESERVA_MONTADA": str(self.raiz / "boot/efi")}
        salida = self.correr(entre=self.grub_install_de_ubuntu(), env=montada)
        self.assertIn("EFI/BOOT libre", salida)
        self.assertEqual((self.esp / "BOOT/BOOTX64.EFI").read_bytes(), b"SHIM-MARKAI")
        self.assertEqual((self.esp / "BOOT/grubx64.efi").read_bytes(), b"GRUB-MARKAI")   # shim arranca GRUB, no fb
        self.assertTrue(self.es_nuestra())

    def test_estado_viejo_de_otra_instalacion(self):
        """Dos instalaciones en la misma sesión en vivo: lo apuntado de la primera (un disco con Windows) no vale para
        la segunda (un disco nuevo): el «antes» empieza de cero y nunca copia el bootx64 de Windows."""
        self.poner("Boot/bootx64.efi", b"WIN-BOOTMGR")
        self.lanzar("antes", str(self.raiz))   # primera instalación: ajena, guardada
        otra = self.base / "otra"
        (otra / "boot/efi").mkdir(parents=True)
        self.raiz, self.esp = otra, otra / "boot/efi/EFI"
        salida = self.correr(entre=self.grub_install_de_ubuntu(), env={"EFI_RESERVA_MONTADA": str(otra / "boot/efi")})
        self.assertIn("libre", salida)
        self.assertNotIn(b"WIN-BOOTMGR", b"".join(self.foto("BOOT").values()))
        self.assertEqual((self.esp / "BOOT/BOOTX64.EFI").read_bytes(), b"SHIM-MARKAI")

    def test_sin_el_antes_de_bios_no_queda_estado(self):
        """Primero un disco sin EFI (BIOS): el «antes» no apunta nada viejo que valga después."""
        self.guarda.mkdir()
        (self.guarda / "estado").write_text("ajena\n")   # de una instalación anterior
        self.lanzar("antes", str(self.raiz))
        self.assertFalse(self.guarda.exists())

    def test_no_pisa_la_de_otro_linux(self):
        """Probador 28/11 (Windows y otro Linux): EFI/BOOT ya arrancaba Debian. Queda tal cual, también si grub-install
        de Ubuntu le copió su shim y fbx64.efi encima."""
        for n, c in (("BOOTX64.EFI", b"SHIM-DEBIAN"), ("grubx64.efi", b"GRUB-DEBIAN"), ("mmx64.efi", b"MOK-DEBIAN")):
            self.poner(f"BOOT/{n}", c)
        self.poner("debian/shimx64.efi", b"SHIM-DEBIAN")
        self.poner("Microsoft/Boot/bootmgfw.efi", b"WIN")
        antes = self.foto("BOOT")
        salida = self.correr(entre=self.grub_install_de_ubuntu())
        self.assertIn("es de otro sistema", salida)
        self.assertEqual(self.foto("BOOT"), antes)   # mismos archivos, mismo contenido; sin fbx64.efi ni markai.txt
        self.assertEqual((self.esp / "Microsoft/Boot/bootmgfw.efi").read_bytes(), b"WIN")

    def test_no_pisa_la_de_windows(self):
        self.poner("Boot/bootx64.efi", b"WIN-BOOTMGR")
        self.poner("Microsoft/Boot/bootmgfw.efi", b"WIN")
        self.correr(entre=self.grub_install_de_ubuntu("Boot"))
        self.assertEqual(self.foto("Boot"), {"bootx64.efi": b"WIN-BOOTMGR"})

    def test_ajena_se_devuelve_aunque_no_haya_grub_de_markai(self):
        """Si grub-install tocó EFI/BOOT pero no dejó su carpeta, EFI/BOOT vuelve igual a como estaba."""
        self.poner("BOOT/BOOTX64.EFI", b"SHIM-DEBIAN")
        def solo_boot():
            self.poner("BOOT/BOOTX64.EFI", b"SHIM-MARKAI")
            self.poner("BOOT/fbx64.efi", b"FB")
        self.correr(entre=solo_boot)
        self.assertEqual(self.foto("BOOT"), {"BOOTX64.EFI": b"SHIM-DEBIAN"})

    def test_otro_ubuntu_con_el_mismo_shim_es_ajena(self):
        """Otro derivado de Ubuntu 26.04: su BOOTX64.EFI es el mismo archivo que el de Markai, pero sin nuestra marca
        no es nuestra."""
        self.poner("BOOT/BOOTX64.EFI", b"SHIM-MARKAI")
        self.poner("BOOT/grubx64.efi", b"GRUB-UBUNTU")
        self.markai()
        antes = self.foto("BOOT")
        self.correr()
        self.assertEqual(self.foto("BOOT"), antes)

    def test_marca_vieja_con_archivo_cambiado_es_ajena(self):
        """Markai la puso, pero luego Windows (u otro) reescribió BOOTX64.EFI: la huella ya no coincide."""
        self.markai()
        self.correr()
        self.poner("BOOT/BOOTX64.EFI", b"WIN-BOOTMGR")
        antes = self.foto("BOOT")
        self.correr()
        self.assertEqual(self.foto("BOOT"), antes)

    def test_reinstalar_sobre_markai(self):
        """La que ya puso Markai (con su huella) se renueva, grub.cfg incluido (el UUID de la instalación nueva)."""
        self.markai()
        self.correr()
        self.poner("markai/shimx64.efi", b"SHIM-NUEVO")
        self.poner("markai/grub.cfg", b"CFG-NUEVO")
        self.correr()
        self.assertEqual((self.esp / "BOOT/BOOTX64.EFI").read_bytes(), b"SHIM-NUEVO")
        self.assertEqual((self.esp / "BOOT/grub.cfg").read_bytes(), b"CFG-NUEVO")
        self.assertTrue(self.es_nuestra())

    def test_sin_el_antes_no_pisa(self):
        self.poner("BOOT/BOOTX64.EFI", b"SHIM-DEBIAN")
        self.markai()
        self.correr(antes=False)
        self.assertEqual(self.foto("BOOT"), {"BOOTX64.EFI": b"SHIM-DEBIAN"})

    def test_sin_grub_de_markai_no_adopta_otra_carpeta(self):
        """Sin EFI/markai/grubx64.efi no se toma la carpeta de otro sistema (EFI/debian…) como si fuera la nuestra."""
        self.poner("debian/shimx64.efi", b"SHIM-DEBIAN")
        self.poner("debian/grubx64.efi", b"GRUB-DEBIAN")
        registro, env = self.placa("BootOrder: 0003,0002\n"
                                   "Boot0002* debian\tHD(1,GPT,abcd-1234)/File(\\EFI\\debian\\shimx64.efi)\n")
        salida = self.correr(env=env)
        self.assertIn("no encontré GRUB", salida)
        self.assertFalse((self.esp / "BOOT").exists())
        self.assertFalse(registro.exists())   # ni se toca el orden de la placa

    def test_usa_la_carpeta_de_markai_aunque_otra_sea_mas_reciente(self):
        self.markai()
        self.poner("ubuntu/shimx64.efi", b"SHIM-OTRO")
        self.poner("ubuntu/grubx64.efi", b"GRUB-OTRO")
        self.correr()
        self.assertEqual((self.esp / "BOOT/BOOTX64.EFI").read_bytes(), b"SHIM-MARKAI")
        self.assertEqual((self.esp / "BOOT/grubx64.efi").read_bytes(), b"GRUB-MARKAI")

    def placa(self, lista, esp=None, partuuid="abcd-1234"):
        """efibootmgr, findmnt y lsblk de mentira. Solo responden a lo que se les pregunta de verdad (findmnt por la
        partición EFI de la instalación, lsblk por su dispositivo); lo que se le pide a la placa queda en un registro."""
        bin_ = self.base / "bin"
        bin_.mkdir(exist_ok=True)
        registro = self.base / "efibootmgr.log"
        (self.base / "lista").write_text(lista)
        (self.base / "nueva").write_text("Boot0009* Markai OS\tHD(1,GPT,abcd-1234)/File(\\EFI\\markai\\shimx64.efi)\n")
        esp = esp or str(self.raiz / "boot/efi")
        guiones = {
            "efibootmgr": f'#!/bin/sh\n[ $# -gt 0 ] && printf "%s\\n" "$*" >> {registro}\n'
                          f'[ $# -eq 0 ] && cat {self.base}/lista\n'
                          f'case "$*" in *-c*) cat {self.base}/nueva >> {self.base}/lista;; esac\nexit 0\n',
            "findmnt": f'#!/bin/sh\n[ "$*" = "-no SOURCE {esp}" ] && echo /dev/vda1 && exit 0\nexit 1\n',
            "lsblk": f'#!/bin/sh\ncase "$*" in\n  "-no PARTUUID /dev/vda1") echo {partuuid};;\n'
                     '  "-no PKNAME /dev/vda1") echo vda;;\n  "-no PARTN /dev/vda1") echo 1;;\n  *) exit 1;;\nesac\n',
        }
        for n, g in guiones.items():
            (bin_ / n).write_text(g)
            (bin_ / n).chmod(0o755)
        (self.base / "sin-efi").mkdir(exist_ok=True)   # ahora sí, una «placa» UEFI
        return registro, {"PATH": f"{bin_}:{os.environ['PATH']}"}

    def test_markai_primero_en_la_placa(self):
        """Con Windows delante en el orden de arranque, «Markai OS» pasa a la primera; el resto, igual."""
        self.markai()
        registro, env = self.placa(
            "BootCurrent: 0001\nBootOrder: 0003,0002,0004,0000\n"
            "Boot0002* debian\tHD(1,GPT,abcd-1234,0x800,0x32000)/File(\\EFI\\debian\\shimx64.efi)\n"
            "Boot0003* Windows Boot Manager\tHD(1,GPT,abcd-1234,0x800,0x32000)/File(\\EFI\\Microsoft\\Boot\\bootmgfw.efi)\n"
            "Boot0004* Markai OS\tHD(1,GPT,ABCD-1234,0x800,0x32000)/File(\\EFI\\MARKAI\\SHIMX64.EFI)\n")
        salida = self.correr(env=env)
        self.assertEqual(registro.read_text(), "-q -o 0004,0003,0002,0000\n")
        self.assertIn("primero", salida)

    def test_crea_la_entrada_si_falta(self):
        self.markai()
        registro, env = self.placa("BootCurrent: 0001\nBootOrder: 0003,0000\n"
                                   "Boot0003* Windows Boot Manager\tHD(1,GPT,abcd-1234)/File(\\EFI\\Microsoft\\Boot\\bootmgfw.efi)\n")
        self.correr(env=env)
        self.assertEqual(registro.read_text(), "-q -c -d /dev/vda -p 1 -L Markai OS -l \\EFI\\markai\\shimx64.efi\n"
                                               "-q -o 0009,0003,0000\n")

    def test_entrada_de_otra_instalacion_no_cuenta(self):
        """Una «Markai OS» vieja de otra partición EFI (u otra carpeta: Markai_OS de la beta) no es la de esta."""
        self.markai()
        registro, env = self.placa("BootOrder: 0005,0006\n"
                                   "Boot0005* Markai OS\tHD(1,GPT,ffff-0000)/File(\\EFI\\markai\\shimx64.efi)\n"
                                   "Boot0006* Markai OS\tHD(1,GPT,abcd-1234)/File(\\EFI\\Markai_OS\\shimx64.efi)\n")
        self.correr(env=env)
        self.assertTrue(registro.read_text().startswith("-q -c -d /dev/vda -p 1 "))

    def test_el_instalador_lo_usa(self):
        marca = (RAIZ / "sistema/debian/marca-sistema.sh").read_text()
        self.assertIn("installEFIFallback: false", marca)                  # la copia de GRUB de Calamares, apagada
        self.assertIn('calamares/efi-reserva.sh" /usr/lib/markai/efi-reserva', marca)
        self.assertIn('dontChroot: true', marca)
        self.assertIn('"/usr/lib/markai/efi-reserva ${ROOT} markai"', marca)
        self.assertIn('"/usr/lib/markai/efi-reserva antes ${ROOT}"', marca)   # antes de grub-install
        # la carpeta EFI de la instalación es la de las actualizaciones (grub-install: GRUB_DISTRIBUTOR en minúsculas)
        self.assertIn("printf 'efiBootloaderId: \"markai\"\\n' >> \"$B\"", marca)
        tema = (RAIZ / "sistema/debian/tema/crear-tema.sh").read_text()
        distribuidor = re.search(r'(?m)^GRUB_DISTRIBUTOR="([^"]*)"$', tema).group(1)
        self.assertEqual(distribuidor.split(" ")[0].lower(), "markai")
        iso = (RAIZ / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text()
        self.assertIn("grep -qx 'installEFIFallback: false'", iso)          # y la fábrica lo comprueba
        self.assertIn("grep -qx 'efiBootloaderId: \"markai\"'", iso)
        self.assertIn("shellprocess@efireserva", iso)
        self.assertIn("shellprocess@efiantes", iso)

    def test_pasos_del_instalador(self):
        """El trozo de Python de marca-sistema.sh que ordena los pasos: efi-reserva tras «bootloader», una sola vez."""
        marca = (RAIZ / "sistema/debian/marca-sistema.sh").read_text()
        codigo = marca.split("python3 - /etc/calamares/settings.conf <<'PASOS'\n", 1)[1].split("\nPASOS\n", 1)[0]
        conf = self.base / "settings.conf"
        conf.write_text("sequence:\n- show:\n  - welcome\n  - partition\n  - summary\n- exec:\n  - partition\n  - mount\n"
                        "  - grubcfg\n  - bootloader\n  - packages\n  - sources-final\n  - umount\n- show:\n  - finished\n")
        guion = self.base / "pasos.py"
        guion.write_text(codigo)
        for _ in range(2):
            subprocess.run([sys.executable, str(guion), str(conf)], check=True, timeout=30)
        t = conf.read_text()
        self.assertEqual(t.count("  - shellprocess@efireserva"), 1)
        self.assertIn("  - shellprocess@efiantes\n  - bootloader\n  - shellprocess@efireserva\n  - packages", t)
        self.assertIn("  - partition\n  - markai-esp\n  - mount\n", t)   # la partición EFI de «Manual», antes de montar
        self.assertEqual(t.count("  - markai-esp"), 1)
        self.assertEqual(t.count("  - shellprocess@efiantes"), 1)
        self.assertEqual(t.count("- id: efireserva\n  module: shellprocess\n  config: shellprocess@efireserva.conf"), 1)
        self.assertEqual(t.count("- id: efiantes\n  module: shellprocess\n  config: shellprocess@efiantes.conf"), 1)
        # y el orden que exige la comprobación de la fábrica
        iso = (RAIZ / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text()
        orden = iso.split("<<'ORDEN'", 1)[1].split("\nORDEN\n", 1)[0].split("\n", 1)[1]
        comprobar = self.base / "orden.py"
        comprobar.write_text(orden)
        subprocess.run([sys.executable, str(comprobar), str(conf)], check=True, timeout=30)


class DobleArranque(unittest.TestCase):
    """Probador 28/11: Windows y otro Linux en el disco; en «Manual» el instalador «no encontraba la partición del
    GRUB» y Markai no salía en el menú. El paso markai-esp usa la partición EFI que ya hay; os-prober, encendido."""

    def setUp(self):
        self.gs = {}
        falso = type(sys)("libcalamares")
        falso.utils = type(sys)("utils")
        falso.utils.debug = lambda *a: None
        gs = self.gs
        falso.globalstorage = type("GS", (), {"value": lambda _s, k: gs.get(k),
                                              "insert": lambda _s, k, v: gs.__setitem__(k, v)})()
        sys.modules["libcalamares"] = falso
        self.m = cargar("paso_markai_esp", RAIZ / "sistema/debian/calamares/modulos/markai-esp/main.py")
        self.discos = cargar("discos_instalador", RAIZ / "sistema/debian/calamares/discos-instalador.py")

    def tearDown(self):
        sys.modules.pop("libcalamares", None)

    ESP = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
    LINUX = "0fc63daf-8483-4772-8e79-3d69d8477de4"

    def parte(self, ruta, disco, tipo=None, fs="ext4", **mas):
        return {"path": ruta, "pkname": disco, "type": "part", "parttype": tipo or self.LINUX, "fstype": fs, **mas}

    def disco_(self, ruta, rm=False, tran="sata"):
        return {"path": ruta, "pkname": None, "type": "disk", "rm": rm, "tran": tran}

    def lista_pc(self):
        """vda: Debian y su ESP (vda15) y Markai (vda3); sda: otro disco interno con ESP; sdb: memoria USB."""
        return [self.disco_("/dev/vda", tran=None),
                self.parte("/dev/vda1", "/dev/vda"),
                self.parte("/dev/vda15", "/dev/vda", self.ESP.upper(), "vfat", uuid="C6DB-F484", partuuid="0b4c"),
                self.parte("/dev/vda3", "/dev/vda"),
                self.disco_("/dev/sda"),
                self.parte("/dev/sda1", "/dev/sda", self.ESP, "vfat", uuid="AAAA-BBBB"),
                self.disco_("/dev/sdb", rm=True, tran="usb"),
                self.parte("/dev/sdb2", "/dev/sdb", "0xef", "vfat")]

    def particiones(self):
        return [{"device": "/dev/vda1", "fs": "ext4", "mountPoint": "", "claimed": False},
                {"device": "/dev/vda15", "fs": "fat16", "fsName": "fat16", "mountPoint": "", "claimed": False,
                 "uuid": "C6DB-F484"},
                {"device": "/dev/vda3", "fs": "ext4", "mountPoint": "/", "claimed": True}]

    def test_manual_sin_marcar_usa_la_que_hay(self):
        nuevas, ruta, motivo = self.m.poner_esp(self.particiones(), "/boot/efi", self.lista_pc(), "/dev/sdb2")
        self.assertEqual((ruta, motivo), ("/dev/vda15", "puesta"))   # la del disco de «/», no la de sda
        esp = next(p for p in nuevas if p["device"] == "/dev/vda15")
        self.assertEqual(esp["mountPoint"], "/boot/efi")
        self.assertFalse(esp["claimed"])        # no se formatea: es también de Windows y del otro Linux
        self.assertEqual(esp["fs"], "fat16")    # su sistema de archivos, el que tenía

    def test_si_la_persona_eligio_no_se_toca(self):
        partes = self.particiones()
        partes[1]["mountPoint"] = "/boot/efi"
        self.assertEqual(self.m.poner_esp(partes, "/boot/efi", self.lista_pc())[2], "ya")

    def test_otro_disco_interno_si_el_de_raiz_no_tiene(self):
        lista = [b for b in self.lista_pc() if not b["path"].startswith("/dev/vda1")]   # sin la ESP de vda
        lista += [self.disco_("/dev/vdb", tran=None), self.parte("/dev/vdb1", "/dev/vdb")]
        partes = [{"device": "/dev/vdb1", "fs": "ext4", "mountPoint": "/"}]
        nuevas, ruta, motivo = self.m.poner_esp(partes, "/boot/efi", lista, "/dev/sdb2")
        self.assertEqual((ruta, motivo), ("/dev/sda1", "puesta"))   # la única de otro disco interno; nunca la del USB
        self.assertEqual(nuevas[-1]["uuid"], "AAAA-BBBB")   # Calamares no la tenía: se añade con su UUID (fstab)
        self.assertEqual(nuevas[-1]["mountPoint"], "/boot/efi")

    def test_varias_en_otros_discos_para_y_pregunta(self):
        lista = self.lista_pc() + [self.disco_("/dev/vdb", tran=None), self.parte("/dev/vdb1", "/dev/vdb")]
        partes = [{"device": "/dev/vdb1", "fs": "ext4", "mountPoint": "/"}]
        self.assertEqual(self.m.poner_esp(partes, "/boot/efi", lista, "/dev/sr0")[2], "varias")
        self.gs.update({"firmwareType": "efi", "efiSystemPartition": "/boot/efi", "partitions": partes})
        with mock.patch.object(self.m, "bloques", return_value=lista), \
             mock.patch.object(self.m, "medio_en_vivo", return_value="/dev/sr0"):
            titulo, texto = self.m.run()
        self.assertIn("varias", titulo)
        self.assertIn("/boot/efi", texto)

    def test_ventoy_nunca_su_vtoyefi(self):
        """Ventoy: el medio en vivo es /dev/mapper/ventoy, hijo de la partición sdb1 (no del disco). Ni su VTOYEFI
        (sdb2) ni nada de esa memoria, aunque el disco de «/» no tenga ESP."""
        lista = [self.disco_("/dev/nvme0n1", tran="nvme"),
                 self.parte("/dev/nvme0n1p1", "/dev/nvme0n1"),
                 self.disco_("/dev/sdb", rm=False, tran="sata"),   # hay memorias que dicen ser fijas
                 self.parte("/dev/sdb1", "/dev/sdb", "0xc", "exfat", label="Ventoy"),
                 self.parte("/dev/sdb2", "/dev/sdb", "0xef", "vfat", label="VTOYEFI"),
                 {"path": "/dev/mapper/ventoy", "pkname": "/dev/sdb1", "type": "dm", "fstype": "iso9660"}]
        partes = [{"device": "/dev/nvme0n1p1", "fs": "ext4", "mountPoint": "/"}]
        self.assertEqual(self.m.disco("/dev/mapper/ventoy", lista), "/dev/sdb")
        self.assertEqual(self.m.poner_esp(partes, "/boot/efi", lista, "/dev/mapper/ventoy")[1:], (None, "falta"))
        # y aunque el medio no se reconozca, la VTOYEFI no vale
        self.assertEqual(self.m.poner_esp(partes, "/boot/efi", lista, "")[1:], (None, "falta"))

    def test_segunda_memoria_con_iso_hibrida(self):
        """Otra memoria USB con una ISO grabada con dd (su ESP de la ISO): no es del equipo."""
        lista = [self.disco_("/dev/sda", tran="sata"), self.parte("/dev/sda2", "/dev/sda"),
                 self.disco_("/dev/sdc", rm=True, tran="usb"), self.parte("/dev/sdc2", "/dev/sdc", "0xef", "vfat")]
        partes = [{"device": "/dev/sda2", "fs": "ext4", "mountPoint": "/"}]
        self.assertEqual(self.m.poner_esp(partes, "/boot/efi", lista, "/dev/sr0")[2], "falta")

    def test_instalar_en_una_memoria_usa_su_propia_esp(self):
        """Si «/» va en la memoria USB (instalar Markai en un disco externo), su ESP sí vale."""
        lista = [self.disco_("/dev/sdc", rm=True, tran="usb"), self.parte("/dev/sdc1", "/dev/sdc", self.ESP, "vfat"),
                 self.parte("/dev/sdc2", "/dev/sdc")]
        partes = [{"device": "/dev/sdc2", "fs": "ext4", "mountPoint": "/"}]
        self.assertEqual(self.m.poner_esp(partes, "/boot/efi", lista, "/dev/sr0")[1:], ("/dev/sdc1", "puesta"))

    def test_nunca_la_del_medio_en_vivo(self):
        lista = [self.disco_("/dev/sdb", tran="sata"), self.parte("/dev/sdb1", "/dev/sdb", fs="iso9660"),
                 self.parte("/dev/sdb2", "/dev/sdb", "0xef", "vfat"), self.parte("/dev/sdb3", "/dev/sdb")]
        partes = [{"device": "/dev/sdb3", "fs": "ext4", "mountPoint": "/"}]
        for medio in ("/dev/sdb1", "/dev/sdb"):
            self.assertEqual(self.m.poner_esp(partes, "/boot/efi", lista, medio)[2], "falta")

    def test_sin_ninguna_para_con_aviso(self):
        self.gs.update({"firmwareType": "efi", "efiSystemPartition": "/boot/efi",
                        "partitions": [{"device": "/dev/vda3", "fs": "ext4", "mountPoint": "/"}]})
        lista = [b for b in self.lista_pc() if b.get("parttype") != self.ESP and b.get("parttype") != self.ESP.upper()]
        with mock.patch.object(self.m, "bloques", return_value=lista), \
             mock.patch.object(self.m, "medio_en_vivo", return_value="/dev/sdb2"):
            titulo, texto = self.m.run()
        self.assertIn("Falta la partición de arranque (EFI)", titulo)
        self.assertIn("/boot/efi", texto)

    def test_marcas_de_windows_caben_en_calamares(self):
        """Amigo de JC 12/12: la partición de recuperación de Windows trae partattrs con el bit 63; devolverla tal
        cual paraba el instalador («Python int too large to convert to C long»)."""
        partes = self.particiones() + [{"device": "/dev/vda4", "fs": "ntfs", "mountPoint": "", "claimed": False,
                                        "partattrs": 0x8000000000000001, "features": {"x": 2**64 - 1}}]
        self.gs.update({"firmwareType": "efi", "efiSystemPartition": "/boot/efi", "partitions": partes})
        with mock.patch.object(self.m, "bloques", return_value=self.lista_pc()), \
             mock.patch.object(self.m, "medio_en_vivo", return_value="/dev/sdb2"):
            self.assertIsNone(self.m.run())
        win = next(p for p in self.gs["partitions"] if p["device"] == "/dev/vda4")
        self.assertEqual(win["partattrs"], "0x8000000000000001")   # Calamares solo acepta enteros de 32 bits
        self.assertEqual(win["features"]["x"], "0xffffffffffffffff")
        self.assertEqual(self.m.para_calamares([True, 0, -5, "a", 2**31 - 1, 2**31]),
                         [True, 0, -5, "a", 2**31 - 1, "0x80000000"])

    def test_run_la_deja_en_calamares(self):
        self.gs.update({"firmwareType": "efi", "efiSystemPartition": "/boot/efi", "partitions": self.particiones()})
        with mock.patch.object(self.m, "bloques", return_value=self.lista_pc()), \
             mock.patch.object(self.m, "medio_en_vivo", return_value="/dev/sdb2"):
            self.assertIsNone(self.m.run())
        self.assertEqual([p["device"] for p in self.gs["partitions"] if p.get("mountPoint") == "/boot/efi"],
                         ["/dev/vda15"])

    def test_bios_no_hace_nada(self):
        self.gs.update({"firmwareType": "bios", "partitions": self.particiones()})
        self.assertIsNone(self.m.run())
        self.assertFalse(any(p.get("mountPoint") == "/boot/efi" for p in self.gs["partitions"]))

    def test_espera_a_udev_antes_de_mirar(self):
        ordenes = []
        def falso(orden, **_):
            ordenes.append(orden[0])
            return subprocess.CompletedProcess(orden, 0, stdout='{"blockdevices": []}')
        with mock.patch.object(self.m.subprocess, "run", side_effect=falso):
            self.m.bloques()
        self.assertEqual(ordenes, ["udevadm", "lsblk"])

    def test_tus_archivos_ventoy_y_efi(self):
        """«Tus archivos»: el disco de Ventoy no sale (el medio cuelga de su partición) y su VTOYEFI no cuenta."""
        arbol = {"blockdevices": [
            {"name": "nvme0n1", "path": "/dev/nvme0n1", "type": "disk", "size": 500 * 10**9, "rm": False, "tran": "nvme",
             "children": [{"name": "nvme0n1p1", "path": "/dev/nvme0n1p1", "type": "part", "parttype": self.ESP,
                           "fstype": "vfat", "label": "SYSTEM"}]},
            {"name": "sdb", "path": "/dev/sdb", "type": "disk", "size": 64 * 10**9, "rm": True, "tran": "usb",
             "children": [{"name": "sdb1", "path": "/dev/sdb1", "type": "part", "fstype": "exfat",
                           "children": [{"name": "ventoy", "path": "/dev/mapper/ventoy", "type": "dm"}]},
                          {"name": "sdb2", "path": "/dev/sdb2", "type": "part", "parttype": "0xef", "fstype": "vfat",
                           "label": "VTOYEFI"}]},
            {"name": "sdc", "path": "/dev/sdc", "type": "disk", "size": 32 * 10**9, "rm": "1", "tran": "usb",
             "children": [{"name": "sdc1", "path": "/dev/sdc1", "type": "part", "parttype": "0xef", "fstype": "vfat",
                           "label": "VTOYEFI"}]}]}
        discos = self.discos.describir(arbol, "/dev/mapper/ventoy", mirar=lambda p: (0, None))
        self.assertEqual([(d["nombre"], d["efi"], d["extraible"]) for d in discos],
                         [("nvme0n1", "nvme0n1p1", False), ("sdc", "", True)])
        qml = (RAIZ / "sistema/debian/calamares/markai/markai-antes.qml").read_text()
        self.assertIn("return d.efi && !d.extraible", qml)   # la página no cuenta la de una memoria

    def test_se_instala_y_se_comprueba(self):
        marca = (RAIZ / "sistema/debian/marca-sistema.sh").read_text()
        self.assertIn('calamares/modulos/markai-esp/{main.py,module.desc} "$MODULOS/markai-esp/"', marca)
        self.assertIn('name: "markai-esp"', (RAIZ / "sistema/debian/calamares/modulos/markai-esp/module.desc").read_text())
        iso = (RAIZ / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text()
        self.assertIn("- markai-esp", iso)

    def test_os_prober_encendido(self):
        """El menú de Markai pone Windows y los otros Linux: os-prober en la ISO y sin apagar."""
        tema = (RAIZ / "sistema/debian/tema/crear-tema.sh").read_text()
        self.assertIn("GRUB_DISABLE_OS_PROBER=false", tema)
        self.assertNotIn("GRUB_DISABLE_OS_PROBER=true", tema)
        iso = (RAIZ / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text()
        self.assertIn("echo os-prober >> config/package-lists/arranque.list.chroot", iso)
        self.assertIn('[ -x "$C/usr/bin/os-prober" ]', iso)
        self.assertIsNone(re.search(r"(?m)^\s*GRUB_DISABLE_OS_PROBER=true", iso))   # nadie lo apaga

    def otros(self, carpetas, sb=True):
        """Corre 29_markai_otros con una partición EFI de mentira; devuelve la salida (el trozo de grub.cfg)."""
        guion = RAIZ / "sistema/debian/tema/grub/29_markai_otros"
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            for f in carpetas:
                (tmp / "esp/EFI" / f).parent.mkdir(parents=True, exist_ok=True)
                (tmp / "esp/EFI" / f).write_bytes(b"x")
            lib = tmp / "usr/share/grub"
            lib.mkdir(parents=True)
            (lib / "grub-mkconfig_lib").write_text('prepare_grub_to_access_device() { echo "search --fs-uuid --set=root C6DB-F484"; }\n')
            bin_ = tmp / "bin"
            bin_.mkdir()
            (bin_ / "grub-probe").write_text(f'#!/bin/sh\n[ "$*" = "--target=device {tmp}/esp" ] && echo /dev/vda2\n')
            (bin_ / "grub-probe").chmod(0o755)
            (tmp / "g.sh").write_text(guion.read_text().replace('datarootdir=/usr/share', f'datarootdir={tmp}/usr/share'))
            r = subprocess.run(["sh", str(tmp / "g.sh")], capture_output=True, text=True, timeout=30,
                               env={**os.environ, "MARKAI_ESP": str(tmp / "esp"), "MARKAI_EFI_ARQ": "x64",
                                    "MARKAI_SB": "1" if sb else "0", "PATH": f"{bin_}:{os.environ['PATH']}"})
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def entradas(self, salida):
        """[(nombre, archivo encadenado)] de cada menuentry, comprobando que cada bloque está bien formado."""
        bloques = re.findall(r"(?ms)^menuentry '([^'\n]*)' --class os --id 'markai-otro-([A-Za-z0-9._-]+)' \{\n"
                             r"\tsearch --fs-uuid --set=root C6DB-F484\n\tchainloader (/EFI/[A-Za-z0-9._/-]+)\n\}\n", salida)
        self.assertEqual(len(bloques), salida.count("menuentry"), salida)   # nada fuera de un bloque válido
        self.assertEqual(salida.count("{"), salida.count("}"))
        return [(n, c) for n, _, c in bloques]

    def test_otros_linux_por_su_propio_shim(self):
        """Con Secure Boot, el GRUB de Markai no arranca el núcleo de Debian («bad shim lock signature», QEMU 28/11):
        29_markai_otros añade cada otro Linux encadenando su shim; ni Markai, ni EFI/BOOT, ni Windows."""
        self.assertTrue(os.access(RAIZ / "sistema/debian/tema/grub/29_markai_otros", os.X_OK))
        self.assertIn('install -D -m 755 "$ORIGEN/grub/29_markai_otros" /etc/grub.d/29_markai_otros',
                      (RAIZ / "sistema/debian/tema/crear-tema.sh").read_text())
        salida = self.otros(["debian/shimx64.efi", "debian/grubx64.efi", "fedora/SHIMX64.EFI", "opensuse/shim.efi",
                             "markai/shimx64.efi", "Markai_OS/shimx64.efi", "BOOT/BOOTX64.EFI",
                             "Microsoft/Boot/bootmgfw.efi", "vacia/nada.txt"])
        self.assertEqual(sorted(self.entradas(salida)),
                         [("Debian", "/EFI/debian/shimx64.efi"), ("Fedora", "/EFI/fedora/SHIMX64.EFI"),
                          ("openSUSE", "/EFI/opensuse/shim.efi")])

    def test_sin_shim_solo_sin_secure_boot(self):
        """EFI/grub de Arch (sin shim): con Secure Boot no arrancaría, así que solo sale con él apagado."""
        self.assertEqual(self.entradas(self.otros(["arch/grubx64.efi"], sb=True)), [])
        self.assertEqual(self.entradas(self.otros(["arch/grubx64.efi"], sb=False)), [("Arch Linux", "/EFI/arch/grubx64.efi")])

    def test_nombres_raros_no_entran_en_el_menu(self):
        """Comillas, ; { } $ o espacios en la carpeta romperían grub.cfg o meterían órdenes: se saltan."""
        raros = ["a'b/shimx64.efi", "x;reboot/shimx64.efi", "llave{}/shimx64.efi", "dolar$x/shimx64.efi",
                 "con espacio/shimx64.efi", "bien.os-1_2/shimx64.efi"]
        self.assertEqual(self.entradas(self.otros(raros)), [("bien.os-1_2", "/EFI/bien.os-1_2/shimx64.efi")])

    def test_menu_visible_si_hay_otro_linux(self):
        """El menú oculto se enseña 5 s si os-prober encuentra algo o si 29_markai_otros pone otro Linux."""
        tema = (RAIZ / "sistema/debian/tema/crear-tema.sh").read_text()
        cfg = tema.split("/etc/default/grub.d/markai.cfg <<'GRUB'\n", 1)[1].split("\nGRUB\n", 1)[0]
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            for otro, esperado in (("", "hidden 0"), ("echo \"menuentry 'Debian' {\"", "menu 5")):
                prueba = cfg.replace("/etc/grub.d/29_markai_otros", str(tmp / "otros")).replace(
                    "command -v os-prober", "command -v no-hay-os-prober")
                (tmp / "otros").write_text(f"#!/bin/sh\n{otro}\n")
                (tmp / "otros").chmod(0o755)
                (tmp / "cfg.sh").write_text(prueba + '\necho "$GRUB_TIMEOUT_STYLE $GRUB_TIMEOUT"\n')
                r = subprocess.run(["sh", str(tmp / "cfg.sh")], capture_output=True, text=True, timeout=30)
                self.assertEqual(r.stdout.strip(), esperado, r.stderr)


class SesionEnVivo(unittest.TestCase):
    """Beta 26/11: en la sesión en vivo, mientras instala, ni protector ni pantalla apagada; y la zona de partida es
    la del menú (Bogotá), no la que diga la red (salía Roma y «español de España»)."""
    TEXTO = (RAIZ / "sistema/debian/1085-markai-instalador").read_text()

    def test_sin_protector_ni_apagar_pantalla(self):
        self.assertIn('{"activo": false}', self.TEXTO)
        self.assertIn(".config/markai/protector.json", self.TEXTO)
        for clave in ("DimDisplayWhenIdle=false", "TurnOffDisplayWhenIdle=false", "AutoSuspendAction=0"):
            self.assertIn(clave, self.TEXTO)
        self.assertIn("Autolock=false", self.TEXTO)

    def test_zona_del_menu_sin_red(self):
        self.assertNotIn("geoip", self.TEXTO)
        self.assertIn("printf 'region: \"%s\"\\nzone: \"%s\"\\n'", self.TEXTO)
        iso = (RAIZ / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text()
        self.assertIn('ZONA="${ZONA:-America/Bogota}"; IDIOMA="${IDIOMA:-es_CO.UTF-8}"', iso)

    def test_menu_de_arranque_en_espanol(self):
        iso = (RAIZ / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text()
        self.assertIn("submenu 'Herramientas' --hotkey=h", iso)


if __name__ == "__main__":
    unittest.main()
