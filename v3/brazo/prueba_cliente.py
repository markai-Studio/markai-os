# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de BrazoDBus (v3/nucleo/brazo.py) sin D-Bus: el bus es el Brazo de verbos.py con un sistema falso.

Comprueba la traducción de verbos del núcleo a los del brazo, el «deshacer», el wifi con clave, los controladores
(revisar → permiso para exactamente lo revisado) y que lo que no es de root sigue yendo a la sesión.
"""
import asyncio
import json
import logging
import os
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.join(AQUI, "..", "nucleo"))
os.environ.setdefault("MARKAI_DATOS", tempfile.mkdtemp(prefix="markai-datos-"))
if not os.environ.get("MARKAI_REGISTRO"):
    logging.getLogger("markai.nucleo").setLevel(logging.CRITICAL)

import prueba_brazo  # noqa: E402  (el sistema falso)
from verbos import Auditoria, Brazo, Llamador  # noqa: E402
import brazo as cliente  # noqa: E402  (v3/nucleo/brazo.py)


class Rechazo(Exception):
    def __init__(self, message):
        self.message = message


class SesionFalsa:
    def __init__(self):
        self.llamadas = []

    async def permiso(self, verbo, args):
        return "ficha-sesion"

    async def hacer(self, verbo, args, ficha=None):
        self.llamadas.append((verbo, args, ficha))
        return {"ok": True, "texto": "Hecho en la sesión."}


class PruebaCliente(unittest.TestCase):
    def setUp(self):
        self.sis = prueba_brazo.SistemaFalso()
        self.root = Brazo(self.sis, Auditoria(os.path.join(tempfile.mkdtemp(), "a.jsonl")))
        self.yo = Llamador(**prueba_brazo.NUCLEO)
        self.sesion = SesionFalsa()
        self.pasos = []
        self.b = cliente.BrazoDBus(sesion=self.sesion, al_paso=lambda t, f: self.pasos.append(t))
        self.claves = []

        async def falso(metodo, valores, firma, espera):  # hace de bus: llama al brazo como lo haría servicio.py
            self.b._bucle = asyncio.get_running_loop()
            if metodo == "Permiso":
                ficha, rechazo = self.root.permiso(self.yo, *valores)
                if ficha is None:
                    raise Rechazo(json.dumps(rechazo))
                return ficha
            al_paso = lambda t, f=-1.0: self.b._bucle.call_soon_threadsafe(self.b.al_paso, t, f)
            if metodo == "ConectarWifi":
                args_json, ficha, clave = valores
                self.claves.append(clave)
                return json.dumps(self.root.hacer(self.yo, "red.conectar", args_json, ficha, al_paso, clave=clave))
            return json.dumps(self.root.hacer(self.yo, *valores, al_paso))

        self.b._dbus = falso

    def correr(self, corrutina):
        return asyncio.run(corrutina)

    def test_instalar_con_permiso_y_deshacer(self):
        async def flujo():
            ficha = await self.b.permiso("paquetes.instalar", {"nombre": "cowsay"})
            r = await self.b.hacer("paquetes.instalar", {"nombre": "cowsay"}, ficha)
            await asyncio.sleep(0)
            return r
        r = self.correr(flujo())
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["deshacer"], {"herramienta": "paquetes", "accion": "quitar", "args": {"nombre": "cowsay"}})
        self.assertIn("Instalando cowsay… 50 %", self.pasos)

    def test_sin_permiso_dice_el_porque(self):
        self.yo.bloqueada = True

        async def flujo():
            ficha = await self.b.permiso("paquetes.instalar", {"nombre": "sl"})
            self.assertIsNone(ficha)
            return await self.b.hacer("paquetes.instalar", {"nombre": "sl"}, ficha)
        r = self.correr(flujo())
        self.assertEqual(r["motivo"], "bloqueada")
        self.assertEqual(self.sis.tareas, [])

    def test_wifi_directo_y_con_clave(self):
        self.sis.wifi = "Oficina"
        r = self.correr(self.b.hacer("red.conectar", {"red": "Bar"}))  # nivel libre: el cliente pide la ficha
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["deshacer"], {"herramienta": "red", "accion": "conectar", "args": {"red": "Oficina"}})
        r = self.correr(self.b.conectar_wifi("Casa", "contraseña-buena"))
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.claves, ["contraseña-buena"])

    def test_controladores_revisa_y_firma_lo_revisado(self):
        async def flujo():
            ficha = await self.b.permiso("equipo.controladores", {})
            return await self.b.hacer("equipo.controladores", {}, ficha)
        r = self.correr(flujo())
        self.assertTrue(r["ok"], r)
        instalado = self.sis.tareas[-1][self.sis.tareas[-1].index("--") + 1:]
        self.assertEqual(instalado, ["firmware-iwlwifi", "firmware-realtek"])  # con arranque seguro: sin nvidia

    def test_controladores_lista_exacta_del_nucleo(self):
        """El núcleo revisó, enseñó la lista y la persona dijo «sí»: el permiso es para esa lista y nada más."""
        async def flujo():
            revision = await self.b.hacer("equipo.diagnosticar", {"que": "controladores"})
            self.assertEqual(revision["datos"]["instalables"], ["firmware-iwlwifi", "firmware-realtek"])
            ficha = await self.b.permiso("equipo.controladores", {"paquetes": ["firmware-realtek"]})
            r = await self.b.hacer("equipo.controladores", {"paquetes": ["firmware-realtek"]}, ficha)
            otra = await self.b.permiso("equipo.controladores", {"paquetes": ["cowsay"]})
            return r, await self.b.hacer("equipo.controladores", {"paquetes": ["cowsay"]}, otra)
        r, malo = self.correr(flujo())
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.sis.tareas[-1][self.sis.tareas[-1].index("--") + 1:], ["firmware-realtek"])
        self.assertFalse(malo["ok"])
        self.assertEqual(malo["motivo"], "no_revisado")

    def test_quitar_lo_del_sistema_lleva_el_boton(self):
        self.sis.instalados.add("kate")

        async def quitar(args):
            ficha = await self.b.permiso("paquetes.quitar", args)
            return await self.b.hacer("paquetes.quitar", args, ficha)
        self.assertEqual(self.correr(quitar({"nombre": "kate"}))["motivo"], "boton")
        self.assertTrue(self.correr(quitar({"nombre": "kate", "boton": True}))["ok"])
        self.sis.instalados.add("systemd")
        self.assertEqual(self.correr(quitar({"nombre": "systemd", "boton": True}))["motivo"], "del_sistema")
        self.assertEqual(self.correr(quitar({"nombre": "sl", "boton": "si"}))["motivo"], "no_instalado")

    def test_controladores_nada_que_instalar(self):
        self.sis.instalados |= {"firmware-iwlwifi", "firmware-realtek"}
        self.sis.salidas[("isenkram-lookup",)] = (0, "firmware-realtek\n")

        async def flujo():
            ficha = await self.b.permiso("equipo.controladores", {})
            return await self.b.hacer("equipo.controladores", {}, ficha)
        r = self.correr(flujo())
        self.assertTrue(r["ok"])
        self.assertIn("funciona", r["texto"])
        self.assertEqual(self.sis.tareas, [])

    def test_diagnosticar_elige_verbo(self):
        self.sis.salidas[("nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device")] = (
            0, "enp0s1:ethernet:connected:Cable\n")
        self.sis.salidas[("nmcli", "-t", "networking", "connectivity", "check")] = (0, "full\n")
        self.assertIn("internet", self.correr(self.b.hacer("equipo.diagnosticar", {"que": "el wifi"}))["texto"])
        self.assertIn("Puedo instalar", self.correr(self.b.hacer("equipo.diagnosticar", {"que": "gráfica"}))["texto"])
        self.assertIn("núcleos", self.correr(self.b.hacer("equipo.diagnosticar", {"que": "todo"}))["texto"])

    def test_lo_de_la_sesion_sigue_en_la_sesion(self):
        r = self.correr(self.b.hacer("sistema.volumen", {"modo": "subir"}))
        self.assertEqual(r["texto"], "Hecho en la sesión.")
        self.assertEqual(self.sesion.llamadas, [("sistema.volumen", {"modo": "subir"}, None)])

    def test_sin_servicio_frase_humana(self):
        async def roto(*a):
            raise OSError("[Errno 2] No such file or directory: /run/dbus/system_bus_socket")
        self.b._dbus = roto
        r = self.correr(self.b.hacer("paquetes.actualizar", {}, "x"))
        self.assertFalse(r["ok"])
        self.assertNotRegex(r["texto"], prueba_brazo.PROHIBIDAS)
        self.assertIsNone(self.correr(self.b.permiso("paquetes.quitar", {"nombre": "sl"})))


if __name__ == "__main__":
    unittest.main()
