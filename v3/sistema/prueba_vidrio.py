# SPDX-License-Identifier: GPL-3.0-or-later
"""El vidrio de Markai en todo el sistema (JC 26/11: «todo el sistema con el mismo aspecto que el panel derecho»):
la barra de arriba (tema de Plasma), las ventanas de los programas (Kvantum), sus colores, la barra de título, GTK,
el modo liviano automático (efectos), la ISO, la actualización y las licencias.
    python3 -m unittest v3/sistema/prueba_vidrio.py"""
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
VIDRIO_QML = RAIZ / "v3" / "cara" / "qml" / "Vidrio.qml"


def cargar(nombre, ruta):
    cargador = importlib.machinery.SourceFileLoader(nombre, str(ruta))
    spec = importlib.util.spec_from_loader(nombre, cargador)
    m = importlib.util.module_from_spec(spec)
    cargador.exec_module(m)
    return m


efectos = cargar("efectos_vidrio", RAIZ / "sistema" / "efectos")


def lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luz(rgb):
    r, g, b = (lin(x / 255) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste(a, b):
    la, lb = sorted((luz(a), luz(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def hexa(h):
    return tuple(int(h.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))


def sobre(tinte, alfa, fondo):
    """El vidrio (tinte al alfa) encima de un fondo (como lo mezcla el compositor)."""
    return tuple(alfa * t + (1 - alfa) * f for t, f in zip(tinte, fondo))


def generar(programa):
    sal = pathlib.Path(tempfile.mkdtemp(prefix="markai-vidrio-"))
    subprocess.run([sys.executable, str(programa), str(sal)], check=True)
    return sal


class LosMismosNumeros(unittest.TestCase):
    """Un solo vidrio: el tinte y las opacidades de Vidrio.qml en la barra de arriba, las ventanas y sus colores."""

    def test_vidrio_qml_generar_plasma_y_kvantum(self):
        qml = VIDRIO_QML.read_text()
        self.assertIn("readonly property color tinte: claro ? tema.tinte : Qt.rgba(0.04, 0.05, 0.09, 1)", qml)
        self.assertIn("readonly property real leer: claro ? (desenfoque ? 0.56 : 0.93) : desenfoque ? 0.66 : 0.93", qml)
        linea = 'VIDRIO = {"tinte": (0.04, 0.05, 0.09), "lectura": 0.66, "lectura_sin_desenfoque": 0.93}'
        for g in (TEMA / "plasma" / "generar.py", TEMA / "kvantum" / "generar.py"):
            self.assertIn(linea, g.read_text(), g)

    def test_barra_menus_avisos_y_osd_al_66(self):
        sal = generar(TEMA / "plasma" / "generar.py")
        self.addCleanup(shutil.rmtree, sal, True)
        for pieza in ("widgets/panel-background.svg", "dialogs/background.svg", "widgets/tooltip.svg"):
            self.assertIn('fill="rgb(10, 13, 23)" fill-opacity="0.66"', (sal / "translucent" / pieza).read_text(), pieza)
            self.assertIn('fill="rgb(10, 13, 23)" fill-opacity="0.93"', (sal / "solid" / pieza).read_text(), pieza)
        # el brillo de Vidrio.qml (7 %) solo en la barra de arriba con desenfoque
        self.assertIn('stop-opacity="0.07"', (sal / "translucent/widgets/panel-background.svg").read_text())
        self.assertNotIn('url(#b)', (sal / "translucent/dialogs/background.svg").read_text())
        self.assertNotIn('url(#b)', (sal / "solid/widgets/panel-background.svg").read_text())
        for svg in sal.rglob("*.svg"):
            xml.dom.minidom.parse(str(svg))
        meta = json.loads((TEMA / "plasma/markai/metadata.json").read_text())["KPlugin"]
        self.assertEqual(meta["Version"], "3.2")
        colores = (TEMA / "plasma/markai/colors").read_text()
        self.assertIn("ForegroundInactive=213,219,227", colores)
        self.assertIn("BackgroundNormal=10,13,23", colores)
        self.assertNotIn("200,200,206", colores)

    def test_ventanas_kvantum(self):
        sal = generar(TEMA / "kvantum" / "generar.py")
        self.addCleanup(shutil.rmtree, sal, True)
        for nombre, alfa, menu, desenfoque in (("Markai", "0.680", "0.740", "true"),
                                                ("MarkaiLigero", "0.930", "0.930", "false")):
            conf = (sal / nombre / f"{nombre}.kvconfig").read_text()
            svg = (sal / nombre / f"{nombre}.svg").read_text()
            doc = xml.dom.minidom.parseString(svg)
            ids = {g.getAttribute("id") for g in doc.getElementsByTagName("g")}
            pieza = lambda i: next(g for g in doc.getElementsByTagName("g") if g.getAttribute("id") == i).toxml()
            self.assertIn("translucent_windows=true", conf)
            self.assertIn(f"blurring={desenfoque}", conf)
            self.assertIn(f"popup_blurring={desenfoque}", conf)
            self.assertIn(f"blur_translucent={desenfoque}", conf)
            self.assertIn("reduce_window_opacity=0", conf, "nunca aclarar las letras")
            self.assertRegex(conf, r"\[WindowTranslucent\]\ninterior=true\ninterior.element=window")
            self.assertIn("soffice.bin", conf, "LibreOffice pinta su fondo: opaco con el mismo tinte")
            self.assertIn(f'fill="rgb(10, 13, 23)" fill-opacity="{alfa}"', pieza("window-normal"))
            self.assertIn(f'fill-opacity="{menu}"', pieza("menu-normal"))
            # JC 27/11: lo de dentro también es vidrio (con desenfoque); en ligeros, sólido y barato
            if desenfoque == "true":
                self.assertIn("base.color=#0A0D1740", conf)          # 76 % en total encima del 68 %
                self.assertIn('fill="rgb(10, 13, 23)" fill-opacity="0.625"', pieza("lineedit-normal"))   # 88 %
                self.assertIn("url(#c-menu-normal)", pieza("menu-normal-top"), "el canto de luz del menú")
            else:
                self.assertIn("base.color=#161A23\n", conf)
                self.assertIn('fill="rgb(22, 26, 35)" fill-opacity="1.000"', pieza("lineedit-normal"))
                self.assertNotIn("url(#", svg, "sin degradados en ligeros")
            # lo elegido: vidrio claro con texto blanco (la columna de Lugares pinta su texto con el color normal)
            self.assertIn('fill="rgb(255, 255, 255)" fill-opacity="0.160"', pieza("itemview-toggled"))
            self.assertIn("highlight.text.color=#FFFFFF", conf)
            self.assertIn("inactive.highlight.text.color=#FFFFFF", conf)
            self.assertNotIn("text.toggle.color=#0A0D17", conf)
            # cada elemento que usa la configuración existe con sus nueve piezas (si no, Kvantum pinta el suyo de serie)
            for elem in set(re.findall(r"^interior\.element=(\S+)", conf, re.M)):
                self.assertIn(f"{elem}-normal", ids, elem)
            for elem in set(re.findall(r"^frame\.element=(\S+)", conf, re.M)) - {"toolbar", "menubar"}:   # frame=false
                for lado in ("", "-top", "-bottom", "-left", "-right", "-topleft", "-topright", "-bottomleft", "-bottomright"):
                    self.assertIn(f"{elem}-normal{lado}", ids, f"{elem}-normal{lado}")
            for marca in ("checkbox-checked-normal", "radio-checked-normal", "arrow-down-normal", "slidercursor-normal",
                          "itemview-toggled", "menuitem-focused", "header-separator"):
                self.assertIn(marca, ids)
            self.assertEqual(len(ids), len(doc.getElementsByTagName("g")), "ningún id repetido")
            self.assertNotRegex(conf, r"#(?:[0-9A-Fa-f]{2})?(?:00[5-9A-Fa-f][0-9A-Fa-f]|2EB8E6|3f67a5|005ab4)", "nada azul")
            # los colores con transparencia van como #RRGGBBAA (así los lee Kvantum)
            for c in re.findall(r"^\S+\.color=(#\w+)$", conf, re.M):
                self.assertIn(len(c), (7, 9), c)

    def test_contraste_wcag_aa(self):
        """El texto sobre el vidrio ≥ 4,5:1 en el peor caso (una ventana blanca detrás). JC 27/11: también dentro."""
        gen = cargar("kvantum_generar", TEMA / "kvantum" / "generar.py")
        tinte, blanco = (10, 13, 23), (255, 255, 255)
        j = gen.JUEGOS["Markai"]
        ventana = sobre(tinte, j["ventana"], blanco)
        for alfa in (j["ventana"], j["lectura"], j["campo"], j["menu"], 0.93):
            fondo = sobre(tinte, alfa, blanco)
            self.assertGreaterEqual(contraste(hexa("#F2F4F7"), fondo), 4.5, alfa)
            self.assertGreaterEqual(contraste(hexa("#D5DBE3"), fondo), 4.5, alfa)
        # la base (lo que se lee) pintada encima del vidrio de la ventana da el total de «lectura»
        base = sobre(tinte, int("40", 16) / 255, ventana)
        self.assertAlmostEqual(base[0], sobre(tinte, j["lectura"], blanco)[0], delta=1.5)
        self.assertGreaterEqual(contraste(hexa("#F2F4F7"), base), 7)
        # botón (blanco al 6 % encima del vidrio) con su texto, y lo elegido (blanco al 16 %), sobre blanco
        self.assertGreaterEqual(contraste(hexa("#F2F4F7"), sobre(blanco, 0.06, ventana)), 4.5)
        self.assertGreaterEqual(contraste(hexa("#FFFFFF"), sobre(blanco, 0.16, ventana)), 4.5)
        self.assertGreaterEqual(contraste(hexa("#FFFFFF"), sobre(blanco, 0.16, base)), 4.5)
        self.assertGreaterEqual(contraste(hexa("#FFFFFF"), sobre(blanco, 0.14, sobre(tinte, j["menu"], blanco))), 4.5)
        # sin desenfoque: sólido
        self.assertGreaterEqual(contraste(hexa("#F2F4F7"), hexa("#161A23")), 7)
        self.assertGreaterEqual(contraste(hexa("#FFFFFF"), sobre(blanco, 0.16, hexa("#161A23"))), 7)
        self.assertGreaterEqual(contraste(hexa("#FFFFFF"), hexa("#3E4554")), 7)          # la selección de texto
        self.assertGreaterEqual(contraste(hexa("#0A0D17"), hexa("#E1E4EA")), 7)          # casillas marcadas
        self.assertGreaterEqual(contraste(hexa("#C4DCF5"), base), 4.5)                   # enlaces
        self.assertGreaterEqual(contraste(hexa("#C4DCF5"), ventana), 4.5)

    def test_colores_de_las_ventanas(self):
        colores = (TEMA / "colores" / "Markai.colors").read_text()
        grupos = dict(efectos.grupos_ini(colores)[1:])
        def valor(g, k):
            return efectos.valor_ini(colores, g, k)
        self.assertEqual(valor("Colors:Header", "BackgroundNormal"), "10,13,23,168")   # 66 %
        self.assertEqual(valor("Colors:Header][Inactive", "BackgroundNormal"), "10,13,23,168")
        self.assertEqual(valor("WM", "activeBackground"), "10,13,23,168")
        self.assertEqual(valor("Colors:View", "BackgroundNormal"), "22,26,35")        # sólido
        self.assertEqual(valor("Colors:Selection", "BackgroundNormal"), "225,228,234")
        self.assertEqual(valor("Colors:Selection", "ForegroundNormal"), "10,13,23")
        self.assertEqual(round(168 / 255, 2), 0.66)
        self.assertEqual(efectos.TITULO["completos"], "10,13,23,168")
        self.assertEqual(round(237 / 255, 2), 0.93)
        # el orden que necesita crear-tema.sh: los [Colors:*] seguidos, luego [General] y [WM] al final
        nombres = [n for n, _ in efectos.grupos_ini(colores)[1:]]
        self.assertLess(max(i for i, n in enumerate(nombres) if n.startswith("Colors:")), nombres.index("General"))
        self.assertEqual(nombres[-1], "WM")
        for g in grupos:
            self.assertFalse(g.startswith("Colors:") and not grupos[g], g)
        self.assertIn("CC-BY-SA-4.0", colores)


def valores(texto):
    """{(grupo, clave): valor} de un archivo de KDE (sin mirar el orden ni las líneas en blanco)."""
    return {(g, efectos.clave_de(l)): l.split("=", 1)[1].strip()
            for g, ls in efectos.grupos_ini(texto) for l in ls if efectos.clave_de(l)}


class EfectosEligeElVidrio(unittest.TestCase):
    """El modo liviano automático y la primera vez de cada persona, sin pisar lo que cambió a mano."""

    def setUp(self):
        self.cfg = pathlib.Path(tempfile.mkdtemp(prefix="markai-vidrio-cfg-"))
        self.addCleanup(shutil.rmtree, self.cfg, True)
        self.entorno = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.cfg), "MARKAI_HAY_KVANTUM": "1"})
        self.entorno.start()
        self.addCleanup(self.entorno.stop)

    def escribir(self, nombre, texto):
        ruta = self.cfg / nombre
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(texto)
        return ruta

    ANTES = ("[General]\nColorScheme=Markai\n\n[Colors:View]\nBackgroundNormal=255,255,255\nForegroundNormal=0,0,0\n\n"
             "[Colors:Window]\nBackgroundNormal=200,10,10\nForegroundNormal=0,0,0\n\n"
             "[Colors:Header]\nBackgroundNormal=0,0,0,215\n\n[KDE]\nwidgetStyle=Breeze\nAnimationDurationFactor=0.8\n\n"
             "[WM]\nactiveBackground=0,0,0,214\ninactiveBackground=18,18,20,214\nactiveForeground=255,255,255\n")

    def test_primera_vez_quita_solo_lo_de_markai_y_deshacer_lo_devuelve(self):
        kg = self.escribir("kdeglobals", self.ANTES)
        dd = self.escribir("kdedefaults/kdeglobals", "[KDE]\nwidgetStyle=Breeze\n\n[Colors:Button]\nBackgroundNormal=245,245,245\n")
        self.assertTrue(efectos.vidrio_una_vez())
        texto = kg.read_text()
        self.assertNotIn("255,255,255\nForegroundNormal=0,0,0", texto, "el blanco de antes, fuera")
        self.assertIn("[Colors:Window]\nBackgroundNormal=200,10,10", texto, "lo cambiado a mano se queda")
        self.assertNotIn("0,0,0,215", texto)
        self.assertNotIn("widgetStyle", texto)
        self.assertIn("AnimationDurationFactor=0.8", texto)
        self.assertIn("ColorScheme=Markai", texto)
        self.assertNotIn("activeBackground", texto)
        self.assertEqual(dd.read_text().strip(), "[KDE]")
        self.assertFalse(efectos.vidrio_una_vez(), "una sola vez")
        efectos.vidrio("completos")
        self.assertEqual(efectos.valor_ini((self.cfg / "Kvantum/kvantum.kvconfig").read_text(), "General", "theme"), "Markai")
        for grupo, clave in efectos.CLAVES_TITULO:
            self.assertEqual(efectos.valor_ini(kg.read_text(), grupo, clave), "10,13,23,168")
        efectos.vidrio("ligeros")
        self.assertEqual(efectos.valor_ini((self.cfg / "Kvantum/kvantum.kvconfig").read_text(), "General", "theme"),
                         "MarkaiLigero")
        self.assertEqual(efectos.valor_ini(kg.read_text(), "Colors:Header", "BackgroundNormal"), "10,13,23,237")
        # deshacer: todo como estaba
        self.assertTrue(efectos.deshacer_vidrio())
        self.assertEqual(valores(kg.read_text()), valores(self.ANTES))
        self.assertIn("widgetStyle=Breeze", dd.read_text())
        self.assertFalse((self.cfg / "Kvantum/kvantum.kvconfig").exists(), "lo puso Markai: fuera")
        self.assertFalse((self.cfg / "markai-vidrio-antes").exists())
        self.assertFalse(efectos.deshacer_vidrio())

    def test_deshacer_dura_y_respeta_lo_de_despues(self):
        """Revisión 26/11: --deshacer-vidrio no se repite solo al volver a entrar (marca que --aplicar respeta) y
        devuelve solo lo que quitó el vidrio: lo que la persona cambió después se queda."""
        kg = self.escribir("kdeglobals", self.ANTES)
        efectos.vidrio_una_vez()
        efectos.vidrio("completos")
        # después del vidrio, la persona cambia cosas suyas
        efectos.poner_valor(kg, "General", "font", "Noto Sans,11")
        efectos.poner_valor(kg, "Colors:View", "BackgroundNormal", "30,30,30")   # eligió otro color a mano
        self.assertTrue(efectos.deshacer_vidrio())
        t = kg.read_text()
        self.assertEqual(efectos.valor_ini(t, "General", "font"), "Noto Sans,11", "lo de después se queda")
        self.assertEqual(efectos.valor_ini(t, "Colors:View", "BackgroundNormal"), "30,30,30", "lo suyo manda")
        self.assertEqual(efectos.valor_ini(t, "Colors:View", "ForegroundNormal"), "0,0,0", "lo que faltaba, vuelve")
        self.assertEqual(efectos.valor_ini(t, "KDE", "widgetStyle"), "Breeze")
        self.assertEqual(efectos.valor_ini(t, "WM", "activeBackground"), "0,0,0,214")
        self.assertFalse(efectos.tiene_clave(t, "Colors:Header][Inactive", "BackgroundNormal"), "no estaba: fuera")
        self.assertTrue((self.cfg / efectos.SIN_VIDRIO).exists())
        # al volver a entrar (--aplicar), el vidrio no vuelve
        self.assertFalse(efectos.vidrio_una_vez())
        fuente = (RAIZ / "sistema" / "efectos").read_text()
        cuerpo = fuente[fuente.index("def aplicar(decision):"):]
        self.assertLess(cuerpo.index("if not sin_vidrio():"), cuerpo.index("vidrio_una_vez()"))
        self.assertEqual(kg.read_text(), t)

    def test_deshacer_con_copia_de_una_version_de_antes(self):
        """Sin quitado.json (la guardó un efectos de antes): vuelve lo que había y ya no está, sin pisar lo de ahora."""
        kg = self.escribir("kdeglobals", self.ANTES)
        efectos.vidrio_una_vez()
        (self.cfg / "markai-vidrio-antes" / "quitado.json").unlink()
        efectos.poner_valor(kg, "KDE", "widgetStyle", "Fusion")
        self.assertTrue(efectos.deshacer_vidrio())
        t = kg.read_text()
        self.assertEqual(efectos.valor_ini(t, "KDE", "widgetStyle"), "Fusion")
        self.assertEqual(efectos.valor_ini(t, "Colors:View", "BackgroundNormal"), "255,255,255")

    def test_respeta_lo_elegido_a_mano(self):
        kv = self.escribir("Kvantum/kvantum.kvconfig", "[General]\ntheme=KvFlat\n")
        kg = self.escribir("kdeglobals", "[KDE]\nwidgetStyle=Fusion\n\n[Colors:Header]\nBackgroundNormal=120,0,0\n")
        efectos.vidrio_una_vez()
        efectos.vidrio("completos")
        self.assertEqual(kv.read_text(), "[General]\ntheme=KvFlat\n")
        self.assertIn("widgetStyle=Fusion", kg.read_text())
        self.assertEqual(efectos.valor_ini(kg.read_text(), "Colors:Header", "BackgroundNormal"), "120,0,0")
        # las otras claves de la barra de título (no estaban): las de Markai
        self.assertEqual(efectos.valor_ini(kg.read_text(), "WM", "activeBackground"), "10,13,23,168")
        efectos.deshacer_vidrio()
        self.assertEqual(kv.read_text(), "[General]\ntheme=KvFlat\n", "el suyo se queda también al deshacer")

    def test_persona_nueva(self):
        """Desde /etc/skel: ya trae «Markai»; sin kdeglobals propio no hay nada que quitar."""
        self.escribir("Kvantum/kvantum.kvconfig", "[General]\ntheme=Markai\n")
        self.assertTrue(efectos.vidrio_una_vez())
        efectos.vidrio("ligeros")
        self.assertIn("theme=MarkaiLigero", (self.cfg / "Kvantum/kvantum.kvconfig").read_text())
        self.assertEqual(efectos.valor_ini((self.cfg / "kdeglobals").read_text(), "Colors:Header][Inactive",
                                           "BackgroundNormal"), "10,13,23,237")

    def test_sin_kvantum_no_quita_breeze(self):
        with mock.patch.dict(os.environ, {"MARKAI_HAY_KVANTUM": "0"}):
            kg = self.escribir("kdeglobals", "[KDE]\nwidgetStyle=Breeze\n")
            efectos.vidrio_una_vez()
            self.assertIn("widgetStyle=Breeze", kg.read_text())
            # revisión 26/11: no se marca como hecho, para que se aplique cuando llegue Kvantum
            self.assertFalse((self.cfg / "markai-vidrio-aplicado").exists())
            self.assertTrue(efectos.vidrio_una_vez())
        self.assertTrue(efectos.vidrio_una_vez(), "llegó Kvantum: ahora sí")
        self.assertNotIn("widgetStyle", kg.read_text())
        self.assertFalse(efectos.vidrio_una_vez())

    def test_aplicar_sube_la_version(self):
        """--aplicar vuelve a correr en cada equipo (versión nueva) y llama al vidrio antes de tocar KWin."""
        self.assertEqual(efectos.VERSION, "v3.2")   # revisión 02/12: la regla QtQuick llega sin subirla
        fuente0 = (RAIZ / "sistema" / "efectos").read_text()
        cuerpo0 = fuente0[fuente0.index("def aplicar(decision):"):fuente0.index("escribir = shutil.which")]
        self.assertIn("ventanas_qml(decision)", cuerpo0, "con la versión ya aplicada, la regla igual se pone")
        fuente = (RAIZ / "sistema" / "efectos").read_text()
        cuerpo = fuente[fuente.index("def aplicar(decision):"):]
        self.assertLess(cuerpo.index("vidrio_una_vez()"), cuerpo.index("for ajuste in AJUSTES"))
        self.assertLess(cuerpo.index("vidrio(decision)"), cuerpo.index("for ajuste in AJUSTES"))

    def test_vidrio_sistema(self):
        """La actualización en /etc/xdg/kdeglobals: los grupos de Markai de antes pasan al vidrio; los de un
        administrador se quedan; el estilo pasa a Kvantum."""
        viejo = (RAIZ / "sistema/debian/tema/colores/Markai.colors")
        etc = self.escribir("etc-kdeglobals", "[General]\nfont=Schibsted Grotesk,10\n\n[KDE]\nLookAndFeelPackage=org.markai.os\n\n"
                            "[Colors:View]\nBackgroundNormal=255,255,255\n\n[Colors:Window]\nBackgroundNormal=1,2,3\n\n"
                            "[WM]\nactiveBackground=0,0,0,214\nactiveFont=Schibsted Grotesk,10\n")
        efectos.vidrio_sistema(etc, viejo)
        t = etc.read_text()
        self.assertEqual(efectos.valor_ini(t, "Colors:View", "BackgroundNormal"), "22,26,35")
        self.assertEqual(efectos.valor_ini(t, "Colors:Window", "BackgroundNormal"), "1,2,3")
        self.assertEqual(efectos.valor_ini(t, "Colors:Header", "BackgroundNormal"), "10,13,23,168")
        self.assertEqual(efectos.valor_ini(t, "KDE", "widgetStyle"), "kvantum")
        self.assertEqual(efectos.valor_ini(t, "KDE", "LookAndFeelPackage"), "org.markai.os")
        self.assertEqual(efectos.valor_ini(t, "WM", "activeBackground"), "10,13,23,168")
        self.assertEqual(efectos.valor_ini(t, "WM", "activeFont"), "Schibsted Grotesk,10")
        self.assertEqual(efectos.valor_ini(t, "General", "font"), "Schibsted Grotesk,10")
        r = subprocess.run([sys.executable, str(RAIZ / "sistema/efectos"), "--vidrio-sistema", str(etc), str(viejo)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(etc.read_text(), t, "dos veces, lo mismo")

    def test_vidrio_sistema_sin_kvantum(self):
        """Revisión 26/11: sin Kvantum no se pone widgetStyle=kvantum (las ventanas se quedarían sin estilo)."""
        viejo = (RAIZ / "sistema/debian/tema/colores/Markai.colors")
        with mock.patch.dict(os.environ, {"MARKAI_HAY_KVANTUM": "0"}):
            etc = self.escribir("etc-kdeglobals", "[KDE]\nLookAndFeelPackage=org.markai.os\n")
            efectos.vidrio_sistema(etc, viejo)
            self.assertEqual(efectos.valor_ini(etc.read_text(), "KDE", "widgetStyle"), "")
            etc2 = self.escribir("etc-kdeglobals-2", "[General]\nfont=x\n")
            efectos.vidrio_sistema(etc2, viejo)
            self.assertFalse(efectos.tiene_clave(etc2.read_text(), "KDE", "widgetStyle"))
            self.assertEqual(efectos.valor_ini(etc.read_text(), "Colors:Header", "BackgroundNormal"), "10,13,23,168",
                             "lo demás del vidrio, sí")

    def test_claro_y_oscuro_de_preferencias_son_markai(self):
        """JC 30/11 (Asus): «Claro» y «Oscuro» de Preferencias → Apariencia ponían BreezeLight/BreezeDark y la barra y los
        títulos quedaban opacos. Los dos apuntan a Markai (ISO y actualización) y, si algo lo pisa, se repone. JC 30/11
        (cristal claro): «Claro» es el claro de Markai (si está puesto; si no, el oscuro, como antes)."""
        crear = (TEMA / "crear-tema.sh").read_text()
        self.assertIn("DefaultLightLookAndFeel=org.markai.os.claro\nDefaultDarkLookAndFeel=org.markai.os\n", crear)
        with mock.patch.dict(os.environ, {"MARKAI_ASPECTOS": str(self.cfg / "no-hay")}):
            etc = self.escribir("etc-kdeglobals", "[KDE]\nLookAndFeelPackage=org.markai.os\n")
            efectos.vidrio_sistema(etc, RAIZ / "sistema/debian/tema/colores/Markai.colors")
            t = etc.read_text()
            self.assertEqual(efectos.valor_ini(t, "KDE", "DefaultLightLookAndFeel"), "org.markai.os")
            self.assertEqual(efectos.valor_ini(t, "KDE", "DefaultDarkLookAndFeel"), "org.markai.os")
        with mock.patch.dict(os.environ, {"MARKAI_ASPECTOS": str(TEMA / "lnf")}):
            efectos.vidrio_sistema(etc, RAIZ / "sistema/debian/tema/colores/Markai.colors")   # el de antes pasa al claro
            t = etc.read_text()
            self.assertEqual(efectos.valor_ini(t, "KDE", "DefaultLightLookAndFeel"), "org.markai.os.claro")
            self.assertEqual(efectos.valor_ini(t, "KDE", "DefaultDarkLookAndFeel"), "org.markai.os")
            otro = self.escribir("etc-kdeglobals-otro", "[KDE]\nDefaultLightLookAndFeel=org.empresa.claro\n")
            efectos.vidrio_sistema(otro, RAIZ / "sistema/debian/tema/colores/Markai.colors")
            self.assertEqual(efectos.valor_ini(otro.read_text(), "KDE", "DefaultLightLookAndFeel"), "org.empresa.claro",
                             "lo que puso un administrador se queda")

    def test_reponer_vidrio(self):
        """--reponer-vidrio: del Breeze opaco vuelve el vidrio; el esquema de otra persona se respeta; sin cambios, nada."""
        ordenes = []
        with mock.patch.object(efectos, "leer", lambda cmd, espera=4: ordenes.append(cmd) or ""), \
                mock.patch.object(efectos.shutil, "which", lambda c: "/usr/bin/" + c), \
                mock.patch.dict(os.environ, {"MARKAI_HAY_KVANTUM": "1", "MARKAI_COLORES": str(TEMA / "colores/Markai.colors"),
                                             "MARKAI_TEMA_PLASMA": str(TEMA)}):
            cfg = efectos.configuracion()
            (cfg / "kdeglobals").write_text("[General]\nColorScheme=BreezeLight\n\n[KDE]\nwidgetStyle=Breeze\n")
            (cfg / "plasmarc").write_text("[Theme]\nname=default\n")
            self.assertTrue(efectos.reponer_vidrio("completos"))
            self.assertIn(["plasma-apply-colorscheme", "Markai"], ordenes)
            self.assertIn(["plasma-apply-desktoptheme", "markai"], ordenes)
            self.assertEqual(efectos.valor_ini((cfg / "kdeglobals").read_text(), "KDE", "widgetStyle"), "kvantum")
            ordenes.clear()
            # esquema de la persona y barra de título sólida con el esquema de Markai
            (cfg / "kdeglobals").write_text("[General]\nColorScheme=Markai\n\n[Colors:Header]\nBackgroundNormal=255,255,255\n"
                                            "\n[KDE]\nwidgetStyle=kvantum\n")
            (cfg / "plasmarc").write_text("[Theme]\nname=markai\n")
            self.assertTrue(efectos.reponer_vidrio("completos"))
            self.assertEqual(ordenes, [])
            self.assertEqual(efectos.valor_ini((cfg / "kdeglobals").read_text(), "Colors:Header", "BackgroundNormal"),
                             "10,13,23,168")
            self.assertFalse(efectos.reponer_vidrio("completos"), "ya está: no toca nada")
            (cfg / "kdeglobals").write_text("[General]\nColorScheme=MiEsquema\n")
            self.assertFalse(efectos.reponer_vidrio("completos"))
            self.assertEqual(ordenes, [])

    def test_reponer_sin_medir_y_sin_tope(self):
        """Revisión 30/11: reponer usa la decisión guardada al entrar (no pregunta a KWin ni a eglinfo) y la unidad no
        se queda parada si se cambia el aspecto muchas veces seguidas."""
        cfg = efectos.configuracion()
        (cfg / "markai-efectos-aplicado").write_text(f"ligeros {efectos.VERSION}\n")
        with mock.patch.object(efectos, "renderizador", side_effect=AssertionError("no se mide")):
            self.assertEqual(efectos.decision_guardada(), "ligeros")
        (cfg / "markai-efectos-aplicado").unlink()
        with mock.patch.object(efectos, "decidir", return_value=("completos", [])):
            self.assertEqual(efectos.decision_guardada(), "completos", "sin nada guardado, como siempre")
        ruta = RAIZ / "v3" / "sistema"
        camino = (ruta / "markai-vidrio.path").read_text()
        self.assertIn("TriggerLimitIntervalSec=0\n", camino)
        for f in ("kdeglobals", "plasmarc", "kdedefaults/kdeglobals", "kdedefaults/plasmarc"):
            self.assertIn(f"PathChanged=%h/.config/{f}\n", camino, "VM 2912: también lo que escribe un aspecto")
        self.assertIn('reponer_hasta_estable(decision_guardada())', (RAIZ / "sistema/efectos").read_text(),
                      "repone hasta que KDE deja de escribir")
        servicio = (ruta / "markai-vidrio.service").read_text()
        self.assertIn("StartLimitIntervalSec=0\n", servicio)
        self.assertIn("ExecStartPre=/usr/bin/sleep 0.3\n", servicio)


class VentanasQtQuickDeVidrio(unittest.TestCase):
    """JC 02/12: «Configurar escritorio y fondo» (y Preferencias, Centro de información, Monitor del sistema…) se veía
    opaca, no como las ventanas de Kvantum: son QtQuick (Kirigami pinta el fondo opaco del esquema) y Kvantum no las
    alcanza. Regla de ventana de KWin con la opacidad, solo para esas clases; y Plasma se reinicia al cambiar el tema
    de Kvantum (no lo vuelve a leer: casillas sin borde y campos negros tras pasar de oscuro a claro)."""

    def setUp(self):
        self.cfg = pathlib.Path(tempfile.mkdtemp(prefix="markai-qml-cfg-"))
        self.addCleanup(shutil.rmtree, self.cfg, True)
        e = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.cfg), "MARKAI_HAY_KVANTUM": "1"})
        e.start()
        self.addCleanup(e.stop)
        self.ordenes = []
        p = mock.patch.object(efectos, "leer", lambda cmd, espera=4: self.ordenes.append(cmd) or "")
        p.start()
        self.addCleanup(p.stop)
        self.ruta = self.cfg / "kwinrulesrc"

    def regla(self):
        return {c: efectos.valor_ini(self.ruta.read_text(), efectos.REGLA_QML, c)
                for c in ("wmclass", "wmclassmatch", "types", "opacityactive", "opacityactiverule", "opacityinactive")}

    def test_la_regla_se_pone_con_la_opacidad_de_cada_modo(self):
        self.assertTrue(efectos.ventanas_qml("completos"))
        r = self.regla()
        self.assertEqual((r["opacityactive"], r["opacityinactive"], r["opacityactiverule"]), ("88", "88", "2"))
        self.assertEqual(r["wmclassmatch"], "3", "expresión regular")
        self.assertEqual(r["types"], "33", "ventana normal o diálogo")
        self.assertEqual(efectos.valor_ini(self.ruta.read_text(), "General", "rules"), "markai-vidrio")
        self.assertEqual(efectos.valor_ini(self.ruta.read_text(), "General", "count"), "1")
        self.assertIn(["qdbus6", "org.kde.KWin", "/KWin", "reconfigure"], self.ordenes, "KWin relee")
        self.ordenes.clear()
        self.assertFalse(efectos.ventanas_qml("completos"), "sin cambios, no escribe ni avisa")
        self.assertEqual(self.ordenes, [])
        self.assertTrue(efectos.ventanas_qml("ligeros"))
        self.assertEqual(self.regla()["opacityactive"], "95", "ligeros: casi opaca, sin gasto")

    def test_las_clases_son_las_de_qtquick_y_nunca_las_de_kvantum(self):
        patron = re.compile(efectos.CLASES_QML)
        for clase in ("org.kde.plasmashell", "systemsettings", "org.kde.kinfocenter", "kcm_fonts", "kcm_colors",
                      "org.kde.plasma-systemmonitor", "org.kde.plasma.emojier"):
            self.assertRegex(clase, patron, clase)
        # estas ya tienen el vidrio de Kvantum: la regla las dejaría más transparentes de lo medido
        for clase in ("org.kde.dolphin", "org.kde.konsole", "org.kde.kate", "org.kde.kcalc", "org.kde.okular",
                      "plasmashell", "markai-dock", "markai-cara", "firefox", "libreoffice-writer", "org.kde.gwenview"):
            self.assertNotRegex(clase, patron, clase)
        # «plasmashell» a secas (el panel, el escritorio, los menús) no es una ventana normal: además el tipo lo filtra
        self.assertEqual(int(self.regla_tipos()) & 1, 1)

    def regla_tipos(self):
        efectos.ventanas_qml("completos")
        return self.regla()["types"]

    def test_las_reglas_de_la_persona_se_quedan_y_el_formato_de_antes_se_entiende(self):
        self.ruta.write_text("[General]\ncount=2\n\n[1]\nDescription=Mía\nwmclass=firefox\n\n"
                             "[2]\nDescription=Otra\nwmclass=konsole\n")
        self.assertTrue(efectos.ventanas_qml("completos"))
        t = self.ruta.read_text()
        self.assertEqual(efectos.valor_ini(t, "General", "rules"), "1,2,markai-vidrio")
        self.assertEqual(efectos.valor_ini(t, "General", "count"), "3")
        self.assertEqual(efectos.valor_ini(t, "1", "Description"), "Mía")
        self.assertEqual(efectos.valor_ini(t, "2", "wmclass"), "konsole")
        self.assertTrue(efectos.quitar_ventanas_qml())
        t = self.ruta.read_text()
        self.assertEqual(efectos.valor_ini(t, "General", "rules"), "1,2")
        self.assertEqual(efectos.valor_ini(t, "General", "count"), "2")
        self.assertEqual(efectos.valor_ini(t, "1", "Description"), "Mía")
        self.assertNotIn("markai-vidrio", t)
        self.assertFalse(efectos.quitar_ventanas_qml(), "ya no hay nada que quitar")

    def test_el_vidrio_la_pone_y_deshacer_la_quita(self):
        efectos.vidrio("ligeros", claro=False)
        self.assertEqual(self.regla()["opacityactive"], "95")
        efectos.vidrio("completos", claro=True)
        self.assertEqual(self.regla()["opacityactive"], "88", "al cambiar de modo se actualiza")
        efectos.deshacer_vidrio(marca=False)
        self.assertNotIn("markai-vidrio", self.ruta.read_text(), "también sin copia de antes")

    def test_sin_vidrio_no_hay_regla(self):
        """La persona quitó el vidrio (--deshacer-vidrio): --aplicar y --reponer-vidrio no lo vuelven a poner."""
        efectos.vidrio("completos", claro=False)
        efectos.deshacer_vidrio(marca=True)
        self.assertTrue((self.cfg / efectos.SIN_VIDRIO).exists())
        self.assertFalse(efectos.reponer_vidrio("completos"))
        self.assertNotIn("markai-vidrio", self.ruta.read_text() if self.ruta.exists() else "")

    def test_plasma_se_reinicia_solo_si_cambia_el_tema_de_kvantum(self):
        kv = self.cfg / "Kvantum/kvantum.kvconfig"
        kv.parent.mkdir(parents=True)
        kv.write_text("[General]\ntheme=MarkaiLigero\n")
        with mock.patch.object(efectos, "reiniciar_plasma") as reinicio:
            efectos.vidrio("ligeros", claro=False)
            reinicio.assert_not_called()          # ya era el que toca
            efectos.vidrio("ligeros", claro=True)
            reinicio.assert_called_once_with()    # de oscuro a claro
        self.assertEqual(efectos.valor_ini(kv.read_text(), "General", "theme"), "MarkaiClaroLigero")
        kv.write_text("[General]\ntheme=KvAdapta\n")   # el tema de otra persona: ni se toca ni se reinicia nada
        with mock.patch.object(efectos, "reiniciar_plasma") as reinicio:
            efectos.vidrio("ligeros", claro=True)
            reinicio.assert_not_called()

    def test_el_reinicio_usa_try_restart_y_nunca_en_pruebas(self):
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.cfg)}):
            efectos.reiniciar_plasma()
        self.assertEqual(self.ordenes, [], "con otra configuración (pruebas) no toca la sesión")
        casa = pathlib.Path.home() / ".config"
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(casa)}):
            efectos.reiniciar_plasma()
        # revisión 02/12: Plasma a medio arrancar (no «active»): no se reinicia
        self.assertEqual(self.ordenes, [["systemctl", "--user", "is-active", "plasma-plasmashell.service"]])
        self.ordenes.clear()
        activo = lambda cmd, espera=4: self.ordenes.append(cmd) or ("active\n" if "is-active" in cmd else "")
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(casa)}), mock.patch.object(efectos, "leer", activo):
            efectos.reiniciar_plasma()
        self.assertEqual(self.ordenes, [["systemctl", "--user", "is-active", "plasma-plasmashell.service"],
                                        ["systemctl", "--user", "--no-block", "try-restart", "plasma-plasmashell.service"],
                                        # JC 07/12: también el portal (la ventana «Cargar archivos» salía a medias)
                                        ["systemctl", "--user", "--no-block", "try-restart",
                                         "plasma-xdg-desktop-portal-kde.service"]])
        self.ordenes.clear()
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(casa), "MARKAI_SIN_REINICIO": "1"}):
            efectos.reiniciar_plasma()
        self.assertEqual(self.ordenes, [])

    def test_en_la_actualizacion_y_el_deshacer(self):
        plantilla = (RAIZ / "sistema/actualizacion/plantilla.sh").read_text()
        # efectos (con la regla) ya viaja en la actualización y la ISO; no hay archivos nuevos que añadir a RUTAS_SISTEMA
        rutas = re.search(r'^RUTAS_SISTEMA="([^"]+)"', plantilla, re.M).group(1).split()
        self.assertIn("usr/lib/markai/efectos", rutas)
        deshacer = plantilla[plantilla.index("if [[ ${1:-} == --deshacer ]]; then"):]
        # la regla de ventana se quita aunque la persona no tenga copia de antes
        self.assertIn("-f $h/.config/kwinrulesrc", deshacer)
        self.assertLess(deshacer.index("kwinrulesrc"), deshacer.index("--deshacer-vidrio"))


class EnLaISOYEnLaActualizacion(unittest.TestCase):

    def test_crear_tema(self):
        crear = (TEMA / "crear-tema.sh").read_text()
        self.assertIn('python3 "$ORIGEN/kvantum/generar.py" /usr/share/Kvantum', crear)
        self.assertIn("/etc/skel/.config/Kvantum/kvantum.kvconfig <<'KVANTUM'\n[General]\ntheme=Markai\nKVANTUM", crear)
        self.assertRegex(crear, r"\[KDE\]\nLookAndFeelPackage=org.markai.os\n#[^\n]*\nwidgetStyle=kvantum\n")
        self.assertIn('install -D -m 644 /dev/stdin "/etc/xdg/$g/settings.ini"', crear)
        self.assertIn("gtk-application-prefer-dark-theme=true", crear)
        self.assertIn("widgetStyle=kvantum", (TEMA / "lnf/org.markai.os/contents/defaults").read_text())
        self.assertNotIn("widgetStyle=Breeze", (TEMA / "lnf/org.markai.os/contents/defaults").read_text())

    def test_iso(self):
        iso = (RAIZ / "sistema" / "ubuntu" / "hacer-iso-ubuntu.sh").read_text()
        lista = iso[iso.index("\nhplip\n"):iso.index("\nunattended-upgrades\n")].split()
        for p in ("qt6-style-kvantum", "qt5-style-kvantum", "breeze-gtk-theme", "kde-config-gtk-style"):
            self.assertIn(p, lista)
        self.assertIn("ERROR: el vidrio de Markai no quedó en todo el sistema", iso)
        self.assertIn('"$C/usr/share/Kvantum/Markai/Markai.kvconfig"', iso)
        self.assertIn("grep -qx 'theme=Markai' \"$C/etc/skel/.config/Kvantum/kvantum.kvconfig\"", iso)

    def test_actualizacion(self):
        plantilla = (RAIZ / "sistema/actualizacion/plantilla.sh").read_text()
        hacer = (RAIZ / "sistema/actualizacion/hacer-actualizacion.sh").read_text()
        rutas = re.search(r'^RUTAS_SISTEMA="([^"]+)"', plantilla, re.M).group(1).split()
        for r in ("usr/share/Kvantum/Markai", "usr/share/Kvantum/MarkaiLigero", "usr/share/color-schemes/Markai.colors",
                  "usr/lib/markai/efectos", "etc/xdg/kdeglobals", "etc/skel/.config/Kvantum/kvantum.kvconfig",
                  "etc/xdg/gtk-3.0/settings.ini", "usr/share/plasma/look-and-feel/org.markai.os/contents/defaults"):
            self.assertIn(r, rutas)
        self.assertIn("/usr/lib/markai/efectos --vidrio-sistema /etc/xdg/kdeglobals /usr/share/color-schemes/Markai.colors",
                      plantilla)
        self.assertRegex(plantilla, r'OPCIONALES="[^"]*qt6-style-kvantum qt5-style-kvantum\b')
        # deshacer: lo de cada persona ANTES de volver a la copia (el efectos de antes no sabe hacerlo)
        deshacer = plantilla[plantilla.index("if [[ ${1:-} == --deshacer ]]; then"):]
        self.assertLess(deshacer.index("--deshacer-vidrio"), deshacer.index("if ! volver_a_la_copia; then"))
        self.assertIn("py_compile.compile(sys.argv[1], cfile=sys.argv[2], doraise=True)' \\\n    /usr/lib/markai/efectos",
                      plantilla)
        for f in ('python3 "$T/sistema/debian/tema/kvantum/generar.py" "$C/tema/kvantum"', 'cp "$T/sistema/efectos" "$C/lib/efectos"',
                  '"$C/tema/Markai.colors"', '"$C/tema/lnf-defaults"', "sistema/debian/tema/kvantum"):
            self.assertIn(f, hacer)

    def test_licencias_y_creditos(self):
        self.assertTrue((TEMA / "kvantum/generar.py").read_text().startswith("#!/usr/bin/env python3\n# SPDX-License-Identifier: GPL-3.0-or-later"))
        sal = generar(TEMA / "kvantum" / "generar.py")
        self.addCleanup(shutil.rmtree, sal, True)
        for conf in sal.rglob("*.kvconfig"):
            self.assertTrue(conf.read_text().startswith("# SPDX-License-Identifier: CC-BY-SA-4.0"), conf)
            self.assertIn("author=Markai Studio", conf.read_text())
        for svg in sal.rglob("*.svg"):
            self.assertIn("CC-BY-SA-4.0 Markai Studio", svg.read_text())
        self.assertEqual(json.loads((TEMA / "plasma/markai/metadata.json").read_text())["KPlugin"]["License"], "CC-BY-SA-4.0")
        creditos = (RAIZ / "CREDITOS.md").read_text()
        self.assertRegex(creditos, r"Kvantum[^\n]*qt6-style-kvantum[^\n]*Pedram Pourang[^\n]*GPL-3\.0-or-later")
        self.assertIn("`breeze-gtk-theme`, `kde-config-gtk-style`", creditos)


if __name__ == "__main__":
    unittest.main()
