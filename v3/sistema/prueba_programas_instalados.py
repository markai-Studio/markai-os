# SPDX-License-Identifier: GPL-3.0-or-later
"""26/11: «rutina» (Markai aprende) se quedó fuera de la ISO y de la actualización. Todo programa de v3/sistema que
se lanza (con #! y sin extensión) tiene que instalarlo montar-sistema.sh y llevarlo la actualización."""
import pathlib
import re
import unittest

AQUI = pathlib.Path(__file__).resolve().parent
RAIZ = AQUI.parent.parent
# Los que no van (herramientas de fábrica o que instala otra pieza con su propio nombre)
FUERA = {"palabra_entreno", "60-markai-procesador", "abrir", "ia", "escala"}


def programas():
    for f in sorted(AQUI.iterdir()):
        if f.is_file() and not f.suffix and f.name not in FUERA and f.read_bytes()[:2] == b"#!":
            yield f.name


class Instalados(unittest.TestCase):
    def test_montar_y_actualizacion(self):
        montar = (RAIZ / "sistema/montar-sistema.sh").read_text()
        hacer = (RAIZ / "sistema/actualizacion/hacer-actualizacion.sh").read_text()
        plantilla = (RAIZ / "sistema/actualizacion/plantilla.sh").read_text()
        for nombre in programas():
            with self.subTest(programa=nombre):
                patron = re.compile(rf"(?:[{{,/]){re.escape(nombre)}(?:[,}}\"\s])")
                self.assertRegex(montar, patron, "montar-sistema.sh no lo instala")
                self.assertRegex(hacer, patron, "hacer-actualizacion.sh no lo mete en la carga")
                self.assertRegex(plantilla, patron, "plantilla.sh no lo instala")


if __name__ == "__main__":
    unittest.main()
