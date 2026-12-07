# SPDX-License-Identifier: GPL-3.0-or-later
"""El terminal (Konsole) de vidrio (JC 02/12: la barra de título era de vidrio y el centro, donde se escribe, opaco):
perfiles y esquemas (opacidad y desenfoque según los efectos), lectura con contraste ≥ 7:1 sobre el peor fondo que deja
pasar el vidrio, perfil por defecto de todo el equipo, efectos lo sigue al aspecto sin pisar el perfil de la persona,
ISO y actualización firmada (con --deshacer).
    python3 -m unittest v3/sistema/prueba_konsole.py"""
import importlib.machinery
import importlib.util
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

RAIZ = pathlib.Path(__file__).resolve().parents[2]
TEMA = RAIZ / "sistema" / "debian" / "tema"


def cargar(nombre, ruta):
    cargador = importlib.machinery.SourceFileLoader(nombre, str(ruta))
    spec = importlib.util.spec_from_loader(nombre, cargador)
    m = importlib.util.module_from_spec(spec)
    cargador.exec_module(m)
    return m


efectos = cargar("efectos_konsole", RAIZ / "sistema" / "efectos")


def lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luz(rgb):
    r, g, b = (lin(x / 255) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste(a, b):
    la, lb = sorted((luz(a), luz(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def sobre(tinte, alfa, fondo):
    return tuple(alfa * t + (1 - alfa) * f for t, f in zip(tinte, fondo))


def leer_esquema(ruta):
    """{grupo: {clave: valor}} de un .colorscheme o .profile."""
    d, g = {}, None
    for linea in ruta.read_text().splitlines():
        if linea.startswith("["):
            g = linea.strip()[1:-1]
            d[g] = {}
        elif "=" in linea and g:
            k, v = linea.split("=", 1)
            d[g][k] = v
    return d


def color(esq, grupo):
    return tuple(int(x) for x in esq[grupo]["Color"].split(","))


class Perfiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sal = pathlib.Path(tempfile.mkdtemp(prefix="markai-konsole-"))
        subprocess.run([sys.executable, str(TEMA / "konsole" / "generar.py"), str(cls.sal)], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.sal, True)

    NOMBRES = {"Markai": ("oscuro", "completos"), "MarkaiLigero": ("oscuro", "ligeros"),
               "MarkaiClaro": ("claro", "completos"), "MarkaiClaroLigero": ("claro", "ligeros")}

    def test_cuatro_perfiles_con_su_esquema(self):
        for n, (aspecto, fx) in self.NOMBRES.items():
            perfil = leer_esquema(self.sal / "perfiles" / f"{n}.profile")
            self.assertEqual(perfil["Appearance"]["ColorScheme"], n)
            self.assertEqual(perfil["General"]["Name"], n)
            self.assertEqual(perfil["General"].get("Hidden"), None if n == "Markai" else "true",
                             "solo «Markai» sale en el menú de perfiles")
            self.assertTrue((self.sal / "esquemas" / f"{n}.colorscheme").exists())

    def test_opacidad_y_desenfoque_segun_los_efectos(self):
        """Completos: velo al 80 % con desenfoque. Ligeros: 93 % y sin desenfoque (se come la CPU)."""
        for n, (aspecto, fx) in self.NOMBRES.items():
            g = leer_esquema(self.sal / "esquemas" / f"{n}.colorscheme")["General"]
            self.assertEqual(g["Opacity"], "0.80" if fx == "completos" else "0.93", n)
            self.assertEqual(g["Blur"], "true" if fx == "completos" else "false", n)

    def test_los_colores_son_los_de_markai(self):
        o = leer_esquema(self.sal / "esquemas" / "Markai.colorscheme")
        self.assertEqual(color(o, "Background"), (10, 13, 23), "el tinte azul noche de Markai.colors")
        self.assertEqual(color(o, "Foreground"), (242, 244, 247), "el texto de Markai.colors")
        c = leer_esquema(self.sal / "esquemas" / "MarkaiClaro.colorscheme")
        self.assertEqual(color(c, "Background"), (250, 251, 254), "el blanco frío de MarkaiClaro.colors")
        for nombre, esquema in (("Markai.colors", o), ("MarkaiClaro.colors", c)):
            texto = (TEMA / "colores" / nombre).read_text()
            m = re.search(r"\[Colors:Window\]\n(?:.*\n)*?BackgroundNormal=(\d+),(\d+),(\d+)", texto)
            if nombre == "Markai.colors":   # el tinte del vidrio es el de la barra de título (Header), no el de Window
                m = re.search(r"\[Colors:Header\]\n(?:.*\n)*?BackgroundNormal=(\d+),(\d+),(\d+)", texto)
            self.assertEqual(tuple(int(x) for x in m.groups()), color(esquema, "Background"), nombre)

    def test_se_lee_con_contraste_7_sobre_el_peor_fondo(self):
        """Detrás del vidrio puede haber una ventana blanca (peor caso del oscuro) o negra (peor del claro)."""
        for n, (aspecto, fx) in self.NOMBRES.items():
            esq = leer_esquema(self.sal / "esquemas" / f"{n}.colorscheme")
            alfa = float(esq["General"]["Opacity"])
            peor = (255, 255, 255) if aspecto == "oscuro" else (0, 0, 0)
            fondo = sobre(color(esq, "Background"), alfa, peor)
            fondo_i = sobre(color(esq, "BackgroundIntense"), alfa, peor)
            lista = [("Foreground", fondo), ("ForegroundIntense", fondo_i)]
            lista += [(f"Color{i}", fondo) for i in range(8)] + [(f"Color{i}Intense", fondo_i) for i in range(8)]
            for grupo, f in lista:
                c = contraste(color(esq, grupo), f)
                self.assertGreaterEqual(c, 7.0, f"{n} {grupo} {color(esq, grupo)} sobre {tuple(round(x) for x in f)}: {c:.2f}")
            # y sobre el fondo del propio esquema, sin nada detrás (lo normal), aún más
            self.assertGreaterEqual(contraste(color(esq, "Foreground"), color(esq, "Background")), 12)

    def test_licencia(self):
        self.assertTrue((TEMA / "konsole" / "generar.py").read_text().startswith(
            "#!/usr/bin/env python3\n# SPDX-License-Identifier: GPL-3.0-or-later"))


class EfectosSigueAlAspecto(unittest.TestCase):
    def setUp(self):
        self.cfg = pathlib.Path(tempfile.mkdtemp(prefix="markai-konsole-cfg-"))
        self.xdg = pathlib.Path(tempfile.mkdtemp(prefix="markai-konsole-xdg-"))
        self.perfiles = pathlib.Path(tempfile.mkdtemp(prefix="markai-konsole-perfiles-"))
        for d in (self.cfg, self.xdg, self.perfiles):
            self.addCleanup(shutil.rmtree, d, True)
        for n in efectos.KONSOLE.values():
            (self.perfiles / n).write_text("[General]\n")
        (self.xdg / "konsolerc").write_text("[Desktop Entry]\nDefaultProfile=Markai.profile\n")
        e = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.cfg), "XDG_CONFIG_DIRS": str(self.xdg),
                                         "MARKAI_PERFILES_KONSOLE": str(self.perfiles)})
        e.start()
        self.addCleanup(e.stop)
        self.kdeglobals = self.cfg / "kdeglobals"

    def aspecto(self, esquema):
        self.kdeglobals.write_text(f"[General]\nColorScheme={esquema}\n")

    def perfil(self):
        try:
            return efectos.valor_ini((self.cfg / "konsolerc").read_text(), "Desktop Entry", "DefaultProfile")
        except OSError:
            return ""

    def test_oscuro_completos_es_el_del_equipo_y_no_escribe(self):
        self.aspecto("Markai")
        self.assertFalse(efectos.konsole_segun_aspecto("completos"))
        self.assertFalse((self.cfg / "konsolerc").exists())

    def test_sigue_claro_oscuro_y_los_efectos(self):
        self.aspecto("MarkaiClaro")
        self.assertTrue(efectos.konsole_segun_aspecto("completos"))
        self.assertEqual(self.perfil(), "MarkaiClaro.profile")
        self.assertFalse(efectos.konsole_segun_aspecto("completos"), "ya estaba: no vuelve a escribir")
        efectos.konsole_segun_aspecto("ligeros")
        self.assertEqual(self.perfil(), "MarkaiClaroLigero.profile")
        self.aspecto("Markai")
        efectos.konsole_segun_aspecto("ligeros")
        self.assertEqual(self.perfil(), "MarkaiLigero.profile")
        efectos.konsole_segun_aspecto("completos")
        self.assertEqual(self.perfil(), "Markai.profile")

    def test_el_perfil_de_la_persona_se_respeta(self):
        self.aspecto("MarkaiClaro")
        (self.cfg / "konsolerc").write_text("[Desktop Entry]\nDefaultProfile=Mio.profile\n\n[Otro]\nx=1\n")
        self.assertFalse(efectos.konsole_segun_aspecto("completos"))
        self.assertEqual(self.perfil(), "Mio.profile")
        self.assertFalse(efectos.quitar_konsole(), "deshacer tampoco lo toca")
        self.assertEqual(self.perfil(), "Mio.profile")

    def test_otras_claves_de_konsolerc_se_quedan_y_deshacer_quita_solo_el_nuestro(self):
        self.aspecto("MarkaiClaro")
        (self.cfg / "konsolerc").write_text("[MainWindow]\nHeight=500\n")
        efectos.konsole_segun_aspecto("completos")
        self.assertIn("Height=500", (self.cfg / "konsolerc").read_text())
        self.assertTrue(efectos.quitar_konsole())
        self.assertEqual(self.perfil(), "")
        self.assertIn("Height=500", (self.cfg / "konsolerc").read_text())

    def test_sin_perfiles_o_sin_vidrio_no_hace_nada(self):
        self.aspecto("MarkaiClaro")
        (self.perfiles / "MarkaiClaro.profile").unlink()
        self.assertFalse(efectos.konsole_segun_aspecto("completos"))
        (self.perfiles / "MarkaiClaro.profile").write_text("[General]\n")
        (self.cfg / efectos.SIN_VIDRIO).write_text("x\n")
        self.assertFalse(efectos.konsole_segun_aspecto("completos"))
        self.assertEqual(self.perfil(), "")

    def test_deshacer_vidrio_quita_el_perfil_puesto(self):
        self.aspecto("MarkaiClaro")
        efectos.konsole_segun_aspecto("completos")
        efectos.deshacer_vidrio()
        self.assertEqual(self.perfil(), "")


class EnLaISOYEnLaActualizacion(unittest.TestCase):
    def setUp(self):
        self.crear = (TEMA / "crear-tema.sh").read_text()
        self.plantilla = (RAIZ / "sistema/actualizacion/plantilla.sh").read_text()
        self.hacer = (RAIZ / "sistema/actualizacion/hacer-actualizacion.sh").read_text()
        self.rutas = re.search(r'^RUTAS_SISTEMA="([^"]+)"', self.plantilla, re.M).group(1).split()

    def test_la_iso_lo_monta_y_es_el_perfil_por_defecto(self):
        self.assertIn('python3 "$ORIGEN/konsole/generar.py" "$KONSOLE_TMP"', self.crear)
        self.assertIn("/usr/share/konsole/", self.crear)
        self.assertIn("/etc/xdg/konsolerc <<'KONSOLERC'\n[Desktop Entry]\nDefaultProfile=Markai.profile\nKONSOLERC", self.crear)

    def test_la_actualizacion_lo_pone_con_deshacer(self):
        for n in ("Markai", "MarkaiLigero", "MarkaiClaro", "MarkaiClaroLigero"):
            self.assertIn(f"usr/share/konsole/{n}.profile", self.rutas)
            self.assertIn(f"usr/share/konsole/{n}.colorscheme", self.rutas)
        self.assertIn("etc/xdg/konsolerc", self.rutas)
        self.assertIn('install -D -m 644 "$f" "/usr/share/konsole/${f##*/}" || return 1', self.plantilla)
        self.assertIn("[[ -e /etc/xdg/konsolerc ]] || install -D -m 644 /dev/stdin /etc/xdg/konsolerc", self.plantilla)
        self.assertIn('python3 "$T/sistema/debian/tema/konsole/generar.py" "$C/tema/konsole"', self.hacer)
        self.assertIn("sistema/debian/tema/konsole ", self.hacer, "va en lo que se saca de git")


if __name__ == "__main__":
    unittest.main()
