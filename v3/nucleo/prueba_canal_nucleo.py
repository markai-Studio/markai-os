"""La pregunta de las actualizaciones de Markai por internet en el núcleo (beta pública, 25/11).

v3/sistema/novedades manda {"tipo": "anuncio", "pregunta": "markai", "version": …}. Una sola confirmación, hablada o
con el botón (no tras «Markai»: pudo ser la tele), nunca con la pantalla bloqueada; el «sí» solo pide al brazo esa
versión («markai.actualizar»), que lo comprueba todo él (v3/sistema/prueba_canal.py).
Uso: python3 -m unittest prueba_canal_nucleo   (desde v3/nucleo)
"""
import asyncio
import unittest

import dobles  # noqa: F401  (antes que frenos: los datos van a una carpeta temporal)
from brazo import BrazoDBus
from dobles import BrazoFalso, ClientePrueba
from prueba_nucleo import Base

TEXTO = "Hay una actualización de Markai (la barra se cierra con Esc). ¿La pongo?"


class BrazoCanal(BrazoFalso):
    CON_PERMISO = BrazoFalso.CON_PERMISO | {"markai.actualizar", "sistema.reiniciar"}
    respuesta = {"ok": True, "texto": "Empiezo a poner la actualización de Markai 1.2. Tarda unos minutos; al "
                                      "terminar, Markai se reinicia solo y te lo digo."}

    async def hacer(self, verbo, args, ficha=None):
        r = await super().hacer(verbo, args, ficha)
        if verbo == "markai.actualizar" and r.get("ok"):
            return dict(self.respuesta)
        return r


class LaPregunta(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.brazo = self.nucleo.brazo = BrazoCanal()

    async def aviso(self, version="1.2"):
        async with ClientePrueba(self.ruta, "prueba") as novedades:
            await novedades.mandar({"tipo": "anuncio", "texto": TEXTO, "abrir": True, "pregunta": "markai",
                                    "version": version})
            if version is None:
                await asyncio.sleep(0.3)
                return None
            return await novedades.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")

    async def test_con_un_si_lo_pide_al_brazo(self):
        q = await self.aviso()
        self.assertEqual(q["texto"], TEXTO)
        await self.cara.pedir("sí")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == q["id"] and m["clase"] == "hecho",
                                    10)
        self.assertIn("Empiezo a poner la actualización de Markai 1.2", m["texto"])
        self.assertEqual([(v, a) for v, a, _ in self.brazo.hechas()], [("markai.actualizar", {"version": "1.2"})])

    async def test_con_el_boton_tambien(self):
        q = await self.aviso()
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": q["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == q["id"] and m["clase"] == "hecho", 10)
        self.assertEqual(len(self.brazo.hechas("markai.actualizar")), 1)

    async def test_al_acabar_ofrece_reiniciar(self):
        # JC 07/12: «la persona dice que sí y se hace todo, incluso el reinicio»
        texto = "Listo: Markai quedó actualizado a la versión 1.2. Para terminar hay que reiniciar. ¿Reinicio ahora?"
        async with ClientePrueba(self.ruta, "prueba") as novedades:
            await novedades.mandar({"tipo": "anuncio", "texto": texto, "abrir": True, "pregunta": "reiniciar"})
            q = await novedades.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        await self.cara.pedir("sí")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == q["id"] and m["clase"] == "hecho", 10)
        self.assertEqual([v for v, _, _ in self.brazo.hechas()], ["sistema.reiniciar"])

    async def test_reiniciar_con_un_no_nada(self):
        async with ClientePrueba(self.ruta, "prueba") as novedades:
            await novedades.mandar({"tipo": "anuncio", "texto": "¿Reinicio ahora?", "abrir": True,
                                    "pregunta": "reiniciar"})
            await novedades.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        await self.cara.pedir("no")
        await asyncio.sleep(0.3)
        self.assertEqual(self.brazo.hechas(), [])

    async def test_con_un_no_nada(self):
        q = await self.aviso()
        await self.cara.mandar({"tipo": "toque", "accion": "no", "id": q["id"]})
        await asyncio.sleep(0.3)
        self.assertEqual(self.brazo.hechas(), [])

    async def test_no_vale_tras_markai(self):
        await self.aviso()
        await self.nucleo.pedido("sí", "voz", por_palabra=True)
        await asyncio.sleep(0.3)
        self.assertEqual(self.brazo.hechas(), [])
        self.assertIsNotNone(self.nucleo.pendiente, "sigue esperando el botón o un «sí» sin «Markai»")

    async def test_con_la_pantalla_bloqueada_no(self):
        q = await self.aviso()
        self.bloqueada = True
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": q["id"]})
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == q["id"] and m["clase"] == "aviso",
                                    10)
        self.assertIn("bloquead", m["texto"].lower())
        self.assertEqual(self.brazo.hechas(), [])

    async def test_si_el_brazo_dice_que_no_se_cuenta(self):
        self.brazo.respuesta = {"ok": False, "motivo": "medida", "texto": "Estás en una conexión que cobra por datos."}
        q = await self.aviso()
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": q["id"]})
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == q["id"] and m["clase"] == "aviso",
                                    10)
        self.assertIn("cobra por datos", m["texto"])

    async def test_una_version_rara_no_pregunta_nada(self):
        for raro in ("1.2; rm -rf /", "", "2411"):
            async with ClientePrueba(self.ruta, "prueba") as novedades:
                await novedades.mandar({"tipo": "anuncio", "texto": TEXTO, "pregunta": "markai", "version": raro})
                await asyncio.sleep(0.2)
        self.assertIsNone(self.nucleo.pendiente)
        self.assertEqual(self.cara.tarjetas("pregunta"), [])


class ElBrazoDeVerdad(unittest.TestCase):
    def test_solo_pasa_la_version(self):
        b = BrazoDBus()
        self.assertEqual(b.DE_ROOT["markai.actualizar"], "markai.actualizar")
        self.assertEqual(b._args_root("markai.actualizar", {"version": "1.2", "url": "https://otra", "boton": True}),
                         {"version": "1.2"})


if __name__ == "__main__":
    unittest.main()
