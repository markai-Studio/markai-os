# SPDX-License-Identifier: GPL-3.0-or-later
"""JC 03/12 (2912g): tras «instala Microsoft Teams» pidió «instala Steam» y la respuesta tardía de Teams salió como si
fuera de Steam. Lo que contesta un pedido de antes (pasó a fondo al pedir otra cosa) lleva «sobre»: la cara pone
«Sobre: …». Lo de delante no lo lleva. Con IA y brazo falsos.

Uso: python3 -m unittest prueba_jc0312_sobre     (desde v3/nucleo)
"""
import asyncio

import dobles  # noqa: F401  (antes que frenos: datos en una carpeta temporal)
from dobles import ServidorIA
from prueba_nucleo import Base, herramienta, local

LARGO = "mira mis archivos y hazme un resumen"


class SobreQuePedido(Base):
    def proveedores(self):
        # cada respuesta de la IA tarda ~2 s en salir entera: da tiempo a pedir otra cosa mientras
        self.ia = ServidorIA(texto=" ".join(f"palabra{i}" for i in range(40)) + ".", pausa=0.05).arrancar()
        return [local(self.ia)]

    async def test_la_respuesta_de_fondo_dice_a_que_contesta(self):
        self.ia.guion = [herramienta("archivos", {"accion": "listar", "carpeta": "."})]
        await self.cara.pedir(LARGO)
        await self.cara.esperar(lambda m: m["tipo"] == "paso" and "archivos" in m["texto"], 5)
        await asyncio.sleep(0.1)
        await self.cara.mandar({"tipo": "pedido", "texto": "cuéntame un chiste", "origen": "texto"})
        await self.cara.esperar(lambda m: m["tipo"] == "trabajo" and m["estado"] == "en_marcha", 2)
        await self.cara.esperar(lambda m: m["tipo"] == "trabajo" and m["estado"] == "hecho", 10)
        await self.cara.esperar(lambda m: len(self.cara.tarjetas("respuesta")) >= 2, 10)
        respuestas = self.cara.tarjetas("respuesta")
        de_fondo = [m for m in respuestas if "sobre" in m]
        self.assertTrue(de_fondo, "la respuesta del pedido de antes no dice a cuál contesta")
        self.assertEqual({m["sobre"] for m in de_fondo}, {LARGO})
        self.assertTrue([m for m in respuestas if "sobre" not in m], "lo de delante no lleva «sobre»")
        self.sin_crudos()

    async def test_sin_otro_pedido_no_lleva_sobre(self):
        await self.cara.pedir("cuéntame un chiste")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta", 10)
        self.assertFalse([m for m in self.cara.tarjetas() if "sobre" in m])
