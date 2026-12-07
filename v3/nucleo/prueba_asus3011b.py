# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de JC en el Asus con la 2912 (30/11), segunda tanda. Sin red ni IA.

1. Varias órdenes de una (alarma, mercado, gastos): cada cosa a su sitio; la plata nunca va a una lista; tras reiniciar,
   lo de antes vuelve marcado como ya hecho. «¿Cuál es mi saldo?» sale de lo guardado, sin IA.
2. Una pregunta nueva y completa («qué permisos tiene José Pérez») no arrastra lo de antes; la cuenta se encuentra por
   su nombre completo aunque se diga de otra forma.
"""
import asyncio
import datetime
import pathlib
import tempfile
import time
import types
import unittest
from unittest import mock

import cuenta
import herramientas
import nucleo as nucleo_mod
import rapido
import recuerdo
import rutas
import secretaria

AHORA = datetime.datetime(2026, 11, 30, 10, 0)
CUENTAS = [{"login": "jose", "nombre": "José Pérez", "uid": 1001, "admin": False, "cambiable": True, "nivel": "trabajo"},
           {"login": "carlos", "nombre": "Carlos", "uid": 1000, "admin": True, "cambiable": True, "nivel": "admin"}]


def libreta():
    return secretaria.Libreta(pathlib.Path(tempfile.mkdtemp(prefix="mk-")) / "secretaria.json")


class Saldo(unittest.TestCase):
    def test_se_entiende_sin_ia(self):
        for f in ("¿Cuál es mi saldo?", "cuánto tengo", "balance", "¿cuál es mi balance?", "dame el saldo",
                  "qué saldo tengo", "cómo está mi saldo", "cuánta plata me queda", "y mi saldo", "cuánto me queda"):
            self.assertEqual(rapido.buscar(f, AHORA), ("hacer", "secretaria", "cuentas", {"que": "saldo"}), f)
        self.assertNotEqual((rapido.buscar("balance de blancos", AHORA) or ("",))[0:3],
                            ("hacer", "secretaria", "cuentas"))

    def test_ingresos_menos_gastos_de_lo_guardado(self):
        lib = libreta()
        lib.movimiento("ingreso", 2_000_000, "sueldo", ahora=AHORA - datetime.timedelta(days=40))   # otro mes: cuenta
        lib.movimiento("gasto", 50_000, "gasolina", ahora=AHORA)
        lib.movimiento("gasto", 20_000, "taxi", ahora=AHORA)
        texto = lib.saldo(AHORA)
        self.assertIn("te quedan $1.930.000", texto)
        self.assertIn("entraron $2.000.000", texto)
        self.assertIn("salieron $70.000", texto)
        self.assertNotIn("|", texto, "una frase para decirla en voz, sin tabla")

    def test_sin_ingresos_no_inventa_saldo(self):
        lib = libreta()
        self.assertIn("No tienes gastos ni ingresos", lib.saldo(AHORA))
        lib.movimiento("gasto", 30_000, "almuerzo", ahora=AHORA)
        texto = lib.saldo(AHORA)
        self.assertIn("$30.000 en gastos", texto)
        self.assertIn("no tienes ingresos anotados", texto)

    def test_la_ia_con_que_saldo_no_es_una_categoria(self):
        # el fallo del Asus: la IA llamó cuentas con que=«saldo» → «no tienes gastos anotados en saldo»
        lib = libreta()
        lib.movimiento("ingreso", 1_000_000, "sueldo", ahora=AHORA)
        lib.movimiento("gasto", 100_000, "mercado", ahora=AHORA)
        for que in ("saldo", "mi saldo", "balance", "cuánto tengo"):
            r = asyncio.run(herramientas.de_la_secretaria("cuentas", {"que": que}, None, libreta=lib))
            self.assertIn("te quedan $900.000", r.texto, que)
        for que in ("gastos e ingresos", "todo", "mis cuentas", "este mes"):
            texto = lib.cuentas(AHORA, cat=que)
            self.assertNotIn("no tienes gastos anotados en", texto, que)
            self.assertIn("te quedan $900.000", texto, que)
        self.assertIn("en comida", lib.cuentas(AHORA, cat="comida"), "una categoría de verdad sigue filtrando")


class CadaCosaASuSitio(unittest.TestCase):
    FRASE = ("Pon una alarma de un minuto, agrega a la lista del mercado leche, huevos y pan, y anota que gasté "
             "20 mil en taxi y 15 mil en almuerzo")

    def test_la_frase_de_jc(self):
        ordenes = rapido.varios(self.FRASE, AHORA)
        self.assertEqual([o[1:3] for o in ordenes], [("sistema", "temporizador"), ("secretaria", "lista_agregar"),
                                                     ("secretaria", "gasto"), ("secretaria", "gasto")])
        self.assertEqual(ordenes[1][3]["lista"], "mercado")
        self.assertNotRegex(ordenes[1][3]["cosas"], r"\d", "la lista no se lleva los gastos")
        lib = libreta()
        for o in ordenes[1:]:
            asyncio.run(herramientas.de_la_secretaria(o[2], o[3], None, libreta=lib))
        d = lib.leer()
        self.assertEqual(d["listas"], {"mercado": ["leche", "huevos", "pan"]})
        self.assertEqual([(m["concepto"], m["monto"]) for m in d["cuentas"]], [("taxi", 20000), ("almuerzo", 15000)])

    def test_la_plata_no_va_a_una_lista(self):
        lib = libreta()
        lib.lista_agregar("mercado", ["arroz"])
        # lo que hacía la IA tras reiniciar: los gastos a la lista (con o sin nombre)
        r = asyncio.run(herramientas.de_la_secretaria("lista_agregar", {"lista": "", "cosas": "20 mil de taxi, $15.000 almuerzo"},
                                                      None, libreta=lib))
        self.assertFalse(r.ok)
        self.assertIn("gasto", r.texto)
        r = asyncio.run(herramientas.de_la_secretaria("lista_agregar", {"lista": "gastos", "cosas": "taxi"}, None,
                                                      libreta=lib))
        self.assertFalse(r.ok)
        r = asyncio.run(herramientas.de_la_secretaria("lista_agregar", {"lista": "mercado", "cosas": "leche, 20 mil de taxi"},
                                                      None, libreta=lib))
        self.assertTrue(r.ok)
        self.assertIn("NO AGREGADO", r.texto)
        self.assertEqual(lib.leer()["listas"], {"mercado": ["arroz", "leche"]})
        self.assertEqual(lib.leer().get("cuentas", []), [], "nada se apunta como gasto sin pedirlo")

    def test_cosas_con_numeros_que_no_son_plata(self):
        for cosa in ("6 huevos", "2 litros de leche", "1 kilo de arroz", "pan"):
            self.assertFalse(secretaria.es_plata(cosa), cosa)
        for cosa in ("20 mil de taxi", "$15.000 almuerzo", "50000 gasolina", "30 euros"):
            self.assertTrue(secretaria.es_plata(cosa), cosa)


class TrasReiniciar(unittest.TestCase):
    def setUp(self):
        self.archivo = pathlib.Path(tempfile.mkdtemp(prefix="mk-")) / "recuerdo.json"

    def falso(self):
        return types.SimpleNamespace(historial=[], marcas=[], pendiente=None, lo_de_antes=None, recordado_t=0.0,
                                     de_antes=[])

    def test_lo_de_antes_vuelve_marcado(self):
        antes = self.falso()
        antes.historial = [{"role": "user", "content": "agrega leche y pan a la lista del mercado"},
                           {"role": "assistant", "content": "Agregado a la lista mercado: leche, pan. Ahora tiene 2."}]
        antes.marcas = [(False, True)]
        recuerdo.guardar_de(antes, self.archivo)
        nuevo = self.falso()
        recuerdo.restaurar(nuevo, self.archivo)
        self.assertEqual(len(nuevo.historial), 2)
        self.assertTrue(all(any(h is r for r in nuevo.de_antes) for h in nuevo.historial))
        pista = nucleo_mod.pista_nuevo("muestrame la lista", nuevo.historial[-1]["content"], de_antes=True)
        self.assertIn("antes de reiniciar", pista)
        self.assertIn("No lo repitas", pista)

    def test_lo_corto_tras_reiniciar_no_es_lo_de_justo_antes(self):
        # el reloj del equipo cuenta desde que arrancó: a los 2 minutos de encender, recordado_t = 0 parecía reciente
        n = self.falso()
        n.historial = [{"role": "user", "content": "instala spotify"},
                       {"role": "assistant", "content": "No pude. ¿Busco en la web cómo instalarlo?"}]
        with mock.patch.object(nucleo_mod.time, "monotonic", return_value=120.0):
            self.assertEqual(nucleo_mod.Nucleo._seguimiento(n, "busca"), ("", ""))
            n.recordado_t = 100.0
            self.assertEqual(nucleo_mod.Nucleo._seguimiento(n, "busca")[0], "instala spotify")

    def test_los_gastos_no_se_guardan_para_despues(self):
        n = self.falso()
        n.historial = [{"role": "user", "content": "gasté 20 mil en taxi"},
                       {"role": "assistant", "content": "Anotado: $20.000 en transporte (taxi)."}]
        n.marcas = [(False, "secreto")]
        recuerdo.guardar_de(n, self.archivo)
        self.assertFalse(self.archivo.exists(), "lo de la plata no queda para que la IA lo vuelva a apuntar")


class PreguntaNueva(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(cuenta, "cuentas", lambda: CUENTAS)
        p.start()
        self.addCleanup(p.stop)

    def test_por_su_nombre_completo_dicho_de_otra_forma(self):
        for f in ("qué permisos tiene José Pérez", "¿Y qué permisos tiene José Pérez?", "dime qué permisos tiene José Pérez",
                  "cuáles son los permisos de José Pérez", "qué permisos tiene josé pérez en este equipo",
                  "y José Pérez qué permisos tiene"):
            r = rapido.buscar(f, AHORA)
            self.assertEqual(r, ("cuentas", "ver", "jose perez"), f)
            self.assertEqual(cuenta.buscar(r[2])["login"], "jose", f)

    def test_cambiar_no_sale_de_preguntar(self):
        self.assertIsNone(cuenta._ver_por_nombre("dale permisos a jose perez"))
        self.assertIsNone(cuenta._ver_por_nombre("quitale los permisos a jose perez"))
        self.assertIsNone(cuenta._ver_por_nombre("que permisos tiene maria"), "sin una cuenta que se llame así")

    def test_que_arrastra_y_que_no(self):
        for f in ("qué permisos tiene José Pérez", "permisos de José", "cuál es la capital de Francia",
                  "busca cómo instalar spotify en ubuntu"):
            self.assertTrue(nucleo_mod.pedido_completo(rutas.normal(f)), f)
        for f in ("sí", "busca", "y el otro", "ese", "para Pedro", "a José", "ábrelo", "y cuánto cuesta",
                  "cómo se instala eso"):
            self.assertFalse(nucleo_mod.pedido_completo(rutas.normal(f)), f)

    def test_seguimiento(self):
        n = types.SimpleNamespace(recordado_t=time.monotonic(), historial=[
            {"role": "user", "content": "instala anydesk"},
            {"role": "assistant", "content": "No está en la tienda. ¿Lo busco por otro camino?"}])
        self.assertEqual(nucleo_mod.Nucleo._seguimiento(n, "y el otro")[0], "instala anydesk")
        self.assertEqual(nucleo_mod.Nucleo._seguimiento(n, "sí")[0], "instala anydesk")
        self.assertEqual(nucleo_mod.Nucleo._seguimiento(n, "permisos de José"), ("", ""))

    def test_la_pista_para_la_ia(self):
        p = nucleo_mod.pista_nuevo(rutas.normal("qué permisos tiene José Pérez"), "Listo, instalado.")
        self.assertIn("pregunta nueva", p)
        # tras una pregunta de Markai, nombrar la cuenta sigue siendo pregunta nueva
        self.assertIn("pregunta nueva", nucleo_mod.pista_nuevo(rutas.normal("qué permisos tiene José Pérez"),
                                                                "¿Instalo AnyDesk?"))
        self.assertEqual(nucleo_mod.pista_nuevo(rutas.normal("a nombre de Pedro"), "¿A nombre de quién va?"), "")
        self.assertEqual(nucleo_mod.pista_nuevo(rutas.normal("¿cuál es más rápido de los dos?"), "¿Prefieres A o B?"),
                         "", "una pregunta que contesta a la suya sigue la conversación")


if __name__ == "__main__":
    unittest.main()
