# SPDX-License-Identifier: GPL-3.0-or-later
"""JC 03/12 (Asus, 2912g): «Markai, instala DaVinci Resolve» → le preguntó tres veces («lo intento de otra forma»),
dijo «espérate que estoy buscando otro método» y al final «no está en Flathub». El porqué de verdad: Blackmagic solo lo
da tras rellenar un registro con datos personales (Markai nunca crea cuentas ni rellena datos).

A. Lo que se sabe que no se puede instalar (catalogo.NO_SE_INSTALA) se dice a la PRIMERA, con su porqué, y se ofrece
   uno parecido y gratis: un «sí» lo instala por el camino de siempre. Ni tienda, ni terminal, ni IA.
B. Lo que no está en ninguna parte (ni la tienda ni una fuente oficial): una respuesta, «¿me dices de dónde se baja?».
C. Dicho eso, la IA no busca «otro método» por la terminal en ese pedido.
Sin red: el catálogo y Flathub van simulados.
Uso: python3 -m unittest prueba_jc0312b   (desde v3/nucleo)
"""
import asyncio
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que nada: datos y registro de prueba)
from dobles import ServidorIA
import catalogo
import nucleo as nucleo_mod
import rapido
from prueba_nucleo import herramienta, nube
from prueba_persona import BaseFase1

DAVINCI = ("DaVinci Resolve no lo puedo instalar yo: Blackmagic pide rellenar un registro con tus datos. "
           "¿Te instalo Kdenlive, que es parecido y gratis?")


def _no_busques(*a, **k):
    raise AssertionError("no se busca en la tienda lo que se sabe que no se puede instalar")


# ───────────────────────── la tabla y el camino rápido ─────────────────────────
class LaTabla(unittest.TestCase):
    def test_los_conocidos(self):
        casos = {"DaVinci Resolve": ("DaVinci Resolve", "kdenlive"), "davinci": ("DaVinci Resolve", "kdenlive"),
                 "adobe photoshop": ("Photoshop", "gimp"), "premiere pro": ("Premiere", "kdenlive"),
                 "illustrator": ("Illustrator", "inkscape"), "microsoft office": ("Microsoft Office",
                                                                                  "libreoffice-writer"),
                 "word": ("Word", "libreoffice-writer"), "excel": ("Excel", "libreoffice-calc"),
                 "power point": ("PowerPoint", "libreoffice-impress"), "itunes": ("iTunes", ""),
                 "final cut pro": ("Final Cut", "kdenlive"), "capcut": ("CapCut", "kdenlive")}
        for dicho, (nombre, alt) in casos.items():
            r = catalogo.no_se_instala(dicho)
            self.assertEqual((r["nombre"], r["alternativa"]), (nombre, alt), dicho)
            if alt:
                self.assertTrue(catalogo.conocido(alt), f"{alt}: el parecido es de la lista curada")

    def test_nada_mas(self):
        for dicho in ("obsidian", "gimp", "kdenlive", "resolver", "wordpress", "vegas de la sierra", ""):
            self.assertIsNone(catalogo.no_se_instala(dicho), dicho)
        self.assertEqual(catalogo.no_se_instala_en("Markai, pon DaVinci Resolve en el equipo")["nombre"],
                         "DaVinci Resolve")
        self.assertIsNone(catalogo.no_se_instala_en("abre mis documentos de wordpress"))

    def test_va_directo_a_instalar(self):
        for f, n in (("Markai, instala DaVinci Resolve", "davinci resolve"), ("instala photoshop", "photoshop"),
                     ("me puedes instalar microsoft office", "microsoft office"), ("instala excel", "excel")):
            self.assertEqual(rapido.buscar(f), ("hacer", "paquetes", "instalar", {"nombre": n}), f)


class _ConNube(BaseFase1):
    def proveedores(self):
        self.ia = ServidorIA(texto="Vale.").arrancar()
        return [nube("groq", self.ia)]


# ───────────────────────── A. a la primera, con su porqué y uno parecido ─────────────────────────
class DaVinciALaPrimera(_ConNube):
    async def test_una_pregunta_y_el_si_instala_kdenlive(self):
        with mock.patch.object(catalogo, "resolver", _no_busques), \
                mock.patch.object(nucleo_mod.instalado_mod, "comprobar", return_value=False):
            await self.cara.pedir("Markai, instala DaVinci Resolve")
            p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 10)
            self.assertEqual(p["texto"], DAVINCI)
            self.assertNotIn("Flathub", " ".join(self.cara.textos()))
            self.assertNotIn("otro camino", " ".join(self.cara.textos()))
            await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
            for _ in range(200):
                if self.brazo.hechas("paquetes.instalar"):
                    break
                await asyncio.sleep(0.02)
            await asyncio.sleep(0.1)
        hechas = self.brazo.hechas("paquetes.instalar")
        self.assertEqual(len(hechas), 1, "un solo «sí», una sola instalación")
        self.assertEqual(hechas[0][1]["nombre"], "kdenlive")
        self.assertEqual(len(self.cara.tarjetas("pregunta")), 1, "una sola pregunta")
        self.assertEqual(self.ia.pedidos, [], "ni la IA ni la terminal")

    async def test_si_ya_tiene_el_parecido_lo_dice(self):
        with mock.patch.object(catalogo, "resolver", _no_busques), \
                mock.patch.object(nucleo_mod.instalado_mod, "comprobar", return_value=True):
            await self.cara.pedir("instala word")
            await self.final(espera=10)
        self.assertEqual(self.cara.tarjetas("pregunta"), [])
        texto = " ".join(self.cara.textos())
        self.assertIn("Word no lo puedo instalar yo: no existe para Linux.", texto)
        self.assertIn("office.com", texto)
        self.assertIn("Ya tienes LibreOffice Writer", texto)
        self.assertEqual(self.brazo.hechas("paquetes.instalar"), [])
        self.assertEqual(self.ia.pedidos, [], "la IA no lo vuelve a intentar")

    async def test_sin_parecido_que_instalar(self):
        with mock.patch.object(catalogo, "resolver", _no_busques):
            await self.cara.pedir("instala itunes")
            await self.final(espera=10)
        self.assertEqual(self.cara.tarjetas("pregunta"), [])
        self.assertIn("iTunes no lo puedo instalar yo: no existe para Linux.", " ".join(self.cara.textos()))
        self.assertEqual(self.ia.pedidos, [])

    async def test_si_lo_pide_la_ia_por_la_terminal_tambien(self):
        # «pon DaVinci en el equipo» lo decide la IA, que intenta bajarlo por la terminal: lo mismo, a la primera
        self.ia.guion = [herramienta("terminal", {"accion": "ejecutar",
                                                  "orden": "wget -O /tmp/resolve.zip https://www.blackmagicdesign.com/x",
                                                  "explicacion": "Bajo DaVinci Resolve"}), "ok"]
        with mock.patch.object(catalogo, "resolver", _no_busques), \
                mock.patch.object(nucleo_mod.instalado_mod, "comprobar", return_value=False):
            await self.cara.pedir("pon el programa DaVinci Resolve en el equipo para editar")
            p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 10)
        self.assertEqual(p["texto"], DAVINCI)
        self.assertFalse(any("$ wget" in d for d in p.get("detalle") or []), "ninguna orden de terminal")


class TeamsEnElNavegador(_ConNube):
    # JC 03/12: «instala Microsoft Teams» pidió primero un código y luego dijo que no. Microsoft retiró su app de Linux:
    # se dice a la primera y se ofrece su web oficial (nunca un clon no oficial); ni código ni contraseña
    async def test_ofrece_la_web_y_el_si_la_abre(self):
        self.assertEqual(rapido.buscar("instala microsoft teams"),
                         ("hacer", "paquetes", "instalar", {"nombre": "microsoft teams"}))
        with mock.patch.object(catalogo, "resolver", _no_busques):
            await self.cara.pedir("Markai, instala Microsoft Teams")
            p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 10)
            self.assertEqual(p["texto"], "Microsoft Teams ya no tiene programa oficial para Linux; funciona en el "
                                         "navegador. ¿Te abro teams.microsoft.com?")
            self.assertEqual(self.nucleo.pendiente.args, {"url": "https://teams.microsoft.com"})
            await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
            await self.final(espera=10)
        self.assertEqual(self.brazo.hechas("paquetes.instalar"), [], "nada que instalar")
        self.assertEqual(len(self.cara.tarjetas("pregunta")), 1, "una sola pregunta, sin código")
        self.assertEqual(self.ia.pedidos, [])
        self.assertNotIn("código", " ".join(self.cara.textos()).lower())


# ───────────────────────── B. lo que no está en ninguna parte: una respuesta ─────────────────────────
class NoEstaEnNingunaParte(_ConNube):
    async def test_una_respuesta_sin_vueltas(self):
        with mock.patch.object(catalogo, "resolver", return_value=None), \
                mock.patch.object(nucleo_mod.puente_mod, "hay_internet", return_value=True):
            await self.cara.pedir("instala zorblax studio")
            await self.final(espera=10)
        self.assertEqual(self.cara.tarjetas("pregunta"), [], "ni «¿sigo?» ni órdenes que confirmar")
        self.assertIn("No encuentro «zorblax studio» en la tienda ni en una web oficial que conozca. ¿Me dices de "
                      "dónde se baja?", " ".join(self.cara.textos()))
        self.assertEqual(self.ia.pedidos, [], "la IA no busca «otro método»")
        self.assertEqual(self.brazo.hechas(), [])

    async def test_sin_internet_se_dice_eso(self):
        with mock.patch.object(catalogo, "resolver", return_value=None), \
                mock.patch.object(nucleo_mod.puente_mod, "hay_internet", return_value=False):
            clase, texto = await self.nucleo._accion("paquetes", "instalar", {"nombre": "zorblax studio"},
                                                     "instala zorblax studio", "t1", sin_ia=True)
        self.assertEqual((clase, texto), ("fallo", nucleo_mod.frase("sin_red_accion")))


# ───────────────────────── C. dicho eso, nada de «otro método» por la terminal ─────────────────────────
class NiOtroMetodo(_ConNube):
    async def test_la_terminal_no_lo_reintenta(self):
        with mock.patch.object(catalogo, "resolver", return_value=None), \
                mock.patch.object(nucleo_mod.puente_mod, "hay_internet", return_value=True):
            await self.nucleo._accion("paquetes", "instalar", {"nombre": "zorblax studio"}, "pon zorblax studio", "t1")
            clase, texto = await self.nucleo._accion(
                "terminal", "ejecutar", {"orden": "sudo flatpak install -y flathub io.zorblax.Studio"},
                "pon zorblax studio", "t1")
        self.assertEqual(clase, "fallo")
        self.assertIn("No lo intentes por otro camino", texto)
        self.assertIsNone(self.nucleo.pendiente, "ninguna pregunta")

    async def test_buscalo_por_otro_camino_sigue_valiendo(self):
        # si la persona lo pide con sus palabras, la terminal sigue (con cada orden a la vista)
        with mock.patch.object(catalogo, "resolver", return_value=None), \
                mock.patch.object(nucleo_mod.puente_mod, "hay_internet", return_value=True):
            await self.nucleo._accion("paquetes", "instalar", {"nombre": "zorblax studio"}, "instala zorblax studio",
                                      "t1", sin_ia=True)
        self.assertEqual(self.nucleo.tienda_pendiente["nombre"], "zorblax studio")


# ───────────────────────── revisión 03/12: lo que se instala, no lo que se nombra ─────────────────────────
DRIVER = "instala el driver de mi impresora, la necesito para imprimir un Excel"
TEAMS = "instala el controlador de la cámara, lo necesito para las reuniones de teams"


class SoloLoQueSeInstala(_ConNube):
    def test_la_frase_entera_no_cuenta(self):
        for f in (DRIVER, TEAMS, "instala zoom para abrir un word", "descarga la factura en excel"):
            self.assertIsNone(catalogo.no_se_instala_pedido(f), f)
        for f, n in (("instala excel", "Excel"), ("Markai, instálame Microsoft Teams, porfa", "Microsoft Teams"),
                     ("instala davinci resolve", "DaVinci Resolve"), ("pon el programa DaVinci Resolve", "DaVinci Resolve"),
                     ("quiero instalar el office 365", "Microsoft Office")):
            self.assertEqual((catalogo.no_se_instala_pedido(f) or {}).get("nombre"), n, f)

    async def orden(self, orden, pedido):
        with mock.patch.object(catalogo, "resolver", return_value=None), \
                mock.patch.object(catalogo, "en_repos", return_value=False), \
                mock.patch.object(nucleo_mod.puente_mod, "hay_internet", return_value=True):
            return await self.nucleo._accion("terminal", "ejecutar", {"orden": orden}, pedido, "t1")

    async def test_el_driver_sigue_su_camino(self):
        for pedido in (DRIVER, TEAMS):
            self.nucleo._turno().no_hallado = ""
            clase, texto = await self.orden("sudo apt install -y printer-driver-hpcups", pedido)
            self.assertNotIn("Excel", texto, pedido)
            self.assertNotIn("Teams", texto, pedido)
            self.assertEqual(self.nucleo._turno().no_hallado, "", "las demás órdenes del turno siguen valiendo")
            self.assertFalse(any(n in self.nucleo.no_instalables for n in ("Excel", "Microsoft Teams")))
            self.nucleo.pendiente = None

    async def test_lo_que_se_pide_instalar_si_se_ataja(self):
        for pedido, orden, nombre in (
                ("instala excel", "sudo apt install -y wine", "Excel"),
                ("instala microsoft teams", "wget https://teams.microsoft.com/x.deb", "Microsoft Teams"),
                ("instala davinci resolve", "wget -O /tmp/r.zip https://www.blackmagicdesign.com/x", "DaVinci Resolve"),
                # la persona no lo nombra, pero la orden instala ese programa
                ("ponme algo para videollamadas", "flatpak install -y flathub com.microsoft.Teams", "Microsoft Teams")):
            self.nucleo._turno().no_hallado = ""
            self.nucleo.no_instalables.clear()
            self.nucleo.pendiente = None
            with mock.patch.object(catalogo, "resolver", _no_busques):
                await self.orden(orden, pedido)
            self.assertEqual(self.nucleo._turno().no_hallado, nombre, pedido)   # su respuesta, a la primera


if __name__ == "__main__":
    unittest.main()
