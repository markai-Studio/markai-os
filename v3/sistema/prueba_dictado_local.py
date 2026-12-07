"""dictado_local · el dictado sin internet (Canary con sherpa-onnx): huellas, encierro, servicio, bajada y empaquetado.
python3 v3/sistema/prueba_dictado_local.py

Sin el modelo, todo se prueba con dobles (también en el Mac). Con el modelo en el equipo (/usr/lib/markai/dictado, en
Linux x86-64), además se oyen las frases del banco de voz con Canary de verdad.
"""
import asyncio
import bz2
import ctypes
import hashlib
import io
import json
import pathlib
import platform
import re
import shutil
import socket
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
import urllib.error
from unittest import mock

AQUI = pathlib.Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(AQUI.parent / "nucleo"))
import dictado_local as d  # noqa: E402

BANCO = RAIZ / "sistema/voz-banco/markai-medir-voz.sh"


def wav16(muestras):
    datos = struct.pack(f"<{len(muestras)}h", *muestras)
    return (b"RIFF" + struct.pack("<I", 36 + len(datos)) + b"WAVEfmt " +
            struct.pack("<IHHIIHH", 16, 1, 1, 16000, 32000, 2, 16) + b"data" + struct.pack("<I", len(datos)) + datos)


class Huellas(unittest.TestCase):
    """Las descargas y sus huellas son las del banco que se midió en el Asus (no otras)."""

    def test_las_del_banco(self):
        banco = BANCO.read_text()
        gh = re.search(r'^GH = "([^"]+)"', banco, re.M).group(1)
        for nombre in ("sherpa", "canary"):
            m = re.search(rf'"{nombre}": \(f"\{{GH\}}([^"]+)", (\d+),\s*"([0-9a-f]{{64}})"', banco)
            self.assertIsNotNone(m, nombre)
            url, tamano, sha, _ = d.PIEZAS[nombre]
            self.assertEqual(url, gh + m.group(1), nombre)
            self.assertEqual(tamano, int(m.group(2)), nombre)
            self.assertEqual(sha, m.group(3), nombre)
            self.assertTrue(url.startswith("https://github.com/k2-fsa/sherpa-onnx/releases/download/"), url)

    def test_cada_archivo_con_su_huella(self):
        for rel, (tamano, sha) in d.ARCHIVOS.items():
            self.assertRegex(sha, r"^[0-9a-f]{64}$", rel)
            self.assertGreater(tamano, 0)
        sacados = sorted(r for _, _, _, quiero in d.PIEZAS.values() for r in quiero.values())
        self.assertEqual(sacados, sorted(d.ARCHIVOS), "lo que se saca es justo lo que se comprueba")
        self.assertLess(sum(t for t, _ in d.ARCHIVOS.values()), 250_000_000)

    def test_licencias_con_sus_huellas(self):
        canary = (AQUI / "modelos/LICENCIA-canary.txt").read_text()
        sherpa = (AQUI / "modelos/LICENCIA-sherpa-onnx.txt").read_text()
        self.assertIn("CC BY 4.0", canary)
        self.assertIn("creativecommons.org/licenses/by/4.0", canary)
        self.assertIn("NVIDIA", canary)
        self.assertIn("Apache License", sherpa)
        self.assertIn("MIT License", sherpa)   # su onnxruntime
        for nombre, texto in (("canary", canary), ("sherpa", sherpa)):
            self.assertIn(d.PIEZAS[nombre][2], texto)
        for rel, (_, sha) in d.ARCHIVOS.items():
            self.assertIn(sha, canary if rel.startswith("canary/") else sherpa, rel)


class Estructuras(unittest.TestCase):
    """La C API de sherpa-onnx 1.13.8 vista desde ctypes: mismo tamaño y mismas posiciones que el compilador."""

    def test_tamano_y_posiciones(self):
        self.assertEqual(ctypes.sizeof(d._Config), d.TAMANO_CONFIG)
        for campo, esperado in d.POSICIONES.items():
            tipo, posicion = d._Config, 0
            for parte in campo.split("."):
                descriptor = getattr(tipo, parte)
                posicion += descriptor.offset
                tipo = dict(tipo._fields_)[parte]
            self.assertEqual(posicion, esperado, campo)


class DondeEsta(unittest.TestCase):
    def carpeta(self, base, tamanos=True):
        for rel, (tamano, _) in d.ARCHIVOS.items():
            f = base / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            with open(f, "wb") as g:
                g.truncate(tamano if tamanos else 10)   # disperso: no ocupa
        return base

    def test_solo_se_carga_de_usr_lib(self):
        """Revisión 25/11: lo bajado (de un usuario sin privilegios) nunca se carga; solo /usr/lib/markai/dictado."""
        self.assertEqual(d.CARPETAS, [d.DE_LA_ISO])
        self.assertEqual(d.DE_LA_ISO, pathlib.Path("/usr/lib/markai/dictado"))

    def test_completa_y_listo(self):
        t = pathlib.Path(tempfile.mkdtemp(prefix="markai-dict-"))
        self.addCleanup(shutil.rmtree, t, True)
        iso, bajado = t / "iso", t / "bajado"
        with mock.patch.object(d, "BAJADO", bajado), mock.patch.object(d, "CARPETAS", [iso]), \
                mock.patch.dict("os.environ", {"XDG_RUNTIME_DIR": str(t)}):
            self.assertIsNone(d.buscar())
            self.carpeta(bajado / "v1")
            (bajado / "listo").write_text("ok")   # como lo dejaba la bajada de antes del 25/11
            self.assertIsNone(d.buscar(), "lo bajado no se carga: primero pasa a /usr/lib")
            self.carpeta(iso)
            self.assertEqual(d.buscar(), iso)
            self.assertFalse(d.listo(), "sin el socket de la sesión no se dicta en el equipo")
            (t / "markai").mkdir()
            (t / "markai/dictado-local.sock").write_text("")
            self.assertTrue(d.listo())
            self.carpeta(iso, tamanos=False)
            self.assertIsNone(d.buscar(), "un archivo de otro tamaño: esa carpeta no vale")

    def test_librerias_que_no_son_las_buenas_no_se_cargan(self):
        t = pathlib.Path(tempfile.mkdtemp(prefix="markai-dict-"))
        self.addCleanup(shutil.rmtree, t, True)
        self.carpeta(t)
        with self.assertRaises(OSError):
            d.Canary(t)   # huellas de ceros: ni se abre la librería


class Muestras(unittest.TestCase):
    def test_de_wav_a_float(self):
        p, n, _g = d.muestras_de(wav16([0, 16384, -32768, 32767]))
        self.assertEqual(n, 4)
        self.assertEqual([round(p[i], 4) for i in range(n)], [0.0, 0.5, -1.0, round(32767 / 32768, 4)])

    def test_sin_numpy(self):
        with mock.patch.dict(sys.modules, {"numpy": None}):
            p, n, _g = d.muestras_de(wav16([0, -16384]))
        self.assertEqual([p[i] for i in range(n)], [0.0, -0.5])

    def test_no_es_wav(self):
        with self.assertRaises(ValueError):
            d.muestras_de(b"hola")


class MotorFalso:
    def __init__(self, texto="hola markai", espera=0.0, roto=False):
        self.texto, self.espera, self.roto, self.oidas = texto, espera, roto, []

    def oir(self, muestras):
        _, n = muestras
        self.oidas.append(n)
        time.sleep(self.espera)
        if self.roto:
            raise OSError("se cayó")
        return self.texto

    def cerrar(self):
        pass


class ElServicio(unittest.IsolatedAsyncioTestCase):
    """El servicio de la sesión y lo que usa el oído, por un socket de verdad (con un motor falso)."""

    async def arrancar(self, servicio, dormir=60.0, de_systemd=False):
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="md-", dir="/tmp"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.ruta = self.dir / "s.sock"
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(str(self.ruta))
        sock.listen(4)
        sock.setblocking(False)
        self.tarea = asyncio.create_task(servicio.vivir(sock, dormir=dormir, de_systemd=de_systemd))
        self.addAsyncCleanup(self.parar)

    async def parar(self):
        self.tarea.cancel()
        try:
            await self.tarea
        except (asyncio.CancelledError, Exception):
            pass

    async def test_oir_preparar_y_estado(self):
        motor = MotorFalso("Markai, abre el correo.")
        cargas = []
        s = d.Servicio(carpeta=pathlib.Path("/nada"), fabrica=lambda c: cargas.append(c) or motor)
        await self.arrancar(s)
        self.assertTrue(await asyncio.to_thread(d.preparar, self.ruta))
        for _ in range(50):
            if s.motor is not None:
                break
            await asyncio.sleep(0.02)
        self.assertIs(s.motor, motor, "preparar carga el modelo sin esperar a la frase")
        texto = await asyncio.to_thread(d.oir, wav16([100] * 16000), 5, self.ruta)
        self.assertEqual(texto, "Markai, abre el correo.")
        self.assertEqual(motor.oidas, [16000])
        self.assertEqual(len(cargas), 1, "se carga una sola vez")
        estado = await asyncio.to_thread(d._pedir, {"tipo": "estado"}, b"", 2, self.ruta)
        self.assertEqual(estado, {"ok": True, "cargado": True, "modelo": "canary-180m-flash"})

    async def test_fallos_dichos_no_colgados(self):
        s = d.Servicio(motor=MotorFalso(roto=True))
        await self.arrancar(s)
        with self.assertRaises(OSError):
            await asyncio.to_thread(d.oir, wav16([1] * 1600), 5, self.ruta)
        r = await asyncio.to_thread(d._pedir, {"tipo": "oir", "bytes": d.MAX_BYTES + 1}, b"", 2, self.ruta)
        self.assertEqual(r, {"ok": False, "error": "tamaño"})
        r = await asyncio.to_thread(d._pedir, {"tipo": "otro"}, b"", 2, self.ruta)
        self.assertFalse(r["ok"])

    async def test_sin_modelo_falla_y_el_oido_lo_sabe(self):
        with mock.patch.object(d, "CARPETAS", [pathlib.Path("/no/existe")]):
            s = d.Servicio()
            await self.arrancar(s)
            with self.assertRaises(OSError):
                await asyncio.to_thread(d.oir, wav16([1] * 1600), 5, self.ruta)

    async def test_sin_servicio_el_cliente_no_se_cuelga(self):
        t0 = time.monotonic()
        self.assertFalse(d.preparar(pathlib.Path("/tmp/markai-no-existe.sock")))
        with self.assertRaises(OSError):
            d.oir(wav16([1] * 100), 1, pathlib.Path("/tmp/markai-no-existe.sock"))
        self.assertLess(time.monotonic() - t0, 1.0)

    async def test_lento_corta_al_tope(self):
        s = d.Servicio(motor=MotorFalso(espera=2.0))
        await self.arrancar(s)
        t0 = time.monotonic()
        with self.assertRaises(OSError):   # TimeoutError es un OSError: el oído pasa a la nube
            await asyncio.to_thread(d.oir, wav16([1] * 1600), 0.5, self.ruta)
        self.assertLess(time.monotonic() - t0, 1.5)

    async def test_se_duerme_sin_pedidos(self):
        s = d.Servicio(motor=MotorFalso())
        await self.arrancar(s, dormir=0.2, de_systemd=True)
        await asyncio.wait_for(self.tarea, 5)   # se va solo: systemd lo despierta con el siguiente pedido
        self.assertTrue(self.ruta.exists(), "Asus 30/11: al dormirse no borra la puerta de systemd")
        s2 = d.Servicio(motor=MotorFalso())
        await self.arrancar(s2, dormir=0.2, de_systemd=False)
        for _ in range(100):
            if s2.motor is None:
                break
            await asyncio.sleep(0.05)
        self.assertIsNone(s2.motor, "a mano: suelta el modelo y sigue escuchando")


def tar_bz2(miembros):
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w:bz2") as tar:
        for nombre, datos in miembros.items():
            info = tarfile.TarInfo(nombre)
            info.size = len(datos)
            tar.addfile(info, io.BytesIO(datos))
    return b.getvalue()


class Respuesta(io.BytesIO):
    def __init__(self, datos, status):
        super().__init__(datos)
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class LaBajada(unittest.TestCase):
    """Tras una actualización por USB: se baja una vez, con las huellas comprobadas; lo malo se borra."""

    def setUp(self):
        self.t = pathlib.Path(tempfile.mkdtemp(prefix="markai-bajar-"))
        self.addCleanup(shutil.rmtree, self.t, True)
        contenido = {"lib/libsherpa-onnx-c-api.so": b"c-api" * 100, "lib/libonnxruntime.so": b"ort" * 50,
                     "canary/encoder.int8.onnx": b"enc" * 70, "canary/decoder.int8.onnx": b"dec" * 30,
                     "canary/tokens.txt": "hola\n".encode()}
        self.archivos = {r: (len(b), hashlib.sha256(b).hexdigest()) for r, b in contenido.items()}
        self.servidos, piezas = {}, {}
        for nombre, quiero in (("sherpa", {"s/lib/libsherpa-onnx-c-api.so": "lib/libsherpa-onnx-c-api.so",
                                           "s/lib/libonnxruntime.so": "lib/libonnxruntime.so", "s/bin/otro": None}),
                               ("canary", {f"c/{n}": f"canary/{n}" for n in ("encoder.int8.onnx", "decoder.int8.onnx",
                                                                             "tokens.txt")})):
            miembros = {m: (contenido[r] if r else b"no se usa") for m, r in quiero.items()}
            datos = tar_bz2(miembros)
            url = f"https://ejemplo/{nombre}.tar.bz2"
            self.servidos[url] = datos
            piezas[nombre] = (url, len(datos), hashlib.sha256(datos).hexdigest(),
                              {m: r for m, r in quiero.items() if r})
        self.parches = [mock.patch.object(d, "PIEZAS", piezas), mock.patch.object(d, "ARCHIVOS", self.archivos),
                        mock.patch.object(d, "BAJADO", self.t / "estado"),
                        mock.patch.object(d, "DE_LA_ISO", self.t / "iso"),
                        mock.patch.object(d, "CARPETAS", [self.t / "iso"]),
                        mock.patch.object(d, "LIMITE_BPS", 0)]
        for p in self.parches:
            p.start()
            self.addCleanup(p.stop)
        self.pedidos = []

    def abrir(self, pedido, timeout=None, cortar_en=None):
        url, rango = pedido.full_url, pedido.get_header("Range")
        self.pedidos.append((url, rango))
        datos = self.servidos[url]
        desde = int(re.match(r"bytes=(\d+)-", rango).group(1)) if rango else 0
        if desde >= len(datos):
            raise urllib.error.HTTPError(url, 416, "rango", {}, None)
        trozo = datos[desde:]
        if cortar_en and not desde:
            trozo = trozo[:cortar_en]
        return Respuesta(trozo, 206 if desde else 200)

    def test_baja_comprueba_y_deja_listo(self):
        r = d.bajar(base=self.t / "estado", abrir=self.abrir, maquina="x86_64", medida=lambda: False)
        self.assertEqual(r, 0)
        self.assertIsNone(d.buscar(), "bajado aún no vale: falta que root lo pase a /usr/lib")
        self.assertEqual(d.comprobar(self.t / "estado/v1"), [])
        self.assertFalse((self.t / "estado/v1/bin").exists(), "solo lo que se usa")
        self.assertEqual(sorted(p.name for p in (self.t / "estado").iterdir()), ["v1"],
                         "los .tar.bz2 no se quedan ocupando sitio")
        n = len(self.pedidos)
        self.assertEqual(d.bajar(base=self.t / "estado", abrir=self.abrir, maquina="x86_64", medida=lambda: False), 0)
        self.assertEqual(len(self.pedidos), n, "bajado y bueno: no se baja otra vez")
        # el paso de root: a /usr/lib (aquí, «iso»), 0644 y 0755, y lo bajado fuera
        self.assertEqual(d.pasar(self.t / "estado/v1", self.t / "iso"), 0)
        self.assertEqual(d.buscar(), self.t / "iso")
        self.assertEqual(d.comprobar(self.t / "iso"), [])
        for f in (self.t / "iso").rglob("*"):
            self.assertEqual(f.stat().st_mode & 0o777, 0o755 if f.is_dir() else 0o644, f)
        self.assertEqual((self.t / "iso").stat().st_mode & 0o777, 0o755)
        self.assertEqual(d.limpiar(self.t / "estado"), 0)
        self.assertFalse((self.t / "estado/v1").exists(), "lo bajado, ya pasado, fuera")
        n = len(self.pedidos)
        self.assertEqual(d.bajar(base=self.t / "estado", abrir=self.abrir, maquina="x86_64", medida=lambda: False), 0)
        self.assertEqual(len(self.pedidos), n, "una sola vez: ya está, no se baja nada")

    def test_pasar_mira_todas_las_huellas(self):
        """Revisión 25/11: también la de los .onnx (antes solo su tamaño), y sobre lo mismo que se copia."""
        self.assertEqual(d.bajar(base=self.t / "estado", abrir=self.abrir, maquina="x86_64", medida=lambda: False), 0)
        v1 = self.t / "estado/v1"
        enc = v1 / "canary/encoder.int8.onnx"
        bueno = enc.read_bytes()
        enc.write_bytes(bytes([bueno[0] ^ 1]) + bueno[1:])   # mismo tamaño, otro contenido
        self.assertEqual(d.pasar(v1, self.t / "iso"), 1)
        self.assertFalse((self.t / "iso").exists(), "nada a medias")
        self.assertFalse(list(self.t.glob(".iso.*")), "ni la carpeta de paso")
        self.assertIsNone(d.buscar())
        # un enlace (a lo bueno o a otra cosa) no se sigue
        enc.unlink()
        (self.t / "otro.onnx").write_bytes(bueno)
        enc.symlink_to(self.t / "otro.onnx")
        self.assertEqual(d.pasar(v1, self.t / "iso"), 1)
        self.assertFalse((self.t / "iso").exists())
        # con lo bueno sí, y uno a medias de antes se cambia entero
        enc.unlink()
        enc.write_bytes(bueno)
        (self.t / "iso/lib").mkdir(parents=True)
        (self.t / "iso/lib/sobra").write_text("x")
        self.assertEqual(d.pasar(v1, self.t / "iso"), 0)
        self.assertFalse((self.t / "iso/lib/sobra").exists())
        self.assertEqual(d.comprobar(self.t / "iso"), [])
        # sin nada bajado: nada que hacer
        self.assertEqual(d.pasar(self.t / "no-hay", self.t / "otra"), 0)
        self.assertFalse((self.t / "otra").exists())

    def test_limpiar_no_borra_lo_bueno_sin_pasar(self):
        self.assertEqual(d.bajar(base=self.t / "estado", abrir=self.abrir, maquina="x86_64", medida=lambda: False), 0)
        d.limpiar(self.t / "estado")
        self.assertEqual(d.comprobar(self.t / "estado/v1"), [], "si root no lo pasó, se queda para otra vez")

    def test_huella_mala_se_borra_y_no_queda_nada(self):
        url = d.PIEZAS["canary"][0]
        self.servidos[url] = self.servidos[url][:-1] + bytes([self.servidos[url][-1] ^ 1])   # mismo tamaño, otro contenido
        r = d.bajar(base=self.t / "estado", abrir=self.abrir, maquina="x86_64", medida=lambda: False)
        self.assertEqual(r, 1)
        self.assertFalse((self.t / "estado/v1").exists())
        self.assertFalse(list((self.t / "estado").glob("canary*")), "lo que no cuadra se borra")
        self.assertIsNone(d.buscar())

    def test_un_archivo_de_dentro_cambiado_no_vale(self):
        nombre = "sherpa"
        url = d.PIEZAS[nombre][0]
        datos = tar_bz2({"s/lib/libsherpa-onnx-c-api.so": b"OTRA" * 100, "s/lib/libonnxruntime.so": b"ort" * 50})
        self.servidos[url] = datos
        piezas = dict(d.PIEZAS)
        piezas[nombre] = (url, len(datos), hashlib.sha256(datos).hexdigest(), d.PIEZAS[nombre][3])
        with mock.patch.object(d, "PIEZAS", piezas):
            self.assertEqual(d.bajar(base=self.t / "estado", abrir=self.abrir, maquina="x86_64",
                                     medida=lambda: False), 1)
        self.assertIsNone(d.buscar())
        self.assertFalse((self.t / "estado/.preparando").exists())

    def test_sigue_donde_se_corto(self):
        url = d.PIEZAS["canary"][0]
        parcial = self.t / "c.parcial"
        cortes = []

        def abrir(pedido, timeout=None):
            if not cortes:
                cortes.append(1)
                return self.abrir(pedido, cortar_en=100)
            return self.abrir(pedido)
        self.assertTrue(d.descargar(url, parcial, len(self.servidos[url]), abrir=abrir, limite_bps=0))
        self.assertEqual(parcial.read_bytes(), self.servidos[url])
        self.assertEqual(self.pedidos[-1], (url, "bytes=100-"))

    def test_sin_internet_lo_deja_para_luego(self):
        def sin_red(pedido, timeout=None):
            raise urllib.error.URLError(socket.gaierror(-3, "sin red"))
        with mock.patch.object(d.time, "sleep"):
            r = d.bajar(base=self.t / "estado", abrir=sin_red, maquina="x86_64", medida=lambda: False)
        self.assertEqual(r, 1)
        self.assertIsNone(d.buscar())

    def test_no_toca(self):
        nada = mock.Mock(side_effect=AssertionError("no debía bajar nada"))
        self.assertEqual(d.bajar(base=self.t / "estado", abrir=nada, maquina="aarch64", medida=lambda: False), 0)
        self.assertEqual(d.bajar(base=self.t / "estado", abrir=nada, maquina="x86_64", medida=lambda: True), 0,
                         "con datos del celular no se baja nada")
        self.assertFalse((self.t / "estado").exists())

    def test_nunca_fuera_de_su_carpeta(self):
        datos = tar_bz2({"../../fuera": b"x", "s/lib/libsherpa-onnx-c-api.so": b"c-api" * 100})
        tar = self.t / "malo.tar.bz2"
        tar.write_bytes(datos)
        with self.assertRaises(ValueError):   # falta uno: no vale, y lo de fuera ni se mira
            d.sacar(tar, {"s/lib/libsherpa-onnx-c-api.so": "lib/libsherpa-onnx-c-api.so",
                          "s/lib/libonnxruntime.so": "lib/libonnxruntime.so"}, self.t / "dest")
        self.assertFalse((self.t.parent / "fuera").exists())

    def test_conexion_medida(self):
        for salida, medida in (("u 1\n", True), ("u 3\n", True), ("u 2\n", False), ("u 4\n", False), ("", False)):
            with mock.patch.object(d.subprocess, "run", return_value=mock.Mock(stdout=salida)):
                self.assertEqual(d.conexion_medida(), medida, salida)
        with mock.patch.object(d.subprocess, "run", side_effect=FileNotFoundError):
            self.assertFalse(d.conexion_medida())


class Empaquetado(unittest.TestCase):
    """Que vaya en la ISO (con sus huellas y licencias), en montar-sistema y en la actualización (sin el modelo)."""

    def test_unidades_con_lo_minimo(self):
        servicio = (AQUI / "markai-dictado-local.service").read_text()
        self.assertIn("RestrictAddressFamilies=AF_UNIX\n", servicio, "sin red: el audio no sale del equipo")
        self.assertIn("NoNewPrivileges=yes", servicio)
        self.assertIn("ExecStart=/usr/bin/python3 -s -E /usr/lib/markai/v3/sistema/dictado_local.py servir", servicio)
        self.assertIn("MemoryMax=", servicio)
        socket_ = (AQUI / "markai-dictado-local.socket").read_text()
        self.assertIn("ListenStream=%t/markai/dictado-local.sock", socket_)
        self.assertIn("SocketMode=0600", socket_)
        bajar = (AQUI / "markai-dictado-bajar.service").read_text()
        for cosa in ("DynamicUser=yes\n", "NoNewPrivileges=yes", "CapabilityBoundingSet=\n", "ProtectSystem=strict",
                     "ProtectHome=yes", "StateDirectory=markai-dictado", "StateDirectoryMode=0700",
                     "ConditionPathExists=|!/usr/lib/markai/dictado/canary/encoder.int8.onnx",
                     "ConditionArchitecture=x86-64", "IOSchedulingClass=idle",
                     # JC 26/11: con «-», si falla el dictado la voz sin internet sigue (misma unidad)
                     "ExecStart=-/usr/bin/python3 -s -E /usr/lib/markai/v3/sistema/dictado_local.py bajar\n",
                     "ExecStartPost=-+/usr/bin/python3 -I /usr/lib/markai/v3/sistema/dictado_local.py pasar\n",
                     "ExecStartPost=-/usr/bin/python3 -s -E /usr/lib/markai/v3/sistema/dictado_local.py limpiar\n"):
            self.assertIn(cosa, bajar)
        self.assertNotRegex(bajar, r"(?m)^(User|Group)=", "revisión 25/11: ni root ni el usuario «markai», que tiene otros usos")
        # solo los pasos de copiar son de root (el del dictado y, JC 26/11, el de la voz sin internet davefx)
        self.assertEqual(re.findall(r"(?m)^Exec\w*=[-@:!]*\+.*", bajar),
                         ["ExecStartPost=-+/usr/bin/python3 -I /usr/lib/markai/v3/sistema/dictado_local.py pasar",
                          "ExecStartPost=-+/usr/bin/python3 -I /usr/lib/markai/v3/sistema/voz_local.py pasar"])
        self.assertLess(bajar.index("dictado_local.py bajar"), bajar.index("dictado_local.py pasar"))
        self.assertLess(bajar.index("dictado_local.py pasar"), bajar.index("dictado_local.py limpiar"))
        self.assertIn(str(d.DE_LA_ISO / "canary/encoder.int8.onnx"), bajar)
        self.assertIn("WantedBy=timers.target", (AQUI / "markai-dictado-bajar.timer").read_text())

    def test_la_iso_lo_lleva(self):
        iso = (RAIZ / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text()
        self.assertIn('dictado_local.py" fabricar /srv/markai-fuentes "$A/dictado"', iso)
        self.assertIn('dictado_local.py" comprobar "$C/usr/lib/markai/dictado"', iso)
        self.assertIn("dictado_local.py --probar", iso)
        self.assertIn("cp -a \\$I/dictado/. /usr/lib/markai/dictado/", iso)
        self.assertRegex(iso, r"usr/lib/markai/dictado( usr/lib/markai/voz)? > config/rootfs/excludes")
        self.assertIn('cp -al "$C/usr/lib/markai/dictado" capa-modelos/usr/lib/markai/', iso)
        self.assertIn("LICENCIA-canary.txt", iso)
        self.assertEqual(d.DE_LA_ISO, pathlib.Path("/usr/lib/markai/dictado"))

    def test_montar_sistema_lo_pone(self):
        montar = (RAIZ / "sistema/montar-sistema.sh").read_text()
        self.assertIn('install -m 644 "$ORIGEN/v3/sistema/dictado_local.py" "$V3/sistema/"', montar)
        self.assertIn("{LICENCIA-canary.txt,LICENCIA-sherpa-onnx.txt}", montar)
        self.assertRegex(montar, r"markai-\{nucleo,dictado-local(,voz-local)?\}\.socket")
        self.assertRegex(montar, r"dictado-local(,voz-local)?\}\.service")
        self.assertRegex(montar, r'UNIDADES="[^"]*markai-dictado-local\.socket')
        self.assertIn("markai-{dictado-bajar,voz-natural-bajar}.{service,timer} /etc/systemd/system/", montar)
        self.assertIn('SISTEMA="markai-dictado-bajar.timer markai-voz-natural-bajar.timer"', montar)

    def test_la_actualizacion_no_lleva_el_modelo(self):
        hacer = (RAIZ / "sistema/actualizacion/hacer-actualizacion.sh").read_text()
        plantilla = (RAIZ / "sistema/actualizacion/plantilla.sh").read_text()
        self.assertIn('cp "$T/v3/sistema/dictado_local.py" "$C/sistema/"', hacer)
        self.assertNotRegex(hacer, r"\.onnx\b(?<!u2netp\.onnx)", "ni Canary ni sherpa-onnx en el archivo")
        self.assertNotIn("libsherpa", hacer)
        for cosa in ('install -m 644 "$C/sistema/dictado_local.py" "$V3/sistema/" || return 1',
                     '"$C"/unidades/markai-{dictado-bajar,voz-natural-bajar}.{service,timer} /etc/systemd/system/ || return 1',
                     "systemctl --global enable markai-dictado-local.socket",
                     "systemctl enable --now markai-dictado-bajar.timer",
                     "systemctl disable --now markai-dictado-bajar.timer markai-voz-natural-bajar.timer",
                     '"$V3/sistema/dictado_local.py"'):
            self.assertIn(cosa, plantilla)
        rutas = re.search(r'^RUTAS_SISTEMA="([^"]+)"', plantilla, re.M).group(1).split()
        for r in ("usr/lib/systemd/user/markai-dictado-local.socket", "usr/lib/systemd/user/markai-dictado-local.service",
                  "etc/systemd/system/markai-dictado-bajar.service", "etc/systemd/system/markai-dictado-bajar.timer"):
            self.assertIn(r, rutas, "--deshacer la quita")
        self.assertIn("markai-dictado-local.socket", re.search(r'NUEVAS_UNIDADES="([^"]+)"', plantilla)[1])


def _frases_del_banco(destino):
    subprocess.run(["bash", str(BANCO), "--sacar-frases", str(destino)], check=True, capture_output=True, timeout=120)
    carpeta = next(pathlib.Path(destino).rglob("textos.txt")).parent
    textos = dict(linea.split("|", 1) for linea in (carpeta / "textos.txt").read_text().splitlines() if "|" in linea)
    return carpeta, textos


def _a_16k(ruta):
    import wave
    with wave.open(str(ruta)) as w:
        tasa, datos = w.getframerate(), w.readframes(w.getnframes())
    x = struct.unpack(f"<{len(datos) // 2}h", datos)
    if tasa != 16000:
        m = int(len(x) * 16000 / tasa)
        x = [int(x[int(i * tasa / 16000)] + (x[min(int(i * tasa / 16000) + 1, len(x) - 1)] - x[int(i * tasa / 16000)])
                 * (i * tasa / 16000 - int(i * tasa / 16000))) for i in range(m)]
    return wav16(list(x))


def _palabras(t):
    import unicodedata
    t = unicodedata.normalize("NFD", t.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn" and (c.isalnum() or c == " ")).split()


@unittest.skipUnless(platform.system() == "Linux" and platform.machine() == "x86_64" and d.buscar(),
                     "sin el modelo en este equipo (va en la ISO x86-64 o se baja tras actualizar)")
class ConCanaryDeVerdad(unittest.TestCase):
    """En el equipo (Asus, VM x86-64): las frases del banco con Canary de verdad, como las oye el oído."""

    def test_frases_del_banco(self):
        import importlib.machinery
        import importlib.util
        c = importlib.machinery.SourceFileLoader("oido_v", str(AQUI / "oido"))
        oido = importlib.util.module_from_spec(importlib.util.spec_from_loader("oido_v", c))
        c.exec_module(oido)
        t = tempfile.mkdtemp(prefix="markai-frases-")
        self.addCleanup(shutil.rmtree, t, True)
        carpeta, textos = _frases_del_banco(t)
        t0 = time.monotonic()
        motor = d.Canary(d.buscar())
        print(f"\n  carga {time.monotonic() - t0:.1f} s")
        bien = total = 0
        for f in sorted(carpeta.glob("f*.wav")):
            p, n, _g = d.muestras_de(_a_16k(f))
            t0 = time.monotonic()
            texto = oido.limpio(motor.oir((p, n)))
            print(f"  {f.stem} {time.monotonic() - t0:.2f} s · {texto}")
            esperado = _palabras(textos[f.stem])
            dicho = _palabras(texto)
            bien += sum(1 for w in esperado if w in dicho)
            total += len(esperado)
            if "markai" in esperado:
                self.assertIn("Markai", texto, "«Markai» escrito así")
        motor.cerrar()
        self.assertGreater(bien / total, 0.85, f"{bien}/{total} palabras")


if __name__ == "__main__":
    unittest.main()
