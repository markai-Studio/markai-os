# SPDX-License-Identifier: GPL-3.0-or-later
"""Asus 27/11 (ISO 2611b, sin llaves en «Tu IA»): en «configura», Gemini y Groq salían con ✓ y al tocarlos no se abría
el campo de la llave. Bastaba con que estuvieran en la lista de proveedores (la de serie las trae siempre, y desde la
2611b el instalador escribe además proveedores.json). Ahora ✓ = hay llave de verdad (llavero, archivo propio o la que
dejó el instalador en llaves-pendientes.json) y el proveedor no la rechazó; si no, la fila pide la llave.

Uso: python3 -m unittest prueba_jc2711   (desde v3/nucleo)
"""
import functools
import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: los datos van a una carpeta temporal)
import prueba_nucleo
from prueba_nucleo import Base, local
from dobles import ServidorIA
import puente as puente_mod
from puente import Proveedor


async def _cerrado():
    return False


class SinLlaveNoEsConectada(Base):
    """Las dos de serie en la lista, como las deja el instalador; las llaves, las de `llaves()` de cada prueba."""
    hay = {}   # proveedor → llave (lo que devuelve el llavero)

    def proveedores(self):
        self.ia = ServidorIA().arrancar()
        # una dirección donde nadie escucha: el puente las ve «caídas», nunca «listas» (no hay red en la prueba)
        return [Proveedor(n, "http://127.0.0.1:9/v1", ["m1"], llave=n) for n in ("gemini", "groq")] + [local(self.ia)]

    def leer(self):
        async def leer(nombre):
            return self.hay.get(nombre)
        return leer

    async def asyncSetUp(self):
        with mock.patch.object(prueba_nucleo, "llaves", self.leer()):
            await super().asyncSetUp()

    async def _lista(self):
        await self.cara.pedir("configura")
        return await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "lista")

    async def _toca(self, m, quien):
        self.cara.recibido.clear()
        fila = next(i for i, d in enumerate(m["detalle"]) if ("(Gemini)" if quien == "Gemini" else quien) in d)
        await self.cara.mandar({"tipo": "toque", "accion": "abrir", "id": m["id"], "fila": fila})
        c = await self.cara.esperar(lambda x: x["tipo"] == "tarjeta" and x["clase"] == "clave")
        self.assertEqual(c["red"], "ia:" + quien.lower())


class SinNingunaLlave(SinLlaveNoEsConectada):
    hay = {}

    async def test_sin_llave_no_sale_conectada_y_el_toque_la_pide(self):
        m = await self._lista()
        self.assertFalse(any(d.startswith("✓") and ("(Gemini)" in d or "Groq" in d) for d in m["detalle"]), m["detalle"])
        self.assertTrue(any("(Gemini)" in d and d.startswith("✗") for d in m["detalle"]), m["detalle"])
        self.assertTrue(any("Groq" in d and d.startswith("○") for d in m["detalle"]), m["detalle"])
        await self._toca(m, "Gemini")
        await self._toca(m, "Groq")


class SoloGemini(SinLlaveNoEsConectada):
    hay = {"gemini": "llave-de-gemini"}

    async def test_con_llave_si_y_la_otra_se_puede_meter(self):
        m = await self._lista()
        self.assertTrue(any(d.startswith("✓") and "(Gemini)" in d for d in m["detalle"]), m["detalle"])
        self.assertFalse(any(d.startswith("✓") and "Groq" in d for d in m["detalle"]), m["detalle"])
        await self._toca(m, "Groq")

    async def test_llave_rechazada_no_cuenta(self):
        # 401/403 al mirar su salud: el puente la marca «sin_llave»; la fila vuelve a pedirla
        next(p for p in self.puente.proveedores if p.nombre == "gemini").estado = "sin_llave"
        m = await self._lista()
        self.assertTrue(any("(Gemini)" in d and d.startswith("✗") for d in m["detalle"]), m["detalle"])
        await self._toca(m, "Gemini")


class LlaveDelInstalador(SinLlaveNoEsConectada):
    """Quien sí metió la llave en «Tu IA»: llega en llaves-pendientes.json (0600) hasta que markai-llavero la pasa al
    llavero. Con el llavero cerrado (o aún sin pasar), la lee el puente de verdad (llave_del_llavero) y cuenta como ✓."""

    def leer(self):
        carpeta = pathlib.Path(tempfile.mkdtemp(prefix="mk-llaves-"))
        pendientes = carpeta / "llaves-pendientes.json"
        fd = os.open(pendientes, os.O_WRONLY | os.O_CREAT, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump({"llaves": [{"proveedor": "groq", "llave": "gsk_de_prueba"}]}, f)
        return functools.partial(puente_mod.llave_del_llavero, abierto=_cerrado, archivo=pendientes,
                                 propias=carpeta / "llaves.json", marca=carpeta / "llaves-en-llavero.json")

    async def test_la_del_instalador_cuenta(self):
        m = await self._lista()
        self.assertTrue(any(d.startswith("✓") and "Groq" in d for d in m["detalle"]), m["detalle"])
        self.assertFalse(any(d.startswith("✓") and "(Gemini)" in d for d in m["detalle"]), m["detalle"])
        await self._toca(m, "Gemini")


if __name__ == "__main__":
    unittest.main()
