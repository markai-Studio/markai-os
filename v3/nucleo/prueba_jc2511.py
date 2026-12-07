"""Arreglos aprobados por JC (24-25/11, tras probar la 2411 en el Asus), cada uno con su prueba:

1. NVIDIA, sin inventos. La IA de la nube ofreció un paquete que no existe; «sí» → «no_esta» y lo volvió a ofrecer.
   Ahora: antes de «¿lo instalo?» se mira si está en los programas del sistema; si no se puede, se dice una vez y por
   qué, y no se vuelve a ofrecer en la conversación. Su tarjeta (GF117M, Fermi) se dice claro: «Tu NVIDIA es de
   2012; ya no tiene controlador; funciona con el del sistema», y nada de NVIDIA se ofrece para ella.
2. Abrir una web sin confirmación: «abre Cloud» → claude.ai directo y se recuerda; solo si duda de verdad entre
   varias, las enseña para elegir.
3. Copiar sin confirmación (también tras «Markai»), salvo que reemplace algo que ya está en el destino. Lo de fuera
   de sus carpetas, lo oculto, lo de después de leer de fuera y la carpeta compartida con la red siguen igual.
4. El resumen al momento: «dame el resumen de hoy», «el brief», «qué tengo hoy», «dame un resumen» → ya (manana.py);
   programarlo solo con «cada mañana / todos los días / a las 8».
5. Lo largo avisa al empezar («Estoy copiando…; te aviso al acabar.») y, si acaba de fondo, su aviso dice de qué
   tarea es («✔ Copia a la USB terminada.»).
6. El celular: sin ninguno emparejado, la guía arranca ahí mismo (con el QR de KDE Connect en la barra), sin mandar a
   decir otra frase.

Uso: python3 -m unittest prueba_jc2511   (desde v3/nucleo)
"""
import asyncio
import datetime
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: los datos van a una carpeta temporal)
from dobles import BrazoFalso, ClientePrueba
import catalogo
import copias
import frases
import frenos
import herramientas
import manana
import rapido
import secretaria
import webs
from frenos import BLOQUEADO, CON_OK, CON_VOZ, LIBRE
from prueba_jc2411 import ConWebs
from prueba_nucleo import herramienta
from prueba_persona import BaseFase1
from prueba_respaldo import ConMemoria, rsync_falso

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "brazo"))
import reglas  # noqa: E402

GF117M = "NVIDIA GF117M [GeForce 610M/710M/810M/820M / GT 620M/625M/630M/720M]"
FRASE_NVIDIA = "Tu tarjeta NVIDIA es de 2012: ya no tiene controlador propio y funciona con el del sistema."


class _Salida:
    def __init__(self, stdout="", returncode=0):
        self.stdout, self.returncode = stdout, returncode


# ───────────────────────── 1. NVIDIA, sin inventos ─────────────────────────
class EnLosRepos(unittest.TestCase):
    def test_apt_cache_policy(self):
        def correr(salida, codigo=0):
            return lambda argv, **_: _Salida(salida, codigo)
        self.assertFalse(catalogo.en_repos("nvidia-driver-390", correr("")), "«Unable to locate package»: no está")
        self.assertFalse(catalogo.en_repos("nvidia-driver-390", correr(
            "nvidia-driver-390:\n  Installed: (none)\n  Candidate: (none)\n")), "sin versión que instalar")
        self.assertTrue(catalogo.en_repos("gimp", correr("gimp:\n  Installed: (none)\n  Candidate: 2.10.38-1\n")))
        self.assertIsNone(catalogo.en_repos("gimp", correr("", 100)), "si apt-cache falla, no se sabe")
        self.assertIsNone(catalogo.en_repos("org.gimp.GIMP", correr("")), "Flathub: no lo mira apt")
        with mock.patch.dict(os.environ, {"MARKAI_SIN_APT": "1"}):
            self.assertIsNone(catalogo.en_repos("gimp"))

    def test_la_orden_no_es_shell(self):
        vistas = []
        catalogo.en_repos("gimp", lambda argv, **_: vistas.append(argv) or _Salida(""))
        self.assertEqual(vistas, [["apt-cache", "policy", "--", "gimp"]])
        self.assertIsNone(catalogo.en_repos("-o=APT::x", lambda argv, **_: _Salida("")), "nunca una opción")


class NvidiaVieja(unittest.TestCase):
    def test_su_tarjeta_se_dice_claro(self):
        self.assertEqual(herramientas.anio_nvidia(GF117M), 2012)
        self.assertEqual(herramientas.anio_nvidia("NVIDIA GK107M [GeForce GT 750M]"), 2012)
        self.assertIsNone(herramientas.anio_nvidia("NVIDIA GA106 [GeForce RTX 3060]"))
        self.assertIsNone(herramientas.anio_nvidia("Intel HD Graphics 4000"))
        with mock.patch.object(herramientas, "_tarjetas", return_value=[("Intel HD Graphics 4000", "i915"),
                                                                         (GF117M, "nouveau")]):
            r = herramientas.estado("grafica")
        self.assertIn(FRASE_NVIDIA, r.texto)
        self.assertNotIn("instal", r.texto.lower(), "nada que instalar para ella")
        with mock.patch.object(herramientas, "_tarjetas", return_value=[("NVIDIA GA106 [GeForce RTX 3060]", "nouveau")]):
            self.assertIn("instala los controladores", herramientas.estado("grafica").texto, "una nueva, sí")

    def test_el_brazo_no_la_ofrece(self):
        dispositivos = reglas.lspci(
            "01:00.0 3D controller [0302]: NVIDIA Corporation GF117M [GeForce 610M/710M/810M/820M / GT 620M/625M/"
            "630M/720M] [10de:1140] (rev a1)\n\tKernel driver in use: nouveau\n")
        r = reglas.clasificar(["nvidia-driver-390", "firmware-realtek"], set(), {"nvidia-driver-390", "firmware-realtek"},
                              dispositivos, [], False)
        self.assertEqual(r["nvidia_vieja"], 2012)
        self.assertEqual(r["instalables"], ["firmware-realtek"])
        self.assertEqual(r["con_llave"], [])
        self.assertIn(FRASE_NVIDIA, reglas.resumen_controladores(r))
        self.assertNotIn("nvidia-driver", reglas.resumen_controladores(r))


class BrazoSinPaquete(BrazoFalso):
    """El brazo de root cuando el paquete no está (lo que contestó en el Asus: «no (no_esta)»)."""

    async def hacer(self, verbo, args, ficha=None):
        if verbo == "paquetes.instalar":
            self.llamadas.append((verbo, args, ficha))
            return {"ok": False, "motivo": "no_esta", "texto": f"No encuentro «{args['nombre']}» en los programas."}
        return await super().hacer(verbo, args, ficha)


class NvidiaEnElNucleo(BaseFase1):
    def contexto_ia(self):
        return str(self.ia.pedidos[-1]["cuerpo"]) if self.ia.pedidos else ""

    async def test_nvidia_vieja_ni_pregunta_ni_vuelve_a_ofrecer(self):
        self.ia.texto = "Vale."
        self.ia.guion = [herramienta("paquetes", {"accion": "instalar", "nombre": "nvidia-driver-390"}), "ok",
                         herramienta("paquetes", {"accion": "instalar", "nombre": "nvidia-driver-390"}), "ok"]
        with mock.patch.object(herramientas, "nvidia_vieja", return_value=2012):
            await self.cara.pedir("instala el controlador de mi tarjeta de video")
            await self.final(espera=10)
            self.assertEqual(self.cara.tarjetas("pregunta"), [], "nunca «¿lo instalo?»")
            self.assertEqual(self.brazo.hechas("paquetes.instalar"), [])
            self.assertIn("nvidia-driver-390", self.nucleo.no_instalables)
            self.assertIn(FRASE_NVIDIA, self.nucleo.no_instalables["nvidia-driver-390"])
            # la IA insiste en el turno siguiente: ni pregunta ni se repite a la persona; a la IA, que pare
            await self.cara.pedir("¿y no hay otro controlador?")
            await self.final(espera=10)
            self.assertEqual(self.cara.tarjetas("pregunta"), [])
            self.assertIn("NO lo ofrezcas", self.contexto_ia(), "va en el contexto de la IA")
            self.assertIn("es de 2012", self.contexto_ia())
            self.assertIn("No lo ofrezcas ni lo intentes otra vez", self.contexto_ia(), "lo que vio la IA al insistir")
        self.assertEqual(self.brazo.hechas("paquetes.instalar"), [])
        self.sin_crudos()

    async def test_lo_que_no_esta_en_los_repos_no_se_pregunta(self):
        self.ia.texto = "Vale."
        self.ia.guion = [herramienta("paquetes", {"accion": "instalar", "nombre": "programa-que-no-existe"}), "ok"]
        with mock.patch.object(catalogo, "en_repos", return_value=False), \
                mock.patch.object(catalogo, "resolver", return_value=None), \
                mock.patch("puente.hay_internet", return_value=True):
            await self.cara.pedir("pon programa-que-no-existe en el equipo")   # (lo decide la IA)
            await self.final(espera=10)
        self.assertEqual(self.cara.tarjetas("pregunta"), [])
        self.assertEqual(self.brazo.hechas("paquetes.instalar"), [])
        # JC 03/12 (antes 30/11: seguía por la terminal): no está en ningún lado → una respuesta, «¿de dónde se baja?»
        self.assertIn("programa-que-no-existe", self.nucleo.no_instalables)
        dicho = self.ia.pedidos[-1]["cuerpo"]["messages"][-1]["content"]
        self.assertIn("¿Me dices de dónde se baja?", dicho)
        self.assertNotIn("No te lo vuelvo a ofrecer", dicho)

    async def test_si_el_brazo_dice_no_esta_se_dice_una_vez(self):
        self.nucleo.brazo = self.brazo = BrazoSinPaquete()
        self.ia.texto = "Vale."
        self.ia.guion = [herramienta("paquetes", {"accion": "instalar", "nombre": "nvidia-driver-390"})]
        await self.cara.pedir("instala nvidia-driver-390")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 10)
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] not in ("pregunta", "progreso")
                                    and "no está en los programas" in m["texto"], 10)
        self.assertIn("No te lo vuelvo a ofrecer", m["texto"])
        self.assertIn("nvidia-driver-390", self.nucleo.no_instalables)
        # la IA lo vuelve a proponer: ya no hay «¿lo instalo?»
        self.cara.recibido.clear()
        self.ia.guion = [herramienta("paquetes", {"accion": "instalar", "nombre": "nvidia-driver-390"}), "ok"]
        await self.cara.pedir("entonces instálalo otra vez")
        await self.final(espera=10)
        self.assertEqual(self.cara.tarjetas("pregunta"), [])
        self.assertEqual(len(self.brazo.hechas("paquetes.instalar")), 1, "al brazo, una sola vez")

    async def test_nueva_conversacion_lo_olvida(self):
        self.nucleo.no_instalables["x"] = "no"
        await self.cara.mandar({"tipo": "toque", "accion": "nueva"})
        await asyncio.sleep(0.2)
        self.assertEqual(self.nucleo.no_instalables, {})


# ───────────────────────── 2. abrir una web, sin confirmación ─────────────────────────
class Webs(ConWebs, unittest.TestCase):
    def setUp(self):
        self._webs_aparte()

    def test_la_entiende_y_va_directa(self):
        self.assertEqual(rapido.buscar("abre Cloud"), ("web_parecida", "cloud", "https://claude.ai", "claude.ai"))
        self.assertEqual(webs.candidatas("chat gpt"), [("chatgpt.com", "https://chatgpt.com")])
        self.assertEqual(webs.candidatas("youtub"), [("youtube.com", "https://www.youtube.com")])
        self.assertEqual(webs.candidatas("calculadora"), [], "no se parece a ninguna")

    def test_duda_de_verdad_entre_varias(self):
        conocidas = {**webs.CONOCIDAS, "mercado": "https://www.mercado.com", "mercada": "https://www.mercada.com"}
        with mock.patch.object(webs, "CONOCIDAS", conocidas):
            varias = webs.candidatas("mercadu")
            self.assertEqual({h for h, _ in varias}, {"mercado.com", "mercada.com"})
            self.assertIsNone(webs.probable("mercadu"))
            self.assertEqual(rapido.buscar("abre mercadu")[0], "web_duda")

    def test_frenos_tras_leer_de_fuera(self):
        casa = pathlib.Path(tempfile.mkdtemp())
        url = {"url": "https://claude.ai"}
        self.assertEqual(frenos.decidir("abrir_web", url, "abre cloud", casa, False, True, False)[0], LIBRE)
        self.assertEqual(frenos.decidir("abrir_web", url, "abre cloud", casa, True, True, False)[0], LIBRE,
                         "«cloud» es claude.ai por la tabla fija del código")
        self.assertEqual(frenos.decidir("abrir_web", {"url": "https://claude.ai.trampa.com"}, "abre cloud", casa, True,
                                        True, False)[0], BLOQUEADO)
        self.assertEqual(frenos.decidir("abrir_web", {"url": "https://otra.com"}, "abre cloud", casa, True, True,
                                        False)[0], BLOQUEADO)


class WebsEnElNucleo(ConWebs, BaseFase1):
    async def asyncSetUp(self):
        self._webs_aparte()
        await super().asyncSetUp()

    async def test_abre_cloud_sin_preguntar_y_la_recuerda(self):
        await self.cara.pedir("abre Cloud")
        m = await self.final(espera=10)
        self.assertEqual(m["clase"], "hecho")
        self.assertEqual(self.cara.tarjetas("pregunta"), [], "abrir una web nunca lleva confirmación")
        self.assertEqual(self.brazo.hechas("web.abrir")[-1][1], {"url": "https://claude.ai"})
        self.assertEqual(webs.recordada("cloud"), "https://claude.ai")
        self.assertEqual(self.ia.pedidos, [])

    async def test_tras_markai_tampoco_pregunta(self):
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await oido.mandar({"tipo": "pedido", "texto": "abre Cloud", "origen": "palabra"})
            await self.final(espera=10)
        finally:
            await oido.__aexit__()
        self.assertEqual(self.cara.tarjetas("pregunta"), [])
        self.assertEqual(len(self.brazo.hechas("web.abrir")), 1)

    async def test_si_duda_da_opciones_y_recuerda_la_elegida(self):
        conocidas = {**webs.CONOCIDAS, "mercado": "https://www.mercado.com", "mercada": "https://www.mercada.com"}
        with mock.patch.object(webs, "CONOCIDAS", conocidas):
            await self.cara.pedir("abre mercadu")
            lista = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "lista")
            self.assertIn("¿Cuál abro?", lista["texto"])
            self.assertEqual(set(lista["detalle"]), {"mercado.com", "mercada.com"})
            self.assertEqual(self.brazo.hechas("web.abrir"), [], "nada abierto sin elegir")
            fila = lista["detalle"].index("mercada.com")
            await self.cara.mandar({"tipo": "toque", "accion": "abrir", "id": lista["id"], "fila": fila})
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho", 10)
        self.assertEqual(self.brazo.hechas("web.abrir")[-1][1], {"url": "https://www.mercada.com"})
        self.assertEqual(webs.recordada("mercadu"), "https://www.mercada.com")
        self.assertEqual(self.cara.tarjetas("pregunta"), [])


# ───────────────────────── 3. copiar, sin confirmación ─────────────────────────
class CopiarFrenos(ConMemoria):
    def decidir(self, args, tarea="copia eso", leyo=False, palabra=False):
        return frenos.decidir("copiar", args, tarea, self.casa, leyo, False, True, por_palabra=palabra)[0]

    def test_copiar_es_directo_tambien_tras_markai(self):
        a_usb = {"origen": "Documentos/carta.odt", "destino": str(self.usb)}
        self.assertEqual(self.decidir(a_usb), LIBRE)
        self.assertEqual(self.decidir(a_usb, palabra=True), LIBRE, "JC 25/11: a su USB, directo también tras «Markai»")
        self.assertEqual(self.decidir({"origen": "Imágenes", "destino": str(self.usb)}), LIBRE,
                         "una carpeta entera nunca pisa (va al lado, «Imágenes (2)»)")
        self.assertEqual(self.decidir({"origen": "Documentos/carta.odt", "destino": "Escritorio"}, palabra=True), LIBRE)

    def test_si_reemplaza_algo_pregunta(self):
        (self.usb / "carta.odt").write_text("la de antes")
        self.assertEqual(self.decidir({"origen": "Documentos/carta.odt", "destino": str(self.usb)}), CON_VOZ)
        (self.casa / "Escritorio" / "carta.odt").write_text("otra")
        nivel, motivo = frenos.decidir("copiar", {"origen": "Documentos/carta.odt", "destino": "Escritorio"},
                                       "copia la carta al escritorio", self.casa, False, False, True)
        self.assertEqual(nivel, CON_VOZ)
        self.assertIn("carta.odt", motivo)

    def test_lo_de_siempre_sigue_igual(self):
        self.assertEqual(self.decidir({"origen": "Documentos/carta.odt", "destino": "/etc"}), BLOQUEADO,
                         "fuera de sus carpetas")
        self.assertEqual(self.decidir({"origen": "Documentos/carta.odt", "destino": "/usr/share/applications"},
                                      palabra=True), BLOQUEADO)
        self.assertEqual(self.decidir({"origen": ".ssh/id_rsa", "destino": str(self.usb)}), BLOQUEADO, "lo oculto")
        self.assertEqual(self.decidir({"origen": "Documentos/carta.odt", "destino": ".config/autostart"}), BLOQUEADO)
        self.assertEqual(self.decidir({"origen": "Documentos/carta.odt", "destino": "Escritorio/x.desktop"}),
                         BLOQUEADO, "un lanzador")
        self.assertEqual(self.decidir({"origen": "Documentos/carta.odt", "destino": str(self.usb)}, leyo=True),
                         CON_VOZ, "tras leer de fuera, como antes")
        (self.casa / "Público").mkdir(exist_ok=True)
        self.assertEqual(self.decidir({"origen": "Documentos/carta.odt", "destino": "Público"}, palabra=True), CON_VOZ,
                         "la carpeta que se comparte con la red, tras «Markai», con su «sí»")
        self.assertEqual(self.decidir({"origen": "Documentos/carta.odt",
                                       "destino": "/run/user/1000/gvfs/smb-share:server=equipo,share=x"}),
                         BLOQUEADO, "a una carpeta de la red, no")
        self.assertEqual(self.decidir({"origen": "Documentos/carta.odt", "destino": "/media/otro/disco"}), BLOQUEADO,
                         "un disco que no es una memoria montada, no")


class CopiarEnElNucleo(BaseFase1, ConMemoria):
    async def asyncSetUp(self):
        ConMemoria.setUp(self)
        await super().asyncSetUp()
        self.nucleo.trabajo = self.casa
        herramientas.TRABAJO = self.casa

    def setUp(self):
        pass

    async def contestar_si(self):
        """El «sí» hablado (sin «Markai» delante: el oído abierto tras la pregunta)."""
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await oido.mandar({"tipo": "pedido", "texto": "sí", "origen": "voz"})
            return await self.final(espera=10)
        finally:
            await oido.__aexit__()

    async def test_copia_mis_documentos_a_la_usb_sin_preguntar(self):
        with mock.patch.object(copias, "_correr_rsync", rsync_falso):
            await self.cara.pedir("copia mis documentos a la memoria USB")
            m = await self.final(espera=10)
        self.assertEqual(m["clase"], "hecho", m)
        self.assertEqual(self.cara.tarjetas("pregunta"), [], "copiar no borra nada: sin «¿lo hago?»")
        self.assertTrue((self.usb / "Copias de Markai" / "ana" / "Documentos" / "carta.odt").exists())

    async def test_tras_markai_a_la_usb_un_si_hablado(self):
        """JC 25/11: «Markai, copia mis documentos a la memoria USB» va directo (su USB, en su mesa): sin «¿lo hago?»."""
        with mock.patch.object(copias, "_correr_rsync", rsync_falso):
            oido = await ClientePrueba(self.ruta, "oido").__aenter__()
            try:
                await oido.mandar({"tipo": "pedido", "texto": "copia mis documentos a la memoria USB", "origen": "palabra"})
                await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and "copia hecha" in m.get("texto", ""), 10)
            finally:
                await oido.__aexit__()
        self.assertEqual(len(self.cara.tarjetas("pregunta")), 0, "sin confirmación")
        self.assertTrue((self.usb / "Copias de Markai" / "ana" / "Documentos" / "carta.odt").exists())

    async def test_pasa_mis_fotos_a_la_memoria_sin_preguntar(self):
        await self.cara.pedir("pasa mis fotos a la memoria")
        m = await self.final(espera=10)
        self.assertEqual(m["clase"], "hecho", m)
        self.assertEqual(self.cara.tarjetas("pregunta"), [])
        self.assertTrue((self.usb / "Imágenes" / "playa.jpg").exists())

    async def test_tras_markai_pasa_mis_fotos_pregunta_una_vez(self):
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await oido.mandar({"tipo": "pedido", "texto": "pasa mis fotos a la memoria", "origen": "palabra"})
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and "Copiada" in m.get("texto", ""), 10)
        finally:
            await oido.__aexit__()
        self.assertEqual(len(self.cara.tarjetas("pregunta")), 0, "JC 25/11: a su USB, directo")
        self.assertTrue((self.usb / "Imágenes" / "playa.jpg").exists())

    async def test_si_reemplaza_pregunta_con_el_nombre(self):
        (self.usb / "carta.odt").write_text("la de antes")
        self.ia.guion = [herramienta("archivos", {"accion": "copiar", "origen": "Documentos/carta.odt",
                                                  "destino": str(self.usb)})]
        await self.cara.pedir("copia la carta a la memoria")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 10)
        self.assertIn("carta.odt", p["texto"] + " ".join(p.get("detalle") or []))
        self.assertEqual((self.usb / "carta.odt").read_text(), "la de antes", "sin el «sí», nada se pisa")


# ───────────────────────── 4. el resumen al momento ─────────────────────────
class ResumenFrases(unittest.TestCase):
    def test_al_momento(self):
        for frase in ("dame el resumen de hoy", "dame el brief de hoy", "qué tengo hoy", "dame un resumen",
                      "Markai, dame un resumen", "hazme un resumen", "resumen de hoy", "dame el resumen del día",
                      "¿qué tengo para hoy?", "dame mi briefing"):
            with self.subTest(frase=frase):
                self.assertEqual(rapido.buscar(frase), ("hacer", "sistema", "resumen", {"hora": "ya"}))

    def test_programarlo_solo_si_lo_dice(self):
        for frase, hora in (("dame un resumen cada mañana", "08:00"), ("dame un resumen a las 7", "07:00"),
                            ("dame un resumen todos los días a las 6", "06:00"),
                            ("activa el resumen de la mañana", "08:00"), ("dame un resumen diario", "08:00")):
            with self.subTest(frase=frase):
                self.assertEqual(rapido.buscar(frase)[3]["hora"], hora)
        self.assertEqual(rapido.buscar("quita el resumen de la mañana")[3], {"hora": "no"})
        self.assertIsNone(rapido.buscar("hazme un resumen de este documento"), "eso es de la IA")
        self.assertEqual(rapido.buscar("qué tengo mañana")[1:3], ("secretaria", "agenda"))

    def test_frenos(self):
        casa = pathlib.Path(tempfile.mkdtemp())
        self.assertEqual(frenos.decidir("resumen_diario", {"hora": "ya"}, "dame el resumen", casa, False, False, True,
                                        por_palabra=True)[0], LIBRE, "darlo no cambia nada")
        self.assertEqual(frenos.decidir("resumen_diario", {"hora": "08:00"}, "dame un resumen cada mañana", casa,
                                        False, False, True, por_palabra=True)[0], CON_VOZ, "programarlo tras «Markai»")


class ResumenEnElNucleo(BaseFase1):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.libreta = secretaria.Libreta()
        self.libreta.lista_agregar("mercado", ["pan", "leche"])

    async def test_dame_el_brief_de_hoy(self):
        with mock.patch.object(manana, "problemas_del_equipo", return_value=[]), \
                mock.patch.object(manana, "clima_si_lo_pidio", return_value=""):
            await self.cara.pedir("dame el brief de hoy")
            m = await self.final(espera=10)
        self.assertEqual(m["clase"], "respuesta")
        self.assertTrue(m["texto"].startswith(("Buenos días", "Buenas tardes", "Buenas noches")), m["texto"])
        self.assertIn("pan", m["texto"])
        self.assertEqual(self.ia.pedidos, [], "sin IA")
        self.assertEqual(self.brazo.hechas("sistema.resumen"), [], "no programa nada")
        self.assertEqual(self.cara.tarjetas("pregunta"), [])

    async def test_tras_leer_algo_un_resumen_a_secas_es_de_eso(self):
        # el turno anterior leyó un documento (de fuera): así lo apunta _recordar
        self.nucleo.historial = [{"role": "user", "content": "lee el informe"}, {"role": "assistant", "content": "…"}]
        self.nucleo.marcas = [(True, False)]
        self.ia.texto = "Resumen del documento."
        await self.cara.pedir("hazme un resumen")
        await self.final(espera=10)
        self.assertTrue(self.ia.pedidos, "a la IA, con lo que leyó")
        await self.cara.pedir("dame el resumen de hoy")
        m = await self.final(espera=10)
        self.assertTrue(m["texto"].startswith(("Buenos días", "Buenas tardes", "Buenas noches")))


class ResumenCorreo(unittest.IsolatedAsyncioTestCase):
    async def test_con_el_correo_y_sin_el(self):
        import correo
        with mock.patch.object(correo, "direccion", return_value="ana@x.example"), \
                mock.patch.object(correo, "clave_vale", return_value=True), \
                mock.patch.object(correo, "leer", return_value=(2, [{"de": "Pedro"}, {"de": "Luz"}])):
            async def llave(_):
                return "clave"
            linea = await manana.correo_del_resumen(llave)
        self.assertEqual(linea, "Tienes 2 correos sin leer, de Pedro, Luz.")
        self.assertEqual(await manana.correo_del_resumen(None), "", "sin correo conectado, nada")


# ───────────────────────── 5. lo largo, por detrás ─────────────────────────
def rsync_lento(orden, al_paso=None):
    time.sleep(1.5)
    return rsync_falso(orden, al_paso)


class LargoDeFondo(BaseFase1, ConMemoria):
    async def asyncSetUp(self):
        ConMemoria.setUp(self)
        await super().asyncSetUp()
        self.nucleo.trabajo = self.casa
        herramientas.TRABAJO = self.casa
        self.voz = await ClientePrueba(self.ruta, "voz").__aenter__()

    async def asyncTearDown(self):
        await self.voz.__aexit__()
        await super().asyncTearDown()

    def setUp(self):
        pass

    async def test_avisa_al_empezar_y_al_acabar_dice_que_tarea(self):
        self.ia.texto = "Un chiste corto."
        with mock.patch.object(copias, "_correr_rsync", rsync_lento):
            await self.cara.pedir("haz una copia de mis cosas en la memoria USB")
            empieza = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "progreso"
                                              and "te aviso al acabar" in m["texto"], 5)
            self.assertEqual(empieza["texto"], "Estoy copiando tus cosas a la memoria; te aviso al acabar.")
            await self.voz.esperar(lambda m: m["tipo"] == "decir" and "te aviso al acabar" in m["texto"], 5)
            # mientras copia, otra cosa: la copia pasa a fondo y no hace esperar
            await self.cara.mandar({"tipo": "pedido", "texto": "cuéntame un chiste", "origen": "texto"})
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == "Un chiste corto.", 10)
            fin = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho"
                                          and "Copia a la USB" in m["texto"], 10)
        self.assertTrue(fin["texto"].startswith("✔ Copia a la USB terminada."), fin["texto"])
        self.assertIn("copia hecha en tu memoria KINGSTON", fin["texto"])
        dichos = [m["texto"] for m in self.voz.recibido if m["tipo"] == "decir"]
        self.assertFalse([d for d in dichos if "✔" in d], "la marca se ve, no se lee")
        self.assertTrue([d for d in dichos if d.startswith("Copia a la USB terminada")], dichos)

    async def test_delante_no_lleva_marca(self):
        with mock.patch.object(copias, "_correr_rsync", rsync_falso):
            await self.cara.pedir("haz una copia de mis cosas en la memoria USB")
            m = await self.final(espera=10)
        self.assertEqual(m["clase"], "hecho")
        self.assertFalse(m["texto"].startswith("✔"), "si esperó delante, ya sabe de qué es")


# ───────────────────────── 6. el celular, sin mandar a decir otra frase ─────────────────────────
def _formato_qr(m):
    """La información de formato del QR (las dos copias) → (nivel y máscara) si es válida y coinciden, o None."""
    def bch(d):
        v = d << 10
        for i in range(14, 9, -1):
            if v >> i & 1:
                v ^= 0b10100110111 << (i - 10)
        return ((d << 10) | v) ^ 0b101010000010010
    validos = {bch(d): d for d in range(32)}
    n = len(m)
    a = [m[8][c] for c in (0, 1, 2, 3, 4, 5, 7, 8)] + [m[r][8] for r in (7, 5, 4, 3, 2, 1, 0)]
    b = [m[r][8] for r in range(n - 1, n - 8, -1)] + [m[8][c] for c in range(n - 8, n)]
    va, vb = int("".join(a), 2), int("".join(b), 2)
    return validos.get(va) if va == vb else None


class QrDeLaApp(unittest.TestCase):
    def test_forma_y_formato(self):
        import celular
        m = celular.QR_KDECONNECT
        self.assertEqual(len(m), 37, "versión 5")
        self.assertTrue(all(len(f) == 37 and set(f) <= {"0", "1"} for f in m))
        buscador = ["1111111", "1000001", "1011101", "1011101", "1011101", "1000001", "1111111"]
        self.assertEqual([f[:7] for f in m[:7]], buscador, "arriba a la izquierda")
        self.assertEqual([f[-7:] for f in m[:7]], buscador, "arriba a la derecha")
        self.assertEqual([f[:7] for f in m[-7:]], buscador, "abajo a la izquierda")
        self.assertEqual(m[6][8:-8], "10" * 10 + "1", "la línea de tiempos")
        d = _formato_qr(m)
        self.assertIsNotNone(d, "formato válido e igual en sus dos copias (no está girado ni traspuesto)")
        self.assertEqual(d >> 3, 0, "corrección M")
        self.assertEqual(celular.URL_APP, "https://play.google.com/store/apps/details?id=org.kde.kdeconnect_tp")


class CelularEnElNucleo(BaseFase1):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        import celular
        self.cel = celular
        celular.VISTOS.clear()
        (self.trabajo / "Imágenes").mkdir(exist_ok=True)
        (self.trabajo / "Imágenes" / "playa.jpg").write_text("jpg")
        self.lista, self.ordenes = "", []
        for p in (mock.patch.object(celular, "CORRER", self.correr), mock.patch.object(celular, "ESPERA_RED", 0),
                  mock.patch.object(celular, "ufw_activo", lambda: False),
                  mock.patch.object(type(self.nucleo), "GUIA_CELULAR_PASO", 0.05)):
            p.start()
            self.addCleanup(p.stop)

    def correr(self, argv, espera=15):
        self.ordenes.append(argv)
        if argv[:2] == ["kdeconnect-cli", "-l"]:
            return 0, self.lista
        return 0, ""

    async def test_manda_la_foto_sin_celular_la_guia_hace_todo(self):
        await self.cara.pedir("pasa la foto de la playa al celular")
        m = await self.final(espera=10)
        self.assertTrue(m.get("qr"), "el QR de KDE Connect en la barra")
        self.assertEqual(m["qr"], list(self.cel.QR_KDECONNECT))
        self.assertIn("KDE Connect", m["texto"])
        self.assertNotIn("«empareja mi celular»", m["texto"], "sin mandar a decir otra frase")
        self.assertNotIn("dime", m["texto"].lower())
        # el celular aparece en la red: le ofrece emparejarlo (con el botón, como siempre)
        self.lista = "- Galaxy A54: _77aa88bb99cc (reachable)\n"
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 10)
        self.assertEqual(p["texto"], "¿Emparejo el celular «Galaxy A54» con este equipo?")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho"
                                and "acepta en tu celular" in m["texto"], 10)
        self.assertIn(["kdeconnect-cli", "--pair", "-d", "_77aa88bb99cc"], self.ordenes)
        # acepta en el celular: la foto se manda sola
        self.lista = "- Galaxy A54: _77aa88bb99cc (paired and reachable)\n"
        fin = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and "mandé «playa.jpg»" in m.get("texto", ""),
                                      10)
        self.assertEqual(fin["clase"], "hecho")
        self.assertIn(["kdeconnect-cli", "-d", "_77aa88bb99cc", "--share",
                       str((self.trabajo / "Imágenes" / "playa.jpg").resolve())],
                      [o[:4] + [str(pathlib.Path(o[4]).resolve())] if len(o) == 5 else o for o in self.ordenes])
        self.assertEqual(self.ia.pedidos, [], "sin IA")
        self.assertIsNone(self.nucleo.guia_celular, "la guía terminó")
        self.sin_crudos()

    async def test_bateria_con_uno_a_la_vista_ofrece_emparejar_ya(self):
        self.lista = "- Galaxy A54: _77aa88bb99cc (reachable)\n"
        await self.cara.pedir("¿qué batería tiene mi celular?")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 10)
        self.assertEqual(p["texto"], "¿Emparejo el celular «Galaxy A54» con este equipo?")
        self.assertNotIn("dime", " ".join(self.cara.textos()).lower())

    async def test_nueva_conversacion_para_la_guia(self):
        await self.cara.pedir("empareja mi celular")
        await self.final(espera=10)
        self.assertIsNotNone(self.nucleo.guia_celular)
        await self.cara.mandar({"tipo": "toque", "accion": "nueva"})
        await asyncio.sleep(0.2)
        self.assertIsNone(self.nucleo.guia_celular)


if __name__ == "__main__":
    unittest.main()
