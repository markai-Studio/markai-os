# SPDX-License-Identifier: GPL-3.0-or-later
"""Lupa 2 (JC 30/11, aprobado): conversación, hilo y honestidad. Sin red ni IA de verdad.

1. Honestidad: «activa modo conversación» → «modo conversación activado» sin haber hecho nada ya no sale; sale «Eso no
   lo sé hacer todavía». Lo que sí se hizo, o un informe de estado, no se toca.
2. Hilo: 8 parejas (luego 4, no 2 de golpe); lo de hace más de 20 min no va a la IA; lo que volvió tras reiniciar solo
   va si hay algo a medias, si pide seguir con lo de antes o si es de hace menos de 30 min.
3. Varias órdenes: lo cotidiano por código y el resto a la IA con «Ya hecho»; cada orden elige sus herramientas; si
   una falla, las demás siguen y se dice todo en el orden en que lo pidió.
4. Gemini: primero el grande (3.6-flash) y el lite detrás.

Uso: python3 -m unittest prueba_lupa2_conversacion     (desde v3/nucleo)
"""
import asyncio
import json
import pathlib
import tempfile
import time
import types
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que nada: datos y registro de prueba)
import enrutador
import nucleo as nucleo_mod
import perfil
import puente as puente_mod
import rapido
import recuerdo
import secretaria
from prueba_nucleo import Base

JC = "pon una alarma de 1 minuto, agrega leche al mercado y anota un gasto de 20 mil en taxi"


class Honestidad(unittest.TestCase):
    def test_lo_de_jc_sin_hacer_nada(self):
        for t in ("Modo conversación activado.", "Listo, modo conversación activo.", "He activado el modo oscuro.",
                  "Activé la alarma.", "Ya está.", "Te he puesto el tema claro.", "He cambiado el fondo.",
                  "Listo."):
            self.assertEqual(nucleo_mod.corregir(t, set()), "Eso no lo sé hacer todavía.", t)

    def test_con_una_accion_hecha_no_se_toca(self):
        for t in ("He puesto la alarma.", "Listo: alarma de 1 minuto y leche en la lista.", "Ya está."):
            self.assertIsNone(nucleo_mod.corregir(t, {"temporizador"}), t)

    def test_informes_y_negativas_no_se_tocan(self):
        for t in ("El wifi está activado.", "No lo he puesto.", "No he activado nada.", "La capital de Francia es París.",
                  "Listo, ¿qué quieres que busque?", "¿Quieres que lo active?",
                  "Tu correo aún no está conectado, así que no lo he enviado: guardé el texto."):
            self.assertIsNone(nucleo_mod.corregir(t, set()), t)

    def test_la_regla_va_en_las_instrucciones(self):
        self.assertIn("Eso no lo sé hacer todavía", nucleo_mod.instrucciones())
        self.assertIn("Eso no lo sé hacer todavía", nucleo_mod.instrucciones_equipo())


# recuerdo.seguir busca pregunta_de_la_ia en el módulo del núcleo: el falso vive aquí y lo trae
pregunta_de_la_ia = nucleo_mod.pregunta_de_la_ia
IA_PREGUNTO_VALE = nucleo_mod.IA_PREGUNTO_VALE
GUARDAR = recuerdo.guardar_de


class Falso(types.SimpleNamespace):
    pass


def falso(**k):
    return Falso(**{"historial": [], "marcas": [], "horas": [], "de_antes": [], "lo_de_antes": None,
                                    "pendiente": None, "recordado_t": 0.0, "privado_turno": False,
                                    "leyo_de_fuera": False, **k})


def pareja(i):
    return [{"role": "user", "content": f"pedido {i}"}, {"role": "assistant", "content": f"respuesta {i}"}]


class Hilo(unittest.TestCase):
    def setUp(self):
        guardar = mock.patch.object(recuerdo, "guardar_de", lambda *a, **k: None)
        guardar.start()
        self.addCleanup(guardar.stop)

    def recordar(self, n, veces):
        for i in range(veces):
            nucleo_mod.Nucleo._recordar(n, f"pedido {i}", f"respuesta {i}")

    def test_ventana_de_8_y_luego_4(self):
        n = falso()
        self.recordar(n, 8)
        self.assertEqual(len(n.historial), 16, "8 parejas caben")
        self.assertEqual((len(n.marcas), len(n.horas)), (8, 8))
        self.recordar(n, 1)
        self.assertEqual(len(n.historial), 8, "a la 9.ª quedan las 4 últimas, no 2")
        self.assertEqual((len(n.marcas), len(n.horas)), (4, 4))

    def test_lo_viejo_no_va_y_queda_una_linea(self):
        n = falso(historial=pareja(1) + pareja(2), horas=[time.time() - 3600, time.time() - 25 * 60])
        hilo, nota = nucleo_mod.Nucleo._hilo_para_ia(n, "qué hora es en Tokio")
        self.assertEqual(hilo, [])
        self.assertIn("pedido 2", nota)
        n.horas = [time.time() - 3600, time.time() - 60]
        hilo, nota = nucleo_mod.Nucleo._hilo_para_ia(n, "y la segunda")
        self.assertEqual([m["content"] for m in hilo], ["pedido 2", "respuesta 2"])
        self.assertEqual(nota, "")

    def test_sin_hora_cuenta_como_de_ahora(self):
        n = falso(historial=pareja(1), horas=[])
        self.assertEqual(len(nucleo_mod.Nucleo._hilo_para_ia(n, "hola")[0]), 2)

    def test_tras_reiniciar(self):
        archivo = pathlib.Path(tempfile.mkdtemp(prefix="mk-")) / "recuerdo.json"
        antes = falso(historial=pareja(1), marcas=[(False, False)])
        GUARDAR(antes, archivo, ahora=time.time() - 2 * 3600)   # hace 2 horas
        nuevo = falso()
        recuerdo.restaurar(nuevo, archivo, ahora=time.time())
        self.assertEqual(len(nuevo.historial), 2, "vuelve (para el «¿sigo?» y lo que tiene delante)")
        self.assertEqual(nucleo_mod.Nucleo._hilo_para_ia(nuevo, "qué tiempo hace")[0], [], "pero no va a la IA")
        self.assertEqual(nucleo_mod.Nucleo._hilo_para_ia(nuevo, "qué tiempo hace")[1], "", "ni en una línea")
        # hay algo a medias: sí va
        nuevo.lo_de_antes = {"tipo": "datos"}
        self.assertEqual(len(nucleo_mod.Nucleo._hilo_para_ia(nuevo, "para Pedro")[0]), 2)
        nuevo.lo_de_antes = None
        # «sigue con lo de antes»: va, y desde ahí es de ahora
        self.assertEqual(len(nucleo_mod.Nucleo._hilo_para_ia(nuevo, "sigue con lo de antes")[0]), 2)
        self.assertEqual(len(nucleo_mod.Nucleo._hilo_para_ia(nuevo, "y ábrelo")[0]), 2)

    def test_tras_reiniciar_reciente_si_va(self):
        archivo = pathlib.Path(tempfile.mkdtemp(prefix="mk-")) / "recuerdo.json"
        GUARDAR(falso(historial=pareja(1), marcas=[(False, False)]), archivo, ahora=time.time() - 10 * 60)
        nuevo = falso()
        recuerdo.restaurar(nuevo, archivo)
        self.assertEqual(len(nucleo_mod.Nucleo._hilo_para_ia(nuevo, "y ábrelo")[0]), 2, "un corte de luz: sigue")

    def test_si_a_seguir_lo_trae_a_ahora(self):
        n = falso(historial=pareja(1), horas=[time.time() - 3 * 3600], ia_pregunta="", ia_pregunto=0.0)
        n.de_antes = list(n.historial)
        recuerdo.seguir(n, {"tipo": "datos", "pregunta": "¿A nombre de quién va?"})
        self.assertEqual(len(nucleo_mod.Nucleo._hilo_para_ia(n, "a nombre de Pedro")[0]), 2)

    def test_olvidar_borra_las_horas(self):
        n = falso(historial=pareja(1), horas=[time.time()], ia_pregunta="", ia_pregunto=0.0, _dichos=[],
                  vistas_antes=[])
        with mock.patch.object(recuerdo, "borrar", lambda *a: None):
            recuerdo.olvidar(n)
        self.assertEqual(n.horas, [])


class Partir(unittest.TestCase):
    def test_el_ejemplo_de_jc(self):
        self.assertEqual(rapido.ordenes(JC), ["pon una alarma de 1 minuto", "agrega leche al mercado",
                                             "anota un gasto de 20 mil en taxi"])
        m = rapido.mixtas(JC)
        self.assertEqual([o[1:3] if o else None for _, o in m],
                         [("sistema", "temporizador"), None, ("secretaria", "gasto")])

    def test_todo_o_nada_no_es_mixta(self):
        self.assertIsNone(rapido.mixtas("Pon una alarma a las 7, anota pan en la lista y apunta 20 mil de taxi"))
        self.assertIsNone(rapido.mixtas("escribe un poema sobre el mar"))
        self.assertIsNone(rapido.mixtas("activa modo conversación"))

    def test_cada_orden_elige_sus_herramientas(self):
        t = "busca recetas de arepas, pon el volumen al 30 y envía un correo a Ana"
        vistas = enrutador.por_partes(rapido.ordenes(t))
        for v in ("web", "pantalla_sonido", "comunicar", "markai"):
            self.assertIn(v, vistas)
        self.assertEqual(enrutador.por_partes(["qué hora es"]), enrutador.elegir("qué hora es"))


class EnElNucleo(Base):
    async def asyncSetUp(self):
        secretaria.RUTA.unlink(missing_ok=True)
        perfil._ruta().unlink(missing_ok=True)
        await super().asyncSetUp()

    async def final(self, espera=8.0):
        return await self.cara.esperar(
            lambda m: m["tipo"] == "tarjeta" and m["clase"] not in ("pregunta", "progreso"), espera)

    async def test_modo_inventado_no_se_dice_hecho(self):
        self.ia.guion = []
        self.ia.texto = "Modo conversación activado."
        await self.cara.pedir("Markai, activa el modo fiesta")
        m = await self.final()
        self.assertEqual(m["texto"], "Eso no lo sé hacer todavía.")

    async def test_mixta_lo_cotidiano_por_codigo_y_el_resto_a_la_ia(self):
        llamada = {"nombre": "secretaria", "args": {"accion": "lista_agregar", "lista": "mercado", "cosas": "leche"}}
        self.ia.guion = ["herramienta:" + json.dumps(llamada)]
        self.ia.texto = "Listo: alarma de 1 minuto, leche en el mercado y $20.000 de taxi."
        await self.cara.pedir(JC)
        m = await self.final()
        self.assertEqual(m["texto"], "Listo: alarma de 1 minuto, leche en el mercado y $20.000 de taxi.")
        self.assertEqual(len(self.brazo.hechas("sistema.temporizador")), 1, "la alarma, por código")
        self.assertEqual([c["monto"] for c in secretaria.Libreta().leer()["cuentas"]], [20000], "el gasto, por código")
        self.assertEqual(secretaria.Libreta().leer()["listas"].get("mercado"), ["leche"], "la leche, por la IA")
        pedido = self.ia.pedidos[0]["cuerpo"]["messages"][-1]["content"]
        self.assertTrue(pedido.startswith("agrega leche al mercado\n\n(Ya hecho: Listo:"), pedido)
        self.assertNotIn("alarma de 1 minuto y", pedido.split("(Ya hecho")[0], "a la IA solo lo que falta")

    async def test_varios_si_una_falla_siguen_las_demas(self):
        reales = self.nucleo._accion

        async def accion(herramienta, accion, args, *a, **k):
            if (herramienta, accion) == ("secretaria", "lista_agregar"):
                return "fallo", "No pude abrir tu lista."
            return await reales(herramienta, accion, args, *a, **k)
        self.nucleo._accion = accion
        await self.cara.pedir("Pon una alarma a las 7, anota pan en la lista y apunta 20 mil de taxi")
        m = await self.final()
        self.assertEqual(m["clase"], "aviso", m)
        self.assertIn("No pude abrir tu lista.", m["texto"])
        self.assertIn("$20.000 de taxi", m["texto"], "lo de detrás de lo que falló también se hizo")
        self.assertLess(m["texto"].index("alarma"), m["texto"].index("taxi"), "en el orden en que lo pidió")
        self.assertEqual(len(self.brazo.hechas("sistema.recordatorio")), 1)


class GeminiPrimeroElGrande(unittest.TestCase):
    def test_orden(self):
        g = next(p for p in puente_mod.POR_DEFECTO if p["nombre"] == "gemini")
        prov = puente_mod.Proveedor(g["nombre"], g["url"], g["modelos"], llave=g["llave"], entrena=True)
        self.assertEqual(prov.modelos_para()[0], "gemini-3.6-flash")
        self.assertIn("gemini-3.5-flash-lite", prov.modelos_para()[1:], "el lite, de reserva")
        groq = next(p for p in puente_mod.POR_DEFECTO if p["nombre"] == "groq")
        prov = puente_mod.Proveedor(groq["nombre"], groq["url"], groq["modelos"], llave=groq["llave"])
        self.assertEqual(prov.modelos_para(), groq["modelos"], "Groq, como estaba")

    def test_sin_cupo_el_grande_sigue_el_lite(self):
        from prueba_puente import llaves, nube, texto, todo

        async def probar():
            s = dobles.ServidorIA("ok", texto="Desde el lite.").arrancar()
            try:
                s.guion = ["429"]
                p = puente_mod.Puente([nube("gemini", s, modelos=["gemini-3.5-flash-lite", "gemini-3.6-flash"],
                                            entrena=True)], leer_llave=llaves)
                eventos = await todo(p)
                return [x["cuerpo"]["model"] for x in s.pedidos], texto(eventos)
            finally:
                s.parar()
        modelos, dicho = asyncio.run(probar())
        self.assertEqual(modelos, ["gemini-3.6-flash", "gemini-3.5-flash-lite"])
        self.assertEqual(dicho, "Desde el lite.")


if __name__ == "__main__":
    unittest.main()
