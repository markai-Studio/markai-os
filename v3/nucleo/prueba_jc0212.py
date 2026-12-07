#!/usr/bin/env python3
"""prueba_jc0212 · JC 02/12: «¿qué modelo de voz usas?» llegó a la IA y dijo «ElevenLabs» (mentira). Toda pregunta por
su propia voz va al núcleo (la voz de verdad), nunca a la IA."""
import unittest

import rapido


class PreguntasPorSuVoz(unittest.TestCase):
    def test_van_al_nucleo(self):
        for f in ("¿Qué modelo de voz usas?", "que modelo de voz estas usando", "Markai, ¿qué voz estás usando?",
                  "¿con qué voz hablas?", "qué motor de voz tienes", "¿Usas ElevenLabs?", "usas 11 labs",
                  "¿cuál es tu voz?", "qué tipo de voz tienes", "de dónde es tu voz", "qué voz está usando",
                  "qué modelo de voz está usando", "qué voz estás usando en este momento", "con qué voz me estás hablando",
                  "tu voz es de eleven labs"):
            self.assertEqual(rapido.buscar(f), ("voz_ajuste", "cual"), f)

    def test_lo_demas_sigue_igual(self):
        self.assertEqual(rapido.buscar("pon la voz natural"), ("voz_ajuste", "natural"))
        self.assertEqual(rapido.buscar("qué modelo tienes"), ("modelo_ia",))
        # revisión 02/12: recados y preguntas generales con «voz» no se pierden
        for f in ("qué tal suena mi voz grabada", "cuánto cuesta eleven labs", "usa la voz rápida",
                  "recuérdame que ensaye la voz mañana", "anota que María tiene buena voz",
                  "manda un mensaje a Ana que diga que perdí la voz", "envíale a Juan que tengo la voz ronca",
                  "crea un recordatorio para que cuide la voz", "qué actor hace la voz de Shrek",
                  "qué es la voz pasiva", "con qué voz canta Adele", "cuál es la voz del narrador",
                  "usas google", "eres alexa"):
            self.assertNotEqual(rapido.buscar(f), ("voz_ajuste", "cual"), f)


class CambiarElModelo(unittest.TestCase):
    """JC 02/12: «¿puedes cambiar el modelo de IA?» → la respuesta honesta del equipo (mejorar_ia), no la IA."""
    def test_va_a_mejorar_ia(self):
        for f in ("¿Puedes cambiar el modelo de IA?", "cambia el modelo de ia", "quiero cambiar de modelo",
                  "cambia la ia por una mejor", "pon otro modelo"):
            self.assertEqual(rapido.buscar(f), ("hacer", "equipo", "mejorar_ia", {}), f)

    def test_no_se_lleva_otras_cosas(self):
        for f in ("cambia el fondo", "cambia la voz", "cambia el nombre del archivo"):
            self.assertNotEqual((rapido.buscar(f) or ("",))[0:3], ("hacer", "equipo", "mejorar_ia"), f)


class DeshacerHonesto(unittest.TestCase):
    """Revisión VM 02/12: tras un recordatorio (que no se deshace así), «deshaz» no toca el cambio de tema de antes."""
    def setUp(self):
        import herramientas
        self.h = herramientas
        self.h.ULTIMO.update(texto="", pasos=[], id=None)
        self.h.ULTIMO.pop("sin_deshacer", None)

    def test_lo_ultimo_sin_deshacer_tapa_lo_de_antes(self):
        h = self.h
        h.empezar_pedido()
        h.PASOS.append({"tipo": "accion", "herramienta": "sistema", "accion": "tema", "args": {"cual": "oscuro"}})
        h.cerrar_pedido("pon el tema claro", "t1", hizo=True)
        h.empezar_pedido()
        h.cerrar_pedido("recuérdame que ensaye la voz", "t2", hizo=True)
        self.assertTrue(h.ULTIMO.get("sin_deshacer"))
        texto, pasos = h.tomar_deshacer()
        self.assertEqual(pasos, [])
        self.assertIn("t1", h.POR_TARJETA, "el botón de la tarjeta del tema sigue deshaciendo lo suyo")

    def test_una_pregunta_no_tapa(self):
        h = self.h
        h.empezar_pedido()
        h.PASOS.append({"tipo": "accion", "herramienta": "sistema", "accion": "tema", "args": {}})
        h.cerrar_pedido("pon el tema claro", "t3", hizo=True)
        h.empezar_pedido()
        h.cerrar_pedido("hola", "t4", hizo=False)
        texto, pasos = h.tomar_deshacer()
        self.assertEqual(len(pasos), 1)


if __name__ == "__main__":
    unittest.main()
