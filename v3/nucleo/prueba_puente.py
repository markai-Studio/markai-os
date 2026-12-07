# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas del puente con un servidor de IA falso (sin red de verdad).

Uso: python3 -m unittest prueba_puente     (desde v3/nucleo)
"""
import asyncio
import json
import logging
import tempfile
import time
import unittest
from unittest import mock

import dobles  # noqa: F401
from dobles import ServidorIA, puerto_libre
import os
import pathlib

import puente as puente_mod
from puente import Cortado, NadieDisponible, Proveedor, Puente

LLAVE = "llave-supersecreta-123"


async def llaves(nombre):
    return None if nombre == "sin" else LLAVE


def local(s, **k):
    return Proveedor("local", s.url, ["local"], local=True, salud=s.salud, **k)


def nube(nombre, s, **k):
    return Proveedor(nombre, s.url, k.pop("modelos", ["m1"]), llave=k.pop("llave", nombre), **k)


async def todo(puente, privado=False):
    return [ev async for ev in puente.responder([{"role": "user", "content": "hola"}], [], privado)
            if ev[0] != "intento"]  # «intento» (el motor del equipo empieza a leer) solo alarga el tope del núcleo


def texto(eventos):
    return "".join(e[1] for e in eventos if e[0] == "texto")


class PuenteFalso(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.servidores = []

    def tearDown(self):
        for s in self.servidores:
            s.parar()

    def ia(self, *a, **k):
        s = ServidorIA(*a, **k).arrancar()
        self.servidores.append(s)
        return s

    async def test_lectura_larga_con_latidos(self):
        """Asus 08/11: llama-server manda «:» cada 30 s mientras lee las instrucciones; eso no es el primer trozo.
        Antes, a los 2 latidos (60 s) se daba por muerto. Aquí, a escala: latido cada 0,3 s, trozo a los 0,4 s."""
        async def atender(lector, escritor):
            while (await lector.readline()) not in (b"\r\n", b""):
                pass
            escritor.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nTransfer-Encoding: chunked\r\n\r\n")
            for _ in range(5):
                await asyncio.sleep(0.3)
                escritor.write(b"3\r\n:\n\n\r\n")
                await escritor.drain()
            for linea in ('data: {"choices":[{"delta":{"content":"hola"}}]}\n\n', "data: [DONE]\n\n"):
                escritor.write(b"%x\r\n%s\r\n" % (len(linea.encode()), linea.encode()))
            escritor.write(b"0\r\n\r\n")
            await escritor.drain()
            escritor.close()
        servidor = await asyncio.start_server(atender, "127.0.0.1", 0)
        puerto = servidor.sockets[0].getsockname()[1]
        prov = Proveedor("local", f"http://127.0.0.1:{puerto}/v1", ["local"], local=True, espera_primer=3.0,
                         espera_trozo=0.4)
        eventos = [ev async for ev in prov.chat("local", [{"role": "user", "content": "hola"}], [])]
        servidor.close()
        self.assertIn(("texto", "hola"), eventos)

    async def test_streaming(self):
        s = self.ia(texto="Hola, ¿qué tal? Todo bien.")
        eventos = await todo(Puente([local(s)], leer_llave=llaves))
        self.assertEqual(eventos[0][0], "proveedor")
        self.assertEqual(texto(eventos), "Hola, ¿qué tal? Todo bien.")
        self.assertEqual(eventos[-1], ("fin", "stop"))
        self.assertTrue(s.pedidos[0]["cuerpo"]["stream"])
        self.assertTrue(s.pedidos[0]["cuerpo"]["cache_prompt"])

    async def test_troceado_y_sin_streaming(self):
        for modo in ("troceado", "json"):
            with self.subTest(modo=modo):
                s = self.ia(modo, texto="Una respuesta entera.")
                self.assertEqual(texto(await todo(Puente([local(s)], leer_llave=llaves))), "Una respuesta entera.")

    async def test_llamada_a_herramienta_por_trozos(self):
        llamada = {"nombre": "apps", "args": {"accion": "abrir", "nombre": "calculadora"}}
        s = self.ia("herramienta:" + json.dumps(llamada))
        eventos = await todo(Puente([local(s)], leer_llave=llaves))
        llamadas = [e[1] for e in eventos if e[0] == "llamada"]
        self.assertEqual(len(llamadas), 1)
        self.assertEqual(llamadas[0]["nombre"], "apps")
        self.assertEqual(json.loads(llamadas[0]["args"]), llamada["args"])

    async def test_429_rota_de_modelo(self):
        s = self.ia("ok", texto="Desde el segundo modelo.")
        s.guion = ["429"]
        puente = Puente([nube("groq", s, modelos=["a", "b"])], leer_llave=llaves)
        self.assertEqual(texto(await todo(puente)), "Desde el segundo modelo.")
        self.assertEqual([p["cuerpo"]["model"] for p in s.pedidos], ["a", "b"])
        self.assertEqual(s.pedidos[0]["llave"], f"Bearer {LLAVE}")
        await todo(puente)  # el modelo agotado descansa (Retry-After: 30)
        self.assertEqual(s.pedidos[-1]["cuerpo"]["model"], "b")

    async def test_429_corto_se_espera(self):
        """Asus 10/11: el tope por minuto de Groq gratis pedía 1–11 s y se pasaba a la IA lenta del equipo."""
        s = self.ia("ok", texto="Tras esperar.")
        s.guion, s.reintentar = ["429"], 1
        eventos = await todo(Puente([nube("groq", s, modelos=["a", "b"])], leer_llave=llaves))
        self.assertEqual(texto(eventos), "Tras esperar.")
        self.assertIn("espera_cuota", [e[0] for e in eventos])
        self.assertEqual([p["cuerpo"]["model"] for p in s.pedidos], ["a", "a"])

    async def test_gemini_sin_cupo_pasa_a_groq_sin_esperar(self):
        """JC 17/11: Gemini gratis es la primera; si dice 429 (cupo del minuto o del día), contesta Groq sin esperar y
        sin avisar; Gemini vuelve cuando se le pasa el descanso."""
        g, q = self.ia("ok", texto="De Gemini."), self.ia("ok", texto="De Groq.")
        g.guion, g.reintentar = ["429", "429"], 1
        puente = Puente([nube("gemini", g, modelos=["lite", "flash"], entrena=True), nube("groq", q)],
                        leer_llave=llaves)
        eventos = await todo(puente)
        self.assertEqual(texto(eventos), "De Groq.")
        self.assertNotIn("espera_cuota", [e[0] for e in eventos], "no espera: hay otra IA libre")
        self.assertNotIn("cambio_local", [e[0] for e in eventos])
        self.assertEqual(len(q.pedidos), 1)
        await asyncio.sleep(1.1)   # pasado su descanso, vuelve Gemini
        self.assertEqual(texto(await todo(puente)), "De Gemini.")

    def test_espera_de_cuota(self):
        import datetime
        self.assertEqual(puente_mod.espera_de_cuota({"retry-after": "7"}), 7.0)
        cuerpo = '{"error": {"code": 429, "details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo", ' \
                 '"retryDelay": "36s"}]}}'
        self.assertEqual(puente_mod.espera_de_cuota({}, cuerpo), 36.0)
        dia = '{"error": {"details": [{"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}]}}'
        mediodia = datetime.datetime(2026, 11, 17, 20, 0, tzinfo=datetime.timezone.utc)   # 12:00 en el Pacífico
        self.assertAlmostEqual(puente_mod.espera_de_cuota({}, dia, mediodia), 12 * 3600 + 60, delta=1)
        self.assertEqual(puente_mod.espera_de_cuota({}, "nada"), 60.0)

    def test_gemini_antes_que_groq_aunque_el_instalador_dijera_otra_cosa(self):
        ruta = pathlib.Path(tempfile.mkdtemp()) / "proveedores.json"
        ruta.write_text(json.dumps([{"nombre": "groq"}, {"nombre": "gemini"}, {"nombre": "local"}]))
        self.assertEqual([p.nombre for p in puente_mod.cargar_proveedores(ruta)], ["gemini", "groq", "local"])
        self.assertEqual([p["nombre"] for p in puente_mod.POR_DEFECTO], ["gemini", "groq", "local"])

    async def test_400_prueba_el_otro_modelo(self):
        s = self.ia("ok", texto="Del segundo.")
        s.guion = ["400"]
        self.assertEqual(texto(await todo(Puente([nube("groq", s, modelos=["a", "b"])], leer_llave=llaves))),
                         "Del segundo.")
        self.assertEqual([p["cuerpo"]["model"] for p in s.pedidos], ["a", "b"])

    async def test_fusible(self):
        malo, bueno = self.ia("500"), self.ia(texto="Bien.")
        puente = Puente([nube("groq", malo), local(bueno)], leer_llave=llaves)
        for _ in range(4):
            self.assertEqual(texto(await todo(puente)), "Bien.")
        self.assertEqual(len(malo.pedidos), 3, "tras 3 fallos seguidos descansa 5 minutos")

    async def test_tope_de_gasto(self):
        propia, gratis = self.ia(texto="De pago."), self.ia(texto="Gratis.")
        p = nube("propia", propia, tope_tokens_dia=10)
        puente = Puente([p, local(gratis)], leer_llave=llaves, datos=tempfile.mkdtemp())
        self.assertEqual(texto(await todo(puente)), "De pago.")
        puente._gastar(p, 6, 6)
        self.assertEqual(texto(await todo(puente)), "Gratis.")
        self.assertEqual(len(propia.pedidos), 1)

    async def test_sin_llave_no_se_usa(self):
        s, l = self.ia(texto="Nube."), self.ia(texto="Equipo.")
        eventos = await todo(Puente([nube("groq", s, llave="sin"), local(l)], leer_llave=llaves))
        self.assertEqual(texto(eventos), "Equipo.")
        self.assertEqual(s.pedidos, [])

    async def test_privado_no_va_a_quien_entrena(self):
        g, l = self.ia(texto="Gemini."), self.ia(texto="Equipo.")
        puente = Puente([nube("gemini", g, entrena=True), local(l)], leer_llave=llaves)
        self.assertEqual(texto(await todo(puente, privado=True)), "Equipo.")
        self.assertEqual(texto(await todo(puente)), "Gemini.")

    async def test_tarda_demasiado(self):
        lento, bueno = self.ia(texto="Tarde.", primera_espera=2), self.ia(texto="A tiempo.")
        puente = Puente([nube("groq", lento, espera_trozo=0.3), local(bueno)], leer_llave=llaves)
        inicio = time.monotonic()
        self.assertEqual(texto(await todo(puente)), "A tiempo.")
        self.assertLess(time.monotonic() - inicio, 1.5)

    async def test_el_equipo_lento_no_se_aparta(self):
        """Asus 06/11: tres esperas largas apartaban la IA del equipo 5 minutos y todo era «no sé hacerlo»."""
        s = self.ia(texto="Al fin.", primera_espera=0.6)
        puente = Puente([local(s, espera_primer=0.2, espera_trozo=0.2)], leer_llave=llaves)
        for _ in range(4):
            with self.assertRaises(NadieDisponible) as e:
                await todo(puente)
            self.assertEqual(e.exception.motivo, "lenta")
        puente.proveedores[0].espera_primer = puente.proveedores[0].espera_trozo = 3
        self.assertEqual(texto(await todo(puente)), "Al fin.")

    async def test_calentar_deja_leidas_las_instrucciones(self):
        s = self.ia()
        puente = Puente([local(s)], leer_llave=llaves)
        await puente.preparar()
        await puente.calentar([{"role": "system", "content": "Eres Markai."}], [{"type": "function"}])
        self.assertEqual(len(s.calentados), 1)
        self.assertEqual(s.calentados[0]["messages"][0]["content"], "Eres Markai.")
        self.assertTrue(s.calentados[0]["cache_prompt"])
        self.assertEqual(s.pedidos, [])
        # La primera vez no hay nada en disco: se lee y se guarda; la siguiente (otro arranque) se recupera
        self.assertEqual([a for a, _ in s.ranuras], ["restore", "save"])
        await puente.calentar([{"role": "system", "content": "Eres Markai."}], [{"type": "function"}])
        self.assertEqual([a for a, _ in s.ranuras], ["restore", "save", "restore"])
        await puente.calentar([{"role": "system", "content": "Eres otra cosa."}], [{"type": "function"}])
        self.assertEqual(s.ranuras[-1][0], "save", "otras instrucciones, otra huella")

    async def test_corte_a_mitad(self):
        s = self.ia("cortar", texto="uno dos tres cuatro cinco")
        with self.assertRaises(Cortado):
            await todo(Puente([local(s)], leer_llave=llaves))

    async def test_por_que_no_hay_nadie(self):
        nadie = ServidorIA(puerto=puerto_libre())  # nadie escucha
        with self.assertRaises(NadieDisponible) as e:
            await todo(Puente([nube("groq", nadie)], leer_llave=llaves))
        self.assertEqual(e.exception.motivo, "sin_red")
        with self.assertRaises(NadieDisponible) as e:
            await todo(Puente([local(nadie)], leer_llave=llaves))
        self.assertEqual(e.exception.motivo, "arrancando")

    async def test_motor_que_no_existe_no_se_espera(self):
        nadie = ServidorIA(puerto=puerto_libre())
        p = local(nadie)
        puente = Puente([p], leer_llave=llaves)
        await puente.preparar(espera_maxima=0.3)
        await asyncio.sleep(0.6)
        self.assertEqual(p.estado, "apagado")
        self.assertFalse(puente.arrancando())
        with self.assertRaises(NadieDisponible) as e:
            await todo(puente)
        self.assertEqual(e.exception.motivo, "nadie")

    async def test_salud(self):
        cargando = self.ia(listo_en=0.5)
        nadie = ServidorIA(puerto=puerto_libre())
        avisos = []
        p_local, p_nube, p_sin = local(cargando), nube("groq", nadie), nube("gemini", nadie, llave="sin")
        puente = Puente([p_nube, p_sin, p_local], leer_llave=llaves, al_cambiar=lambda: avisos.append(1))
        await puente.preparar(espera_maxima=5)
        self.assertEqual((p_local.estado, p_nube.estado, p_sin.estado), ("arrancando", "sin_red", "sin_llave"))
        self.assertFalse(puente.local_listo())
        inicio = time.monotonic()
        while not puente.local_listo() and time.monotonic() - inicio < 5:
            await asyncio.sleep(0.05)
        self.assertTrue(puente.local_listo())
        self.assertTrue(avisos, "avisa cuando cambia lo que hay listo")

    async def test_la_llave_nunca_va_al_registro(self):
        malo, bueno = self.ia("500"), self.ia("basura")
        with self.assertLogs("markai.nucleo", logging.DEBUG) as registro:
            with self.assertRaises(NadieDisponible):
                await todo(Puente([nube("groq", malo), nube("gemini", bueno)], leer_llave=llaves))
        self.assertTrue(registro.output)
        self.assertFalse([l for l in registro.output if LLAVE in l])


class Instalacion(unittest.IsolatedAsyncioTestCase):
    """Lo que deja el instalador: lista de proveedores, llaves pendientes, tope en euros. Y Claude de pago."""

    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="markai-inst-"))
        self.servidores = []

    def tearDown(self):
        for s in self.servidores:
            s.parar()

    def ia(self, *a, **k):
        s = ServidorIA(*a, **k).arrancar()
        self.servidores.append(s)
        return s

    def test_la_lista_instalada_se_mezcla_con_la_de_serie(self):
        instalada = [{"nombre": "propia", "url": "https://api.anthropic.com/v1", "llave": "propia",
                      "modelos": ["claude-haiku-5-5"]},
                     {"nombre": "gemini", "url": "https://generativelanguage.googleapis.com/v1beta/openai",
                      "llave": "gemini", "modelos": ["gemini-viejo"], "entrena": True},
                     {"nombre": "local", "url": "http://127.0.0.1:8090/v1", "modelos": ["local"], "local": True}]
        lista = puente_mod.mezclar(instalada)
        self.assertEqual([p["nombre"] for p in lista], ["propia", "gemini", "groq", "local"])
        self.assertEqual(lista[1]["modelos"][0], "gemini-viejo", "lo instalado primero")
        self.assertIn("gemini-3.5-flash-lite", lista[1]["modelos"], "y lo nuevo de serie detrás")
        ruta = self.dir / "proveedores.json"
        ruta.write_text(json.dumps(instalada + [{"nombre": "raro"}, "basura"]))
        cargados = puente_mod.cargar_proveedores(ruta)
        self.assertEqual([p.nombre for p in cargados], ["propia", "gemini", "groq", "local"])

    async def test_llavero_cerrado_no_pregunta_y_usa_las_pendientes(self):
        bin_ = self.dir / "bin"
        bin_.mkdir()
        marca = self.dir / "secret-tool-llamado"
        falso = bin_ / "secret-tool"
        falso.write_text(f"#!/bin/sh\ntouch {marca}\necho llave-del-llavero\n")
        falso.chmod(0o755)
        pendientes = self.dir / "llaves-pendientes.json"
        pendientes.write_text(json.dumps({"llaves": [{"proveedor": "groq", "llave": "gsk_pendiente"}]}))
        pendientes.chmod(0o600)

        async def cerrado():
            return False

        async def abierto():
            return True
        viejo = os.environ["PATH"]
        os.environ["PATH"] = f"{bin_}:{viejo}"
        try:
            self.assertEqual(await puente_mod.llave_del_llavero("groq", cerrado, pendientes), "gsk_pendiente")
            self.assertFalse(marca.exists(), "con el llavero cerrado no se llama a secret-tool (sacaría una ventana)")
            self.assertIsNone(await puente_mod.llave_del_llavero("gemini", cerrado, pendientes))
            self.assertEqual(await puente_mod.llave_del_llavero("groq", abierto, pendientes), "llave-del-llavero")
            self.assertTrue(marca.exists())
            pendientes.chmod(0o644)  # si otros pueden leerla, no se usa
            self.assertIsNone(await puente_mod.llave_del_llavero("groq", cerrado, pendientes))
        finally:
            os.environ["PATH"] = viejo
        self.assertFalse(await puente_mod.llavero_abierto() and os.uname().sysname != "Linux")

    async def test_tope_del_mes_en_euros(self):
        cuenta = self.dir / "cuenta.json"
        cuenta.write_text(json.dumps({"nombre": "Ana", "tope_mes": 0.0003}))
        pago = self.ia(texto="De pago.", uso=(1000, 500))  # 1000 × 0,10 + 500 × 0,50 por millón = 0,00035 €
        gratis = self.ia(texto="Gratis.")
        puente = Puente([nube("propia", pago, modelos=["claude-haiku-5-5"]), local(gratis)], leer_llave=llaves,
                        datos=self.dir / "datos", cuenta=cuenta)
        self.assertEqual(texto(await todo(puente)), "De pago.")
        self.assertAlmostEqual(puente.gastado_mes(), 0.00035)
        eventos = await todo(puente)
        self.assertEqual(texto(eventos), "Gratis.")
        self.assertIn(("tope_mes", 0.0003), eventos, "se dice una vez")
        self.assertNotIn("tope_mes", [e[0] for e in await todo(puente)], "y solo una vez al mes")
        self.assertEqual(len(pago.pedidos), 1)
        guardado = json.loads((self.dir / "datos" / "gasto_mes.json").read_text())
        self.assertTrue(guardado["avisado"])
        otro = Puente([nube("propia", pago, modelos=["claude-haiku-5-5"]), local(gratis)], leer_llave=llaves,
                      datos=self.dir / "datos", cuenta=cuenta)
        self.assertEqual(texto(await todo(otro)), "Gratis.", "el contador sobrevive a un reinicio")

    async def test_modelo_sin_precio_cuenta_caro(self):
        self.assertEqual(puente_mod.precio("modelo-inventado"), puente_mod.PRECIO_DESCONOCIDO)
        cuenta = self.dir / "cuenta.json"
        cuenta.write_text(json.dumps({"tope_mes": 1}))
        pago = self.ia(texto="Sin cuenta de tokens.")  # no manda «usage»: se estima por lo alto
        puente = Puente([nube("propia", pago, modelos=["modelo-inventado"])], leer_llave=llaves,
                        datos=self.dir / "d", cuenta=cuenta)
        await todo(puente)
        self.assertGreater(puente.gastado_mes(), 0.001)

    async def test_claude_por_su_entrada_compatible(self):
        """https://api.anthropic.com/v1 en formato OpenAI: llave con Bearer, streaming y herramientas."""
        llamada = {"nombre": "apps", "args": {"accion": "abrir", "nombre": "calculadora"}, "texto": "Vale, la abro. "}
        s = self.ia("herramienta:" + json.dumps(llamada), uso=(800, 40))
        p = Proveedor("propia", s.url, ["claude-haiku-5-5"], llave="propia")
        eventos = await todo(Puente([p], leer_llave=llaves, datos=self.dir / "d", cuenta=self.dir / "no"))
        self.assertEqual(s.pedidos[0]["llave"], f"Bearer {LLAVE}")
        self.assertEqual(s.pedidos[0]["ruta"], "/v1/chat/completions")
        self.assertEqual(s.pedidos[0]["cuerpo"]["model"], "claude-haiku-5-5")
        self.assertTrue(s.pedidos[0]["cuerpo"]["stream"])
        self.assertEqual(texto(eventos), "Vale, la abro. ")
        llamadas = [e[1] for e in eventos if e[0] == "llamada"]
        self.assertEqual(json.loads(llamadas[0]["args"]), llamada["args"])


class ConectarIA(unittest.TestCase):
    """conectar.py: la clave al llavero (secret-tool falso) y la elección a proveedores.json, sin red."""

    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.llavero = self.dir / "llavero.json"
        falso = self.dir / "secret-tool"
        falso.write_text("#!/usr/bin/env python3\nimport json,sys,pathlib\n"
                         f"p=pathlib.Path({str(self.llavero)!r})\n"
                         "d=json.loads(p.read_text()) if p.exists() else {}\n"
                         "a=sys.argv[1:]\n"
                         "if a[0]=='store': d[a[-1]]=sys.stdin.read(); p.write_text(json.dumps(d))\n"
                         "else: print(d.get(a[-1],''),end='')\n")
        falso.chmod(0o755)
        self.st = str(falso)

    def test_gratis_y_de_pago(self):
        import conectar
        with mock.patch.object(conectar, "comprobar", lambda p, l: (True, ["claude-haiku-5-5", "claude-sonnet-5-5",
                                                                             "claude-opus-5-5"])):
            ok, texto = conectar.conectar("groq", "gsk_0123456789abcdefXYZ", self.st, self.dir, abierto=lambda: True)
            self.assertTrue(ok, texto)
            ok, texto = conectar.conectar("claude", "sk-ant-0123456789abcdef", self.st, self.dir,
                                          abierto=lambda: True)
            self.assertTrue(ok, texto)
            self.assertIn("tope", texto)
        self.assertEqual(json.loads(self.llavero.read_text()),
                         {"groq": "gsk_0123456789abcdefXYZ", "propia": "sk-ant-0123456789abcdef"})
        lista = json.loads((self.dir / "proveedores.json").read_text())
        self.assertEqual(lista[0]["nombre"], "propia")
        self.assertEqual(lista[0]["modelos"], ["claude-haiku-5-5", "claude-sonnet-5-5"])
        self.assertIn({"nombre": "groq"}, lista)
        self.assertEqual(json.loads((self.dir / "cuenta.json").read_text())["tope_mes"], 5.0)
        self.assertNotIn("sk-ant", (self.dir / "proveedores.json").read_text(), "la clave nunca en el archivo")

    def test_lo_que_no_vale(self):
        import conectar
        self.assertFalse(conectar.conectar("groq", "hola", self.st, self.dir)[0])
        self.assertFalse(conectar.conectar("openrouter", "x" * 40, self.st, self.dir)[0])
        with mock.patch.object(conectar, "comprobar", lambda p, l: (False, [])):
            self.assertFalse(conectar.conectar("groq", "gsk_0123456789abcdefXYZ", self.st, self.dir)[0])
        self.assertFalse(self.llavero.exists())

    def test_sin_llavero_abierto(self):
        """Entrada automática (el Asus, 07/11): sin llavero abierto, la llave va al archivo propio 0600 y el puente
        la lee de ahí; nunca se llama a secret-tool (sacaría el asistente de KDE)."""
        import conectar
        import puente
        propias = self.dir / "datos" / "llaves.json"
        with mock.patch.object(conectar, "comprobar", lambda p, l: (True, [])):
            ok, texto = conectar.conectar("groq", "gsk_0123456789abcdefXYZ", "/no/existe", self.dir,
                                          abierto=lambda: False, propias=propias)
        self.assertTrue(ok, texto)
        self.assertFalse(self.llavero.exists())
        self.assertEqual(propias.stat().st_mode & 0o777, 0o600)
        self.assertEqual(propias.parent.stat().st_mode & 0o777, 0o700)

        async def cerrado():
            return False
        leida = asyncio.run(puente.llave_del_llavero("groq", cerrado, self.dir / "no", propias))
        self.assertEqual(leida, "gsk_0123456789abcdefXYZ")
        self.assertTrue(puente.guardar_propia("groq", "gsk_otra0123456789abcd", propias))
        self.assertEqual(puente.llave_propia("groq", propias), "gsk_otra0123456789abcd")
        propias.chmod(0o644)
        self.assertIsNone(puente.llave_propia("groq", propias), "abierta a otros: no se usa")
        self.assertIn("llavero está cerrado", texto, "auditoría 22/11: si va a un archivo, se le dice")

    def test_llavero_cerrado_sin_copia_se_avisa(self):
        """Revisión 22/11 (M3): la llave pasó al llavero (y el archivo se borró); otro día la cartera no se abre. No
        hay llave, y queda apuntado para que el núcleo se lo diga a la persona (no cae callado a la IA del equipo)."""
        import conectar
        import puente
        propias = self.dir / "datos" / "llaves.json"
        marca = propias.with_name("llaves-en-llavero.json")
        with mock.patch.object(conectar, "comprobar", lambda p, l: (True, [])):
            ok, _ = conectar.conectar("groq", "gsk_0123456789abcdefXYZ", self.st, self.dir, abierto=lambda: True,
                                      propias=propias)
        self.assertTrue(ok)
        self.assertEqual(puente.en_llavero(marca), {"groq"})
        self.assertNotIn("gsk_", marca.read_text())

        async def cerrado():
            return False
        puente.LLAVERO_CERRADO.clear()
        try:
            self.assertIsNone(asyncio.run(puente.llave_del_llavero("gemini", cerrado, self.dir / "no", propias, marca)))
            self.assertEqual(puente.LLAVERO_CERRADO, set(), "nunca estuvo en el llavero: nada que avisar")
            self.assertIsNone(asyncio.run(puente.llave_del_llavero("groq", cerrado, self.dir / "no", propias, marca)))
            self.assertEqual(puente.LLAVERO_CERRADO, {"groq"})
        finally:
            puente.LLAVERO_CERRADO.clear()

    def test_llavero_cerrado_se_intenta_abrir(self):
        """Auditoría 22/11: con la cartera cerrada (existe), guardar pide su contraseña (lo hace KDE) en vez de
        escribir la llave en claro; solo si no se abre va al archivo, y se dice."""
        import conectar
        propias = self.dir / "datos" / "llaves.json"
        with mock.patch.object(conectar, "estado_llavero", lambda: "cerrado"), \
                mock.patch.object(conectar, "comprobar", lambda p, l: (True, [])):
            ok, texto = conectar.conectar("groq", "gsk_0123456789abcdefXYZ", self.st, self.dir, propias=propias)
            self.assertTrue(ok, texto)
            self.assertEqual(json.loads(self.llavero.read_text()), {"groq": "gsk_0123456789abcdefXYZ"})
            self.assertFalse(propias.exists(), "nada en claro")
            self.assertNotIn("archivo", texto)
            ok, texto = conectar.conectar("groq", "gsk_0123456789abcdefXYZ", "/no/existe", self.dir, propias=propias)
        self.assertTrue(ok, texto)
        self.assertTrue(propias.exists())
        self.assertIn("llavero está cerrado", texto)
        with mock.patch.object(conectar, "estado_llavero", lambda: "abierto"):
            self.assertIsNone(conectar.guardar("groq", "gsk_x", "/no/existe", propias=self.dir / "otra.json"),
                              "abierto pero falla: no se escribe en claro a escondidas")


async def servidor_por_modelo(conducta):
    """Un servidor de IA mínimo: conducta[modelo] = (segundos antes de la cabecera, líneas «data:» a mandar).
    Devuelve (servidor, url, pedidos)."""
    pedidos = []

    async def atender(lector, escritor):
        largo = 0
        while (linea := await lector.readline()) not in (b"\r\n", b""):
            if linea.lower().startswith(b"content-length:"):
                largo = int(linea.split(b":")[1])
        cuerpo = json.loads(await lector.readexactly(largo)) if largo else {}
        pedidos.append(cuerpo)
        espera, lineas = conducta[cuerpo.get("model")]
        try:
            await asyncio.sleep(espera)
            escritor.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nConnection: close\r\n\r\n")
            for l in lineas:
                escritor.write(f"data: {l if isinstance(l, str) else json.dumps(l)}\n\n".encode())
            await escritor.drain()
        except (ConnectionError, OSError):
            pass
        escritor.close()
    servidor = await asyncio.start_server(atender, "127.0.0.1", 0)
    return servidor, f"http://127.0.0.1:{servidor.sockets[0].getsockname()[1]}/v1", pedidos


def bien(dicho):
    return [{"choices": [{"index": 0, "delta": {"content": dicho}, "finish_reason": "stop"}]}, "[DONE]"]


GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai"


class RevisionPreISO(unittest.IsolatedAsyncioTestCase):
    """Revisión antes de la ISO (17/11): Gemini tarda 8-9 s en su primer byte, firma sus llamadas, el motor del equipo
    cambia de modelo, el cupo del día de Groq no es el de Gemini, pensar se come los tokens."""

    def setUp(self):
        self.servidores = []

    def tearDown(self):
        for s in self.servidores:
            s.parar()

    def ia(self, *a, **k):
        s = ServidorIA(*a, **k).arrancar()
        self.servidores.append(s)
        return s

    def test_gemini_espera_mas_que_groq(self):
        """Gemini manda su primer byte a los 8-9 s con un pedido de verdad: con 6 s se cortaba siempre."""
        g = Proveedor("gemini", GEMINI_URL, ["x"])
        q = Proveedor("groq", "https://api.groq.com/openai/v1", ["x"])
        self.assertGreaterEqual(g.espera_primer, 20)
        self.assertEqual(q.espera_primer, puente_mod.ESPERA_NUBE)
        self.assertLessEqual(q.espera_primer, 8)
        self.assertGreaterEqual(Proveedor("eval", GEMINI_URL + "/", ["x"]).espera_primer, 20,
                                "se reconoce por la dirección")
        por_nombre = {p.nombre: p for p in puente_mod.cargar_proveedores(pathlib.Path(tempfile.mkdtemp()) / "no")}
        self.assertGreaterEqual(por_nombre["gemini"].espera_primer, 20)
        self.assertEqual(por_nombre["groq"].espera_primer, puente_mod.ESPERA_NUBE)

    async def test_nube_lenta_prueba_el_otro_modelo_y_no_se_castiga(self):
        servidor, url, pedidos = await servidor_por_modelo({"a": (1.0, bien("tarde")), "b": (0.0, bien("De b."))})
        try:
            prov = Proveedor("gemini", url, ["a", "b"], llave="gemini", espera_primer=0.3)
            puente = Puente([prov], leer_llave=llaves)
            for _ in range(4):
                self.assertEqual(texto(await todo(puente)), "De b.")
            self.assertEqual([p["model"] for p in pedidos], ["a", "b", "b", "b", "b"],
                             "el lento descansa un rato; el otro modelo contesta")
            self.assertEqual((prov.fallos, prov.fuera_hasta), (0, 0.0), "tardar no es estar roto")
            self.assertEqual(prov.estado, "listo")
        finally:
            servidor.close()

    async def test_nube_lenta_sin_otro_modelo_no_apaga_el_proveedor(self):
        lento, equipo = self.ia(texto="Tarde.", primera_espera=1.0), self.ia(texto="Equipo.")
        prov = nube("groq", lento, espera_trozo=0.2)
        puente = Puente([prov, local(equipo)], leer_llave=llaves)
        for _ in range(3):
            self.assertEqual(texto(await todo(puente)), "Equipo.")
            prov.modelo_fuera.clear()   # pasado su descanso corto
        self.assertEqual(len(lento.pedidos), 3)
        self.assertEqual(prov.fuera_hasta, 0.0, "tres esperas no la apartan 5 minutos")

    async def test_sin_tokens_por_pensar_prueba_el_otro_modelo(self):
        largo = [{"choices": [{"index": 0, "delta": {}, "finish_reason": "length"}]}, "[DONE]"]
        servidor, url, pedidos = await servidor_por_modelo({"a": (0.0, largo), "b": (0.0, bien("De b."))})
        try:
            puente = Puente([Proveedor("gemini", url, ["a", "b"], llave="gemini")], leer_llave=llaves)
            with self.assertLogs("markai.nucleo", logging.INFO) as reg:
                self.assertEqual(texto(await todo(puente)), "De b.")
            self.assertTrue([l for l in reg.output if "length" in l])
            self.assertGreaterEqual(pedidos[0]["max_tokens"], 2000, "a Gemini, sitio para pensar y contestar")
        finally:
            servidor.close()

    def test_gemini_piensa_poco(self):
        g = next(p for p in puente_mod.POR_DEFECTO if p["nombre"] == "gemini")
        self.assertEqual(g.get("extra", {}).get("reasoning_effort"), "low")

    async def test_firma_de_gemini_va_y_vuelve(self):
        """Gemini firma sus llamadas (extra_content.google.thought_signature); sin ella el paso 2 da 400."""
        firma = {"google": {"thought_signature": "FIRMA-1"}}
        s = self.ia(texto="Listo.")
        s.guion = ["herramienta:" + json.dumps({"nombre": "apps", "args": {"accion": "abrir"}, "extra": firma})]
        g = nube("gemini", s, modelos=["lite"])
        eventos = await todo(Puente([g], leer_llave=llaves))
        llamada = next(e[1] for e in eventos if e[0] == "llamada")
        self.assertEqual(llamada.get("extra"), firma)

        def paso2(extra):
            tc = {"id": "c1", "type": "function", "function": {"name": "apps", "arguments": "{}"}}
            return [{"role": "user", "content": "abre"},
                    {"role": "assistant", "content": None,
                     "tool_calls": [{**tc, **({"extra_content": extra} if extra else {})}, {**tc, "id": "c2"}]},
                    {"role": "tool", "tool_call_id": "c1", "content": "hecho"},
                    {"role": "tool", "tool_call_id": "c2", "content": "hecho"}]

        async def enviado(prov, modelo, mensajes):
            [ev async for ev in prov.chat(modelo, mensajes, [], LLAVE)]
            return s.pedidos[-1]["cuerpo"]["messages"][1]["tool_calls"]
        # a Gemini, la suya tal cual
        self.assertEqual((await enviado(g, "lite", paso2(firma)))[0].get("extra_content"), firma)
        # a Groq o al equipo, nada de eso
        for otro in (nube("groq", s), local(s)):
            self.assertNotIn("extra_content", json.dumps(await enviado(otro, otro.modelos[0], paso2(firma))))
        # a Gemini, una llamada que hizo otro (Groq u otro modelo de Gemini): la firma comodín que documenta Google
        comodin = {"google": {"thought_signature": "skip_thought_signature_validator"}}
        for extra in (None, firma):
            enviadas = await enviado(g, "flash", paso2(extra))
            self.assertEqual(enviadas[0].get("extra_content"), comodin)
            self.assertNotIn("extra_content", enviadas[1], "solo la primera llamada de cada paso lleva firma")

    def test_cupo_del_dia_de_groq_no_es_hasta_medianoche(self):
        groq = json.dumps({"error": {"message": "Rate limit reached for model `openai/gpt-oss-120b` in organization "
                                                "`org_x` service tier `on_demand` on tokens per day (TPD): Limit 200000, "
                                                "Used 199500, Requested 1200. Please try again in 7m12.5s.",
                                     "type": "tokens", "code": "rate_limit_exceeded"}})
        self.assertAlmostEqual(puente_mod.espera_de_cuota({}, groq), 432.5, delta=0.1)
        self.assertEqual(puente_mod.espera_de_cuota({"retry-after": "433"}, groq), 433.0)
        self.assertAlmostEqual(puente_mod.espera_de_cuota({}, groq.replace("7m12.5s", "1h2m3s")), 3723, delta=0.1)
        self.assertAlmostEqual(puente_mod.espera_de_cuota({}, groq.replace("7m12.5s", "850ms")), 0.85, delta=0.01)

    async def test_ranura_por_modelo_y_solo_lo_fijo(self):
        """Lo guardado del motor del equipo es solo el principio fijo (instrucciones y herramientas), nunca la charla;
        y va con el nombre del modelo: tras cambiar de modelo no se recupera lo del otro."""
        s = self.ia(texto="Hecho.")
        prov = local(s)
        puente = Puente([prov], leer_llave=llaves)
        await puente.preparar()
        fijo = {"role": "system", "content": "Eres Markai."}
        casa = [{"type": "function", "function": {"name": "archivos"}}]
        agenda = [{"type": "function", "function": {"name": "agenda"}}]

        async def turno(herr, dicho):
            return [ev async for ev in puente.responder([fijo, {"role": "user", "content": dicho}], herr)]
        modelo = {"m": "/var/lib/markai/modelos/qwen3-4b.gguf"}
        with mock.patch.object(puente_mod, "_modelo_cargado", lambda url: modelo["m"]):
            await puente.calentar([fijo], casa)
            await turno(casa, "mi correo privado dice X")
            await turno(agenda, "otra cosa")      # otro juego: se lee lo fijo aparte y se guarda eso
            await turno(casa, "vuelta")           # el de casa se recupera
            guardados = [f for a, f in s.ranuras if a == "save"]
            self.assertEqual(len(guardados), len(s.calentados), "solo se guarda justo tras leer lo fijo")
            self.assertTrue(s.calentados)
            self.assertTrue(all(c["messages"][1:] == [{"role": "user", "content": "hola"}] for c in s.calentados),
                            "lo fijo, sin la charla")
            self.assertNotIn("privado", json.dumps(s.calentados))
            self.assertTrue(all("qwen3-4b" in f for f in guardados))
            self.assertEqual(s.ranuras[-1][0], "restore")
            # «ia mejorar»: el servicio vuelve con otro modelo del mismo tamaño de memoria
            modelo["m"] = "/var/lib/markai/modelos/qwen3-8b.gguf"
            antes = len(s.ranuras)
            await turno(casa, "y ahora")
            nuevos = s.ranuras[antes:]
            self.assertTrue(nuevos)
            self.assertFalse([f for _, f in nuevos if "qwen3-4b" in f], "nunca lo del modelo de antes")

    async def test_reinicio_mas_tarde_es_arrancando(self):
        """Tras «ia mejorar» el motor del equipo se reinicia: «estoy arrancando», no «no sé hacerlo»."""
        s = ServidorIA(texto="Aquí.").arrancar()
        prov = local(s)
        puente = Puente([prov], leer_llave=llaves)
        await puente.preparar(espera_maxima=0.3)
        self.assertEqual(texto(await todo(puente)), "Aquí.")
        await asyncio.sleep(0.4)   # el rato de arranque ya pasó
        s.parar()
        with self.assertRaises(NadieDisponible) as e:
            await todo(puente)
        self.assertEqual(e.exception.motivo, "arrancando")
        self.assertTrue(puente.arrancando())
        s2 = self.ia(texto="De vuelta.", puerto=s.puerto)
        inicio = time.monotonic()
        while not puente.local_listo() and time.monotonic() - inicio < 5:
            await asyncio.sleep(0.05)
        self.assertEqual(texto(await todo(puente)), "De vuelta.")
        self.assertTrue(s2.pedidos)



class Auditoria2211(unittest.IsolatedAsyncioTestCase):
    """Auditoría 22/11: la IA del equipo con llave y que duerme (soltando 1,7 GB) sin releerlo todo al despertar;
    Gemini (que entrena) no recibe nada antes del aviso."""

    def setUp(self):
        self.servidores = []
        self.d = pathlib.Path(tempfile.mkdtemp(prefix="markai-aud-"))
        self.llave = self.d / "ia.llave"
        self.llave.write_text("llave-del-equipo-0123456789abcdef0123456789\n")
        p = mock.patch.object(puente_mod, "LLAVE_IA", self.llave)
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        for s in self.servidores:
            s.parar()

    def ia(self, *a, **k):
        s = ServidorIA(*a, **k).arrancar()
        self.servidores.append(s)
        return s

    async def test_la_ia_del_equipo_va_con_su_llave(self):
        s = self.ia(texto="Hola.")
        puente = Puente([local(s)], leer_llave=llaves)
        await puente.preparar()
        self.assertEqual(texto(await todo(puente)), "Hola.")
        self.assertEqual(s.pedidos[-1]["llave"], "Bearer llave-del-equipo-0123456789abcdef0123456789")
        self.assertEqual(puente_mod._con_llave_ia({"A": "b"})["Authorization"],
                         "Bearer llave-del-equipo-0123456789abcdef0123456789")
        self.llave.unlink()   # sin poder leerla (aún no está en el grupo): sin cabecera, no se inventa nada
        self.assertNotIn("Authorization", puente_mod._con_llave_ia())

    async def test_la_nube_nunca_recibe_la_llave_del_equipo(self):
        s = self.ia(texto="Hola.")
        puente = Puente([nube("groq", s)], leer_llave=llaves)
        await puente.preparar()
        await todo(puente)
        self.assertEqual(s.pedidos[-1]["llave"], f"Bearer {LLAVE}")

    async def test_al_despertar_recupera_del_disco(self):
        """Tras dormir, el motor no recuerda lo leído: se recupera lo guardado (segundos), no se relee (minutos)."""
        s = self.ia(texto="Hecho.")
        prov = local(s)
        puente = Puente([prov], leer_llave=llaves)
        await puente.preparar()
        fijo = {"role": "system", "content": "Eres Markai."}
        casa = [{"type": "function", "function": {"name": "archivos"}}]

        async def turno():
            return [ev async for ev in puente.responder([fijo, {"role": "user", "content": "hola"}], casa)]
        with mock.patch.object(puente_mod, "_modelo_cargado", lambda url: "/m/qwen.gguf"):
            await puente.calentar([fijo], casa)
            leidos = len(s.calentados)
            await turno()
            antes = len(s.ranuras)
            await turno()
            self.assertEqual(len(s.ranuras), antes, "despierto y con lo mismo: ni se mira el disco")
            with mock.patch.object(puente_mod, "_dormido", lambda url: True):
                await turno()
            self.assertEqual([a for a, _ in s.ranuras[antes:]], ["restore"], "dormía: se recupera lo guardado")
            self.assertEqual(len(s.calentados), leidos, "y no se relee nada")

    async def test_gemini_no_recibe_nada_antes_del_aviso(self):
        g, q = self.ia(texto="Soy G."), self.ia(texto="Soy Q.")
        avisado = {"si": False}
        puente = Puente([nube("gem", g, entrena=True), nube("groq", q)], leer_llave=llaves,
                        entrena_avisado=lambda: avisado["si"])
        await puente.preparar()
        eventos = await todo(puente)
        self.assertEqual(texto(eventos), "Soy Q.")
        self.assertFalse(g.pedidos, "lo que dijo no llega a la que entrena antes del aviso")
        self.assertIn("entrena_pendiente", [e[0] for e in eventos], "el núcleo da el aviso al acabar")
        avisado["si"] = True
        self.assertEqual(texto(await todo(puente)), "Soy G.", "tras el aviso, Gemini primero (como eligió JC)")

    async def test_solo_gemini_sigue_como_antes(self):
        """Sin otra nube ni IA del equipo lista, Gemini contesta (si no, no habría respuesta) y el aviso sale al acabar."""
        g = self.ia(texto="Soy G.")
        puente = Puente([nube("gem", g, entrena=True)], leer_llave=llaves, entrena_avisado=lambda: False)
        await puente.preparar()
        self.assertEqual(texto(await todo(puente)), "Soy G.")

    def test_cuando_cuenta_como_avisado(self):
        datos, config = self.d / "datos", self.d / "config"
        datos.mkdir()
        config.mkdir()
        self.assertFalse(puente_mod.entrena_avisado_de(datos, config))
        self.assertTrue(puente_mod.entrena_avisado_de(None, config), "sin datos (pruebas sueltas): como antes")
        (datos / "avisos.json").write_text(json.dumps({"entrena": True}))
        self.assertTrue(puente_mod.entrena_avisado_de(datos, config), "la pregunta ya salió")
        (datos / "avisos.json").unlink()
        (config / "privacidad.json").write_text(json.dumps({"datos_a_gemini": False}))
        self.assertTrue(puente_mod.entrena_avisado_de(datos, config), "contestó (aunque fuera «no»)")
        (config / "privacidad.json").write_text(json.dumps({"aviso_entrena": True}))
        self.assertTrue(puente_mod.entrena_avisado_de(datos, config), "lo vio en el instalador")
        (config / "privacidad.json").write_text("{roto")
        self.assertFalse(puente_mod.entrena_avisado_de(datos, config))


if __name__ == "__main__":
    unittest.main()
