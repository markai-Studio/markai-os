# SPDX-License-Identifier: GPL-3.0-or-later
"""El protector de pantalla temporal (JC 20/11: «no hay protector de pantalla antes de suspender»).

Uso: python3 -m unittest prueba_reposo     (desde v3/nucleo)
"""
import asyncio
import os
import pathlib
import struct
import tempfile
import unittest
from unittest import mock

import dobles  # noqa: F401
import reposo


def _evento(objeto, codigo, carga=b""):
    return struct.pack("<II", objeto, ((8 + len(carga)) << 16) | codigo) + carga


class KWinFalso:
    """Un compositor de mentira: ofrece wl_seat y ext_idle_notifier_v1, apunta lo pedido y manda idled / resumed."""

    def __init__(self, ofrece_aviso=True):
        self.ofrece_aviso = ofrece_aviso
        self.pedidos = []
        self.escritor = None
        self.listo = asyncio.Event()

    async def atender(self, lector, escritor):
        self.escritor = escritor
        try:
            while True:
                objeto, x = struct.unpack("<II", await lector.readexactly(8))
                carga = await lector.readexactly((x >> 16) - 8)
                codigo = x & 0xFFFF
                self.pedidos.append((objeto, codigo, carga))
                if (objeto, codigo) == (1, 0):   # sync: la lista de globales y «hecho»
                    globales = [(7, "wl_seat", 9)] + ([(8, "ext_idle_notifier_v1", 2)] if self.ofrece_aviso else [])
                    for nombre, interfaz, version in globales:
                        escritor.write(_evento(2, 0, struct.pack("<I", nombre) + reposo._cadena(interfaz)
                                               + struct.pack("<I", version)))
                    escritor.write(_evento(struct.unpack("<I", carga)[0], 0, struct.pack("<I", 1)))
                if (objeto, codigo) == (5, 1):
                    self.listo.set()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            escritor.close()

    def mandar(self, codigo):
        self.escritor.write(_evento(6, codigo))


class Protocolo(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.ruta = pathlib.Path(tempfile.mkdtemp(prefix="mk-wl-")) / "wayland-9"

    async def servir(self, kwin):
        servidor = await asyncio.start_unix_server(kwin.atender, str(self.ruta))
        self.addCleanup(servidor.close)

    async def test_pide_el_aviso_y_lo_entiende(self):
        kwin = KWinFalso()
        await self.servir(kwin)
        avisos = reposo.Inactividad(self.ruta, 120000).avisos()
        siguiente = asyncio.ensure_future(avisos.__anext__())
        await asyncio.wait_for(kwin.listo.wait(), 3)
        # se enlazan el asiento (global 7) y el avisador (global 8) con su nombre de interfaz, versión 1
        binds = [c for o, k, c in kwin.pedidos if (o, k) == (2, 0)]
        self.assertEqual(binds[0], struct.pack("<I", 7) + reposo._cadena("wl_seat") + struct.pack("<II", 1, 4))
        self.assertEqual(binds[1], struct.pack("<I", 8) + reposo._cadena("ext_idle_notifier_v1") + struct.pack("<II", 1, 5))
        # get_idle_notification(id 6, 120000 ms, asiento 4): el que respeta los vídeos (no el «input idle» de la v2)
        self.assertIn((5, 1, struct.pack("<III", 6, 120000, 4)), kwin.pedidos)
        kwin.mandar(0)
        self.assertTrue(await asyncio.wait_for(siguiente, 3))
        kwin.mandar(1)
        self.assertFalse(await asyncio.wait_for(avisos.__anext__(), 3))
        await avisos.aclose()

    async def test_sin_el_protocolo(self):
        await self.servir(KWinFalso(ofrece_aviso=False))
        with self.assertRaises(reposo.SinProtocolo):
            async for _ in reposo.Inactividad(self.ruta, 1000).avisos():
                pass

    async def test_error_del_compositor(self):
        async def atender(lector, escritor):
            await lector.readexactly(8)
            escritor.write(_evento(1, 0, struct.pack("<II", 1, 2) + reposo._cadena("roto")))
            await escritor.drain()
            escritor.close()
        servidor = await asyncio.start_unix_server(atender, str(self.ruta))
        self.addCleanup(servidor.close)
        with self.assertRaises(ConnectionError):
            async for _ in reposo.Inactividad(self.ruta, 1000).avisos():
                pass


class Cuando(unittest.TestCase):
    def setUp(self):
        self.config = pathlib.Path(tempfile.mkdtemp(prefix="mk-cfg-"))

    def test_de_serie_dos_minutos(self):
        self.assertEqual(reposo.segundos(self.config, {}), 120)

    def test_antes_de_que_plasma_oscurezca_o_bloquee(self):
        (self.config / "powerdevilrc").write_text("[AC][Display]\nDimDisplayIdleTimeoutSec=150\n"
                                                  "[Battery][Display]\nDimDisplayIdleTimeoutSec=-1\n")
        self.assertEqual(reposo.segundos(self.config, {}), 90)          # 1 min antes de oscurecer
        (self.config / "powerdevilrc").write_text("[Battery][Display]\nDimDisplayIdleTimeoutSec=60\n")
        self.assertEqual(reposo.segundos(self.config, {}), 30)          # muy pronto: a la mitad
        (self.config / "powerdevilrc").unlink()
        (self.config / "kscreenlockerrc").write_text("[Daemon]\nTimeout=2\n")
        self.assertEqual(reposo.segundos(self.config, {}), 60)
        (self.config / "kscreenlockerrc").write_text("[Daemon]\nAutolock=false\nTimeout=1\n")
        self.assertEqual(reposo.segundos(self.config, {}), 120)         # sin bloqueo automático no cuenta

    def test_lo_que_pide_la_persona(self):
        self.assertEqual(reposo.segundos(self.config, {"minutos": 5}), 300)
        self.assertEqual(reposo.segundos(self.config, {"minutos": 99}), 600)
        self.assertEqual(reposo.segundos(self.config, {"minutos": "x"}), 120)
        self.assertFalse(reposo.activo({"activo": False}))
        self.assertTrue(reposo.activo({}))
        self.assertEqual(reposo.cual({"cual": "Olas"}), "Olas")
        self.assertEqual(reposo.cual({"cual": "../../x"}), "Onde")        # un nombre de archivo, nunca una ruta
        self.assertEqual(reposo.cual({}), "Onde")                         # JC 22/11: el de serie es Onde

    def test_cuando_se_queda_quieto(self):
        self.assertEqual(reposo.apaga_pantalla(self.config), 600)       # Plasma 6 de serie: 10 min
        (self.config / "powerdevilrc").write_text("[AC][Display]\nTurnOffDisplayIdleTimeoutSec=300\n"
                                                  "DimDisplayIdleTimeoutSec=60\n[AC][SuspendAndShutdown]\n"
                                                  "AutoSuspendIdleTimeoutSec=900\n")
        self.assertEqual(reposo.apaga_pantalla(self.config), 300)       # oscurecer no apaga: sigue viéndose


class Elegir(unittest.TestCase):
    """JC 22/11: «pon el protector Corona» / «cambia el protector» lo guardan en protector.json (sin tocar lo demás)."""

    def setUp(self):
        self.config = pathlib.Path(tempfile.mkdtemp(prefix="mk-cfg-"))
        p = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.config)})
        p.start()
        self.addCleanup(p.stop)

    def guardado(self):
        import json
        return json.loads((self.config / "markai" / "protector.json").read_text())

    def test_por_nombre(self):
        self.assertEqual(reposo.elegir("corona"), "Corona")
        self.assertEqual(self.guardado(), {"cual": "Corona", "activo": True})
        self.assertEqual(reposo.elegir("resonancia"), "Risonanza")
        self.assertEqual(reposo.cual(), "Risonanza")
        self.assertIsNone(reposo.elegir("../../x"))
        self.assertEqual(reposo.cual(), "Risonanza")
        self.assertEqual([p.name for p in (self.config / "markai").glob(".protector*")], [], "sin restos a medias")

    def test_el_siguiente_y_respeta_lo_demas(self):
        (self.config / "markai").mkdir()
        (self.config / "markai" / "protector.json").write_text('{"minutos": 5, "activo": false}')
        vistos = [reposo.elegir() for _ in range(5)]
        self.assertEqual(vistos, ["Corona", "Risonanza", "Esfera", "Onde", "Corona"])
        self.assertEqual(self.guardado(), {"minutos": 5, "activo": True, "cual": "Corona"})

    def test_cada_uno_tiene_su_archivo(self):
        qml = pathlib.Path(__file__).resolve().parent.parent / "cara" / "qml"
        for c in reposo.PROTECTORES:
            self.assertTrue((qml / f"Protector{c}.qml").is_file(), c)
        for n in ("onde-768.mp4", "onde.jpg", "corona-768.mp4", "corona-1080.mp4", "corona.jpg",
                  "risonanza-768.mp4", "risonanza-1080.mp4", "risonanza.jpg"):
            self.assertTrue((qml / "protectores" / n).is_file(), n)
        self.assertTrue((qml / "onde.frag").is_file())

    def test_frases(self):
        import rapido
        for frase, esperado in (("pon el protector Corona", "corona"),
                                ("Markai, cambia el protector a risonanza", "risonanza"),
                                ("ponme el protector de pantalla de ondas", "ondas"),
                                ("usa la esfera como protector", "esfera"), ("quiero el protector Onde", "onde"),
                                ("cambia el protector", None), ("pon otro protector", None),
                                ("cambia el salvapantallas", None),
                                ("¿qué protectores hay?", "?"), ("pon el protector", "?")):
            self.assertEqual(rapido.buscar(frase), ("protector", esperado), frase)
            if esperado not in (None, "?"):
                self.assertIn(esperado, reposo.NOMBRES)
        for otra in ("pon corona", "el protector solar", "abre documentos"):
            self.assertNotEqual((rapido.buscar(otra) or ("",))[0], "protector", otra)


class ConQueFondo(unittest.TestCase):
    def setUp(self):
        self.config = pathlib.Path(tempfile.mkdtemp(prefix="mk-cfg-"))
        self.fondos = pathlib.Path(tempfile.mkdtemp(prefix="mk-fondos-"))
        for nombre in ("Markai", "Markai-Duna"):
            (self.fondos / nombre / "contents" / "images").mkdir(parents=True)
            for tam in ("1366x768.jpg", "1920x1080.jpg"):
                (self.fondos / nombre / "contents" / "images" / tam).write_bytes(b"x")
        self.env = mock.patch.object(reposo, "FONDOS", self.fondos)
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_el_de_serie(self):
        self.assertTrue(reposo.fondo_actual(self.config).endswith("/Markai/contents/images/1920x1080.jpg"))

    def test_el_fondo_vivo(self):
        (self.config / "plasma-org.kde.plasma.desktop-appletsrc").write_text(
            "[Containments][1][Wallpaper][org.markai.vivo][General]\nVideo=duna\n")
        self.assertTrue(reposo.fondo_actual(self.config).endswith("/Markai-Duna/contents/images/1920x1080.jpg"))

    def test_una_imagen_suya(self):
        foto = self.config / "mi foto.png"
        foto.write_bytes(b"x")
        (self.config / "plasma-org.kde.plasma.desktop-appletsrc").write_text(
            f"[Containments][1][Wallpaper][org.kde.image][General]\nImage=file://{foto}\n")
        self.assertEqual(reposo.fondo_actual(self.config), foto.resolve().as_uri())

    def test_nada(self):
        with mock.patch.object(reposo, "FONDOS", self.config / "no-hay"):
            self.assertEqual(reposo.fondo_actual(self.config), "")


class Reglas(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.mandado = []
        self.bloqueada = False
        self.ocupado = False

        async def bloqueada():
            return self.bloqueada
        self.r = reposo.Reposo(self.mandado.append, bloqueada, ocupado=lambda: self.ocupado)
        for nombre, valor in (("bloqueo_de_plasma", mock.AsyncMock(return_value=False)),
                              ("fondo_actual", mock.Mock(return_value="file:///f.jpg")),
                              ("ajustes", mock.Mock(return_value={}))):
            p = mock.patch.object(reposo, nombre, valor)
            p.start()
            self.addCleanup(p.stop)

    async def test_sale_y_se_quita(self):
        await self.r.quieto_ya()
        self.assertEqual(self.mandado, [{"tipo": "protector", "accion": "muestra", "cual": "Onde",
                                         "fondo": "file:///f.jpg"}])
        self.r.volvio()
        self.assertEqual(self.mandado[-1], {"tipo": "protector", "accion": "quita"})
        self.assertFalse(self.r.visible)

    async def test_nunca_con_la_pantalla_bloqueada(self):
        self.bloqueada = True
        tarea = asyncio.ensure_future(self.r.quieto_ya())
        await asyncio.sleep(0.05)
        self.assertEqual(self.mandado, [])
        self.r.volvio()
        tarea.cancel()

    async def test_si_se_bloquea_mientras_se_ve_se_quita(self):
        self.r.REVISAR = 0.02
        await self.r.quieto_ya()
        self.bloqueada = True
        await asyncio.sleep(0.1)
        self.assertEqual(self.mandado[-1], {"tipo": "protector", "accion": "quita"})
        self.assertFalse(self.r.visible)

    async def test_con_la_pantalla_apagada_se_queda_quieto(self):
        """Plasma apaga la pantalla: el protector deja de animarse (una vez) pero no se quita."""
        self.r.REVISAR = 0.02
        with mock.patch.object(reposo, "apaga_pantalla", mock.Mock(return_value=120)), \
                mock.patch.object(reposo, "segundos", mock.Mock(return_value=120)):
            await self.r.quieto_ya()
            await asyncio.sleep(0.15)
        self.assertEqual([m["accion"] for m in self.mandado], ["muestra", "quieto"])
        self.assertTrue(self.r.visible)
        self.r.volvio()
        self.assertEqual(self.mandado[-1]["accion"], "quita")

    async def test_no_tapa_al_agente_trabajando(self):
        self.ocupado = True
        tarea = asyncio.ensure_future(self.r.quieto_ya())
        await asyncio.sleep(0.05)
        self.assertEqual(self.mandado, [])
        tarea.cancel()

    async def test_apagado_por_la_persona(self):
        with mock.patch.object(reposo, "ajustes", mock.Mock(return_value={"activo": False})):
            await self.r.quieto_ya()
        self.assertEqual(self.mandado, [])

    async def test_sin_wayland_no_hace_nada(self):
        with mock.patch.dict(os.environ, {"WAYLAND_DISPLAY": "no-existe", "XDG_RUNTIME_DIR": "/nonexistent"}):
            self.assertIsNone(reposo.socket_wayland())


class EnElNucleo(unittest.IsolatedAsyncioTestCase):
    async def test_elegir_por_voz_y_en_configura(self):
        import frases
        from nucleo import Nucleo
        config = pathlib.Path(tempfile.mkdtemp(prefix="mk-cfg-"))
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(config)}):
            n = Nucleo()
            tarjetas = []
            n.tarjeta = lambda id_t, clase, texto, *a, **k: tarjetas.append((clase, texto))
            await n._atender_pedido("pon el protector Corona")
            self.assertEqual(reposo.cual(), "Corona")
            self.assertEqual(tarjetas[-1], ("hecho", frases.frase("protector_puesto", nombre="Corona",
                                                                   como=frases.frase("protector_como_Corona"))))
            await n._atender_pedido("¿qué protectores hay?")
            self.assertIn("Corona", tarjetas[-1][1])
            self.assertEqual(reposo.cual(), "Corona")
            await n._accion_de_fila(("protector",))                      # la fila de «configura»: el siguiente
            self.assertEqual(reposo.cual(), "Risonanza")

    async def test_ventana_de_preferencias_comparte_el_ajuste(self):
        """JC 02/12: «Protector de pantalla» en Preferencias: elegir con un clic guarda en el mismo protector.json que la
        voz, solo vale uno de los cuatro, y un cambio por voz se le avisa a la ventana (sin abrirla)."""
        from nucleo import Nucleo
        config = pathlib.Path(tempfile.mkdtemp(prefix="mk-cfg-"))
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(config)}):
            n = Nucleo()
            enviados = []
            n.enviar = enviados.append
            n.clientes["cara"] = "cara"
            n.bloqueada = mock.AsyncMock(return_value=False)
            self.assertTrue(await n._abrir_protectores())
            ajustes = enviados[-1]
            self.assertEqual((ajustes["tipo"], ajustes["abre"], ajustes["cual"]), ("protector.ajustes", True, "Onde"))
            self.assertEqual([x["cual"] for x in ajustes["lista"]], list(reposo.PROTECTORES))
            self.assertTrue(all(x["como"] for x in ajustes["lista"]))
            await n._elegir_protector_ajustes("Corona")
            self.assertEqual(reposo.cual(), "Corona")
            self.assertEqual((enviados[-1]["cual"], enviados[-1]["abre"]), ("Corona", False))
            antes = len(enviados)
            await n._elegir_protector_ajustes("../../x")   # fuera de la lista: nada
            await n._elegir_protector_ajustes("corona")    # solo los nombres de la lista, tal cual
            self.assertEqual((reposo.cual(), len(enviados)), ("Corona", antes))
            n.tarjeta = lambda *a, **k: None
            await n._poner_protector("risonanza", "t1")    # por voz: la ventana abierta se entera
            self.assertEqual(reposo.cual(), "Risonanza")
            self.assertTrue(any(m.get("tipo") == "protector.ajustes" and m["cual"] == "Risonanza" and not m["abre"]
                                for m in enviados))
            n.bloqueada = mock.AsyncMock(return_value=True)   # con la pantalla bloqueada, nada
            enviados.clear()
            self.assertFalse(await n._abrir_protectores())
            self.assertEqual(enviados, [])
            n.bloqueada = mock.AsyncMock(return_value=False)
            n.clientes.clear()                                 # sin cara, tampoco
            self.assertFalse(await n._abrir_protectores())

    async def test_una_tarjeta_quita_el_protector(self):
        from nucleo import Nucleo
        n = Nucleo()
        n.reposo = reposo.Reposo(n.enviar, mock.AsyncMock(return_value=False))
        n.reposo.visible = True
        enviados = []
        real = n.enviar

        def apuntar(msg):
            enviados.append(msg["tipo"])
            real(msg)
        n.reposo.enviar = apuntar
        n.enviar({"tipo": "estado", "estado": "reposo"})
        self.assertTrue(n.reposo.visible)                        # el reposo del agente no lo quita
        n.enviar({"tipo": "tarjeta", "id": "t1", "clase": "alarma", "texto": "La reunión"})
        self.assertFalse(n.reposo.visible)
        self.assertEqual(enviados, ["protector"])


if __name__ == "__main__":
    unittest.main()
