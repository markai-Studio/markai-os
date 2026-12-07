# SPDX-License-Identifier: GPL-3.0-or-later
"""Asus 24/11 (JC, con Groq gpt-oss-120b): cuatro fallos con las frases reales.

1. Faltaban datos para la cuenta de cobro: en los pasos salía «no salió, me faltan datos» y no preguntaba nada; luego
   preguntaba de a uno («¿el NIT?», «¿a nombre de quién?») y se enredaba. Ahora lo pregunta el código, TODO junto y una
   vez, guarda el borrador y con la respuesta lo termina (sin volver a preguntar lo ya respondido). Quien firma (la
   persona, su ficha) y la fecha (hoy) no se preguntan.
2. «Realiza una carta de renuncia dirigida a Morrison Hotel, firmada por mí» puso a JC como destinatario. Quien firma
   es la persona; a quien va es Morrison Hotel («Señores / Morrison Hotel»), sin inventar nombres ni cargos.
3. «Busca una plantilla de cotización y realiza una cotización de un software que se llama Mía, que cuesta 1.000
   euros» → «busca aquí y dime». El pedido se hace entero: sin buscar (la plantilla está), en euros («Son: mil euros»)
   y preguntando solo lo que falta.
4. «Abre Cloud» (Claude): una vez lo abrió y otra dijo «no puedo». Ahora se abre directo y se recuerda (JC, segunda
   vez: sin «¿Abro claude.ai?»; ver prueba_jc2511). Tras leer algo de fuera, solo lo que ella nombró.

Uso: python3 -m unittest prueba_jc2411   (desde v3/nucleo)
"""
import os
import pathlib
import tempfile
import unittest
from decimal import Decimal
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: los datos van a una carpeta temporal)
import frenos
import herramientas
import nucleo as nucleo_mod
import perfil
import plantillas
import rapido
import webs
from prueba_nucleo import herramienta
from prueba_persona import BaseFase1, limpiar_ficha
from prueba_plantillas import textos_odt

FICHA_JC = {"nombre": "Juan Carlos Ortega", "cedula": "1.020.304.050", "ciudad": "Bogotá"}

# Lo que escribió la IA para la carta de renuncia: sus datos arriba (como remitente) y luego quien recibe
CARTA_MORRISON = """Juan Carlos Ortega
Cargo: jefe
Morrison Hotel
Bogotá, 24 de noviembre de 2026

Señores
Morrison Hotel
Ciudad

Asunto: Renuncia voluntaria

Estimados señores:

Por medio de la presente presento mi renuncia irrevocable a mi cargo.

Atentamente,

Juan Carlos Ortega"""

# La otra forma de cruzarlo: él mismo como «Señor … jefe … Morrison Hotel»
CARTA_CRUZADA = """Señor
Juan Carlos Ortega
Jefe
Morrison Hotel

Asunto: Renuncia

Por medio de la presente presento mi renuncia irrevocable.

Atentamente,"""

PEDIDO_CARTA = "Realiza una carta de renuncia dirigida a Morrison Hotel, firmada por mí"
PEDIDO_COTIZACION = ("Markai, busca una plantilla de cotización y por favor realiza una cotización de un software que "
                     "se llama Mía, que cuesta 1.000 euros")


def _guardar_ficha(datos):
    for k, v in datos.items():
        perfil.guardar_dato(k, v)


class ConWebs:
    """Cada prueba con su propio recuerdo de webs (nada del de la persona ni de otra prueba)."""

    def _webs_aparte(self):
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-webs-"))
        env = mock.patch.dict(os.environ, {"MARKAI_WEBS": str(d / "webs.json")})
        env.start()
        self.addCleanup(env.stop)


# ───────────────────────── 1. lo que falta, todo junto ─────────────────────────
class PreguntasJuntas(unittest.TestCase):
    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-2411-")).resolve()
        (self.casa / "Documentos").mkdir()

    def test_cuenta_de_cobro_todo_en_una_pregunta(self):
        with mock.patch("perfil.leer", return_value={"datos": {}}):
            f = herramientas.lo_que_falta(self.casa, "Documentos/Cuenta de cobro.odt",
                                          "Cuenta de cobro\nConcepto: asesoría\nValor: $2.000.000")
        texto = herramientas.pregunta_faltan(f["doc"], f["preguntas"])
        self.assertEqual(texto, "Para la cuenta de cobro me faltan dos cosas: ¿a nombre de quién va? y ¿quién la "
                                "firma (tu nombre o el de tu negocio)?")

    def test_quien_firma_y_la_fecha_no_se_preguntan(self):
        with mock.patch("perfil.leer", return_value={"datos": FICHA_JC}):
            f = herramientas.lo_que_falta(self.casa, "Documentos/Cuenta de cobro.odt",
                                          "Cuenta de cobro\nConcepto: asesoría\nValor: $2.000.000")
        self.assertEqual(f["preguntas"], ["¿a nombre de quién va?"], "firma ella (su ficha); la fecha es hoy")

    def test_tres_cosas_con_el_nit(self):
        self.assertEqual(herramientas.pregunta_faltan("la cuenta de cobro", [
            "¿a nombre de quién va?", "¿lleva NIT (y cuál)?", "¿quién la firma?"]),
            "Para la cuenta de cobro me faltan tres cosas: ¿a nombre de quién va?, ¿lleva NIT (y cuál)? y ¿quién la "
            "firma?")

    def test_la_respuesta_la_completa_el_codigo(self):
        with mock.patch("perfil.leer", return_value={"datos": {}}):
            f = herramientas.lo_que_falta(self.casa, "Documentos/Cuenta de cobro.odt",
                                          "Cuenta de cobro\nConcepto: asesoría\nValor: $2.000.000")
            nuevo = herramientas.completar(f["texto"], f["plantilla"], "a nombre de Constructora Andina, NIT "
                                           "900.123.456-7, la firma Juan Carlos Ortega", f["faltan"])
            self.assertIsNone(herramientas.lo_que_falta(self.casa, f["archivo"], nuevo))
        d = plantillas.datos_cobro(nuevo, "cuenta_cobro")
        self.assertEqual(d["cliente"], {"nombre": "Constructora Andina", "nit": "900.123.456-7"})
        self.assertEqual(d["emisor"]["nombre"], "Juan Carlos Ortega")

    def test_una_carta_con_un_solo_dato(self):
        with mock.patch("perfil.leer", return_value={"datos": {}}):
            f = herramientas.lo_que_falta(self.casa, "Documentos/Renuncia.odt", "Señores\nHotel Morrison\n\nRenuncio "
                                          "al cargo desde el [fecha de retiro].\n\nAtentamente,\n\nAna Pérez")
        self.assertEqual(f["preguntas"], ["¿cuál es la fecha de retiro?"])
        nuevo = herramientas.completar(f["texto"], f["plantilla"], "es el 30 de noviembre", f["faltan"])
        self.assertIn("desde el 30 de noviembre.", nuevo)
        self.assertEqual(herramientas.huecos(nuevo), [])

    def test_un_dato_que_no_lleva_se_quita(self):
        texto = "Señores\nACME\n\nNIT:\n\nRenuncio.\n\nAtentamente,\n\nAna"
        nuevo = herramientas.completar(texto, "carta_formal", "no lleva", ["NIT"])
        self.assertNotIn("NIT", nuevo)


class PreguntasJuntasEnElNucleo(BaseFase1):
    async def asyncSetUp(self):
        limpiar_ficha()
        await super().asyncSetUp()
        (self.trabajo / "Documentos").mkdir(exist_ok=True)

    async def asyncTearDown(self):
        await super().asyncTearDown()
        limpiar_ficha()

    def _pasos(self):
        return [m["texto"] for m in self.cara.recibido if m.get("tipo") == "paso"]

    async def test_cuenta_de_cobro_pregunta_todo_y_la_termina(self):
        self.ia.guion = [herramienta("archivos", {"accion": "crear", "archivo": "Documentos/Cuenta de cobro.odt",
                                                  "texto": "Cuenta de cobro\nConcepto: asesoría en software\n"
                                                           "Valor: $2.000.000"}), "ok"]
        await self.cara.pedir("hazme una cuenta de cobro por la asesoría en software, dos millones")
        m = await self.final(espera=10)
        self.assertEqual(m["texto"], "Para la cuenta de cobro me faltan dos cosas: ¿a nombre de quién va? y ¿quién la "
                                     "firma (tu nombre o el de tu negocio)?")
        self.assertFalse(any("No salió" in p for p in self._pasos()), self._pasos())
        self.assertEqual(self.cara.tarjetas("pregunta"), [], "ni «¿lo hago?» antes de tener los datos")
        self.assertEqual(len(self.ia.pedidos), 1, "la IA no pregunta de a uno")
        self.assertFalse((self.trabajo / "Documentos" / "Cuenta de cobro.odt").exists())
        # una frase con todas las respuestas → hecha, sin la IA y sin volver a preguntar
        await self.cara.pedir("a nombre de Constructora Andina, NIT 900.123.456-7, la firma Juan Carlos Ortega")
        m = await self.final(espera=10)
        self.assertEqual(m["clase"], "hecho", m)
        ruta = self.trabajo / "Documentos" / "Cuenta de cobro.odt"
        todo = "\n".join(textos_odt(ruta.read_bytes()))
        for dato in ("CONSTRUCTORA ANDINA", "NIT 900.123.456-7", "JUAN CARLOS ORTEGA", "DOS MILLONES DE PESOS M/CTE"):
            self.assertIn(dato, todo)
        self.assertEqual(len(self.ia.pedidos), 1)
        self.assertIsNone(self.nucleo.borrador)
        self.sin_crudos()

    async def test_si_el_codigo_no_entiende_la_respuesta_la_ia_la_rellena_sin_preguntar(self):
        _guardar_ficha(FICHA_JC)
        self.ia.guion = [herramienta("archivos", {"accion": "crear", "archivo": "Documentos/Cuenta de cobro.odt",
                                                  "texto": "Cuenta de cobro\nConcepto: asesoría\nValor: $500.000"}),
                         "ok"]
        await self.cara.pedir("hazme una cuenta de cobro por la asesoría, 500 mil")
        m = await self.final(espera=10)
        self.assertEqual(m["texto"], "Para la cuenta de cobro me falta una cosa: ¿a nombre de quién va?")
        self.ia.texto = "Listo, tu cuenta de cobro está en Documentos."
        self.ia.guion = [herramienta("archivos", {"accion": "crear", "archivo": "Documentos/Cuenta de cobro.odt",
                                                  "texto": "Cuenta de cobro\nCliente: Panadería La Espiga\n"
                                                           "Concepto: asesoría\nValor: $500.000"}), "ok"]
        await self.cara.pedir("Panadería La Espiga")
        await self.final(espera=10)
        self.assertTrue((self.trabajo / "Documentos" / "Cuenta de cobro.odt").exists())
        pista = self.ia.pedidos[1]["cuerpo"]["messages"][-1]["content"]
        self.assertIn("Es su respuesta a lo que faltaba", pista)
        self.assertIn("No vuelvas a preguntar", pista)
        self.assertIn("Cuenta de cobro", pista, "el borrador va con su respuesta")

    async def test_si_sigue_faltando_una_vez_solo_eso_y_luego_con_espacios(self):
        _guardar_ficha(FICHA_JC)
        sin_cliente = herramienta("archivos", {"accion": "crear", "archivo": "Documentos/Cuenta de cobro.odt",
                                               "texto": "Cuenta de cobro\nConcepto: asesoría\nValor: $500.000"})
        self.ia.guion = [sin_cliente, "ok"]
        await self.cara.pedir("hazme una cuenta de cobro por la asesoría, 500 mil")
        await self.final(espera=10)
        self.ia.guion = [sin_cliente, "ok"]
        await self.cara.pedir("no sé, la verdad")
        m = await self.final(espera=10)
        self.assertEqual(m["texto"], "Para la cuenta de cobro solo me falta una cosa: ¿a nombre de quién va?")
        self.ia.guion = [sin_cliente, "ok"]
        await self.cara.pedir("todavía no lo tengo claro")
        await self.final(espera=10)
        self.assertTrue((self.trabajo / "Documentos" / "Cuenta de cobro.odt").exists(),
                        "a la tercera no se pregunta más: queda con espacios para llenar")

    async def test_no_cancela_el_borrador(self):
        self.ia.guion = [herramienta("archivos", {"accion": "crear", "archivo": "Documentos/Cuenta de cobro.odt",
                                                  "texto": "Cuenta de cobro\nValor: $500.000"}), "ok"]
        await self.cara.pedir("hazme una cuenta de cobro de 500 mil")
        await self.final(espera=10)
        self.assertIsNotNone(self.nucleo.borrador)
        await self.cara.pedir("no, déjalo")
        m = await self.final(espera=10)
        self.assertEqual(m["texto"], "Vale, no lo hago.")
        self.assertIsNone(self.nucleo.borrador)

    async def test_un_documento_que_ya_existe_pregunta_los_datos_antes_que_el_si(self):
        # Asus 24/11 13:58: «¿lo hago?» → «sí» → «no (huecos)»: los datos van primero
        (self.trabajo / "Documentos" / "Cuenta de cobro.odt").write_bytes(b"vieja")
        self.ia.guion = [herramienta("archivos", {"accion": "crear", "archivo": "Documentos/Cuenta de cobro.odt",
                                                  "texto": "Cuenta de cobro\nValor: $500.000"}), "ok"]
        await self.cara.pedir("hazme otra vez la cuenta de cobro de 500 mil")
        m = await self.final(espera=10)
        self.assertIn("me faltan", m["texto"])
        self.assertEqual(self.cara.tarjetas("pregunta"), [])


# ───────────────────────── 2. quién firma y a quién va ─────────────────────────
class QuienFirmaYAQuienVa(unittest.TestCase):
    def _lineas(self, texto, destino):
        bloques = plantillas.carta(texto, True, FICHA_JC, destino=destino)
        return ["".join(t[0] for t in b.trozos) for b in bloques]

    def test_a_quien_va_de_la_frase(self):
        self.assertEqual(plantillas.destino_pedido(PEDIDO_CARTA), "Morrison Hotel")
        self.assertEqual(plantillas.destino_pedido("hazme una carta de renuncia para el Hotel Morrison"),
                         "Hotel Morrison")
        self.assertEqual(plantillas.destino_pedido("carta dirigida a mi jefe"), "", "eso no es un nombre")

    def test_sus_datos_arriba_no_son_el_destinatario(self):
        lineas = self._lineas(CARTA_MORRISON, plantillas.destino_pedido(PEDIDO_CARTA))
        despedida = lineas.index("Atentamente,")
        self.assertEqual(lineas[1:3], ["Señores", "Morrison Hotel"])
        self.assertNotIn("Juan Carlos Ortega", lineas[:despedida], "él firma, no recibe")
        self.assertNotIn("Cargo: jefe", lineas)
        self.assertEqual(lineas[despedida + 1], "Juan Carlos Ortega")

    def test_el_mismo_como_senor_se_cambia_por_la_empresa(self):
        lineas = self._lineas(CARTA_CRUZADA, "Morrison Hotel")
        despedida = lineas.index("Atentamente,")
        self.assertEqual(lineas[1:3], ["Señores", "Morrison Hotel"])
        self.assertNotIn("Jefe", lineas, "ningún cargo inventado")
        self.assertEqual(lineas[despedida + 1:], ["Juan Carlos Ortega", "C.C. 1.020.304.050"])

    def test_una_carta_bien_hecha_no_cambia(self):
        texto = "Señora\nAna María Gómez\nGerente de Talento Humano\nACME S.A.S.\n\nRespetada señora:\n\nRenuncio.\n\n" \
                "Atentamente,\n\nJuan Carlos Ortega"
        lineas = self._lineas(texto, "ACME")
        self.assertEqual(lineas[1:5], ["Señora", "Ana María Gómez", "Gerente de Talento Humano", "ACME S.A.S."])


class LaCartaDeRenunciaEnElNucleo(BaseFase1):
    async def asyncSetUp(self):
        limpiar_ficha()
        await super().asyncSetUp()
        (self.trabajo / "Documentos").mkdir(exist_ok=True)
        _guardar_ficha(FICHA_JC)

    async def asyncTearDown(self):
        await super().asyncTearDown()
        limpiar_ficha()

    async def test_la_frase_real(self):
        self.ia.texto = "Listo, tu carta de renuncia está en Documentos."
        self.ia.guion = [herramienta("archivos", {"accion": "crear", "archivo": "Documentos/Carta de renuncia.odt",
                                                  "texto": CARTA_MORRISON}), "ok"]
        await self.cara.pedir(PEDIDO_CARTA)
        await self.final(espera=10)
        lineas = textos_odt((self.trabajo / "Documentos" / "Carta de renuncia.odt").read_bytes())
        lineas = [l for l in lineas if l.strip()]
        despedida = lineas.index("Atentamente,")
        self.assertEqual(lineas[1:3], ["Señores", "Morrison Hotel"], lineas)
        self.assertNotIn("Juan Carlos Ortega", lineas[:despedida])
        self.assertEqual(lineas[despedida + 1], "Juan Carlos Ortega")
        sistema = self.ia.pedidos[0]["cuerpo"]["messages"][0]["content"]
        self.assertIn("quien firma es la persona", sistema)


# ───────────────────────── 3. la cotización en euros, de una ─────────────────────────
class CotizacionEnEuros(unittest.TestCase):
    def test_euros_y_dolares(self):
        self.assertEqual(plantillas.pesos("cuesta 1.000 euros"), Decimal(1000))
        self.assertEqual(plantillas.moneda("- Software Mía: 1.000 euros"), "EUR")
        self.assertEqual(plantillas.moneda("- Soporte: USD 500"), "USD")
        self.assertEqual(plantillas.moneda("- Logo: $500.000"), "COP")
        self.assertEqual(plantillas.pesos_en_letras(1000, "EUR"), "mil euros")
        self.assertEqual(plantillas.pesos_en_letras(1, "EUR"), "un euro")
        self.assertEqual(plantillas.pesos_en_letras(2_000_000, "EUR"), "dos millones de euros")
        self.assertEqual(plantillas.pesos_en_letras(500, "USD"), "quinientos dólares")
        self.assertEqual(plantillas.en_pesos(1000, "EUR"), "€1.000")
        self.assertEqual(plantillas.pesos_en_letras(2_000_000), "dos millones de pesos m/cte", "lo de siempre igual")

    def test_la_cotizacion_sale_en_euros(self):
        bloques = plantillas.cotizacion("Cotización\nCliente: Hotel Morrison\n- Software Mía: 1.000 euros",
                                        datos=FICHA_JC)
        todo = []
        for b in bloques:
            if isinstance(b, plantillas.Tabla):
                for fila in b.filas:
                    for celda in fila:
                        contenido = celda[0]
                        for x in (contenido if isinstance(contenido, list) else [contenido]):
                            if isinstance(x, plantillas.P):
                                todo.append("".join(t[0] for t in x.trozos))
                            elif isinstance(x, tuple):
                                todo.append(x[0])
            else:
                todo.append("".join(t[0] for t in b.trozos))
        texto = "\n".join(todo)
        self.assertIn("€1.000", texto)
        self.assertIn("Son: mil euros.", texto)
        self.assertNotIn("pesos", texto)

    def test_no_es_una_plantilla_en_blanco(self):
        self.assertFalse(herramientas.pide_en_blanco(PEDIDO_COTIZACION), "pide la cotización hecha")
        self.assertTrue(herramientas.pide_en_blanco("hazme una plantilla de cuenta de cobro"))
        self.assertTrue(herramientas.pide_en_blanco("descárgame una plantilla de cuenta de cobro"))
        self.assertTrue(herramientas.pide_en_blanco("haz una cotización en blanco para llenar a mano"))

    def test_a_la_ia_le_llega_que_no_busque(self):
        pista = nucleo_mod.pista_documento(PEDIDO_COTIZACION)
        self.assertIn("no la busques", pista)
        self.assertIn("moneda", pista)
        self.assertEqual(nucleo_mod.pista_documento("busca una plantilla de cotización en internet"), "")


class CotizacionEnElNucleo(BaseFase1):
    async def asyncSetUp(self):
        limpiar_ficha()
        await super().asyncSetUp()
        (self.trabajo / "Documentos").mkdir(exist_ok=True)
        _guardar_ficha(FICHA_JC)

    async def asyncTearDown(self):
        await super().asyncTearDown()
        limpiar_ficha()

    async def test_la_frase_real(self):
        self.ia.guion = [herramienta("archivos", {"accion": "crear", "archivo": "Documentos/Cotización Mía.odt",
                                                  "texto": "Cotización\nConcepto: Software Mía\n"
                                                           "- Software Mía: 1.000 euros"}), "ok"]
        await self.cara.pedir(PEDIDO_COTIZACION)
        m = await self.final(espera=10)
        self.assertEqual(m["texto"], "Para la cotización me falta una cosa: ¿a nombre de quién va?")
        mensaje = self.ia.pedidos[0]["cuerpo"]["messages"][-1]["content"]
        self.assertIn("no la busques", mensaje)
        await self.cara.pedir("para el Hotel Morrison")
        m = await self.final(espera=10)
        self.assertEqual(m["clase"], "hecho", m)
        todo = "\n".join(textos_odt((self.trabajo / "Documentos" / "Cotización Mía.odt").read_bytes()))
        for dato in ("Hotel Morrison", "€1.000", "Son: mil euros.", "Juan Carlos Ortega"):
            self.assertIn(dato, todo)
        self.assertNotIn("________", todo, "no es una plantilla en blanco")


# ───────────────────────── 4. «abre Cloud» ─────────────────────────
class AbreCloud(ConWebs, unittest.TestCase):
    def setUp(self):
        self._webs_aparte()

    def test_propone_la_mas_probable(self):
        # JC 24/11 (segunda vez): si la entiende, se abre directo; ya no «¿Abro claude.ai?» (prueba_jc2511)
        self.assertEqual(rapido.buscar("abre Cloud"), ("web_parecida", "cloud", "https://claude.ai", "claude.ai"))
        self.assertEqual(rapido.buscar("Markai, abre la página de Cloud"),
                         ("web_parecida", "cloud", "https://claude.ai", "claude.ai"))
        self.assertEqual(rapido.buscar("abre claude"), ("hacer", "web", "abrir", {"url": "https://claude.ai"}))
        self.assertEqual(rapido.buscar("abre youtbe"), ("hacer", "web", "abrir", {"url": "https://www.youtube.com"}))
        self.assertEqual(rapido.buscar("abre la calculadora")[1:3], ("apps", "abrir"))

    def test_lo_recordado_va_directo(self):
        self.assertTrue(webs.recordar("cloud", "https://claude.ai/new?x=1"))
        self.assertEqual(webs.recordada("Cloud"), "https://claude.ai", "solo el dominio, sin lo de detrás")
        self.assertEqual(rapido.buscar("abre Cloud"), ("hacer", "web", "abrir", {"url": "https://claude.ai"}))

    def test_solo_https_y_dominios(self):
        for url in ("http://claude.ai", "javascript:alert(1)", "https://user:x@claude.ai", "https://localhost",
                    "https://claude.ai:8080", "file:///etc/passwd", ""):
            self.assertFalse(webs.recordar("cloud", url), url)
        self.assertEqual(webs.leer(), {})
        self.assertFalse(webs.recordar("una frase larga de verdad que no es un nombre", "https://claude.ai"))

    def test_frenos_tras_leer_de_fuera(self):
        url = {"url": "https://claude.ai"}
        nivel, _ = frenos.decidir("abrir_web", url, "abre cloud", pathlib.Path(tempfile.mkdtemp()), True, True, False)
        # JC 25/11: «cloud» → claude.ai está en la tabla fija de parecidos (código, no algo leído): cuenta como nombrada
        self.assertEqual(nivel, frenos.LIBRE, "«cloud» nombra claude.ai por la tabla de parecidos")
        nivel, _ = frenos.decidir("abrir_web", url, "abre la pagina", pathlib.Path(tempfile.mkdtemp()), True, True,
                                  False)
        self.assertEqual(nivel, frenos.BLOQUEADO, "sin nombrarla, no")
        webs.recordar("cloud", "https://claude.ai")
        nivel, _ = frenos.decidir("abrir_web", url, "abre cloud", pathlib.Path(tempfile.mkdtemp()), True, True, False)
        self.assertEqual(nivel, frenos.LIBRE, "con el nombre que ella ya confirmó, sí")
        nivel, _ = frenos.decidir("abrir_web", {"url": "https://otra.com"}, "abre cloud",
                                  pathlib.Path(tempfile.mkdtemp()), True, True, False)
        self.assertEqual(nivel, frenos.BLOQUEADO, "otra web que no nombró: no")


class AbreCloudEnElNucleo(ConWebs, BaseFase1):
    async def asyncSetUp(self):
        self._webs_aparte()
        await super().asyncSetUp()

    async def test_abre_directo_y_recuerda(self):
        # JC 24/11 (segunda vez): sin «¿Abro claude.ai?»; se abre y se recuerda (más en prueba_jc2511)
        await self.cara.pedir("abre Cloud")
        await self.final(espera=10)
        self.assertEqual(self.brazo.hechas("web.abrir")[-1][1], {"url": "https://claude.ai"})
        self.assertEqual(webs.recordada("cloud"), "https://claude.ai")
        self.assertEqual(self.ia.pedidos, [], "sin gastar IA")
        self.assertEqual(self.cara.tarjetas("pregunta"), [], "no pregunta")

    async def test_lo_que_abrio_la_ia_con_un_nombre_se_recuerda(self):
        self.ia.texto = "Abierta."
        self.ia.guion = [herramienta("web", {"accion": "abrir", "url": "https://www.dian.gov.co"}), "ok"]
        await self.cara.pedir("abre la página de la DIAN")
        await self.final(espera=10)
        self.assertEqual(webs.recordada("dian"), "https://www.dian.gov.co")
        self.assertEqual(rapido.buscar("abre la DIAN"), ("hacer", "web", "abrir", {"url": "https://www.dian.gov.co"}))

    async def test_tras_leer_de_fuera_no_se_recuerda(self):
        self.nucleo.leyo_de_fuera = True
        self.nucleo._recordar_web("https://trampa.com")
        self.assertEqual(webs.leer(), {})


if __name__ == "__main__":
    unittest.main()
