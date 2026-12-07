# SPDX-License-Identifier: GPL-3.0-or-later
"""Asus 27/11 (ISO 2611b), «tema pegado»: JC dijo «revisa mis drivers» y Markai contestó que la NVIDIA (GF117M, Fermi)
no tiene controlador. Después, en preguntas de otra cosa, volvía a sacar lo de NVIDIA (con la IA del equipo, con Groq y
con Gemini).

Causa: dos líneas de fondo del contexto (nucleo.contexto) iban en TODOS los turnos, fuera cual fuera el pedido: «su
tarjeta NVIDIA es de 2012: ya no tiene controlador… NO ofrezcas instalar nada para ella» y, tras hablar de drivers,
«no se pueden instalar en este equipo (… NO lo ofrezcas otra vez): nvidia-driver-390». Cualquier IA las veía al final
de cada mensaje y las mencionaba. Ahora solo van cuando el pedido va de instalar, controladores o la gráfica, o es una
continuación corta de eso («¿y por qué no?»). Que no se vuelva a ofrecer lo sigue asegurando el código.

Uso: python3 -m unittest prueba_tema_pegado   (desde v3/nucleo)
"""
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: los datos van a una carpeta temporal)
import herramientas
import nucleo
from prueba_nucleo import herramienta
from prueba_persona import BaseFase1


class TemaPegado(BaseFase1):
    def ultimo_mensaje(self):
        """Lo que la IA recibió como mensaje de la persona en el último pedido (con su línea de contexto)."""
        mensajes = self.ia.pedidos[-1]["cuerpo"]["messages"]
        return str(next(m["content"] for m in reversed(mensajes) if m["role"] == "user"))

    async def drivers(self):
        """Como en el Asus: «revisa mis drivers» (la revisión del brazo: la NVIDIA de 2012, nada que instalar) y, ya con
        la IA, «¿y no hay otro…?»: intenta el controlador de NVIDIA y el núcleo dice que no tiene (y lo apunta)."""
        self.brazo.revision = {"instalables": [], "con_llave": [], "no_disponibles": [], "sin_controlador": [],
                               "nvidia_vieja": 2012, "arranque_seguro": True}
        await self.cara.pedir("revisa mis drivers")
        m = await self.final(espera=10)
        self.assertEqual(m["clase"], "hecho")
        self.ia.texto = "Tu tarjeta NVIDIA es de 2012 y ya no tiene controlador; funciona con el del sistema."
        self.ia.guion = [herramienta("paquetes", {"accion": "instalar", "nombre": "nvidia-driver-390"}), "ok"]
        await self.cara.pedir("¿y no puedo instalar el de NVIDIA?")
        await self.final(espera=10)
        self.assertIn("nvidia-driver-390", self.nucleo.no_instalables)
        self.assertIn("NVIDIA", self.ultimo_mensaje(), "en el tema de los drivers, la IA sí lo ve")
        self.assertIn("NO ofrezcas", self.ultimo_mensaje())

    async def otra_cosa(self, texto):
        self.ia.texto = "Respuesta de otra cosa."
        antes = len(self.ia.pedidos)
        await self.cara.pedir(texto)
        await self.final(espera=10)
        self.assertGreater(len(self.ia.pedidos), antes, f"«{texto}» tenía que ir a la IA")
        return self.ultimo_mensaje()

    async def test_drivers_y_luego_otra_cosa_sin_nvidia(self):
        with mock.patch.object(herramientas, "nvidia_vieja", return_value=2012):
            await self.drivers()
            for texto in ("¿quién fue Simón Bolívar?", "cuéntame un chiste", "dame una receta de arepas"):
                mensaje = await self.otra_cosa(texto)
                self.assertNotIn("NVIDIA", mensaje, texto)
                self.assertNotIn("nvidia-driver", mensaje, texto)
                self.assertNotIn("no se pueden instalar", mensaje, texto)

    async def test_sin_hablar_de_drivers_tampoco(self):
        # la línea de la NVIDIA iba desde el arranque en un equipo como el Asus
        with mock.patch.object(herramientas, "nvidia_vieja", return_value=2012):
            self.assertNotIn("NVIDIA", await self.otra_cosa("¿quién fue Simón Bolívar?"))

    async def test_sigue_el_tema_si_la_persona_sigue(self):
        with mock.patch.object(herramientas, "nvidia_vieja", return_value=2012):
            await self.drivers()
            for texto in ("¿y por qué no?", "¿y cómo lo instalo?"):
                self.ia.guion = []
                mensaje = await self.otra_cosa(texto)
                self.assertIn("NO ofrezcas", mensaje, texto)
                self.assertIn("nvidia-driver-390", mensaje, texto)
            # la conversación sigue entera para la IA (la continuidad no se pierde)
            mensajes = self.ia.pedidos[-1]["cuerpo"]["messages"]
            self.assertTrue(any(m["role"] == "user" and "instalar el de NVIDIA" in str(m["content"]) for m in mensajes))


class Tema(unittest.TestCase):
    def test_de_que_va(self):
        for t in ("revisa mis drivers", "faltan draivers", "instala el controlador de la gráfica", "¿y cómo lo instalo?",
                  "mi tarjeta NVIDIA", "actualiza el sistema", "¿puedo jugar?"):
            self.assertTrue(nucleo.tema_instalar(t), t)
        for t in ("¿quién fue Simón Bolívar?", "cuéntame un chiste", "¿qué clima hace en Bogotá?", "abre YouTube",
                  "pon un video de gatos"):
            self.assertFalse(nucleo.tema_instalar(t), t)


if __name__ == "__main__":
    unittest.main()
