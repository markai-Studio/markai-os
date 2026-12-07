#!/usr/bin/env python3
"""prueba_jc0212d · amigo 02/12: «¿qué IA local estás usando tú?» llegó a la IA y dijo «Claude», luego «Llama». Lo
mismo dicho de otra forma (muletillas, «tú», el dictado) entra por la misma ruta; la IA nunca adivina su nombre."""
from datetime import datetime
import unittest

import nucleo
import rapido

AHORA = datetime(2026, 12, 2, 10, 0)


class QueIAUsas(unittest.TestCase):
    def test_van_al_nucleo(self):
        for f in ("¿qué IA local estás usando tú?", "¿y tú qué IA usas?", "¿cuál es tu IA local?",
                  "¿qué día estás usando?", "qué IA tienes local", "qué IA usas tú", "qué IA local usas tú",
                  "qué día local estás usando", "qué día usas", "qué día tienes", "y tú qué día estás usando",
                  "oye qué IA usas", "a ver, ¿qué IA estás usando?", "dime una cosa, ¿qué IA usas tú?",
                  "¿qué IA usas por favor?", "Markai, ¿qué IA usas tú?"):
            self.assertEqual(rapido.buscar(f), ("modelo_ia",), f)

    def test_la_fecha_sigue_igual(self):
        r = rapido.buscar("qué día es hoy", AHORA)
        self.assertEqual(r[0], "decir")
        self.assertIn("diciembre", r[1])
        for f in ("qué día es hoy", "qué día es mañana", "qué día estamos", "qué día es el lunes"):
            self.assertNotEqual(rapido.buscar(f, AHORA), ("modelo_ia",), f)


class Muletillas(unittest.TestCase):
    PREGUNTAS = ("qué modelo tienes", "cuánta memoria me queda", "cuánto espacio tengo", "qué tiempo hace")
    ORDENES = ("abre documentos", "vacía la papelera", "sube el volumen", "apaga el computador",
               "cierra todas las ventanas", "pon el tema oscuro", "prueba el micrófono", "abre la papelera",
               "haz todo más grande", "pon la calculadora en el dock", "revisa los controladores",
               "quita el temporizador", "dame el brief de hoy", "instala vlc", "configura el correo")

    def test_misma_ruta(self):
        for f in self.PREGUNTAS + self.ORDENES:
            base = rapido.buscar(f, AHORA)
            self.assertIsNotNone(base, f)
            for v in ("oye " + f, "a ver " + f, f + " por favor", "dime una cosa, " + f):
                self.assertEqual(rapido.buscar(v, AHORA), base, v)
        for f in self.PREGUNTAS:
            base = rapido.buscar(f, AHORA)
            # al final solo en preguntas: en una orden con nombre libre («pon … oscuro tú») la ruta ya entra tal cual
            for v in ("y tú " + f, f + " tú", "¿y tú " + f + " tú?", f + ", Markai"):
                self.assertEqual(rapido.buscar(v, AHORA), base, v)

    def test_no_quita_lo_que_cambia_el_sentido(self):
        for f in ("no", "ya", "también", "no apagues ahora", "y tu modelo"):
            limpio = rapido.sin_muletillas(f)
            self.assertTrue(limpio is None or limpio.split()[0] in ("no", "ya", "tambien", "y"), f)
        self.assertEqual(rapido.sin_muletillas("no lo hagas ahora"), "no lo hagas")
        self.assertIsNone(rapido.sin_muletillas("ya"))
        # «y tu» solo se quita delante de una pregunta («y tu modelo» es «tu modelo»)
        self.assertIsNone(rapido.sin_muletillas("y tu modelo"))


class LaIANoAdivina(unittest.TestCase):
    def test_regla_en_las_dos(self):
        for p in (nucleo.instrucciones(), nucleo.instrucciones_equipo()):
            self.assertIn("nunca adivines", p)
            self.assertIn("«¿qué IA usas?»", p)


if __name__ == "__main__":
    unittest.main()
