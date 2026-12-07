# SPDX-License-Identifier: GPL-3.0-or-later
"""Revisión 25/11 (privacidad): «dicta solo en el equipo» guarda dictado_solo_equipo (lo lee v3/sistema/oido) y el
núcleo reenvía a la barra si una frase fue a la nube (por_nube) y el motivo «solo_equipo»."""
import json
import pathlib
import unittest

import rapido
from idioma import TEXTOS, t
from frases import frase


class Frases(unittest.TestCase):
    def test_encender(self):
        for f in ("dicta solo en el equipo", "que mi voz no salga a internet", "no mandes mi voz a internet",
                  "Markai, dicta solo en el computador", "activa el dictado sin internet"):
            with self.subTest(f=f):
                self.assertEqual(rapido.buscar(f), ("dictado_local", True))

    def test_apagar(self):
        for f in ("puedes usar internet para dictar", "quita el dictado solo en el equipo"):
            with self.subTest(f=f):
                self.assertEqual(rapido.buscar(f), ("dictado_local", False))

    def test_no_pisa_otras(self):
        self.assertEqual(rapido.buscar("activa la palabra markai"), ("palabra", True))
        self.assertNotEqual((rapido.buscar("busca en internet el dictado de hoy") or ("",))[0], "dictado_local")

    def test_textos(self):
        self.assertIn("no sale a internet", frase("dictado_local_si"))
        self.assertTrue(frase("dictado_local_no"))
        self.assertIn("sin internet", t("dictado_solo_equipo"))


class Nucleo(unittest.TestCase):
    def test_reenvia_por_nube_y_solo_equipo(self):
        codigo = (pathlib.Path(__file__).parent / "nucleo.py").read_text()
        self.assertIn('"por_nube": msg.get("por_nube") is True', codigo)
        self.assertIn('"solo_equipo")', codigo)
        self.assertIn('self._poner_ajuste("dictado_solo_equipo", solo)', codigo)


if __name__ == "__main__":
    unittest.main()
