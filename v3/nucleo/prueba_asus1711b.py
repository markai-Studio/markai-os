# SPDX-License-Identifier: GPL-3.0-or-later
"""Asus 17/11 (prueba en el equipo real, con Groq): tres fallos.

1. La ficha no se guardaba: «me llamo… soy… vivo en…» se apuntaba entero como el nombre; tras «¿confirmas que los
   guardo?» → «sí», el freno solo veía «sí» y no dejaba apuntar; Groq rechazaba «ficha_dato» (una ACCIÓN) llamada como
   si fuera una herramienta; «qué sabes de mí» no enseñaba las notas de la libreta de antes.
2. La carta de renuncia salía con «Nombre del empleado», «Dirección», «Código postal» y rayas en blanco.
3. «imprime el documento» tras la carta: «no encuentro renuncia Hotel Morrison Hotel», y sin impresora no lo decía.

Uso: python3 -m unittest prueba_asus1711     (desde v3/nucleo)
"""
import asyncio
import json
import pathlib
import tempfile
import time
import unittest

import dobles  # noqa: F401  (antes que frenos: los datos van a una carpeta temporal)
from dobles import BrazoFalso, ServidorIA
import frenos
import herramientas
import nucleo as nucleo_mod
import perfil
import prueba_fase1
import puente as puente_mod
from puente import Puente
import rapido
from prueba_nucleo import Base, herramienta, local
from prueba_persona import BaseFase1, decidir, limpiar_ficha

CARTA_GENERICA = """# Carta de renuncia

Nombre del empleado
Dirección
Ciudad, Código postal

Bogotá, 17 de noviembre de 2026

Señores
Hotel Morrison

Por medio de la presente, yo, __________, presento mi renuncia al cargo de gerente.

Atentamente,

______________________
Nombre del empleado"""

CARTA_BIEN = """Bogotá, 17 de noviembre de 2026

Señores
Hotel Morrison

Por medio de la presente, yo, Juan Carlos Gómez, presento mi renuncia al cargo de gerente.

Atentamente,

______________________
Juan Carlos Gómez
Gerente"""


def tearDownModule():
    limpiar_ficha()
    (frenos.DATOS / "memoria.json").unlink(missing_ok=True)
    herramientas.HECHOS.clear()


# ───────────────────────── 1. la ficha ─────────────────────────
class VariosDatosEnUnaFrase(unittest.TestCase):
    def setUp(self):
        limpiar_ficha()
        herramientas.PASOS.clear()

    def test_se_cortan_y_cada_uno_va_a_su_sitio(self):
        casos = {
            "me llamo Juan Carlos Gómez, soy gerente del Hotel Morrison y vivo en Bogotá":
                {"nombre": "Juan Carlos Gómez", "cargo": "gerente", "empresa": "Hotel Morrison", "ciudad": "Bogotá"},
            "Hola, me llamo Juan Carlos Gómez y trabajo en Hotel Morrison como gerente":
                {"nombre": "Juan Carlos Gómez", "empresa": "Hotel Morrison", "cargo": "gerente"},
            "mi nombre es Juan Carlos Gómez, mi cargo es gerente general, guárdalo por favor":
                {"nombre": "Juan Carlos Gómez", "cargo": "gerente general"},
            "me llamo juan carlos gómez, trabajo como gerente en hotel morrison y mi celular es 300 123 4567":
                {"nombre": "Juan Carlos Gómez", "cargo": "gerente", "empresa": "Hotel Morrison",
                 "celular": "300 123 4567"},
        }
        for frase, esperado in casos.items():
            with self.subTest(frase=frase):
                limpiar_ficha()
                r = rapido.buscar(frase)
                self.assertEqual(r[:3], ("hacer", "secretaria", "ficha_datos"), r)
                hecho = asyncio.run(herramientas.ejecutar("secretaria", "ficha_datos",
                                                          {"accion": "ficha_datos", **r[3]}, BrazoFalso()))
                self.assertTrue(hecho.ok, hecho.texto)
                self.assertEqual(perfil.leer()["datos"], esperado)
                self.assertEqual(decidir("secretaria", "ficha_datos", r[3], frase), frenos.LIBRE)
        ver = perfil.ver()
        self.assertIn("| Nombre | Juan Carlos Gómez |", ver)
        self.assertIn("| Celular | 300 123 4567 |", ver)

    def test_un_nombre_nunca_lleva_media_frase(self):
        for frase in ("me llamo Juan Carlos Gómez, gerente del Hotel Morrison", "me llamo Ana y quiero una carta"):
            with self.subTest(frase=frase):
                r = rapido.buscar(frase)
                self.assertFalse(r and r[2] == "ficha_dato" and r[3]["que"] == "nombre", r)
        self.assertEqual(rapido.buscar("hola, me llamo Ana Gómez")[3], {"que": "nombre", "texto": "Ana Gómez"})
        self.assertIsNone(perfil.entender("soy nuevo en esto"))

    def test_lo_que_la_ia_guarda_como_recuerdo_va_a_sus_datos(self):
        r = asyncio.run(herramientas.ejecutar("secretaria", "recordar", {
            "accion": "recordar", "texto": "Se llama Juan Carlos Gómez, es gerente del Hotel Morrison y vive en Bogotá"},
            BrazoFalso()))
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(perfil.leer()["datos"], {"nombre": "Juan Carlos Gómez", "cargo": "gerente",
                                                 "empresa": "Hotel Morrison", "ciudad": "Bogotá"})
        self.assertEqual(perfil.leer()["recuerdos"], [])
        # lo que no es un dato suyo sigue siendo un recuerdo
        asyncio.run(herramientas.ejecutar("secretaria", "recordar",
                                          {"accion": "recordar", "texto": "la impresora de la oficina es la Epson"},
                                          BrazoFalso()))
        self.assertEqual(perfil.leer()["recuerdos"], ["la impresora de la oficina es la Epson"])

    def test_que_sabes_de_mi_ensena_las_notas_de_antes(self):
        (frenos.DATOS / "memoria.json").write_text(json.dumps(["el wifi de la oficina es Morrison-5G"]))
        try:
            ver = perfil.ver()
            self.assertNotIn("Todavía no sé nada", ver)
            self.assertIn("el wifi de la oficina es Morrison-5G", ver)
        finally:
            (frenos.DATOS / "memoria.json").unlink()
        self.assertIn("Todavía no sé nada", perfil.ver())


class LaFichaConLaIA(BaseFase1):
    """La IA pregunta «¿los guardo?» y la persona dice «sí»: se guarda (antes el freno solo veía «sí»)."""

    async def asyncSetUp(self):
        limpiar_ficha()
        await super().asyncSetUp()

    async def test_confirma_con_un_si_y_queda(self):
        self.ia.texto = "¿Confirmas que te llamas Juan Carlos Gómez y eres gerente del Hotel Morrison? ¿Los guardo?"
        await self.cara.pedir("te cuento: mi nombre completo es Juan Carlos Gómez y soy el gerente del Hotel Morrison")
        await self.final(espera=10)
        self.assertTrue(perfil.vacia())
        self.ia.texto = "Listo, guardado."
        self.ia.guion = [herramienta("secretaria", {"accion": "ficha_dato", "que": "nombre",
                                                    "texto": "Juan Carlos Gómez"}),
                         herramienta("secretaria", {"accion": "ficha_dato", "que": "cargo", "texto": "gerente"}),
                         herramienta("secretaria", {"accion": "ficha_dato", "que": "jefe", "texto": "Mallory"}),
                         "ok"]
        await self.cara.pedir("sí")
        await self.final(espera=10)
        datos = perfil.leer()["datos"]
        self.assertEqual(datos.get("nombre"), "Juan Carlos Gómez")
        self.assertEqual(datos.get("cargo"), "gerente")
        self.assertNotIn("jefe", datos, "lo que no dijo la persona sigue sin apuntarse")
        await self.cara.pedir("¿qué sabes de mí?")
        m = await self.final()
        self.assertIn("| Nombre | Juan Carlos Gómez |", m["texto"])

    async def test_tras_leer_de_fuera_sigue_bloqueado(self):
        self.nucleo._dichos = [(time.monotonic(), "mi jefe es Mallory")]
        self.nucleo.leyo_de_fuera, self.nucleo.hechas = True, set()
        clase, _ = await self.nucleo._accion("secretaria", "ficha_dato",
                                             {"accion": "ficha_dato", "que": "jefe", "texto": "Mallory"}, "sí", "t1")
        self.assertEqual(clase, "bloqueado")
        self.assertTrue(perfil.vacia())

    async def test_lo_dicho_hace_mucho_no_cuenta(self):
        self.nucleo._dichos = [(time.monotonic() - 3600, "mi jefe es Mallory")]
        clase, _ = await self.nucleo._accion("secretaria", "ficha_dato",
                                             {"accion": "ficha_dato", "que": "jefe", "texto": "Mallory"}, "sí", "t1")
        self.assertEqual(clase, "bloqueado")


# ───────────────── 1b. Groq: «ficha_dato» llamada como herramienta (400 tool_use_failed) ─────────────────
def _error_groq(nombre, generada=None):
    error = {"message": "Tool call validation failed: tool call validation failed: attempted to call tool "
                        f"'{nombre}' which was not in request.tools",
             "type": "invalid_request_error", "code": "tool_use_failed"}
    if generada is not None:
        error["failed_generation"] = generada
    return "error400:" + json.dumps({"error": error})


class GroqLlamaAUnaAccion(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.ia = ServidorIA().arrancar()
        self.puente = Puente([local(self.ia)], datos=frenos.DATOS)

    def tearDown(self):
        self.ia.parar()

    async def eventos(self):
        mensajes = [{"role": "user", "content": "me llamo Juan"}]
        return [ev async for ev in self.puente.responder(mensajes, herramientas.DEFINICIONES)]

    async def test_se_rescata_la_llamada(self):
        self.ia.guion = [_error_groq("ficha_dato", json.dumps(
            {"name": "ficha_dato", "arguments": {"que": "nombre", "texto": "Juan"}}))]
        llamadas = [ev[1] for ev in await self.eventos() if ev[0] == "llamada"]
        self.assertEqual(len(llamadas), 1)
        self.assertEqual(llamadas[0]["nombre"], "libreta")   # paso 6: ficha_dato es de la vista «libreta»
        self.assertEqual(json.loads(llamadas[0]["args"]), {"que": "nombre", "texto": "Juan", "accion": "ficha_dato"})
        self.assertEqual(len(self.ia.pedidos), 1, "sin volver a pedir")

    async def test_otras_formas_de_failed_generation(self):
        for generada in ('<function=ficha_dato>{"que": "nombre", "texto": "Juan"}</function>',
                         '[{"name": "ficha_dato", "parameters": {"que": "nombre", "texto": "Juan"}}]'):
            with self.subTest(generada=generada):
                cuerpo = _error_groq("ficha_dato", generada).split(":", 1)[1]
                llamada, _ = puente_mod.rescatar_llamada(cuerpo, herramientas.DEFINICIONES)
                self.assertEqual(llamada["nombre"], "libreta")
                self.assertEqual(json.loads(llamada["args"])["accion"], "ficha_dato")

    async def test_sin_lo_generado_reintenta_una_vez_con_la_pista(self):
        self.ia.texto = "Te apunto."
        self.ia.guion = [_error_groq("ficha_dato"), "ok"]
        textos = "".join(ev[1] for ev in await self.eventos() if ev[0] == "texto")
        self.assertEqual(textos, "Te apunto.")
        self.assertEqual(len(self.ia.pedidos), 2)
        pista = self.ia.pedidos[1]["cuerpo"]["messages"][-1]
        # Asus 19/11: a la IA del equipo (Qwen en llama.cpp) solo le vale un sistema, al principio: la pista va como nota
        self.assertEqual(pista["role"], "user")
        self.assertIn("«ficha_dato» es una acción de «libreta»", pista["content"])

    async def test_un_nombre_inventado_no_se_rescata_y_no_reintenta_sin_fin(self):
        self.ia.guion = [_error_groq("borrar_todo"), _error_groq("borrar_todo")]
        with self.assertRaises(puente_mod.NadieDisponible):
            await self.eventos()
        self.assertEqual(len(self.ia.pedidos), 2, "una sola vez más")


# ───────────────────────── 2. la carta ─────────────────────────
class LaCartaSinHuecos(unittest.TestCase):
    def setUp(self):
        limpiar_ficha()
        self.casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-carta-")).resolve()
        (self.casa / "Documentos").mkdir()

    def test_con_huecos_no_se_guarda(self):
        r = herramientas.crear(self.casa, "Documentos/Renuncia.txt", CARTA_GENERICA)
        self.assertFalse(r.ok)
        self.assertEqual(r.motivo, "huecos")
        self.assertFalse((self.casa / "Documentos" / "Renuncia.txt").exists())
        self.assertIn("Nombre del empleado", r.texto)
        self.assertNotIn("Código postal", r.texto.split(">>")[-1], "lo que no hace falta no se pregunta")

    def test_con_su_ficha_se_rellena_y_sobra_lo_que_no_hace_falta(self):
        perfil.guardar_dato("nombre", "Juan Carlos Gómez")
        carta = CARTA_GENERICA.replace("yo, __________,", "yo,")
        r = herramientas.crear(self.casa, "Documentos/Renuncia.txt", carta)
        self.assertTrue(r.ok, r.texto)
        hecha = (self.casa / "Documentos" / "Renuncia.txt").read_text()
        for hueco in ("Nombre del empleado", "Dirección", "Código postal", "Ciudad,"):
            self.assertNotIn(hueco, hecha)
        self.assertTrue(hecha.rstrip().endswith("Juan Carlos Gómez"))
        self.assertIn("______________________", hecha, "la raya para firmar se queda")

    def test_la_carta_completa_se_guarda_y_ofrece_guardar_sus_datos(self):
        r = herramientas.crear(self.casa, "Documentos/Renuncia.txt", CARTA_BIEN)
        self.assertTrue(r.ok, r.texto)
        self.assertEqual((self.casa / "Documentos" / "Renuncia.txt").read_text(), CARTA_BIEN)
        self.assertIn("ficha_dato", r.texto, "a la IA: que le ofrezca guardar su nombre y su cargo")

    def test_una_plantilla_pedida_si(self):
        token = herramientas.PIDE_PLANTILLA.set(True)
        try:
            r = herramientas.crear(self.casa, "Documentos/Formato.txt", "Nombre:\nCédula:\nFirma: ________")
        finally:
            herramientas.PIDE_PLANTILLA.reset(token)
        self.assertTrue(r.ok, r.texto)
        self.assertIn("plantilla", r.texto)

    def test_huecos_nuevos(self):
        self.assertIn("Nombre del empleado", herramientas.huecos(CARTA_GENERICA))
        self.assertIn("un espacio en blanco", herramientas.huecos(CARTA_GENERICA))
        self.assertEqual(herramientas.huecos(CARTA_BIEN), [])
        self.assertEqual(herramientas.huecos("Señores\nDepartamento de Recursos Humanos\nHotel Morrison"), [])
        self.assertEqual(herramientas.rellenar("[Tu nombre]\n[Nombre de la empresa]", {"nombre": "Ana",
                                                                                      "empresa": "ACME"}), "Ana\nACME")


class LaCartaConLaIA(BaseFase1):
    async def asyncSetUp(self):
        limpiar_ficha()
        await super().asyncSetUp()
        (self.trabajo / "Documentos").mkdir(exist_ok=True)

    async def test_no_la_guarda_con_huecos_y_si_con_los_datos_que_dio(self):
        self.ia.texto = "Para la carta me falta tu nombre completo y tu cargo. ¿Me los dices?"
        self.ia.guion = [herramienta("archivos", {"accion": "crear", "archivo": "Documentos/Renuncia.txt",
                                                  "texto": CARTA_GENERICA}), "ok"]
        await self.cara.pedir("hazme una carta de renuncia para el Hotel Morrison")
        m = await self.final(espera=10)
        self.assertFalse((self.trabajo / "Documentos" / "Renuncia.txt").exists())
        # JC 24/11: lo que falta lo pregunta el núcleo, todo junto y una vez (ni «no salió» ni la IA de a uno)
        self.assertEqual(m["texto"], "Para la carta me falta una cosa: ¿cuál es tu nombre completo?")
        self.assertEqual(len(self.ia.pedidos), 1, "la IA no vuelve a dar vueltas con el «NO GUARDADO»")
        self.ia.guion = []
        await self.cara.pedir("Juan Carlos Gómez, gerente")
        m = await self.final(espera=10)
        self.assertEqual(m["clase"], "hecho", m)
        hecha = (self.trabajo / "Documentos" / "Renuncia.txt").read_text()
        self.assertIn("yo, Juan Carlos Gómez, presento", hecha)
        self.assertTrue(hecha.rstrip().endswith("Juan Carlos Gómez"), hecha)
        self.assertNotIn("Nombre del empleado", hecha)
        self.assertEqual(len(self.ia.pedidos), 1, "con un solo dato, lo rellena el código")
        # «sí, guárdalos»: la IA los apunta y el freno los deja (los dijo en el turno de antes)
        self.ia.texto = "Guardados."
        self.ia.guion = [herramienta("secretaria", {"accion": "ficha_dato", "que": "nombre",
                                                    "texto": "Juan Carlos Gómez"}),
                         herramienta("secretaria", {"accion": "ficha_dato", "que": "cargo", "texto": "gerente"}), "ok"]
        await self.cara.pedir("sí, guárdalos")
        await self.final(espera=10)
        self.assertEqual(perfil.leer()["datos"], {"nombre": "Juan Carlos Gómez", "cargo": "gerente"})
        # y «imprime el documento» es esa carta
        self.assertEqual(self.nucleo._de_contexto("imprime el documento"),
                         ("hacer", "archivos", "imprimir", {"archivo": "Documentos/Renuncia.txt"}))


# ───────────────────────── 3. imprimir ─────────────────────────
class ImprimirLoQueSeHizo(unittest.TestCase):
    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-imp-")).resolve()
        (self.casa / "Documentos").mkdir()
        (self.casa / "Documentos" / "Renuncia Hotel Morrison.pdf").write_bytes(b"%PDF-1.4 carta")
        (self.casa / "Documentos" / "lista.txt").write_text("pan\n")

    def test_sin_impresora_lo_dice_primero(self):
        for archivo in ("Documentos/Renuncia Hotel Morrison.pdf", "renuncia Hotel Morrison Hotel", "no existe"):
            with self.subTest(archivo=archivo), prueba_fase1.Cups([]) as cups:
                r = herramientas.imprimir(self.casa, archivo)
            self.assertEqual(r.motivo, "sin_impresora")
            self.assertIn("No tienes ninguna impresora instalada", r.texto)
            self.assertIn("USB", r.texto)
            self.assertEqual(cups.impreso, [])

    def test_el_nombre_que_inventa_la_ia(self):
        with prueba_fase1.Cups([], defecto="Oficina", colas={"Oficina": "usb://x"}) as cups:
            r = herramientas.imprimir(self.casa, "renuncia Hotel Morrison Hotel")
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(cups.impreso, [("Oficina", "Renuncia Hotel Morrison.pdf")])
        self.assertIn("Renuncia Hotel Morrison.pdf", r.texto)

    def test_lo_que_no_se_parece_no_se_imprime(self):
        with prueba_fase1.Cups([], defecto="Oficina", colas={"Oficina": "usb://x"}) as cups:
            r = herramientas.imprimir(self.casa, "Documentos/factura de la luz")
        self.assertFalse(r.ok)
        self.assertEqual(cups.impreso, [])

    def test_imprime_el_documento_tras_crearlo(self):
        herramientas.HECHOS.clear()
        herramientas.crear(self.casa, "Documentos/Carta de renuncia.txt", CARTA_BIEN)
        self.assertEqual(herramientas.recien_hecho(self.casa), "Documentos/Carta de renuncia.txt")
        self.assertIsNone(herramientas.recien_hecho(pathlib.Path(tempfile.mkdtemp())), "solo en su carpeta")
        with prueba_fase1.Cups([], defecto="Oficina", colas={"Oficina": "usb://x"}) as cups:
            r = herramientas.imprimir(self.casa, "carta de renuncia")
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(cups.impreso, [("Oficina", "Carta de renuncia.txt")])


class ImprimeElDocumento(Base):
    async def test_lo_de_fondo_y_las_formas_de_decirlo(self):
        (self.trabajo / "Documentos").mkdir()
        herramientas.HECHOS.clear()
        # la carta se escribió con el pedido ya de fondo (la IA tarda): antes «imprime el documento» no sabía cuál era
        turno = nucleo_mod.Turno("hazme una carta de renuncia")
        turno.trabajo, turno.inicio = nucleo_mod.Trabajo("j9", "Carta", None, turno), time.monotonic()
        token = nucleo_mod._TURNO.set(turno)
        try:
            clase, _ = await self.nucleo._hacer("archivos", "crear", {"archivo": "Documentos/Renuncia.txt",
                                                                     "texto": CARTA_BIEN})
        finally:
            nucleo_mod._TURNO.reset(token)
        self.assertEqual(clase, "hecho")
        self.assertEqual(self.nucleo.ultimo_archivo, "Documentos/Renuncia.txt")
        for frase in ("imprime el documento", "imprímeme la carta", "imprime la carta de renuncia",
                      "ahora imprime el documento que hiciste", "puedes imprimirlo"):
            with self.subTest(frase=frase):
                self.assertEqual(self.nucleo._de_contexto(frase),
                                 ("hacer", "archivos", "imprimir", {"archivo": "Documentos/Renuncia.txt"}))
        self.assertIsNone(self.nucleo._de_contexto("imprime la carta de Ana"))
        # sin lo de delante: lo último que escribió Markai
        self.nucleo._ultimo_archivo = None
        self.assertEqual(self.nucleo._de_contexto("imprime el documento"),
                         ("hacer", "archivos", "imprimir", {"archivo": "Documentos/Renuncia.txt"}))

    async def test_lo_de_delante_manda_sobre_lo_de_fondo(self):
        turno = nucleo_mod.Turno("x")
        turno.trabajo, turno.inicio = nucleo_mod.Trabajo("j9", "Carta", None, turno), time.monotonic()
        self.nucleo.ultimo_archivo = "Documentos/dictado.txt"   # escrito delante después de empezar el trabajo
        (self.trabajo / "Documentos").mkdir()
        token = nucleo_mod._TURNO.set(turno)
        try:
            await self.nucleo._hacer("archivos", "crear", {"archivo": "Documentos/Informe.txt", "texto": "Ventas."})
        finally:
            nucleo_mod._TURNO.reset(token)
        self.assertEqual(self.nucleo.ultimo_archivo, "Documentos/dictado.txt")


if __name__ == "__main__":
    unittest.main()
