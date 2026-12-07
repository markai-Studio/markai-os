# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas del brazo sin root, sin D-Bus y sin red (corren en el Mac): python3 -m unittest prueba_brazo -v

Un sistema falso hace de Debian: apunta cada orden y devuelve salidas reales copiadas de la máquina de pruebas.
"""
import json
import logging
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if not os.environ.get("MARKAI_REGISTRO"):
    logging.getLogger("markai.brazo").setLevel(logging.CRITICAL)

import reglas  # noqa: E402
from fichas import DURACION, Fichas  # noqa: E402
from verbos import Auditoria, Brazo, Llamador  # noqa: E402

PROHIBIDAS = re.compile(r"Errno|Traceback|Exception|urlopen|Connection|HTTP|None|Error|errno|apt-get|dpkg|nmcli|"
                        r"\{|\}|/usr/|/var/")

NUCLEO = dict(uid=1000, nombre=":1.42", unidad="markai-nucleo.service", es_nucleo=True, autorizado=True,
              sesion_activa=True, bloqueada=False)

LSPCI = """00:01.0 Ethernet controller [0200]: Red Hat, Inc. Virtio 1.0 network device [1af4:1041] (rev 01)
\tSubsystem: Red Hat, Inc. Device [1af4:0041]
\tKernel driver in use: virtio-pci
01:00.0 VGA compatible controller [0300]: NVIDIA Corporation GP107 [GeForce GTX 1050 Ti] [10de:1c82] (rev a1)
\tKernel driver in use: nouveau
02:00.0 Network controller [0280]: Broadcom Inc. BCM4360 802.11ac Wireless Network Adapter [14e4:43a0] (rev 03)
\tKernel modules: bcma
"""


class SistemaFalso:
    def __init__(self):
        self.instalados = {"bash", "systemd", "coreutils", "firefox-esr", "kate", "cowsay-viejo", "libfoo"}
        self.esenciales = {"bash", "coreutils"}
        self.prioridad = {"systemd": "important", "bash": "required"}
        self.debian = {"cowsay", "sl", "vlc", "firmware-realtek", "firmware-iwlwifi", "nvidia-driver",
                       "broadcom-sta-dkms", "linux-headers-arm64", "libfoo", "kate"}
        self.otros = {"skype": "Skype"}  # de un repositorio que no es Debian
        self._base = {"bash", "systemd", "coreutils", "firefox-esr", "kate", "flatpak:org.kde.Okular"}
        self.flatpaks, self.flathub = set(), True
        self.ordenes, self.tareas, self.guardado = [], [], {}
        self.salidas = {}  # orden (tupla) → (código, salida) para casos especiales
        self.wifi, self.conectado = None, []
        self.codigo_tarea = 0
        self.archivos = {}
        self.estalla = False
        self.lanzadas, self.activas = [], set()
        # la foto del sistema (JC 24/11): fotos guardadas, versiones de lo instalado y lo que hay en las fuentes
        self.fotos_guardadas, self.foto_falla = [], False
        self.versiones = {}
        self.en_fuentes = set()
        self.arrastra = []   # lo que apt quitaría de más al volver
        self.de_mas = []     # lo que apt pondría de más al volver
        self.red = {"conexion": "Casa", "subredes": ["192.168.1.0/24"], "zona": ""}

    def correr(self, argv, espera=30):
        if self.estalla:
            raise OSError("[Errno 13] Permission denied: '/var/lib/dpkg/lock'")
        self.ordenes.append(argv)
        clave = tuple(argv)
        if clave in self.salidas:
            return self.salidas[clave]
        if argv[0] == "dpkg-query":
            n = argv[-1]
            if n not in self.instalados:
                return 1, "dpkg-query: no packages found matching " + n
            return 0, f"ii |{'yes' if n in self.esenciales else 'no'}|{self.prioridad.get(n, 'optional')}"
        if argv[:2] == ["apt-get", "-s"]:
            nombres = argv[argv.index("--") + 1:] if "--" in argv else []
            if argv[2] == "remove":
                quita = nombres + (["kate"] if nombres == ["libfoo"] else [])
                return 0, "\n".join(f"Remv {n} [1.0]" for n in quita)
            if "upgrade" in argv:
                return 0, "Inst libc6 [2.41-11] (2.41-12 Debian:13.2/stable [arm64])"
            if nombres == ["vlc"]:
                return 0, "Inst vlc (3.0)\nInst libvlc (3.0)\nRemv cowsay-viejo [1]"
            if any(n.endswith("-") or "=" in n for n in nombres):   # volver a una foto: «p=versión» y «p-»
                lineas = [f"Inst {n.split('=')[0]} ({n.split('=')[1]} Debian:13/stable [arm64])" for n in nombres
                          if "=" in n]
                lineas += [f"Remv {n[:-1]} [1.0]" for n in nombres if n.endswith("-")]
                lineas += [f"Remv {n} [1.0]" for n in self.arrastra]
                lineas += [f"Inst {n} (1.0 Debian:13/stable [arm64])" for n in self.de_mas]
                return 0, "\n".join(lineas)
            return 0, "\n".join(f"Inst {n} (1.0 Debian:13/stable [arm64])" for n in nombres) or "0 upgraded"
        if argv[:3] == ["flatpak", "remotes", "--system"]:
            return 0, "flathub\n" if self.flathub else ""
        if argv[:3] == ["flatpak", "info", "--system"]:
            return (0, "ok") if argv[3] in self.flatpaks else (1, "not installed")
        if argv[:2] == ["flatpak", "remote-info"]:
            return (0, "ok") if argv[-1] in ("org.videolan.VLC", "org.telegram.desktop") else (1, "Nothing matches")
        if argv[0] == "isenkram-lookup":
            return 0, "firmware-realtek\nbroadcom-sta-dkms\nnvidia-driver\nfirmware-iwlwifi\nfirmware-raro\n"
        if argv[0] == "lspci":
            return 0, LSPCI
        if argv[0] == "journalctl":
            return 0, ("bluetooth hci0: Direct firmware load for rtl_bt/rtl8761bu_fw.bin failed with error -2\n"
                       "iwlwifi 0000:00:14.3: firmware: failed to load iwlwifi-so-a0-gf-a0-89.ucode (-2)\n")
        if argv[0] == "mokutil":
            return 0, self.salidas.get("sb", "SecureBoot enabled")
        if argv[0] == "lsusb":
            return 0, "Bus 001 Device 001: ID 1d6b:0002\nBus 001 Device 002: ID 0bda:8771\n"
        if argv[:2] == ["dpkg", "--print-architecture"]:
            return 0, "arm64\n"
        if argv[0] == "uname":
            return 0, "6.12.48+deb13-arm64\n"
        if argv[0] == "nmcli":
            return 0, ""
        if argv[0] == "getent":
            return 0, "151.101.2.132 deb.debian.org"
        return None, ""

    def lanzar(self, unidad, argv, propiedades=()):
        self.lanzadas.append((unidad, argv, list(propiedades)))
        self.activas.add(unidad)
        return True

    def activa(self, unidad):
        return unidad in self.activas

    def tarea(self, argv, al_linea, espera=3600):
        self.tareas.append(argv)
        for l in ["dlstatus:1:12.5:Descargando cowsay", "pmstatus:cowsay:50:Instalando cowsay",
                  "Leyendo lista de paquetes...", "pmstatus:cowsay:100:Instalado cowsay"]:
            al_linea(l)
        if self.codigo_tarea == 0:
            nombres = argv[argv.index("--") + 1:] if "--" in argv else []
            if argv[:2] == ["apt-get", "install"]:
                for n in nombres:
                    if n.endswith("-"):
                        self.instalados.discard(n[:-1])
                    elif "=" in n:
                        self.instalados.add(n.split("=")[0])
                        self.versiones[n.split("=")[0]] = n.split("=")[1]
                    else:
                        self.instalados.add(n)
            elif argv[:2] == ["apt-get", "remove"]:
                self.instalados -= set(nombres)
            elif argv[:2] == ["flatpak", "install"]:
                self.flatpaks.add(argv[-1])
            elif argv[:2] == ["flatpak", "uninstall"]:
                self.flatpaks.discard(argv[-1])
        return self.codigo_tarea

    def candidato(self, n):
        if n in self.debian:
            return {"existe": True, "instalado": n in self.instalados, "origenes": ["Debian"]}
        if n in self.otros:
            return {"existe": True, "instalado": False, "origenes": [self.otros[n]]}
        return {"existe": False, "instalado": False, "origenes": []}

    def base(self):
        return self._base

    def guardar(self, nombre, datos):
        self.guardado[nombre] = json.loads(json.dumps(datos))

    def leer(self, nombre):
        return self.guardado.get(nombre)

    def existe(self, ruta):
        return ruta in self.archivos

    def archivo(self, ruta):
        return self.archivos.get(ruta, "")

    def disco(self, ruta):
        return 250e9, 120e9

    def wifi_actual(self):
        return self.wifi

    def red_actual(self):
        return self.red

    def foto_tomar(self, tipo, motivo):
        if self.foto_falla:
            return None
        id_ = f"20261124-1530{len(self.fotos_guardadas):02d}-ab12"
        self.fotos_guardadas.insert(0, {"id": id_, "tipo": tipo, "motivo": motivo, "cuando": time.time(),
                                        "paquetes": dict(self.instalados_con_version())})
        return id_

    def instalados_con_version(self):
        return {p: self.versiones.get(p, "1.0") for p in self.instalados}

    def fotos(self):
        return [{k: v for k, v in f.items() if k != "paquetes"} for f in self.fotos_guardadas]

    def foto_paquetes(self, id_):
        return next((dict(f["paquetes"]) for f in self.fotos_guardadas if f["id"] == id_), None)

    def paquetes_instalados(self):
        return self.instalados_con_version()

    def disponible(self, paquete, version):
        return (paquete, version) in self.en_fuentes

    def wifi_conectar(self, red, clave=None):
        self.conectado.append((red, clave))
        if red == "Lejana":
            return "no_encontrada"
        if red == "Casa" and clave != "contraseña-buena":
            return "clave"
        self.wifi = red
        return "ok"


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="markai-brazo-")
        self.ruta_registro = os.path.join(self.dir, "brazo.jsonl")
        self.sis = SistemaFalso()
        self.reloj = [1000.0]
        self.brazo = Brazo(self.sis, Auditoria(self.ruta_registro), reloj=lambda: self.reloj[0])
        self.pasos = []

    def yo(self, **cambios):
        return Llamador(**{**NUCLEO, **cambios})

    def con_permiso(self, verbo, args, llamador=None, clave=None):
        llamador = llamador or self.yo()
        ficha, rechazo = self.brazo.permiso(llamador, verbo, json.dumps(args))
        self.assertIsNotNone(ficha, rechazo)
        return self.hacer(verbo, args, ficha, llamador, clave)

    def hacer(self, verbo, args, ficha="", llamador=None, clave=None):
        r = self.brazo.hacer(llamador or self.yo(), verbo, json.dumps(args), ficha,
                             lambda t, f=-1.0: self.pasos.append((t, f)), clave=clave)
        self.assertNotRegex(r["texto"], PROHIBIDAS)
        for t, _ in self.pasos:
            self.assertNotRegex(t, PROHIBIDAS)
        return r

    def registro(self):
        texto = pathlib.Path(self.ruta_registro).read_text()
        return texto, [json.loads(l) for l in texto.splitlines()]


class PruebaFichas(unittest.TestCase):
    def setUp(self):
        self.t = [0.0]
        self.f = Fichas(lambda: self.t[0])

    def test_un_solo_uso(self):
        ficha = self.f.emitir(1000, "paquete.instalar", '{"nombre":"sl"}')
        self.assertTrue(self.f.canjear(1000, "paquete.instalar", '{"nombre":"sl"}', ficha))
        self.assertFalse(self.f.canjear(1000, "paquete.instalar", '{"nombre":"sl"}', ficha))

    def test_caduca_a_los_2_minutos(self):
        ficha = self.f.emitir(1000, "paquete.instalar", "{}")
        self.t[0] = DURACION + 0.1
        self.assertFalse(self.f.canjear(1000, "paquete.instalar", "{}", ficha))
        ficha = self.f.emitir(1000, "paquete.instalar", "{}")
        self.t[0] += DURACION - 1
        self.assertTrue(self.f.canjear(1000, "paquete.instalar", "{}", ficha))

    def test_atada_a_verbo_args_y_persona(self):
        for uid, verbo, args in [(1001, "paquete.instalar", "{}"), (1000, "paquete.quitar", "{}"),
                                 (1000, "paquete.instalar", '{"nombre":"x"}')]:
            ficha = self.f.emitir(1000, "paquete.instalar", "{}")
            self.assertFalse(self.f.canjear(uid, verbo, args, ficha))
            # el intento fallido la quema: ya no vale ni con lo correcto
            self.assertFalse(self.f.canjear(1000, "paquete.instalar", "{}", ficha))

    def test_inventada_o_vacia(self):
        self.assertFalse(self.f.canjear(1000, "paquete.instalar", "{}", "inventada"))
        self.assertFalse(self.f.canjear(1000, "paquete.instalar", "{}", ""))
        self.assertFalse(self.f.canjear(1000, "paquete.instalar", "{}", None))

    def test_largas_y_al_azar(self):
        fichas = {self.f.emitir(1000, "v", "{}") for _ in range(10)}
        self.assertEqual(len(fichas), 10)
        self.assertTrue(all(len(x) >= 43 for x in fichas))

    def test_tope_por_persona(self):
        for _ in range(40):
            self.f.emitir(1000, "v", "{}")
        self.assertLessEqual(self.f.pendientes(), 16)


class PruebaReglas(unittest.TestCase):
    def test_lista_cerrada_de_verbos(self):
        self.assertEqual(set(reglas.VERBOS), {
            "paquete.instalar", "paquete.quitar", "controladores.revisar", "controladores.instalar",
            "sistema.actualizar", "red.conectar", "red.diagnosticar", "equipo.info", "ia.mejorar", "ia.cancelar",
            "impresora.complemento_hp",   # JC 20/11
            "programa.oficial",   # JC 30/11: lo que no está en la tienda, de su web oficial (prueba_programa_oficial)
            "foto.ver", "foto.tomar", "foto.volver", "red.celular", "red.celular_cerrar",   # JC 24/11
            "red.equipos", "red.equipos_cerrar",   # JC 25/11: mis cosas en todos mis equipos
            "markai.actualizar",   # beta pública 25/11
            "terminal.reto", "terminal.root", "terminal.parar",   # JC 27/11: la terminal con permiso
            "cuentas.reto", "cuentas.nivel"})   # JC 29/11: el nivel de las cuentas estándar (prueba_cuentas)
        solo_mirar = {v for v, (necesita, cambia, _) in reglas.VERBOS.items() if not cambia}
        # «terminal.reto» solo guarda el código de una orden (prueba_terminal_root) y «terminal.parar» solo corta la
        # orden de administrador en marcha: no cambian nada del sistema
        self.assertEqual(solo_mirar, {"controladores.revisar", "red.diagnosticar", "equipo.info", "foto.ver",
                                      "terminal.reto", "terminal.parar", "cuentas.reto"})
        # todo lo que cambia el sistema necesita ficha, salvo cancelar una descarga (solo para lo que se pidió) y
        # cerrar los puertos del celular (solo quita reglas suyas)
        self.assertTrue(all(reglas.VERBOS[v][0] for v in set(reglas.VERBOS) - solo_mirar
                            - {"ia.cancelar", "red.celular_cerrar", "red.equipos_cerrar"}))

    def test_nombres_como_en_v2(self):  # los casos de sistema/prueba_ayudante.sh
        for bueno in ["vlc", "org.videolan.VLC", "libreoffice-writer", "g++", "python3.13"]:
            self.assertTrue(reglas.nombre_valido(bueno), bueno)
        for malo in ["vlc; rm -rf /", "--allow-unauthenticated", "./malo.deb", "https://web.com/app.deb",
                     "vlc gimp", "", "-vlc", "vlc\n", "a", "VLC", "../../etc/passwd", "vlc:i386", "x" * 120, 42]:
            self.assertFalse(reglas.nombre_valido(malo), malo)

    def test_flatpak_o_debian(self):
        self.assertTrue(reglas.es_flatpak("org.videolan.VLC"))
        self.assertFalse(reglas.es_flatpak("org.videolan.vlc"))
        self.assertFalse(reglas.es_flatpak("vlc"))

    def test_flathub_en_minusculas_de_la_lista(self):
        """Revisión 25/11: Telegram y VS Code tienen el id de Flathub todo en minúsculas; lista cerrada."""
        for nombre in ("org.telegram.desktop", "com.visualstudio.code"):
            self.assertTrue(reglas.es_flatpak(nombre), nombre)
            self.assertEqual(reglas.leer_args("paquete.instalar", json.dumps({"nombre": nombre})), {"nombre": nombre})
        self.assertEqual(reglas.leer_args("paquete.instalar", '{"nombre": "org.Telegram.Desktop"}'),
                         {"nombre": "org.telegram.desktop"}, "con mayúsculas de más: el id de verdad")
        for nombre in ("org.inventada.app", "org.telegram.desktop.malo", "org.telegram", "org.telegram.desktop;x"):
            self.assertFalse(reglas.es_flatpak(nombre), nombre)
        with self.assertRaises(reglas.ArgumentosMalos):
            reglas.leer_args("paquete.instalar", '{"nombre": "org.telegram.desktop --user"}')

    def test_argumentos_exactos(self):
        self.assertEqual(reglas.leer_args("paquete.instalar", '{"nombre": "sl"}'), {"nombre": "sl"})
        for verbo, malos in [("paquete.instalar", ['{"nombre": "sl", "extra": 1}', '{}', '[]', 'no json',
                                                   '{"nombre": ["sl"]}', '{"nombre": "sl", "clave": "x"}']),
                             ("equipo.info", ['{"que": "todo"}']),
                             ("controladores.instalar", ['{"paquetes": []}', '{"paquetes": ["a b"]}',
                                                         '{"paquetes": ["sl", "sl"]}', '{"paquetes": "sl"}',
                                                         json.dumps({"paquetes": [f"p{i}x" for i in range(21)]})]),
                             ("red.conectar", ['{"red": ""}', json.dumps({"red": "x" * 33}), '{"red": "a\\nb"}',
                                               '{"red": "Casa", "clave": "secreta"}'])]:
            for malo in malos:
                with self.assertRaises(reglas.ArgumentosMalos, msg=f"{verbo} {malo}"):
                    reglas.leer_args(verbo, malo)
        with self.assertRaises(reglas.ArgumentosMalos):
            reglas.leer_args("paquete.instalar", json.dumps({"nombre": "a" * 5000}))
        self.assertEqual(reglas.leer_args("controladores.instalar", '{"paquetes": ["b1", "a1"]}'),
                         {"paquetes": ["a1", "b1"]})
        self.assertEqual(reglas.leer_args("red.conectar", '{"red": "Café ñ"}'), {"red": "Café ñ"})

    def test_protegidos(self):
        for p in ["systemd", "linux-image-arm64", "sddm", "plasma-desktop", "markai-os", "sudo", "apt",
                  "network-manager", "firmware-realtek", "grub-efi-arm64", "python3"]:
            self.assertTrue(reglas.protegido(p), p)
        for p in ["vlc", "cowsay", "sl", "gimp", "python3-numpy"]:
            self.assertFalse(reglas.protegido(p), p)
        for p in ["systemd", "linux-image-arm64", "sddm", "plasma-desktop", "markai-os", "sudo", "python3"]:
            self.assertTrue(reglas.nunca(p), p)
        for p in ["firmware-realtek", "plasma-systemmonitor", "linux-headers-arm64", "vlc", "kate"]:
            self.assertFalse(reglas.nunca(p), p)

    def test_simulacion_y_progreso(self):
        self.assertEqual(reglas.apt_simulacion("Inst sl (5.02-1+b1 Debian:13.1/stable [arm64])\n"
                                               "Remv libx:arm64 [1]\nConf sl (5.02)"), (["sl"], ["libx"]))
        self.assertEqual(reglas.apt_estado("pmstatus:sl:40.0000:Configurando sl"), ("Instalando…", 0.4))
        self.assertEqual(reglas.apt_estado("dlstatus:1:250:x"), ("Descargando…", 1.0))
        self.assertIsNone(reglas.apt_estado("Leyendo lista de paquetes..."))
        self.assertIsNone(reglas.apt_estado("pmstatus:sl:nan-ish:x"))

    def test_diagnostico_red(self):
        cable = "enp0s1:ethernet:connected:Conexión cableada 1\nlo:loopback:connected (externally):lo"
        self.assertIn("internet por cable", reglas.diagnostico_red("connected:full", cable, "", True)[0])
        self.assertIn("no consigue encontrar", reglas.diagnostico_red("connected:limited", cable, "", False)[0])
        self.assertIn("sin internet", reglas.diagnostico_red("connected:none", cable, "", True)[0])
        wifi = "wlp2s0:wifi:disconnected:\n"
        rf = "0: phy0: Wireless LAN\n\tSoft blocked: yes\n\tHard blocked: no\n1: hci0: Bluetooth\n\tSoft blocked: no\n"
        self.assertIn("botón o una tecla", reglas.diagnostico_red("disconnected:none", wifi, rf, False)[0])
        rf_ok = "0: phy0: Wireless LAN\n\tSoft blocked: no\n\tHard blocked: no\n1: hci0: Bluetooth\n\tSoft blocked: yes\n"
        self.assertIn("buscar redes", reglas.diagnostico_red("disconnected:none", wifi, rf_ok, False)[0])
        self.assertIn("ninguna tarjeta", reglas.diagnostico_red("", "lo:loopback:connected:lo", "", False)[0])
        mi_wifi = "wlp2s0:wifi:connected:Casa\\:2G\n"
        self.assertIn("«Casa:2G»", reglas.diagnostico_red("connected:portal", mi_wifi, "", True)[0])


class PruebaQuienLlama(Base):
    def test_solo_el_nucleo_autorizado(self):
        for cambio in [dict(autorizado=False), dict(es_nucleo=False, unidad="otra.service")]:
            for verbo, args in [("paquete.instalar", {"nombre": "sl"}), ("equipo.info", {})]:
                ficha, r = self.brazo.permiso(self.yo(**cambio), verbo, json.dumps(args))
                self.assertIsNone(ficha)
                r = self.hacer(verbo, args, "x", self.yo(**cambio))
                self.assertEqual(r["motivo"], "no_autorizado")
        self.assertEqual(self.sis.tareas, [])

    def test_pantalla_bloqueada(self):
        bloqueada = self.yo(bloqueada=True)
        ficha, r = self.brazo.permiso(bloqueada, "paquete.instalar", '{"nombre": "sl"}')
        self.assertIsNone(ficha)
        self.assertEqual(r["motivo"], "bloqueada")
        self.assertIn("bloqueada", r["texto"])
        # una ficha pedida antes de bloquear tampoco vale con la pantalla bloqueada, y se quema
        ficha, _ = self.brazo.permiso(self.yo(), "paquete.instalar", '{"nombre": "sl"}')
        self.assertEqual(self.hacer("paquete.instalar", {"nombre": "sl"}, ficha, bloqueada)["motivo"], "bloqueada")
        self.assertEqual(self.hacer("paquete.instalar", {"nombre": "sl"}, ficha)["motivo"], "sin_ficha")
        self.assertEqual(self.sis.tareas, [])
        # mirar sí se puede (no cambia nada)
        self.assertTrue(self.hacer("equipo.info", {}, "", bloqueada)["ok"])

    def test_sin_sesion_delante(self):
        r = self.hacer("sistema.actualizar", {}, "x", self.yo(sesion_activa=False))
        self.assertEqual(r["motivo"], "sin_sesion")

    def test_sin_ficha_o_ficha_ajena(self):
        self.assertEqual(self.hacer("paquete.instalar", {"nombre": "sl"})["motivo"], "sin_ficha")
        ficha, _ = self.brazo.permiso(self.yo(), "paquete.instalar", '{"nombre": "sl"}')
        self.assertEqual(self.hacer("paquete.instalar", {"nombre": "cowsay"}, ficha)["motivo"], "sin_ficha")
        self.assertEqual(self.hacer("paquete.instalar", {"nombre": "sl"}, ficha)["motivo"], "sin_ficha")
        ficha, _ = self.brazo.permiso(self.yo(), "paquete.instalar", '{"nombre": "sl"}')
        self.assertEqual(self.hacer("paquete.quitar", {"nombre": "sl"}, ficha)["motivo"], "sin_ficha")
        ficha, _ = self.brazo.permiso(self.yo(uid=1001), "paquete.instalar", '{"nombre": "sl"}')
        self.assertEqual(self.hacer("paquete.instalar", {"nombre": "sl"}, ficha)["motivo"], "sin_ficha")
        self.assertEqual(self.sis.tareas, [])

    def test_ficha_caducada(self):
        ficha, _ = self.brazo.permiso(self.yo(), "paquete.instalar", '{"nombre": "sl"}')
        self.reloj[0] += 121
        self.assertEqual(self.hacer("paquete.instalar", {"nombre": "sl"}, ficha)["motivo"], "sin_ficha")

    def test_verbos_que_no_existen(self):
        for verbo in ["pago.hacer", "cuenta.crear", "archivo.borrar_para_siempre", "arranque_seguro.desactivar",
                      "contrasena.cambiar", "sistema.orden", "paquete.purgar", "fuente.anadir", "", "equipo.info "]:
            ficha, r = self.brazo.permiso(self.yo(), verbo, "{}")
            self.assertIsNone(ficha)
            self.assertEqual(r["motivo"], "no_existe")
            self.assertEqual(self.hacer(verbo, {}, "x")["motivo"], "no_existe")

    def test_lo_de_mirar_no_pide_permiso(self):
        ficha, r = self.brazo.permiso(self.yo(), "equipo.info", "{}")
        self.assertIsNone(ficha)

    def test_argumentos_malos_queman_la_ficha(self):
        ficha, _ = self.brazo.permiso(self.yo(), "paquete.instalar", '{"nombre": "sl"}')
        r = self.brazo.hacer(self.yo(), "paquete.instalar", "no json", ficha)
        self.assertEqual(r["motivo"], "argumentos")
        self.assertEqual(self.hacer("paquete.instalar", {"nombre": "sl"}, ficha)["motivo"], "sin_ficha")

    def test_nada_crudo_si_algo_revienta(self):
        self.sis.estalla = True
        r = self.hacer("equipo.info", {})
        self.assertFalse(r["ok"])
        self.assertEqual(r["motivo"], "fallo")


class PruebaPaquetes(Base):
    def test_instalar_de_debian(self):
        r = self.con_permiso("paquete.instalar", {"nombre": "cowsay"})
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["texto"], "Instalado cowsay.")
        self.assertEqual(r["deshacer"], {"verbo": "paquete.quitar", "args": {"nombre": "cowsay"}})
        orden = self.sis.tareas[0]
        self.assertEqual(orden[:4], ["apt-get", "install", "-y", "--no-install-recommends"])
        self.assertEqual(orden[-2:], ["--", "cowsay"])
        self.assertIn("APT::Status-Fd=1", orden)
        self.assertIn(("Instalando cowsay… 50 %", 0.5), self.pasos)
        self.assertIn("cowsay", self.sis.instalados)

    def test_no_de_fuera_de_debian(self):
        r = self.con_permiso("paquete.instalar", {"nombre": "skype"})
        self.assertEqual(r["motivo"], "fuente")
        r = self.con_permiso("paquete.instalar", {"nombre": "noexiste"})
        self.assertEqual(r["motivo"], "no_esta")
        self.assertEqual(self.sis.tareas, [])

    def test_no_si_quitaria_otros(self):
        r = self.con_permiso("paquete.instalar", {"nombre": "vlc"})
        self.assertEqual(r["motivo"], "quitaria")
        self.assertEqual(self.sis.tareas, [])

    def test_ya_instalado(self):
        r = self.con_permiso("paquete.instalar", {"nombre": "kate"})
        self.assertTrue(r["ok"])
        self.assertNotIn("deshacer", r)
        self.assertEqual(self.sis.tareas, [])

    def test_si_la_tarea_falla(self):
        self.sis.codigo_tarea = 100
        r = self.con_permiso("paquete.instalar", {"nombre": "sl"})
        self.assertFalse(r["ok"])
        self.assertEqual(r["texto"], "No ha salido bien. Lo he dejado como estaba.")

    def test_quitar_lo_que_puso_la_persona(self):
        self.con_permiso("paquete.instalar", {"nombre": "cowsay"})
        r = self.con_permiso("paquete.quitar", {"nombre": "cowsay"})
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.sis.tareas[-1][:3], ["apt-get", "remove", "-y"])
        self.assertEqual(r["deshacer"], {"verbo": "paquete.instalar", "args": {"nombre": "cowsay"}})

    def test_no_quitar_lo_del_sistema(self):
        motivos = {"systemd": "del_sistema", "bash": "del_sistema", "plasma-desktop": "del_sistema",
                   "firefox-esr": "boton", "kate": "boton", "firmware-realtek": "boton", "libfoo": "del_sistema"}
        for nombre, motivo in motivos.items():
            self.sis.instalados.add(nombre)
            r = self.con_permiso("paquete.quitar", {"nombre": nombre})
            self.assertEqual(r["motivo"], motivo, nombre)
        self.assertEqual(self.sis.tareas, [])  # libfoo se llevaría kate, que viene con el sistema

    def test_lo_del_sistema_solo_con_el_boton(self):
        """Regla de JC: lo que trae el sistema se quita solo con el botón en pantalla; lo básico, nunca."""
        for nombre in ["firefox-esr", "firmware-realtek"]:
            self.sis.instalados.add(nombre)
            r = self.con_permiso("paquete.quitar", {"nombre": nombre, "boton": True})
            self.assertTrue(r["ok"], (nombre, r))
        self.sis.flatpaks.add("org.kde.Okular")
        self.assertTrue(self.con_permiso("paquete.quitar", {"nombre": "org.kde.Okular", "boton": True})["ok"])
        for nombre in ["systemd", "bash", "sudo", "linux-image-arm64", "plasma-desktop", "markai-os", "libfoo"]:
            self.sis.instalados.add(nombre)
            r = self.con_permiso("paquete.quitar", {"nombre": nombre, "boton": True})
            self.assertEqual(r["motivo"], "del_sistema", nombre)
        self.assertEqual(len([t for t in self.sis.tareas if t[:2] == ["apt-get", "remove"]]), 2)

    def test_el_boton_va_atado_a_la_ficha(self):
        self.sis.instalados.add("kate")
        ficha, _ = self.brazo.permiso(self.yo(), "paquete.quitar", json.dumps({"nombre": "kate"}))
        r = self.hacer("paquete.quitar", {"nombre": "kate", "boton": True}, ficha)  # «sí» por voz + botón falso
        self.assertEqual(r["motivo"], "sin_ficha")
        for malo in ({"nombre": "kate", "boton": False}, {"nombre": "kate", "boton": "si"}):
            ficha, rechazo = self.brazo.permiso(self.yo(), "paquete.quitar", json.dumps(malo))
            self.assertIsNone(ficha)
            self.assertEqual(rechazo["motivo"], "argumentos")
        ficha, rechazo = self.brazo.permiso(self.yo(), "paquete.instalar", json.dumps({"nombre": "sl", "boton": True}))
        self.assertIsNone(ficha)

    def test_quitar_lo_que_no_esta(self):
        self.assertEqual(self.con_permiso("paquete.quitar", {"nombre": "sl"})["motivo"], "no_instalado")

    def test_flathub(self):
        r = self.con_permiso("paquete.instalar", {"nombre": "org.videolan.VLC"})
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.sis.tareas[-1], ["flatpak", "install", "--system", "--noninteractive", "-y",
                                               "flathub", "org.videolan.VLC"])
        r = self.con_permiso("paquete.quitar", {"nombre": "org.videolan.VLC"})
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.con_permiso("paquete.instalar", {"nombre": "com.Inventada.App"})["motivo"], "no_esta")
        self.sis.flatpaks.add("org.kde.Okular")
        self.assertEqual(self.con_permiso("paquete.quitar", {"nombre": "org.kde.Okular"})["motivo"], "boton")
        self.sis.flathub = False
        self.assertEqual(self.con_permiso("paquete.instalar", {"nombre": "org.videolan.VLC"})["motivo"], "fuente")

    def test_instala_telegram_por_flathub(self):
        """Revisión 25/11: «instala Telegram» en el brazo: por Flathub, no por apt (ni «no está»)."""
        r = self.con_permiso("paquete.instalar", {"nombre": "org.telegram.desktop"})
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.sis.tareas[-1], ["flatpak", "install", "--system", "--noninteractive", "-y",
                                               "flathub", "org.telegram.desktop"])
        self.assertFalse(any(t[:2] == ["apt-get", "install"] for t in self.sis.tareas))

    def test_actualizar(self):
        self.sis.archivos["/run/reboot-required"] = "*** System restart required ***"
        r = self.con_permiso("sistema.actualizar", {})
        self.assertTrue(r["ok"], r)
        self.assertEqual([t[:2] for t in self.sis.tareas],
                         [["apt-get", "update"], ["apt-get", "-y"], ["flatpak", "update"]])
        self.assertIn("--with-new-pkgs", self.sis.tareas[1])
        self.assertIn("Reinicia", r["texto"])

    def _falla(self, que):
        """Las tareas cuyo comienzo esté en `que` fallan; las demás, como siempre."""
        original = self.sis.tarea

        def tarea(argv, al_linea, espera=3600):
            codigo = original(argv, al_linea, espera)
            return 100 if any(argv[:len(q)] == q for q in que) else codigo
        self.sis.tarea = tarea

    def test_actualizar_a_medias_dice_la_verdad(self):
        """Lupa 30/11: si apt se corta a medias no dice «lo he dejado como estaba» (no es verdad): intenta terminar
        una vez (dpkg --configure -a y apt-get -f install) y cuenta lo que pasó, con la foto para volver."""
        self._falla([["apt-get", "-y"]])
        r = self.con_permiso("sistema.actualizar", {})
        self.assertFalse(r["ok"])
        self.assertEqual(r["motivo"], "a_medias")
        self.assertNotIn("como estaba", r["texto"].split("Guardé")[0])
        self.assertIn("se cortó a medias", r["texto"])
        self.assertIn("vuelve como estaba antes de actualizar", r["texto"])
        self.assertIn(["dpkg", "--configure", "-a"], self.sis.tareas)
        self.assertTrue(any(t[:3] == ["apt-get", "-f", "install"] for t in self.sis.tareas))
        # si ni así se termina, también se dice
        self.sis.tareas.clear()
        self._falla([["apt-get", "-y"], ["dpkg", "--configure"]])
        r = self.con_permiso("sistema.actualizar", {})
        self.assertIn("no pude terminarla", r["texto"])

    def test_actualizar_a_medias_no_quita_programas(self):
        """Lupa 5 (30/11): el arreglo («apt-get -f install») se simula antes y va con --no-remove; si para terminar
        habría que quitar programas, no se hace y se dice."""
        self._falla([["apt-get", "-y"]])
        r = self.con_permiso("sistema.actualizar", {})
        self.assertIn(["apt-get", "-s", "-f", "install"], self.sis.ordenes, "primero se simula")
        arreglo = [t for t in self.sis.tareas if t[:3] == ["apt-get", "-f", "install"]]
        self.assertEqual(len(arreglo), 1)
        self.assertIn("--no-remove", arreglo[0])
        self.assertIn("Ya dejé los programas en orden", r["texto"])
        # la simulación quitaría algo: no se hace
        self.sis.tareas.clear()
        self.sis.salidas[("apt-get", "-s", "-f", "install")] = (0, "Remv skype [8.1]\nRemv kate [1.0]")
        r = self.con_permiso("sistema.actualizar", {})
        self.assertFalse(r["ok"])
        self.assertEqual(r["motivo"], "a_medias")
        self.assertFalse([t for t in self.sis.tareas if t[:3] == ["apt-get", "-f", "install"]], "nada se quita")
        self.assertIn("habría que quitar skype, kate", r["texto"])
        self.assertIn("vuelve como estaba antes de actualizar", r["texto"])
        self.assertEqual(r["datos"]["quitaria"], ["skype", "kate"])
        # y si ni se puede simular, tampoco
        self.sis.tareas.clear()
        self.sis.salidas[("apt-get", "-s", "-f", "install")] = (100, "E: dpkg was interrupted")
        r = self.con_permiso("sistema.actualizar", {})
        self.assertFalse([t for t in self.sis.tareas if t[:3] == ["apt-get", "-f", "install"]])
        self.assertIn("no pude terminarla", r["texto"])

    def test_actualizar_apps_que_fallan_se_dice(self):
        self._falla([["flatpak", "update"]])
        r = self.con_permiso("sistema.actualizar", {})
        self.assertTrue(r["ok"], r)
        self.assertIn("Las aplicaciones no se pudieron poner al día", r["texto"])


class PruebaControladores(Base):
    def test_revisar_sin_permiso_y_clasificar(self):
        self.sis.instalados.add("firmware-iwlwifi")
        r = self.hacer("controladores.revisar", {})
        self.assertTrue(r["ok"], r)
        d = r["datos"]
        self.assertEqual(d["instalables"], ["firmware-realtek"])
        self.assertEqual(d["con_llave"], ["broadcom-sta-dkms", "nvidia-driver"])
        self.assertEqual(d["no_disponibles"], ["firmware-raro"])
        self.assertTrue(d["nvidia"])
        self.assertTrue(d["arranque_seguro"])
        self.assertEqual(d["firmware_que_falta"], ["iwlwifi-so-a0-gf-a0-89.ucode", "rtl_bt/rtl8761bu_fw.bin"])
        self.assertEqual(d["sin_controlador"], ["Broadcom Inc. BCM4360 802.11ac Wireless Network Adapter (red)"])
        self.assertIn("firmware-realtek", r["texto"])
        self.assertIn("pantalla azul", r["texto"])
        self.assertNotIn("Secure Boot", r["texto"])
        self.assertEqual(self.sis.tareas, [])

    def test_instalar_solo_lo_revisado(self):
        self.assertEqual(self.con_permiso("controladores.instalar", {"paquetes": ["firmware-realtek"]})["motivo"],
                         "revisar_antes")
        self.hacer("controladores.revisar", {})
        self.assertEqual(self.con_permiso("controladores.instalar", {"paquetes": ["cowsay"]})["motivo"],
                         "no_revisado")
        r = self.con_permiso("controladores.instalar", {"paquetes": ["firmware-realtek"]})
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.sis.tareas[-1][-2:], ["--", "firmware-realtek"])
        self.assertIn("Reinicia", r["texto"])
        self.assertEqual(r["deshacer"], {"verbo": "paquete.quitar", "args": {"nombre": "firmware-realtek"}})

    def test_revision_vieja(self):
        self.hacer("controladores.revisar", {})
        self.sis.guardado["revision"]["cuando"] = time.time() - 7200
        self.assertEqual(self.con_permiso("controladores.instalar", {"paquetes": ["firmware-realtek"]})["motivo"],
                         "revisar_antes")

    def test_con_arranque_seguro_no_compila_ni_lo_desactiva(self):
        self.hacer("controladores.revisar", {})
        r = self.con_permiso("controladores.instalar", {"paquetes": ["nvidia-driver"]})
        self.assertEqual(r["motivo"], "llave")
        self.assertNotRegex(r["texto"], r"(?i)desactiv")
        self.assertEqual(self.sis.tareas, [])

    def test_sin_arranque_seguro_compila_con_cabeceras(self):
        self.sis.salidas["sb"] = "SecureBoot disabled"
        self.hacer("controladores.revisar", {})
        r = self.con_permiso("controladores.instalar", {"paquetes": ["nvidia-driver"]})
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.sis.tareas[-1][-3:], ["--", "nvidia-driver", "linux-headers-arm64"])


class PruebaRed(Base):
    def test_wifi_con_la_clave_de_la_persona(self):
        r = self.con_permiso("red.conectar", {"red": "Casa"}, clave="contraseña-buena")
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.sis.conectado, [("Casa", "contraseña-buena")])
        texto, lineas = self.registro()
        self.assertNotIn("contraseña-buena", texto)  # la clave no queda en ningún registro
        self.assertNotIn("clave", json.dumps(lineas[-1]["args"]))

    def test_clave_mala_y_red_lejana(self):
        self.assertEqual(self.con_permiso("red.conectar", {"red": "Casa"}, clave="otra-clave")["motivo"], "clave")
        self.assertEqual(self.con_permiso("red.conectar", {"red": "Lejana"})["motivo"], "no_encontrada")
        self.assertEqual(self.con_permiso("red.conectar", {"red": "Casa"}, clave="corta")["motivo"], "clave")
        self.assertNotIn("otra-clave", self.registro()[0])

    def test_deshacer_vuelve_a_la_anterior(self):
        self.sis.wifi = "Oficina"
        r = self.con_permiso("red.conectar", {"red": "Bar"})
        self.assertEqual(r["deshacer"], {"verbo": "red.conectar", "args": {"red": "Oficina"}})
        r = self.con_permiso("red.conectar", {"red": "Bar"})
        self.assertIn("Ya estás conectado", r["texto"])

    def test_clave_solo_para_el_wifi(self):
        ficha, _ = self.brazo.permiso(self.yo(), "paquete.instalar", '{"nombre": "sl"}')
        r = self.hacer("paquete.instalar", {"nombre": "sl"}, ficha, clave="secreta-123")
        self.assertEqual(r["motivo"], "argumentos")
        self.assertNotIn("secreta-123", self.registro()[0])

    def test_diagnosticar_sin_permiso(self):
        self.sis.salidas[("nmcli", "-t", "-f", "STATE,CONNECTIVITY", "general")] = (0, "connected:full\n")
        self.sis.salidas[("nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device")] = (
            0, "enp0s1:ethernet:connected:Conexión cableada 1\n")
        self.sis.salidas[("nmcli", "-t", "networking", "connectivity", "check")] = (0, "full\n")
        r = self.hacer("red.diagnosticar", {})
        self.assertEqual(r["texto"], "Tienes internet por cable. Todo bien.")


class PruebaEquipo(Base):
    def test_info(self):
        self.sis.archivos.update({"/etc/os-release": 'PRETTY_NAME="Debian GNU/Linux 13 (trixie)"\nID=debian\n',
                                  "/proc/cpuinfo": "processor\t: 0\nmodel name\t: Intel(R) Core(TM) i5-3320M\n"
                                                   "processor\t: 1\n",
                                  "/proc/meminfo": "MemTotal:        8041544 kB\n",
                                  "/sys/class/power_supply/BAT0/capacity": "87\n"})
        r = self.hacer("equipo.info", {})
        self.assertEqual(r["texto"], "Tu equipo tiene 2 núcleos, 7,7 GB de memoria y 120 GB libres de 250 GB. "
                                     "Batería al 87 %.")
        self.assertEqual(r["datos"]["procesador"], "Intel(R) Core(TM) i5-3320M")
        self.assertEqual(r["datos"]["graficas"], ["NVIDIA Corporation GP107 [GeForce GTX 1050 Ti]"])


class PruebaIA(Base):
    """JC 17/11: bajar una IA más lista, de fondo, solo con el «sí»; cancelarla, sin él."""
    IA = {"archivo": "Qwen3.6-35B-A3B-UD-IQ4_XS"}

    def test_sin_si_no_baja(self):
        r = self.hacer("ia.mejorar", self.IA)
        self.assertFalse(r["ok"])
        self.assertEqual(r["motivo"], "sin_ficha")
        self.assertEqual(self.sis.lanzadas, [])

    def test_con_si_la_baja_de_fondo(self):
        r = self.con_permiso("ia.mejorar", self.IA)
        self.assertTrue(r["ok"])
        self.assertTrue(r["datos"]["vigilar"])
        unidad, argv, props = self.sis.lanzadas[0]
        self.assertEqual(unidad, "markai-ia-mejorar")
        self.assertEqual(argv, ["/usr/bin/python3", "-I", "/usr/lib/markai/ia", "mejorar", self.IA["archivo"]])
        self.assertIn("RuntimeDirectoryPreserve=yes", props)
        r = self.con_permiso("ia.mejorar", self.IA)   # otra vez mientras baja: no lanza otra
        self.assertTrue(r["ok"])
        self.assertEqual(len(self.sis.lanzadas), 1)

    def test_nombres_raros_no(self):
        for malo in ("../../etc/passwd", "a b", "x;rm -rf /", "", 5):
            with self.subTest(malo=malo):
                ficha, r = self.brazo.permiso(self.yo(), "ia.mejorar", json.dumps({"archivo": malo}))
                self.assertIsNone(ficha)
        ficha, r = self.brazo.permiso(self.yo(), "ia.mejorar", json.dumps({**self.IA, "url": "http://malo"}))
        self.assertIsNone(ficha)

    def test_solo_la_version_nueva_de_cada_nivel(self):
        """Revisión pre-ISO 17/11: «ia mejorar» aceptaba cualquier IA de la lista, también una versión vieja (que al
        instalarse podía sustituir a la nueva). Solo la primera versión de cada nivel (equipo.VERSIONES[n][0])."""
        for vieja in ("Qwen3.5-35B-A3B-UD-IQ4_XS", "Qwen9-1B", "Qwen3.6-35B-A3B-UD-IQ4_XS.gguf"):
            with self.subTest(vieja=vieja):
                ficha, r = self.brazo.permiso(self.yo(), "ia.mejorar", json.dumps({"archivo": vieja}))
                self.assertIsNone(ficha)

    def test_la_lista_es_la_de_equipo(self):
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "nucleo"))
        import equipo
        self.assertEqual(reglas.IAS_ACTUALES, {v[0] for v in equipo.VERSIONES.values()})

    def test_cancelar(self):
        r = self.hacer("ia.cancelar", {})
        self.assertTrue(r["ok"])
        self.assertTrue(r["datos"]["nada"])
        self.sis.activas.add("markai-ia-mejorar")
        self.sis.salidas[("systemctl", "stop", "--no-block", "markai-ia-mejorar.service")] = (0, "")
        r = self.hacer("ia.cancelar", {})
        self.assertTrue(r["ok"])
        self.assertIn(["systemctl", "stop", "--no-block", "markai-ia-mejorar.service"], self.sis.ordenes)

    def test_con_la_pantalla_bloqueada_no(self):
        r = self.hacer("ia.cancelar", {}, llamador=self.yo(bloqueada=True))
        self.assertFalse(r["ok"])
        ficha, r = self.brazo.permiso(self.yo(bloqueada=True), "ia.mejorar", json.dumps(self.IA))
        self.assertIsNone(ficha)


class PruebaRegistro(Base):
    def test_todo_queda_apuntado_sin_secretos(self):
        ficha, _ = self.brazo.permiso(self.yo(), "paquete.instalar", '{"nombre": "cowsay"}')
        self.hacer("paquete.instalar", {"nombre": "cowsay"}, ficha)
        self.hacer("paquete.instalar", {"nombre": "sl"}, "inventada", self.yo(bloqueada=True))
        self.brazo.permiso(self.yo(autorizado=False), "pago.hacer", "{}")
        texto, lineas = self.registro()
        self.assertEqual([(l["metodo"], l["verbo"], l["ok"], l["motivo"]) for l in lineas], [
            ("Permiso", "paquete.instalar", True, ""), ("Hacer", "paquete.instalar", True, ""),
            ("Hacer", "paquete.instalar", False, "bloqueada"), ("Permiso", "pago.hacer", False, "no_existe")])
        self.assertNotIn(ficha, texto)
        self.assertNotIn("inventada", texto)
        self.assertEqual(lineas[1]["paquetes"], ["cowsay"])
        self.assertEqual(lineas[1]["uid"], 1000)
        self.assertEqual(os.stat(self.ruta_registro).st_mode & 0o777, 0o600)



def _servicio_sin_bus():
    """servicio.py sin GLib (en el Mac no hay gi): solo para probar es_el_nucleo."""
    import importlib
    import types
    if "gi" not in sys.modules:
        gi = types.ModuleType("gi")
        gi.require_version = lambda *a: None
        repo = types.ModuleType("gi.repository")
        repo.Gio = repo.GLib = types.SimpleNamespace(Error=Exception)
        gi.repository = repo
        sys.modules["gi"], sys.modules["gi.repository"] = gi, repo
    return importlib.import_module("servicio")


class PruebaElNucleoDeVerdad(unittest.TestCase):
    """Auditoría 22/11 (hallazgo 3): el cgroup lo decide la persona; el brazo mira en /proc que quien llama sea el
    núcleo instalado y nada más."""

    def setUp(self):
        self.servicio = _servicio_sin_bus()
        self.d = pathlib.Path(tempfile.mkdtemp(prefix="markai-proc-"))
        self.python = self.d / "python3.14"
        self.python.write_text("")
        self.otro = self.d / "malo"
        self.otro.write_text("")
        for pid in ("100", "1"):
            (self.d / pid / "ns").mkdir(parents=True)
            for ns, n in (("mnt", 41), ("user", 37), ("pid", 36)):
                os.symlink(f"{ns}:[40265318{n}]", self.d / pid / "ns" / ns)
        self.poner()

    def poner(self, argv=None, uid=1000, tracer=0, cargado=(), exe=None):
        base = self.d / "100"
        argv = self.servicio.NUCLEO_ORDEN if argv is None else argv
        (base / "cmdline").write_bytes(b"".join(a.encode() + b"\0" for a in argv))
        (base / "status").write_text(f"Name:\tpython3\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\nTracerPid:\t{tracer}\n")
        lineas = ["5555-6666 r-xp 00000000 08:01 12 /usr/bin/python3.14",
                  "7777-8888 r-xp 00000000 08:01 13 /usr/lib/x86_64-linux-gnu/libc.so.6",
                  "7777-8888 r--p 00000000 08:01 14 /home/ana/.cache/datos.bin",   # datos (sin «x»): no cuentan
                  "9999-aaaa rw-p 00000000 00:00 0 [heap]",
                  "bbbb-cccc r-xp 00000000 08:01 15 /usr/lib/x86_64-linux-gnu/libssl.so.3 (deleted)",
                  *(f"dddd-eeee r-xp 00000000 08:01 16 {r}" for r in cargado)]
        (base / "maps").write_text("\n".join(lineas) + "\n")
        if (base / "exe").is_symlink():
            (base / "exe").unlink()
        os.symlink(exe or self.python, base / "exe")

    def mirar(self, seguro=True):
        def programa_seguro(ruta):
            return seguro and not ruta.startswith("/home/")
        return self.servicio.es_el_nucleo(100, 1000, 1, proc=str(self.d), python=str(self.python),
                                          programa_seguro=programa_seguro)

    def test_el_nucleo_instalado_pasa(self):
        self.assertEqual(self.mirar(), (True, ""))

    def test_lo_que_no_es_el_nucleo(self):
        orden = list(self.servicio.NUCLEO_ORDEN)
        casos = {
            "orden": dict(argv=["/usr/bin/python3", "/home/ana/malo.py"]),
            "sin -s -E (paquetes de ~/.local)": dict(argv=[orden[0], orden[-1]]),
            "otra persona": dict(uid=1001),
            "depurado": dict(tracer=4321),
            "otro ejecutable": dict(exe=self.otro),
            "LD_PRELOAD": dict(cargado=("/home/ana/x.so",)),
            "módulos de GIO": dict(cargado=("/home/ana/gio/libmalo.so",)),
            "conversor de glibc borrado en casa": dict(cargado=("/home/ana/gconv/X.so (deleted)",)),
        }
        for nombre, cambio in casos.items():
            with self.subTest(nombre):
                self.poner(**cambio)
                self.assertFalse(self.mirar()[0], nombre)
        self.poner()
        self.assertFalse(self.mirar(seguro=False)[0], "programa que la persona puede cambiar")

    def test_dentro_de_otro_espacio_de_nombres(self):
        """bwrap/unshare: el mismo python y la misma orden, pero con otros archivos delante."""
        os.unlink(self.d / "100" / "ns" / "mnt")
        os.symlink("mnt:[4026532999]", self.d / "100" / "ns" / "mnt")
        self.assertEqual(self.mirar(), (False, "ns mnt"))

    def test_python_actualizado_mientras_corre(self):
        """Tras un parche de python, el núcleo que ya corría usa el de antes (borrado): sigue valiendo."""
        borrado = self.d / "viejo"
        borrado.write_text("")
        self.poner(exe=borrado)
        self.assertFalse(self.mirar()[0])
        (self.d / "100" / "exe").unlink()
        os.symlink(f"{os.path.realpath(self.python)} (deleted)", self.d / "100" / "exe")
        real = os.stat
        with unittest.mock.patch.object(self.servicio.os, "stat",
                                        lambda r, **k: os.lstat(r) if str(r).endswith("/exe") else real(r, **k)):
            self.assertEqual(self.mirar(), (True, ""))

    def test_sin_poder_mirar_no_pasa(self):
        (self.d / "100" / "maps").unlink()   # sin CAP_SYS_PTRACE no se puede leer: entonces no
        self.assertFalse(self.mirar()[0])

    def test_la_orden_es_la_de_la_unidad(self):
        raiz = pathlib.Path(__file__).resolve().parents[2]
        unidad = (raiz / "v3/sistema/markai-nucleo.service").read_text()
        self.assertIn("ExecStart=" + " ".join(self.servicio.NUCLEO_ORDEN) + "\n", unidad)
        brazo = (raiz / "v3/brazo/instalar/markai-brazo.service").read_text()
        self.assertRegex(brazo, r"(?m)^CapabilityBoundingSet=CAP_SYS_PTRACE$")
        self.assertRegex(brazo, r"(?m)^ReadOnlyPaths=/proc$", "revisión 22/11 (B2): /proc/PID/mem nunca escribible")
        self.assertNotRegex(brazo, r"(?m)^SystemCallFilter=.*@debug")


class PruebaFoto(Base):
    """JC 24/11: la foto del sistema antes de un cambio grande y «vuelve como estaba» (con el «sí» al plan exacto)."""

    def test_argumentos_estrictos(self):
        self.assertEqual(reglas.leer_args("foto.ver", "{}"), {})
        self.assertEqual(reglas.leer_args("foto.ver", '{"tipo": "controladores"}'), {"tipo": "controladores"})
        self.assertEqual(reglas.leer_args("foto.volver", '{"foto": "20261124-153000-ab12", "plan": "0123456789abcdef"}'),
                         {"foto": "20261124-153000-ab12", "plan": "0123456789abcdef"})
        self.assertEqual(reglas.leer_args("red.celular", '{"conexion": "Casa", "subred": "192.168.1.0/24", "boton": true}'),
                         {"conexion": "Casa", "subred": "192.168.1.0/24", "boton": True})
        for verbo, malos in [("foto.ver", ['{"tipo": "todo"}', '{"tipo": "x", "y": 1}']),
                             ("foto.tomar", ['{}', '{"motivo": ""}', json.dumps({"motivo": "x" * 81}),
                                             '{"motivo": "a\\nb"}', '{"motivo": "ok", "tipo": "markai"}']),
                             ("foto.volver", ['{"foto": "../../etc", "plan": "0123456789abcdef"}',
                                              '{"foto": "20261124-153000-ab12"}',
                                              '{"foto": "20261124-153000-ab12", "plan": "XYZ"}',
                                              '{"foto": "20261124-153000-ab12", "plan": "0123456789abcdef", "x": 1}']),
                             ("red.celular", ['{"puertos": "1:65535"}', '{}',
                                              '{"conexion": "Casa", "subred": "0.0.0.0/0", "boton": true}',
                                              '{"conexion": "Casa", "subred": "8.8.8.0/24", "boton": true}',
                                              '{"conexion": "Casa", "subred": "10.0.0.0/8", "boton": true}',
                                              '{"conexion": "Casa", "subred": "192.168.1.5/24", "boton": true}',
                                              '{"conexion": "Casa", "subred": "192.168.1.0/24", "boton": false}',
                                              '{"conexion": "", "subred": "192.168.1.0/24"}']),
                             ("red.celular_cerrar", ['{"redes": ["0.0.0.0/0"]}']),
                             ("foto.volver", ['{"foto": "20261124-153000-ab12", "plan": "0123456789abcdef", '
                                              '"boton": "si"}'])]:
            for malo in malos:
                with self.assertRaises(reglas.ArgumentosMalos, msg=f"{verbo} {malo}"):
                    reglas.leer_args(verbo, malo)

    def test_plan_puro(self):
        antes = {"bash": "5.2", "vlc": "3.0", "libx": "1.0", "linux-image-6.1": "6.1"}
        ahora = {"bash": "5.2", "libx": "1.1", "nvidia-driver": "550", "nvidia-dkms": "550", "linux-image-6.2": "6.2",
                 "linux-image-6.1": "6.1", "systemd": "258"}
        plan = reglas.plan_volver(antes, ahora, lambda p, v: (p, v) in {("vlc", "3.0")})
        self.assertEqual(plan["quitar"], ["nvidia-dkms", "nvidia-driver"])
        self.assertEqual(plan["se_quedan"], ["linux-image-6.2", "systemd"], "lo básico nuevo no se quita")
        self.assertEqual(plan["poner"], [["vlc", "3.0"]])
        self.assertEqual(plan["sin_vuelta"], ["libx"], "la versión vieja ya no está: se dice, no se inventa")
        self.assertEqual(reglas.ordenes_plan(plan), ["vlc=3.0", "nvidia-dkms-", "nvidia-driver-"])
        self.assertIn("quito 2 programas (nvidia-dkms, nvidia-driver)", reglas.resumen_plan(plan))
        self.assertIn("1 programa no puede volver", reglas.resumen_plan(plan))
        self.assertEqual(reglas.huella_plan(plan), reglas.huella_plan(json.loads(json.dumps(plan))))
        with self.assertRaises(reglas.ArgumentosMalos):
            reglas.ordenes_plan({"quitar": ["x; rm -rf /"], "poner": [], "bajar": []})
        with self.assertRaises(reglas.ArgumentosMalos):
            reglas.ordenes_plan({"quitar": [], "poner": [["vlc", "1.0 --force"]], "bajar": []})
        # el núcleo, systemd o libc nunca se bajan de versión
        plan = reglas.plan_volver({"libc6": "2.41-11"}, {"libc6": "2.41-12"}, lambda p, v: True)
        self.assertTrue(reglas.plan_vacio(plan))
        self.assertEqual(plan["se_quedan"], ["libc6"])

    def test_controladores_y_actualizar_toman_la_foto_antes(self):
        self.sis.salidas["sb"] = "SecureBoot disabled"
        self.hacer("controladores.revisar", {})
        r = self.con_permiso("controladores.instalar", {"paquetes": ["firmware-realtek"]})
        self.assertTrue(r["ok"], r)
        self.assertEqual([f["tipo"] for f in self.sis.fotos_guardadas], ["controladores"])
        self.assertNotIn("firmware-realtek", self.sis.fotos_guardadas[0]["paquetes"], "la foto es de ANTES")
        self.con_permiso("sistema.actualizar", {})
        self.assertEqual([f["tipo"] for f in self.sis.fotos_guardadas], ["actualizar", "controladores"])

    def test_sin_foto_no_se_toca_nada(self):
        self.sis.foto_falla = True
        self.hacer("controladores.revisar", {})
        r = self.con_permiso("controladores.instalar", {"paquetes": ["firmware-realtek"]})
        self.assertFalse(r["ok"])
        self.assertEqual(r["motivo"], "sin_foto")
        self.assertEqual(self.sis.tareas, [], "sin la foto, nada de apt")
        r = self.con_permiso("sistema.actualizar", {})
        self.assertEqual(r["motivo"], "sin_foto")
        self.assertEqual([t[:2] for t in self.sis.tareas], [["apt-get", "update"]])

    def _con_foto_de_controladores(self):
        self.sis.salidas["sb"] = "SecureBoot disabled"
        self.hacer("controladores.revisar", {})
        self.assertTrue(self.con_permiso("controladores.instalar", {"paquetes": ["nvidia-driver"]})["ok"])
        return self.hacer("foto.ver", {"tipo": "controladores"})

    def test_ver_y_volver_con_el_plan_exacto(self):
        r = self._con_foto_de_controladores()
        self.assertTrue(r["ok"], r)
        d = r["datos"]
        self.assertIn("quito 2 programas (linux-headers-arm64, nvidia-driver)", r["texto"])
        n_tareas = len(self.sis.tareas)
        # sin el «sí» (ficha), nada
        self.assertEqual(self.hacer("foto.volver", {"foto": d["foto"], "plan": d["plan"]})["motivo"], "sin_ficha")
        # con otro plan (lo que no vio la persona), nada
        r = self.con_permiso("foto.volver", {"foto": d["foto"], "plan": "0" * 16})
        self.assertEqual(r["motivo"], "cambio")
        self.assertEqual(len(self.sis.tareas), n_tareas)
        self.assertTrue(d["boton"], "quita linux-headers (protegido): con el botón")
        r = self.con_permiso("foto.volver", {"foto": d["foto"], "plan": d["plan"]})
        self.assertEqual(r["motivo"], "boton", "con un «sí» hablado, no")
        self.assertEqual(len(self.sis.tareas), n_tareas)
        r = self.con_permiso("foto.volver", {"foto": d["foto"], "plan": d["plan"], "boton": True})
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.sis.tareas[-1][-3:], ["--", "linux-headers-arm64-", "nvidia-driver-"])
        self.assertIn("--allow-downgrades", self.sis.tareas[-1])
        self.assertNotIn("nvidia-driver", self.sis.instalados)
        self.assertEqual(self.sis.fotos_guardadas[0]["tipo"], "volver", "la vuelta también se puede deshacer")
        # mirar otra vez: ya no hay nada que volver
        self.assertTrue(self.hacer("foto.ver", {"tipo": "controladores"})["datos"].get("nada"))

    def test_volver_no_quita_de_mas(self):
        d = self._con_foto_de_controladores()["datos"]
        self.sis.arrastra = ["kate"]   # apt quitaría también algo que ya estaba en la foto
        r = self.con_permiso("foto.volver", {"foto": d["foto"], "plan": d["plan"], "boton": True})
        self.assertEqual(r["motivo"], "cambio", "lo que vio la persona ya no es lo que haría apt")
        r = self.hacer("foto.ver", {"tipo": "controladores"})
        self.assertTrue(r["datos"]["nada"])
        self.assertIn("quitar otros programas que ya estaban en ella (kate)", r["texto"])
        self.assertIn("nvidia-driver", self.sis.instalados)

    def test_lo_que_pone_de_mas_se_ve_y_entra_en_la_huella(self):
        self.sis.salidas["sb"] = "SecureBoot disabled"
        self.hacer("controladores.revisar", {})
        self.assertTrue(self.con_permiso("controladores.instalar", {"paquetes": ["nvidia-driver"]})["ok"])
        self.sis.de_mas = ["libkate-extra"]
        r = self.hacer("foto.ver", {"tipo": "controladores"})
        self.assertIn("para eso apt pone además 1 (libkate-extra)", r["texto"])
        d = r["datos"]
        self.sis.de_mas = ["libkate-extra", "otra-cosa"]   # apt ya no pondría lo mismo: no se hace
        r = self.con_permiso("foto.volver", {"foto": d["foto"], "plan": d["plan"], "boton": True})
        self.assertEqual(r["motivo"], "cambio")

    def test_seguridad_y_arranque_se_quedan_y_bajar_pide_boton(self):
        antes = {"firefox": "120", "openssh-server": "9.6p1-1", "ufw": "0.36", "libfoo": "1.0", "vlc": "3.0"}
        ahora = {"firefox": "121", "openssh-server": "9.6p1-2", "ufw": "0.36", "libfoo": "1.0", "vlc": "3.0",
                 "apparmor": "4.0", "unattended-upgrades": "2.9", "grub-efi-amd64": "2.12", "pipewire": "1.0",
                 "nvidia-driver": "550"}
        plan = reglas.plan_volver(antes, ahora, lambda p, v: True, base={"pipewire"})
        self.assertEqual(plan["se_quedan"], ["apparmor", "grub-efi-amd64", "unattended-upgrades", "openssh-server"])
        self.assertEqual(plan["quitar"], ["nvidia-driver", "pipewire"])
        self.assertEqual(plan["bajar"], [["firefox", "120"]])
        self.assertTrue(plan["boton"], "bajar firefox (un parche) y quitar lo del sistema: con el botón")
        self.assertIn("Lo de seguridad y arranque (apparmor, unattended-upgrades, openssh-server)",
                      reglas.resumen_plan(plan))
        # quitar solo algo que puso Markai (no protegido ni del sistema) basta con la voz
        plan = reglas.plan_volver({"vlc": "3.0"}, {"vlc": "3.0", "nvidia-driver": "550"}, lambda p, v: True,
                                  base={"pipewire"})
        self.assertFalse(plan["boton"])
        self.assertTrue(reglas.plan_volver({}, {"firmware-realtek": "1"}, lambda p, v: True)["boton"])
        self.assertTrue(reglas.plan_volver({}, {"linux-headers-amd64": "1"}, lambda p, v: True)["boton"])
        for p in ("ufw", "openssh-client", "apparmor", "unattended-upgrades", "linux-image-6.8", "initramfs-tools"):
            plan = reglas.plan_volver({}, {p: "1"}, lambda p, v: True)
            self.assertEqual((plan["quitar"], plan["se_quedan"]), ([], [p]), p)
            plan = reglas.plan_volver({p: "0"}, {p: "1"}, lambda p, v: True)
            self.assertEqual((plan["bajar"], plan["se_quedan"]), ([], [p]), p)

    def test_foto_que_no_existe_y_sin_fotos(self):
        r = self.hacer("foto.ver", {})
        self.assertTrue(r["datos"]["nada"])
        r = self.con_permiso("foto.volver", {"foto": "20200101-000000-abcd", "plan": "0" * 16})
        self.assertEqual(r["motivo"], "no_esta")

    def test_tomar_a_mano(self):
        r = self.con_permiso("foto.tomar", {"motivo": "antes de probar algo"})
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.sis.fotos_guardadas[0]["tipo"], "manual")
        self.assertEqual(self.hacer("foto.tomar", {"motivo": "x"})["motivo"], "sin_ficha")
        # una IA engañada que pide fotos y más fotos: como mucho una a mano por hora
        r = self.con_permiso("foto.tomar", {"motivo": "otra"})
        self.assertTrue(r["ok"])
        self.assertIn("hace menos de una hora", r["texto"])
        self.assertEqual(len(self.sis.fotos_guardadas), 1)
        self.sis.fotos_guardadas[0]["cuando"] = time.time() - 3700
        self.con_permiso("foto.tomar", {"motivo": "otra"})
        self.assertEqual(len(self.sis.fotos_guardadas), 2)

    def test_pantalla_bloqueada(self):
        d = self._con_foto_de_controladores()["datos"]
        ficha, r = self.brazo.permiso(self.yo(bloqueada=True), "foto.volver",
                                      json.dumps({"foto": d["foto"], "plan": d["plan"]}))
        self.assertIsNone(ficha)
        self.assertEqual(r["motivo"], "bloqueada")


class PruebaCortafuegosCelular(Base):
    """KDE Connect (revisión 24/11). Con ufw activo, solo 1714-1764, solo para la subred de la conexión de ahora, con
    el botón y nunca en una red pública; cerrar quita lo que se abrió (y lo de la primera versión); sin ufw, nada."""
    ARGS = {"conexion": "Casa", "subred": "192.168.1.0/24", "boton": True}

    def activo(self):
        self.sis.archivos.update({"/etc/ufw/ufw.conf": "# ufw\nENABLED=yes\nLOGLEVEL=low\n", "/usr/sbin/ufw": ""})

    def test_sin_cortafuegos_no_toca_nada(self):
        r = self.con_permiso("red.celular", self.ARGS)
        self.assertTrue(r["ok"])
        self.assertFalse(r["datos"]["cortafuegos"])
        self.assertEqual(self.sis.tareas, [])

    def test_con_ufw_activo_solo_la_subred_de_ahora_y_con_el_boton(self):
        self.activo()
        self.assertEqual(self.hacer("red.celular", self.ARGS)["motivo"], "sin_ficha")
        sin_boton = {k: v for k, v in self.ARGS.items() if k != "boton"}
        self.assertEqual(self.con_permiso("red.celular", sin_boton)["motivo"], "boton", "con la voz, no")
        r = self.con_permiso("red.celular", self.ARGS)
        self.assertTrue(r["ok"], r)
        self.assertIn("1714 a 1764", r["texto"])
        self.assertIn("«Casa» (192.168.1.0/24)", r["texto"])
        self.assertEqual(len(self.sis.tareas), 2)
        for t in self.sis.tareas:
            self.assertEqual(t[:3], ["/usr/sbin/ufw", "allow", "proto"])
            self.assertEqual(t[5], "192.168.1.0/24")
            self.assertEqual(t[t.index("port") + 1], "1714:1764")
        self.assertEqual(self.sis.guardado["celular"], {"redes": ["192.168.1.0/24"]})

    def test_otra_red_o_red_publica_no(self):
        self.activo()
        self.sis.red = {"conexion": "Café", "subredes": ["192.168.1.0/24"], "zona": ""}
        self.assertEqual(self.con_permiso("red.celular", self.ARGS)["motivo"], "cambio", "la persona vio «Casa»")
        self.sis.red = {"conexion": "Casa", "subredes": ["10.0.0.0/24"], "zona": ""}
        self.assertEqual(self.con_permiso("red.celular", self.ARGS)["motivo"], "cambio")
        self.sis.red = {"conexion": "Casa", "subredes": ["192.168.1.0/24"], "zona": "public"}
        self.assertEqual(self.con_permiso("red.celular", self.ARGS)["motivo"], "publica")
        self.sis.red = None
        self.assertEqual(self.con_permiso("red.celular", self.ARGS)["motivo"], "cambio")
        self.assertEqual(self.sis.tareas, [])

    def test_cerrar_quita_lo_abierto_y_lo_de_antes(self):
        self.activo()
        self.con_permiso("red.celular", self.ARGS)
        self.sis.tareas.clear()
        r = self.hacer("red.celular_cerrar", {})   # sin ficha: solo quita
        self.assertTrue(r["ok"], r)
        self.assertTrue(all(t[:3] == ["/usr/sbin/ufw", "delete", "allow"] for t in self.sis.tareas))
        borradas = {(t[4], t[6]) for t in self.sis.tareas}
        self.assertEqual(borradas, {(p, r) for p in ("tcp", "udp")
                                    for r in ("192.168.1.0/24", "192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")})
        self.assertEqual(self.sis.guardado["celular"], {"redes": []})
        self.assertEqual(self.brazo.hacer(self.yo(bloqueada=True), "red.celular_cerrar", "{}")["motivo"], "bloqueada")


class PruebaCortafuegosEquipos(PruebaCortafuegosCelular):
    """JC 25/11: «mis cosas en todos mis equipos» (Syncthing): igual que el celular, con sus puertos (22000-22099 tcp y
    udp, 21027/udp) y nunca para cualquier sitio."""

    def test_con_ufw_activo_solo_la_subred_de_ahora_y_con_el_boton(self):
        self.activo()
        self.assertEqual(self.hacer("red.equipos", self.ARGS)["motivo"], "sin_ficha")
        sin_boton = {k: v for k, v in self.ARGS.items() if k != "boton"}
        self.assertEqual(self.con_permiso("red.equipos", sin_boton)["motivo"], "boton", "con la voz, no")
        r = self.con_permiso("red.equipos", self.ARGS)
        self.assertTrue(r["ok"], r)
        self.assertIn("«Casa» (192.168.1.0/24)", r["texto"])
        abiertas = {(t[3], t[t.index("port") + 1]) for t in self.sis.tareas}
        self.assertEqual(abiertas, {("tcp", "22000:22099"), ("udp", "22000:22099"), ("udp", "21027")})
        self.assertTrue(all(t[5] == "192.168.1.0/24" and t[1] == "allow" for t in self.sis.tareas))
        self.assertEqual(self.sis.guardado["equipos"], {"redes": ["192.168.1.0/24"]})
        self.assertNotIn("celular", self.sis.guardado)

    def test_otra_red_o_red_publica_no(self):
        self.activo()
        self.sis.red = {"conexion": "Casa", "subredes": ["192.168.1.0/24"], "zona": "public"}
        self.assertEqual(self.con_permiso("red.equipos", self.ARGS)["motivo"], "publica")
        self.sis.red = {"conexion": "Café", "subredes": ["192.168.1.0/24"], "zona": ""}
        self.assertEqual(self.con_permiso("red.equipos", self.ARGS)["motivo"], "cambio")
        self.assertEqual(self.sis.tareas, [])
        with self.assertRaises(reglas.ArgumentosMalos):   # nunca «desde cualquier sitio»
            reglas.leer_args("red.equipos", '{"conexion": "Casa", "subred": "0.0.0.0/0", "boton": true}')

    def test_cerrar_quita_lo_abierto_y_lo_de_antes(self):
        self.activo()
        self.con_permiso("red.equipos", self.ARGS)
        self.sis.tareas.clear()
        r = self.hacer("red.equipos_cerrar", {})
        self.assertTrue(r["ok"], r)
        self.assertEqual(len(self.sis.tareas), 3)
        self.assertTrue(all(t[:3] == ["/usr/sbin/ufw", "delete", "allow"] for t in self.sis.tareas))
        self.assertEqual(self.sis.guardado["equipos"], {"redes": []})

    def test_sin_cortafuegos_no_toca_nada(self):
        r = self.con_permiso("red.equipos", self.ARGS)
        self.assertTrue(r["ok"])
        self.assertEqual(self.sis.tareas, [])


class PruebaFotoDeVerdad(unittest.TestCase):
    """La foto con archivos de verdad (sistema.tomar_foto, la que usa también markai-actualizar)."""

    def setUp(self):
        import sistema
        self.sistema = sistema
        self.d = pathlib.Path(tempfile.mkdtemp(prefix="markai-foto-"))
        self.etc = self.d / "etc"
        (self.etc / "apt").mkdir(parents=True)
        (self.etc / "apt" / "sources.list").write_text("deb http://archive.ubuntu.com/ubuntu resolute main\n")
        (self.etc / "hostname").write_text("asus\n")
        os.symlink("/etc/passwd", self.etc / "enlace")
        self.salida = "bash\t5.2-1\tii \nvlc\t3.0\tii \nviejo\t1\trc \nlibx:i386\t1.0\tii \n"

    def correr(self, argv, espera=30):
        if argv[0] == "dpkg-query":
            return 0, self.salida
        if argv[0] == "apt-mark":
            return 0, "vlc\n"
        return None, ""

    def test_tomar_listar_y_leer(self):
        base = self.d / "fotos"
        id_ = self.sistema.tomar_foto(base, "markai", "la actualización 24/11", self.correr, libre_min=0)
        self.assertRegex(id_, reglas.ID_FOTO)
        self.assertEqual(self.sistema.paquetes_de_foto(base, id_), {"bash": "5.2-1", "vlc": "3.0", "libx:i386": "1.0"})
        info = self.sistema.fotos_de(base)[0]
        self.assertEqual((info["tipo"], info["motivo"], info["paquetes"]), ("markai", "la actualización 24/11", 3))
        self.assertEqual(oct((base / id_).stat().st_mode & 0o777), "0o700")
        # sin copia de /etc (secretos: shadow, claves del wifi, llaves de ssh) y la de las fotos de antes se borra
        self.assertEqual(sorted(x.name for x in (base / id_).iterdir()), ["info.json", "manuales.txt", "paquetes.tsv"])
        vieja = base / "20261101-120000-ab12"
        vieja.mkdir()
        (vieja / "info.json").write_text('{"tipo": "controladores", "motivo": "x", "cuando": 1, "paquetes": 1}')
        (vieja / "etc.tar.gz").write_bytes(b"secretos")
        self.sistema.tomar_foto(base, "manual", "otra", self.correr, libre_min=0)
        self.assertFalse((vieja / "etc.tar.gz").exists())
        self.assertTrue((vieja / "info.json").exists(), "la foto sigue; solo se va la copia de /etc")

    def test_el_orden_no_depende_del_reloj(self):
        base = self.d / "fotos"
        a = self.sistema.tomar_foto(base, "controladores", "a", self.correr, libre_min=0, ahora=1795000000)
        b = self.sistema.tomar_foto(base, "manual", "b", self.correr, libre_min=0, ahora=1700000000)   # reloj atrasado
        self.assertEqual([f["id"] for f in self.sistema.fotos_de(base)], [b, a], "la última tomada va primero")
        self.assertTrue(b.startswith("20231114-"), "hora UTC en el id")

    def test_las_fotos_a_mano_no_echan_a_las_automaticas(self):
        base = self.d / "fotos"
        ctrl = self.sistema.tomar_foto(base, "controladores", "c", self.correr, libre_min=0, ahora=1795000000)
        act = self.sistema.tomar_foto(base, "actualizar", "a", self.correr, libre_min=0, ahora=1795000001)
        manuales = [self.sistema.tomar_foto(base, "manual", f"m{i}", self.correr, libre_min=0, ahora=1795000002 + i)
                    for i in range(8)]
        ids = [f["id"] for f in self.sistema.fotos_de(base)]
        self.assertEqual(len(ids), 5)
        self.assertIn(ctrl, ids)
        self.assertIn(act, ids)
        self.assertEqual(ids[:3], manuales[::-1][:3])

    def test_solo_las_cinco_ultimas_y_a_medias_no_cuenta(self):
        base = self.d / "fotos"
        hechas = [self.sistema.tomar_foto(base, "manual", f"n{i}", self.correr, libre_min=0,
                                          ahora=1795000000 + i) for i in range(7)]
        self.assertEqual([f["id"] for f in self.sistema.fotos_de(base)], hechas[::-1][:5])
        (base / "20991231-235959-ffff").mkdir()   # sin info.json: a medias
        self.assertEqual(len(self.sistema.fotos_de(base)), 5)

    def test_sin_disco_o_sin_dpkg_no_hay_foto(self):
        base = self.d / "fotos"
        self.assertIsNone(self.sistema.tomar_foto(base, "manual", "x", self.correr, libre_min=10 ** 18))
        self.assertIsNone(self.sistema.tomar_foto(base, "manual", "x", lambda a, e=30: (None, ""), libre_min=0))
        self.assertEqual(self.sistema.fotos_de(base), [])

    def test_la_orden_para_markai_actualizar(self):
        r = subprocess.run([sys.executable, "-I", str(pathlib.Path(self.sistema.__file__)), "foto", "borrar", "x"],
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0, "solo los tipos de la lista")


class PruebaFotoSinVuelta(Base):
    def test_versiones_que_ya_no_estan(self):
        """Tras actualizar, las versiones de antes ya no están en las fuentes: se dice, no se promete volver."""
        self.sis.foto_tomar("actualizar", "antes de actualizar el sistema")
        self.sis.fotos_guardadas[0]["paquetes"]["libfoo"] = "0.9"
        r = self.hacer("foto.ver", {"tipo": "actualizar"})
        self.assertTrue(r["datos"]["nada"])
        self.assertIn("ya no están en las fuentes", r["texto"])
        self.sis.en_fuentes.add(("libfoo", "0.9"))
        r = self.hacer("foto.ver", {"tipo": "actualizar"})
        self.assertIn("devuelvo 1 a su versión de antes (libfoo)", r["texto"])
        self.assertTrue(r["datos"]["boton"], "bajar de versión (un parche que se pierde): con el botón")
        r = self.con_permiso("foto.volver", {"foto": r["datos"]["foto"], "plan": r["datos"]["plan"], "boton": True})
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.sis.tareas[-1][-2:], ["--", "libfoo=0.9"])
        self.assertEqual(self.sis.versiones["libfoo"], "0.9")


if __name__ == "__main__":
    unittest.main()
