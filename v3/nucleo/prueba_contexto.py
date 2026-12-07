# SPDX-License-Identifier: GPL-3.0-or-later
"""La línea de contexto (paso 5 de la capa de herramientas).

Cada pedido que va a la IA lleva al final del mensaje de la persona una línea corta con lo que tiene delante: su
nombre, sus carpetas de verdad (Documents o Documentos), lo último que creó o abrió, la última app, la lista que ve,
si hay memoria USB, internet y qué IA. Así «ábrelo» o «imprime eso» con faltas también los entiende la IA.
  - Va en SU mensaje, no en el texto fijo: las instrucciones y las herramientas no cambian entre turnos (caché).
  - No se guarda en la conversación (cada turno lleva la suya, al día).
  - Lo personal (nombre, archivos, la lista, el nombre de su memoria) nunca va a una IA que entrena con lo que recibe
    (Gemini gratis): a esa le llega la misma línea sin sus datos.

Uso: python3 -m unittest prueba_contexto     (desde v3/nucleo)
"""
import json

import dobles  # noqa: F401
from dobles import ServidorIA
import conectar
import perfil
from prueba_nucleo import Base, nube


def ultimo_usuario(pedido):
    return [m for m in pedido["cuerpo"]["messages"] if m["role"] == "user"][-1]["content"]


class Linea(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        perfil.olvidar_todo()
        perfil.guardar_dato("nombre", "Juan Carlos Gómez")
        (self.trabajo / "Documents").mkdir()
        (self.trabajo / "Descargas").mkdir()
        (self.trabajo / "Documents" / "carta.odt").write_text("x")
        self.addCleanup(perfil.olvidar_todo)

    async def test_lo_que_tiene_delante(self):
        self.nucleo.ultimo_archivo = "Documents/carta.odt"
        self.nucleo.ultima_app = "calculadora"
        self.nucleo.listas["t9"] = ["Descargas/a.pdf", "Descargas/b.pdf"]
        self.nucleo.ultima_lista = "t9"
        await self.cara.pedir("cuéntame algo bonito")
        await self.final()
        linea = ultimo_usuario(self.ia.pedidos[0])
        self.assertTrue(linea.startswith("cuéntame algo bonito"))
        contexto = linea.split("(Contexto: ", 1)[1]
        for trozo in ("se llama Juan", "Documentos=Documents", "Descargas", "último archivo creado: Documents/carta.odt",
                      "última app: calculadora", "lista en pantalla: 1) Descargas/a.pdf 2) Descargas/b.pdf",
                      "memoria USB: no", "internet: sí", "IA: la del equipo"):
            self.assertIn(trozo, contexto)
        self.assertNotIn("Gómez", contexto, "solo el nombre de pila")
        self.assertLess(len(contexto), 800, "corta (≤ 200 tokens)")

    async def test_el_texto_fijo_no_cambia_entre_turnos(self):
        await self.cara.pedir("cuéntame algo bonito")
        await self.final()
        self.nucleo.ultima_app = "calculadora"   # cambia lo que tiene delante…
        await self.cara.pedir("y otra cosa")
        await self.final()
        a, b = self.ia.pedidos[0]["cuerpo"], self.ia.pedidos[1]["cuerpo"]
        self.assertEqual(a["messages"][0], b["messages"][0], "las instrucciones, iguales (caché)")
        self.assertEqual(json.dumps(a["tools"]), json.dumps(b["tools"]), "las herramientas, iguales (caché)")
        self.assertIn("última app: calculadora", ultimo_usuario(self.ia.pedidos[1]))
        self.assertNotIn("última app", ultimo_usuario(self.ia.pedidos[0]))
        # la conversación guarda lo que dijo, no la línea de contexto de entonces
        anteriores = [m["content"] for m in b["messages"][1:-1]]
        self.assertTrue(anteriores)
        self.assertFalse(any("(Contexto:" in str(c) for c in anteriores), anteriores)


class SoloAQuienNoEntrena(Base):
    """Su nombre y sus archivos no van a una IA que entrena con lo que recibe."""

    def proveedores(self):
        self.ia = ServidorIA(texto="Hola.").arrancar()        # «Gemini gratis»: entrena
        self.otra = ServidorIA(texto="Hola.").arrancar()      # «Groq»: no entrena
        self._ias = [self.otra]
        return [nube("gemini", self.ia, entrena=True), nube("groq", self.otra)]

    async def asyncSetUp(self):
        await super().asyncSetUp()
        perfil.olvidar_todo()
        perfil.guardar_dato("nombre", "Juan Carlos Gómez")
        self.addCleanup(perfil.olvidar_todo)
        self.nucleo.ultimo_archivo = "Documentos/contrato secreto.odt"
        # ya vio el aviso de que Gemini entrena (auditoría 22/11: antes del aviso no le llega nada; eso lo prueba
        # prueba_puente.Auditoria2211 y test_antes_del_aviso_contesta_otra)
        self.nucleo.puente.entrena_avisado = lambda: True

    async def test_antes_del_aviso_contesta_otra(self):
        self.nucleo.puente.entrena_avisado = lambda: False
        await self.cara.pedir("cuéntame un chiste")
        await self.final()
        self.assertEqual(self.ia.pedidos, [], "lo que dice no llega a la que entrena antes del aviso")
        self.assertEqual(len(self.otra.pedidos), 1)

    async def test_a_la_que_entrena_sin_datos(self):
        await self.cara.pedir("cuéntame un chiste")
        await self.final()
        self.assertEqual(len(self.ia.pedidos), 1, "la que entrena contestó (no era privado)")
        cuerpo = json.dumps(self.ia.pedidos[0]["cuerpo"], ensure_ascii=False)
        self.assertNotIn("Juan", cuerpo)
        self.assertNotIn("contrato secreto", cuerpo)
        self.assertIn("(Contexto: ", cuerpo)        # lo de todos sí va
        self.assertIn("internet: sí", cuerpo)
        self.assertEqual(self.otra.pedidos, [])

    async def test_con_su_si_sus_datos_van_a_gemini(self):
        """JC 17/11: si dijo que sí, Gemini gratis recibe lo mismo que las demás (también lo de sus archivos)."""
        conectar.guardar_datos_a_gemini(True)
        self.addCleanup((conectar.CONFIG / "privacidad.json").unlink, missing_ok=True)
        await self.cara.pedir("cuéntame un chiste")
        await self.final()
        self.assertEqual(len(self.ia.pedidos), 1)
        linea = ultimo_usuario(self.ia.pedidos[0])
        self.assertIn("se llama Juan", linea)
        self.assertIn("contrato secreto", linea)
        self.assertEqual(self.otra.pedidos, [])

    async def test_lo_secreto_nunca_a_gemini_aunque_dijera_que_si(self):
        """Las cuentas de dinero de su libreta (o algo con forma de contraseña o tarjeta) no van nunca a una IA que
        entrena, ni en ese turno ni en los siguientes de la conversación."""
        conectar.guardar_datos_a_gemini(True)
        self.addCleanup((conectar.CONFIG / "privacidad.json").unlink, missing_ok=True)
        self.nucleo.privado_turno = False
        self.assertTrue(self.nucleo._marcar_privado("secretaria", "cuentas", "Saldo: 120.000"))
        self.assertEqual(self.nucleo._privado_para_ia(), (True, True))
        self.nucleo._recordar("¿cuánto gasté?", "120.000 pesos.")
        self.nucleo.privado_turno = False
        self.assertEqual(self.nucleo._privado_para_ia(), (True, True), "sigue en la conversación")
        self.nucleo.historial, self.nucleo.marcas = [], []
        self.assertEqual(self.nucleo._privado_para_ia(), (False, False), "lo personal, con su sí, sí va")
        self.nucleo._marcar_privado("archivos", "leer", "contraseña: hola1234")
        self.assertEqual(self.nucleo._privado_para_ia(), (True, True), "una contraseña en lo leído")
        self.nucleo.privado_turno = False
        self.nucleo._marcar_privado("archivos", "leer", "La reunión es el martes.")
        self.assertEqual(self.nucleo._privado_para_ia(), (False, False))
        conectar.guardar_datos_a_gemini(False)
        self.assertEqual(self.nucleo._privado_para_ia(), (True, False), "con su «no», lo personal no va")

    async def test_a_la_que_no_entrena_con_datos(self):
        self.ia.modo = "503"   # la que entrena falla: sigue la otra, con sus datos
        await self.cara.pedir("cuéntame un chiste")
        await self.final()
        self.assertEqual(len(self.otra.pedidos), 1)
        linea = ultimo_usuario(self.otra.pedidos[0])
        self.assertIn("se llama Juan", linea)
        self.assertIn("contrato secreto", linea)
        for p in self.ia.pedidos:   # ni en el intento fallido
            self.assertNotIn("Juan", json.dumps(p["cuerpo"], ensure_ascii=False))
