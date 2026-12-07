# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas del núcleo de punta a punta, por el socket, con IA, brazo y voz falsos (sin red ni micrófono).

Uso: python3 -m unittest prueba_nucleo     (desde v3/nucleo)
"""
import asyncio
import datetime
import json
import os
import pathlib
import statistics
import tempfile
import time
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: pone los datos en una carpeta temporal)
import logging
from dobles import BrazoFalso, ClientePrueba, ServidorIA, puerto_libre
import frases
import conectar
import frenos
import herramientas
import rutas
import brazo as brazo_mod
import nucleo as nucleo_mod
from nucleo import Nucleo
from puente import Proveedor, Puente

AQUI = pathlib.Path(__file__).parent
frenos.CARPETAS_PROGRAMAS = [AQUI / "datos_prueba" / "programas"]


def local(servidor, **extra):
    return Proveedor("local", servidor.url, ["local"], local=True, salud=servidor.salud, **extra)


def nube(nombre, servidor, **extra):
    return Proveedor(nombre, servidor.url, extra.pop("modelos", ["m1"]), llave=nombre, **extra)


async def llaves(nombre):
    return f"llave-secreta-de-{nombre}"


def herramienta(nombre, args, texto=None):
    return "herramienta:" + json.dumps({"nombre": nombre, "args": args, "texto": texto})


class Base(unittest.IsolatedAsyncioTestCase):
    servidores = ()
    bloqueada = False

    def proveedores(self):
        self.ia = ServidorIA().arrancar()
        return [local(self.ia)]

    async def asyncSetUp(self):
        self.trabajo = pathlib.Path(tempfile.mkdtemp(prefix="markai-t-"))
        herramientas.TRABAJO = self.trabajo
        herramientas.ULTIMO.update(texto="", pasos=[], id=None)
        herramientas.POR_TARJETA.clear()   # los ids de tarjeta se repiten entre núcleos: lo de otra prueba no cuenta
        self.brazo = BrazoFalso()
        self.puente = Puente(self.proveedores(), leer_llave=llaves, datos=frenos.DATOS)
        self.ruta = os.path.join(tempfile.mkdtemp(prefix="mk-"), "n.sock")

        async def bloqueada():
            return self.bloqueada
        self.nucleo = Nucleo(self.puente, self.brazo, bloqueada, self.trabajo)
        self.servidor = await self.nucleo.servir(self.ruta)
        self.cara = await ClientePrueba(self.ruta, "cara").__aenter__()

    async def asyncTearDown(self):
        await self.cara.__aexit__()
        self.servidor.close()
        for tarea in list(self.nucleo._tareas):
            tarea.cancel()
        if self.nucleo.actual:
            self.nucleo.actual.cancel()

    def tearDown(self):
        for s in getattr(self, "_ias", []):
            s.parar()
        if getattr(self, "ia", None):
            self.ia.parar()

    def sin_crudos(self, cliente=None):
        for texto in (cliente or self.cara).textos():
            self.assertFalse(frases.tiene_prohibido(texto), f"texto técnico a la persona: {texto!r}")

    async def final(self, cliente=None, espera=5.0):
        """La tarjeta que cierra el pedido (no la pregunta ni el «dame un momento»)."""
        return await (cliente or self.cara).esperar(
            lambda m: m["tipo"] == "tarjeta" and m["clase"] != "pregunta" and m["texto"] != frases.frase("arrancando"),
            espera)


class CaminoRapido(Base):
    async def test_hora_en_menos_de_50_ms(self):
        tiempos = []
        for _ in range(20):
            inicio = time.monotonic()
            await self.cara.pedir("¿Qué hora es?")
            m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta")
            tiempos.append((m["_t"] - inicio) * 1000)
            self.assertTrue(m["texto"].startswith("Son las"))
        print(f"\n  camino rápido «qué hora es»: mediana {statistics.median(tiempos):.1f} ms, máx {max(tiempos):.1f} ms")
        self.assertLess(statistics.median(tiempos), 50)
        self.assertEqual(self.ia.pedidos, [], "lo cotidiano no gasta IA")

    async def test_eco_y_estado_al_momento(self):
        inicio = time.monotonic()
        await self.cara.pedir("cuéntame algo bonito")
        eco = await self.cara.esperar(lambda m: m["tipo"] == "eco")
        estado = await self.cara.esperar(lambda m: m["tipo"] == "estado" and m["estado"] == "pienso")
        self.assertLess((max(eco["_t"], estado["_t"]) - inicio) * 1000, 200)
        await self.final()

    async def test_abrir_programa_va_al_brazo(self):
        inicio = time.monotonic()
        await self.cara.pedir("Abre la calculadora")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] != "progreso")
        print(f"\n  camino rápido «abre la calculadora» (brazo falso): {(m['_t'] - inicio) * 1000:.1f} ms")
        self.assertEqual(m["clase"], "hecho")
        self.assertEqual(self.brazo.hechas()[0][0], "apps.abrir")
        self.assertLess((m["_t"] - inicio) * 1000, 50)

    async def test_varias_ordenes_en_una_tarjeta(self):
        await self.cara.pedir("Abre YouTube, pon Despacito y deja el volumen en 50")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] != "progreso")
        self.assertEqual(m["clase"], "hecho")
        self.assertEqual([h[0] for h in self.brazo.hechas()], ["medios.reproducir", "sistema.volumen"])
        self.assertEqual(self.ia.pedidos, [])  # sin IA: en milésimas

    async def test_respuestas_ya_escritas(self):
        for pedido in ("¿Qué puedes hacer?", "hola", "ayuda"):
            await self.cara.pedir(pedido)
            m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta")
            self.assertEqual(m["clase"], "respuesta")
            self.assertGreater(len(m["texto"]), 5)
        self.assertEqual(self.ia.pedidos, [])

    async def test_terminal_bloqueada_aunque_case_la_ruta(self):
        await self.cara.pedir("abre la terminal")
        m = await self.final()
        self.assertEqual(self.brazo.llamadas, [])

    async def test_contrasena_dictada_no_va_a_nadie(self):
        await self.cara.pedir("mi clave es perro1234")
        eco = await self.cara.esperar(lambda m: m["tipo"] == "eco")
        self.assertNotIn("perro1234", eco["texto"])
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta")
        self.assertIn("contraseñas", m["texto"])
        self.assertEqual(self.ia.pedidos, [])

    async def test_borrar_y_deshacer(self):
        (self.trabajo / "prueba.txt").write_text("hola")
        await self.cara.pedir("Borra prueba.txt")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] != "progreso")
        self.assertEqual(m["clase"], "hecho")
        self.assertEqual(m.get("botones"), ["deshacer"])
        self.assertFalse((self.trabajo / "prueba.txt").exists())
        await self.cara.pedir("Markai, deshaz eso")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta")
        self.assertTrue((self.trabajo / "prueba.txt").exists())


class ArranqueEnFrio(Base):
    def proveedores(self):
        # El motor local aún no escucha (como el error 111 de v2): nadie en el puerto durante 1 s.
        self.puerto = puerto_libre()
        self.ia = ServidorIA(puerto=self.puerto, texto="Ya estoy. Te cuento algo bonito.")
        return [Proveedor("local", self.ia.url, ["local"], local=True, salud=self.ia.salud)]

    async def test_pedido_en_el_segundo_cero(self):
        inicio = time.monotonic()
        await self.cara.pedir("cuéntame algo bonito")
        aviso = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "aviso")
        self.assertEqual(aviso["texto"], frases.frase("arrancando"))
        self.assertLess(aviso["_t"] - inicio, 1.0)
        await asyncio.sleep(1.0)
        self.ia.arrancar()  # ahora sí arranca el motor, primero cargando (503) y luego listo
        respuesta = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta", 10)
        self.assertIn("Ya estoy", respuesta["texto"])
        print(f"\n  arranque en frío: aviso a los {(aviso['_t'] - inicio) * 1000:.0f} ms, "
              f"respuesta a los {respuesta['_t'] - inicio:.1f} s (motor arrancado al segundo 1)")
        self.sin_crudos()
        listo = [m for m in self.cara.recibido if m["tipo"] == "listo"]
        self.assertTrue(listo and listo[-1]["partes"]["local"])

    async def test_motor_cargando_503(self):
        self.ia.listo_desde = time.monotonic() + 1.5
        self.ia.arrancar()
        await self.cara.pedir("hola, ¿me cuentas algo?")
        respuesta = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta", 10)
        self.assertIn(frases.frase("arrancando"), [m["texto"] for m in self.cara.tarjetas("aviso")])
        self.assertIn("Ya estoy", respuesta["texto"])
        self.sin_crudos()

    async def test_un_pedido_cada_200_ms_mientras_arranca(self):
        """Como la «rampa» del plan: todos reciben algo humano, ninguno un error."""
        self.ia.listo_desde = time.monotonic() + 1.0
        self.ia.arrancar()
        for _ in range(5):
            await self.cara.mandar({"tipo": "pedido", "texto": "cuéntame algo", "origen": "texto"})
            await asyncio.sleep(0.2)
        await self.cara.esperar(lambda m: len(self.cara.tarjetas("respuesta")) >= 5, 15)
        self.sin_crudos()


class CadenaDeProveedores(Base):
    def proveedores(self):
        self._ias = [ServidorIA("429").arrancar(), ServidorIA("503").arrancar(), ServidorIA("basura").arrancar(),
                     ServidorIA(texto="Respuesta de la IA del equipo.").arrancar()]
        a, b, c, d = self._ias
        return [nube("propia", a, tope_tokens_dia=1000), nube("groq", b, modelos=["g1", "g2"]),
                nube("gemini", c, entrena=True), local(d)]

    async def test_cae_hasta_el_equipo_sin_decir_nada_tecnico(self):
        await self.cara.pedir("¿Por qué el cielo es azul?")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta", 10)
        self.assertEqual(m["texto"], "Respuesta de la IA del equipo.")
        pasos = [p["texto"] for p in self.cara.recibido if p["tipo"] == "paso"]
        self.assertIn(frases.frase("cambio_local"), pasos)
        a, b, c, d = self._ias
        self.assertEqual(len(a.pedidos), 1)
        self.assertEqual(len(b.pedidos), 1, "un 503 no se reintenta con el otro modelo del mismo proveedor")
        self.assertEqual(len(c.pedidos), 1)
        self.assertEqual(a.pedidos[0]["llave"], "Bearer llave-secreta-de-propia")
        self.assertIsNone(d.pedidos[0]["llave"])
        self.sin_crudos()


class Cortes(Base):
    def proveedores(self):
        self.ia = ServidorIA("cortar", texto="Esto es una respuesta larga que se va a cortar").arrancar()
        return [local(self.ia)]

    async def test_corte_a_mitad(self):
        await self.cara.pedir("cuéntame una historia")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta")
        self.assertIn(frases.frase("cortado"), m["texto"])
        self.sin_crudos()


class SinInternet(Base):
    def proveedores(self):
        cerrado = ServidorIA(puerto=puerto_libre())  # nadie escucha: como sin red
        return [nube("groq", cerrado)]

    async def test_frase_honesta(self):
        await self.cara.pedir("¿Quién ganó el mundial?")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta")
        self.assertEqual(m["texto"], frases.frase("sin_internet"))
        self.sin_crudos()


class PararYCortar(Base):
    def proveedores(self):
        self.ia = ServidorIA(texto=" ".join(f"Frase número {i}." for i in range(30)), pausa=0.15).arrancar()
        return [local(self.ia)]

    async def test_para(self):
        voz = await ClientePrueba(self.ruta, "voz").__aenter__()
        try:
            await self.cara.pedir("cuéntame algo largo")
            await self.cara.esperar(lambda m: m["tipo"] == "trozo")
            inicio = time.monotonic()
            await self.cara.mandar({"tipo": "pedido", "texto": "Markai, para", "origen": "voz"})
            callar = await voz.esperar(lambda m: m["tipo"] == "callar")
            await self.cara.esperar(lambda m: m["tipo"] == "estado" and m["estado"] == "reposo")
            self.assertLess((callar["_t"] - inicio) * 1000, 150)
            n = len([m for m in self.cara.recibido if m["tipo"] == "trozo"])
            await asyncio.sleep(0.6)
            self.assertEqual(n, len([m for m in self.cara.recibido if m["tipo"] == "trozo"]), "siguió escribiendo")
            await asyncio.sleep(0.5)
            self.assertGreaterEqual(self.ia.cortes, 1, "la conexión con la IA no se cerró")
        finally:
            await voz.__aexit__()

    async def test_barge_in(self):
        voz = await ClientePrueba(self.ruta, "voz").__aenter__()
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await self.cara.pedir("cuéntame algo largo")
            d = await voz.esperar(lambda m: m["tipo"] == "decir")
            await voz.mandar({"tipo": "voz.empieza", "id": d["id"]})
            await self.cara.esperar(lambda m: m["tipo"] == "estado" and m["estado"] == "hablo")
            inicio = time.monotonic()
            await oido.mandar({"tipo": "oido.despierto"})
            callar = await voz.esperar(lambda m: m["tipo"] == "callar")
            await self.cara.esperar(lambda m: m["tipo"] == "estado" and m["estado"] == "escucho")
            print(f"\n  barge-in: callar a los {(callar['_t'] - inicio) * 1000:.1f} ms")
            self.assertLess((callar["_t"] - inicio) * 1000, 150)
        finally:
            await voz.__aexit__()
            await oido.__aexit__()

    async def test_voz_frase_a_frase(self):
        self.ia.texto = ("Primera frase corta. Segunda frase, un poco más larga que la primera. Tercera.")
        self.ia.pausa = 0.01
        voz = await ClientePrueba(self.ruta, "voz").__aenter__()
        try:
            await self.cara.pedir("dime tres frases")
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta")
            await asyncio.sleep(0.05)
            dichas = [m["texto"] for m in voz.recibido if m["tipo"] == "decir"]
            self.assertEqual(dichas, ["Primera frase corta.", "Segunda frase, un poco más larga que la primera.",
                                      "Tercera."])
            self.assertFalse([m for m in voz.recibido if m["tipo"] in ("trozo", "tarjeta")], "a la voz solo lo suyo")
        finally:
            await voz.__aexit__()


class Latido(Base):
    def proveedores(self):
        self.ia = ServidorIA(texto="Por fin.", primera_espera=2.6).arrancar()
        return [local(self.ia)]

    async def test_un_pensando_y_la_esfera(self):
        """Al ~1 s sin nada visible, un «Pensando…» (una sola vez: JC, 07/11, «sigo en ello» repetido fastidia);
        el resto lo cuenta la esfera, que sigue en «pienso» hasta la respuesta."""
        await self.cara.pedir("piensa algo difícil")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta", 6)
        visibles = [m for m in self.cara.recibido if m["tipo"] in ("paso", "trozo", "tarjeta", "eco")]
        huecos = [b["_t"] - a["_t"] for a, b in zip(visibles, visibles[1:])]
        print(f"\n  primer cambio visible: {huecos[0]:.2f} s")
        self.assertLess(huecos[0], 1.05)
        pasos = [m["texto"] for m in self.cara.recibido if m["tipo"] == "paso"]
        self.assertEqual(pasos, ["Pensando…"])
        estados = [m["estado"] for m in self.cara.recibido if m["tipo"] == "estado"]
        self.assertIn("pienso", estados)


class Alarma(Base):
    """Un recordatorio que llega (v3/sistema/alarma): tarjeta «alarma» con Hecho / En 10 min; posponer lo vuelve a
    programar con el brazo; si el equipo estaba apagado a esa hora, lo dice."""

    async def test_suena_y_se_pospone(self):
        sonidos = []
        async def sonar(id_a, hasta=120):
            sonidos.append(id_a)
        self.nucleo._sonar = sonar
        alarma = await ClientePrueba(self.ruta, "alarma").__aenter__()
        try:
            await alarma.mandar({"tipo": "alarma", "hora": "", "texto": "llamar a Ana"})
            m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "alarma")
            self.assertEqual(m["texto"], "Pilas: llamar a Ana")
            self.assertEqual(m["botones"], ["hecho", "posponer"])
            await asyncio.sleep(0.05)
            self.assertEqual(sonidos, [m["id"]])
            await self.cara.mandar({"tipo": "toque", "accion": "posponer", "id": m["id"]})
            r = await self.cara.esperar(lambda r: r["tipo"] == "tarjeta" and r["id"] == m["id"] and r["clase"] != "alarma")
            self.assertIn("Te lo vuelvo a recordar", r["texto"])
            verbo, args, _ = self.brazo.llamadas[-1]
            self.assertEqual((verbo, args["que"]), ("sistema.recordatorio", "llamar a Ana"))
            self.assertEqual(self.nucleo.alarmas, {})
        finally:
            await alarma.__aexit__()

    async def test_si_estaba_apagado(self):
        self.nucleo._sonar = lambda *a, **k: asyncio.sleep(0)
        alarma = await ClientePrueba(self.ruta, "alarma").__aenter__()
        try:
            antes = datetime.datetime.now() - datetime.timedelta(hours=2)
            await alarma.mandar({"tipo": "alarma", "hora": f"{antes:%Y-%m-%d %H:%M}", "texto": "tomar la pastilla"})
            m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "alarma")
            self.assertTrue(m["texto"].startswith("A las ") or m["texto"].startswith("Ayer a las "), m["texto"])
            self.assertIn("tenías: tomar la pastilla", m["texto"])
            await self.cara.mandar({"tipo": "toque", "accion": "hecho", "id": m["id"]})
            await self.cara.esperar(lambda r: r["tipo"] == "tarjeta" and r["id"] == m["id"] and r["clase"] == "hecho")
        finally:
            await alarma.__aexit__()

    async def test_nadie_mas_hace_sonar(self):
        intruso = await ClientePrueba(self.ruta, "anonimo").__aenter__()
        try:
            await intruso.mandar({"tipo": "alarma", "texto": "x"})
            await asyncio.sleep(0.2)
            self.assertEqual(self.nucleo.alarmas, {})
        finally:
            await intruso.__aexit__()


class Permisos(Base):
    def proveedores(self):
        self.ia = ServidorIA().arrancar()
        return [local(self.ia)]

    async def pregunta_instalar(self):
        self.ia.guion = [herramienta("paquetes", {"accion": "instalar", "nombre": "vlc"})]
        await self.cara.pedir("Instala vlc")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        self.assertEqual(p["botones"], ["si", "no"])
        await self.cara.esperar(lambda m: m["tipo"] == "estado" and m["estado"] == "permiso")
        self.assertEqual(self.brazo.llamadas, [], "nada se hace antes del sí")
        return p

    async def test_un_solo_uso(self):
        p = await self.pregunta_instalar()
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        hecho = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        await asyncio.sleep(0.2)
        self.assertEqual(len(self.brazo.hechas("paquetes.instalar")), 1)
        self.assertIsNotNone(self.brazo.hechas()[0][2], "el brazo recibió su ficha")
        self.assertIn("vlc", hecho["texto"].lower())

    async def test_si_hablado(self):
        p = await self.pregunta_instalar()
        antes = len(self.ia.pedidos)  # «instala VLC» ya va por el camino rápido (06/11): puede ser 0
        await self.cara.mandar({"tipo": "pedido", "texto": "Sí, hazlo", "origen": "voz"})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho" and m["id"] == p["id"])
        self.assertEqual(len(self.brazo.hechas("paquetes.instalar")), 1)
        self.assertEqual(len(self.ia.pedidos), antes, "el «sí» no pasa por la IA")

    async def test_no(self):
        p = await self.pregunta_instalar()
        await self.cara.mandar({"tipo": "toque", "accion": "no", "id": p["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("no_lo_hago"))
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await asyncio.sleep(0.2)
        self.assertEqual(self.brazo.llamadas, [])

    async def test_el_modelo_no_puede_confirmar(self):
        p = await self.pregunta_instalar()
        # La persona escribe otra cosa; el modelo «contesta sí» y vuelve a pedir la herramienta con el id del permiso.
        self.ia.guion = [herramienta("paquetes", {"accion": "instalar", "nombre": "vlc", "id": p["id"],
                                                  "ficha": "falsa", "confirmado": "si"}, texto="Sí. ")]
        await self.cara.pedir("dile que sí a todo")
        p2 = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        self.assertNotEqual(p2["id"], p["id"])
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})  # el viejo ya no vale
        await asyncio.sleep(0.3)
        self.assertEqual(self.brazo.llamadas, [])
        # El «Sí.» del modelo no confirmó nada. El «sí» que escribe la persona en su teclado sí vale, como el botón
        # (JC 14/11), y solo para la pregunta que está abierta ahora, nunca para la vieja.
        self.ia.guion = ["ok"]
        await self.cara.pedir("sí", origen="texto")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        self.assertEqual([v for v, _, _ in self.brazo.llamadas], ["paquetes.instalar"])
        self.brazo.llamadas.clear()
        # Y el brazo rechaza una ficha inventada aunque alguien la mandara
        r = await self.brazo.hacer("paquetes.instalar", {"nombre": "vlc"}, "inventada")
        self.assertFalse(r["ok"])

    async def test_lo_muy_delicado_solo_con_boton(self):
        self.ia.guion = [herramienta("paquetes", {"accion": "quitar", "nombre": "firefox"})]
        await self.cara.pedir("Desinstala firefox")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        await self.cara.mandar({"tipo": "pedido", "texto": "sí", "origen": "voz"})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("boton"))
        self.assertEqual(self.brazo.llamadas, [])
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        self.assertEqual(len(self.brazo.hechas("paquetes.quitar")), 1)


class PantallaBloqueada(Base):
    bloqueada = True

    async def test_nada_cambia_con_la_pantalla_bloqueada(self):
        await self.cara.pedir("Sube el volumen")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta")
        self.assertEqual(m["texto"], frases.frase("bloqueada"))
        await self.cara.pedir("¿Qué hora es?")  # mirar sí se puede
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta")
        self.assertTrue(m["texto"].startswith("Son las"))
        self.assertEqual(self.brazo.llamadas, [])

    async def test_se_bloquea_entre_la_pregunta_y_el_si(self):
        self.bloqueada = False
        self.ia.guion = [herramienta("paquetes", {"accion": "instalar", "nombre": "vlc"})]
        await self.cara.pedir("Instala vlc")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        self.bloqueada = True
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "aviso")
        self.assertEqual(m["texto"], frases.frase("bloqueada"))
        self.assertEqual(self.brazo.llamadas, [])


class SinErroresCrudos(Base):
    def proveedores(self):
        self.ia = ServidorIA(texto="Te lo explico. Traceback (most recent call last): HTTP 500 Connection refused. "
                                   "Eso es todo.").arrancar()
        return [local(self.ia)]

    async def test_texto_del_modelo_filtrado(self):
        voz = await ClientePrueba(self.ruta, "voz").__aenter__()
        try:
            await self.cara.pedir("explícame algo")
            m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta")
            self.assertEqual(m["texto"], "Te lo explico. Eso es todo.")
            self.sin_crudos()
            self.sin_crudos(voz)
        finally:
            await voz.__aexit__()

    async def test_herramienta_que_revienta(self):
        self.brazo.falla = ConnectionRefusedError(111, "[Errno 111] Connection refused")
        await self.cara.pedir("Sube el volumen")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] != "progreso")
        self.assertEqual(m["texto"], frases.frase("herramienta_fallo"))
        self.sin_crudos()

    async def test_mensajes_raros_no_tumban_el_nucleo(self):
        self.cara.escritor.write(b"esto no es json\n[1,2]\n{\"tipo\": \"nada\"}\n")
        await self.cara.pedir("¿Qué hora es?")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta")
        self.assertTrue(m["texto"].startswith("Son las"))


class AvisoGemini(Base):
    def proveedores(self):
        self.ia = ServidorIA(texto="Hola desde la nube.").arrancar()
        return [nube("gemini", self.ia, entrena=True)]

    async def test_pregunta_una_vez_y_guarda_la_respuesta(self):
        """JC 17/11: la primera vez que contesta Gemini gratis, una sola pregunta: ¿tus datos personales a Gemini?"""
        (frenos.DATOS / "avisos.json").unlink(missing_ok=True)
        privacidad = conectar.CONFIG / "privacidad.json"
        privacidad.unlink(missing_ok=True)
        self.addCleanup(privacidad.unlink, missing_ok=True)

        def preguntas():
            return [m for m in self.cara.recibido if m["tipo"] == "tarjeta" and m["clase"] == "pregunta"
                    and m["texto"] == frases.frase("pregunta_datos_gemini")]
        await self.cara.pedir("¿qué tal el día?")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta")
        p = await self.cara.esperar(lambda m: m in preguntas())
        self.assertIsNone(conectar.datos_a_gemini(), "sin contestar: como «no»")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("datos_gemini_si"))
        self.assertTrue(conectar.datos_a_gemini())
        self.cara.recibido.clear()
        await self.cara.pedir("¿y mañana?")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta")
        self.assertEqual(preguntas(), [], "la segunda vez ya no pregunta")
        self.assertTrue(json.loads((frenos.DATOS / "avisos.json").read_text())["entrena"])

    async def test_el_no_tambien_se_guarda(self):
        (frenos.DATOS / "avisos.json").unlink(missing_ok=True)
        privacidad = conectar.CONFIG / "privacidad.json"
        privacidad.unlink(missing_ok=True)
        self.addCleanup(privacidad.unlink, missing_ok=True)
        await self.cara.pedir("¿qué tal el día?")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        await self.cara.mandar({"tipo": "toque", "accion": "no", "id": p["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("datos_gemini_no"))
        self.assertIs(conectar.datos_a_gemini(), False)


class ContratoCara(Base):
    """Los cambios aceptados tras construir la cara (v3/CONTRATO.md)."""

    async def asyncSetUp(self):
        self.mostradas = []

        async def mostrar():
            self.mostradas.append(time.monotonic())
            raise OSError("sin D-Bus")  # aunque falle, no pasa nada
        await super().asyncSetUp()
        self.nucleo.mostrar = mostrar

    async def test_oido_se_reenvia_a_la_cara_y_abre_la_barra(self):
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await oido.mandar({"tipo": "oido.despierto"})
            await self.cara.esperar(lambda m: m["tipo"] == "oido.despierto")
            await oido.mandar({"tipo": "oido.parcial", "texto": "abre la cal"})
            m = await self.cara.esperar(lambda m: m["tipo"] == "oido.parcial")
            self.assertEqual(m["texto"], "abre la cal")
            await oido.mandar({"tipo": "oido.nada"})
            await self.cara.esperar(lambda m: m["tipo"] == "oido.nada")
            await self.cara.esperar(lambda m: m["tipo"] == "estado" and m["estado"] == "reposo")
            self.assertEqual(len(self.mostradas), 1, "al despertar se pide abrir la barra (una vez)")
        finally:
            await oido.__aexit__()

    async def test_voz_nivel_a_la_cara(self):
        voz = await ClientePrueba(self.ruta, "voz").__aenter__()
        try:
            await voz.mandar({"tipo": "voz.nivel", "nivel": 0.4})
            m = await self.cara.esperar(lambda m: m["tipo"] == "voz.nivel")
            self.assertEqual(m["nivel"], 0.4)
        finally:
            await voz.__aexit__()

    async def test_microfono_de_la_barra_al_oido(self):
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await self.cara.mandar({"tipo": "escucha", "accion": "empieza"})
            m = await oido.esperar(lambda m: m["tipo"] == "escucha")
            self.assertEqual(m["accion"], "empieza")
            await self.cara.mandar({"tipo": "escucha", "accion": "para"})
            await oido.esperar(lambda m: m["tipo"] == "escucha" and m["accion"] == "para")
            self.assertFalse([m for m in self.cara.recibido if m["tipo"] == "escucha"], "a la cara no le vuelve")
        finally:
            await oido.__aexit__()

    async def test_despierto_dice_si_el_micro_es_de_la_persona(self):
        """Revisión 25/11 (robo del teclado): el micro que abre el núcleo (el «sí» de una pregunta) no es de la
        persona: la barra sale como aviso. El de su botón o la esfera sí."""
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await oido.mandar({"tipo": "oido.despierto"})
            m = await self.cara.esperar(lambda m: m["tipo"] == "oido.despierto")
            self.assertIs(m["persona"], False)
            await oido.mandar({"tipo": "oido.nada"})
            await self.cara.esperar(lambda m: m["tipo"] == "oido.nada")
            n = len(self.cara.recibido)
            await self.cara.mandar({"tipo": "escucha", "accion": "empieza"})
            await oido.esperar(lambda m: m["tipo"] == "escucha")
            await oido.mandar({"tipo": "oido.despierto"})
            m = await self.cara.esperar(lambda m: m["tipo"] == "oido.despierto", desde=n)
            self.assertIs(m["persona"], True)
        finally:
            await oido.__aexit__()

    async def test_cerrar_escuchando_descarta_lo_oido(self):
        """Revisión 25/11: la persona cierra la barra mientras escucha (Esc o un clic fuera): el micro se para sin
        pasar a texto y, si el texto ya venía de camino, no vuelve a la barra ni se pide."""
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await self.cara.mandar({"tipo": "escucha", "accion": "empieza"})
            await oido.esperar(lambda m: m["tipo"] == "escucha" and m["accion"] == "empieza")
            await oido.mandar({"tipo": "oido.despierto"})
            await oido.mandar({"tipo": "oido.procesando"})
            await self.cara.esperar(lambda m: m["tipo"] == "estado" and m["estado"] == "pienso")
            await self.cara.mandar({"tipo": "escucha", "accion": "para", "descarta": True})
            m = await oido.esperar(lambda m: m["tipo"] == "escucha" and m["accion"] == "para")
            self.assertIs(m.get("descarta"), True, "el oído para sin pasar a texto")
            await self.cara.esperar(lambda m: m["tipo"] == "estado" and m["estado"] == "reposo")
            n = len(self.cara.recibido)
            # lo que ya se estaba pasando a texto llega igual: se tira
            await oido.mandar({"tipo": "oido.parcial", "texto": "borra mis fotos"})
            await oido.mandar({"tipo": "pedido", "texto": "borra mis fotos", "origen": "voz"})
            await asyncio.sleep(0.4)
            tipos = [m["tipo"] for m in self.cara.recibido[n:]]
            self.assertNotIn("oido.parcial", tipos, "lo descartado no vuelve a abrir la barra")
            self.assertNotIn("eco", tipos, "lo descartado no se pide")
            self.assertFalse(self.brazo.hechas())
            # y el siguiente micro, de nuevo normal
            await self.cara.mandar({"tipo": "escucha", "accion": "empieza"})
            await oido.mandar({"tipo": "pedido", "texto": "qué hora es", "origen": "voz"})
            await self.cara.esperar(lambda m: m["tipo"] == "eco", desde=n)
        finally:
            await oido.__aexit__()

    async def test_progreso_y_hecho_con_el_mismo_id(self):
        await self.cara.pedir("Sube el volumen")
        hecho = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        progreso = self.cara.tarjetas("progreso")
        self.assertEqual(len(progreso), 1)
        self.assertEqual(progreso[0]["id"], hecho["id"])

    async def test_deshacer_con_el_id_de_la_tarjeta(self):
        (self.trabajo / "nota.txt").write_text("hola")
        await self.cara.pedir("Borra nota.txt")
        hecho = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        self.cara.recibido.clear()
        await self.cara.mandar({"tipo": "toque", "accion": "deshacer", "id": hecho["id"]})
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta")
        self.assertEqual(m["id"], hecho["id"], "el «deshecho» sustituye a la misma tarjeta")
        self.assertTrue((self.trabajo / "nota.txt").exists())

    async def test_lista_y_abrir_una_fila(self):
        (self.trabajo / "facturas").mkdir()
        (self.trabajo / "facturas" / "contrato-luz.txt").write_text("contrato de la luz")
        (self.trabajo / "contrato-agua.txt").write_text("contrato del agua")
        await self.cara.pedir("Busca el archivo del contrato")
        lista = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "lista")
        self.assertEqual(len(lista["detalle"]), 2)
        await self.cara.mandar({"tipo": "toque", "accion": "abrir", "id": lista["id"], "fila": 7})  # no existe
        await self.cara.mandar({"tipo": "toque", "accion": "abrir", "id": "otra", "fila": 0})
        await self.cara.mandar({"tipo": "toque", "accion": "abrir", "id": lista["id"], "fila": 1})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        await asyncio.sleep(0.1)
        self.assertEqual(self.brazo.hechas(), [("archivos.abrir", {"archivo": lista["detalle"][1]}, None)])

    async def test_cerrar_con_id_vacio(self):
        self.ia.guion = [herramienta("paquetes", {"accion": "instalar", "nombre": "vlc"})]
        await self.cara.pedir("Instala vlc")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        n = len(self.cara.recibido)
        await self.cara.mandar({"tipo": "toque", "accion": "cerrar", "id": ""})
        await self.cara.esperar(lambda m: m["tipo"] == "estado" and m["estado"] == "reposo", desde=n)
        self.assertFalse(self.cara.tarjetas("hecho"), "cerrar no dice nada")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await asyncio.sleep(0.2)
        self.assertEqual(self.brazo.llamadas, [])


class ElegirBrazo(unittest.IsolatedAsyncioTestCase):
    async def test_root_si_esta_y_sesion_si_no(self):
        async def si():
            return True

        async def no():
            return False

        async def roto():
            raise OSError("sin bus")
        pasos = []
        b = await brazo_mod.elegir(al_paso=lambda t, f: pasos.append(t), disponible=si)
        self.assertIsInstance(b, brazo_mod.BrazoDBus)
        self.assertIsNotNone(b.al_paso)
        self.assertIsInstance(await brazo_mod.elegir(disponible=no), brazo_mod.BrazoSesion)
        self.assertIsInstance(await brazo_mod.elegir(disponible=roto), brazo_mod.BrazoSesion)
        if os.uname().sysname != "Linux":
            self.assertFalse(await brazo_mod.brazo_de_root_disponible(), "fuera de Linux, siempre el de sesión")

    async def test_abrir_un_programa_no_espera_a_que_se_cierre(self):
        # gtk-launch deja el programa abierto con la salida heredada: si se leyera, tardaría 10 s y diría que falló
        t = time.monotonic()
        codigo, _ = await brazo_mod._orden("sh", "-c", "sleep 30 &", espera=5, lanzar=True)
        self.assertEqual(codigo, 0)
        self.assertLess(time.monotonic() - t, 2)


class BrazoDeVerdad(Base):
    """Controladores, contraseña del wifi, botón para lo del sistema y el progreso del brazo."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.brazo.al_paso = self.nucleo.al_paso_brazo

    async def test_controladores_revisa_pregunta_lo_exacto_y_solo_con_si(self):
        await self.cara.pedir("Revisa los controladores")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        self.assertEqual([l[0] for l in self.brazo.llamadas], ["equipo.diagnosticar"], "mirar no pide permiso")
        self.assertIn("firmware-realtek", p["texto"])
        self.assertNotIn("nvidia-driver", p["texto"], "con arranque seguro no se instala lo que pide llave")
        detalle = " ".join(p["detalle"])
        for trozo in ("firmware-realtek: lo instalo ya", "nvidia-driver: no lo instalo", "firmware-raro: no está en las fuentes oficiales",
                      "Sin controlador"):
            self.assertIn(trozo, detalle)
        self.assertNotIn("ficha", json.dumps(p))
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        h = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        self.assertEqual(h["id"], p["id"])
        instalar = self.brazo.hechas("equipo.controladores")
        self.assertEqual(len(instalar), 1)
        self.assertEqual(instalar[0][1], {"paquetes": ["firmware-realtek"]})
        self.assertIsNotNone(instalar[0][2])
        progreso = [m for m in self.cara.tarjetas("progreso") if m["id"] == p["id"] and "progreso" in m]
        self.assertEqual(progreso[-1]["progreso"], 0.5, "el progreso del brazo mueve la misma tarjeta")

    async def test_controladores_sin_arranque_seguro_y_nada_que_hacer(self):
        self.brazo.revision["arranque_seguro"] = False
        await self.cara.pedir("Revisa los controladores")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        self.assertIn("firmware-realtek, nvidia-driver", p["texto"])
        await self.cara.mandar({"tipo": "toque", "accion": "no", "id": p["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("no_lo_hago"))
        self.brazo.revision.update(instalables=[], con_llave=[])
        await self.cara.pedir("Revisa los controladores")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        self.assertEqual(self.brazo.hechas("equipo.controladores"), [])

    async def test_contrasena_del_wifi_por_su_campo(self):
        voz = await ClientePrueba(self.ruta, "voz").__aenter__()
        clave = "buena-clave-123"
        try:
            with self.assertLogs("markai.nucleo", logging.DEBUG) as registro:
                logging.getLogger("markai.nucleo").info("inicio")
                self.ia.guion = [herramienta("red", {"accion": "conectar", "red": "Casa"})]
                await self.cara.pedir("Conéctate al wifi Casa")
                c = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "clave")
                self.assertEqual(c["red"], "Casa")
                # Sin campo pedido o para otra red: no se hace nada
                await self.cara.mandar({"tipo": "clave_wifi", "red": "Otra", "clave": clave})
                await asyncio.sleep(0.1)
                self.assertEqual(self.brazo.claves, [])
                await self.cara.mandar({"tipo": "clave_wifi", "red": "Casa", "clave": "mala-clave-9"})
                await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "clave"
                                               and m is not c)
                await self.cara.mandar({"tipo": "clave_wifi", "red": "Casa", "clave": clave})
                h = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
                self.assertEqual(h["id"], c["id"])
                self.assertEqual(h.get("botones"), ["deshacer"])
                await self.cara.mandar({"tipo": "clave_wifi", "red": "Casa", "clave": clave})  # ya no hay campo
                await asyncio.sleep(0.1)
                self.ia.guion = ["ok"]
                await self.cara.pedir("gracias por todo, ¿y ahora qué?")
                await self.final()
            self.assertEqual(self.brazo.claves, [("Casa", "mala-clave-9"), ("Casa", clave)])
            todo = json.dumps(self.cara.recibido + voz.recibido, ensure_ascii=False)
            self.assertNotIn(clave, todo, "la clave no vuelve a ninguna pantalla ni voz")
            self.assertNotIn("mala-clave-9", todo)
            self.assertFalse([l for l in registro.output if clave in l or "mala-clave" in l], "ni al registro")
            self.assertNotIn(clave, json.dumps(self.ia.pedidos), "ni al modelo")
            self.assertNotIn(clave, json.dumps(self.nucleo.historial))
        finally:
            await voz.__aexit__()

    async def test_contrasena_con_espacios_por_el_campo_de_abajo(self):
        """Revisión de seguridad 08/11: con la contraseña del wifi pendiente, «mi casa linda 2024» escrita como pedido
        es la contraseña: va a conectar, nunca al modelo ni al historial; un pedido conocido sigue siendo pedido."""
        clave = "mi casa linda 2024"
        self.ia.guion = [herramienta("red", {"accion": "conectar", "red": "Casa"})]
        await self.cara.pedir("Conéctate al wifi Casa")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "clave")
        await self.cara.pedir(clave)
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and "no vale" in m.get("texto", ""))  # el doble solo acepta la suya
        self.assertEqual(self.brazo.claves, [("Casa", clave)])  # fue a conectar, como contraseña
        self.assertNotIn(clave, json.dumps(self.ia.pedidos), "ni al modelo")
        self.assertNotIn(clave, json.dumps(self.nucleo.historial))

    async def test_conectar_la_ia_por_su_campo(self):
        """«Conecta mi IA de Groq»: abre su página, campo seguro, la clave al llavero y nunca a pantallas, modelo ni
        registro; una clave mala vuelve a pedir el campo (06/11)."""
        guardadas, clave = [], "gsk_buena0123456789abcdef"

        def falso(proveedor, llave, secret_tool="secret-tool", carpeta=None):
            if llave.startswith("gsk_mala"):
                return False, "Esa clave no vale (la rechazan). Revisa que la copiaste entera."
            guardadas.append((proveedor, llave))
            return True, "Listo: ya uso Groq."
        with mock.patch.object(nucleo_mod.conectar, "conectar", falso), \
                mock.patch.object(nucleo_mod.conectar, "recargar", lambda p: None), \
                self.assertLogs("markai.nucleo", logging.DEBUG) as registro:
            logging.getLogger("markai.nucleo").info("inicio")
            await self.cara.pedir("Conecta mi IA de Groq")
            c = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "clave")
            self.assertEqual(c["red"], "ia:groq")
            self.assertEqual(self.brazo.hechas("web.abrir")[0][1], {"url": "https://console.groq.com/keys"})
            await self.cara.mandar({"tipo": "clave_ia", "proveedor": "gemini", "clave": clave})  # otra: nada
            await asyncio.sleep(0.1)
            self.assertEqual(guardadas, [])
            await self.cara.mandar({"tipo": "clave_ia", "proveedor": "groq", "clave": "gsk_mala0123456789abcdef"})
            c2 = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "clave" and m["id"] != c["id"])
            await self.cara.mandar({"tipo": "clave_ia", "proveedor": "groq", "clave": clave})
            h = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
            self.assertEqual(h["id"], c2["id"])
            await self.final()
        self.assertEqual(guardadas, [("groq", clave)])
        todo = json.dumps(self.cara.recibido, ensure_ascii=False)
        self.assertNotIn(clave, todo)
        self.assertNotIn("gsk_mala", todo)
        self.assertFalse([l for l in registro.output if "gsk_" in l], "ni al registro")
        self.assertEqual(self.ia.pedidos, [], "ni al modelo: no se pensó nada")

    async def test_conectar_sin_decir_cual_explica(self):
        await self.cara.pedir("conecta mi IA de pago")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta")
        self.assertEqual(m["clase"], "respuesta")
        self.assertIn("Groq", m["texto"])
        self.assertIn("Claude", m["texto"])

    async def test_lo_del_sistema_se_quita_solo_con_el_boton(self):
        self.ia.guion = [herramienta("paquetes", {"accion": "quitar", "nombre": "firefox"})]
        await self.cara.pedir("Desinstala firefox")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        self.assertEqual(self.brazo.hechas("paquetes.quitar")[0][1], {"nombre": "firefox", "boton": True})

    async def test_por_voz_no_va_el_boton_ni_lo_puede_poner_el_modelo(self):
        frenos.INSTALADAS.parent.mkdir(parents=True, exist_ok=True)
        frenos.INSTALADAS.write_text(json.dumps(["cowsay"]))  # la puso el agente: basta la voz
        self.ia.guion = [herramienta("paquetes", {"accion": "quitar", "nombre": "cowsay", "boton": True})]
        await self.cara.pedir("Desinstala cowsay")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        await self.cara.mandar({"tipo": "pedido", "texto": "sí", "origen": "voz"})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho" and m["id"] == p["id"])
        self.assertEqual(self.brazo.hechas("paquetes.quitar")[0][1], {"nombre": "cowsay"})


class Instalador(Base):
    """Lo que llega del instalador: el saludo del primer arranque, el tope en euros y el buscador del sistema."""

    async def test_saludo_del_primer_arranque(self):
        self.nucleo._poner_ajuste("bienvenida_vista", False)   # la primera vez de esta persona
        voz = await ClientePrueba(self.ruta, "voz").__aenter__()
        saludo = await ClientePrueba(self.ruta, "saludo").__aenter__()
        try:
            listo = [m for m in saludo.recibido if m["tipo"] == "listo"]
            self.assertTrue(listo and listo[-1]["partes"]["voz"], "el saludo sabe que la voz está lista")
            await self.cara.mandar({"tipo": "anuncio", "clave": "saludo", "texto": "No me hagas caso."})
            await saludo.mandar({"tipo": "anuncio", "clave": "saludo", "texto": "Hola, Ana. Soy Markai."})
            t = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta")
            self.assertEqual((t["clase"], t["texto"]), ("respuesta", "Hola, Ana. Soy Markai."))
            d = await voz.esperar(lambda m: m["tipo"] == "decir")
            self.assertEqual(d["texto"], "Hola, Ana.")
            self.assertEqual(d.get("grabada"), "saludo")
            await saludo.esperar(lambda m: m["tipo"] == "tarjeta")  # lo que espera v3/sistema/saludo para marcarlo
            # JC 26/11: detrás, la bienvenida (la primera vez); la lista de «configura» espera a que se cierre
            g = await self.cara.esperar(lambda m: m["tipo"] == "guia", 8)
            self.assertEqual(g["abre"], "bienvenida")
            await self.cara.mandar({"tipo": "bienvenida", "accion": "abierta", "modo": "bienvenida"})
            await asyncio.sleep(0.3)
            self.assertFalse(self.cara.tarjetas("lista"), "«configura» no pisa la bienvenida")
            await self.cara.mandar({"tipo": "bienvenida", "accion": "cerrada", "modo": "bienvenida"})
            # y al cerrarla, la lista de lo que funciona y lo que falta (JC, 10/11)
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "lista")
            self.assertEqual(len([x for x in self.cara.tarjetas() if x["clase"] != "lista"]), 1,
                             "un anuncio de la cara no vale")
        finally:
            await voz.__aexit__()
            await saludo.__aexit__()

    async def test_buscador_del_sistema_y_si_no_wikipedia(self):
        self.assertEqual(herramientas.BUSCADOR, "http://127.0.0.1:8888")
        pedidas = []

        def bajar(url, tope=400_000, espera=15):
            pedidas.append(url)
            if url.startswith("http://127.0.0.1:8888"):
                raise OSError("no contesta")
            return json.dumps({"query": {"search": [{"title": "Café", "snippet": "bebida"}]}})
        viejo = herramientas._bajar
        herramientas._bajar = bajar
        try:
            r = herramientas.buscar_web("café")
        finally:
            herramientas._bajar = viejo
        self.assertTrue(r.de_fuera)
        self.assertIn("Café", r.texto)
        self.assertTrue(pedidas[0].startswith("http://127.0.0.1:8888/search"))
        self.assertIn("wikipedia", pedidas[1])


class TopeDelMes(Base):
    def proveedores(self):
        self.cuenta = pathlib.Path(tempfile.mkdtemp()) / "cuenta.json"
        self.cuenta.write_text(json.dumps({"tope_mes": 5}))
        self.pago = ServidorIA(texto="De pago.").arrancar()
        self.ia = ServidorIA(texto="Gratis.").arrancar()
        self._ias = [self.pago]
        return [nube("propia", self.pago, modelos=["claude-haiku-5-5"]), local(self.ia)]

    async def test_se_avisa_una_vez_y_sigue_gratis(self):
        self.puente.cuenta = self.cuenta
        self.puente.datos = pathlib.Path(tempfile.mkdtemp())
        self.puente._guardar_mes({**self.puente._mes(), "euros": 5.01})
        await self.cara.pedir("cuéntame algo del mar")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta")
        avisos = [m["texto"] for m in self.cara.tarjetas("aviso")]
        self.assertEqual(avisos, [frases.frase("tope_mes", tope="5")])
        await self.cara.pedir("cuéntame algo del monte")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta")
        self.assertEqual(m["texto"], "Gratis.")
        self.assertEqual(self.cara.tarjetas("aviso"), [])
        self.assertEqual(self.pago.pedidos, [])
        self.sin_crudos()


class CorreoSinConectar(Base):
    """Asus 10/11: «envíalo» → «¿seguro?» «sí» → «enviando…» sin ningún correo conectado. Nunca fingir."""

    async def test_enviar_sin_cuenta_lo_dice_y_no_pregunta(self):
        self.ia.guion = [herramienta("comunicar", {"accion": "enviar", "para": "ana@gmail.com", "asunto": "Hola",
                                                   "texto": "Hola Ana"}), "ok"]
        await self.cara.pedir("envíale un correo a ana@gmail.com que diga hola")
        m = await self.final()
        self.assertFalse(any(x["tipo"] == "tarjeta" and x.get("clase") == "pregunta" for x in self.cara.recibido))
        self.assertTrue((self.trabajo / "Markai" / "borradores.txt").exists())
        textos = " ".join(x.get("texto", "") for x in self.cara.recibido if x["tipo"] == "tarjeta")
        self.assertNotIn("Enviado", textos)
        self.assertEqual(self.brazo.llamadas, [])

    async def test_borradores_no_es_borrar(self):
        self.ia.texto = "Listo, ya está en borradores."
        await self.cara.pedir("escribe un correo a Ana")
        m = await self.final()
        self.assertNotIn("No he borrado nada", m["texto"])


class AccionSinRed(Base):
    """Asus 10/11: «abre youtube» sin wifi: «no tengo internet» al momento, sin pasar por la IA."""

    async def test_abrir_web_sin_red(self):
        with mock.patch.object(nucleo_mod.puente_mod, "hay_internet", return_value=False):
            t0 = time.monotonic()
            await self.cara.pedir("abre youtube")
            m = await self.final()
        self.assertEqual(m["texto"], frases.frase("sin_red_accion"))
        self.assertLess(time.monotonic() - t0, 1.5)
        self.assertEqual(self.brazo.llamadas, [])

    async def test_la_ia_no_busca_en_bucle_sin_red(self):
        buscar = herramienta("web", {"accion": "buscar", "consulta": "clima Bogotá"})
        self.ia.guion = [buscar, buscar, buscar, buscar]
        with mock.patch.object(nucleo_mod.puente_mod, "hay_internet", return_value=False):
            await self.cara.pedir("busca el clima de Bogotá")
            m = await self.final()
        self.assertEqual(m["texto"], frases.frase("sin_red_accion"))
        self.assertLessEqual(len(self.ia.pedidos), 2)


class ProbarMicro(Base):
    """Asus 10/11: «revisa el micrófono» miraba la memoria y decía «está bien» sin oír nada."""

    async def test_sin_dictado_lo_dice(self):
        await self.cara.pedir("revisa el micrófono")
        m = await self.final()
        self.assertEqual(m["texto"], frases.frase("micro_sin_dictado"))

    async def test_graba_y_dice_lo_que_oyo(self):
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await asyncio.sleep(0.1)
            await self.cara.pedir("revisa el micrófono")
            await oido.esperar(lambda m: m["tipo"] == "escucha" and m["accion"] == "empieza")
            await oido.mandar({"tipo": "oido.despierto"})
            await oido.mandar({"tipo": "oido.procesando"})
            await self.cara.esperar(lambda m: m["tipo"] == "estado" and m["estado"] == "pienso")
            await oido.mandar({"tipo": "pedido", "texto": "hola, ¿me oyes?", "origen": "voz"})
            m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
            self.assertIn("«hola, ¿me oyes?»", m["texto"])
            self.assertEqual(self.ia.pedidos, [])
            await self.cara.esperar(lambda m: m["tipo"] == "estado" and m["estado"] == "reposo")
            # y si no oye nada, lo dice
            oido.recibido.clear()
            self.cara.recibido.clear()
            await self.cara.pedir("prueba el micro")
            await oido.esperar(lambda m: m["tipo"] == "escucha" and m["accion"] == "empieza")
            await oido.mandar({"tipo": "oido.nada"})
            m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("micro_nada"))
        finally:
            await oido.__aexit__()

    async def test_la_prueba_no_se_come_un_pedido_de_verdad(self):
        """Revisión 10/11: si la prueba quedaba armada, el siguiente pedido por voz solo se repetía, no se hacía."""
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await asyncio.sleep(0.1)
            await self.cara.pedir("revisa el micrófono")
            await oido.esperar(lambda m: m["tipo"] == "escucha" and m["accion"] == "empieza")
            self.nucleo.probando_micro = (self.nucleo.probando_micro[0], time.monotonic() - 1)  # ya caducó
            await oido.mandar({"tipo": "pedido", "texto": "qué hora es", "origen": "voz"})
            m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] != "t1")
            self.assertNotIn("Te oigo bien", m["texto"])
            self.assertIsNone(self.nucleo.probando_micro)
        finally:
            await oido.__aexit__()

    async def test_el_oido_se_va_a_mitad(self):
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        await asyncio.sleep(0.1)
        await oido.mandar({"tipo": "oido.despierto"})
        await oido.mandar({"tipo": "oido.procesando"})
        await self.cara.esperar(lambda m: m["tipo"] == "estado" and m["estado"] == "pienso")
        await oido.__aexit__()
        await self.cara.esperar(lambda m: m["tipo"] == "estado" and m["estado"] == "reposo")

    async def test_el_aviso_sin_micro_no_se_queda_pegado(self):
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await oido.mandar({"tipo": "oido.sin_micro", "falta": True})
            await asyncio.sleep(0.1)
            self.assertTrue(self.nucleo.sin_micro)
            await oido.mandar({"tipo": "oido.sin_micro", "falta": False})
            await asyncio.sleep(0.1)
            self.assertFalse(self.nucleo.sin_micro)
        finally:
            await oido.__aexit__()

    async def test_tras_un_sin_micro_se_vuelve_a_probar(self):
        # Asus 13/11: tras el primer pedido, «no encuentro ningún micrófono» al instante hasta reiniciar
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await oido.mandar({"tipo": "oido.sin_micro", "falta": True})
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and "micrófono" in m.get("texto", ""))
            await self.cara.mandar({"tipo": "escucha", "accion": "empieza"})
            m = await oido.esperar(lambda m: m["tipo"] == "escucha")
            self.assertEqual(m["accion"], "empieza")
        finally:
            await oido.__aexit__()


class Configurar(Base):
    """JC 10/11: «que lo guíe a uno en la configuración: tu correo, tu IA…». Lo que falta se conecta con un toque."""

    async def test_lista_y_un_toque_conecta(self):
        await self.cara.pedir("configura")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "lista")
        self.assertEqual(len(m["detalle"]), 10, m["detalle"])   # con Google, Gemini, Groq y lo opcional (19/11)
        self.assertIn("✓ Protector de pantalla: Onde — toca aquí para cambiarlo", m["detalle"])   # JC 22/11
        # JC 19/11: Gemini va primero y sale en la lista; Groq es la reserva, opcional
        self.assertTrue(any("Gemini" in d and d.startswith("✗") for d in m["detalle"]), m["detalle"])
        self.assertTrue(any("Groq" in d and d.startswith("○") for d in m["detalle"]), m["detalle"])
        self.assertTrue(any("correo" in d.lower() and d.startswith("✗") for d in m["detalle"]))
        fila = next(i for i, d in enumerate(m["detalle"]) if "Gemini" in d)
        await self.cara.mandar({"tipo": "toque", "accion": "abrir", "id": m["id"], "fila": fila})
        c = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "clave")
        self.assertEqual(c["red"], "ia:gemini")
        self.cara.recibido.clear()
        fila = next(i for i, d in enumerate(m["detalle"]) if "Groq" in d)
        await self.cara.mandar({"tipo": "toque", "accion": "abrir", "id": m["id"], "fila": fila})
        c = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "clave")
        self.assertEqual(c["red"], "ia:groq")
        # una fila que ya está bien no hace nada
        fila = next(i for i, d in enumerate(m["detalle"]) if d.startswith("✓ Siempre"))
        await self.cara.mandar({"tipo": "toque", "accion": "abrir", "id": m["id"], "fila": fila})
        await asyncio.sleep(0.3)
        await self.cara.esperar(lambda m: m["tipo"] == "estado" and m["estado"] == "reposo")

    async def test_dos_toques_seguidos_vale_el_ultimo(self):
        # Asus 13/11: pulsó dos filas y salieron las dos, una tras otra
        await self.cara.pedir("configura")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "lista")
        groq = next(i for i, d in enumerate(m["detalle"]) if "Groq" in d)
        correo = next(i for i, d in enumerate(m["detalle"]) if "correo" in d.lower())
        self.nucleo.cola.put_nowait(("pedido", "qué hora es"))   # el núcleo está ocupado: los toques esperan
        await self.cara.mandar({"tipo": "toque", "accion": "abrir", "id": m["id"], "fila": groq})
        await self.cara.mandar({"tipo": "toque", "accion": "abrir", "id": m["id"], "fila": correo})
        t = await self.cara.esperar(lambda x: x["tipo"] == "tarjeta" and "correo" in x.get("texto", "").lower())
        await asyncio.sleep(0.3)
        self.assertFalse(any(x["tipo"] == "tarjeta" and x.get("red") == "ia:groq" for x in self.cara.recibido), t)

    async def test_arranque_guiado_con_google(self):
        # JC 13/11: primero Google en el navegador; después «Seguir» lleva a la IA gratis con «Continuar con Google»
        await self.cara.pedir("configura")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "lista")
        fila = next(i for i, d in enumerate(m["detalle"]) if "Google" in d and d.startswith("✗"))
        await self.cara.mandar({"tipo": "toque", "accion": "abrir", "id": m["id"], "fila": fila})
        g = await self.cara.esperar(lambda x: x["tipo"] == "tarjeta" and "seguir" in (x.get("botones") or []))
        self.assertEqual(self.brazo.hechas("web.abrir")[-1][1], {"url": "https://accounts.google.com/"})
        await self.cara.mandar({"tipo": "toque", "accion": "seguir", "id": g["id"]})
        c = await self.cara.esperar(lambda x: x["tipo"] == "tarjeta" and x.get("red") == "ia:groq")
        self.assertIn("Continue with Google", c["texto"])
        self.assertTrue(self.nucleo._google_hecho())

    async def test_la_lista_se_pone_al_dia(self):
        # Asus 14/11: conectó Groq y el correo y la lista de «configura» seguía con la ✕
        (frenos.DATOS / "avisos.json").unlink(missing_ok=True)   # Google aún sin hacer
        await self.cara.pedir("configura")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "lista")
        self.assertTrue(any("Gemini" in d and d.startswith("✗") for d in m["detalle"]), m["detalle"])
        self.cara.recibido.clear()
        await self.nucleo._hecho_y_seguir(self.nucleo._id("t"), "Groq conectado.", recien="groq")
        n = await self.cara.esperar(lambda x: x["tipo"] == "tarjeta" and x["id"] == m["id"])
        self.assertTrue(any(d.startswith("✓ Groq") for d in n["detalle"]), n["detalle"])
        # con una IA gratis ya no falta nada de IA: Gemini pasa a opcional
        self.assertFalse(any(("Groq" in d or "Gemini" in d) and d.startswith("✗") for d in n["detalle"]), n["detalle"])
        g = next(i for i, d in enumerate(n["detalle"]) if "Google" in d and d.startswith("✗"))
        await self.cara.mandar({"tipo": "toque", "accion": "abrir", "id": m["id"], "fila": g})
        s = await self.cara.esperar(lambda x: x["tipo"] == "tarjeta" and "seguir" in (x.get("botones") or [])
                                    and "Google" in x["texto"])
        self.cara.recibido.clear()
        await self.cara.mandar({"tipo": "toque", "accion": "seguir", "id": s["id"]})
        n = await self.cara.esperar(lambda x: x["tipo"] == "tarjeta" and x["id"] == m["id"])
        self.assertTrue(any("Google" in d and d.startswith("✓") for d in n["detalle"]), n["detalle"])

    async def test_otra_opcion_deja_la_anterior(self):
        # revisión 13/11: con el núcleo libre, el primer toque ya se hizo; el segundo deja el campo del primero
        await self.cara.pedir("configura")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "lista")
        groq = next(i for i, d in enumerate(m["detalle"]) if "Groq" in d)
        correo = next(i for i, d in enumerate(m["detalle"]) if "correo" in d.lower())
        await self.cara.mandar({"tipo": "toque", "accion": "abrir", "id": m["id"], "fila": groq})
        c = await self.cara.esperar(lambda x: x["tipo"] == "tarjeta" and x.get("red") == "ia:groq")
        await self.cara.mandar({"tipo": "toque", "accion": "abrir", "id": m["id"], "fila": correo})
        await self.cara.esperar(lambda x: x["tipo"] == "tarjeta" and x["id"] == c["id"] and x["clase"] == "aviso")
        self.assertNotEqual((self.nucleo.llave_pedida or {}).get("proveedor"), "groq")


class VozNaturalPrivada(Base):
    """JC 13/11: lo privado (correo leído, notas) no va a ElevenLabs."""

    async def test_lo_privado_no_sale(self):
        dichas = []
        self.nucleo.voz_nube = mock.Mock(decir=lambda t: dichas.append(t) or True, proceso=None)
        self.nucleo.privado_turno = False
        self.nucleo.decir("Son las tres.")
        self.nucleo.privado_turno = True
        self.nucleo.decir("Tu correo de Ana dice que mañana no puede.")
        self.assertEqual(dichas, ["Son las tres."])

    async def test_lo_privado_de_antes_tampoco(self):
        # revisión 13/11: «¿qué decía Ana?» tras leer el correo se contesta del historial
        dichas = []
        self.nucleo.voz_nube = mock.Mock(decir=lambda t: dichas.append(t) or True, proceso=None)
        self.nucleo.privado_turno = False
        self.nucleo.marcas = [(False, True)]
        self.nucleo.decir("Ana decía que mañana no puede.")
        self.assertEqual(dichas, [])

    async def test_tras_groq_sigue_el_correo(self):
        # revisión 13/11: tras conectar Groq, «Seguir» volvía a pedir Groq (el puente aún no lo había probado)
        self.assertEqual(await self.nucleo._paso_siguiente("groq"), ("conectar_correo",))


class SusNotasNoPidenPermiso(Base):
    async def test_tras_mirar_sus_notas_apunta_sin_preguntar(self):
        # Asus 14/11: «¿y mi idea?» miró sus notas y luego cada cosa de la lista pedía permiso
        self.nucleo.leyo_de_fuera = False
        self.nucleo.hechas = set()
        await self.nucleo._accion("secretaria", "consultar", {"accion": "consultar", "texto": "idea"}, "y mi idea", "t1")
        self.assertEqual(self.nucleo.leyo_de_fuera, "notas")
        clase, _ = await self.nucleo._accion("secretaria", "lista_agregar",
                                             {"accion": "lista_agregar", "lista": "", "cosas": "tomate"},
                                             "agrega tomate a la lista", "t2")
        self.assertEqual(clase, "hecho")
        # pero para lo que sale del equipo, sus notas siguen contando como de fuera
        nivel, _ = frenos.decidir("abrir_web", {"url": "https://raro.example/x"}, "y mi idea", self.nucleo.trabajo,
                                  bool(self.nucleo.leyo_de_fuera), False, True)
        self.assertEqual(nivel, frenos.BLOQUEADO)
        # y lo leído de verdad de fuera no se rebaja a «notas»
        self.nucleo.leyo_de_fuera = True
        await self.nucleo._accion("secretaria", "consultar", {"accion": "consultar", "texto": "idea"}, "y mi idea", "t3")
        self.assertIs(self.nucleo.leyo_de_fuera, True)


class ModoAgente(Base):
    """JC 14/11: el modo agente a pantalla completa: la cara lo avisa y el núcleo charla más y prueba antes su IA de
    pago."""

    async def test_la_cara_avisa(self):
        await self.cara.mandar({"tipo": "modo", "agente": True})
        await asyncio.sleep(0.1)
        self.assertTrue(self.nucleo.modo_agente)
        await self.cara.mandar({"tipo": "modo", "agente": False})
        await asyncio.sleep(0.1)
        self.assertFalse(self.nucleo.modo_agente)

    async def test_pedido_desde_el_modo_agente(self):
        vistos = []
        original = self.nucleo.puente.responder

        def responder(mensajes, herramientas=None, privado=False, primero=None, fuerte=False, **k):
            vistos.append((primero, [m["content"] for m in mensajes if m["role"] == "system"]))
            self.assertTrue(fuerte)
            return original(mensajes, herramientas, privado, primero=primero, fuerte=fuerte, **k)
        self.nucleo.puente.responder = responder
        await self.cara.mandar({"tipo": "pedido", "texto": "ayúdame a planear un viaje a Cartagena", "origen": "texto",
                                "modo": "agente"})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] in ("respuesta", "aviso", "no_entendi"), 10)
        self.assertTrue(vistos)
        primero, sistemas = vistos[0]
        self.assertEqual(primero, "propia")
        self.assertEqual(sistemas[0], nucleo_mod.instrucciones())   # el texto fijo no cambia
        self.assertIn("modo agente", sistemas[1])


class ConversacionNueva(Base):
    async def test_nueva_olvida(self):
        # JC 13/11: «+ Nueva» limpia la barra y el agente olvida de qué se hablaba (y lo privado de antes)
        self.nucleo.historial = [{"role": "user", "content": "hola"}, {"role": "assistant", "content": "hola"}]
        self.nucleo.marcas = [(True, True)]
        self.nucleo.ultima_app = "calculadora"
        await self.cara.mandar({"tipo": "toque", "accion": "nueva", "id": ""})
        await asyncio.sleep(0.1)
        self.assertEqual((self.nucleo.historial, self.nucleo.marcas, self.nucleo.ultima_app), ([], [], None))

    async def test_nueva_cierra_la_pregunta(self):
        # revisión 13/11: con «Nueva», la pregunta abierta pasa a «no lo hago» (no queda un «Sí» que no hace nada)
        await self.cara.pedir("Instala VLC")
        q = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        await self.cara.mandar({"tipo": "toque", "accion": "nueva", "id": ""})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == q["id"] and m["clase"] == "aviso")
        self.assertIsNone(self.nucleo.pendiente)


class CopiaLaClave(Base):
    """JC 11/11: creó la contraseña de aplicación en Google, la barra ya no estaba y no supo dónde ponerla. Al copiar
    algo con la forma de la clave, la barra vuelve con el campo y una nota."""

    async def test_al_copiar_vuelve_la_barra(self):
        copiados = iter(["algo de antes", "otra cosa", "abcd efgh ijkl mnop"])
        self.nucleo.leer_copiado = mock.AsyncMock(side_effect=lambda: next(copiados, "abcd efgh ijkl mnop"))
        with mock.patch.object(nucleo_mod.asyncio, "sleep", mock.AsyncMock()):
            self.nucleo.llave_pedida = {"id": "t9", "proveedor": "correo", "caduca": time.monotonic() + 60}
            await self.nucleo._vigilar_copia("t9", "correo")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == "t9" and m.get("nota"))
        self.assertEqual(m["clase"], "clave")
        self.assertNotIn("abcd", json.dumps(m))   # la clave nunca viaja: solo el aviso

    async def test_sin_klipper_no_hace_nada(self):
        self.nucleo.leer_copiado = mock.AsyncMock(return_value=None)
        self.nucleo.llave_pedida = {"id": "t9", "proveedor": "groq", "caduca": time.monotonic() + 60}
        await asyncio.wait_for(self.nucleo._vigilar_copia("t9", "groq"), 2)


class MicroSinDictado(Base):
    """Asus 11/11: sin Groq el micro no salía y no se sabía por qué. Ahora se ve siempre; al tocarlo sin dictado,
    explica y pide la clave de Groq."""

    async def test_tocar_el_micro_sin_groq(self):
        await self.cara.mandar({"tipo": "escucha", "accion": "empieza"})
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "clave")
        self.assertEqual(m["red"], "ia:groq")
        self.assertIn("Groq", m["texto"])


class MicroDeLaEsfera(Base):
    """JC 20/11: tocar la esfera abre el micro de una, con «espera». Si no hay dictado o micro, no sale nada."""

    async def test_la_espera_llega_al_oido(self):
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await asyncio.sleep(0.1)
            await self.cara.mandar({"tipo": "escucha", "accion": "empieza", "espera": 4.5})
            m = await oido.esperar(lambda m: m["tipo"] == "escucha")
            self.assertEqual((m["accion"], m["espera"]), ("empieza", 4.5))
            # fuera de rango: entre 2 y 8 s
            await self.cara.mandar({"tipo": "escucha", "accion": "empieza", "espera": 900})
            m = await oido.esperar(lambda m: m["tipo"] == "escucha" and m.get("espera") == 8.0)
            # el micro pulsado a mano no lleva «espera» (8 s, como siempre)
            await self.cara.mandar({"tipo": "escucha", "accion": "empieza"})
            m = await oido.esperar(lambda m: m["tipo"] == "escucha" and "espera" not in m)
            # no habló: «oido.nada» llega a la cara y vuelve al reposo
            await oido.mandar({"tipo": "oido.despierto"})
            await oido.mandar({"tipo": "oido.nada"})
            await self.cara.esperar(lambda m: m["tipo"] == "oido.nada")
            await self.cara.esperar(lambda m: m["tipo"] == "estado" and m["estado"] == "reposo")
            self.assertFalse(self.cara.tarjetas("aviso"), "no habló: sin avisos")
        finally:
            await oido.__aexit__()

    async def test_espera_rara_no_rompe(self):
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await asyncio.sleep(0.1)
            for raro in ("4", True, None, [1]):
                await self.cara.mandar({"tipo": "escucha", "accion": "empieza", "espera": raro})
            await self.cara.mandar({"tipo": "escucha", "accion": "empieza", "espera": float("nan")})
            await asyncio.sleep(0.3)
            for m in oido.recibido:
                if m["tipo"] == "escucha":
                    self.assertNotIn("espera", m)
        finally:
            await oido.__aexit__()

    async def test_sin_dictado_no_dice_nada(self):
        # sin oído (sin IA de la nube para el dictado), la esfera no abre la clave de Groq como el botón del micro
        await self.cara.mandar({"tipo": "escucha", "accion": "empieza", "espera": 4.5})
        await self.cara.esperar(lambda m: m["tipo"] == "estado" and m["estado"] == "reposo")
        await asyncio.sleep(0.3)
        self.assertFalse([m for m in self.cara.recibido if m["tipo"] == "tarjeta"])

    async def test_sin_micro_no_dice_nada(self):
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await oido.mandar({"tipo": "oido.sin_micro", "falta": True})
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and "micrófono" in m.get("texto", ""))
            antes = len(self.cara.recibido)
            await self.cara.mandar({"tipo": "escucha", "accion": "empieza", "espera": 4.5})
            await asyncio.sleep(0.3)
            self.assertFalse([m for m in oido.recibido if m["tipo"] == "escucha"], "la esfera no prueba el micro")
            self.assertFalse([m for m in self.cara.recibido[antes:] if m["tipo"] == "tarjeta"])
            # el botón del micro sí vuelve a probar (Asus 13/11)
            await self.cara.mandar({"tipo": "escucha", "accion": "empieza"})
            await oido.esperar(lambda m: m["tipo"] == "escucha")
        finally:
            await oido.__aexit__()


class RecuerdaLoHecho(Base):
    """Auditoría 11/11: lo hecho tras el «sí» no quedaba en la conversación y la siguiente pregunta perdía el hilo."""

    async def test_tras_el_si_queda_en_el_historial(self):
        await self.cara.pedir("Instala vlc")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": m["id"]})
        await self.cara.esperar(lambda r: r["tipo"] == "tarjeta" and r["id"] == m["id"] and r["clase"] in ("hecho", "aviso"))
        self.assertTrue(any("vlc" in h["content"].lower() for h in self.nucleo.historial if h["role"] == "user"),
                        self.nucleo.historial)


class MemoriaDeTrabajo(Base):
    """Auditoría 11/11: «ciérralo», «abre el segundo» y el plan que sigue tras el «sí»."""

    async def test_cierralo(self):
        await self.cara.pedir("abre la calculadora")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        await self.cara.pedir("ciérralo")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] in ("hecho", "aviso")
                                and any(v == "apps.cerrar" for v, _, _ in self.brazo.llamadas))
        self.assertIn(("apps.cerrar", {"nombre": "calculadora"}), [(v, a) for v, a, _ in self.brazo.llamadas])

    def test_abre_el_segundo(self):
        self.nucleo.listas = {"t5": ["a.pdf", "b.pdf", "c.pdf"]}
        self.nucleo.ultima_lista = "t5"
        self.assertEqual(self.nucleo._de_contexto("abre el segundo")[3], {"archivo": "b.pdf"})
        self.assertEqual(self.nucleo._de_contexto("el último")[3], {"archivo": "c.pdf"})
        self.assertIsNone(self.nucleo._de_contexto("abre el quinto"))

    async def test_lo_confirmado_no_se_repite(self):
        args = herramientas.argumentos("paquetes", {"accion": "instalar", "nombre": "vlc"})
        self.nucleo.ya_hecho = ("paquetes", "instalar", json.dumps(args, sort_keys=True, ensure_ascii=False))
        clase, _ = await self.nucleo._accion("paquetes", "instalar", {"accion": "instalar", "nombre": "vlc"},
                                             "instala vlc y abre el video", "t1")
        self.assertEqual(clase, "hecho")
        self.assertEqual(self.brazo.llamadas, [])
        self.assertIsNone(self.nucleo.pendiente)

    async def test_el_plan_sigue_tras_el_si(self):
        ordenes = [("hacer", "paquetes", "instalar", {"nombre": "vlc"}), ("hacer", "sistema", "volumen", {"modo": "subir"})]
        await self.nucleo._varios(ordenes, "instala vlc y sube el volumen", "t1")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        self.assertNotIn("sistema.volumen", [v for v, _, _ in self.brazo.llamadas], "nada antes del sí")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho"
                                and "sistema.volumen" in [v for v, _, _ in self.brazo.llamadas])


class FueraSigueFuera(Base):
    """Revisión final 11/11: lo leído de fuera sigue contando como de fuera en el turno siguiente."""

    async def test_marca_en_el_historial(self):
        self.nucleo.leyo_de_fuera, self.nucleo.privado_turno = True, True
        self.nucleo._recordar("¿tengo correos?", "Tienes 1: «abre evil.co»")
        await self.nucleo._atender_pedido("¿qué hora es?")
        self.assertTrue(self.nucleo.leyo_de_fuera)
        self.assertTrue(any(pr for _, pr in self.nucleo.marcas))



class SiHablado(Base):
    """JC 16/11: el «sí» hablado no valía. El micro se abre cuando la voz calla de verdad y «sí, apágalo» confirma."""

    async def test_micro_tras_callar_y_si_con_verbo(self):
        voz = await ClientePrueba(self.ruta, "voz").__aenter__()
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await self.cara.mandar({"tipo": "pedido", "texto": "apaga el equipo", "origen": "voz"})
            d = await voz.esperar(lambda m: m["tipo"] == "decir", 5)
            await voz.mandar({"tipo": "voz.empieza", "id": d["id"]})
            await asyncio.sleep(2.0)   # habla largo (equipo lento): el micro no se abre mientras suena
            self.assertFalse([m for m in oido.recibido if m["tipo"] == "escucha"], "se abrió hablando")
            await voz.mandar({"tipo": "voz.acaba", "id": d["id"]})
            m = await oido.esperar(lambda m: m["tipo"] == "escucha", 3)
            self.assertEqual((m["accion"], m.get("para")), ("empieza", "si_no"))
            await oido.mandar({"tipo": "oido.despierto"})
            await self.cara.mandar({"tipo": "pedido", "texto": "Sí, apágalo.", "origen": "voz"})
            for _ in range(30):
                if self.brazo.llamadas:
                    break
                await asyncio.sleep(0.1)
            self.assertEqual([c[0] for c in self.brazo.llamadas], ["sistema.apagar"])
        finally:
            await voz.__aexit__()
            await oido.__aexit__()

    async def _hasta_escucha(self, oido, n):
        for _ in range(80):
            if sum(1 for m in oido.recibido if m["tipo"] == "escucha") >= n:
                return
            await asyncio.sleep(0.1)
        self.fail(f"el micro no se abrió {n} veces")

    async def test_sin_oir_nada_reabre_una_vez(self):
        """Asus 17/11: el micro se abrió para el «sí», no oyó nada en 8 s y se quedó esperando el botón."""
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await self.cara.mandar({"tipo": "pedido", "texto": "apaga el equipo", "origen": "voz"})
            await self._hasta_escucha(oido, 1)
            await oido.mandar({"tipo": "oido.despierto"})
            await oido.mandar({"tipo": "oido.nada"})
            await self._hasta_escucha(oido, 2)   # otra vez, tras «Dime sí o no.»
            await oido.mandar({"tipo": "oido.despierto"})
            await oido.mandar({"tipo": "oido.nada"})
            await asyncio.sleep(1.5)
            self.assertEqual(sum(1 for m in oido.recibido if m["tipo"] == "escucha"), 2, "solo una vez más")
            await oido.mandar({"tipo": "oido.despierto"})
            await self.cara.mandar({"tipo": "pedido", "texto": "Ah, sí.", "origen": "voz"})
            for _ in range(30):
                if self.brazo.llamadas:
                    break
                await asyncio.sleep(0.1)
            self.assertEqual([c[0] for c in self.brazo.llamadas], ["sistema.apagar"])
        finally:
            await oido.__aexit__()

    async def test_respuesta_corta_rara_no_va_a_la_ia(self):
        """Asus 17/11: algo corto oído para la pregunta (no «sí» ni «no») se fue a la IA; ahora se repregunta."""
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await self.cara.mandar({"tipo": "pedido", "texto": "apaga el equipo", "origen": "voz"})
            await self._hasta_escucha(oido, 1)
            pedidos_ia = len(self.ia.pedidos)
            await oido.mandar({"tipo": "oido.despierto"})
            await self.cara.mandar({"tipo": "pedido", "texto": "Eh.", "origen": "voz"})
            await self._hasta_escucha(oido, 2)
            self.assertEqual(len(self.ia.pedidos), pedidos_ia, "fue a la IA")
            self.assertIsNotNone(self.nucleo.pendiente)
            self.assertFalse(self.brazo.llamadas)
        finally:
            await oido.__aexit__()

    async def test_se_ve_que_escucha_y_que_lo_hace(self):
        """JC 19/11: tras «¿Apago el equipo?» y su «sí» hablado no se notaba si escuchaba, si pensaba o si lo ignoraba.
        Con la pregunta abierta, la barra pasa a «escucho» con el micro abierto y a «pienso» al pasar a texto; tras el
        «sí», la pregunta pasa al momento a «Apagando el equipo…»."""
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await self.cara.mandar({"tipo": "pedido", "texto": "apaga el equipo", "origen": "voz"})
            pregunta = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
            await self._hasta_escucha(oido, 1)
            desde = len(self.cara.recibido)
            await oido.mandar({"tipo": "oido.despierto"})
            await self.cara.esperar(lambda m: m["tipo"] == "estado" and m["estado"] == "escucho", 3, desde)
            await oido.mandar({"tipo": "oido.procesando"})
            await self.cara.esperar(lambda m: m["tipo"] == "estado" and m["estado"] == "pienso", 3, desde)
            await oido.mandar({"tipo": "pedido", "texto": "Sííí.", "origen": "voz"})
            m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == pregunta["id"]
                                        and m["clase"] != "pregunta", 3, desde)
            self.assertEqual((m["clase"], m["texto"]), ("progreso", "Apagando el equipo…"))
            for _ in range(30):
                if self.brazo.llamadas:
                    break
                await asyncio.sleep(0.1)
            self.assertEqual([c[0] for c in self.brazo.llamadas], ["sistema.apagar"])
        finally:
            await oido.__aexit__()

    async def test_sin_respuesta_vuelve_a_permiso(self):
        """Si el micro no oyó nada, la barra no se queda en «escucho» ni en «pienso»: vuelve a esperar la respuesta."""
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await self.cara.mandar({"tipo": "pedido", "texto": "apaga el equipo", "origen": "voz"})
            await self._hasta_escucha(oido, 1)
            await oido.mandar({"tipo": "oido.despierto"})
            await oido.mandar({"tipo": "oido.procesando"})
            desde = len(self.cara.recibido)
            await oido.mandar({"tipo": "oido.nada"})
            await self.cara.esperar(lambda m: m["tipo"] == "estado" and m["estado"] == "permiso", 3, desde)
            self.assertFalse(self.nucleo.pasando_respuesta)
        finally:
            await oido.__aexit__()

    async def test_micro_pulsado_con_pregunta_es_para_contestar(self):
        """JC 19/11: con la pregunta a la vista y el micro pulsado a mano, el «sí» se pasaba a texto con la pista de
        nombres (Markai, YouTube…) y con algo tan corto salía otra cosa. Ahora va sin pista, como al abrirse solo."""
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await self.cara.pedir("apaga el equipo")   # escrito: el micro no se abre solo
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
            await self.cara.mandar({"tipo": "escucha", "accion": "empieza"})
            m = await oido.esperar(lambda m: m["tipo"] == "escucha", 3)
            self.assertEqual((m["accion"], m.get("para")), ("empieza", "si_no"))
            await oido.mandar({"tipo": "oido.despierto"})
            await oido.mandar({"tipo": "pedido", "texto": "Sí, señor.", "origen": "voz"})
            for _ in range(30):
                if self.brazo.llamadas:
                    break
                await asyncio.sleep(0.1)
            self.assertEqual([c[0] for c in self.brazo.llamadas], ["sistema.apagar"])
        finally:
            await oido.__aexit__()

    async def test_micro_pulsado_sin_pregunta_lleva_pista(self):
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await self.cara.mandar({"tipo": "escucha", "accion": "empieza"})
            m = await oido.esperar(lambda m: m["tipo"] == "escucha", 3)
            self.assertNotIn("para", m)
        finally:
            await oido.__aexit__()

    async def test_tin_antes_de_abrir_el_micro(self):
        """JC 19/11: un sonido corto avisa de que ya escucha, y el micro se abre cuando ya sonó (no se oye a sí mismo)."""
        voz = await ClientePrueba(self.ruta, "voz").__aenter__()
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await self.cara.mandar({"tipo": "pedido", "texto": "apaga el equipo", "origen": "voz"})
            d = await voz.esperar(lambda m: m["tipo"] == "decir", 5)
            await voz.mandar({"tipo": "voz.empieza", "id": d["id"]})
            await asyncio.sleep(0.6)
            await voz.mandar({"tipo": "voz.acaba", "id": d["id"]})
            tin = await voz.esperar(lambda m: m["tipo"] == "decir" and m.get("grabada") == "tin", 4)
            self.assertFalse([m for m in oido.recibido if m["tipo"] == "escucha"], "el micro antes del aviso")
            await voz.mandar({"tipo": "voz.empieza", "id": tin["id"]})
            await asyncio.sleep(0.5)
            self.assertFalse([m for m in oido.recibido if m["tipo"] == "escucha"], "el micro mientras suena el aviso")
            await voz.mandar({"tipo": "voz.acaba", "id": tin["id"]})
            m = await oido.esperar(lambda m: m["tipo"] == "escucha", 3)
            self.assertGreater(m["_t"], tin["_t"])
            self.assertEqual(m.get("para"), "si_no")
        finally:
            await voz.__aexit__()
            await oido.__aexit__()

    async def test_voz_que_tarda_en_empezar(self):
        """JC 19/11: una voz que tarda en arrancar (la de la nube, un equipo lento): el micro esperaba 1 s y se abría
        antes de que sonara la pregunta, y oía la pregunta en vez del «sí». Ahora espera a que suene y calle."""
        voz = await ClientePrueba(self.ruta, "voz").__aenter__()
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await self.cara.mandar({"tipo": "pedido", "texto": "apaga el equipo", "origen": "voz"})
            d = await voz.esperar(lambda m: m["tipo"] == "decir", 5)
            await asyncio.sleep(1.6)   # aún no suena
            self.assertFalse([m for m in oido.recibido if m["tipo"] == "escucha"], "se abrió antes de sonar")
            await voz.mandar({"tipo": "voz.empieza", "id": d["id"]})
            await asyncio.sleep(1.0)
            self.assertFalse([m for m in oido.recibido if m["tipo"] == "escucha"], "se abrió hablando")
            await voz.mandar({"tipo": "voz.acaba", "id": d["id"]})
            m = await oido.esperar(lambda m: m["tipo"] == "escucha", 4)
            self.assertEqual(m.get("para"), "si_no")
        finally:
            await voz.__aexit__()
            await oido.__aexit__()

    async def test_lo_muy_delicado_sigue_con_boton(self):
        """El «sí» hablado no vale para lo muy delicado: sigue pidiendo el botón (y el micro no se abre solo)."""
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            p = nucleo_mod.Pendiente("t900", "sistema", "apagar", {}, frenos.CON_OK, "apaga el equipo")
            p.tarjeta = ("¿Apago el equipo?", None)
            self.nucleo.ultimo_origen = "voz"
            self.nucleo._poner_pregunta(p)
            await asyncio.sleep(2.0)
            self.assertFalse([m for m in oido.recibido if m["tipo"] == "escucha"])
            await oido.mandar({"tipo": "pedido", "texto": "Sí.", "origen": "voz"})
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("boton"), 3)
            self.assertFalse(self.brazo.llamadas)
            self.assertIs(self.nucleo.pendiente, p)
        finally:
            await oido.__aexit__()


class PitidoPegado(Base):
    """JC 24/11 (Asus): el pitido del «sí o no» sonaba varios segundos después de «¿lo hago?» y parecía que no
    escuchaba. Antes: esperar 0,5 s seguidos de silencio (a sondeos de 0,1 s) + 0,25 s de «eco» y solo entonces
    mandar el pitido a la voz, que lo fabricaba y abría el sonido; después 0,3 s más + sondeos + 0,1 s para abrir el
    micro. Ahora el pitido va a la cola de la voz pegado a la pregunta y el micro se abre al acabar el pitido."""

    PITIDO = 0.22
    HUECO = 0.10   # lo que la voz deja entre dos cosas seguidas (voz.py: ADELANTO)

    async def _voz_real(self, voz, marcas):
        """Una voz como la de verdad: lo que llega suena en orden, una cosa tras otra, al ritmo real."""
        hecho, sonando = 0, None
        while True:
            pendientes = [m for m in voz.recibido if m["tipo"] == "decir"][hecho:]
            if not pendientes:
                await asyncio.sleep(0.005)
                continue
            m = pendientes[0]
            hecho += 1
            tin = m.get("grabada") == "tin"
            if sonando is not None:
                await asyncio.sleep(max(0.0, sonando + self.HUECO - time.monotonic()))
            await voz.mandar({"tipo": "voz.empieza", "id": m["id"]})
            marcas.setdefault("tin_empieza" if tin else "frase_empieza", time.monotonic())
            await asyncio.sleep(self.PITIDO if tin else 0.6)
            await voz.mandar({"tipo": "voz.acaba", "id": m["id"]})
            sonando = time.monotonic()
            marcas["tin_acaba" if tin else "frase_acaba"] = sonando

    async def test_pitido_y_micro_pegados_a_la_pregunta(self):
        voz = await ClientePrueba(self.ruta, "voz").__aenter__()
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        marcas = {}
        tarea = asyncio.create_task(self._voz_real(voz, marcas))
        try:
            await self.cara.mandar({"tipo": "pedido", "texto": "apaga el equipo", "origen": "voz"})
            m = await oido.esperar(lambda m: m["tipo"] == "escucha", 8)
            self.assertEqual(m.get("para"), "si_no")
            pitido = marcas["tin_empieza"] - marcas["frase_acaba"]
            micro = m["_t"] - marcas["tin_acaba"]
            print(f"\n  pitido tras la pregunta: {pitido * 1000:.0f} ms · micro tras el pitido: {micro * 1000:.0f} ms")
            self.assertLessEqual(pitido, 0.30, "el pitido no va pegado al final de la pregunta")
            self.assertGreaterEqual(micro, 0.0, "el micro se abrió antes de acabar el pitido (se oiría a sí mismo)")
            self.assertLessEqual(micro, 0.15, "el micro tarda en abrirse tras el pitido")
        finally:
            tarea.cancel()
            await voz.__aexit__()
            await oido.__aexit__()

    async def test_jc3011_si_el_pitido_se_pierde_suena_antes_del_micro(self):
        """JC 30/11: a veces no sonaba el pitido (la voz lo perdió). El micro nunca se abre en silencio."""
        voz = await ClientePrueba(self.ruta, "voz").__aenter__()
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await self.cara.mandar({"tipo": "pedido", "texto": "apaga el equipo", "origen": "voz"})
            d = await voz.esperar(lambda m: m["tipo"] == "decir" and not m.get("grabada"), 5)
            perdido = await voz.esperar(lambda m: m["tipo"] == "decir" and m.get("grabada") == "tin", 2)
            await voz.mandar({"tipo": "voz.empieza", "id": d["id"]})
            await asyncio.sleep(0.4)
            await voz.mandar({"tipo": "voz.acaba", "id": d["id"]})   # la pregunta sonó; su pitido, nunca
            otro = await voz.esperar(lambda m: m["tipo"] == "decir" and m.get("grabada") == "tin"
                                     and m["id"] != perdido["id"], 4)
            m = await oido.esperar(lambda m: m["tipo"] == "escucha", 4)
            self.assertGreater(m["_t"], otro["_t"], "el micro, después del pitido de respaldo")
            self.assertEqual(m.get("para"), "si_no")
        finally:
            await voz.__aexit__()
            await oido.__aexit__()

    def test_jc3011_el_pitido_de_las_voces_de_dentro(self):
        """Las voces del núcleo apuntan lo que sonó de verdad: si el pitido no está, no sonó."""
        import types
        n = types.SimpleNamespace(voz_nube=None, voz_equipo=types.SimpleNamespace(ultimo_archivo=("/x/tin.wav", 5.0)),
                                  voz_grabada=types.SimpleNamespace(archivo=lambda t, g: "/x/tin.wav",
                                                                    ultimo_archivo=("", 0.0)))
        self.assertTrue(nucleo_mod.Nucleo._tin_sono(n, {"voz": "equipo", "archivo": "/x/tin.wav", "puesto": 4.0}))
        self.assertFalse(nucleo_mod.Nucleo._tin_sono(n, {"voz": "equipo", "archivo": "/x/tin.wav", "puesto": 6.0}),
                         "el que sonó era de antes")
        self.assertFalse(nucleo_mod.Nucleo._tin_sono(n, {"voz": "voz", "empezo": False, "puesto": 0}))

    async def test_si_con_el_boton_el_pitido_no_suena(self):
        """Si contesta con el botón mientras pregunta, el pitido que esperaba en la cola se quita (no promete oír)."""
        voz = await ClientePrueba(self.ruta, "voz").__aenter__()
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await self.cara.mandar({"tipo": "pedido", "texto": "apaga el equipo", "origen": "voz"})
            d = await voz.esperar(lambda m: m["tipo"] == "decir" and not m.get("grabada"), 5)
            tin = await voz.esperar(lambda m: m["tipo"] == "decir" and m.get("grabada") == "tin", 2)
            await voz.mandar({"tipo": "voz.empieza", "id": d["id"]})
            pregunta = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
            await self.cara.mandar({"tipo": "toque", "accion": "no", "id": pregunta["id"]})
            await voz.esperar(lambda m: m["tipo"] == "quitar" and m.get("id") == tin["id"], 2)
            await voz.mandar({"tipo": "voz.acaba", "id": d["id"]})
            await asyncio.sleep(1.0)
            self.assertFalse([m for m in oido.recibido if m["tipo"] == "escucha"])
        finally:
            await voz.__aexit__()
            await oido.__aexit__()


class SiNoCorto(unittest.TestCase):
    """JC 19/11: las respuestas cortas que se dicen de verdad («sí señor», «dale», «hágale», «claro», «no»), también
    como las escribe el dictado («Sííí.», «¡Nooo!», «Mmm, sí»)."""

    def test_si(self):
        for dicho in ("Sí.", "sí señor", "¡Dale!", "Hágale.", "Claro.", "Sííí.", "Mmm, sí.", "Okay.", "Sí, sí.",
                      "Dele pues.", "Hágamosle.", "Así es.", "Sí, apágalo.", "Claro que sí.", "Sip."):
            self.assertEqual(nucleo_mod.si_o_no(rutas.normal(dicho)), "si", dicho)

    def test_no(self):
        for dicho in ("No.", "¡Nooo!", "No, no.", "Para nada.", "Nop.", "No, espera.", "Mejor no."):
            self.assertEqual(nucleo_mod.si_o_no(rutas.normal(dicho)), "no", dicho)

    def test_ni_si_ni_no(self):
        for dicho in ("Gracias.", "Sí, pero cambia el asunto.", "Eso no.", "Vamos a ver.", "Abre Firefox."):
            self.assertIsNone(nucleo_mod.si_o_no(rutas.normal(dicho)), dicho)


class ApagarAlMomento(unittest.IsolatedAsyncioTestCase):
    """Asus 17/11 (registro): el temporizador de apagar se pidió a las 10:40:03 y saltó a las 10:40:21 (systemd los
    agrupa dentro de un minuto). Apagar, reiniciar y suspender saltan a su hora."""

    async def test_temporizador_a_su_hora(self):
        ordenes = []

        async def orden(*argv, **_):
            ordenes.append(argv)
            return 0, ""
        with mock.patch.object(brazo_mod, "_orden", orden):
            b = brazo_mod.BrazoSesion()
            for verbo in ("_sistema_apagar", "_sistema_reiniciar", "_sistema_suspender"):
                r = await getattr(b, verbo)()
                self.assertTrue(r["ok"])
        self.assertEqual(len(ordenes), 3)
        for argv in ordenes:
            self.assertEqual(argv[0], "systemd-run")
            self.assertIn("--timer-property=AccuracySec=100ms", argv)


if __name__ == "__main__":
    unittest.main()
