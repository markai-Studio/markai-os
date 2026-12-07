# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas del catálogo y del filtro final («sin_errores_crudos»).

Uso: python3 -m unittest prueba_frases     (desde v3/nucleo)
"""
import json
import pathlib
import re
import unittest

import dobles  # noqa: F401
import frases
from idioma import TEXTOS

CRUDOS = [
    "Algo ha fallado: <urlopen error [Errno 111] Connection refused>",
    "Traceback (most recent call last):\n  File \"agente.py\", line 113, in _llama",
    "HTTP Error 503: Service Unavailable",
    "None",
    "Exception: algo",
    "ValueError: invalid literal",
    "TimeoutError: timed out",
    "429 Too Many Requests",
    "No se pudo conectar a 127.0.0.1:8090",
    "{\"error\": {\"message\": \"Loading model\"}}",
    "OSError: [Errno 28] No space left on device",
    "<puente.Proveedor object at 0x10a3b2c40>",
    "Permission denied",
]
HUMANOS = ["Son las 10:30.", "Hoy es jueves, 29 de octubre de 2026.", "He cometido un error, perdona.",
           "Son 1.234.567.", "Instalado vlc. Si no te gusta, dime «quita vlc».", "Te queda el 80 % de batería."]


class Filtro(unittest.TestCase):
    def test_nada_crudo_pasa(self):
        for crudo in CRUDOS:
            with self.subTest(crudo=crudo):
                self.assertTrue(frases.tiene_prohibido(crudo))
                limpio = frases.limpiar(crudo)
                self.assertFalse(frases.tiene_prohibido(limpio))
                self.assertEqual(limpio, frases.frase("algo_fallo"))

    def test_lo_humano_no_se_toca(self):
        for texto in HUMANOS:
            with self.subTest(texto=texto):
                self.assertEqual(frases.limpiar(texto), texto)

    def test_quita_solo_la_frase_tecnica(self):
        self.assertEqual(frases.limpiar("Hecho. Errno 2 algo. Ya está."), "Hecho. Ya está.")

    def test_trozos(self):
        self.assertEqual(frases.limpiar_trozo("la Connection se cayó "), "la … se cayó ")
        self.assertEqual(frases.limpiar_trozo("todo bien "), "todo bien ")

    def test_vacio_o_no_texto(self):
        self.assertEqual(frases.limpiar(""), frases.frase("algo_fallo"))
        self.assertEqual(frases.limpiar(None), frases.frase("algo_fallo"))


class Catalogo(unittest.TestCase):
    def test_todas_las_frases_son_humanas(self):
        textos = list(TEXTOS["frases"].values()) + list(TEXTOS["respuestas"].values())
        for texto in textos:
            with self.subTest(texto=texto):
                self.assertFalse(frases.tiene_prohibido(texto))
                self.assertLess(len(texto), 400)

    def test_cada_frase_usada_existe(self):
        """Toda frase("clave") que usa el código está en es.json (si no, saldría la genérica sin querer)."""
        codigo = " ".join(p.read_text() for p in pathlib.Path(__file__).parent.glob("*.py")
                          if not p.name.startswith("prueba_"))
        usadas = set(re.findall(r"frase\(\"(\w+)\"", codigo))
        usadas |= {"sin_internet", "cuota_sin_local", "tarda", "sin_cerebro"}  # las que se eligen con un diccionario
        faltan = usadas - set(TEXTOS["frases"])
        self.assertEqual(faltan, set())

    def test_es_json_valido(self):
        ruta = pathlib.Path(__file__).parent.parent / "idiomas" / "es.json"
        self.assertIn("frases", json.loads(ruta.read_text()))


if __name__ == "__main__":
    unittest.main()
