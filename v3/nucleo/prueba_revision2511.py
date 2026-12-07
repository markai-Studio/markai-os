"""Revisión 25/11 (dos revisiones, comprobadas en el código), cada arreglo con su prueba:

1. Copiar tras «Markai»: la ruta se resuelve de verdad (Público por xdg-user-dir, «/home/…/Público/x.pdf»,
   «Documentos/../Público», las carpetas compartidas con Samba) y copiar a una memoria USB también pregunta (un «sí»
   hablado vale, nunca el botón). Dentro de sus carpetas, directo.
2. El juego de herramientas del equipo (enrutador.kit): está en prueba_fatiga (SeguirConElJuego).
3. La guía del celular: busca 10 minutos, guarda lo pedido y lo hace al emparejar, sus avisos dicen de qué tarea son y
   el «¿lo emparejo?» no pisa otra conversación. celular.py ya no manda a decir «empareja mi celular».
4. Textos: la NVIDIA vieja, tal cual lo aprobó JC; «no está en los programas» sin el nombre técnico del paquete.
5. Telegram y VS Code (ids de Flathub en minúsculas): ni «no está» ni «no lo vuelvo a ofrecer».
6. El resumen: «… con el clima» lo trae esta vez; «dame el resumen» tras leer algo de fuera es el del día.

Uso: python3 -m unittest prueba_revision2511   (desde v3/nucleo)
"""
import asyncio
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: los datos van a una carpeta temporal)
from dobles import BrazoFalso
import catalogo
import celular
import frenos
import herramientas
import manana
import nucleo as nucleo_mod
import rapido
from frenos import BLOQUEADO, CON_OK, CON_VOZ, LIBRE
from prueba_jc2511 import CelularEnElNucleo
from prueba_nucleo import herramienta
from prueba_persona import BaseFase1
from prueba_respaldo import ConMemoria

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "brazo"))
import reglas  # noqa: E402


# ───────────────────────── 1. copiar tras «Markai» ─────────────────────────
class CopiarFuera(ConMemoria):
    def setUp(self):
        super().setUp()
        (self.casa / "Público").mkdir(exist_ok=True)
        self.usershares = pathlib.Path(tempfile.mkdtemp(prefix="markai-us-"))
        self.smb = pathlib.Path(tempfile.mkdtemp()) / "smb.conf"
        for p in (mock.patch.object(frenos, "USERSHARES", self.usershares),
                  mock.patch.object(frenos, "SMB_CONF", self.smb)):
            p.start()
            self.addCleanup(p.stop)

    def decidir(self, destino, palabra=True, origen="Documentos/carta.odt", leyo=False):
        _, sale, cambia, _, _ = herramientas.TABLA[("archivos", "copiar")]
        return frenos.decidir("copiar", {"origen": origen, "destino": destino}, "copia la carta", self.casa, leyo,
                              sale, cambia, por_palabra=palabra)[0]

    def test_publico_por_cualquier_camino(self):
        for destino in ("Público", f"{self.casa}/Público/x.odt", "Documentos/../Público",
                        "Documentos/../Público/carta.odt", "./Público/"):
            with self.subTest(destino=destino):
                self.assertEqual(self.decidir(destino), CON_VOZ)
                self.assertEqual(self.decidir(destino, palabra=False), LIBRE, "sin «Markai», directo (JC 24/11)")

    def test_publico_de_verdad_con_otro_nombre(self):
        (self.casa / "Compartido").mkdir()
        (self.casa / ".config").mkdir(exist_ok=True)
        (self.casa / ".config" / "user-dirs.dirs").write_text('XDG_PUBLICSHARE_DIR="$HOME/Compartido"\n')
        self.assertEqual(self.decidir("Compartido"), CON_VOZ, "la PUBLICSHARE de xdg-user-dir")
        self.assertEqual(self.decidir("Compartido/sub"), CON_VOZ)

    def test_un_enlace_a_publico(self):
        (self.casa / "Escritorio" / "atajo").symlink_to(self.casa / "Público")
        self.assertEqual(self.decidir("Escritorio/atajo"), CON_VOZ, "la ruta de verdad, no la dicha")

    def test_carpetas_compartidas_ahora(self):
        (self.casa / "Música").mkdir(exist_ok=True)
        (self.usershares / "musica").write_text(f"#VERSION 2\npath={self.casa}/Música\ncomment=Markai\n"
                                                "usershare_acl=S-1-1-0:R\nguest_ok=y\n")
        self.smb.write_text(f"[global]\n   workgroup = WORKGROUP\n[homes]\n   path = /home/%U\n"
                            f"[Trabajo]\n   path = {self.casa}/Documentos/Facturas\n")
        self.assertEqual(self.decidir("Música"), CON_VOZ, "compartida con «compartir» (usershares)")
        self.assertEqual(self.decidir("Documentos/Facturas"), CON_VOZ, "compartida en el smb.conf")
        self.assertEqual(self.decidir("Documentos"), LIBRE, "la de encima no se comparte")
        self.assertEqual(self.decidir("Escritorio"), LIBRE)
        self.assertEqual(set(frenos.compartidas()), {self.casa / "Música", self.casa / "Documentos" / "Facturas"},
                         "las de «%U» (la casa de cada uno) no cuentan")

    def test_a_la_usb_directo(self):
        # JC 25/11 («entre menos zancadillas»): su memoria USB es suya y está en su mesa: directo también tras «Markai».
        # Lo que sale a la red (Público, compartidas) sí pregunta (test de arriba).
        self.assertEqual(self.decidir(str(self.usb)), LIBRE)
        self.assertEqual(self.decidir(str(self.usb / "carpeta")), LIBRE)
        self.assertEqual(self.decidir(str(self.usb), palabra=False), LIBRE)

    def test_dentro_de_sus_carpetas_directo(self):
        for destino in ("Escritorio", "Documentos/Facturas", f"{self.casa}/Escritorio",
                        "Documentos/../Escritorio"):
            with self.subTest(destino=destino):
                self.assertEqual(self.decidir(destino), LIBRE)

    def test_lo_de_siempre_sigue(self):
        self.assertEqual(self.decidir("/etc"), BLOQUEADO)
        self.assertEqual(self.decidir("Documentos/../../otro"), BLOQUEADO)
        self.assertEqual(self.decidir(".config/autostart"), BLOQUEADO)


# ───────────────────────── 3. la guía del celular ─────────────────────────
class GuiaCelular(CelularEnElNucleo):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        for p in (mock.patch.object(type(self.nucleo), "GUIA_CELULAR_CALMA", 0.6),):
            p.start()
            self.addCleanup(p.stop)

    async def test_busca_diez_minutos(self):
        self.assertGreaterEqual(nucleo_mod.Nucleo.GUIA_CELULAR_TOPE, 600)

    async def test_el_aviso_dice_de_que_tarea_es(self):
        with mock.patch.object(type(self.nucleo), "GUIA_CELULAR_TOPE", 0.4):
            await self.cara.pedir("pasa la foto de la playa al celular")
            await self.final(espera=10)
            m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "aviso"
                                        and "sigo sin ver tu celular" in m["texto"], 10)
        self.assertTrue(m["texto"].startswith("Lo de pasar «playa.jpg» a tu celular:"), m["texto"])
        self.assertIsNotNone(self.nucleo.celular_pedido, "queda apuntado")

    async def test_lo_pedido_se_hace_al_emparejar_aunque_la_guia_acabara(self):
        with mock.patch.object(type(self.nucleo), "GUIA_CELULAR_TOPE", 0.3):
            await self.cara.pedir("pasa la foto de la playa al celular")
            await self.final(espera=10)
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and "sigo sin ver" in m.get("texto", ""), 10)
        self.assertIsNone(self.nucleo.guia_celular, "la guía acabó")
        # más tarde, el celular aparece y la persona lo empareja
        self.lista = "- Galaxy A54: _77aa88bb99cc (reachable)\n"
        await asyncio.sleep(0.7)   # pasada la calma
        await self.cara.pedir("empareja mi celular")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 10)
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and "acepta en tu celular" in m.get("texto", ""), 10)
        self.lista = "- Galaxy A54: _77aa88bb99cc (paired and reachable)\n"
        fin = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and "mandé «playa.jpg»" in m.get("texto", ""),
                                      10)
        self.assertEqual(fin["clase"], "hecho")
        self.assertIsNone(self.nucleo.celular_pedido, "hecho: ya no queda nada apuntado")

    async def test_el_emparejo_no_pisa_otra_conversacion(self):
        self.ia.texto = "Uno corto."
        await self.cara.pedir("pasa la foto de la playa al celular")
        await self.final(espera=10)
        await asyncio.sleep(0.7)
        await self.cara.pedir("cuéntame un chiste")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == "Uno corto.", 10)
        self.lista = "- Galaxy A54: _77aa88bb99cc (reachable)\n"
        await asyncio.sleep(0.3)
        self.assertEqual(self.cara.tarjetas("pregunta"), [], "acaba de hablar: espera")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 10)
        self.assertIn("Galaxy A54", p["texto"])

    async def test_con_otra_pregunta_abierta_espera(self):
        await self.cara.pedir("pasa la foto de la playa al celular")
        await self.final(espera=10)
        await asyncio.sleep(0.7)
        await self.cara.pedir("instala GIMP")
        otra = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 10)
        self.lista = "- Galaxy A54: _77aa88bb99cc (reachable)\n"
        await asyncio.sleep(1.2)
        self.assertEqual(self.nucleo.pendiente.id, otra["id"], "la otra pregunta sigue siendo la de delante")
        self.assertEqual(len(self.cara.tarjetas("pregunta")), 1)


class CelularSinDimeOtraVez(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        celular.VISTOS.clear()
        celular.REDES_VISTAS.clear()
        self.lista = ""

    def correr(self, argv, espera=15):
        return (0, self.lista) if argv[:2] == ["kdeconnect-cli", "-l"] else (0, "")

    async def test_celular_que_ya_no_aparece(self):
        with mock.patch.object(celular, "ESPERA_RED", 0), mock.patch.object(celular, "ufw_activo", lambda: False):
            r = await celular.celular({"que": "emparejar", "id": "_77aa88bb99cc", "nombre": "Galaxy"}, BrazoFalso(),
                                      self.correr)
        self.assertNotIn("dime", r.texto.lower())
        self.assertIn("guia_celular", r.datos, "la guía arranca ahí mismo")
        self.lista = "- Galaxy A54: _77aa88bb99cc (reachable)\n"
        with mock.patch.object(celular, "ESPERA_RED", 0), mock.patch.object(celular, "ufw_activo", lambda: False):
            r = await celular.celular({"que": "emparejar", "id": "_otro_id_99", "nombre": "Otro"}, BrazoFalso(),
                                      self.correr)
        self.assertNotIn("dime", r.texto.lower())
        self.assertEqual(r.datos["confirmar"]["args"]["id"], "_77aa88bb99cc", "si ve uno, «¿lo emparejo?»")

    async def test_red_que_ya_no_esta(self):
        with mock.patch.object(celular, "ESPERA_RED", 0), mock.patch.object(celular, "ufw_activo", lambda: False):
            r = await celular.celular({"que": "abrir_red", "nombre": "Casa"}, BrazoFalso(), self.correr)
        self.assertNotIn("dime", r.texto.lower())
        self.assertIn("guia_celular", r.datos)

    def test_ninguna_frase_manda_a_decir_otra(self):
        codigo = (pathlib.Path(__file__).parent / "celular.py").read_text()
        self.assertNotIn("Dime otra vez", codigo)


# ───────────────────────── 4. textos ─────────────────────────
class Textos(unittest.TestCase):
    def test_nvidia_tal_cual(self):
        self.assertEqual(herramientas.frase_nvidia_vieja(2012),
                         "Tu tarjeta NVIDIA es de 2012: ya no tiene controlador propio y funciona con el del sistema. "
                         "No hay nada que instalar.")
        r = {"instalables": [], "con_llave": [], "arranque_seguro": False, "nvidia_vieja": 2012, "nvidia": True,
             "sin_controlador": [], "firmware_que_falta": []}
        texto = reglas.resumen_controladores(r)
        self.assertIn("Tu tarjeta NVIDIA es de 2012: ya no tiene controlador propio y funciona con el del sistema. "
                      "No hay nada que instalar.", texto)

    def test_paquete_no_esta_sin_nombre_tecnico(self):
        self.assertEqual(nucleo_mod._paquete_no_esta("nvidia-driver-390")[:40], "El controlador de NVIDIA no está en los ")
        self.assertTrue(nucleo_mod._paquete_no_esta("libfoo3-dev").startswith("Ese programa no está"))
        self.assertTrue(nucleo_mod._paquete_no_esta("gimp").startswith("«GIMP» no está"))
        self.assertTrue(nucleo_mod._paquete_no_esta("org.telegram.desktop").startswith("«Telegram» no está"))
        for p in ("nvidia-driver-390", "libfoo3-dev", "org.inventada.App"):
            self.assertNotIn(p, nucleo_mod._paquete_no_esta(p))


class NoEstaEnElNucleo(BaseFase1):
    async def test_el_aviso_no_ensena_el_paquete(self):
        self.ia.texto = "Vale."
        self.ia.guion = [herramienta("paquetes", {"accion": "instalar", "nombre": "programa-que-no-existe"}), "ok"]
        with mock.patch.object(catalogo, "en_repos", return_value=False), \
                mock.patch.object(catalogo, "resolver", return_value=None), \
                mock.patch.object(nucleo_mod.puente_mod, "hay_internet", return_value=True):
            await self.cara.pedir("pon programa-que-no-existe en el equipo")   # (lo decide la IA)
            await self.final(espera=10)
        # JC 30/11: sigue por la terminal; lo que ve la persona tampoco lleva el nombre técnico
        dicho = self.ia.pedidos[-1]["cuerpo"]["messages"][-1]["content"]
        self.assertTrue(dicho.startswith("No encuentro ese programa en la tienda"), dicho)


# ───────────────────────── 5. Telegram y VS Code ─────────────────────────
class TelegramDePuntaAPunta(BaseFase1):
    def test_ids_de_flathub_en_minusculas(self):
        for p in ("org.telegram.desktop", "com.visualstudio.code"):
            self.assertTrue(catalogo.es_flathub(p), p)
            self.assertIsNone(catalogo.en_repos(p, correr=lambda *a, **k: 1 / 0), "ni se mira en apt")
            self.assertTrue(reglas.es_flatpak(p), "y el brazo lo instala por Flathub")
        self.assertFalse(catalogo.es_flathub("org.inventada.app"))
        self.assertFalse(catalogo.es_flathub("vlc"))

    async def test_instala_telegram(self):
        await self.cara.pedir("instala Telegram")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 10)
        self.assertNotIn("org.telegram.desktop", p["texto"] + " ".join(p.get("detalle") or []))
        self.assertEqual(self.nucleo.no_instalables, {}, "nada de «no lo vuelvo a ofrecer»")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await self.final(espera=10)
        hechas = [x for x in self.brazo.llamadas if x[0] == "paquetes.instalar"]
        self.assertEqual(len(hechas), 1, self.brazo.llamadas)
        args = hechas[0][1]
        # lo que el núcleo manda al brazo de root, y cómo lo lee el brazo: Flathub, con su id de verdad
        raiz = nucleo_mod.brazo_mod.BrazoDBus._args_root(None, "paquetes.instalar", args)
        limpio = reglas.leer_args("paquete.instalar", json.dumps(raiz))
        self.assertEqual(limpio, {"nombre": "org.telegram.desktop"})
        self.assertTrue(reglas.es_flatpak(limpio["nombre"]))
        self.assertEqual(self.ia.pedidos, [], "sin IA")


# ───────────────────────── 6. el resumen ─────────────────────────
class Resumen(BaseFase1):
    async def test_con_el_clima_esta_vez(self):
        self.assertEqual(rapido.buscar("dame un resumen con el clima"),
                         ("hacer", "sistema", "resumen", {"hora": "ya", "que": "con el clima"}))
        vistos = []

        def clima(ajustes_=None, hay_red=None, consultar=None):
            vistos.append(dict(ajustes_ or {}))
            return "En Cali, 27 grados y soleado." if (ajustes_ or {}).get("clima") else ""
        with mock.patch.object(manana, "problemas_del_equipo", return_value=[]), \
                mock.patch.object(manana, "clima_si_lo_pidio", clima), \
                mock.patch.object(manana, "ajustes", return_value={"clima": False, "lugar": "Cali"}):
            await self.cara.pedir("dame un resumen con el clima")
            m = await self.final(espera=10)
            self.assertIn("27 grados", m["texto"])
            self.assertEqual(vistos[-1]["lugar"], "Cali")
            await self.cara.pedir("dame un resumen")
            m = await self.final(espera=10)
            self.assertNotIn("27 grados", m["texto"], "sin pedirlo, como el de la mañana (aquí, sin clima)")

    async def test_con_el_clima_de_otra_ciudad(self):
        with mock.patch.object(manana, "problemas_del_equipo", return_value=[]), \
                mock.patch.object(manana, "ajustes", return_value={}):
            vistos = []
            with mock.patch.object(manana, "clima_si_lo_pidio",
                                   lambda a=None, *x, **k: vistos.append(a) or "Soleado."):
                texto, _ = await manana.al_momento(None, que="y el clima de Medellín")
        self.assertIn("Soleado.", texto)
        self.assertEqual(vistos[0]["lugar"], "medellín")

    async def test_dame_el_resumen_tras_leer_algo_de_fuera(self):
        self.nucleo.historial = [{"role": "user", "content": "lee el informe"}, {"role": "assistant", "content": "…"}]
        self.nucleo.marcas = [(True, False)]
        with mock.patch.object(manana, "problemas_del_equipo", return_value=[]), \
                mock.patch.object(manana, "clima_si_lo_pidio", return_value=""):
            await self.cara.pedir("dame el resumen")
            m = await self.final(espera=10)
        self.assertTrue(m["texto"].startswith(("Buenos días", "Buenas tardes", "Buenas noches")), m["texto"])
        self.assertEqual(self.ia.pedidos, [], "sin IA")


if __name__ == "__main__":
    unittest.main()
