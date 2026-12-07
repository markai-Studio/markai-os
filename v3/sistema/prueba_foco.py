# SPDX-License-Identifier: GPL-3.0-or-later
"""foco · «un clic fuera cierra la barra» con la barra de antes del 24/11 (v3/sistema/foco).
La lógica sola; el guion de KWin con un doble de KWin en JavaScript (si hay node); y todo por D-Bus con una KWin y una
barra falsas en un bus propio (si hay python3-gi y dbus-run-session: la VM de compilar).
    python3 -m unittest v3/sistema/prueba_foco.py"""
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

AQUI = pathlib.Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
ARCHIVO = AQUI / "foco"


def cargar():
    cargador = importlib.machinery.SourceFileLoader("foco_prueba", str(ARCHIVO))
    spec = importlib.util.spec_from_loader("foco_prueba", cargador)
    m = importlib.util.module_from_spec(spec)
    cargador.exec_module(m)
    return m


foco = cargar()


class Reloj:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class Decide(unittest.TestCase):
    def test_solo_con_la_barra_abierta_y_pasado_el_segundo_y_medio(self):
        r = Reloj()
        f = foco.Foco(r)
        self.assertFalse(f.toca_recoger("4242", 1000), "cerrada: nada")
        f.abierta(True)
        r.t += 1.0
        self.assertFalse(f.toca_recoger("4242", 1000), "el clic que la abre no cuenta")
        f.abierta(True)   # la barra repite «Abierta(true)»: no vuelve a empezar la cuenta
        r.t += 0.6
        self.assertTrue(f.toca_recoger("4242", 1000))
        self.assertFalse(f.toca_recoger("1000", 1000), "la propia barra, el panel o el modo agente")
        self.assertFalse(f.toca_recoger("4242", None), "sin saber cuál es la barra, no se toca")
        f.abierta(False)
        self.assertFalse(f.toca_recoger("4242", 1000))

    def test_con_la_barra_nueva_no_hace_falta(self):
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-foco-"))
        self.addCleanup(shutil.rmtree, d, True)
        (d / "nueva").write_bytes(b"\x7fELF...OtraVentana\x00...")
        (d / "vieja").write_bytes(b"\x7fELF...Ocultar\x00Alternar\x00...")
        self.assertTrue(foco.la_cara_ya_lo_hace(str(d / "nueva")))
        self.assertFalse(foco.la_cara_ya_lo_hace(str(d / "vieja")))
        self.assertTrue(foco.la_cara_ya_lo_hace(str(d / "no-esta")), "sin barra, nada que vigilar")
        unidad = (AQUI / "markai-foco.service").read_text()
        self.assertIn("ExecCondition=/bin/sh -c '! grep -qa OtraVentana /usr/lib/markai/v3/cara/markai-cara'", unidad)
        for programa, esperado in ((d / "nueva", 1), (d / "vieja", 0)):
            r = subprocess.run(["/bin/sh", "-c", f"! grep -qa OtraVentana {programa}"])
            self.assertEqual(r.returncode, esperado)

    def test_la_barra_nueva_usa_el_mismo_nombre_de_guion(self):
        """Nunca dos guiones del foco: el mismo nombre que la barra nueva (que quita el de ese nombre al cargar)."""
        cpp = (RAIZ / "v3/cara/main.cpp").read_text()
        self.assertIn(f'const QString nombre = QStringLiteral("{foco.NOMBRE}");', cpp)
        self.assertIn('Q_SCRIPTABLE void OtraVentana(', cpp, "lo que busca la unidad para saber si es la barra nueva")

    def test_el_guion_no_lleva_texto_de_fuera(self):
        self.assertIn('callDBus(":1.42", "/Foco", "org.markai.Foco", "OtraVentana", String(w.pid));',
                      foco.guion(":1.42"))
        for raro in ('org.x"); evil("', ":1.2\n", "", "org.markai.Foco"):
            with self.assertRaises(ValueError):
                foco.guion(raro)
        self.assertNotIn("caption", foco.GUION, "ni títulos de ventanas")
        self.assertNotIn("resourceClass", foco.GUION)


@unittest.skipUnless(shutil.which("node"), "hace falta node para el doble de KWin")
class GuionEnKWinFalsa(unittest.TestCase):
    def test_avisa_con_el_pid_y_nada_mas(self):
        doble = textwrap.dedent("""
            const llamadas = [];
            let alActivar = null;
            const workspace = { windowActivated: { connect: f => { alActivar = f; } } };
            function callDBus(...a) { llamadas.push(a); }
            %s
            alActivar(null);
            alActivar({ pid: 4242, caption: "Banco - contraseña", resourceClass: "firefox" });
            console.log(JSON.stringify(llamadas));
        """) % foco.guion(":1.7")
        r = subprocess.run(["node", "-e", doble], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), [[":1.7", "/Foco", "org.markai.Foco", "OtraVentana", "4242"]])


def hay_bus():
    if not shutil.which("dbus-run-session"):
        return False
    r = subprocess.run([sys.executable, "-c", "import gi; gi.require_version('Gio', '2.0'); "
                        "from gi.repository import Gio"], capture_output=True)
    return r.returncode == 0


# Corre dentro de dbus-run-session: una KWin falsa (carga el guion, y al «activar» una ventana hace la llamada que
# escribe el guion, como KWin) y una barra falsa (Abierta, Ocultar). Imprime lo que pasó en JSON.
ESCENA = r'''
import json, os, re, subprocess, sys, time
import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

FOCO, PROGRAMA_CARA, RUNTIME = sys.argv[1:4]
direccion = os.environ["DBUS_SESSION_BUS_ADDRESS"]

def conexion():
    return Gio.DBusConnection.new_for_address_sync(direccion, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
        | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)

def pedir_nombre(c, nombre):
    c.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "RequestName",
                GLib.Variant("(su)", (nombre, 4)), None, Gio.DBusCallFlags.NONE, 2000, None)

def bucle(segundos):
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        GLib.MainContext.default().iteration(False) or time.sleep(0.01)

res = {"cargas": 0, "ocultar": 0, "ejecutados": 0}
guiones = {}

KWIN_XML = """<node><interface name="org.kde.kwin.Scripting">
<method name="loadScript"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="i" direction="out"/></method>
<method name="unloadScript"><arg type="s" direction="in"/><arg type="b" direction="out"/></method>
</interface><interface name="org.kde.kwin.Script"><method name="run"/></interface></node>"""
CARA_XML = """<node><interface name="org.markai.Cara"><method name="Ocultar"/>
<signal name="Abierta"><arg type="b"/></signal></interface></node>"""
ki = Gio.DBusNodeInfo.new_for_xml(KWIN_XML)

def kwin_llamada(c, remitente, ruta, interfaz, metodo, p, inv):
    if metodo == "loadScript":
        archivo, nombre = p.unpack()
        res["cargas"] += 1
        guiones[nombre] = open(archivo).read()
        inv.return_value(GLib.Variant("(i)", (res["cargas"],)))
    elif metodo == "unloadScript":
        inv.return_value(GLib.Variant("(b)", (guiones.pop(p.unpack()[0], None) is not None,)))
    elif metodo == "run":
        res["ejecutados"] += 1
        inv.return_value(None)

def nueva_kwin():
    c = conexion()
    c.register_object("/Scripting", ki.interfaces[0], kwin_llamada, None, None)
    for n in range(1, 6):
        c.register_object(f"/Scripting/Script{n}", ki.interfaces[1], kwin_llamada, None, None)
    pedir_nombre(c, "org.kde.KWin")
    return c

def cara_llamada(c, remitente, ruta, interfaz, metodo, p, inv):
    res["ocultar"] += 1
    inv.return_value(None)

kwin = nueva_kwin()
cara = conexion()
cara.register_object("/Cara", Gio.DBusNodeInfo.new_for_xml(CARA_XML).interfaces[0], cara_llamada, None, None)
pedir_nombre(cara, "org.markai.Cara")

def abierta(si):
    cara.emit_signal(None, "/Cara", "org.markai.Cara", "Abierta", GLib.Variant("(b)", (si,)))
    bucle(0.2)

def activar(pid, quien=None):
    """Como KWin: corre lo que dice el guion (callDBus) desde la conexión de KWin."""
    texto = guiones["markai-cara-foco"]
    m = re.search(r'callDBus\("([^"]+)", "([^"]+)", "([^"]+)", "([^"]+)", String\(w\.pid\)\);', texto)
    (quien or kwin).call_sync(m[1], m[2], m[3], m[4], GLib.Variant("(s)", (str(pid),)), None,
                              Gio.DBusCallFlags.NONE, 2000, None)
    bucle(0.3)

codigo = ("import importlib.machinery, importlib.util, sys; c = importlib.machinery.SourceFileLoader('f', sys.argv[1]); "
          "s = importlib.util.spec_from_loader('f', c); m = importlib.util.module_from_spec(s); c.exec_module(m); "
          "m.CARA = sys.argv[2]; sys.exit(m.main())")
ayudante = subprocess.Popen([sys.executable, "-I", "-c", codigo, FOCO, PROGRAMA_CARA],
                            env={**os.environ, "XDG_RUNTIME_DIR": RUNTIME},
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
fin = time.monotonic() + 10
while res["ejecutados"] < 1 and time.monotonic() < fin and ayudante.poll() is None:
    bucle(0.05)
if ayudante.poll() is not None:
    res["salio"] = ayudante.returncode
    res["dijo"] = ayudante.stdout.read()
    print(json.dumps(res)); sys.exit(0)
res["guion"] = guiones.get("markai-cara-foco", "")
res["permisos_guion"] = oct(os.stat(os.path.join(RUNTIME, "markai-cara-foco.js")).st_mode & 0o777)
pasos = []
activar(4242); pasos.append(("cerrada", res["ocultar"]))
abierta(True); activar(4242); pasos.append(("recien_abierta", res["ocultar"]))
bucle(1.5)
activar(os.getpid()); pasos.append(("la_propia_barra", res["ocultar"]))
activar(4242); pasos.append(("otra_ventana", res["ocultar"]))
abierta(False); activar(4242); pasos.append(("ya_cerrada", res["ocultar"]))
abierta(True); bucle(1.6)
activar(4242, quien=conexion()); pasos.append(("no_es_kwin", res["ocultar"]))
# KWin vuelve a arrancar: el guion se carga otra vez y sigue funcionando
kwin.close_sync(None); bucle(0.3)
kwin = nueva_kwin(); bucle(1.0)
res["cargas_tras_reinicio"] = res["cargas"]
activar(4242); pasos.append(("tras_reiniciar_kwin", res["ocultar"]))
res["pasos"] = pasos
with open(f"/proc/{ayudante.pid}/status") as f:
    res["memoria_kb"] = int(re.search(r"VmRSS:\s+(\d+)", f.read())[1])
ayudante.terminate(); ayudante.wait(5)
res["dijo"] = ayudante.stdout.read()
print(json.dumps(res))
'''


@unittest.skipUnless(hay_bus(), "hace falta python3-gi y dbus-run-session (la VM de compilar)")
class PorDBus(unittest.TestCase):
    def escena(self, programa_cara):
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-foco-"))
        self.addCleanup(shutil.rmtree, d, True)
        (d / "run").mkdir(mode=0o700)
        (d / "escena.py").write_text(ESCENA)
        (d / "cara").write_bytes(programa_cara)
        r = subprocess.run(["dbus-run-session", "--", sys.executable, str(d / "escena.py"), str(ARCHIVO),
                            str(d / "cara"), str(d / "run")], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout.strip().splitlines()[-1])

    def test_recoge_la_barra_vieja_solo_cuando_toca(self):
        res = self.escena(b"\x7fELF Ocultar Alternar")
        self.assertNotIn("salio", res, res.get("dijo"))
        self.assertEqual(res["pasos"], [["cerrada", 0], ["recien_abierta", 0], ["la_propia_barra", 0],
                                        ["otra_ventana", 1], ["ya_cerrada", 1], ["no_es_kwin", 1],
                                        ["tras_reiniciar_kwin", 2]], res.get("dijo"))
        self.assertEqual(res["cargas_tras_reinicio"], 2, "KWin volvió a arrancar: el guion se carga otra vez")
        self.assertEqual(res["permisos_guion"], "0o600")
        self.assertIn("vigilo el foco", res["dijo"])
        print(f"\n  foco: {res['memoria_kb'] / 1024:.1f} MB de memoria", file=sys.stderr)

    def test_con_la_barra_nueva_se_sale(self):
        res = self.escena(b"\x7fELF OtraVentana Ocultar")
        self.assertEqual(res.get("salio"), 0)
        self.assertEqual(res["cargas"], 0, "no toca KWin: la barra nueva carga su guion")


class LlegaAlEquipo(unittest.TestCase):
    def test_va_en_la_iso_en_la_actualizacion_y_su_deshacer(self):
        montar = (RAIZ / "sistema/montar-sistema.sh").read_text()
        self.assertRegex(montar, r'v3/sistema/\{[a-z,]*foco[a-z,]*\} "\$V3/sistema/"')
        self.assertIn("markai-foco.service", montar.split("UNIDADES=", 1)[1].split("\n", 1)[0])
        hacer = (RAIZ / "sistema/actualizacion/hacer-actualizacion.sh").read_text()
        self.assertRegex(hacer, r'v3/sistema/\{[a-z,.]*foco[a-z,.]*\} "\$C/sistema/"')
        self.assertIn('"$T/v3/sistema/markai-foco.service" "$C/usuario/"', hacer)
        plantilla = (RAIZ / "sistema/actualizacion/plantilla.sh").read_text()
        self.assertIn('install -m 755 "$C/sistema/foco" "$V3/sistema/" || return 1', plantilla)
        self.assertIn("systemctl --global enable markai-foco.service", plantilla)
        deshacer = plantilla.split("--deshacer ]]; then", 1)[1].split("\nfi\n", 1)[0]
        self.assertIn("markai-foco.service", deshacer)
        self.assertIn("usr/lib/systemd/user/markai-foco.service",
                      plantilla.split('RUTAS_SISTEMA="', 1)[1].split('"', 1)[0].split())


if __name__ == "__main__":
    unittest.main()
