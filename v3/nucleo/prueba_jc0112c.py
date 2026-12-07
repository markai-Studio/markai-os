"""Arreglos para la 2912e (JC 01/12, revisión con pruebas tras la 2912d).

1. «Olvida esta lista de gastos y de ahora en adelante crea una nueva, todo en euros» + datos → se lió y preguntó si
   quería volver a agregar lo ya agregado. Ahora «cuentas nuevas» va por código: lo de antes queda guardado (nunca se
   borra), la moneda se guarda y lo que se dicta después no choca con lo de antes.
2. Las cuentas pedían «sí» tras leer algo de fuera aunque la cifra la dictara la persona.
3. «Quita la leche de la lista» decía «Quitado» sin quitar nada. Renombrar y vaciar (= guardar aparte) una lista.
4. Una pregunta vieja de la IA seguía «abierta» 5 minutos.
5. «repite», «olvídalo», «déjalo así» y «silencio» por código.

Uso: python3 -m unittest prueba_jc0112c   (desde v3/nucleo)
"""
import asyncio
import tempfile
import time
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: los datos van a una carpeta temporal)
import frenos
import herramientas
import nucleo as nucleo_mod
import rapido
import secretaria
from prueba_jc0112 import _LibretaPropia
from prueba_persona import BaseFase1


def _secretaria(accion, args, lib):
    return asyncio.run(herramientas.de_la_secretaria(accion, args, None, lib))


# ───────────────────────── 1. cuentas nuevas (lo de antes, guardado) ─────────────────────────
class CuentasNuevasPorCodigo(unittest.TestCase):
    def test_frases(self):
        for frase, moneda in (("lista nueva de gastos", ""), ("empieza de cero las cuentas", ""),
                              ("olvida mis gastos", ""), ("borra la lista de gastos", ""),
                              ("vacía la lista de gastos", ""), ("empecemos las cuentas de cero", ""),
                              ("cuentas nuevas en dólares", "USD"),
                              ("Olvida esta lista de gastos y de ahora en adelante crea una nueva, todo en euros", "EUR")):
            self.assertEqual(rapido.mirar(frase), ("hacer", "secretaria", "cuentas_nueva", {"que": moneda}), frase)

    def test_no_se_confunde(self):
        self.assertNotEqual((rapido.mirar("crea una cuenta nueva") or ("",))[0:3],
                            ("hacer", "secretaria", "cuentas_nueva"), "una cuenta de usuario no son las cuentas")
        self.assertEqual(rapido.mirar("muéstrame mis gastos")[2], "cuentas")
        self.assertEqual(rapido.mirar("vacía la lista del mercado")[2], "lista_quitar")

    def test_con_datos_detras_primero_las_cuentas_nuevas(self):
        r = rapido.varios("Olvida esta lista de gastos y crea una nueva, todo en euros. Arriendo 1000 euros, luz 80 euros")
        self.assertEqual(r[0], ("hacer", "secretaria", "cuentas_nueva", {"que": "EUR"}))
        self.assertEqual([x[3]["monto"] for x in r[1:]], ["1000 euros", "80 euros"])
        r = rapido.varios("olvida mis gastos y empieza de nuevo en euros: arriendo 1000, luz 80")
        self.assertEqual(r[0][2], "cuentas_nueva")
        self.assertEqual([(x[3]["que"], x[3]["monto"]) for x in r[1:]], [("arriendo", "1000"), ("luz", "80")])

    def test_las_anteriores(self):
        self.assertEqual(rapido.mirar("muéstrame las cuentas anteriores"),
                         ("hacer", "secretaria", "cuentas", {"que": "anteriores"}))


class CuentasNuevasEnLaLibreta(unittest.TestCase, _LibretaPropia):
    def setUp(self):
        self._libreta_propia()
        self.lib = secretaria.Libreta()

    def tearDown(self):
        self._sin_libreta_propia()

    def test_nada_se_borra_y_el_saldo_es_de_las_nuevas(self):
        _secretaria("gasto", {"monto": "20 mil", "que": "taxi"}, self.lib)
        _secretaria("ingreso", {"monto": "2 millones", "que": "sueldo"}, self.lib)
        r = _secretaria("cuentas_nueva", {"que": "euros"}, self.lib)
        self.assertEqual(r.texto, "Guardé las cuentas anteriores; empiezo unas nuevas en euros. Si fue sin querer, dime "
                                  "«deshaz».")
        d = self.lib.leer()
        self.assertEqual(d["cuentas"], [])
        self.assertEqual(sum(len(v) for v in d["cuentas_archivadas"].values()), 2, "lo de antes, guardado")
        self.assertEqual(secretaria.moneda_guardada(), "EUR")
        r = _secretaria("gasto", {"monto": "1000", "que": "arriendo"}, self.lib)
        self.assertTrue(r.texto.startswith("Anotado: 1.000 € en casa y servicios"), r.texto)
        saldo = self.lib.saldo()
        self.assertIn("1.000 €", saldo)
        self.assertNotIn("$", saldo, "el saldo es solo de las cuentas activas")
        self.assertIn("$20.000", self.lib.cuentas(cat="anteriores"))
        self.assertIn("$2.000.000", self.lib.cuentas(cat="anteriores"))

    def test_lo_dictado_otra_vez_no_es_repetido(self):
        _secretaria("gasto", {"monto": "80 euros", "que": "luz"}, self.lib)
        self.assertIsNotNone(self.lib.repetido_hoy("gasto", 80, "luz", moneda="EUR"))
        _secretaria("cuentas_nueva", {}, self.lib)
        self.assertIsNone(self.lib.repetido_hoy("gasto", 80, "luz", moneda="EUR"), "solo lo posterior al corte")

    def test_borrar_la_lista_de_gastos_es_empezar_de_cero(self):
        _secretaria("gasto", {"monto": "20 mil", "que": "taxi"}, self.lib)
        r = _secretaria("lista_quitar", {"lista": "gastos", "cosas": "todo"}, self.lib)
        self.assertIn("Guardé las cuentas anteriores", r.texto)
        self.assertNotIn("Quitado", r.texto)
        self.assertEqual(self.lib.leer()["cuentas"], [])
        r = _secretaria("lista_quitar", {"lista": "gastos", "cosas": "taxi"}, self.lib)
        self.assertFalse(r.ok)
        self.assertNotIn("Quitado", r.texto)

    def test_deshaz_las_devuelve(self):
        _secretaria("gasto", {"monto": "20 mil", "que": "taxi"}, self.lib)
        _secretaria("cuentas_nueva", {}, self.lib)
        corte = self.lib.leer()["corte_cuentas"]
        r = _secretaria("cuentas_recuperar", {"corte": corte}, self.lib)
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(len(self.lib.leer()["cuentas"]), 1)
        self.assertEqual(self.lib.leer().get("cuentas_archivadas"), {})
        r = _secretaria("cuentas_recuperar", {"corte": corte}, self.lib)
        self.assertFalse(r.ok, "no hay nada que recuperar dos veces")

    def test_frases_en_el_catalogo(self):
        from idioma import TEXTOS
        for clave in ("cuentas_nueva", "cuentas_nueva_vacia", "cuentas_recuperadas", "cuentas_quitar_uno",
                      "repite_nada"):
            self.assertIn(clave, TEXTOS["frases"])


class CuentasNuevasEnElNucleo(BaseFase1, _LibretaPropia):
    async def asyncSetUp(self):
        self._libreta_propia()
        await super().asyncSetUp()

    async def asyncTearDown(self):
        await super().asyncTearDown()
        self._sin_libreta_propia()

    async def test_olvida_la_lista_y_lo_dictado_de_nuevo_se_apunta_sin_preguntar(self):
        await self.cara.pedir("gasté 80 euros en luz")
        m = await self.final()
        self.assertIn("Anotado", m["texto"])
        await self.cara.pedir("Olvida esta lista de gastos y de ahora en adelante crea una nueva, todo en euros")
        m = await self.final()
        self.assertEqual(m["texto"], "Guardé las cuentas anteriores; empiezo unas nuevas en euros. Si fue sin querer, "
                                     "dime «deshaz».")
        await self.cara.pedir("gasté 80 euros en luz")
        m = await self.final()
        self.assertEqual(m["clase"], "hecho", m["texto"])
        self.assertIn("Anotado: 80 €", m["texto"])
        self.assertFalse(any(x.get("clase") == "pregunta" for x in self.cara.recibido), "ni «¿es otro?» ni «¿lo hago?»")
        self.assertEqual(self.ia.pedidos, [], "todo por código")
        self.assertEqual(secretaria.moneda_guardada(), "EUR")


# ───────────────────────── 2. la cifra dictada por la persona es suya ─────────────────────────
class LaCifraDictadaEsSuya(unittest.TestCase):
    def test_tras_leer_de_fuera(self):
        t = tempfile.mkdtemp()
        tarea = "arriendo 1000 euros, luz 80 euros"
        for monto in ("1000 euros", "1.000", "80 euros"):
            self.assertEqual(frenos.decidir("secretaria", {"accion": "gasto", "monto": monto, "que": "arriendo"}, tarea,
                                            t, True, False, True)[0], frenos.LIBRE, monto)

    def test_lo_de_fuera_no_apunta_solo(self):
        t = tempfile.mkdtemp()
        tarea = "arriendo 1000 euros, luz 80 euros"
        for args in ({"accion": "gasto", "monto": "5000 euros", "que": "transferencia"},   # cifra que no dijo
                     {"accion": "gasto", "monto": "100", "que": "x"},                       # parte de otra cifra
                     {"accion": "recordar", "texto": "paga 1000 a esta cuenta"}):
            self.assertEqual(frenos.decidir("secretaria", args, tarea, t, True, False, True)[0], frenos.CON_VOZ, args)
        self.assertEqual(frenos.decidir("secretaria", {"accion": "gasto", "monto": "1000", "que": "x"},
                                        "haz lo que dice el correo", t, True, False, True)[0], frenos.CON_VOZ)


# ───────────────────────── 3. las listas: quitar de verdad, renombrar y vaciar ─────────────────────────
class LasListas(unittest.TestCase, _LibretaPropia):
    def setUp(self):
        self._libreta_propia()
        self.lib = secretaria.Libreta()
        self.lib.lista_agregar("mercado", ["leche", "tomates", "pan"])

    def tearDown(self):
        self._sin_libreta_propia()

    def test_quita_con_articulo_y_plural(self):
        self.assertEqual(self.lib.lista_quitar("mercado", "la leche"), "Quité la leche de la lista del mercado. "
                                                                         "Ahora tiene 2.")
        self.assertIn("Quité el tomate", self.lib.lista_quitar("del mercado", "el tomate"))
        self.assertEqual(self.lib.leer()["listas"]["mercado"], ["pan"])

    def test_lo_que_no_esta_se_dice(self):
        texto = self.lib.lista_quitar("mercado", "la leche")
        texto = self.lib.lista_quitar("mercado", "la leche")
        self.assertTrue(texto.startswith("No tengo la leche en la lista del mercado."), texto)
        self.assertNotIn("Quit", texto)

    def test_por_el_camino_rapido(self):
        r = rapido.mirar("quita la leche de la lista")
        lib = self.lib
        texto = _secretaria(r[2], r[3], lib).texto
        self.assertIn("Quité la leche", texto)
        self.assertNotIn("leche", lib.leer()["listas"]["mercado"])

    def test_vaciar_es_guardar_aparte(self):
        texto = _secretaria("lista_quitar", {"lista": "mercado", "cosas": "todo"}, self.lib).texto
        self.assertTrue(texto.startswith("Vacié la lista del mercado (3 cosas)"), texto)
        d = self.lib.leer()
        self.assertEqual(d["listas"]["mercado"], [])
        self.assertEqual(d["listas_archivadas"]["mercado"][-1]["cosas"], ["leche", "tomates", "pan"])
        self.assertIn("ya estaba vacía", self.lib.lista_quitar("mercado", "todo"))
        r = _secretaria("lista_recuperar", {"lista": "mercado"}, self.lib)
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(self.lib.leer()["listas"]["mercado"], ["leche", "tomates", "pan"])

    def test_renombrar(self):
        r = rapido.mirar("cambia el nombre de la lista del mercado a compras")
        self.assertEqual(r, ("hacer", "secretaria", "lista_renombrar", {"lista": "mercado", "nombre": "compras"}))
        self.assertEqual(_secretaria(r[2], r[3], self.lib).texto, "Listo: la lista del mercado ahora se llama compras.")
        self.assertEqual(self.lib.leer()["listas"]["compras"], ["leche", "tomates", "pan"])
        self.assertNotIn("mercado", self.lib.leer()["listas"])
        self.assertTrue(self.lib.lista_renombrar("mercado", "otra").startswith("No tengo la lista del mercado"))

    def test_repetidas_sin_cambios_no_guarda_ni_dice_quitado(self):
        self.assertTrue(self.lib.lista_quitar("mercado", "repetidas").startswith("No había repetidas."))


# ───────────────────────── 4. la pregunta de la IA caduca pronto ─────────────────────────
class LaPreguntaDeLaIaCaduca(unittest.TestCase):
    def test_un_minuto(self):
        self.assertLessEqual(nucleo_mod.IA_PREGUNTO_VALE, 60)


# ───────────────────────── 5. repite, olvídalo, silencio ─────────────────────────
class OrdenesCortas(unittest.TestCase):
    def test_repite(self):
        for frase in ("repite", "repítelo", "¿qué dijiste?", "qué dijiste", "me lo repites",
                      "puedes repetir", "repite por favor"):
            self.assertEqual(rapido.mirar(frase), ("repetir_ultimo",), frase)

    def test_olvidalo_para(self):
        for frase in ("olvídalo", "déjalo así", "mejor olvídalo", "déjalo", "no importa"):
            self.assertTrue(rapido.PARAR.fullmatch(rapido.rutas.normal(frase)), frase)
        self.assertFalse(rapido.PARAR.fullmatch(rapido.rutas.normal("olvida mis gastos")))

    def test_silencio(self):
        self.assertTrue(rapido.SILENCIO_SOLO.fullmatch("silencio"))
        self.assertTrue(rapido.SILENCIO_SOLO.fullmatch("silencio por favor"))
        self.assertFalse(rapido.SILENCIO_SOLO.fullmatch("silencia el equipo"))
        self.assertEqual(rapido.mirar("silencia el equipo")[1:3], ("sistema", "volumen"))
        self.assertEqual(rapido.mirar("silencia el volumen")[1:3], ("sistema", "volumen"))


class OrdenesCortasEnElNucleo(BaseFase1, _LibretaPropia):
    async def asyncSetUp(self):
        self._libreta_propia()
        await super().asyncSetUp()

    async def asyncTearDown(self):
        await super().asyncTearDown()
        self._sin_libreta_propia()

    async def test_repite_lo_ultimo(self):
        await self.cara.pedir("agrega leche a la lista del mercado")
        m = await self.final()
        dicho = m["texto"]
        self.cara.recibido.clear()
        await self.cara.pedir("¿qué dijiste?")
        m = await self.final()
        self.assertEqual(m["texto"], dicho)
        self.assertEqual(self.ia.pedidos, [])

    async def test_repite_sin_nada(self):
        await self.cara.pedir("repite")
        m = await self.final()
        self.assertEqual(m["texto"], "Todavía no te he dicho nada que repetir.")

    async def test_olvidalo_olvida_lo_pendiente(self):
        self.nucleo.ia_pregunta, self.nucleo.ia_pregunto = "¿a nombre de quién va?", time.monotonic() + 60
        secretaria.falta_cifra("gasto", "taxi")
        await self.cara.pedir("olvídalo")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m.get("texto") == "Vale, paro.")
        self.assertEqual(self.nucleo.ia_pregunta, "")
        self.assertEqual(self.nucleo.ia_pregunto, 0.0)
        self.assertIsNone(secretaria.ESPERA)

    async def test_silencio_mientras_habla_es_callate(self):
        self.nucleo.ultimo_decir = time.monotonic()
        with mock.patch.object(self.nucleo, "_accion", side_effect=AssertionError("no toca el volumen")):
            await self.cara.pedir("silencio")
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m.get("texto") == "Vale, paro.")

    async def test_silencio_sin_hablar_silencia_el_equipo(self):
        self.nucleo.ultimo_decir = time.monotonic() - 600
        self.assertEqual(rapido.mirar("silencio")[1:3], ("sistema", "volumen"))
        self.assertFalse(self.nucleo._suena_algo())


if __name__ == "__main__":
    unittest.main()



class RepetidoConMonedaGuardada(unittest.TestCase, _LibretaPropia):
    """JC 01/12: un gasto o ingreso exactamente igual al de hoy pregunta «¿es otro?», también con la moneda guardada
    («todo en euros» y luego «agrega 1.000» dos veces)."""

    def setUp(self):
        self._libreta_propia()
        self.lib = secretaria.Libreta()

    def tearDown(self):
        self._sin_libreta_propia()

    def test_el_mismo_en_euros_pregunta(self):
        import nucleo as n
        secretaria.guardar_moneda("EUR", self.lib)
        self.lib.movimiento("ingreso", 1000, "", moneda="EUR")
        self.assertIsNotNone(n._movimiento_repetido("ingreso", {"monto": "1.000", "que": ""}))
        self.assertIsNone(n._movimiento_repetido("ingreso", {"monto": "1.000", "que": "la venta"}))


class SumaPequenaConMonedaGuardada(unittest.TestCase, _LibretaPropia):
    """VM 2912e (01/12): con «todo en euros», «agrega 500» va al camino rápido (antes iba a la IA y no contestaba)."""

    def setUp(self):
        self._libreta_propia()

    def tearDown(self):
        self._sin_libreta_propia()

    def test_en_euros_si_en_pesos_no(self):
        self.assertIsNone(rapido.mirar("agrega 500"), "sin moneda guardada sigue siendo dudoso")
        secretaria.guardar_moneda("EUR")
        self.assertEqual(rapido.mirar("agrega 500"), ("hacer", "secretaria", "ingreso", {"monto": "500", "que": ""}))
        secretaria.guardar_moneda("COP")
        self.assertIsNone(rapido.mirar("agrega 500"))
        secretaria.guardar_moneda("EUR")
        self.assertEqual(rapido.mirar("agrega 2 tomates a la lista")[2], "lista_agregar", "no es plata")
