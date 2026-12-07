# SPDX-License-Identifier: GPL-3.0-or-later
"""Abrir, cerrar y ver programas (revisión 14/11, la familia de «firefox» → «firefox-bin»).

Corre en el Mac sin el sistema: lanzadores de ejemplo copiados de la ISO (Exec y nombres reales) y órdenes falsas.
    python3 -m unittest prueba_programas
"""
import asyncio
import os
import pathlib
import tempfile
import unittest
from unittest import mock

import brazo
import frenos

# Lanzadores como los de la ISO (Ubuntu 26.04 + KDE) y como los de lo que se suele instalar
LANZADORES = {
    "firefox.desktop": "[Desktop Entry]\nType=Application\nName=Firefox\nGenericName=Web Browser\nExec=firefox %u\n"
                       "[Desktop Action new-window]\nName=New Window\nExec=firefox --new-window %u\n",
    "org.kde.kcalc.desktop": "[Desktop Entry]\nType=Application\nName=KCalc\nName[es]=KCalc\n"
                             "GenericName[es]=Calculadora científica\nExec=kcalc\n",
    "org.kde.dolphin.desktop": "[Desktop Entry]\nType=Application\nName=Dolphin\nGenericName[es]=Gestor de archivos\n"
                               "Exec=dolphin %u\n",
    "org.kde.bluedevilsendfile.desktop": "[Desktop Entry]\nType=Application\nName=Bluetooth File Transfer\n"
                                         "Name[es]=Transferencia de archivos por Bluetooth\nExec=bluedevil-sendfile -k %u\n",
    "systemsettings.desktop": "[Desktop Entry]\nType=Application\nName[es]=Preferencias del sistema\n"
                              "GenericName[es]=Preferencias del sistema\nExec=systemsettings\nOnlyShowIn=KDE;\n",
    "kdesystemsettings.desktop": "[Desktop Entry]\nType=Application\nName[es]=Preferencias del sistema de KDE\n"
                                 "Exec=systemsettings\nNotShowIn=KDE;\n",
    "org.kde.kinfocenter.desktop": "[Desktop Entry]\nType=Application\nName[es]=Centro de información\n"
                                   "Exec=kinfocenter\nOnlyShowIn=KDE;\n",
    "org.kde.okular.desktop": "[Desktop Entry]\nType=Application\nName[es]=Okular\nGenericName[es]=Visor de documentos\n"
                              "Exec=okular %U\n",
    "org.kde.plasma-systemmonitor.desktop": "[Desktop Entry]\nType=Application\nName[es]=Monitor del sistema\n"
                                            "Exec=plasma-systemmonitor\n",
    "org.kde.khelpcenter.desktop": "[Desktop Entry]\nType=Application\nName[es]=Centro de ayuda\nExec=khelpcenter %u\n"
                                   "OnlyShowIn=KDE;\n",
    "markai.desktop": "[Desktop Entry]\nType=Application\nName=Markai\nExec=/usr/bin/markai-cara --alternar\n"
                      "Keywords=asistente;agente;ayuda;markai;\n",
    "org.kde.qrca.desktop": "#!/usr/bin/env xdg-open\n[Desktop Entry]\nName=Qrca\nGenericName[es]=Escáner de códigos "
                            "de barras\nExec=qrca\nType=Application\n",
    "org.kde.konsole.desktop": "[Desktop Entry]\nType=Application\nName=Konsole\nExec=konsole\n"
                               "Categories=Qt;KDE;System;TerminalEmulator;\n",
    "org.kde.kate.desktop": "[Desktop Entry]\nType=Application\nName[es]=Kate\nGenericName[es]=Editor de texto avanzado\n"
                            "Exec=kate -b %U\n",
    "libreoffice-startcenter.desktop": "[Desktop Entry]\nType=Application\nName=LibreOffice\nExec=libreoffice %U\n",
    "libreoffice-writer.desktop": "[Desktop Entry]\nType=Application\nName=LibreOffice Writer\n"
                                  "GenericName[es]=Procesador de textos\nExec=libreoffice --writer %U\n",
    "libreoffice-calc.desktop": "[Desktop Entry]\nType=Application\nName=LibreOffice Calc\n"
                                "GenericName[es]=Hoja de cálculo\nExec=libreoffice --calc %U\n",
    "audacity.desktop": "[Desktop Entry]\nType=Application\nName=Audacity\nExec=env UBUNTU_MENUPROXY=0 audacity %F\n",
    "gimp.desktop": "[Desktop Entry]\nType=Application\nName=GNU Image Manipulation Program\nName[es]=GIMP\n"
                    "Exec=gimp-3.0 %U\n",
    "raro.desktop": "[Desktop Entry]\nType=Application\nName=Raro\nExec=\"/opt/Mi Programa/raro-bin\" --x %f\n",
    "guionpy.desktop": "[Desktop Entry]\nType=Application\nName=Guion\nExec=python3 /opt/guion/app.py\n",
    "escritorio.desktop": "[Desktop Entry]\nType=Application\nName=Escritorio roto\nExec=plasmashell --replace\n",
}
FLATPAK = {
    "org.mozilla.Thunderbird.desktop":
        "[Desktop Entry]\nType=Application\nName=Thunderbird\nGenericName[es]=Cliente de correo\n"
        "Exec=/usr/bin/flatpak run --branch=stable --arch=x86_64 --command=thunderbird --file-forwarding "
        "org.mozilla.Thunderbird @@u %u @@\nX-Flatpak=org.mozilla.Thunderbird\n",
    "org.videolan.VLC.desktop":
        "[Desktop Entry]\nType=Application\nName=VLC media player\nGenericName[es]=Reproductor multimedia\n"
        "Exec=/usr/bin/flatpak run --branch=stable --arch=x86_64 --command=/app/bin/vlc --file-forwarding "
        "org.videolan.VLC --started-from-file @@u %U @@\n",
}


class Base(unittest.TestCase):
    def setUp(self):
        self.sistema = pathlib.Path(tempfile.mkdtemp())
        self.flathub = pathlib.Path(tempfile.mkdtemp())
        for carpeta, lanzadores in ((self.sistema, LANZADORES), (self.flathub, FLATPAK)):
            for nombre, texto in lanzadores.items():
                (carpeta / nombre).write_text(texto)
        for parche in (mock.patch.object(frenos, "CARPETAS_PROGRAMAS", [self.sistema, self.flathub]),
                       mock.patch.object(frenos, "ESCRITORIO", {"kde"}),
                       mock.patch.object(brazo.platform, "system", return_value="Linux"),
                       mock.patch.object(brazo.asyncio, "sleep", mock.AsyncMock())):
            parche.start()
            self.addCleanup(parche.stop)
        self.b = brazo.BrazoSesion()


class Nombres(Base):
    """Lo que dice la persona → el lanzador correcto."""

    def test_nombres_en_espanol(self):
        casos = {"navegador": "firefox.desktop", "el navegador": "firefox.desktop",
                 "la calculadora": "org.kde.kcalc.desktop",
                 # antes: la transferencia por Bluetooth
                 "archivos": "org.kde.dolphin.desktop", "carpetas": "org.kde.dolphin.desktop",
                 "explorador de archivos": "org.kde.dolphin.desktop",
                 # antes: nada, o las preferencias de otro escritorio
                 "ajustes": "systemsettings.desktop", "configuración": "systemsettings.desktop",
                 "los ajustes del sistema": "systemsettings.desktop", "preferencias": "systemsettings.desktop",
                 "pdf": "org.kde.okular.desktop", "visor de pdf": "org.kde.okular.desktop",
                 "administrador de tareas": "org.kde.plasma-systemmonitor.desktop",
                 "información del sistema": "org.kde.kinfocenter.desktop",
                 # antes: la ventana de Markai (que se escondía)
                 "ayuda": "org.kde.khelpcenter.desktop", "la ayuda": "org.kde.khelpcenter.desktop",
                 # antes: invisible (el lanzador empieza con «#!/usr/bin/env xdg-open»)
                 "qr": "org.kde.qrca.desktop",
                 "word": "libreoffice-writer.desktop", "excel": "libreoffice-calc.desktop",
                 "correo": "org.mozilla.Thunderbird.desktop", "thunderbird": "org.mozilla.Thunderbird.desktop",
                 "vlc": "org.videolan.VLC.desktop", "gimp": "gimp.desktop"}
        for dicho, lanzador in casos.items():
            self.assertEqual(frenos.programa_instalado(dicho), lanzador, dicho)

    def test_lo_que_no_se_abre(self):
        for dicho in ("terminal", "konsole", "la consola", "markai", "Markai", "programa inventado"):
            self.assertIsNone(frenos.programa_instalado(dicho), dicho)

    def test_lanzador_con_comentarios_delante(self):
        campos = frenos.campos_lanzador("# SPDX\n#!/x\n\n[Desktop Entry]\nName=A\nExec=a\n[Desktop Action b]\nExec=b\n")
        self.assertEqual((campos["Name"], campos["Exec"]), ("A", "a"))


class Procesos(Base):
    """Cómo se llama de verdad lo que arranca cada lanzador."""

    def test_nombres_reales(self):
        P = brazo.BrazoSesion._proceso
        self.assertEqual(P("firefox.desktop"), (None, ["firefox-bin", "firefox"]))
        self.assertEqual(P("org.kde.kcalc.desktop"), (None, ["kcalc"]))
        self.assertEqual(P("libreoffice-calc.desktop")[1][0], "soffice.bin")
        self.assertEqual(P("audacity.desktop"), (None, ["audacity"]))          # antes: «env» → no se cerraba
        self.assertEqual(P("raro.desktop"), (None, ["raro-bin"]))              # ruta entre comillas
        self.assertEqual(P("gimp.desktop"), (None, ["gimp-3.0"]))
        self.assertEqual(P("org.mozilla.Thunderbird.desktop"), ("org.mozilla.Thunderbird", []))
        self.assertEqual(P("org.videolan.VLC.desktop"), ("org.videolan.VLC", []))   # sin X-Flatpak
        self.assertEqual(brazo.BrazoSesion._ejecutable("firefox.desktop"), "firefox-bin")

    def test_nunca_un_nombre_generico(self):
        P = brazo.BrazoSesion._proceso
        self.assertEqual(P("guionpy.desktop"), (None, []))      # «pkill python3» mataría a Markai
        self.assertEqual(P("escritorio.desktop"), (None, []))   # el escritorio no se cierra por nombre
        self.assertEqual(P("markai.desktop"), (None, []))

    def test_guion_que_salta_a_otro_programa(self):
        guion = self.sistema / "lanzar-correo"
        guion.write_text("#!/bin/sh\nexport X=1\nexec /usr/lib/correo/correo-bin \"$@\"\n")
        (self.sistema / "correo.desktop").write_text(f"[Desktop Entry]\nType=Application\nName=Correo\nExec={guion}\n")
        self.assertEqual(brazo.BrazoSesion._proceso("correo.desktop"), (None, ["lanzar-correo", "correo-bin"]))
        guion.write_text("#!/bin/sh\nexec python3 /opt/x.py\n")   # el salto a un intérprete no cuenta
        self.assertEqual(brazo.BrazoSesion._proceso("correo.desktop"), (None, ["lanzar-correo"]))


class Ordenes:
    """Un sistema falso: qué procesos hay vivos, qué flatpaks, y qué órdenes llegaron."""

    def __init__(self, vivos=(), flatpaks=None, terco=False):
        self.vivos, self.flatpaks, self.terco, self.llamadas = set(vivos), dict(flatpaks or {}), terco, []

    async def __call__(self, *argv, **_):
        self.llamadas.append(argv)
        if argv[0] == "pkill" and "-x" in argv:
            nombre = argv[-1]
            if nombre not in self.vivos:
                return 1, ""
            if not self.terco:
                self.vivos.discard(nombre)
            return 0, ""
        if argv[0] == "pkill" and "-P" in argv:
            pid = int(argv[-1])
            self.flatpaks = {a: p for a, p in self.flatpaks.items() if p != pid}
            return 0, ""
        if argv[0] == "pgrep":
            return (0, "1") if argv[-1] in self.vivos else (1, "")
        if argv[:2] == ("flatpak", "ps"):
            return 0, "".join(f"{p}\t{a}\n" for a, p in self.flatpaks.items())
        if argv[0] == "ps":
            return 0, "\n".join(self.vivos)
        if argv[0] == "gtk-launch":
            self.vivos.add({"firefox": "firefox-bin"}.get(argv[1], argv[1]))
            return 0, ""
        return 0, ""


class Cerrar(Base):
    def cerrar(self, ordenes, nombre):
        with mock.patch.object(brazo, "_orden", ordenes):
            return asyncio.run(self.b._apps_cerrar(nombre=nombre))

    def test_cierra_youtube_con_firefox_abierto(self):
        o = Ordenes(vivos={"firefox-bin", "Isolated Web Co"})
        r = self.cerrar(o, "YouTube")
        self.assertEqual(r["texto"], "Listo, cerré el navegador.")
        self.assertNotIn("firefox-bin", o.vivos)

    def test_firefox_que_se_llama_firefox(self):   # el de snap u otra fuente
        r = self.cerrar(Ordenes(vivos={"firefox"}), "navegador")
        self.assertEqual(r["texto"], "Listo, cerré el navegador.")

    def test_no_dice_listo_si_sigue_abierto(self):
        r = self.cerrar(Ordenes(vivos={"kate"}, terco=True), "kate")
        self.assertNotIn("Listo", r["texto"])
        self.assertIn("sigue abierto", r["texto"])

    def test_no_abierto(self):
        r = self.cerrar(Ordenes(vivos={"kcalc"}), "navegador")
        self.assertIn("No veo abierta", r["texto"])

    def test_calc_avisa_que_cierra_todo_libreoffice(self):
        o = Ordenes(vivos={"soffice.bin"})
        r = self.cerrar(o, "excel")
        self.assertIn("LibreOffice (con todos sus documentos abiertos)", r["texto"])
        self.assertTrue(r["texto"].startswith("Listo"))

    def test_solo_cierra_su_programa(self):
        o = Ordenes(vivos={"kcalc", "dolphin", "firefox-bin", "plasmashell"})
        self.cerrar(o, "la calculadora")
        self.assertEqual(o.vivos, {"dolphin", "firefox-bin", "plasmashell"})
        pkills = [a for a in o.llamadas if a[0] == "pkill"]
        self.assertTrue(all(a[-1] == "kcalc" and str(os.getuid()) in a for a in pkills), pkills)

    def test_sin_nombre_seguro_no_mata_nada(self):
        o = Ordenes(vivos={"python3", "plasmashell"})
        r = self.cerrar(o, "guion")
        self.assertIn("ciérralo con la ✕", r["texto"])
        self.assertFalse([a for a in o.llamadas if a[0] == "pkill"])

    def test_flatpak_se_cierra(self):
        # antes: «No sé cerrar Thunderbird desde aquí» (Exec=flatpak run …)
        o = Ordenes(flatpaks={"org.mozilla.Thunderbird": 4242, "org.videolan.VLC": 5151})
        with mock.patch.object(brazo.BrazoSesion, "_proceso_mio", staticmethod(lambda pid: "bwrap")):
            r = self.cerrar(o, "thunderbird")
        self.assertEqual(r["texto"], "Listo, cerré thunderbird.")
        self.assertEqual(o.flatpaks, {"org.videolan.VLC": 5151})   # VLC sigue
        self.assertIn(("pkill", "-TERM", "-u", str(os.getuid()), "-P", "4242"), o.llamadas)

    def test_flatpak_sin_sandbox(self):
        o = Ordenes(flatpaks={"org.mozilla.Thunderbird": 4242})
        with mock.patch.object(brazo.BrazoSesion, "_proceso_mio", staticmethod(lambda pid: "thunderbird")), \
                mock.patch.object(brazo.os, "kill") as matar:
            self.cerrar(o, "thunderbird")
        matar.assert_called_once_with(4242, brazo.signal.SIGTERM)

    def test_flatpak_no_abierto(self):
        r = self.cerrar(Ordenes(), "vlc")
        self.assertIn("No veo abierta", r["texto"])

    def test_flatpak_de_otra_persona_no(self):
        o = Ordenes(flatpaks={"org.mozilla.Thunderbird": 4242})
        with mock.patch.object(brazo.BrazoSesion, "_proceso_mio", staticmethod(lambda pid: None)):
            r = self.cerrar(o, "thunderbird")
        self.assertFalse([a for a in o.llamadas if a[0] == "pkill"])
        self.assertNotIn("Listo", r["texto"])


class AbrirYVer(Base):
    def test_abrir_firefox_comprueba_firefox_bin(self):
        o = Ordenes()
        with mock.patch.object(brazo, "_orden", o):
            r = asyncio.run(self.b._apps_abrir(nombre="navegador"))
        self.assertEqual(r["texto"], "Listo, ya puedes usar navegador.")
        self.assertIn(("pgrep", "-u", str(os.getuid()), "-x", "firefox-bin"), o.llamadas)

    def test_abrir_flatpak_comprueba_flatpak(self):
        o = Ordenes(flatpaks={"org.mozilla.Thunderbird": 7})
        with mock.patch.object(brazo, "_orden", o):
            r = asyncio.run(self.b._apps_abrir(nombre="correo"))
        self.assertTrue(r["texto"].startswith("Listo"), r)

    def test_lista_sin_repetidos_y_con_flatpak(self):
        o = Ordenes(vivos={"firefox-bin", "Isolated Web Co", "soffice.bin", "systemsettings", "plasmashell"},
                    flatpaks={"org.mozilla.Thunderbird": 7})
        with mock.patch.object(brazo, "_orden", o):
            r = asyncio.run(self.b._apps_listar())
        texto = r["texto"]
        for nombre in ("Firefox", "LibreOffice", "Preferencias del sistema", "Thunderbird"):
            self.assertIn(nombre, texto)
        self.assertEqual(texto.count("LibreOffice"), 1, texto)
        self.assertNotIn("de KDE", texto)          # el lanzador de otro escritorio
        self.assertNotIn("Markai", texto)


if __name__ == "__main__":
    unittest.main()
