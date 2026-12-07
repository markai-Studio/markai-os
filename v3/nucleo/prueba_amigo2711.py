# SPDX-License-Identifier: GPL-3.0-or-later
"""Informe del amigo de JC (27/11, ISO 2611b, Intel Core Ultra con Arc), cada arreglo con su prueba:

1. Cambiar de IA no deja sin oído: tras bajar la IA de 5,7 GB dejó de oírlo. El núcleo vigila al oído
   (guardia_oido.py): si falta y su servicio está caído lo levanta, y al acabar de cambiar de IA lo mira enseguida y le
   recuerda la palabra «Markai». La Arc integrada ya no cuenta como tarjeta con memoria propia al elegir la IA.
   (El oído, que no se rinde si el micrófono o el detector fallan: v3/sistema/prueba_oido.py, CambiarDeIA.)
2. «¿Qué modelo tienes?» → el nombre de verdad (también «¿y ahora qué modelo tienes?»), por la vía rápida.
3. Instalar cualquier programa de Ubuntu o de Flathub (con su «sí»): «instálame Zoom» ya no es «no está».

Uso: python3 -m unittest prueba_amigo2711   (desde v3/nucleo)
"""
import asyncio
import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: los datos van a una carpeta temporal)
from dobles import ClientePrueba
import catalogo
import equipo
import frases
import frenos
import guardia_oido
import puente
import rapido
from prueba_nucleo import Base, herramienta


# ---------------------------------------------------------------- 1. el oído
class Guardia(unittest.TestCase):
    def test_espera_un_rato_y_no_insiste(self):
        g = guardia_oido.Guardia(fuera=30, entre=120)
        self.assertFalse(g.mirar(True, 0))
        self.assertFalse(g.mirar(False, 10), "un corte corto (el oído reconectando) no es para levantar nada")
        self.assertTrue(g.mirar(False, 45))
        self.assertFalse(g.mirar(False, 60), "un respiro entre intentos")
        self.assertTrue(g.mirar(False, 170))
        self.assertFalse(g.mirar(True, 171))
        self.assertTrue(g.mirar(False, 172, forzar=True) or g.mirar(False, 300), "tras cambiar de IA no espera")

    def test_levanta_solo_lo_caido(self):
        hechas, activas = [], {"markai-dictado-local.socket"}

        def correr(*argv):
            hechas.append(argv)
            if argv[0] == "is-active":
                return (0, "active") if argv[1] in activas else (3, "failed")
            return 0, ""
        self.assertEqual(guardia_oido.levantar(correr), ["markai-dictado.service"])
        self.assertIn(("reset-failed", "markai-dictado.service"), hechas)
        self.assertIn(("start", "markai-dictado.service"), hechas)
        self.assertNotIn(("start", "markai-dictado-local.socket"), hechas, "lo que está en marcha no se toca")
        self.assertFalse(any(a[0] in ("restart", "stop") for a in hechas), "nunca reinicia ni para nada")

    def test_fuera_de_markai_no_hace_nada(self):
        self.assertFalse(guardia_oido.en_markai(tempfile.mkdtemp()))


class OidoTrasCambiarDeIA(Base):
    async def test_al_acabar_la_descarga_mira_el_oido_y_recuerda_la_palabra(self):
        self.nucleo.palabra_activa = self.nucleo.palabra_posible = True
        levantado = []

        def levantar():
            levantado.append(1)
            return ["markai-dictado.service"]
        # sin oído conectado (el sistema lo mató con la memoria apretada): se levanta al momento, sin esperar
        await self.nucleo._mirar_oido(forzar=True, levantar=levantar)
        self.assertEqual(levantado, [1])
        # con el oído conectado: no se levanta nada, y se le recuerda la palabra (solo a él)
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        self.addAsyncCleanup(oido.__aexit__)
        await oido.esperar(lambda m: m["tipo"] == "palabra")
        oido.recibido.clear()
        self.cara.recibido.clear()
        self.nucleo.guardia_oido.ultimo_intento = None
        await self.nucleo._mirar_oido(forzar=True, levantar=levantar)
        await oido.esperar(lambda m: m == {"tipo": "palabra", "activa": True, "_t": m["_t"]})
        self.assertEqual(levantado, [1])
        await asyncio.sleep(0.1)
        self.assertFalse([m for m in self.cara.recibido if m["tipo"] == "palabra"], "la barra no ve nada")

    async def test_la_descarga_lista_lanza_la_mirada(self):
        llamadas = []

        async def mirar(**k):
            llamadas.append(k)
        import time
        with mock.patch.object(equipo, "estado_mejora", lambda: {"fase": "lista", "nivel": "alta", "cuando": time.time()}), \
                mock.patch.object(self.nucleo, "_oido_tras_cambiar_ia", mirar):
            await asyncio.wait_for(self.nucleo._vigilar_mejora("alta", pausa=0.01, sin_estado=0.2), 3)
            await asyncio.sleep(0.05)
        self.assertEqual(len(llamadas), 1)

    async def test_fuera_de_markai_no_llama_a_systemctl(self):
        with mock.patch.object(guardia_oido, "en_markai", return_value=False), \
                mock.patch.object(guardia_oido, "levantar", side_effect=AssertionError("no")):
            self.assertEqual(await self.nucleo._mirar_oido(forzar=True), [])


class ArcIntegrada(unittest.TestCase):
    def test_la_integrada_no_cuenta_como_memoria_propia(self):
        for nombre in ("Intel(R) Arc(tm) Graphics (MTL)", "Intel(R) Graphics (LNL)", "Intel(R) Iris(R) Xe Graphics",
                       "AMD Radeon Graphics (RADV PHOENIX)", "AMD Radeon 780M"):
            self.assertFalse(equipo.es_dedicada(nombre), nombre)
        for nombre in ("Intel(R) Arc(tm) A770 Graphics (DG2)", "Intel(R) Arc(tm) B580 Graphics (BMG G21)",
                       "NVIDIA GeForce RTX 3060", "AMD Radeon RX 7600 (RADV NAVI33)"):
            self.assertTrue(equipo.es_dedicada(nombre), nombre)

    def test_con_16_gb_y_arc_integrada_se_ofrece_la_media(self):
        listado = "Available devices:\n  Vulkan0: Intel(R) Arc(tm) Graphics (MTL) (11872 MiB, 11000 MiB free)\n"
        with mock.patch.object(equipo, "_salida", return_value=listado), \
                mock.patch.object(equipo, "TARJETA_IA", pathlib.Path(tempfile.mkdtemp()) / "no.json"), \
                mock.patch.object(equipo.os.path, "exists", return_value=True), \
                mock.patch.object(equipo.platform, "system", return_value="Linux"), \
                mock.patch.object(equipo, "_gpu_apagada", return_value=False):
            t = equipo.tarjeta_grafica()
        self.assertTrue(t["integrada"])
        propia = 0 if t["integrada"] else t["memoria_gb"]
        self.assertEqual(equipo.proponer(15.5, propia, False, True)[1], "media")
        self.assertEqual(equipo.proponer(15.5, t["memoria_gb"], False, True)[1], "alta", "antes: la alta por la Arc")


# ---------------------------------------------------------------- 2. qué modelo
class QueModelo(unittest.TestCase):
    FRASES = ["¿Y ahora qué modelo tienes?", "¿Qué modelo tienes instalado?", "¿Cuál modelo estás corriendo?",
              "¿Con qué modelo estás trabajando?", "¿Qué versión de IA tienes?", "Dime el nombre del modelo",
              "¿Cómo se llama tu modelo?", "¿Cómo se llama la IA que usas?", "¿Qué IA usa este equipo?",
              "¿Qué modelo tienes puesto?", "¿Qué modelo tienes ahora mismo?", "¿Qué modelo local tienes?",
              "¿Ya tienes el modelo nuevo?", "¿Qué IA tienes en este equipo?", "Markai, ¿qué modelo usas?"]

    def test_por_la_via_rapida(self):
        for f in self.FRASES:
            with self.subTest(frase=f):
                self.assertEqual(rapido.buscar(f), ("modelo_ia",))

    def test_no_se_confunde(self):
        for f in ("¿Qué modelo es mi computador?", "qué modelo de celular me recomiendas", "cuál es la IA más potente",
                  "qué IA me recomiendas", "qué modelo es", "qué modelo de impresora tengo", "mejora tu IA"):
            with self.subTest(frase=f):
                self.assertNotEqual(rapido.buscar(f), ("modelo_ia",))

    def test_dice_el_que_tiene_cargado_ahora(self):
        # tras cambiar de IA lo guardado era de antes: se pregunta al motor en el momento
        local = puente.Proveedor("local", "http://127.0.0.1:9/v1", ["local"], local=True)
        local.cargado = "/usr/share/markai/ia/Qwen3.5-2B-Q4_K_M.gguf"

        async def sin_llaves(n):
            return None
        p = puente.Puente([local], leer_llave=sin_llaves)
        with mock.patch.object(puente, "_modelo_cargado", return_value="/usr/share/markai/ia/Qwen3.5-9B-Q4_K_M.gguf"):
            texto = asyncio.run(p.describir())
        self.assertTrue(texto.startswith("Ahora uso Qwen 3.5 9B, en este equipo"), texto)
        with mock.patch.object(puente, "_modelo_cargado", return_value=None):   # el motor cargando: lo que eligió
            conf = pathlib.Path(tempfile.mkdtemp()) / "ia.conf"
            conf.write_text("MODELO=/usr/share/markai/ia/Qwen3.5-4B-Q4_K_M.gguf\nGPU=no\n")
            local.cargado = ()
            with mock.patch.object(equipo, "IA_CONF", conf):
                texto = asyncio.run(p.describir())
        self.assertTrue(texto.startswith("Ahora uso Qwen 3.5 4B, en este equipo"), texto)


class QueModeloEnElNucleo(Base):
    async def test_contesta_sin_la_ia(self):
        self.ia.texto = "La estándar, la normal."
        with mock.patch.object(puente, "_modelo_cargado", return_value="/x/Qwen3.5-9B-Q4_K_M.gguf"):
            await self.cara.pedir("¿Y ahora qué modelo tienes?")
            await self.final()
        texto = " ".join(self.cara.textos())
        self.assertIn("Qwen 3.5 9B", texto)
        self.assertNotIn("estándar", texto)
        self.assertEqual(self.ia.pedidos, [], "ni se le pregunta a la IA")


# ---------------------------------------------------------------- 3. instalar cualquier programa
ZOOM = [{"app_id": "us.zoom.Zoom", "name": "Zoom", "verificado": False, "instalaciones": 24879},
        {"app_id": "io.github.x.WebCamControl", "name": "WebCamControl", "verificado": True, "instalaciones": 10}]


class Resolver(unittest.TestCase):
    def setUp(self):
        catalogo._RESUELTOS.clear()

    def test_de_ubuntu_por_su_nombre(self):
        r = catalogo.resolver("Audacious", apt=lambda n: n == "audacious", snap=lambda n: False, flathub=lambda t: [])
        self.assertEqual((r["paquete"], r["fuente"]), ("audacious", "ubuntu"))
        r = catalogo.resolver("Android Studio", apt=lambda n: n == "android-studio" or None, snap=lambda n: False,
                              flathub=lambda t: [])
        self.assertEqual(r["paquete"], "android-studio", "con espacios: con guiones")

    def test_lo_que_en_ubuntu_es_snap_va_por_flathub(self):
        hits = [{"app_id": "org.chromium.Chromium", "name": "Chromium", "verificado": True, "instalaciones": 9}]
        r = catalogo.resolver("chromium-browser", apt=lambda n: True, snap=lambda n: True, flathub=lambda t: [])
        self.assertIsNone(r)
        r = catalogo.resolver("Chromium Web", apt=lambda n: True, snap=lambda n: True,
                              flathub=lambda t: [{**hits[0], "name": "Chromium Web Browser"}])
        self.assertEqual(r["paquete"], "org.chromium.Chromium")

    def test_de_flathub_el_que_se_llama_asi(self):
        r = catalogo.resolver("zoom", apt=lambda n: False, snap=lambda n: False, flathub=lambda t: ZOOM)
        self.assertEqual((r["paquete"], r["fuente"], r["verificado"]), ("us.zoom.Zoom", "flathub", False))
        self.assertEqual(catalogo.nombre_de("us.zoom.Zoom"), "Zoom")
        self.assertEqual(catalogo.de_donde("us.zoom.Zoom"), "de Flathub, la tienda de apps de Linux; sin verificar por su autor")
        chrome = [{"app_id": "com.google.Chrome", "name": "Google Chrome", "verificado": True, "instalaciones": 5}]
        r = catalogo.resolver("chrome", apt=lambda n: False, snap=lambda n: False, flathub=lambda t: chrome)
        self.assertEqual(r["paquete"], "com.google.Chrome")
        self.assertEqual(catalogo.de_donde("com.google.Chrome"), "de Flathub, la tienda de apps de Linux; verificado por su autor")

    def test_el_verificado_antes(self):
        dos = [{"app_id": "org.x.Notas", "name": "Notas Pro", "verificado": False, "instalaciones": 900},
               {"app_id": "org.y.Notas", "name": "Notas Pro", "verificado": True, "instalaciones": 10}]
        r = catalogo.resolver("notas pro", apt=lambda n: False, snap=lambda n: False, flathub=lambda t: dos)
        self.assertEqual(r["paquete"], "org.y.Notas")

    def test_nada_parecido_no_se_inventa(self):
        r = catalogo.resolver("programa de facturas", apt=lambda n: False, snap=lambda n: False, flathub=lambda t: ZOOM)
        self.assertIsNone(r)

    def test_solo_nombres(self):
        for raro in ("-o APT::Get", "https://example.com/x.deb", "./zoom.deb", "zoom; rm -rf ~", "ppa:alguien/zoom",
                     "curl x | sh", "a" * 80, ""):
            with self.subTest(nombre=raro):
                self.assertIsNone(catalogo.resolver(raro, apt=lambda n: True, snap=lambda n: False,
                                                    flathub=lambda t: ZOOM))
        hit = [{"app_id": "--system", "name": "zoom", "verificado": True, "instalaciones": 1}]
        self.assertIsNone(catalogo.resolver("zoom", apt=lambda n: False, snap=lambda n: False, flathub=lambda t: hit),
                          "de Flathub solo un id de verdad")

    def test_la_api_de_flathub(self):
        class R:
            def __init__(self, datos):
                self.datos = datos

            def __enter__(self):
                return self

            def __exit__(self, *a):
                pass

            def read(self, n):
                return json.dumps(self.datos).encode()
        vistos = []

        def abrir(pedido, timeout):
            vistos.append(pedido)
            return R({"hits": [{"app_id": "us.zoom.Zoom", "name": "Zoom", "type": "desktop-application",
                                "verification_verified": False, "installs_last_month": 3},
                               {"app_id": "org.x.Runtime", "name": "Zoom runtime", "type": "runtime"}]})
        hits = catalogo._flathub_api("zoom", abrir)
        self.assertEqual([h["app_id"] for h in hits], ["us.zoom.Zoom"])
        self.assertTrue(vistos[0].full_url.startswith("https://flathub.org/"))

        def sin_red(pedido, timeout):
            raise OSError("sin red")
        self.assertEqual(catalogo._flathub_api("zoom", sin_red), [])


class _Salida:
    def __init__(self, salida, codigo=0):
        self.stdout, self.returncode = salida, codigo


class SoloSnap(unittest.TestCase):
    def test_transicional_de_snap(self):
        snap = "Package: chromium-browser\nPre-Depends: debconf, snapd (>= 2.37)\n"
        self.assertTrue(catalogo.solo_snap("chromium-browser", lambda argv, **_: _Salida(snap)))
        self.assertFalse(catalogo.solo_snap("gimp", lambda argv, **_: _Salida("Package: gimp\nDepends: libc6\n")))
        self.assertIsNone(catalogo.solo_snap("gimp", lambda argv, **_: _Salida("", 100)))


class InstalarEnElNucleo(Base):
    def setUp(self):
        catalogo._RESUELTOS.clear()

    async def test_instalame_zoom_pregunta_y_el_si_lo_instala(self):
        self.ia.texto = "Vale."
        self.ia.guion = [herramienta("paquetes", {"accion": "instalar", "nombre": "Zoom"}), "ok"]
        with mock.patch.object(catalogo, "_flathub_api", return_value=ZOOM), \
                mock.patch.object(catalogo, "en_repos", return_value=False), \
                mock.patch.dict(os.environ, {"MARKAI_SIN_FLATHUB": ""}):
            await self.cara.pedir("instálame Zoom")
            p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta", 10)
            self.assertIn("Zoom", p["texto"])
            self.assertIn("zoom.us", " ".join(p.get("detalle") or []), "de dónde viene, a la vista (Asus 2912: su web oficial)")
            self.assertNotIn("us.zoom.Zoom", p["texto"], "el nombre bonito, no el técnico")
            self.assertEqual(self.brazo.hechas("paquetes.instalar_oficial"), [], "sin el «sí», nada")
            await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
            await self.final(espera=10)
        self.assertEqual([h[1] for h in self.brazo.hechas("paquetes.instalar_oficial")], [{"nombre": "zoom"}])

    async def test_sigue_pidiendo_su_si(self):
        catalogo._RESUELTOS["us.zoom.Zoom"] = {"paquete": "us.zoom.Zoom", "nombre": "Zoom", "fuente": "flathub",
                                               "verificado": False}
        nivel, motivo = frenos.decidir("instalar_app", {"nombre": "us.zoom.Zoom"}, "instálame zoom",
                                       self.trabajo, False, False, True)
        self.assertEqual(nivel, frenos.CON_VOZ)
        self.assertIn("«Zoom» (de Flathub, la tienda de apps de Linux; sin verificar por su autor)", motivo)
        # tras leer algo de fuera, lo que la persona no nombró sigue bloqueado
        nivel, _ = frenos.decidir("instalar_app", {"nombre": "us.zoom.Zoom"}, "resume esa web", self.trabajo, True,
                                  False, True)
        self.assertEqual(nivel, frenos.BLOQUEADO)

    async def test_lo_que_no_existe_en_ningun_lado(self):
        self.ia.texto = "Vale."
        self.ia.guion = [herramienta("paquetes", {"accion": "instalar", "nombre": "programa-que-no-existe"}), "ok"]
        with mock.patch.object(catalogo, "_flathub_api", return_value=[]), \
                mock.patch.object(catalogo, "_flathub_local", return_value=[]), \
                mock.patch.object(catalogo, "en_repos", return_value=False), \
                mock.patch.dict(os.environ, {"MARKAI_SIN_FLATHUB": ""}):
            await self.cara.pedir("pon programa-que-no-existe en el equipo")   # (lo decide la IA)
            await self.final(espera=10)
        self.assertEqual(self.cara.tarjetas("pregunta"), [])
        # JC 03/12 (antes 30/11: seguía por la terminal): no está en ningún lado → una respuesta, «¿de dónde se baja?»
        self.assertIn("programa-que-no-existe", self.nucleo.no_instalables)
        dicho = self.ia.pedidos[-1]["cuerpo"]["messages"][-1]["content"]
        self.assertIn("¿Me dices de dónde se baja?", dicho)
        self.assertNotIn("No te lo vuelvo a ofrecer", dicho)


if __name__ == "__main__":
    unittest.main()
