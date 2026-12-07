# SPDX-License-Identifier: GPL-3.0-or-later
"""El cristal claro de Markai y los iconos propios (JC 30/11: «diseña cristal claro y iconos estilo Markai»): esquema,
Kvantum, estilo de Plasma y aspecto claros; el botón «Claro» de Apariencia; efectos --reponer-vidrio con el claro; los
iconos de Preferencias, equipos, estados, lugares y apps; y que todo se instale (ISO y actualización).
    python3 -m unittest v3/sistema/prueba_claro.py"""
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.dom.minidom
from unittest import mock

RAIZ = pathlib.Path(__file__).resolve().parents[2]
TEMA = RAIZ / "sistema" / "debian" / "tema"
ICONOS = TEMA / "iconos" / "markai"


def cargar(nombre, ruta):
    cargador = importlib.machinery.SourceFileLoader(nombre, str(ruta))
    spec = importlib.util.spec_from_loader(nombre, cargador)
    m = importlib.util.module_from_spec(spec)
    cargador.exec_module(m)
    return m


efectos = cargar("efectos_claro", RAIZ / "sistema" / "efectos")


def luz(rgb):
    def lin(c):
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(x) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste(a, b):
    x, y = sorted((luz(a), luz(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def sobre(tinte, alfa, fondo):
    return tuple(alfa * t + (1 - alfa) * f for t, f in zip(tinte, fondo))


def rgb(texto):
    return tuple(int(x) for x in texto.split(",")[:3])


NEGRO, BLANCO = (0, 0, 0), (255, 255, 255)
TINTE = (250, 251, 254)   # JC 30/11 («demasiado opaco, no cristal»): blanco frío, menos vidrio


def generar(programa, *args):
    sal = pathlib.Path(tempfile.mkdtemp(prefix="markai-claro-"))
    subprocess.run([sys.executable, str(programa), str(sal), *args], check=True)
    return sal


class CristalClaro(unittest.TestCase):

    def test_esquema_y_contraste_aa(self):
        """Texto, secundario y enlaces ≥ 4,5:1 sobre el vidrio claro en el peor caso (una ventana negra detrás) y sobre
        blanco; lo elegido y la barra de título también."""
        colores = (TEMA / "colores" / "MarkaiClaro.colors").read_text()
        v = lambda g, k: efectos.valor_ini(colores, g, k)
        self.assertEqual(v("General", "ColorScheme"), "MarkaiClaro")
        self.assertEqual(v("Colors:Header", "BackgroundNormal"), "250,251,254,143")   # 56 % con desenfoque
        self.assertEqual(v("Colors:Header][Inactive", "BackgroundNormal"), "250,251,254,143")
        self.assertEqual(v("WM", "activeBackground"), "250,251,254,143")
        self.assertEqual(efectos.TITULO_CLARO["completos"], "250,251,254,143")
        self.assertEqual(round(143 / 255, 2), 0.56)
        self.assertIn("236,240,247,189", efectos.TITULO_DE_MARKAI, "el claro de antes se cambia por el de ahora")
        texto, secundario, enlace = rgb(v("Colors:Window", "ForegroundNormal")), rgb(v("Colors:Window", "ForegroundInactive")), \
            rgb(v("Colors:Window", "ForegroundLink"))
        for fondo in (NEGRO, BLANCO):   # el peor caso, el vidrio más fino (menús y barra al 55 %)
            vidrio = sobre(TINTE, 0.55, fondo)
            self.assertGreaterEqual(contraste(texto, vidrio), 5.5, fondo)
            self.assertGreaterEqual(contraste(secundario, vidrio), 4.5, fondo)
            self.assertGreaterEqual(contraste(enlace, vidrio), 4.5, fondo)
            self.assertGreaterEqual(contraste(rgb(v("WM", "inactiveForeground")), vidrio), 4.5, fondo)
        sel = rgb(v("Colors:Selection", "BackgroundNormal"))
        self.assertGreaterEqual(contraste(rgb(v("Colors:Selection", "ForegroundNormal")), sel), 7)
        self.assertGreaterEqual(contraste(texto, rgb(v("Colors:View", "BackgroundNormal"))), 15)
        # el orden que necesita crear-tema.sh (los [Colors:*] seguidos, luego [General] y [WM] al final) y la licencia
        nombres = [n for n, _ in efectos.grupos_ini(colores)[1:]]
        self.assertLess(max(i for i, n in enumerate(nombres) if n.startswith("Colors:")), nombres.index("General"))
        self.assertEqual(nombres[-1], "WM")
        self.assertIn("CC-BY-SA-4.0", colores)

    def test_kvantum_claro(self):
        gen = cargar("kvantum_claro", TEMA / "kvantum" / "generar.py")
        sal = generar(TEMA / "kvantum" / "generar.py")
        self.addCleanup(shutil.rmtree, sal, True)
        for nombre, alfa, desenfoque in (("MarkaiClaro", "0.560", "true"), ("MarkaiClaroLigero", "0.930", "false")):
            conf = (sal / nombre / f"{nombre}.kvconfig").read_text()
            svg = (sal / nombre / f"{nombre}.svg").read_text()
            doc = xml.dom.minidom.parseString(svg)
            ids = {g.getAttribute("id") for g in doc.getElementsByTagName("g")}
            pieza = lambda i: next(g for g in doc.getElementsByTagName("g") if g.getAttribute("id") == i).toxml()
            self.assertIn(f'fill="rgb(250, 251, 254)" fill-opacity="{alfa}"', pieza("window-normal"))
            self.assertIn(f"blurring={desenfoque}", conf)
            self.assertIn("text.color=#0A0D17", conf)
            self.assertIn("highlight.text.color=#0A0D17", conf)
            self.assertIn("highlight.color=#CEDEF7", conf)
            self.assertIn("dark_titlebar=false", conf)
            self.assertNotRegex(conf, r"text\.(?:focus|press|toggle)\.color=#FFFFFF", "en claro, el texto fuerte es oscuro")
            self.assertIn("rgb(45, 107, 214)", pieza("itemview-toggled"), "lo elegido: el azul de Markai")
            for elem in set(re.findall(r"^interior\.element=(\S+)", conf, re.M)):
                self.assertIn(f"{elem}-normal", ids, elem)
            self.assertEqual(len(ids), len(doc.getElementsByTagName("g")), "ningún id repetido")
            self.assertTrue(conf.startswith("# SPDX-License-Identifier: CC-BY-SA-4.0"))
        # contraste dentro de las ventanas (peor caso: negro detrás)
        j = gen.JUEGOS["MarkaiClaro"]
        self.assertLessEqual(max(j["ventana"], j["menu"]), 0.66, "cristal, no opaco (JC 30/11)")
        for alfa in (j["ventana"], j["lectura"], j["campo"], j["menu"]):
            fondo = sobre(TINTE, alfa, NEGRO)
            self.assertGreaterEqual(contraste((10, 13, 23), fondo), 5.5, alfa)
            self.assertGreaterEqual(contraste((30, 35, 48), fondo), 4.5, alfa)
        elegido = sobre((45, 107, 214), 0.20, sobre(TINTE, j["lectura"], NEGRO))
        self.assertGreaterEqual(contraste((10, 13, 23), elegido), 4.5)
        self.assertGreaterEqual(contraste((9, 27, 71), sobre(TINTE, j["menu"], NEGRO)), 4.5)   # enlaces
        # el oscuro, igual que antes (los números de siempre)
        self.assertEqual(gen.JUEGOS["Markai"]["ventana"], 0.68)
        self.assertNotIn("paleta", gen.JUEGOS["Markai"])

    def test_plasma_claro(self):
        sal = generar(TEMA / "plasma" / "generar.py", "--claro")
        self.addCleanup(shutil.rmtree, sal, True)
        for pieza in ("widgets/panel-background.svg", "dialogs/background.svg", "widgets/tooltip.svg"):
            self.assertIn('fill="rgb(250, 251, 254)" fill-opacity="0.55"', (sal / "translucent" / pieza).read_text(), pieza)
            self.assertIn('fill="rgb(250, 251, 254)" fill-opacity="0.93"', (sal / "solid" / pieza).read_text(), pieza)
            self.assertIn('stop-color="#fff" stop-opacity="0.1"', (sal / "translucent" / pieza).read_text(), "brillo de cristal")
            self.assertNotIn('stop-color="#fff" stop-opacity="0.1"', (sal / "solid" / pieza).read_text())
            self.assertIn("cristal claro", (sal / "translucent" / pieza).read_text())
        self.assertIn("rgb(45, 107, 214)", (sal / "widgets/viewitem.svg").read_text())
        for svg in sal.rglob("*.svg"):
            xml.dom.minidom.parse(str(svg))
        meta = json.loads((TEMA / "plasma/markai-claro/metadata.json").read_text())["KPlugin"]
        self.assertEqual((meta["Id"], meta["License"]), ("markai-claro", "CC-BY-SA-4.0"))
        colores = (TEMA / "plasma/markai-claro/colors").read_text()
        self.assertEqual(efectos.valor_ini(colores, "Colors:Window", "ForegroundNormal"), "10,13,23")
        self.assertEqual(efectos.valor_ini(colores, "Colors:Window", "BackgroundNormal"), "250,251,254")
        self.assertEqual(efectos.valor_ini(colores, "Colors:Window", "ForegroundInactive"), "30,35,48")
        self.assertIn("[ContrastEffect]\nenabled=false", (TEMA / "plasma/markai-claro/plasmarc").read_text())

    def test_cabecera_de_las_ventanitas_transparente(self):
        """Lupa 4, punto 5: widgets/plasmoidheading.svg propio (si no, el de Breeze pinta una franja maciza con el
        color Header encima del vidrio): transparente, con solo la raya de 1 px del filo, en todos los juegos."""
        for args, filo in ((("--claro",), "rgb(10, 13, 23)"), ((), "#fff")):
            sal = generar(TEMA / "plasma" / "generar.py", *args)
            self.addCleanup(shutil.rmtree, sal, True)
            for juego in ("translucent", "solid", "opaque", ""):
                svg = (sal / juego / "widgets/plasmoidheading.svg").read_text()
                doc = xml.dom.minidom.parseString(svg)
                ids = {g.getAttribute("id") for g in doc.getElementsByTagName("g")}
                for pre in ("header", "footer"):
                    for lado in ("topleft", "top", "topright", "left", "center", "right", "bottomleft", "bottom", "bottomright"):
                        self.assertIn(f"{pre}-{lado}", ids)
                self.assertIn(f'fill="{filo}" fill-opacity="0.12"', svg)
                # nada macizo: fuera de la raya, todo transparente
                opacos = [r for r in doc.getElementsByTagName("rect") if r.getAttribute("fill-opacity") not in ("0.12", "0.004", "")]
                self.assertEqual(opacos, [], juego)

    def test_aspecto_claro(self):
        meta = json.loads((TEMA / "lnf/org.markai.os.claro/metadata.json").read_text())
        self.assertEqual(meta["KPlugin"]["Id"], "org.markai.os.claro")
        self.assertEqual(meta["KPackageStructure"], "Plasma/LookAndFeel")
        d = (TEMA / "lnf/org.markai.os.claro/contents/defaults").read_text()
        for linea in ("ColorScheme=MarkaiClaro", "name=markai-claro", "widgetStyle=kvantum", "Theme=markai", "Theme=org.markai.os"):
            self.assertIn(linea, d)
        self.assertFalse((TEMA / "lnf/org.markai.os.claro/contents/layouts").exists(),
                         "el claro no toca la barra ni el dock de nadie")
        self.assertNotIn("[Wallpaper]", d, "ni el fondo")
        # VM 2912 (30/11): cada aspecto trae su propio esquema y su estilo de Plasma (Kvantum sale del esquema)
        oscuro = (TEMA / "lnf/org.markai.os/contents/defaults").read_text()
        for archivo, grupo, clave, claro_, oscuro_ in (("kdeglobals", "General", "ColorScheme", "MarkaiClaro", "Markai"),
                                                       ("plasmarc", "Theme", "name", "markai-claro", "markai"),
                                                       ("kdeglobals", "KDE", "widgetStyle", "kvantum", "kvantum")):
            self.assertEqual(efectos.valor_ini(d, f"{archivo}][{grupo}", clave), claro_)
            self.assertEqual(efectos.valor_ini(oscuro, f"{archivo}][{grupo}", clave), oscuro_)


class EfectosConElClaro(unittest.TestCase):

    def setUp(self):
        self.cfg = pathlib.Path(tempfile.mkdtemp(prefix="markai-claro-cfg-"))
        self.addCleanup(shutil.rmtree, self.cfg, True)
        e = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.cfg), "MARKAI_HAY_KVANTUM": "1",
                                         "MARKAI_COLORES": str(TEMA / "colores/Markai.colors"),
                                         "MARKAI_COLORES_CLARO": str(TEMA / "colores/MarkaiClaro.colors"),
                                         "MARKAI_TEMA_PLASMA": str(TEMA / "plasma/markai"),
                                         "MARKAI_TEMA_PLASMA_CLARO": str(TEMA / "plasma/markai-claro")})
        e.start()
        self.addCleanup(e.stop)
        self.ordenes = []
        for parche in (mock.patch.object(efectos, "leer", lambda cmd, espera=4: self.ordenes.append(cmd) or ""),
                       mock.patch.object(efectos.shutil, "which", lambda c: "/usr/bin/" + c)):
            parche.start()
            self.addCleanup(parche.stop)

    def poner(self, kdeglobals, plasma):
        (self.cfg / "kdeglobals").write_text(kdeglobals)
        (self.cfg / "plasmarc").write_text(f"[Theme]\nname={plasma}\n")

    def kvantum(self):
        return efectos.valor_ini((self.cfg / "Kvantum/kvantum.kvconfig").read_text(), "General", "theme")

    def test_breeze_claro_lleva_al_claro_de_markai(self):
        self.poner("[General]\nColorScheme=BreezeLight\n\n[KDE]\nwidgetStyle=Breeze\n", "default")
        self.assertTrue(efectos.reponer_vidrio("completos"))
        self.assertIn(["plasma-apply-colorscheme", "MarkaiClaro"], self.ordenes)
        self.assertIn(["plasma-apply-desktoptheme", "markai-claro"], self.ordenes)
        self.assertEqual(self.kvantum(), "MarkaiClaro")
        self.assertEqual(efectos.valor_ini((self.cfg / "kdeglobals").read_text(), "KDE", "widgetStyle"), "kvantum")

    def test_breeze_oscuro_lleva_al_oscuro(self):
        self.poner("[General]\nColorScheme=BreezeDark\n", "breeze-dark")
        (self.cfg / "Kvantum").mkdir()
        (self.cfg / "Kvantum/kvantum.kvconfig").write_text("[General]\ntheme=MarkaiClaro\n")
        self.assertTrue(efectos.reponer_vidrio("ligeros"))
        self.assertIn(["plasma-apply-colorscheme", "Markai"], self.ordenes)
        self.assertIn(["plasma-apply-desktoptheme", "markai"], self.ordenes)
        self.assertEqual(self.kvantum(), "MarkaiLigero")

    def test_el_claro_elegido_no_se_revierte(self):
        self.poner("[General]\nColorScheme=MarkaiClaro\n\n[Colors:Header]\nBackgroundNormal=236,240,247\n\n"
                   "[KDE]\nwidgetStyle=kvantum\n", "markai-claro")
        self.assertTrue(efectos.reponer_vidrio("completos"))
        self.assertEqual([o for o in self.ordenes if o[0].startswith("plasma-apply")], [],
                         "ni esquema ni estilo de Plasma: se queda el claro")
        t = (self.cfg / "kdeglobals").read_text()
        self.assertEqual(efectos.valor_ini(t, "General", "ColorScheme"), "MarkaiClaro")
        self.assertEqual(efectos.valor_ini(t, "Colors:Header", "BackgroundNormal"), "250,251,254,143")
        self.assertEqual(self.kvantum(), "MarkaiClaro")
        self.assertFalse(efectos.reponer_vidrio("completos"), "ya está: no toca nada")
        # al entrar (aplicar → vidrio) con efectos ligeros: el claro sin desenfoque, no el oscuro
        efectos.vidrio("ligeros")
        self.assertEqual(self.kvantum(), "MarkaiClaroLigero")
        self.assertEqual(efectos.valor_ini((self.cfg / "kdeglobals").read_text(), "Colors:Header", "BackgroundNormal"),
                         "250,251,254,237")
        # volver al oscuro (el botón «Oscuro» pone el esquema Markai): Kvantum y barra del oscuro
        efectos.poner_valor(self.cfg / "kdeglobals", "General", "ColorScheme", "Markai")
        efectos.vidrio("completos")
        self.assertEqual(self.kvantum(), "Markai")
        self.assertEqual(efectos.valor_ini((self.cfg / "kdeglobals").read_text(), "Colors:Header", "BackgroundNormal"),
                         "10,13,23,168")

    def test_el_claro_de_antes_pasa_al_mas_cristal(self):
        """JC 30/11 («demasiado opaco, no cristal»): la barra de título del claro de antes (74 %) pasa a la de ahora."""
        self.poner("[General]\nColorScheme=MarkaiClaro\n\n[Colors:Header]\nBackgroundNormal=236,240,247,189\n\n"
                   "[WM]\nactiveBackground=236,240,247,189\n", "markai-claro")
        efectos.vidrio("completos")
        t = (self.cfg / "kdeglobals").read_text()
        self.assertEqual(efectos.valor_ini(t, "Colors:Header", "BackgroundNormal"), "250,251,254,143")
        self.assertEqual(efectos.valor_ini(t, "WM", "activeBackground"), "250,251,254,143")

    def test_kvantum_de_la_persona_se_respeta_y_deshacer_quita_el_claro(self):
        self.poner("[General]\nColorScheme=MarkaiClaro\n", "markai-claro")
        (self.cfg / "Kvantum").mkdir()
        (self.cfg / "Kvantum/kvantum.kvconfig").write_text("[General]\ntheme=KvMojave\n")
        efectos.vidrio("completos")
        self.assertEqual(self.kvantum(), "KvMojave")
        (self.cfg / "Kvantum/kvantum.kvconfig").write_text("[General]\ntheme=MarkaiClaro\n")
        (self.cfg / "markai-vidrio-antes").mkdir()
        (self.cfg / "markai-vidrio-antes/habia").write_text("\n")
        self.assertTrue(efectos.deshacer_vidrio())
        self.assertFalse((self.cfg / "Kvantum/kvantum.kvconfig").exists(), "el tema claro lo puso Markai: fuera")


COLORES = {"Markai": TEMA / "colores/Markai.colors", "MarkaiClaro": TEMA / "colores/MarkaiClaro.colors"}
BREEZE = {"BreezeLight": "239,240,241", "BreezeDark": "32,35,38"}   # opacos: sin el 4.º número


class ClaroYOscuroSeguidos(unittest.TestCase):
    """VM 2912 (30/11): Preferencias → Ajustes rápidos → Tema, claro → oscuro → claro, mezclaba los dos (colores del
    claro con el aspecto oscuro; luego colores oscuros con el aspecto claro y Kvantum claro). Aquí se hace lo que hace
    Plasma de verdad (LookAndFeelManager): el esquema y el estilo de Plasma del aspecto van a ~/.config/kdedefaults y se
    QUITAN del de la persona; los colores se escriben en el de la persona. plasma-apply-colorscheme y
    plasma-apply-desktoptheme escriben en el de la persona. El equipo (/etc/xdg) tiene los colores oscuros de Markai."""

    def setUp(self):
        self.cfg = pathlib.Path(tempfile.mkdtemp(prefix="markai-secuencia-"))
        self.addCleanup(shutil.rmtree, self.cfg, True)
        etc = self.cfg / "etc-xdg"
        etc.mkdir()
        efectos.vidrio_sistema(etc / "kdeglobals", COLORES["Markai"])
        e = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.cfg / "config"), "XDG_CONFIG_DIRS": str(etc),
                                         "MARKAI_HAY_KVANTUM": "1", "MARKAI_ASPECTOS": str(TEMA / "lnf"),
                                         "MARKAI_COLORES": str(COLORES["Markai"]),
                                         "MARKAI_COLORES_CLARO": str(COLORES["MarkaiClaro"]),
                                         "MARKAI_TEMA_PLASMA": str(TEMA / "plasma/markai"),
                                         "MARKAI_TEMA_PLASMA_CLARO": str(TEMA / "plasma/markai-claro")})
        e.start()
        self.addCleanup(e.stop)
        self.c = self.cfg / "config"
        (self.c / "kdedefaults").mkdir(parents=True)
        self.ordenes = []
        for parche in (mock.patch.object(efectos, "leer", self.leer),
                       mock.patch.object(efectos.shutil, "which", lambda c: "/usr/bin/" + c)):
            parche.start()
            self.addCleanup(parche.stop)
        # de partida, el oscuro de Markai como lo deja la ISO
        self.aspecto("org.markai.os")
        efectos.reponer_vidrio("ligeros")

    # lo que hacen los programas de KDE
    def leer(self, cmd, espera=4):
        self.ordenes.append(cmd)
        if cmd[0] == "plasma-apply-colorscheme":
            self.colores(cmd[1])
            efectos.poner_valor(self.c / "kdeglobals", "General", "ColorScheme", cmd[1])
        elif cmd[0] == "plasma-apply-desktoptheme":
            efectos.poner_valor(self.c / "plasmarc", "Theme", "name", cmd[1])
        return ""

    def colores(self, esquema):
        """applyScheme: los colores del esquema en el kdeglobals de la persona."""
        if esquema in COLORES:
            efectos.poner_colores(self.c / "kdeglobals", COLORES[esquema])
            self.ordenes.pop()   # el aviso a los programas no cuenta aquí
        else:   # Breeze: opaco
            for grupo in ("Colors:Window", "Colors:Header", "Colors:Header][Inactive"):
                efectos.poner_valor(self.c / "kdeglobals", grupo, "BackgroundNormal", BREEZE[esquema])

    def aspecto(self, paquete, con_colores=True):
        """LookAndFeelManager::save (Plasma 6): writeNewDefaults (kdedefaults + quitar de la persona) y applyScheme."""
        d = (TEMA / "lnf" / paquete / "contents/defaults").read_text()
        esquema = efectos.valor_ini(d, "kdeglobals][General", "ColorScheme")
        estilo = efectos.valor_ini(d, "kdeglobals][KDE", "widgetStyle")
        tema = efectos.valor_ini(d, "plasmarc][Theme", "name")
        if con_colores:
            self.colores(esquema)
        for archivo, grupo, clave, valor in (("kdeglobals", "General", "ColorScheme", esquema),
                                             ("kdeglobals", "KDE", "widgetStyle", estilo),
                                             ("plasmarc", "Theme", "name", tema)):
            efectos.poner_valor(self.c / "kdedefaults" / archivo, grupo, clave, valor)
            efectos.poner_valor(self.c / archivo, grupo, clave, None)
        efectos.poner_valor(self.c / "kdeglobals", "KDE", "LookAndFeelPackage", paquete)

    def ver(self, claro):
        """Todo de un mismo lado: esquema, colores, estilo de Plasma, Kvantum y barra de título."""
        esquema = "MarkaiClaro" if claro else "Markai"
        kg = (self.c / "kdeglobals").read_text()
        self.assertEqual(efectos.esquema_aplicado(), esquema)
        self.assertEqual(efectos.valor_efectivo("kdeglobals", "Colors:Window", "BackgroundNormal"),
                         efectos.valor_ini(COLORES[esquema].read_text(), "Colors:Window", "BackgroundNormal"), "colores")
        self.assertEqual(efectos.valor_efectivo("plasmarc", "Theme", "name"), "markai-claro" if claro else "markai")
        kv = efectos.valor_ini((self.c / "Kvantum/kvantum.kvconfig").read_text(), "General", "theme")
        self.assertEqual(kv, "MarkaiClaroLigero" if claro else "MarkaiLigero")
        titulo = (efectos.TITULO_CLARO if claro else efectos.TITULO)["ligeros"]
        self.assertEqual(efectos.valor_ini(kg, "Colors:Header", "BackgroundNormal"), titulo)
        self.assertEqual(efectos.valor_efectivo("kdeglobals", "KDE", "widgetStyle"), "kvantum")

    def test_claro_oscuro_claro(self):
        self.ver(False)
        for paquete, claro in (("org.markai.os.claro", True), ("org.markai.os", False), ("org.markai.os.claro", True),
                               ("org.markai.os", False)):
            self.ordenes.clear()
            self.aspecto(paquete)
            efectos.reponer_vidrio("ligeros")
            self.ver(claro)
            self.assertEqual([o for o in self.ordenes if o[0].startswith("plasma-apply")], [],
                             "el aspecto ya trae lo suyo: no se pisa con nada")
            self.assertFalse(efectos.reponer_vidrio("ligeros"), "ya está: no toca nada")

    def test_lo_que_quedo_de_antes_no_manda(self):
        """Un ColorScheme o un estilo de Plasma que quedaron en el de la persona (de un plasma-apply de antes) o los
        colores del otro lado (el aspecto puso el nombre, no los colores): manda el esquema que acaba de ponerse."""
        self.aspecto("org.markai.os.claro")
        efectos.reponer_vidrio("ligeros")
        self.ver(True)
        # oscuro, pero los colores claros se quedan (escritura a medias) y el de la persona aún dice markai-claro
        self.aspecto("org.markai.os", con_colores=False)
        efectos.poner_valor(self.c / "plasmarc", "Theme", "name", "markai-claro")
        efectos.reponer_vidrio("ligeros")
        self.ver(False)
        # y al revés
        self.aspecto("org.markai.os.claro", con_colores=False)
        efectos.poner_valor(self.c / "plasmarc", "Theme", "name", "markai")
        efectos.reponer_vidrio("ligeros")
        self.ver(True)

    def test_breeze_claro_y_oscuro_pasan_a_markai(self):
        for breeze, claro in (("BreezeLight", True), ("BreezeDark", False), ("BreezeLight", True)):
            self.ordenes.clear()
            self.leer(["plasma-apply-colorscheme", breeze])   # lo que probó la VM a mano
            efectos.reponer_vidrio("ligeros")
            self.assertIn(["plasma-apply-colorscheme", "MarkaiClaro" if claro else "Markai"], self.ordenes)
            self.ver(claro)

    def test_hasta_que_nada_cambie(self):
        """El servicio repone, espera y vuelve a mirar: lo que KDE escribe mientras tanto también se arregla."""
        pasos = iter([lambda: self.aspecto("org.markai.os.claro", con_colores=False)])

        def dormir(_):
            paso = next(pasos, None)
            if paso:
                paso()   # KDE sigue escribiendo mientras corre el servicio
        with mock.patch("time.sleep", dormir):
            self.aspecto("org.markai.os")
            self.assertTrue(efectos.reponer_hasta_estable("ligeros"))
        self.ver(True)
        with mock.patch("time.sleep", lambda _: None):
            self.assertFalse(efectos.reponer_hasta_estable("ligeros"), "ya está")


# Los Icon= de Preferencias del sistema de Plasma 6 (systemsettings/categories y el KPlugin/Icon de cada página de
# plasma-workspace, plasma-desktop, kwin, bluedevil, plasma-nm, plasma-pa, powerdevil, kscreen, print-manager, discover,
# plasma-disks, kscreenlocker, plasma-firewall, sddm-kcm, kio-extras, flatpak-kcm, plasma-thunderbolt, kaccounts):
# cada uno con icono propio de Markai (si no, KDE recorta el nombre hasta «preferences-system» y sale el engranaje).
PREFERENCIAS_PLASMA6 = """
preferences-desktop-font preferences-desktop-theme-global preferences-desktop-default-applications preferences-security
applications-all preferences-desktop-display preferences-desktop-mouse preferences-desktop-touchscreen
preferences-desktop-keyboard preferences-desktop-multimedia preferences-system-disks preferences-desktop-peripherals
preferences-system-network preferences-system-network-connection preferences-desktop-user preferences-desktop-locale
preferences-system preferences-desktop-search preferences-system-login preferences-system-windows preferences-desktop
system-run preferences-desktop-color preferences-desktop-cursors preferences-desktop-plasma-theme preferences-desktop-feedback
preferences-desktop-icons redshift-status-on lighttable preferences-desktop-notification-bell
preferences-desktop-theme-applications preferences-system-users preferences-desktop-wallpaper preferences-desktop-accessibility
preferences-desktop-activities preferences-desktop-baloo preferences-system-time system-file-manager preferences-desktop-gaming
preferences-system-session-services preferences-desktop-keyboard-shortcut system-log-out preferences-system-splash krunner
plasma-search preferences-desktop-tablet preferences-desktop-touchpad drive-removable-media preferences-desktop-animations
preferences-desktop-theme-windowdecorations preferences-desktop-virtual preferences-desktop-effects
preferences-system-windows-actions preferences-desktop-gestures-screenedges preferences-desktop-gestures-touch
preferences-system-tabbox input-keyboard-virtual preferences-system-bluetooth preferences-desktop-sound
preferences-system-power-management preferences-desktop-display-randr preferences-devices-printer system-software-update
preferences-smart-status preferences-desktop-user-password preferences-security-firewall preferences-system-network-proxy
user-trash preferences-web-browser-shortcuts preferences-desktop-thunderbolt preferences-online-accounts
preferences-desktop-filetype-association kdeconnect kwalletmanager
""".split()
APPS_COMUNES = """org.kde.discover org.kde.spectacle org.kde.kcalc org.kde.gwenview org.kde.ark org.kde.filelight kscreen
org.kde.plasma-systemmonitor org.kde.kmenuedit org.kde.partitionmanager org.kde.kdeconnect.app libreoffice-writer
libreoffice-calc libreoffice-impress thunderbird vlc firefox org.kde.haruna org.kde.skanpage org.kde.print-manager""".split()
EQUIPOS_ESTADOS = """drive-harddisk drive-harddisk-solidstate drive-removable-media-usb drive-optical network-wireless
network-wireless-signal-weak network-wireless-signal-ok network-wireless-signal-good network-wireless-signal-excellent
network-wireless-signal-none network-wireless-connected-75 network-wireless-60-locked network-wireless-disconnected
network-wired network-wired-activated bluetooth bluetooth-disabled network-bluetooth network-bluetooth-activated
network-bluetooth-inactive audio-volume-high audio-volume-medium audio-volume-low audio-volume-muted battery-100
battery-050-charging battery-010 battery-000 battery-caution battery-full-charging battery-ac-adapter""".split()
LUGARES = """user-trash user-trash-full user-desktop folder-recent folder-remote folder-cloud network-server folder-documents
folder-download folder-music folder-pictures folder-videos""".split()


def todos():
    """{nombre: ruta} de todo el tema (carpetas de index.theme)."""
    return {f.stem: f for f in ICONOS.glob("*/*.svg")}


# Los Context= que KDE acepta (kiconthemes, KIconThemeDir): con otro, la carpeta no vale (mbValid = false) y sus iconos
# no se ven; sin Context, vale para todo.
CONTEXTOS_DE_KDE = {"", "Devices", "MimeTypes", "Applications", "Actions", "Animations", "Categories", "Emblems", "Emotes",
                    "International", "Places", "Status"}


def carpetas_de_kde():
    """{carpeta: {clave: valor}} de las carpetas de index.theme (Directories=)."""
    grupos, actual = {}, None
    for linea in (ICONOS / "index.theme").read_text().splitlines():
        if linea.startswith("["):
            actual = grupos.setdefault(linea.strip()[1:-1], {})
        elif "=" in linea and not linea.startswith("#") and actual is not None:
            k, v = linea.split("=", 1)
            actual[k.strip()] = v.strip()
    return {c: grupos.get(c, {}) for c in grupos["Icon Theme"]["Directories"].split(",")}


def como_kde(nombre):
    """El archivo que KDE da a `nombre` en el tema markai, como KIconLoaderPrivate::findMatchingIcon: solo carpetas
    válidas y, si no está, quitando el último «-…» dentro del mismo tema antes de pasar a Breeze. None: no lo tiene."""
    validas = [c for c, g in carpetas_de_kde().items() if g.get("Size") and g.get("Context", "") in CONTEXTOS_DE_KDE]
    actual = nombre
    while actual:
        for c in validas:
            f = ICONOS / c / f"{actual}.svg"
            if f.exists():
                return f
        if actual.rfind("-") <= 1:
            return None
        actual = actual[:actual.rfind("-")]
    return None


# Lo que se ve en Preferencias del sistema (VM 2912, 30/11): la barra de la izquierda, sus grupos y los botones de
# Ajustes rápidos; el Icon= real de cada uno (systemsettings/categories y el KPlugin/Icon de su página). «Comportamiento
# general» (kcm_workspace) usa el mismo nombre que Ajustes rápidos («preferences-desktop») y «Colores y temas» el de
# «Aspecto y estilo» (el botón «Tema global»): en KDE son el mismo, van con ellos.
BARRA_DE_PREFERENCIAS = {
    "Ajustes rápidos": "preferences-desktop", "Ratón y panel táctil": "preferences-desktop-mouse",
    "Teclado": "preferences-desktop-keyboard", "Mando de juego": "preferences-desktop-gaming",
    "Sonido": "preferences-desktop-sound", "Pantalla y monitor": "preferences-desktop-display",
    "Accesibilidad": "preferences-desktop-accessibility", "Bluetooth": "preferences-system-bluetooth",
    "Discos y cámaras": "preferences-system-disks", "Impresoras": "preferences-devices-printer",
    "Wifi e internet": "preferences-system-network", "Redes": "preferences-system-network-connection",
    "Aspecto y estilo": "preferences-desktop-theme-global",
    "Fondo del escritorio": "preferences-desktop-wallpaper", "Texto y letra": "preferences-desktop-font",
    "Apps y ventanas": "applications-all", "Gestión de ventanas": "preferences-system-windows",
    "Seguridad y privacidad": "preferences-security", "Idioma y hora": "preferences-desktop-locale",
    "Personalización": "preferences-desktop-user", "Notificaciones": "preferences-desktop-notification-bell",
    "Energía": "preferences-system-power-management", "Usuarios": "preferences-system-users",
    "Sesión": "preferences-system-login", "Buscar": "preferences-desktop-search", "Sistema": "preferences-system",
    "Dispositivos conectados": "preferences-desktop-peripherals", "Multimedia": "preferences-desktop-multimedia",
}


class IconosPropios(unittest.TestCase):

    def test_index_theme(self):
        t = (ICONOS / "index.theme").read_text()
        self.assertIn("Directories=apps,places,preferences,devices,status\n", t)
        # VM 2912 (30/11): con «Context=Preferences» KDE se saltaba la carpeta entera (no es un contexto suyo) y casi
        # todas las secciones salían con el mismo icono. Como Breeze: Applications.
        for carpeta, contexto in (("apps", "Applications"), ("places", "Places"), ("preferences", "Applications"),
                                  ("devices", "Devices"), ("status", "Status")):
            self.assertRegex(t, rf"\[{carpeta}\]\nSize=64\nMinSize=16\nMaxSize=512\nType=Scalable\nContext={contexto}\n")
            self.assertTrue((ICONOS / carpeta).is_dir(), carpeta)
        for carpeta, grupo in carpetas_de_kde().items():
            self.assertIn(grupo.get("Context", ""), CONTEXTOS_DE_KDE, f"[{carpeta}]: KDE se saltaría esta carpeta")
        self.assertIn("FollowsColorScheme=true", t)
        self.assertEqual({d.name for d in ICONOS.iterdir() if d.is_dir()}, {"apps", "places", "preferences", "devices", "status"})

    def test_cada_seccion_de_preferencias_tiene_el_suyo(self):
        hay = todos()
        faltan = [n for n in PREFERENCIAS_PLASMA6 + APPS_COMUNES + EQUIPOS_ESTADOS + LUGARES if n not in hay]
        self.assertEqual(faltan, [])
        # ninguna sección cae en el engranaje genérico
        engranaje = (ICONOS / "apps/ajustes.svg").resolve()
        for n in PREFERENCIAS_PLASMA6:
            if n not in ("preferences-system",):
                self.assertNotEqual(hay[n].resolve(), engranaje, n)

    def test_la_barra_de_preferencias_no_repite(self):
        """VM 2912 (30/11): casi toda la barra salía con el mismo dibujo (dos deslizadores) y Bluetooth, Discos y Wifi con
        otro. Cada entrada se resuelve como KDE, en el tema markai mismo (no en Breeze ni en «preferences-system»), y
        ninguna da el mismo archivo ni el mismo dibujo que otra."""
        archivos, dibujos = {}, {}
        ajustes = (ICONOS / "apps/ajustes.svg").resolve()
        for entrada, nombre in BARRA_DE_PREFERENCIAS.items():
            f = como_kde(nombre)
            self.assertIsNotNone(f, f"{entrada} ({nombre}): KDE no lo encuentra en markai y cae en Breeze")
            self.assertEqual(f.stem, nombre, f"{entrada} ({nombre}): KDE recorta el nombre hasta {f.stem}")
            real = f.resolve()
            if nombre != "preferences-system":
                self.assertNotEqual(real, ajustes, f"{entrada}: el icono genérico de Ajustes")
            self.assertNotIn(real, archivos, f"{entrada} y {archivos.get(real)} dan el mismo archivo ({real.name})")
            archivos[real] = entrada
            cuerpo = re.search(r'scale\(\.575\)"[^>]*>(.*)</g>', real.read_text(), re.S)
            self.assertIsNotNone(cuerpo, f"{entrada}: no es un icono de Markai ({real})")
            self.assertNotIn(cuerpo.group(1), dibujos, f"{entrada} y {dibujos.get(cuerpo.group(1))}: el mismo dibujo")
            dibujos[cuerpo.group(1)] = entrada
        # y lo mismo para todas las páginas de Plasma 6: ninguna se pierde por la carpeta o el recorte del nombre
        for nombre in PREFERENCIAS_PLASMA6:
            f = como_kde(nombre)
            self.assertTrue(f is not None and f.stem == nombre, nombre)

    def test_bien_hechos(self):
        for f in ICONOS.glob("*/*.svg"):
            if f.is_symlink():
                destino = f.resolve()
                self.assertTrue(destino.is_file(), f)
                self.assertTrue(str(destino).startswith(str(ICONOS.resolve())), f"{f} sale del tema")
                continue
            t = f.read_text()
            xml.dom.minidom.parseString(t)
            self.assertIn('viewBox="0 0 64 64"', t, f)
            if f.parent.name in ("devices", "status") or (f.parent.name == "places" and "propios" in t):
                self.assertIn('<style id="current-color-scheme">', t, f)   # KDE lo recolorea en claro y en oscuro
                self.assertIn('stroke-width="3"', t, f)
                self.assertNotIn("#fff", t, f)
            if f.parent.name == "preferences" or (f.parent.name == "apps" and "propios" in t):
                self.assertIn('<rect x="3" y="3" width="58" height="58" rx="15" fill="url(#f)"/>', t, f)   # el de las apps
                self.assertIn('stroke-width="4.6"', t, f)
            if "propios" in t:
                self.assertIn("CC-BY-SA-4.0 Markai Studio", t, f)

    def test_distintos_entre_si(self):
        """Cada sección de Preferencias, con su forma y su color: no hay dos archivos iguales."""
        vistos = {}
        for f in sorted((ICONOS / "preferences").glob("*.svg")):
            if f.is_symlink():
                continue
            cuerpo = re.sub(r"<!--.*?-->", "", f.read_text())
            self.assertNotIn(cuerpo, vistos, f"{f.name} es igual que {vistos.get(cuerpo)}")
            vistos[cuerpo] = f.name
        self.assertGreaterEqual(len(vistos), 55)
        dibujos = {re.search(r'scale\(\.575\)"[^>]*>(.*)</g>', c, re.S).group(1) for c in vistos}
        self.assertGreaterEqual(len(dibujos), 55, "formas distintas, no solo colores")

    def test_carpetas_con_su_sena(self):
        """Las carpetas de siempre ya no son la misma: cada una con su seña; las de antes siguen siendo enlaces."""
        cuerpos = {n: (ICONOS / "places" / f"{n}.svg").read_text() for n in
                   ("folder-documents", "folder-download", "folder-music", "folder-pictures", "folder-videos")}
        self.assertEqual(len(set(cuerpos.values())), 5)
        self.assertTrue((ICONOS / "places/folder.svg").is_symlink())
        self.assertEqual((ICONOS / "places/folder.svg").resolve().name, "carpeta.svg")

    def test_heredar_breeze_solo_lo_que_falta(self):
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-heredar-"))
        self.addCleanup(shutil.rmtree, d, True)
        m, b = d / "markai", d / "breeze"
        shutil.copytree(ICONOS, m, symlinks=True)
        for ctx in ("preferences", "devices", "status"):
            (b / ctx / "32").mkdir(parents=True)
        for n in ("preferences-system-bluetooth", "preferences-desktop-emoticons"):
            (b / "preferences/32" / f"{n}.svg").write_text("<svg breeze/>")
        (b / "devices/32/drive-harddisk-ieee1394.svg").write_text("<svg breeze/>")
        (b / "status/32/battery-090-profile.svg").write_text("<svg breeze/>")
        antes = (m / "preferences/preferences-system-bluetooth.svg").read_text()
        r = subprocess.run(["bash", str(TEMA / "iconos/heredar-breeze.sh")], capture_output=True, text=True,
                           env={**os.environ, "MARKAI_ICONOS": str(m), "MARKAI_BREEZE": str(b)})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((m / "preferences/preferences-system-bluetooth.svg").read_text(), antes)
        self.assertFalse((m / "apps/preferences-system-bluetooth.svg").exists(), "lo propio no se duplica")
        self.assertTrue((m / "apps/preferences-desktop-emoticons.svg").exists(), "lo que falta, de Breeze")
        self.assertFalse((m / "apps/drive-harddisk-ieee1394.svg").exists(), "equipos y estados: ya no")
        self.assertFalse((m / "apps/battery-090-profile.svg").exists())


class InicioYArranque(unittest.TestCase):
    """JC 01/12 (2912e): sin la pantalla «KDE» tras la contraseña y sin pantallazos negros al arrancar."""

    def test_el_claro_trae_el_inicio_en_iso_y_actualizacion(self):
        c = (TEMA / "crear-tema.sh").read_text()
        for f in ("Splash.qml", "esfera.png"):
            self.assertIn(f'install -D -m 644 "$ORIGEN/lnf/org.markai.os/contents/splash/{f}" '
                          f'/usr/share/plasma/look-and-feel/org.markai.os.claro/contents/splash/{f}', c)
        hacer = (RAIZ / "sistema/actualizacion/hacer-actualizacion.sh").read_text()
        self.assertIn('"$C/tema/lnf-claro/contents/splash/Splash.qml"', hacer)
        self.assertIn('"$C/tema/lnf-claro/contents/splash/esfera.png"', hacer)
        self.assertIn("lnf/org.markai.os/contents/splash sistema/debian/tema/grub/markai-arranque.cfg", hacer)
        self.assertTrue((TEMA / "lnf/org.markai.os/contents/splash/esfera.png").exists())

    def test_empalme_con_la_entrada(self):
        """La entrada termina en negro con la esfera en el centro y el inicio empieza igual: mismo color de fondo."""
        sddm = (TEMA / "sddm/markai/Main.qml").read_text()
        splash = (TEMA / "lnf/org.markai.os/contents/splash/Splash.qml").read_text()
        self.assertRegex(sddm, r'Rectangle \{\s+id: raiz\s+color: "#000000"')
        self.assertRegex(splash, r'Rectangle \{\s+id: raiz\s+color: "#000000"')

    def test_grub_callado_y_sin_cambio_de_modo(self):
        c = (TEMA / "crear-tema.sh").read_text()
        cfg = (TEMA / "grub/markai-arranque.cfg").read_text()
        lineas = [l for l in cfg.splitlines() if l.startswith("GRUB_")]
        self.assertEqual(len(lineas), 2)
        for l in lineas:
            self.assertIn(l + "\n", c, "la ISO y la actualización llevan lo mismo")
        self.assertIn('GRUB_CMDLINE_LINUX_DEFAULT="quiet splash loglevel=3 vt.global_cursor_default=0"', cfg)
        self.assertIn("GRUB_GFXPAYLOAD_LINUX=keep", cfg)
        p = (RAIZ / "sistema/actualizacion/plantilla.sh").read_text()
        rutas = re.search(r'^RUTAS_SISTEMA="([^"]+)"', p, re.M).group(1).split()
        self.assertIn("etc/default/grub.d/markai-arranque.cfg", rutas)
        self.assertIn("update-grub", p)

    def ksplash(self, texto):
        cfg = pathlib.Path(tempfile.mkdtemp(prefix="markai-splash-"))
        self.addCleanup(shutil.rmtree, cfg, True)
        if texto is not None:
            (cfg / "ksplashrc").write_text(texto)
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(cfg), "MARKAI_ASPECTOS": str(TEMA / "lnf")}):
            cambio = efectos.reparar_splash()
        try:
            return cambio, (cfg / "ksplashrc").read_text()
        except OSError:
            return cambio, None

    def test_ksplashrc_de_breeze_vuelve_a_markai(self):
        cambio, t = self.ksplash("[KSplash]\nEngine=KSplashQML\nTheme=org.kde.breeze.desktop\n\n[Otro]\nx=1\n")
        self.assertTrue(cambio)
        self.assertEqual(efectos.valor_ini(t, "KSplash", "Theme"), "org.markai.os")
        self.assertEqual(efectos.valor_ini(t, "KSplash", "Engine"), "KSplashQML")
        self.assertEqual(efectos.valor_ini(t, "Otro", "x"), "1")
        cambio, t = self.ksplash("[KSplash]\nEngine=none\nTheme=None\n")
        self.assertFalse(cambio, "quitar el inicio a propósito se respeta")
        cambio, _ = self.ksplash("[KSplash]\nEngine=KSplashQML\nTheme=org.markai.os.claro\n")
        self.assertFalse(cambio, "el claro de Markai ya vale")
        cambio, t = self.ksplash("[KSplash]\nTheme=org.markai.os\nEngine=Plain\n")
        self.assertTrue(cambio)
        self.assertEqual(efectos.valor_ini(t, "KSplash", "Engine"), "KSplashQML")
        self.assertEqual(self.ksplash(None), (False, None))

    def test_tras_aplicar_el_claro_el_inicio_es_de_markai(self):
        """Breeze dejó su inicio y se repone el vidrio (cambio de aspecto): el inicio queda en un tema de Markai."""
        cfg = pathlib.Path(tempfile.mkdtemp(prefix="markai-splash-"))
        self.addCleanup(shutil.rmtree, cfg, True)
        (cfg / "ksplashrc").write_text("[KSplash]\nTheme=org.kde.breeze.desktop\n")
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(cfg), "MARKAI_ASPECTOS": str(TEMA / "lnf"),
                                          "MARKAI_HAY_KVANTUM": "1"}), \
                mock.patch.object(efectos, "leer", lambda *a, **k: ""):
            efectos.reponer_vidrio("ligeros")
        self.assertIn(efectos.valor_ini((cfg / "ksplashrc").read_text(), "KSplash", "Theme"), efectos.SPLASH_MARKAI)


class SeInstala(unittest.TestCase):

    def test_crear_tema(self):
        c = (TEMA / "crear-tema.sh").read_text()
        for linea in ('install -D -m 644 "$ORIGEN/colores/MarkaiClaro.colors" /usr/share/color-schemes/MarkaiClaro.colors',
                      'cp -a "$ORIGEN/lnf/org.markai.os.claro" /usr/share/plasma/look-and-feel/',
                      'cp -a "$ORIGEN/plasma/markai-claro" /usr/share/plasma/desktoptheme/markai-claro',
                      'python3 "$ORIGEN/plasma/generar.py" /usr/share/plasma/desktoptheme/markai-claro --claro',
                      'chmod -R a+rX /usr/share/Kvantum/Markai /usr/share/Kvantum/MarkaiLigero /usr/share/Kvantum/MarkaiClaro '
                      '/usr/share/Kvantum/MarkaiClaroLigero',
                      'rm -rf /usr/share/icons/markai && cp -a "$ORIGEN/iconos/markai" /usr/share/icons/markai',
                      "DefaultLightLookAndFeel=org.markai.os.claro\nDefaultDarkLookAndFeel=org.markai.os\n"):
            self.assertIn(linea, c)
        self.assertLess(c.index('cp -a "$ORIGEN/iconos/markai"'), c.index('bash "$ORIGEN/iconos/heredar-breeze.sh"'))

    def test_actualizacion(self):
        hacer = (RAIZ / "sistema/actualizacion/hacer-actualizacion.sh").read_text()
        plantilla = (RAIZ / "sistema/actualizacion/plantilla.sh").read_text()
        for f in ("sistema/debian/tema/colores/MarkaiClaro.colors sistema/debian/tema/lnf/org.markai.os.claro",
                  "sistema/debian/tema/iconos/markai sistema/debian/tema/iconos/heredar-breeze.sh",
                  'python3 "$T/sistema/debian/tema/plasma/generar.py" "$C/tema/markai-claro" --claro',
                  'cp -a "$T/sistema/debian/tema/iconos/markai" "$C/tema/iconos-markai"'):
            self.assertIn(f, hacer)
        rutas = re.search(r'^RUTAS_SISTEMA="([^"]+)"', plantilla, re.M).group(1).split()
        for r in ("usr/share/Kvantum/MarkaiClaro", "usr/share/Kvantum/MarkaiClaroLigero",
                  "usr/share/color-schemes/MarkaiClaro.colors", "usr/share/plasma/desktoptheme/markai-claro",
                  "usr/share/plasma/look-and-feel/org.markai.os.claro", "usr/share/icons/markai"):
            self.assertIn(r, rutas, "deshacer lo devuelve o lo quita")
        poner = plantilla[plantilla.index("poner_lo_nuevo() {"):]
        self.assertIn('rm -rf /usr/share/icons/markai && cp -a "$C/tema/iconos-markai" /usr/share/icons/markai || return 1', poner)
        self.assertLess(poner.index('"$C/tema/iconos-markai"'), poner.index('"$C/sistema/markai-guia.svg"'))
        self.assertLess(poner.index('"$C/tema/lnf-claro"'), poner.index("efectos --vidrio-sistema"),
                        "el aspecto claro, antes de apuntar «Claro» a él")
        for f in ('"$C/tema/kvantum/MarkaiClaro" "$C/tema/kvantum/MarkaiClaroLigero"',
                  '"$C/tema/MarkaiClaro.colors" /usr/share/color-schemes/MarkaiClaro.colors',
                  '"$C/tema/markai-claro" /usr/share/plasma/desktoptheme/markai-claro'):
            self.assertIn(f, poner)

    def test_iso_y_verificar(self):
        iso = (RAIZ / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text()
        self.assertIn("ERROR: el cristal claro o los iconos propios de Markai no quedaron en el sistema", iso)
        self.assertIn("grep -qx 'DefaultLightLookAndFeel=org.markai.os.claro'", iso)
        v = (TEMA / "verificar-escritorio.sh").read_text()
        self.assertIn("markai-claro", v)
        r = subprocess.run(["bash", "-n", str(TEMA / "verificar-escritorio.sh")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


class Arreglos2912e(EfectosConElClaro):
    """2912e: GTK según el aspecto, Firefox, LibreOffice, «Poner como fondo» en Abrir con, Preferencias sin lo de KDE."""

    def gtk(self, g):
        return efectos.valor_ini((self.cfg / g / "settings.ini").read_text(), "Settings", "gtk-application-prefer-dark-theme")

    def test_gtk_sigue_al_aspecto_sin_pisar_otras_claves(self):
        (self.cfg / "gtk-3.0").mkdir()
        (self.cfg / "gtk-3.0/settings.ini").write_text("[Settings]\ngtk-font-name=Mi letra 11\n")
        self.poner("[General]\nColorScheme=MarkaiClaro\n", "markai-claro")
        self.assertTrue(efectos.gtk_segun_aspecto())
        for g in ("gtk-3.0", "gtk-4.0"):
            self.assertEqual(self.gtk(g), "false")
        self.assertEqual(efectos.valor_ini((self.cfg / "gtk-3.0/settings.ini").read_text(), "Settings", "gtk-font-name"),
                         "Mi letra 11")
        self.assertFalse(efectos.gtk_segun_aspecto(), "ya está: no toca nada")
        self.poner("[General]\nColorScheme=Markai\n", "markai")
        self.assertTrue(efectos.gtk_segun_aspecto())
        self.assertEqual(self.gtk("gtk-4.0"), "true")

    def test_aplicar_y_reponer_ponen_gtk(self):
        self.poner("[General]\nColorScheme=MarkaiClaro\n", "markai-claro")
        with mock.patch.object(efectos.subprocess, "run"):
            efectos.aplicar("completos")
        self.assertEqual(self.gtk("gtk-3.0"), "false")
        self.poner("[General]\nColorScheme=Markai\n", "markai")
        efectos.reponer_hasta_estable("completos", veces=1, pausa=0)
        self.assertEqual(self.gtk("gtk-3.0"), "true")

    def test_preferencias_sin_lo_de_kde(self):
        kg = self.cfg / "kdeglobals"
        kg.write_text("[KDE Control Module Restrictions]\nkcm_kded=true\n\n[General]\nColorScheme=Markai\n")
        self.assertEqual(efectos.ocultar_sistema(kg), len(efectos.CONFIGURACION_OCULTA) - 1)
        t = kg.read_text()
        for m in ("kcm_about-distro", "kcm_feedback", "kcm_kwinrules"):
            self.assertEqual(efectos.valor_ini(t, "KDE Control Module Restrictions", m), "false")
        self.assertEqual(efectos.valor_ini(t, "KDE Control Module Restrictions", "kcm_kded"), "true", "lo que ya decía se respeta")
        self.assertEqual(efectos.ocultar_sistema(kg), 0)
        for util in ("kcm_networkmanagement", "kcm_pulseaudio", "kcm_kscreen", "kcm_bluetooth", "kcm_printer_manager",
                     "kcm_tablet"):
            self.assertNotIn(util, efectos.CONFIGURACION_OCULTA)

    def test_firefox_libreoffice_fondo_kinfocenter_en_iso_y_actualizacion(self):
        import json
        pol = json.loads((RAIZ / "sistema/xdg/firefox-policies.json").read_text())["policies"]
        self.assertTrue(pol["DisablePocket"])
        self.assertEqual(pol["FirefoxHome"], {"SponsoredTopSites": False, "Pocket": False, "SponsoredPocket": False,
                                              "Highlights": False})
        self.assertNotIn("microphone", json.dumps(pol).lower())
        self.assertIn("datareporting.policy.firstRunURL", json.dumps(pol), "la marca para no pisar el de una empresa")
        self.assertIn("ShowTipOfTheDay", (RAIZ / "sistema/xdg/libreoffice-markai.xcd").read_text())
        xml.dom.minidom.parse(str(RAIZ / "sistema/xdg/libreoffice-markai.xcd"))
        fondo = (RAIZ / "v3/sistema/markai-fondo-abrir.desktop").read_text()
        self.assertIn("Exec=plasma-apply-wallpaperimage %f", fondo)
        self.assertIn("MimeType=image/jpeg;image/png;image/webp;", fondo)
        self.assertIn("NoDisplay=true", (RAIZ / "sistema/xdg/kinfocenter.desktop").read_text())
        mime = (RAIZ / "sistema/xdg/mimeapps.list").read_text()
        for m in ("video/x-m4v", "audio/amr", "audio/3gpp", "audio/x-opus", "audio/ogg"):
            self.assertIn(f"\n{m}=org.kde.haruna.desktop", mime)
        self.assertIn("presentationml.presentation=libreoffice-impress.desktop", mime)
        self.assertIn("vnd.oasis.opendocument.presentation=libreoffice-impress.desktop", mime)
        plantilla = (RAIZ / "sistema/actualizacion/plantilla.sh").read_text()
        rutas = re.search(r'^RUTAS_SISTEMA="([^"]*)"', plantilla, re.M).group(1).split()
        for r in ("etc/firefox/policies/policies.json", "etc/firefox-esr/policies/policies.json",
                  "etc/libreoffice/registry/markai.xcd", "usr/share/applications/markai-fondo.desktop",
                  "usr/local/share/applications/org.kde.kinfocenter.desktop", "etc/xdg/plasmanotifyrc", "etc/xdg/kwalletrc"):
            self.assertIn(r, rutas)
        self.assertRegex(plantilla, r'OPCIONALES="[^"]*\blibreoffice-impress\b')
        self.assertIn("grep -q 'datareporting.policy.firstRunURL'", plantilla)
        self.assertIn("efectos --ocultar-sistema /etc/xdg/kdeglobals", plantilla)
        iso = (RAIZ / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text()
        self.assertRegex(iso, r"(?m)^libreoffice-impress$")
        montar = (RAIZ / "sistema/montar-sistema.sh").read_text()
        for f in ("firefox-policies.json", "libreoffice-markai.xcd", "markai-fondo-abrir.desktop", "kinfocenter.desktop",
                  "--ocultar-sistema"):
            self.assertIn(f, montar)
        hacer = (RAIZ / "sistema/actualizacion/hacer-actualizacion.sh").read_text()
        for f in ("firefox-policies.json", "libreoffice-markai.xcd", "kinfocenter.desktop", "markai-fondo-abrir.desktop"):
            self.assertIn(f, hacer)


if __name__ == "__main__":
    unittest.main()
