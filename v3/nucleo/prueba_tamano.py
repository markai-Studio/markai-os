# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas del tamaño de todo (JC 22/11, Asus de 15,6" a 1366 × 768: «todo se ve muy grande»): tamano.py, la frase
rápida, el freno (libre) y lo que llega a la cara."""
import asyncio
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))

import frenos  # noqa: E402
import rapido  # noqa: E402
import tamano  # noqa: E402


def salida(ancho, alto, mm_ancho, mm_alto, escala=1.0, prioridad=1):
    return {"connected": True, "enabled": True, "priority": prioridad, "scale": escala, "currentModeId": "1",
            "modes": [{"id": "1", "size": {"width": ancho, "height": alto}}],
            "sizeMM": {"width": mm_ancho, "height": mm_alto}}


class Hecho:
    returncode = 0
    stdout = ""


class ConCasa(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.casa = pathlib.Path(self.dir.name)
        self.entorno = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.casa / ".config"), "HOME": str(self.casa)})
        self.entorno.start()
        self.home = mock.patch.object(pathlib.Path, "home", return_value=self.casa)
        self.home.start()
        self.ordenes = []

    def tearDown(self):
        self.home.stop()
        self.entorno.stop()
        self.dir.cleanup()

    def correr(self, orden, timeout=10):
        self.ordenes.append(orden)
        return Hecho()


class DeSerie(unittest.TestCase):
    def test_asus_15_6_a_1366(self):
        # 344 × 194 mm, 1366 × 768: 101 ppp y 15,5"
        self.assertEqual(tamano.de_serie([salida(1366, 768, 344, 194)]), 0.9)

    def test_muchos_puntos_no_cambia(self):
        self.assertEqual(tamano.de_serie([salida(1920, 1080, 294, 165)]), 1.0)   # 13,3" a 1080: 166 ppp
        self.assertEqual(tamano.de_serie([salida(3840, 2160, 600, 340, escala=2.0)]), 1.0)

    def test_pequena_no_cambia(self):
        self.assertEqual(tamano.de_serie([salida(1366, 768, 256, 144)]), 1.0)   # 11,6": 135 ppp

    def test_tele_y_tamanos_falsos(self):
        self.assertEqual(tamano.de_serie([salida(1920, 1080, 1210, 680)]), 1.0)   # 55": se mira de lejos
        self.assertEqual(tamano.de_serie([salida(1366, 768, 160, 90)]), 1.0)      # EDID «de proporción»
        self.assertEqual(tamano.de_serie([salida(1366, 768, 400, 400)]), 1.0)     # mm que no cuadran
        self.assertEqual(tamano.de_serie([]), 1.0)
        self.assertEqual(tamano.de_serie([salida(1366, 768, 0, 0)]), 1.0)

    def test_manda_la_principal(self):
        self.assertEqual(tamano.de_serie([salida(1920, 1080, 294, 165, prioridad=2),
                                          salida(1366, 768, 344, 194, prioridad=1)]), 0.9)


class Cambiar(ConCasa):
    def test_pasos_y_topes(self):
        with mock.patch.object(tamano, "perfiles_firefox", return_value=[]):
            tamano._guardar({"factor": 0.9, "serie": 0.9, "escritorio": True})
            r = tamano.cambiar("menos", self.correr)
            self.assertEqual((r["antes"], r["factor"], r["tope"]), (0.9, 0.85, False))
            r = tamano.cambiar("menos", self.correr)
            self.assertTrue(r["tope"])
            self.assertEqual(tamano.factor(), 0.85)
            for _ in range(10):
                r = tamano.cambiar("mas", self.correr)
            self.assertEqual(r["factor"], 1.15)
            self.assertTrue(r["tope"])
            r = tamano.cambiar("normal", self.correr)
            self.assertEqual(r["factor"], 0.9)          # el de serie de esta pantalla
            self.assertEqual(tamano.leer()["serie"], 0.9)

    def test_ajustar_solo_pasos(self):
        self.assertEqual(tamano.ajustar("0.91"), 0.9)
        self.assertEqual(tamano.ajustar(3), 1.15)
        self.assertEqual(tamano.ajustar("x"), 1.0)
        self.assertEqual(tamano.ajustar(float("nan")), 1.0)

    def test_letras_de_plasma(self):
        tamano.poner_letras(0.9, self.correr)
        escritas = {o[6]: o[7] for o in self.ordenes if o[0] == "kwriteconfig6"}
        self.assertEqual(escritas["font"], "Schibsted Grotesk,9,-1,5,400,0,0,0,0,0,0,0,0,0,0,1")
        self.assertEqual(escritas["fixed"], "JetBrains Mono,9,-1,5,500,0,0,0,0,0,0,0,0,0,0,1")
        self.assertEqual(escritas["smallestReadableFont"].split(",")[1], "7")
        self.assertEqual(escritas["toolBarFont"].split(",")[1], "8")
        self.assertTrue(any(o[0] == "dbus-send" and "org.kde.KGlobalSettings.notifyChange" in o for o in self.ordenes))
        self.ordenes.clear()
        tamano.poner_letras(1.15, self.correr)
        escritas = {o[6]: o[7] for o in self.ordenes if o[0] == "kwriteconfig6"}
        self.assertEqual(escritas["font"].split(",")[1], "11.5")

    def test_letra_elegida_por_la_persona_no_se_toca(self):
        (self.casa / ".config").mkdir(parents=True, exist_ok=True)
        (self.casa / ".config/kdeglobals").write_text("[General]\nfont=Noto Sans,12,-1,5,400,0,0,0,0,0\n")
        tamano.poner_letras(0.9, self.correr)
        self.assertFalse(any(o[0] == "kwriteconfig6" and o[6] == "font" for o in self.ordenes))
        self.assertTrue(any(o[0] == "kwriteconfig6" and o[6] == "fixed" for o in self.ordenes))

    def test_normal_borra_lo_escrito(self):
        (self.casa / ".config").mkdir(parents=True, exist_ok=True)
        (self.casa / ".config/kdeglobals").write_text("[General]\nfont=Schibsted Grotesk,9,-1,5,400,0,0,0,0,0,0,0,0,0,0,1\n")
        tamano.poner_letras(1.0, self.correr)
        self.assertIn(["kwriteconfig6", "--file", "kdeglobals", "--group", "General", "--key", "font", "--delete"],
                      self.ordenes)

    def test_firefox(self):
        perfil = self.casa / ".mozilla/firefox/abc.default-release"
        perfil.mkdir(parents=True)
        (perfil / "prefs.js").write_text("")
        (perfil / "user.js").write_text('user_pref("otra.cosa", true);\n')
        self.assertEqual(tamano.poner_firefox(0.9), 1)
        texto = (perfil / "user.js").read_text()
        self.assertIn('user_pref("otra.cosa", true);', texto)
        self.assertIn('user_pref("layout.css.devPixelsPerPx", "0.9"); // markai-tamano', texto)
        self.assertEqual(tamano.poner_firefox(0.9), 0)   # ya estaba
        tamano.poner_firefox(1.0)
        self.assertNotIn("devPixelsPerPx", (perfil / "user.js").read_text())

    def test_panel_sin_segundos(self):
        tamano.poner_panel(0.9, self.correr)
        orden = self.ordenes[-1]
        self.assertIn("org.kde.PlasmaShell.evaluateScript", orden)
        guion = orden[-1]
        self.assertIn("var f = 0.9;", guion)
        self.assertIn('w.writeConfig("showSeconds", 0);', guion)

    def test_al_arrancar_la_primera_vez(self):
        with mock.patch.object(tamano, "perfiles_firefox", return_value=[]):
            self.assertTrue(tamano.al_arrancar(self.correr, pantallas=[salida(1366, 768, 344, 194)]))
            self.assertEqual(tamano.leer(), {"factor": 0.9, "serie": 0.9, "escritorio": True})
            self.ordenes.clear()
            tamano.al_arrancar(self.correr, pantallas=[salida(1920, 1080, 294, 165)])
            self.assertEqual(self.ordenes, [])   # ya decidido: no se vuelve a mirar ni a tocar
            self.assertEqual(tamano.factor(), 0.9)

    def test_sin_medir_la_pantalla_no_se_guarda(self):
        """Revisión 22/11 (B5): si kscreen-doctor aún no contesta, no se guarda el 1,0 para siempre: se reintenta."""
        with mock.patch.object(tamano, "perfiles_firefox", return_value=[]):
            self.assertFalse(tamano.al_arrancar(self.correr, pantallas=[]))
            self.assertNotIn("factor", tamano.leer())
            self.assertEqual(self.ordenes, [])
            self.assertTrue(tamano.al_arrancar(self.correr, pantallas=[salida(1366, 768, 344, 194)]))
            self.assertEqual(tamano.factor(), 0.9)

    def test_plasmashell_aun_no_esta(self):
        def falla(orden, timeout=10):
            r = Hecho()
            r.returncode = 1 if "org.kde.PlasmaShell.evaluateScript" in orden else 0
            return r
        with mock.patch.object(tamano, "perfiles_firefox", return_value=[]):
            self.assertFalse(tamano.al_arrancar(falla, pantallas=[salida(1920, 1080, 294, 165)]))
            self.assertFalse(tamano.leer()["escritorio"])
            self.assertTrue(tamano.al_arrancar(self.correr))   # la próxima vez, sí


class Frases(unittest.TestCase):
    def test_rapido(self):
        for frase, orden in [("hazlo todo más pequeño", "menos"), ("Markai, hazlo todo más pequeño", "menos"),
                             ("todo se ve muy grande", "menos"), ("pon la letra más grande", "mas"),
                             ("agranda todo", "mas"), ("la letra está muy pequeña", "mas"),
                             ("tamaño normal", "normal"), ("pon todo a tamaño normal", "normal")]:
            self.assertEqual(rapido._buscar(frase), ("tamano", orden), frase)

    def test_no_se_lleva_otras_cosas(self):
        self.assertNotEqual((rapido._buscar("hazla más pequeña") or ("",))[0], "tamano")   # una foto
        self.assertEqual(rapido._buscar("achica la foto playa.jpg")[2], "reducir_foto")
        self.assertEqual(rapido._buscar("la pantalla se ve muy grande")[2], "quitar_zoom")

    def test_freno_libre(self):
        self.assertIn("markai_tamano", frenos.LIGERAS_TRAS_PALABRA)


class EnElNucleo(ConCasa):
    def test_cambia_y_avisa_a_la_cara(self):
        import nucleo as nucleo_mod
        n = nucleo_mod.Nucleo.__new__(nucleo_mod.Nucleo)
        enviados, tarjetas = [], []
        n.enviar = enviados.append
        n.tarjeta = lambda id_t, clase, texto, **k: tarjetas.append((clase, texto))
        tamano._guardar({"factor": 1.0, "serie": 1.0, "escritorio": True})
        with mock.patch.object(tamano, "_correr", side_effect=self.correr), \
                mock.patch.object(tamano, "perfiles_firefox", return_value=[]):
            asyncio.run(n._poner_tamano("menos", "t1"))
        self.assertIn({"tipo": "tamano", "factor": 0.95}, enviados)
        self.assertEqual(tarjetas[-1][0], "hecho")
        self.assertIn("95 %", tarjetas[-1][1])
        self.assertEqual(json.loads((self.casa / ".config/markai/tamano.json").read_text())["factor"], 0.95)


if __name__ == "__main__":
    unittest.main()
