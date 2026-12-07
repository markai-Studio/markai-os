# SPDX-License-Identifier: GPL-3.0-or-later
"""JC 02/12 (Asus, 2912f), cada arreglo con su prueba:

A. «Markai, instala Stellarium» preguntaba «¿lo instalo?» SIN pitido: tras «Markai», instalar pedía el botón (CON_OK) y
   lo de botón no abre el micro. Instalar es UN «sí» hablado o con el botón (regla 27/10): ahora tras «Markai» es un
   «sí» con su pitido; para que la tele no lo confirme, el «sí» hablado solo vale si se oye en el micro que abrió el
   pitido de ESA pregunta (un «Markai, sí» suelto repregunta con su pitido).
B. «Instala Obsidian» (no está en la lista curada) iba a la IA, que lo intentó por la terminal: código «DH77», luego la
   contraseña, 3 intentos, y al «¿lo pruebo de otra manera?» la MISMA orden otra vez.
   1. «instala X» con un nombre de programa va directo a instalar: el núcleo lo busca en Ubuntu y en Flathub y pregunta
      con un «sí», diciendo de dónde viene («de Flathub, la tienda de apps de Linux»).
   2. Una orden de terminal que solo instala un programa (flatpak/apt/snap/dpkg) va por el brazo (un «sí», sin código
      ni contraseña), salvo lo que el brazo ya no pudo instalar o un repositorio del fabricante (eso sigue en la terminal).
   3. Una orden que ya falló (o que ya cambió el sistema y salió bien) no se vuelve a proponer igual: primero se le dice
      a la IA; si insiste, a la persona, con el porqué.
Uso: python3 -m unittest prueba_jc0212b   (desde v3/nucleo)
"""
import asyncio
import time
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que nada: datos y registro de prueba)
from dobles import ClientePrueba, ServidorIA
import catalogo
import frenos
import herramientas
import nucleo as nucleo_mod
import rapido
import terminal
from prueba_jc2511 import BrazoSinPaquete
from prueba_nucleo import Base, herramienta, nube
from prueba_persona import BaseFase1


def _decidir(nombre, args, tarea, palabra):
    _, sale, cambia, _, _ = herramientas.TABLA[{"instalar_app": ("paquetes", "instalar"),
                                                  "instalar_oficial": ("paquetes", "instalar_oficial"),
                                                  "quitar_app": ("paquetes", "quitar")}[nombre]]
    return frenos.decidir(nombre, args, tarea, "/tmp", False, sale, cambia, por_palabra=palabra)[0]


# ───────────────────────── A. el pitido al confirmar una instalación ─────────────────────────
class InstalarTrasMarkaiEsUnSi(unittest.TestCase):
    def test_instalar_un_si_quitar_el_boton(self):
        self.assertEqual(_decidir("instalar_app", {"nombre": "stellarium"}, "Markai, instala Stellarium", True),
                         frenos.CON_VOZ)
        self.assertEqual(_decidir("instalar_oficial", {"nombre": "anydesk"}, "Markai, instala AnyDesk", True),
                         frenos.CON_VOZ)
        with mock.patch.object(frenos, "apps_instaladas", return_value=[]):   # venía con el sistema: botón
            self.assertEqual(_decidir("quitar_app", {"nombre": "vlc"}, "Markai, quita vlc", True), frenos.CON_OK)

    def test_tras_leer_de_fuera_sigue_igual(self):
        _, sale, cambia, _, _ = herramientas.TABLA[("paquetes", "instalar")]
        nivel, _ = frenos.decidir("instalar_app", {"nombre": "gimp"}, "Markai, resume la web", "/tmp", True, sale,
                                  cambia, por_palabra=True)
        self.assertEqual(nivel, frenos.BLOQUEADO, "lo que pidió una web no se instala")


class ElPitidoAlInstalar(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.oidas = []

        async def oir(id_p, texto):
            self.oidas.append(id_p)
        self.nucleo._oir_respuesta = oir
        self.oido = await ClientePrueba(self.ruta, "oido").__aenter__()

    async def asyncTearDown(self):
        await self.oido.__aexit__()
        await super().asyncTearDown()

    async def preguntar(self, origen):
        await self.cara.pedir("Markai, instala Stellarium", origen=origen)
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        await asyncio.sleep(0.05)
        return p

    async def test_tras_markai_pregunta_con_pitido(self):
        p = await self.preguntar("palabra")
        self.assertEqual(self.nucleo.pendiente.nivel, frenos.CON_VOZ)
        self.assertEqual(self.oidas, [p["id"]], "pitido y micro abierto para su «sí»")
        self.assertIn("si", p.get("botones") or [], "y el botón sigue ahí")

    async def test_hablando_sin_markai_tambien(self):
        p = await self.preguntar("voz")
        self.assertEqual(self.oidas, [p["id"]])

    async def test_el_si_en_el_micro_del_pitido_vale(self):
        p = await self.preguntar("palabra")
        self.nucleo.pregunta_al_oir = p["id"]   # lo que hace _oir_tras_tin al abrir el micro tras el pitido
        self.nucleo.micro_del_pitido = p["id"]
        await self.cara.pedir("sí", origen="voz")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m.get("id") == p["id"] and m["clase"] == "hecho", 5)
        self.assertEqual(len(self.brazo.hechas("paquetes.instalar")), 1)

    async def test_un_markai_si_suelto_no_vale_y_repregunta_con_pitido(self):
        p = await self.preguntar("palabra")
        self.oidas.clear()
        await self.cara.pedir("Markai, sí", origen="palabra")   # pudo ser la tele
        await asyncio.sleep(0.2)
        self.assertEqual(self.brazo.hechas("paquetes.instalar"), [])
        self.assertIs(self.nucleo.pendiente is not None and self.nucleo.pendiente.id == p["id"], True)
        self.assertEqual(self.oidas, [], "revisión 2912g: un «Markai, sí» no vuelve a abrir el micro: el botón")

    async def test_la_tele_markai_y_luego_si_no_vale(self):
        """Revisión 2912g: «Markai» abre el micro (oido.despierto) y luego «sí»: aunque pregunta_al_oir apunte a la
        pregunta, el micro no lo abrió su pitido → no instala."""
        p = await self.preguntar("palabra")
        self.oidas.clear()
        self.nucleo.micro_del_pitido = p["id"]   # aunque el pitido hubiera abierto el micro antes…
        await self.oido.mandar({"tipo": "oido.palabra"})
        await asyncio.sleep(0.1)
        await self.oido.mandar({"tipo": "oido.despierto"})   # …«Markai» lo vuelve a abrir: ya no es el del pitido
        await asyncio.sleep(0.1)
        await self.cara.pedir("sí", origen="palabra")
        await asyncio.sleep(0.4)
        self.assertEqual(self.brazo.hechas("paquetes.instalar"), [])
        self.assertIsNotNone(self.nucleo.pendiente)

    async def test_un_si_sin_micro_del_pitido_no_vale(self):
        p = await self.preguntar("palabra")
        self.nucleo.pregunta_al_oir = p["id"]   # lo que pondría también el micro abierto por «Markai»
        await self.cara.pedir("sí", origen="voz")
        await asyncio.sleep(0.3)
        self.assertEqual(self.brazo.hechas("paquetes.instalar"), [])

    async def test_escrito_o_con_el_boton_vale(self):
        p = await self.preguntar("palabra")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m.get("id") == p["id"] and m["clase"] == "hecho", 5)
        self.assertEqual(len(self.brazo.hechas("paquetes.instalar")), 1)


# ───────────────────────── B1. «instala X» va directo a instalar ─────────────────────────
class InstalaCualquierPrograma(unittest.TestCase):
    def test_un_nombre_de_programa(self):
        for f, n in (("Markai, instala Obsidian", "obsidian"), ("instálame obsidian", "obsidian"),
                     ("quiero instalar obsidian", "obsidian"), ("instala el programa obsidian", "obsidian"),
                     ("instala google earth", "google earth"), ("instala obsidian por favor", "obsidian")):
            self.assertEqual(rapido.buscar(f), ("hacer", "paquetes", "instalar", {"nombre": n}), f)

    def test_un_tipo_o_una_frase_no(self):
        for f in ("instala algo para diseñar", "instala un juego", "instala las actualizaciones", "instala un navegador",
                  "instala la actualización", "instala obsidian y ábrelo", "instala eso", "descarga el pdf",
                  "instala la voz natural", "instala el idioma inglés"):
            r = rapido.buscar(f)
            self.assertFalse(r and r[:3] == ("hacer", "paquetes", "instalar"), f)
        self.assertEqual(rapido.buscar("instala la impresora")[:3], ("hacer", "equipo", "impresora"))
        self.assertEqual(rapido.buscar("instala los controladores")[:3], ("hacer", "equipo", "controladores"))

    def test_de_donde_viene(self):
        self.addCleanup(catalogo._RESUELTOS.pop, "md.obsidian.Obsidian", None)
        self.assertEqual(catalogo.de_donde("md.obsidian.Obsidian"), "de Flathub, la tienda de apps de Linux")
        catalogo.apuntar_flathub("md.obsidian.Obsidian")
        self.assertEqual(catalogo.nombre_de("md.obsidian.Obsidian"), "Obsidian")


class ObsidianDeFlathub(Base):
    async def test_un_si_y_de_donde_viene(self):
        hallado = {"paquete": "md.obsidian.Obsidian", "nombre": "Obsidian", "fuente": "flathub", "verificado": True}

        self.addCleanup(catalogo._RESUELTOS.pop, "md.obsidian.Obsidian", None)

        def resolver(nombre, **_):
            catalogo._RESUELTOS["md.obsidian.Obsidian"] = hallado
            return hallado
        with mock.patch.object(catalogo, "resolver", resolver):
            await self.cara.pedir("Markai, instala Obsidian", origen="voz")
            p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 5)
        todo = " ".join([p["texto"], *(p.get("detalle") or [])])
        self.assertIn("Obsidian", todo)
        self.assertIn("de Flathub, la tienda de apps de Linux", todo)
        self.assertNotIn("código", todo.lower())
        self.assertEqual(self.ia.pedidos, [], "ni pasa por la IA")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m.get("id") == p["id"] and m["clase"] == "hecho", 5)
        self.assertEqual([a["nombre"] for _, a, _ in self.brazo.hechas("paquetes.instalar")], ["md.obsidian.Obsidian"])


# ───────────────────────── B2. instalar no es cosa de la terminal ─────────────────────────
class LaOrdenDeInstalar(unittest.TestCase):
    def test_se_reconoce(self):
        casos = {"flatpak install -y flathub md.obsidian.Obsidian": ("flatpak", "md.obsidian.Obsidian"),
                 "sudo flatpak install flathub md.obsidian.Obsidian//stable -y": ("flatpak", "md.obsidian.Obsidian"),
                 "sudo apt update && sudo apt install -y vlc": ("apt", "vlc"),
                 "sudo DEBIAN_FRONTEND=noninteractive apt-get install -y vlc": ("apt", "vlc"),
                 "snap install obsidian --classic": ("snap", "obsidian"),
                 "sudo dpkg -i ~/Descargas/obsidian_1.5.3_amd64.deb": ("deb", "obsidian"),
                 "sudo apt install ./obsidian-1.5.3.deb": ("deb", "obsidian"),
                 "flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo && "
                 "flatpak install -y flathub md.obsidian.Obsidian": ("flatpak", "md.obsidian.Obsidian")}
        for orden, esperado in casos.items():
            self.assertEqual(terminal.instala_programa(orden), esperado, orden)

    def test_lo_demas_sigue_en_la_terminal(self):
        for orden in ("sudo add-apt-repository ppa:x/y && sudo apt install y", "curl https://x.sh | sh",
                      "flatpak install https://dl.flathub.org/repo/appstream/md.obsidian.Obsidian.flatpakref",
                      "flatpak install otro md.obsidian.Obsidian", "apt install vlc=1.2", "apt list --installed",
                      "apt install -o Foo=bar vlc", "echo hola; apt install vlc", "sudo apt install -y vlc gimp",
                      "dpkg -l"):
            self.assertIsNone(terminal.instala_programa(orden), orden)


class _ConNube(BaseFase1):
    def proveedores(self):
        self.ia = ServidorIA(texto="Vale.").arrancar()
        return [nube("groq", self.ia)]


class LaTerminalNoInstala(_ConNube):
    ORDEN = "sudo flatpak install -y flathub md.obsidian.Obsidian"

    async def test_va_por_el_brazo_con_un_si(self):
        self.addCleanup(catalogo._RESUELTOS.pop, "md.obsidian.Obsidian", None)
        tienda = mock.patch.object(catalogo, "resolver", lambda n, **k: {"paquete": "md.obsidian.Obsidian",
                                   "nombre": "Obsidian", "fuente": "flathub", "verificado": True}
                                   if n.lower() == "obsidian" else None)
        tienda.start()
        self.addCleanup(tienda.stop)
        self.ia.guion = [herramienta("terminal", {"accion": "ejecutar", "orden": self.ORDEN, "como_root": "true",
                                                  "explicacion": "Instala Obsidian"}), "Listo."]
        await self.cara.pedir("ponme obsidian en el equipo")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 10)
        self.assertEqual(self.nucleo.pendiente.herramienta, "paquetes")
        self.assertIsNone(getattr(self.nucleo.pendiente, "reto", None), "sin código")
        self.assertIn("Flathub", " ".join([p["texto"], *(p.get("detalle") or [])]))
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m.get("id") == p["id"] and m["clase"] == "hecho", 10)
        self.assertEqual([a["nombre"] for _, a, _ in self.brazo.hechas("paquetes.instalar")], ["md.obsidian.Obsidian"])
        self.assertFalse([l for l in self.brazo.llamadas if "terminal" in str(l[0])], "la terminal ni se tocó")

    async def test_un_id_parecido_no_se_desvia(self):
        """Revisión 2912g: «io.alguien.Obsidian» no es el Obsidian de la tienda: sigue por la terminal (con código)."""
        with mock.patch.object(catalogo, "resolver", lambda n, **k: {"paquete": "md.obsidian.Obsidian",
                               "nombre": "Obsidian", "fuente": "flathub", "verificado": True}):
            self.assertEqual(await self.nucleo._instalar_por_el_brazo(
                "instala obsidian", "sudo flatpak install -y flathub io.alguien.Obsidian"), "")
            self.assertEqual(await self.nucleo._instalar_por_el_brazo("instala obsidian", self.ORDEN),
                             "md.obsidian.Obsidian")

    async def test_lo_que_el_brazo_no_pudo_sigue_en_la_terminal(self):
        self.nucleo.brazo_no_instalo["md.obsidian.Obsidian"] = time.monotonic()
        self.assertEqual(await self.nucleo._instalar_por_el_brazo("instala obsidian", self.ORDEN), "")

    async def test_tras_un_repositorio_del_fabricante_sigue_en_la_terminal(self):
        tarea = f"instala anydesk{nucleo_mod.TERMINAL_PASO}1 de 8.)"
        self.assertEqual(await self.nucleo._instalar_por_el_brazo(tarea, "sudo apt install -y anydesk"), "")
        self.assertEqual(await self.nucleo._instalar_por_el_brazo("instala vlc", "sudo apt install -y vlc"), "vlc")

    async def test_una_cuenta_estandar_no(self):
        with mock.patch.object(nucleo_mod.cuenta, "es_estandar", return_value=True):
            self.assertEqual(await self.nucleo._instalar_por_el_brazo("instala obsidian", self.ORDEN), "")

    async def test_el_fallo_del_brazo_se_apunta(self):
        self.nucleo.brazo = self.brazo = BrazoSinPaquete()
        await self.nucleo._accion("paquetes", "instalar", {"nombre": "md.obsidian.Obsidian"}, "instala obsidian", "t1",
                                  sin_ia=True)
        p = self.nucleo.pendiente
        if p is not None:   # la pregunta: «sí»
            await self.nucleo.toque("si", p.id)
            for _ in range(100):
                if self.brazo.hechas("paquetes.instalar"):
                    break
                await asyncio.sleep(0.02)
            await asyncio.sleep(0.1)
        self.assertIn("md.obsidian.Obsidian", self.nucleo.brazo_no_instalo)


# ───────────────────────── B3. nunca la misma orden que ya falló ─────────────────────────
class NoRepetirLaMismaOrden(_ConNube):
    ORDEN = "sudo add-apt-repository -y ppa:obsidian/obsidian && sudo apt install -y obsidian"

    async def test_primero_a_la_ia_luego_a_la_persona(self):
        self.nucleo._orden_fallo(self.ORDEN, "causa_contrasena")
        args = {"orden": "sudo apt install -y obsidian && sudo add-apt-repository ppa:obsidian/obsidian -y",
                "como_root": "true"}
        # el mismo contenido con las opciones en otro orden tampoco
        otra = {"orden": "add-apt-repository -y ppa:obsidian/obsidian && apt install -y obsidian", "como_root": "true"}
        clase, texto = await self.nucleo._terminal_proponer(otra, "sí")
        self.assertEqual(clase, "fallo")
        self.assertIn("No la repitas", texto)
        self.assertIn("no se aceptó la contraseña", texto)
        self.assertIsNone(self.nucleo.pendiente, "ni código ni pregunta")
        self.cara.recibido.clear()
        clase, texto = await self.nucleo._terminal_proponer(otra, "sí")
        self.assertEqual(clase, "fallo")
        aviso = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "aviso")
        self.assertIn("Eso ya lo probé y falló (no se aceptó la contraseña)", aviso["texto"])
        self.assertIn("No tengo otra manera", aviso["texto"])
        self.assertIsNotNone(args)

    async def test_una_orden_nueva_si_se_propone(self):
        self.nucleo._orden_fallo(self.ORDEN, "causa_fallo")
        self.assertIsNone(self.nucleo._orden_ya_fallo("flatpak list"))

    async def test_tras_ejecutarla_y_fallar_se_apunta(self):
        self.brazo.salidas_root = [(1, "E: algo falló")]
        self.ia.guion = [herramienta("terminal", {"accion": "ejecutar", "orden": self.ORDEN, "como_root": "true"}),
                         "ok"]
        await self.cara.pedir("añade el repositorio de obsidian y lo instalas")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 10)
        reto = self.nucleo.pendiente.reto
        await self.cara.pedir(reto.codigo)
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m.get("id") == p["id"]
                                and m["clase"] in ("aviso", "hecho"), 10)
        for _ in range(100):
            if self.nucleo.ordenes_fallidas:
                break
            await asyncio.sleep(0.02)
        self.assertTrue(self.nucleo.ordenes_fallidas, "la que falló queda apuntada")


class DesinstalarPorSuNombre(unittest.TestCase):
    """VM 2912g: «desinstala obsidian» va directo y el brazo recibe el id de Flathub de lo instalado."""
    def test_ruta(self):
        for f in ("desinstala obsidian", "quita el programa obsidian", "desinstala obsidian del equipo"):
            self.assertEqual(rapido.buscar(f), ("hacer", "paquetes", "quitar", {"nombre": "obsidian"}), f)
        self.assertIsNone(rapido.buscar("desinstala las actualizaciones"))

    def test_id_de_lo_instalado(self):
        lista = lambda: "md.obsidian.Obsidian\tObsidian\norg.gimp.GIMP\tGNU Image Manipulation Program\n"
        self.assertEqual(catalogo.flatpak_instalado("Obsidian", correr=lista), "md.obsidian.Obsidian")
        self.assertEqual(catalogo.flatpak_instalado("firefox", correr=lista), "")


if __name__ == "__main__":
    unittest.main()
