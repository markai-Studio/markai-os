# SPDX-License-Identifier: GPL-3.0-or-later
"""JC 03/12 («estas cosas requieren varios caminos»): desinstalar también con el ratón. Preferencias › Aplicaciones
(markai-aplicaciones.desktop → aplicaciones → núcleo → AplicacionesAjustes.qml), el clic derecho del inicio y el del
dock. Nada de la pantalla quita: todo pide {tipo:"apps.quitar"} al núcleo (frenos y brazo, como la voz). El
comportamiento del núcleo: v3/nucleo/prueba_desinstalar_a_mano.py.
    cd v3/sistema && python3 -m unittest prueba_aplicaciones"""
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import re
import socket
import tempfile
import threading
import unittest

AQUI = pathlib.Path(__file__).resolve().parent
V3 = AQUI.parent
RAIZ = V3.parent
QML = V3 / "cara" / "qml"


def leer(p):
    return pathlib.Path(p).read_text()


def leer_es(p):
    """El QML como lo ve una persona en español: los textos van envueltos en T.t("…") (idioma-en) y aquí se desenvuelven."""
    return re.sub(r'T\.t\(("(?:[^"\\]|\\.)*")\)', r"\1", leer(p))


def ayudante():
    cargador = importlib.machinery.SourceFileLoader("aplicaciones_ayudante", str(AQUI / "aplicaciones"))
    spec = importlib.util.spec_from_loader("aplicaciones_ayudante", cargador)
    m = importlib.util.module_from_spec(spec)
    cargador.exec_module(m)
    return m


class Ayudante(unittest.TestCase):
    def test_solo_abre_la_ventana(self):
        a = ayudante()
        self.assertEqual(a.marcar(["markai-aplicaciones:md.obsidian.Obsidian"]), "md.obsidian.Obsidian")
        self.assertEqual(a.marcar(["markai-aplicaciones:gimp.desktop"]), "gimp")
        for raro in (["markai-aplicaciones:a b;rm -rf ~"], ["markai-aplicaciones:%2E%2E%2F"], ["x" * 400], []):
            self.assertEqual(a.marcar(raro), "", raro)
        texto = leer(AQUI / "aplicaciones")
        self.assertNotIn("apps.quitar", texto)       # nunca pide quitar: solo abre la ventana
        self.assertNotIn("subprocess", texto)
        self.assertTrue(os.access(AQUI / "aplicaciones", os.X_OK))

    def test_manda_lo_justo_al_nucleo(self):
        a = ayudante()
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, "n.sock")
            servidor = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            servidor.bind(ruta)
            servidor.listen(1)
            recibido = []

            def atender():
                c, _ = servidor.accept()
                datos = b""
                while datos.count(b"\n") < 2:
                    datos += c.recv(4096)
                recibido.extend(json.loads(l) for l in datos.decode().splitlines())
                c.sendall(b'{"tipo": "listo"}\n')
                c.close()
            hilo = threading.Thread(target=atender)
            hilo.start()
            os.environ["MARKAI_NUCLEO"] = ruta
            try:
                a.main(["markai-aplicaciones:org.videolan.VLC"])
            finally:
                os.environ.pop("MARKAI_NUCLEO", None)
            hilo.join(5)
            servidor.close()
        self.assertEqual(recibido, [{"tipo": "hola", "soy": "aplicaciones"},
                                    {"tipo": "aplicaciones.abre", "marcar": "org.videolan.VLC"}])


class Lanzadores(unittest.TestCase):
    def test_preferencias(self):
        d = leer(AQUI / "markai-aplicaciones.desktop")
        self.assertIn("X-KDE-ServiceTypes=SystemSettingsExternalApp", d)
        self.assertIn("Name[es]=Aplicaciones", d)
        self.assertIn("X-KDE-System-Settings-Parent-Category=applications", d)
        self.assertIn("Exec=/usr/bin/python3 /usr/lib/markai/v3/sistema/aplicaciones\n", d)

    def test_desde_el_dock(self):
        d = leer(AQUI / "markai-aplicaciones-abrir.desktop")
        self.assertIn("MimeType=x-scheme-handler/markai-aplicaciones;", d)
        self.assertIn("NoDisplay=true", d)
        self.assertIn("Exec=/usr/bin/python3 /usr/lib/markai/v3/sistema/aplicaciones %u", d)


class Pantallas(unittest.TestCase):
    def test_ventana_de_preferencias(self):
        v = leer(QML / "AplicacionesAjustes.qml")
        self.assertIn("transientParent: null", v)    # ventana propia (VM 02/12, como los protectores)
        self.assertIn('puente.enviar({ tipo: "apps.quitar", app: id })', v)
        self.assertEqual(len(re.findall(r"puente\.enviar\(", v)), 1)   # no manda nada más
        self.assertNotIn("Process", v)
        cara = leer(QML / "Cara.qml")
        self.assertIn('if (m.tipo !== "aplicaciones.ajustes") return', cara)
        self.assertIn('source: "AplicacionesAjustes.qml"', cara)
        self.assertIn("active: v.aplicacionesAbierta", cara)   # cerrada, no existe

    def test_inicio(self):
        i = leer(QML / "Inicio.qml")
        self.assertIn('puente.enviar({ tipo: "apps.quitables.pide" })', i)
        self.assertIn('puente.enviar({ tipo: "apps.quitar", app: idDe(app) })', i)
        self.assertIn('visible: celda.alDock === 1 && celda.quitable', i)   # solo en las que puso la persona
        self.assertEqual(i.count("quitable: w.quitable(modelData); onDesinstalar: w.desinstalar(app)"), 3)

    def test_dock(self):
        d = leer_es(V3 / "dock" / "qml" / "Dock.qml")
        self.assertIn('op.push({ t: "Desinstalar…", a: "desinstalar" })', d)
        self.assertIn('Qt.openUrlExternally("markai-aplicaciones:" + id)', d)
        self.assertNotIn("apps.quitar", d)            # el dock solo abre la ventana
        cpp = leer(V3 / "dock" / "main.cpp")
        self.assertNotIn("apps.quitar", cpp)          # main.cpp sin tocar (binarios ya compilados)


class Envio(unittest.TestCase):
    def test_iso_y_actualizacion(self):
        montar = leer(RAIZ / "sistema/montar-sistema.sh")
        hacer = leer(RAIZ / "sistema/actualizacion/hacer-actualizacion.sh")
        plantilla = leer(RAIZ / "sistema/actualizacion/plantilla.sh")
        modulo = "/usr/share/plasma/systemsettings/externalmodules/markai-aplicaciones.desktop"
        abrir = "/usr/share/applications/markai-aplicaciones-abrir.desktop"
        self.assertIn('install -m 755 "$ORIGEN/v3/sistema/aplicaciones" "$V3/sistema/"', montar)
        self.assertIn(f'install -D -m 644 "$ORIGEN/v3/sistema/markai-aplicaciones.desktop" {modulo}', montar)
        self.assertIn(f'"$ORIGEN/v3/sistema/markai-aplicaciones-abrir.desktop" {abrir}', montar)
        self.assertIn('"$T/v3/sistema/aplicaciones" "$T/v3/sistema/markai-aplicaciones.desktop" '
                      '"$T/v3/sistema/markai-aplicaciones-abrir.desktop" "$C/sistema/"', hacer)
        self.assertIn('install -m 755 "$C/sistema/aplicaciones" "$V3/sistema/" || return 1', plantilla)
        self.assertIn(f'install -D -m 644 "$C/sistema/markai-aplicaciones.desktop" {modulo} || return 1', plantilla)
        self.assertIn(f'install -D -m 644 "$C/sistema/markai-aplicaciones-abrir.desktop" {abrir} || return 1', plantilla)
        rutas = re.search(r'^RUTAS_SISTEMA="([^"]*)"', plantilla, re.M).group(1).split()
        self.assertIn(modulo.lstrip("/"), rutas)      # --deshacer los quita
        self.assertIn(abrir.lstrip("/"), rutas)
        # el núcleo (aplicaciones.py) y la ventana van con los comodines de siempre (nucleo/*.py, cara/qml/*.qml)
        self.assertIn('install -m 644 "$C"/nucleo/*.py "$V3/nucleo/"', plantilla)
        self.assertIn('cp "$T"/v3/cara/qml/*.qml "$T"/v3/cara/qml/*.js "$C/cara/"', hacer)


if __name__ == "__main__":
    unittest.main()
