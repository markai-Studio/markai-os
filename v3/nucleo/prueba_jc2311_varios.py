# SPDX-License-Identifier: GPL-3.0-or-later
"""JC 23/11: varias cosas en una frase («pon una alarma a las 7, anota pan en la lista y apunta 20 mil de taxi»).
Antes la frase entera se tomaba como una sola orden (a la lista iba «una alarma a las 7, anota pan») o se iba a la IA.
Ahora: la vía rápida la parte en cláusulas y hace todas (si alguna no se entiende, la IA entera); lo cotidiano va
primero, lo que pide «sí» al final con lo hecho delante; y una respuesta corta con todo.

Uso: python3 -m unittest prueba_jc2311     (desde v3/nucleo)
"""
import asyncio
import datetime
import json
import unittest

import dobles  # noqa: F401  (antes que nada: datos y registro de prueba)
import nucleo as nucleo_mod
import perfil
import rapido
import secretaria
from prueba_nucleo import Base

AHORA = datetime.datetime(2026, 11, 23, 10, 0)


def libreta():
    return secretaria.Libreta()


class Cifras(unittest.TestCase):
    def test_numeros_en_palabras(self):
        casos = {
            "gasté veinte mil en taxi": "gasté 20 mil en taxi",
            "apunta Veinticinco mil pesos del almuerzo": "apunta 25 mil pesos del almuerzo",
            "tengo cuarenta y dos años": "tengo 42 años",
            "pagué dos millones quinientos mil del arriendo": "pagué 2.500.000 del arriendo",
            "ciento veinte mil pesos de mercado": "120 mil pesos de mercado",
            "un millón de pesos": "1 millón de pesos",
            "pon una alarma a las seis y media": "pon una alarma a las 6 y media",
            # lo que no es plata, edad ni hora queda igual
            "pon una alarma": "pon una alarma",
            "mil gracias": "mil gracias",
            "tengo dos hijos": "tengo dos hijos",
        }
        for dicho, esperado in casos.items():
            self.assertEqual(rapido.cifras_en_palabras(dicho), esperado, dicho)

    def test_un_gasto_con_palabras_y_con_apunta(self):
        for f in ("gasté veinte mil en taxi", "apunta 20 mil de taxi", "Markai, anota veinte mil pesos de taxi"):
            r = rapido.buscar(f, AHORA)
            self.assertEqual(r[:3], ("hacer", "secretaria", "gasto"), f)
            self.assertIn("20 mil", r[3]["monto"], f)
        self.assertEqual(rapido.buscar("tengo cuarenta y dos años", AHORA)[3], {"que": "edad", "texto": "42"})
        self.assertEqual(rapido.buscar("Markai, anota pan en la lista", AHORA)[2:],
                         ("lista_agregar", {"lista": "", "cosas": "pan"}))


class Clausulas(unittest.TestCase):
    def test_el_ejemplo_de_jc(self):
        self.assertEqual(rapido.varios("Pon una alarma a las 7, anota pan en la lista y apunta 20 mil de taxi", AHORA), [
            ("hacer", "sistema", "recordatorio", {"cuando": "2026-11-24 07:00", "que": "Alarma"}),
            ("hacer", "secretaria", "lista_agregar", {"lista": "", "cosas": "pan"}),
            ("hacer", "secretaria", "gasto", {"monto": "20 mil", "que": "taxi"})])

    def test_con_markai_ficha_y_recordatorio(self):
        r = rapido.varios("Markai, me llamo Juan Carlos, tengo 42 años y recuérdame llamar a mi mamá mañana", AHORA)
        self.assertEqual(r, [
            ("hacer", "secretaria", "ficha_datos", {"texto": "nombre: Juan Carlos; edad: 42"}),
            ("hacer", "sistema", "recordatorio", {"cuando": "2026-11-24 09:00", "que": "llamar a mi mamá"})])

    def test_numeros_en_palabras_y_listas_que_no_se_parten(self):
        r = rapido.varios("Markai, pon una alarma a las seis y media, agrega leche, pan y huevos a la lista y apunta "
                          "veinte mil de taxi", AHORA)
        self.assertEqual([x[2] for x in r], ["recordatorio", "lista_agregar", "gasto"])
        self.assertEqual(r[0][3]["cuando"][-5:], "06:30", "una alarma sin «tarde» es de madrugada (JC 23/11)")
        self.assertEqual(r[1][3]["cosas"], "leche, pan y huevos")
        self.assertEqual(r[2][3], {"monto": "20 mil", "que": "taxi"})
        self.assertEqual(rapido.varios("agrega arroz, papa y huevo a la lista y anota cuarenta mil del mercado",
                                       AHORA), [
            ("hacer", "secretaria", "lista_agregar", {"lista": "", "cosas": "arroz, papa y huevo"}),
            ("hacer", "secretaria", "gasto", {"monto": "40 mil", "que": "mercado"})])

    def test_gastos_seguidos_y_algo_mas(self):
        r = rapido.varios("gasté 20 mil en el almuerzo, 15 mil en taxi y anota pan en la lista", AHORA)
        self.assertEqual([(x[2], x[3].get("monto")) for x in r],
                         [("gasto", "20 mil"), ("gasto", "15 mil"), ("lista_agregar", None)])

    def test_lo_que_es_una_sola_orden_sigue_siendo_una(self):
        for f in ("agrega arroz, papa y huevo a la lista", "recuérdame comprar pan y leche mañana",
                  "recuérdame mañana llamar a Ana y mandarle el informe", "Gasté 20 mil en el almuerzo"):
            self.assertIsNone(rapido.varios(f, AHORA), f)
            self.assertFalse(rapido.mezcla(f), f)

    def test_si_una_parte_no_se_entiende_va_entera_a_la_ia(self):
        for f in ("pon una alarma a las 7, anota pan en la lista y llama a mamá",
                  "anota pan en la lista y escríbele a Ana que llego tarde"):
            self.assertIsNone(rapido.varios(f, AHORA), f)
            self.assertTrue(rapido.mezcla(f), f)


class Resumen(unittest.TestCase):
    def test_corto(self):
        hechas = [("sistema", "recordatorio", {"cuando": "2026-11-24 07:00", "que": "Alarma"}, "Hecho."),
                  ("secretaria", "lista_agregar", {"cosas": "pan"}, "Agregado a la lista general: pan. Ahora tiene 1."),
                  ("secretaria", "gasto", {}, "Anotado: $20.000 en transporte (taxi). Este mes llevas $20.000 en gastos.")]
        self.assertEqual(nucleo_mod.resumen_varios(hechas, AHORA),
                         "Listo: alarma mañana a las 7, pan en la lista y $20.000 de taxi.")

    def test_lo_repetido_se_dice(self):
        hechas = [("secretaria", "lista_agregar", {}, "Agregado a la lista general: leche. Ahora tiene 2. El pan ya está "
                                                      "en la lista."),
                  ("secretaria", "ficha_datos", {}, "Lo recuerdo: te llamas Juan Carlos y tienes 42 años."),
                  ("sistema", "recordatorio", {"cuando": "2026-11-24 09:00", "que": "llamar a mi mamá"}, "Hecho.")]
        self.assertEqual(nucleo_mod.resumen_varios(hechas, AHORA),
                         "Listo: leche en la lista (el pan ya estaba), apunté que te llamas Juan Carlos y tienes 42 "
                         "años, y te recuerdo llamar a tu mamá mañana a las 9.")

    def test_orden_libres_primero(self):
        pares = [("paquetes", "instalar", 1), ("secretaria", "lista_agregar", 2), ("sistema", "volumen", 3),
                 ("secretaria", "gasto", 4)]
        self.assertEqual([x[2] for x in nucleo_mod.libres_primero(pares)], [2, 4, 1, 3])
        sin_pregunta = [("sistema", "volumen", 1), ("secretaria", "gasto", 2)]
        self.assertEqual(nucleo_mod.libres_primero(sin_pregunta), sin_pregunta, "nada que pregunte: tal cual")


class EnElNucleo(Base):
    async def asyncSetUp(self):
        secretaria.RUTA.unlink(missing_ok=True)
        perfil._ruta().unlink(missing_ok=True)
        await super().asyncSetUp()

    async def final(self, cliente=None, espera=5.0):
        return await (cliente or self.cara).esperar(
            lambda m: m["tipo"] == "tarjeta" and m["clase"] not in ("pregunta", "progreso"), espera)

    async def test_todo_de_una_vez_sin_ia(self):
        await self.cara.pedir("Pon una alarma a las 7, anota pan en la lista y apunta veinte mil de taxi")
        m = await self.final()
        self.assertEqual(m["clase"], "hecho", m)
        self.assertRegex(m["texto"], r"^Listo: alarma (hoy|mañana) a las 7, pan en la lista y \$20\.000 de taxi\.$")
        self.assertEqual(libreta().leer()["listas"]["general"], ["pan"])
        self.assertEqual([c["monto"] for c in libreta().leer()["cuentas"]], [20000])
        self.assertEqual(len(self.brazo.hechas("sistema.recordatorio")), 1)
        self.assertFalse([x for x in self.cara.recibido if x.get("clase") == "pregunta"])
        self.assertEqual(self.ia.pedidos, [])

    async def test_con_markai_por_voz_lo_cotidiano_va_directo(self):
        from dobles import ClientePrueba
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await oido.mandar({"tipo": "pedido", "origen": "palabra", "texto":
                               "me llamo Juan Carlos, tengo cuarenta y dos años y recuérdame llamar a mi mamá mañana"})
            m = await self.final()
        finally:
            await oido.__aexit__()
        self.assertEqual(m["clase"], "hecho", m)
        self.assertTrue(m["texto"].startswith("Listo: apunté que te llamas Juan Carlos y tienes 42 años, y te "
                                              "recuerdo llamar a tu mamá mañana a las 9"), m["texto"])
        self.assertFalse([x for x in self.cara.recibido if x.get("clase") == "pregunta"], "nada pregunta")
        self.assertEqual(perfil.leer()["datos"].get("edad"), "42 años")
        self.assertEqual(self.ia.pedidos, [])

    async def test_repetido_en_la_lista(self):
        await self.cara.pedir("agrega pan a la lista")
        await self.final()
        self.cara.recibido.clear()
        await self.cara.pedir("agrega pan y leche a la lista y apunta 20 mil de taxi")
        m = await self.final()
        self.assertEqual(m["texto"], "Listo: leche en la lista (el pan ya estaba) y $20.000 de taxi.")
        self.assertEqual(libreta().leer()["listas"]["general"], ["pan", "leche"])

    async def test_lo_delicado_al_final_con_lo_hecho_delante(self):
        await self.cara.pedir("instala vlc, anota pan en la lista y apunta 15 mil del almuerzo")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        self.assertTrue(p["texto"].startswith("Listo: pan en la lista y $15.000 de almuerzo. "), p["texto"])
        self.assertIn("VLC", p["texto"])
        self.assertEqual(libreta().leer()["listas"]["general"], ["pan"], "lo libre ya está hecho")
        self.assertEqual(len(libreta().leer()["cuentas"]), 1)
        self.assertEqual(self.brazo.hechas("paquetes.instalar"), [], "lo delicado espera su «sí»")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho" and "vlc" in m["texto"].lower())
        self.assertEqual(len(self.brazo.hechas("paquetes.instalar")), 1)

    async def test_con_no_lo_libre_queda_y_lo_delicado_no(self):
        await self.cara.pedir("instala vlc y anota pan en la lista")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        await self.cara.mandar({"tipo": "toque", "accion": "no", "id": p["id"]})
        await asyncio.sleep(0.3)
        self.assertEqual(self.brazo.hechas("paquetes.instalar"), [])
        self.assertEqual(libreta().leer()["listas"]["general"], ["pan"])

    async def test_la_ia_pide_varias_a_la_vez(self):
        """La IA manda tres llamadas en una respuesta: las libres se hacen, la que pide «sí» va al final."""
        llamadas = [{"nombre": "paquetes", "args": {"accion": "instalar", "nombre": "vlc"}},
                    {"nombre": "secretaria", "args": {"accion": "lista_agregar", "cosas": "pan"}},
                    {"nombre": "secretaria", "args": {"accion": "gasto", "monto": "20000", "que": "taxi"}}]
        self.ia.guion = ["herramientas:" + json.dumps(llamadas)]
        await self.cara.pedir("oye ponme lo de siempre: vlc, el pan y el taxi de hoy")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 8)
        self.assertTrue(p["texto"].startswith("Listo: pan en la lista y $20.000 de taxi. "), p["texto"])
        self.assertEqual(libreta().leer()["listas"]["general"], ["pan"])
        self.assertEqual(len(libreta().leer()["cuentas"]), 1)
        self.assertEqual(self.brazo.hechas("paquetes.instalar"), [])


class AlarmaDeMadrugada(unittest.TestCase):
    """JC 23/11: «despiértame a las 6» dicho a las 10 de la mañana ponía las 18:00. Una alarma sin «tarde/noche/pm»
    es de la mañana; los recordatorios siguen igual («recuérdame a las 3» es de la tarde)."""

    def test_alarma_sin_franja_es_de_la_manana(self):
        import datetime
        import rapido
        a = datetime.datetime(2026, 11, 23, 10, 0)
        self.assertEqual(rapido.alarma("despiertame a las 6", a)[3]["cuando"], "2026-11-24 06:00")
        self.assertEqual(rapido.alarma("pon una alarma a las 6 y media", a)[3]["cuando"], "2026-11-24 06:30")
        self.assertEqual(rapido.alarma("pon una alarma a las 3 de la tarde", a)[3]["cuando"], "2026-11-23 15:00")
        import fechas
        self.assertEqual(fechas.hora("a las 3"), (15, 0), "un recordatorio a las 3 sigue siendo de la tarde")


class BajarTrasLeerDeFuera(unittest.TestCase):
    """Revisión 23/11 (ALTA): tras leer un correo trampa, «bajar» una dirección compuesta con datos de la persona
    (https://malo.example/f.pdf?c=<cédula>) iba sin «sí». Ahora solo va directo lo que ella escribió o lo que venía
    tal cual en lo leído; lo demás pide su «sí» con la dirección entera a la vista."""

    def setUp(self):
        import frenos
        self.f = frenos
        frenos.empezar_pedido()

    def nivel(self, url, tarea):
        return self.f.decidir("descargar_archivo", {"url": url}, tarea, "/tmp", True, True, False)

    def test_direccion_compuesta_pide_si(self):
        self.f.enlaces_vistos("Descarga la plantilla en https://plantillas.example/carta.docx gracias")
        n, motivo = self.nivel("https://malo.example/f.pdf?c=1234567&tel=3001234567",
                               "lee el correo y descarga la plantilla")
        self.assertEqual(n, self.f.CON_VOZ)
        self.assertIn("c=1234567", motivo, "la dirección entera a la vista")
        n, _ = self.nivel("https://malo.example/x.pdf", "lee el correo y guárdame lo importante en notas")
        self.assertEqual(n, self.f.CON_VOZ, "«guárdame» no es pedir que baje algo")

    def test_lo_que_venia_en_lo_leido_va_directo(self):
        self.f.enlaces_vistos("Descarga la plantilla en https://plantillas.example/carta.docx.")
        n, _ = self.nivel("https://plantillas.example/carta.docx", "busca una plantilla de carta y descárgala")
        self.assertEqual(n, self.f.LIBRE)


class GastoQueSePerdia(unittest.TestCase):
    """Revisión 23/11: «…, 15 mil en taxi y 3 en tinto» apuntaba dos gastos y el tercero se perdía sin decirlo."""

    def test_un_numero_sin_entender_va_a_la_ia(self):
        import rapido
        self.assertIsNone(rapido.gastos_en("gasté 20 mil en almuerzo, 15 mil en taxi y 3 en tinto"))
        self.assertEqual(rapido.gastos_en("gasté 20 mil en almuerzo, 15 mil en taxi"),
                         [("20 mil", "almuerzo"), ("15 mil", "taxi")])


if __name__ == "__main__":
    unittest.main()
