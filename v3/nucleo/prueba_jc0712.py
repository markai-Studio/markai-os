# SPDX-License-Identifier: GPL-3.0-or-later
"""JC 07/12 (beta 0512 instalada limpia en el Asus): lo que salió en su prueba."""
import unittest

import nucleo
import rapido


class SiDelPitido(unittest.TestCase):
    def test_sing_es_si(self):
        # el dictado escribió «Sing» un «sí» corto (registro 0612, 12:34:34)
        self.assertTrue(nucleo.SI_ALARGADO.fullmatch("sing"))
        for no_es in ("singapur", "sin", "sing sing", "ah", "sign"):
            with self.subTest(no_es=no_es):
                self.assertFalse(nucleo.SI_ALARGADO.fullmatch(no_es))


class GastoSinCifra(unittest.TestCase):
    def test_pregunta_sin_si(self):
        for f in ("mete esto a gastos", "Mete esto a gastos.", "apúntalo en mis gastos", "anota eso en gastos"):
            with self.subTest(f=f):
                r = rapido.buscar(f)
                self.assertEqual(r[0], "decir")
                self.assertEqual(r[1], "¿Cuánto y de qué?")

    def test_con_cifra_como_antes(self):
        self.assertEqual(rapido.buscar("mete 20 mil a gastos")[:3], ("hacer", "secretaria", "gasto"))
        self.assertEqual(rapido.buscar("agrega pan a la lista")[:3], ("hacer", "secretaria", "lista_agregar"))


class ImagenDeFondo(unittest.TestCase):
    """«Descarga una imagen de Spider-Man y ponla de fondo»: la bajó y la abrió, pero no la puso de fondo."""

    def test_busca_solo_lo_que_es(self):
        for f, q in (("descarga una imagen de Spider-Man y ponla de fondo", "Spider-Man"),
                     ("descarga una imagen de Spider-Man y ponla de escritorio", "Spider-Man"),
                     ("Descarga una imagen de Spider-Man y colócala como fondo de pantalla.", "Spider-Man"),
                     ("bájame una foto de gatos y úsala de fondo", "gatos"),
                     ("descarga una imagen del mar", "mar"),
                     ("descarga una imagen de un perro en el fondo del mar", "un perro en el fondo del mar")):
            with self.subTest(f=f):
                self.assertEqual(rapido.buscar(f), ("hacer", "web", "imagen", {"consulta": q}))

    def test_cuando_va_de_fondo(self):
        si = ("descarga una imagen de Spider-Man y ponla de fondo",
              "Descarga una imagen de Spider-Man y colócala como fondo de pantalla.",
              "bájame una foto de gatos y úsala de fondo", "baja un wallpaper de montañas",
              "descarga una imagen de Spider-Man y ponla de escritorio")
        no = ("descarga una imagen del mar", "descarga una imagen de un perro en el fondo del mar",
              "busca una foto de la luna", "descarga una imagen de Spider-Man y ponla en el escritorio")
        for f in si:
            with self.subTest(si=f):
                self.assertTrue(nucleo.PIDE_DE_FONDO.search(nucleo._normal_sin_tildes(f)))
        for f in no:
            with self.subTest(no=f):
                self.assertFalse(nucleo.PIDE_DE_FONDO.search(nucleo._normal_sin_tildes(f)))


if __name__ == "__main__":
    unittest.main()
