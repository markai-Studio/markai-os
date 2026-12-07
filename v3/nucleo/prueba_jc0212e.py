# SPDX-License-Identifier: GPL-3.0-or-later
"""prueba_jc0212e · JC 02/12 (Asus, 2912f): pidió Obsidian; se instaló, pero Markai nunca se lo dijo.

Regla (CORRECCIONES 02/12): toda instalación que empieza Markai acaba con un aviso («Listo, ya está instalado
Obsidian» o el error), hablado y en su tarjeta, y solo después de comprobar en el sistema que quedó.
Casos: acaba después de que el turno se cortó (tiempo, «para»); la llamada al brazo se cae pero la instalación sigue;
el brazo dice que sí y el sistema no lo muestra; por la terminal (tras comprobar); y si falla, el aviso del error.

Uso: python3 -m unittest prueba_jc0212e     (desde v3/nucleo)
"""
import asyncio
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: datos en una carpeta temporal)
from dobles import BrazoFalso, ClientePrueba
import frases
import frenos
import instalado
import nucleo as nucleo_mod
import terminal as terminal_mod
from prueba_nucleo import Base

LISTO_VLC = frases.frase("instalar_listo", nombre="VLC")
LISTO_OBSIDIAN = frases.frase("instalar_listo", nombre="Obsidian")


class BrazoLento(BrazoFalso):
    """Instala cuando se le suelta (`soltar`), y dice lo que de verdad hay instalado (`esta_instalado`)."""

    def __init__(self):
        super().__init__()
        self.instalados, self.mirados = set(), []
        self.soltar = asyncio.Event()
        self.queda = True            # la instalación deja el programa en el sistema
        self.dice = None             # lo que contesta el brazo (None: lo de BrazoFalso)
        self.root_instala = True     # la orden de root de la terminal deja el programa

    async def hacer(self, verbo, args, ficha=None):
        if verbo in ("paquetes.instalar", "paquetes.quitar"):
            await self.soltar.wait()
        r = await super().hacer(verbo, args, ficha)
        if verbo == "paquetes.instalar" and r.get("ok") and self.queda:
            self.instalados.add(args["nombre"])
        if verbo == "paquetes.quitar" and r.get("ok") and self.queda:
            self.instalados.discard(args["nombre"])
        return dict(self.dice) if self.dice is not None and verbo.startswith("paquetes.") else r

    async def terminal_root(self, orden, codigo):
        r = await super().terminal_root(orden, codigo)
        hallado = instalado.de_orden(orden)
        if r.get("ok") and hallado and self.root_instala:
            self.instalados.add(hallado[1])
        return r

    async def esta_instalado(self, tipo, paquete):
        self.mirados.append(paquete)
        return paquete in self.instalados


class Modulo(unittest.TestCase):
    def test_reconoce_lo_que_instala_o_quita(self):
        self.assertEqual(instalado.de_orden("sudo flatpak install -y flathub md.obsidian.Obsidian"),
                         ("flatpak", "md.obsidian.Obsidian", False, "Obsidian"))
        self.assertEqual(instalado.de_orden("flatpak uninstall -y md.obsidian.Obsidian")[2], True)
        self.assertEqual(instalado.de_orden("sudo apt remove -y vlc")[:3], ("apt", "vlc", True))
        self.assertEqual(instalado.de_orden("sudo apt install -y vlc")[:3], ("apt", "vlc", False))
        for otra in ("ls -la", "sudo apt update", "flatpak list", "apt remove vlc gimp", "rm -rf x; apt remove vlc"):
            self.assertIsNone(instalado.de_orden(otra), otra)
        self.assertEqual(instalado.de_accion("paquetes", "instalar", {"nombre": "md.obsidian.Obsidian"})[3], "Obsidian")
        self.assertEqual(instalado.de_accion("paquetes", "instalar_oficial", {"nombre": "google-chrome-stable"}),
                         ("apt", "google-chrome-stable", False, "Google Chrome"))
        self.assertIsNone(instalado.de_accion("apps", "abrir", {"nombre": "vlc"}))

    def test_comprueba_en_el_sistema(self):
        def correr(salidas):
            return lambda argv: salidas.get(argv[0])
        self.assertTrue(instalado.comprobar("flatpak", "md.obsidian.Obsidian", correr({"flatpak": (0, "")})))
        self.assertFalse(instalado.comprobar("flatpak", "md.obsidian.Obsidian", correr({"flatpak": (1, "")})))
        self.assertTrue(instalado.comprobar("apt", "vlc", correr({"dpkg-query": (0, "ii ")})))
        self.assertFalse(instalado.comprobar("apt", "vlc", correr({"dpkg-query": (0, "rc ")})))
        self.assertIsNone(instalado.comprobar("apt", "vlc", correr({})), "sin dpkg no se sabe (no se afirma)")
        self.assertTrue(instalado.quedo(False, quitar=True))
        self.assertIsNone(instalado.quedo(None, quitar=False))

    def test_frases_en_el_idioma(self):
        for clave in ("instalar_listo", "quitar_listo", "instalar_no_quedo", "quitar_no_quedo", "instalar_sigue",
                      "quitar_sigue", "instalar_no_se", "quitar_no_se"):
            texto = frases.frase(clave, nombre="Obsidian")
            self.assertIn("Obsidian", texto, clave)
            self.assertFalse(frases.tiene_prohibido(texto), clave)
        self.assertEqual(LISTO_OBSIDIAN, "Listo, ya está instalado Obsidian.")


class Avisa(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.brazo = self.nucleo.brazo = BrazoLento()
        self.voz = await ClientePrueba(self.ruta, "voz").__aenter__()

    async def asyncTearDown(self):
        await self.voz.__aexit__()
        await super().asyncTearDown()

    async def pedir_y_si(self, pedido="Instala vlc"):
        await self.cara.pedir(pedido)
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "progreso", 5)
        return p

    async def dicho(self, texto, espera=5.0):
        await self.voz.esperar(lambda m: m["tipo"] == "decir" and texto in m["texto"], espera)

    async def test_acaba_tras_el_tiempo_del_turno_y_avisa(self):
        # El turno se acaba (antes 120 s) mientras el brazo sigue instalando: no se dice «lo dejo aquí», y al acabar
        # llega «Listo, ya está instalado VLC», hablado, tras mirar el sistema
        with mock.patch.object(nucleo_mod, "TOPE_PEDIDO", 0.2), mock.patch.object(instalado, "ESPERA", 0.3):
            await self.pedir_y_si()
            sigue = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "aviso", 5)
        self.assertEqual(sigue["texto"], frases.frase("instalar_sigue", nombre="VLC"))
        self.assertNotIn("Lo dejo aquí", sigue["texto"])
        self.assertEqual(self.brazo.mirados, [], "nada se afirma antes de que acabe")
        self.brazo.soltar.set()
        fin = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho"
                                      and LISTO_VLC in m["texto"], 5)
        await self.dicho(LISTO_VLC)
        self.assertIn("vlc", self.brazo.mirados, "se miró el sistema antes de decirlo")
        self.assertNotEqual(fin["id"], sigue["id"])

    async def test_para_o_otra_pregunta_no_pierden_el_aviso(self):
        await self.pedir_y_si()
        await self.cara.mandar({"tipo": "toque", "accion": "parar"})
        await asyncio.sleep(0.1)
        self.brazo.soltar.set()
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho" and LISTO_VLC in m["texto"], 5)
        await self.dicho(LISTO_VLC)

    async def test_lo_normal_dice_listo_tras_mirar(self):
        self.brazo.soltar.set()
        p = await self.pedir_y_si()
        fin = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == p["id"] and m["clase"] == "hecho", 5)
        self.assertIn(LISTO_VLC, fin["texto"])
        self.assertEqual(self.brazo.mirados, ["vlc"])

    async def test_el_brazo_dice_que_si_pero_no_quedo(self):
        self.brazo.queda = False   # el brazo contesta «Instalado» pero el sistema no lo muestra: nunca «listo»
        self.brazo.soltar.set()
        p = await self.pedir_y_si()
        fin = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == p["id"]
                                      and m["clase"] in ("hecho", "aviso"), 5)
        self.assertEqual(fin["clase"], "aviso")
        self.assertIn(frases.frase("instalar_no_quedo", nombre="VLC"), fin["texto"])
        self.assertFalse(any("Listo" in t for t in self.cara.textos()))

    async def test_falla_tras_cortarse_y_avisa_el_error(self):
        self.brazo.queda = False
        self.brazo.dice = {"ok": False, "motivo": "fallo", "texto": ""}
        await self.pedir_y_si()
        await self.cara.mandar({"tipo": "toque", "accion": "parar"})
        await asyncio.sleep(0.1)
        self.brazo.soltar.set()
        error = frases.frase("instalar_no_quedo", nombre="VLC")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "aviso" and error in m["texto"], 5)
        await self.dicho(error)
        self.assertFalse(any(LISTO_VLC in t for t in self.cara.textos()))

    async def test_la_llamada_al_brazo_se_cae_y_la_instalacion_sigue(self):
        # La unidad de systemd del brazo sigue instalando aunque la llamada se caiga: se mira hasta que quede
        self.brazo.dice = {"ok": False, "motivo": "no_disponible", "texto": frases.frase("no_disponible")}
        self.brazo.queda = False
        self.brazo.soltar.set()
        with mock.patch.object(nucleo_mod.Nucleo, "VIGILAR_INSTALACION", (0.05, 5.0)):
            await self.pedir_y_si()
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "aviso", 5)
            self.assertIn("vlc", self.nucleo._vigilando_instalacion)
            self.brazo.instalados.add("vlc")   # acabó en su unidad, sin nadie esperando
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho"
                                    and LISTO_VLC in m["texto"], 5)
        await self.dicho(LISTO_VLC)
        self.assertNotIn("vlc", self.nucleo._vigilando_instalacion)

    async def test_quitar_tambien_avisa_tras_mirar(self):
        self.brazo.instalados.add("vlc")
        self.brazo.soltar.set()
        await self.cara.pedir("Desinstala vlc")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        fin = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == p["id"] and m["clase"] == "hecho", 5)
        self.assertIn(frases.frase("quitar_listo", nombre="VLC"), fin["texto"])
        self.assertNotIn("vlc", self.brazo.instalados)

    # ── revisión 03/12: quitar lo que no estaba instalado no es «Listo, ya lo quité» ──
    async def test_quitar_lo_que_no_estaba_lo_dice(self):
        # VM 2912h: ni pregunta ni botón: el sistema dice que no está y se dice así
        self.brazo.soltar.set()
        await self.cara.pedir("Desinstala vlc")
        fin = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] in ("hecho", "aviso", "pregunta"), 5)
        self.assertNotEqual(fin["clase"], "pregunta")
        self.assertIn(frases.frase("quitar_no_estaba", nombre="VLC"), " ".join(self.cara.textos()))
        self.assertFalse(any(frases.frase("quitar_listo", nombre="VLC") in t for t in self.cara.textos()))

    async def test_quitar_que_falla_pero_ya_no_esta_si_es_listo(self):
        # estaba instalado y el brazo dijo «fallo», pero al mirar ya no está: eso sí quedó quitado
        self.brazo.instalados.add("vlc")
        inst = instalado.de_accion("paquetes", "quitar", {"nombre": "vlc"})
        antes = await self.nucleo._instalado(inst[0], inst[1])
        self.brazo.instalados.discard("vlc")
        r = await self.nucleo._confirmar_instalacion(inst, nucleo_mod.herramientas.Resultado("", ok=False, motivo="fallo"),
                                                     antes)
        self.assertTrue(r.ok)
        self.assertEqual(r.texto, frases.frase("quitar_listo", nombre="VLC"))
        # sin saber cómo estaba antes, el fallo es fallo
        r = await self.nucleo._confirmar_instalacion(inst, nucleo_mod.herramientas.Resultado("x", ok=False,
                                                                                               motivo="fallo"))
        self.assertFalse(r.ok)

    async def quitar_por_terminal(self, codigo, quita):
        # la orden de la persona (sin root): «flatpak uninstall --user»; la salida va simulada
        orden = "flatpak uninstall --user -y md.obsidian.Obsidian"

        def ejecutar(*a, **k):
            if quita:
                self.brazo.instalados.discard("md.obsidian.Obsidian")
            return terminal_mod.Salida(codigo, "error: md.obsidian.Obsidian not installed" if codigo else "ok")
        p = nucleo_mod.Pendiente(self.nucleo._id("t"), "terminal", "ejecutar", {"orden": orden}, frenos.CON_VOZ,
                                 "desinstala obsidian")
        with mock.patch.object(terminal_mod, "ejecutar", ejecutar):
            await self.nucleo._terminal_hacer(p)
        return await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == p.id
                                       and m["clase"] in ("hecho", "aviso"), 5)

    async def test_quitar_por_la_terminal_lo_que_no_estaba(self):
        fin = await self.quitar_por_terminal(1, quita=False)
        no_estaba = frases.frase("quitar_no_estaba", nombre="Obsidian")
        self.assertEqual((fin["clase"], fin["texto"]), ("aviso", no_estaba))
        await self.dicho(no_estaba)
        self.assertFalse(any("Listo" in t for t in self.cara.textos()))

    async def test_quitar_por_la_terminal_lo_que_estaba(self):
        self.brazo.instalados.add("md.obsidian.Obsidian")
        fin = await self.quitar_por_terminal(0, quita=True)
        self.assertEqual((fin["clase"], fin["texto"]), ("hecho", frases.frase("quitar_listo", nombre="Obsidian")))

    # ── por la terminal (la orden de root la hace el brazo): el aviso, tras comprobar ──
    async def terminal(self, orden="flatpak install -y flathub md.obsidian.Obsidian"):
        self.nucleo.ocultar = mock.AsyncMock()
        c = terminal_mod.clasificar(orden, True, self.trabajo)
        p = nucleo_mod.Pendiente(self.nucleo._id("t"), "terminal", "ejecutar", {"orden": orden, "como_root": True},
                                 frenos.CON_CODIGO if c.nivel != terminal_mod.NORMAL else frenos.CON_VOZ,
                                 "instala obsidian")
        p.reto, p.codigo_ok = terminal_mod.Reto(orden, True), True
        await self.brazo.terminal_reto(orden, p.reto.codigo)
        await self.nucleo._terminal_hacer(p)
        return {"id": p.id}

    async def test_por_la_terminal_avisa_tras_comprobar(self):
        p = await self.terminal()
        fin = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == p["id"]
                                      and m["clase"] in ("hecho", "aviso"), 5)
        self.assertEqual(fin["clase"], "hecho")
        self.assertEqual(fin["texto"], LISTO_OBSIDIAN)
        self.assertEqual(self.brazo.mirados, ["md.obsidian.Obsidian"])
        await self.dicho(LISTO_OBSIDIAN)

    async def test_por_la_terminal_sin_quedar_no_dice_listo(self):
        self.brazo.root_instala = False   # la orden «terminó bien» pero el programa no está
        p = await self.terminal()
        fin = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == p["id"]
                                      and m["clase"] in ("hecho", "aviso"), 5)
        self.assertEqual(fin["clase"], "aviso")
        self.assertIn(frases.frase("instalar_no_quedo", nombre="Obsidian"), fin["texto"])
        self.assertNotIn(terminal_mod.texto("hecha"), fin["texto"])
        await self.dicho(frases.frase("instalar_no_quedo", nombre="Obsidian"))

    async def test_otra_orden_de_terminal_como_siempre(self):
        p = await self.terminal("apt-get update")
        fin = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == p["id"]
                                      and m["clase"] in ("hecho", "aviso"), 5)
        self.assertEqual(fin["texto"], terminal_mod.texto("hecha"))
        self.assertEqual(self.brazo.mirados, [])


if __name__ == "__main__":
    unittest.main()
