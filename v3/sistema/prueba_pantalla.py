# SPDX-License-Identifier: GPL-3.0-or-later
"""El tamaño de todo en cada pantalla (JC 20/11, Asus 1366×768: «todo se ve muy grande, como un Windows sin el driver
de video» y «la barra de abajo tapa los botones de las ventanas»).   python3 -m unittest prueba_pantalla (en v3/sistema)

1. escala: corrige la escala automática solo cuando deja la pantalla diminuta, una vez por pantalla.
2. Medidas: el dock, la barra de arriba y el inicio salen del alto lógico de la pantalla con las MISMAS cuentas (se
   leen de los propios .qml/.js); a 768 de alto el dock es tipo Mac y deja su zona exclusiva justo encima del cristal.
"""
import importlib.machinery
import importlib.util
import math
import pathlib
import re
import unittest

AQUI = pathlib.Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
_c = importlib.machinery.SourceFileLoader("escala", str(AQUI / "escala"))
escala = importlib.util.module_from_spec(importlib.util.spec_from_loader("escala", _c))
_c.exec_module(escala)

DOCK = RAIZ / "v3" / "dock" / "qml" / "Dock.qml"
INICIO = RAIZ / "v3" / "cara" / "qml" / "Inicio.qml"
DISPOSICION = RAIZ / "sistema" / "debian" / "tema" / "lnf" / "org.markai.os" / "contents" / "layouts" / \
    "org.kde.plasma.desktop-layout.js"


def salida(nombre="eDP-1", nativa=(1366, 768), actual=None, escala_=1.0, mm=(309, 174), **mas):
    modos = [{"id": "1", "size": {"width": nativa[0], "height": nativa[1]}, "refreshRate": 60.0},
             {"id": "2", "size": {"width": 1024, "height": 768}, "refreshRate": 60.0},
             {"id": "3", "size": {"width": 800, "height": 600}, "refreshRate": 60.0}]
    ids = {(m["size"]["width"], m["size"]["height"]): m["id"] for m in modos}
    o = {"name": nombre, "connected": True, "enabled": True, "type": 7, "modes": modos, "preferredModes": ["1"],
         "currentModeId": ids.get(actual or nativa, "1"), "scale": escala_,
         "sizeMM": {"width": mm[0], "height": mm[1]}}
    o.update(mas)
    return o


class Escala(unittest.TestCase):
    def test_asus_con_tamano_falso_vuelve_al_100(self):
        # EDID con la proporción (160×90 mm) y sin tapa detectada: KWin lo pone al 145 % → 942×530 lógicos
        partes, vistas, notas = escala.revisar([salida(escala_=1.45, mm=(160, 90))], {})
        self.assertEqual(partes, ["output.eDP-1.scale.1"])
        self.assertEqual(len(vistas), 1)
        self.assertTrue(any("942×530" in n for n in notas), notas)

    def test_por_debajo_de_su_resolucion(self):
        partes, _, _ = escala.revisar([salida(actual=(1024, 768))], {})
        self.assertEqual(partes, ["output.eDP-1.mode.1"])

    def test_pantallas_bien_no_se_tocan(self):
        casos = [salida(),                                                            # Asus al 100 %
                 salida(nombre="HDMI-A-1", nativa=(3840, 2160), escala_=2.0, mm=(600, 340), type=6),  # 4K al 200 %
                 salida(nativa=(1920, 1080), escala_=1.5, mm=(294, 165)),             # 13" 1080 al 150 %: 1280×720
                 salida(nativa=(2560, 1600), escala_=1.6, mm=(302, 189))]             # 14" 2,5K al 160 %: 1600×1000
        for o in casos:
            partes, vistas, _ = escala.revisar([o], {})
            self.assertEqual(partes, [], o["name"])
            self.assertEqual(list(vistas.values()), [{"bien": True}])

    def test_1080_demasiado_grande(self):
        partes, _, _ = escala.revisar([salida(nativa=(1920, 1080), escala_=1.75, mm=(160, 90))], {})
        self.assertEqual(partes, ["output.eDP-1.scale.1.5"])

    def test_solo_la_primera_vez(self):
        o = salida(escala_=1.45, mm=(160, 90))
        _, vistas, _ = escala.revisar([o], {})
        partes, otra_vez, _ = escala.revisar([o], vistas)   # la persona la volvió a poner al 145 % en Ajustes
        self.assertEqual(partes, [])
        self.assertEqual(otra_vez, vistas)

    def test_la_que_kwin_ya_conocia_se_respeta(self):
        # revisión 20/11: un monitor conectado a mitad de sesión y puesto al 175 % a propósito no se cambia al entrar
        # la vez siguiente (no estaba en pantallas.json, pero KWin ya lo tenía guardado antes de arrancar)
        monitor = salida(nombre="HDMI-A-1", nativa=(1920, 1080), escala_=1.75, mm=(160, 90))
        partes, vistas, notas = escala.revisar([monitor], {}, {"HDMI-A-1"})
        self.assertEqual(partes, [])
        self.assertEqual(vistas, {"HDMI-A-1|1920x1080|160x90": {"de_kwin": True}})
        partes, _, _ = escala.revisar([monitor], {}, {"eDP-1"})   # otra salida conocida: esta sí es nueva
        self.assertEqual(partes, ["output.HDMI-A-1.scale.1.5"])

    def test_lo_que_guarda_kwin(self):
        import json
        guardado = [{"name": "outputs", "data": [
            {"edidIdentifier": "SDC 16677 0 0 2022 0", "connectorName": "eDP-1", "mode": {"width": 1366},
             "scale": 1.45},
            {"edidHash": "abc", "connectorName": "HDMI-A-1", "scale": 1.75},
            {"connectorName": "x;rm -rf"}]},
            {"name": "setups", "data": [{"lidClosed": False, "outputs": [{"enabled": True, "outputIndex": 0}]}]}]
        self.assertEqual(escala.de_kwin(json.dumps(guardado)), {"eDP-1", "HDMI-A-1"})
        self.assertEqual(escala.de_kwin("no es json"), set())
        self.assertEqual(escala.de_kwin("[]"), set())

    def test_sin_modo_preferido_no_cambia_la_resolucion(self):
        # revisión 20/11: antes tomaba el modo de más píxeles, que puede ser uno enorme que la pantalla no aguanta
        o = salida(actual=(1024, 768), preferredModes=[])
        o["modes"].append({"id": "9", "size": {"width": 4096, "height": 2160}, "refreshRate": 24.0})
        partes, vistas, _ = escala.revisar([o], {})
        self.assertEqual(partes, [])
        self.assertIn("eDP-1|1024x768|309x174", vistas)
        o = salida(actual=(1024, 768), preferredModes=[], escala_=1.5)   # la escala sí se mira, con el modo de ahora
        partes, _, _ = escala.revisar([o], {})
        self.assertEqual(partes, ["output.eDP-1.scale.1"])

    def test_apagadas_y_nombres_raros_fuera(self):
        partes, vistas, _ = escala.revisar([salida(enabled=False, escala_=2.0),
                                            salida(nombre="x;rm -rf", escala_=2.0)], {})
        self.assertEqual((partes, vistas), ([], {}))

    def test_escala_sana(self):
        self.assertEqual(escala.escala_sana(1366, 768), 1.0)
        self.assertEqual(escala.escala_sana(1920, 1080), 1.5)
        self.assertEqual(escala.escala_sana(3840, 2160), 3.0)
        self.assertEqual(escala.escala_sana(1600, 900), 1.25)   # justo 1280×720 lógicos
        self.assertEqual(escala.escala_sana(1440, 900), 1.0)    # 1,125: entre 100 y 120 % se ve borroso
        self.assertGreaterEqual(1080 / escala.escala_sana(1920, 1080), escala.MIN_ALTO)

    def test_de_punta_a_punta(self):
        """Con un kscreen-doctor falso: una sola orden, se apunta la pantalla y la vez siguiente no hace nada."""
        import io
        import json
        import os
        import tempfile
        from unittest import mock
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-escala-"))
        ordenes = d / "ordenes"
        (d / "kscreen-doctor").write_text(
            "#!/bin/sh\nif [ \"$1\" = -j ]; then echo 'kscreen.doctor: aviso'; cat \"%s\"; else echo \"$@\" >> \"%s\"; fi\n"
            % (d / "salidas.json", ordenes))
        (d / "kscreen-doctor").chmod(0o755)
        (d / "salidas.json").write_text(json.dumps({"outputs": [salida(escala_=1.45, mm=(160, 90))]}))
        estado = d / "estado" / "pantallas.json"
        with mock.patch.dict(os.environ, {"PATH": f"{d}:{os.environ.get('PATH', '')}"}), \
                mock.patch.object(escala, "ESTADO", estado), mock.patch.object(escala, "FOTO", d / "sin-foto.json"), \
                mock.patch("sys.stderr", io.StringIO()) as registro:
            self.assertEqual(escala.main([]), 0)
            self.assertEqual(ordenes.read_text().split(), ["output.eDP-1.scale.1"])
            self.assertIn("eDP-1|1366x768|160x90", json.loads(estado.read_text()))
            self.assertEqual(escala.main([]), 0)
            self.assertEqual(len(ordenes.read_text().splitlines()), 1)
        self.assertIn("942×530", registro.getvalue())

    def test_foto_antes_de_kwin(self):
        """`escala --foto` (antes de KWin) apunta lo que KWin ya tenía; la revisión al entrar lo respeta."""
        import io
        import json
        import os
        import tempfile
        from unittest import mock
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-escala-"))
        ordenes = d / "ordenes"
        (d / "kscreen-doctor").write_text(
            "#!/bin/sh\nif [ \"$1\" = -j ]; then cat \"%s\"; else echo \"$@\" >> \"%s\"; fi\n" % (d / "salidas.json", ordenes))
        (d / "kscreen-doctor").chmod(0o755)
        (d / "salidas.json").write_text(json.dumps({"outputs": [
            salida(escala_=1.45, mm=(160, 90)),
            salida(nombre="HDMI-A-1", nativa=(1920, 1080), escala_=1.75, mm=(160, 90))]}))
        kwin = d / "kwinoutputconfig.json"
        kwin.write_text(json.dumps([{"name": "outputs", "data": [{"connectorName": "HDMI-A-1", "scale": 1.75}]}]))
        with mock.patch.dict(os.environ, {"PATH": f"{d}:{os.environ.get('PATH', '')}"}), \
                mock.patch.object(escala, "ESTADO", d / "estado" / "pantallas.json"), \
                mock.patch.object(escala, "KWIN", kwin), mock.patch.object(escala, "FOTO", d / "foto.json"), \
                mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(escala.main(["--foto"]), 0)
            self.assertEqual(json.loads((d / "foto.json").read_text()), ["HDMI-A-1"])
            kwin.write_text(json.dumps([{"name": "outputs", "data": [{"connectorName": "HDMI-A-1"},
                                                                      {"connectorName": "eDP-1"}]}]))  # KWin, ya dentro
            self.assertEqual(escala.main([]), 0)
        self.assertEqual(ordenes.read_text().split(), ["output.eDP-1.scale.1"], "solo la que KWin vio por primera vez")

    def test_sin_kwin_guardado_la_foto_vacia(self):
        import io
        import json
        import tempfile
        from unittest import mock
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-escala-"))
        with mock.patch.object(escala, "KWIN", d / "no-existe.json"), mock.patch.object(escala, "FOTO", d / "f.json"), \
                mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(escala.main(["--foto"]), 0)
            self.assertEqual(json.loads((d / "f.json").read_text()), [])
            self.assertEqual(escala.de_antes(), set())
        with mock.patch.object(escala, "FOTO", d / "nada.json"):
            self.assertEqual(escala.de_antes(), set(), "sin foto: como siempre")


def js_round(x):
    return math.floor(x + 0.5)


def js(expr, **v):
    """Evalúa una cuenta de QML/JS sencilla (Math.round/max/min y variables) como lo haría JavaScript."""
    py = expr.replace("Math.round", "js_round").replace("Math.max", "max").replace("Math.min", "min")
    return eval(py, {"js_round": js_round, "max": max, "min": min, "__builtins__": {}}, v)  # noqa: S307


def propiedad(texto, nombre):
    m = re.search(rf"readonly property (?:real|int) {nombre}: (.+?)(?:\s+//.*)?$", texto, re.M)
    assert m, f"falta {nombre}"
    return m.group(1).strip()


def dock(alto, tam=1):
    """Medidas del dock (px lógicos) con las cuentas de Dock.qml (tam: el tamaño de todo, JC 22/11)."""
    t = DOCK.read_text()
    base = js(propiedad(t, "base"), altoPantalla=alto, tam=tam)
    relleno = js(propiedad(t, "relleno"), base=base)
    margen = js(propiedad(t, "margen"), base=base)
    cristal = js(propiedad(t, "altoCristal"), base=base, relleno=relleno)
    return {"icono": base, "cristal": cristal, "reserva": js(propiedad(t, "reserva"), altoCristal=cristal, margen=margen)}


def barra_arriba(alto):
    m = re.search(r"^arriba\.height = (.+);$", DISPOSICION.read_text(), re.M)
    return js(m.group(1), altoPantalla=alto)


class Medidas(unittest.TestCase):
    def test_dock_tipo_mac(self):
        self.assertEqual(dock(768), {"icono": 40, "cristal": 54, "reserva": 59})      # antes 43 · 63 · 70
        self.assertEqual(dock(1080), {"icono": 48, "cristal": 66, "reserva": 72})     # antes 50 · 74 · 82
        for alto in (600, 720, 768, 900, 1080, 1200, 1440, 2160):
            d = dock(alto)
            self.assertTrue(36 <= d["icono"] <= 60, alto)
            self.assertLessEqual(d["reserva"], 0.09 * alto, alto)   # nunca más del 9 % del alto (a 768: 7,7 %)

    def test_barra_de_arriba(self):
        self.assertEqual(barra_arriba(768), 28)     # antes 38 a todo tamaño
        self.assertEqual(barra_arriba(1080), 38)
        self.assertEqual(barra_arriba(2160), 38)

    def test_el_inicio_sale_encima_del_dock(self):
        t = INICIO.read_text()
        for tam in (1, 0.85, 0.9, 1.15):   # JC 22/11: también con el tamaño de todo cambiado
            for alto in (768, 900, 1080, 1440):
                icono = js(propiedad(t, "iconoDock"), height=alto, tam=tam)
                self.assertEqual(js(propiedad(t, "altoDock"), iconoDock=icono), dock(alto, tam)["reserva"], (alto, tam))

    def test_tamano_de_serie_en_el_asus(self):
        """JC 22/11: en el Asus (15,6", 1366 × 768) todo un 10 % más pequeño: el dock de 40 a 36 px."""
        self.assertEqual(dock(768, 0.9)["icono"], 36)
        self.assertLess(dock(768, 0.9)["reserva"], dock(768)["reserva"])

    def test_la_zona_exclusiva_sigue_a_la_pantalla(self):
        t = DOCK.read_text()
        self.assertIn("onReservaChanged: puente.reservar(reserva)", t)
        al_crearse = t.split("Component.onCompleted:")[1]
        al_crearse = al_crearse[:al_crearse.index("\n    }") if al_crearse.lstrip().startswith("{") else al_crearse.index("\n")]
        self.assertIn("puente.reservar(reserva)", al_crearse)
        # el programa del dock aplica la zona aunque se pida antes de existir la ventana o cambie después
        cpp = (RAIZ / "v3" / "dock" / "main.cpp").read_text()
        self.assertIn("setExclusiveZone(alto)", cpp)
        self.assertIn("reservar(m_pedido)", cpp)

    def test_sin_tamanos_forzados_en_el_sistema(self):
        # nada que fuerce los puntos por pulgada de la letra ni la escala de Qt/GTK para todos
        for f in [RAIZ / "sistema" / "montar-sistema.sh", RAIZ / "sistema" / "ubuntu" / "hacer-iso-ubuntu.sh",
                  RAIZ / "sistema" / "debian" / "tema" / "crear-tema.sh", DISPOSICION]:
            t = f.read_text()
            for prohibido in ("forceFontDPI", "QT_SCALE_FACTOR", "QT_SCREEN_SCALE_FACTORS", "GDK_SCALE", "Xft.dpi"):
                self.assertNotIn(prohibido, t, f"{f.name}: {prohibido}")

    def test_se_instala_y_se_activa(self):
        m = (RAIZ / "sistema" / "montar-sistema.sh").read_text()
        self.assertRegex(m, r"\bescala[,}]")
        self.assertIn("markai-escala.service", m)
        self.assertIn("markai-escala.service", (RAIZ / "sistema" / "ubuntu" / "hacer-iso-ubuntu.sh").read_text())
        self.assertIn("markai-escala-antes.service", m)
        antes = (AQUI / "markai-escala-antes.service").read_text()
        self.assertIn("Before=plasma-kwin_wayland.service", antes)
        self.assertIn("WantedBy=plasma-kwin_wayland.service", antes)
        self.assertIn("escala --foto", antes)


if __name__ == "__main__":
    unittest.main()
