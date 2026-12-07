# SPDX-License-Identifier: GPL-3.0-or-later
"""JC 04/12 y 05/12 (Asus, ISO 0312 y actualización 0512): el dictado escribe las siglas como las oye. «Quita VLC» llegó como «quita BLC» o
«uve ele ce» y Markai decía «no está instalado» o «¿a qué te refieres?»; «quitar VLC» (infinitivo) iba a la IA."""
import asyncio
import os
import pathlib
import tempfile
import unittest
from unittest import mock

import brazo
import catalogo
import frenos
import herramientas
import puente
import rapido


class SiglasOidas(unittest.TestCase):
    def test_vlc_como_se_oye(self):
        for f in ("quita BLC", "Quita VLC", "quitar VLC", "desinstala BLC", "Desinstala VLC.", "quita uve ele ce",
                  "quita ve ele ce", "quita be ele ce", "quita b l c"):
            with self.subTest(f=f):
                self.assertEqual(rapido.buscar(f)[:3], ("hacer", "paquetes", "quitar"))
                self.assertEqual(rapido.buscar(f)[3], {"nombre": "vlc"})

    def test_instalar_como_se_oye(self):
        for f in ("instala BLC", "instalar VLC", "instala uve ele ce"):
            with self.subTest(f=f):
                self.assertEqual(rapido.buscar(f), ("hacer", "paquetes", "instalar", {"nombre": "vlc"}))

    def test_regla_cerrada(self):
        # solo cuenta si sale exactamente un programa de la lista: nada de parecidos
        for nombre in ("blk", "ble", "uve ele", "de la", "a e", "zumo", "", "be"):
            with self.subTest(nombre=nombre):
                self.assertIsNone(catalogo.oido(nombre))
        self.assertEqual(catalogo.oido("GIMP"), "gimp")
        self.assertEqual(catalogo.oido("ge i eme pe"), "gimp")

    def test_no_pisa_otras(self):
        self.assertEqual(rapido.buscar("quita el zoom"), ("hacer", "sistema", "quitar_zoom", {}))
        self.assertEqual(rapido.buscar("instala GIMP"), ("hacer", "paquetes", "instalar", {"nombre": "gimp"}))
        for f in ("quita la alarma", "borra la lista", "quitar el temporizador"):
            with self.subTest(f=f):
                self.assertNotEqual((rapido.buscar(f) or ("",))[1:2], ("paquetes",))


class CupoDeLaNube(unittest.TestCase):
    """Asus 04/12: Groq sin cupo pedía 24 s y se pasaba a la IA del equipo, que tardó 163 s (sin AVX2)."""

    def test_equipo_lento_espera_a_la_nube(self):
        # lo del registro: esperó 4 s y 1 s; luego pidió 24 s → ahora también se espera (29 s en total)
        self.assertTrue(puente.puede_esperar_cuota(24, 2, 5, rapido=False))
        self.assertFalse(puente.puede_esperar_cuota(31, 0, 0, rapido=False), "más de 30 s: a la del equipo")
        self.assertFalse(puente.puede_esperar_cuota(24, 2, 30, rapido=False), "nunca más de 45 s en un pedido")
        self.assertFalse(puente.puede_esperar_cuota(0, 4, 2, rapido=False), "un «vuelve en 0 s» repetido no da vueltas")

    def test_equipo_rapido_como_antes(self):
        self.assertTrue(puente.puede_esperar_cuota(12, 1, 4, rapido=True))
        self.assertFalse(puente.puede_esperar_cuota(24, 0, 0, rapido=True))
        self.assertFalse(puente.puede_esperar_cuota(4, 2, 8, rapido=True))


class QueIA(unittest.TestCase):
    """JC 05/12: «¿qué inteligencia usas?» iba a la IA, que le explicó cómo preguntarlo."""

    def test_inteligencia(self):
        for f in ("qué inteligencia usas", "que inteligencia estas usando", "qué IA estás usando",
                  "con qué IA trabajas"):
            with self.subTest(f=f):
                self.assertEqual(rapido.buscar(f), ("modelo_ia",))


class FondoDeEscritorio(unittest.TestCase):
    """JC 05/12: «cambia el fondo de escritorio» → «no puedo»; «descarga una imagen de Spider-Man y ponla de fondo» la
    bajó y dijo «no puedo ponerla»."""

    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp()).resolve()
        (self.casa / "Imágenes").mkdir()
        (self.casa / "Imágenes" / "spider.jpg").write_bytes(b"x")
        (self.casa / "nota.txt").write_text("x")
        self.sistema = pathlib.Path(tempfile.mkdtemp()).resolve()
        (self.sistema / "markai.png").write_bytes(b"x")
        (self.sistema / "Markai" / "contents").mkdir(parents=True)   # el de serie es una carpeta de fondo
        conf = self.casa / ".config"
        conf.mkdir()
        (conf / "plasma-org.kde.plasma.desktop-appletsrc").write_text(
            "[Containments][1][Wallpaper][org.kde.image][General]\nImage=file://" + str(self.sistema / "markai.png") +
            "\n")
        self.ordenes = []

        async def orden(*argv, espera=10, lanzar=False):
            self.ordenes.append(list(argv))
            return 0, ""
        self.parches = [mock.patch.object(brazo, "_orden", orden),
                        mock.patch.object(herramientas, "TRABAJO", self.casa),
                        mock.patch.object(frenos, "FONDOS_SISTEMA", self.sistema),
                        mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(conf)})]
        for p in self.parches:
            p.start()

    def tearDown(self):
        for p in self.parches:
            p.stop()

    def hacer(self, **args):
        return asyncio.run(brazo.BrazoSesion()._sistema_fondo_escritorio(**args))

    def test_frases(self):
        for f in ("cambia el fondo de escritorio", "cambia el fondo de pantalla", "cambiar el fondo",
                  "pon otro fondo", "abre los fondos"):
            with self.subTest(f=f):
                self.assertEqual(rapido.buscar(f), ("hacer", "sistema", "fondo_escritorio", {}))
        self.assertEqual(rapido.buscar("quitale el fondo a la foto")[:3], ("hacer", "archivos", "quitar_fondo"))

    def test_sin_archivo_abre_los_fondos(self):
        r = self.hacer()
        self.assertTrue(r["ok"])
        self.assertEqual(self.ordenes, [["kcmshell6", "kcm_wallpaper"]])

    def test_pone_la_imagen_y_se_deshace(self):
        r = self.hacer(archivo="Imágenes/spider.jpg")
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.ordenes[-1], ["plasma-apply-wallpaperimage", str(self.casa / "Imágenes" / "spider.jpg")])
        self.assertEqual(r["deshacer"]["args"], {"archivo": str(self.sistema / "markai.png")})
        # el «deshacer» pasa por los frenos y por el filtro de argumentos como cualquier acción
        self.assertEqual(herramientas.argumentos("sistema", r["deshacer"]["args"]), r["deshacer"]["args"])
        self.assertEqual(frenos.decidir("fondo_escritorio", r["deshacer"]["args"], "deshaz pon la foto de fondo",
                                        self.casa, False, False, True)[0], frenos.LIBRE)
        r = self.hacer(**r["deshacer"]["args"])   # deshacer: vuelve el del sistema
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.ordenes[-1], ["plasma-apply-wallpaperimage", str(self.sistema / "markai.png")])

    def test_lo_que_no_vale(self):
        self.assertFalse(self.hacer(archivo="nota.txt")["ok"], "no es una imagen")
        self.assertFalse(self.hacer(archivo="/etc/hostname")["ok"], "fuera de tu carpeta")
        self.assertFalse(self.hacer(archivo=str(self.sistema))["ok"], "la carpeta de fondos entera no")
        self.assertEqual(self.ordenes, [])

    def test_deshacer_al_de_serie_que_es_carpeta(self):
        conf = pathlib.Path(os.environ["XDG_CONFIG_HOME"]) / "plasma-org.kde.plasma.desktop-appletsrc"
        conf.write_text("Image=" + str(self.sistema / "Markai") + "/\n")
        r = self.hacer(archivo="Imágenes/spider.jpg")
        self.assertEqual(r["deshacer"]["args"], {"archivo": str(self.sistema / "Markai")})
        self.assertTrue(self.hacer(**r["deshacer"]["args"])["ok"])
        self.assertEqual(self.ordenes[-1], ["plasma-apply-wallpaperimage", str(self.sistema / "Markai")])

    def test_frenos(self):
        d = lambda args, tarea, fuera: frenos.decidir("fondo_escritorio", args, tarea, self.casa, fuera, False, True)[0]
        self.assertEqual(d({"archivo": "Imágenes/spider.jpg"}, "pon esta foto de fondo", False), frenos.LIBRE)
        self.assertEqual(d({"archivo": "Imágenes/spider.jpg"},
                           "descarga una imagen de spiderman y ponla de fondo de escritorio", True), frenos.LIBRE)
        self.assertEqual(d({"archivo": "Imágenes/spider.jpg"}, "resume esta web", True), frenos.BLOQUEADO,
                         "una página no te cambia el escritorio")
        self.assertEqual(d({"archivo": "/etc/hostname"}, "pon esto de fondo", False), frenos.BLOQUEADO)
        self.assertEqual(d({"archivo": str(self.sistema / "markai.png")}, "resume esta web", True), frenos.BLOQUEADO)
        self.assertEqual(d({"archivo": str(self.sistema / ".." / "x")}, "pon de fondo", False), frenos.BLOQUEADO)


if __name__ == "__main__":
    unittest.main()
