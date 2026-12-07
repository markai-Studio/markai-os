# SPDX-License-Identifier: GPL-3.0-or-later
"""oido · el dictado: lo que se puede probar sin micrófono ni red (python3 v3/sistema/prueba_oido.py)."""
import importlib.machinery
import importlib.util
import pathlib
import struct
import time
import tempfile
import asyncio
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "nucleo"))
_c = importlib.machinery.SourceFileLoader("oido", str(pathlib.Path(__file__).with_name("oido")))
oido = importlib.util.module_from_spec(importlib.util.spec_from_loader("oido", _c))
_c.exec_module(oido)


class Dictado(unittest.TestCase):
    def test_nivel(self):
        self.assertEqual(oido.rms(b""), 0)
        self.assertLess(oido.rms(struct.pack("<4h", 0, 10, -10, 0)), oido.umbral(0))
        self.assertGreater(oido.rms(struct.pack("<4h", 9000, -9000, 9000, -9000)), oido.umbral(1000))

    def test_fuera_lo_inventado(self):
        self.assertEqual(oido.limpio("Gracias por ver el video."), "")
        self.assertEqual(oido.limpio("  "), "")
        self.assertEqual(oido.limpio('"Abre YouTube y pon salsa"'), "Abre YouTube y pon salsa")
        # solo se quita la frase inventada, no lo que dijo la persona (antes se perdía todo)
        self.assertEqual(oido.limpio("Abre YouTube. Gracias por ver el video."), "Abre YouTube")

    def test_formulario(self):
        cuerpo, tipo = oido._multipart({"model": "whisper-large-v3-turbo", "language": "es"}, b"RIFF", "voz.wav",
                                       "audio/wav")
        limite = tipo.split("boundary=")[1]
        self.assertTrue(cuerpo.startswith(f"--{limite}\r\n".encode()))
        self.assertIn(b'name="model"\r\n\r\nwhisper-large-v3-turbo', cuerpo)
        self.assertIn(b'filename="voz.wav"', cuerpo)
        self.assertTrue(cuerpo.endswith(f"--{limite}--\r\n".encode()))


FALSO_MICRO = r"""
import math, random, struct, sys, time
ruta, ruido, voz, desde, hasta, variacion, rafaga = sys.argv[1], *map(float, sys.argv[2:8])
random.seed(7)
f = open(ruta, "wb"); f.write(b"\0" * 44); f.flush()
t0 = time.monotonic(); n = 0; ultimo = 0
while True:
    t = time.monotonic() - t0
    # ruido de casa: cada 0,1 s sube y baja entre 1 y «variacion» veces el ruido
    nivel = voz if desde < t < hasta else ruido * random.uniform(1, variacion)
    datos = [int(nivel * 1.414 * math.sin(2 * math.pi * 220 * (n + i) / 16000)) for i in range(1600)]
    n += 1600
    f.write(struct.pack(f"<{len(datos)}h", *datos))
    if t - ultimo >= rafaga:  # pw-record a veces escribe a golpes
        f.flush(); ultimo = t
    time.sleep(0.1)
"""


class FinDeFrase(unittest.IsolatedAsyncioTestCase):
    """Asus 10/11: con ruido de portátil no dejaba de escuchar (el «hola» tardaba 30 s)."""

    async def escuchar(self, ruido, voz, desde=0.5, hasta=1.1, variacion=1, rafaga=0, largo=False):
        guion = pathlib.Path(tempfile.mkdtemp()) / "micro.py"
        guion.write_text(FALSO_MICRO)
        real = asyncio.create_subprocess_exec

        async def falso(*argv, **k):
            return await real(sys.executable, str(guion), argv[-1], str(ruido), str(voz), str(desde), str(hasta),
                              str(variacion), str(rafaga),
                              stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        o, mandado, fin = oido.Oido(), [], asyncio.Event()
        o.mandar = mandado.append
        o.largo = largo
        o.vad = mock.Mock(activo=False, probabilidades=lambda a: [])   # estas pruebas miden el volumen (sin detector)

        async def terminar(nada=False):
            proceso = o.grabando[0]
            o.grabando = None
            proceso.kill()
            mandado.append({"tipo": "fin", "nada": nada, "t": time.monotonic() - t0})
            fin.set()
        o.terminar = terminar
        with mock.patch.object(oido.asyncio, "create_subprocess_exec", falso), \
                mock.patch.object(oido, "CARPETA", pathlib.Path(tempfile.mkdtemp())):
            t0 = time.monotonic()
            await o.empezar()
            await asyncio.wait_for(fin.wait(), 20)
        return mandado

    async def test_con_ruido_para_al_callar(self):
        m = await self.escuchar(ruido=1000, voz=6000)   # ruido de fondo alto (−30 dBFS)
        self.assertFalse(m[-1]["nada"])
        self.assertLess(m[-1]["t"], 3.0)
        self.assertIn({"tipo": "oido.sin_micro", "falta": False}, m)
        self.assertTrue(any(x.get("tipo") == "voz.nivel" and x["nivel"] > 0.5 for x in m))

    async def test_empieza_a_hablar_al_pulsar(self):
        m = await self.escuchar(ruido=300, voz=5000, desde=-1, hasta=0.6)  # «hola» desde el primer trozo
        self.assertFalse(m[-1]["nada"])
        self.assertLess(m[-1]["t"], 3.0)

    async def test_habla_seguido_no_se_corta(self):
        m = await self.escuchar(ruido=800, voz=3500, desde=0.3, hasta=6.3)   # 6 s seguidos a 4× el ruido
        self.assertGreater(m[-1]["t"], 6.2)

    async def test_micro_flojo_tambien_oye(self):
        m = await self.escuchar(ruido=40, voz=450)      # micro flojo (−37 dBFS)
        self.assertFalse(m[-1]["nada"])
        self.assertLess(m[-1]["t"], 3.0)

    async def test_ruido_de_casa_que_sube_y_baja(self):
        # Asus 11/11: el micro seguía abierto ~10 s tras callar; los picos del ruido contaban como voz
        m = await self.escuchar(ruido=600, voz=6000, desde=0.5, hasta=1.5, variacion=4)
        self.assertFalse(m[-1]["nada"])
        self.assertLess(m[-1]["t"], 3.6)

    async def test_micro_que_escribe_a_golpes(self):
        m = await self.escuchar(ruido=500, voz=5000, desde=0.5, hasta=1.5, rafaga=0.6)
        self.assertFalse(m[-1]["nada"])
        self.assertLess(m[-1]["t"], 4.0)

    async def test_micro_muy_flojo_no_espera_8_s(self):
        # Asus 11/11: ~10 s abierto tras callar y aun así entendía: la voz no llegaba al mínimo fijo (300) y solo
        # se cortaba a los 8 s
        m = await self.escuchar(ruido=15, voz=200, desde=0.5, hasta=1.5)
        self.assertFalse(m[-1]["nada"])
        self.assertLess(m[-1]["t"], 3.6)

    async def test_dictado_largo_espera_mas_al_callar(self):
        # JC 30/11: dictó una carta larga y se cortó a media frase. Tras 5 s hablando, una pausa de 1,2 s no corta
        m = await self.escuchar(ruido=300, voz=5000, desde=0.3, hasta=5.5)
        self.assertGreater(m[-1]["t"], 5.5 + oido.SILENCIO_LARGO - 0.2)
        self.assertLess(m[-1]["t"], 5.5 + oido.SILENCIO_LARGO + 1.5)

    async def test_con_largo_del_nucleo_tambien(self):
        m = await self.escuchar(ruido=300, voz=5000, desde=0.3, hasta=1.0, largo=True)
        self.assertGreater(m[-1]["t"], 1.0 + oido.SILENCIO_LARGO - 0.2)

    def test_limites(self):
        self.assertEqual(oido.limites(False, 1.0, 0.8), (0.8, oido.MAXIMO))   # una orden corta: como siempre
        self.assertEqual(oido.limites(False, 5.0, 0.8), (oido.SILENCIO_LARGO, oido.MAXIMO_LARGO))
        self.assertEqual(oido.limites(True, 0.0, 0.8), (oido.SILENCIO_LARGO, oido.MAXIMO_LARGO))
        # el dictado del equipo no acepta más de 35 s por frase
        import dictado_local
        self.assertLessEqual(44 + oido.TASA * 2 * oido.MAXIMO_LARGO, dictado_local.MAX_BYTES)

    async def test_un_clic_no_es_voz(self):
        # auditoría 11/11: el clic al pulsar el micro (0,1 s) contaba como voz y se mandaba ruido a transcribir
        m = await self.escuchar(ruido=15, voz=3000, desde=0.45, hasta=0.55)
        self.assertGreater(m[-1]["t"], 7.5)


MICRO_GRABADO = r"""
import random, struct, sys, time
ruta, pcm, ruido = sys.argv[1], sys.argv[2], float(sys.argv[3])
random.seed(3)
voz = open(pcm, "rb").read()
f = open(ruta, "wb"); f.write(b"\0" * 44); f.flush()
def ruidoso(n):
    return struct.pack(f"<{n}h", *[max(-32768, min(32767, int(random.gauss(0, ruido)))) for _ in range(n)])
for _ in range(5):                       # 0,5 s de ruido antes de hablar
    f.write(ruidoso(1600)); f.flush(); time.sleep(0.1)
for i in range(0, len(voz), 3200):       # la frase, mezclada con el ruido
    trozo = voz[i:i + 3200]
    n = len(trozo) // 2
    muestras = struct.unpack(f"<{n}h", trozo[:n * 2])
    f.write(struct.pack(f"<{n}h", *[max(-32768, min(32767, int(m + random.gauss(0, ruido)))) for m in muestras]))
    f.flush(); time.sleep(0.1)
while True:                              # y después solo ruido (la tele, un ventilador)
    f.write(ruidoso(1600)); f.flush(); time.sleep(0.1)
"""


def _frase_a_16k(wav):
    """Una frase grabada (24 kHz) a 16 kHz y 16 bits, sin numpy."""
    import wave
    w = wave.open(str(wav))
    x = struct.unpack(f"<{w.getnframes()}h", w.readframes(w.getnframes()))
    n = int(len(x) * 16000 / w.getframerate())
    return struct.pack(f"<{n}h", *[int(x[int(i * len(x) / n)] * 0.5) for i in range(n)])


@unittest.skipUnless(oido.Vad().activo, "sin onnxruntime: el detector de voz se prueba en la máquina de fabricar")
class ConDetectorDeVoz(unittest.IsolatedAsyncioTestCase):
    """JC 13/11: «nunca nos ha quedado bien el automático». Con ruido de casa fuerte, corta al callar."""

    async def escuchar(self, ruido):
        carpeta = pathlib.Path(tempfile.mkdtemp())
        frases = sorted((pathlib.Path(__file__).parents[1] / "voz" / "grabadas").glob("*.wav"))[28:31]
        pcm = carpeta / "frase.pcm"
        pcm.write_bytes(b"".join(_frase_a_16k(f) for f in frases))
        largo = len(pcm.read_bytes()) / 32000
        guion = carpeta / "micro.py"
        guion.write_text(MICRO_GRABADO)
        real = asyncio.create_subprocess_exec

        async def falso(*argv, **k):
            return await real(sys.executable, str(guion), argv[-1], str(pcm), str(ruido),
                              stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        o, mandado, fin = oido.Oido(), [], asyncio.Event()
        o.mandar = mandado.append

        async def terminar(nada=False):
            o.grabando[0].kill()
            o.grabando = None
            mandado.append({"tipo": "fin", "nada": nada, "t": time.monotonic() - t0})
            fin.set()
        o.terminar = terminar
        with mock.patch.object(oido.asyncio, "create_subprocess_exec", falso), \
                mock.patch.object(oido, "CARPETA", carpeta):
            t0 = time.monotonic()
            await o.empezar()
            await asyncio.wait_for(fin.wait(), 20)
        return mandado[-1], 0.5 + largo

    async def test_ruido_fuerte_corta_al_callar(self):
        fin, hablo_hasta = await self.escuchar(ruido=900)   # ruido alto, como una tele o la calle
        self.assertFalse(fin["nada"])
        self.assertGreater(fin["t"], hablo_hasta - 0.2)       # no corta a mitad de la frase
        self.assertLess(fin["t"], hablo_hasta + 1.8)          # y corta poco después de callar

    async def test_voz_lejana_se_oye(self):
        """JC 16/11: «me le tengo que acercar mucho». Una frase a −48 dBFS de pico (lejos del micro del portátil)."""
        frase = sorted((pathlib.Path(__file__).parents[1] / "voz" / "grabadas").glob("*.wav"))[28]
        x = struct.unpack(f"<{len(_frase_a_16k(frase)) // 2}h", _frase_a_16k(frase))
        escala = 32767 * 10 ** (-48 / 20) / max(1, max(abs(m) for m in x))
        bajita = struct.pack(f"<{len(x)}h", *[int(m * escala) for m in x])
        o = oido.Vad()
        self.assertGreaterEqual(sum(1 for p in o.probabilidades(bajita) if p > oido.VOZ_SI), 2)

    async def test_solo_ruido_no_es_voz(self):
        o = oido.Vad()
        ruido = struct.pack("<16000h", *[int(900 * ((i * 7919) % 200 - 100) / 100) for i in range(16000)])
        self.assertLess(max(o.probabilidades(ruido)), 0.5)


class EsperaDeLaEsfera(unittest.IsolatedAsyncioTestCase):
    """JC 20/11: tocar la esfera abre el micro; si no se habla en ~4,5 s, se apaga solo y sin pasar nada a la nube."""

    def test_espera_del_mensaje(self):
        self.assertEqual(oido.espera_de({"espera": 4.5}), 4.5)
        self.assertEqual(oido.espera_de({"espera": 0.1}), 2.0)
        self.assertEqual(oido.espera_de({"espera": 60}), oido.SIN_VOZ)
        for raro in ({}, {"espera": "4"}, {"espera": True}, {"espera": None}, {"espera": float("nan")}):
            self.assertEqual(oido.espera_de(raro), oido.SIN_VOZ)

    async def callado(self, detector, voz=300, desde=99.0, hasta=99.0):
        guion = pathlib.Path(tempfile.mkdtemp()) / "micro.py"
        guion.write_text(FALSO_MICRO)
        real = asyncio.create_subprocess_exec

        async def falso(*argv, **k):
            return await real(sys.executable, str(guion), argv[-1], "300", str(voz), str(desde), str(hasta), "1", "0",
                              stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        o, mandado, fin = oido.Oido(), [], asyncio.Event()
        o.mandar = mandado.append
        o.sin_voz = oido.espera_de({"espera": 4.5})
        # con detector: nada parece voz; sin él, solo el volumen (ruido parejo de la sala)
        o.vad = mock.Mock(activo=detector, probabilidades=lambda a: [0.02] * (len(a) // 1024))

        async def terminar(nada=False):
            proceso = o.grabando[0]
            o.grabando = None
            proceso.kill()
            mandado.append({"tipo": "fin", "nada": nada, "t": time.monotonic() - t0})
            fin.set()
        o.terminar = terminar
        with mock.patch.object(oido.asyncio, "create_subprocess_exec", falso), \
                mock.patch.object(oido, "CARPETA", pathlib.Path(tempfile.mkdtemp())):
            t0 = time.monotonic()
            await o.empezar()
            await asyncio.wait_for(fin.wait(), 12)
        return mandado[-1]

    async def test_con_detector_se_apaga_a_los_4_5_s(self):
        fin = await self.callado(detector=True)
        self.assertTrue(fin["nada"], "sin voz: ni se manda a la nube")
        self.assertGreater(fin["t"], 4.3)
        self.assertLess(fin["t"], 5.4)

    async def test_sin_detector_tambien(self):
        # sin detector, el ruido de la sala que suena fuerte se intenta (como siempre); lo nuevo es cuándo se apaga
        fin = await self.callado(detector=False)
        self.assertGreater(fin["t"], 4.3)
        self.assertLess(fin["t"], 5.4)

    async def test_si_habla_no_se_corta_a_los_4_5_s(self):
        # empieza a hablar a los 3 s y sigue hasta los 6: no se corta por la espera
        fin = await self.callado(detector=False, voz=5000, desde=3.0, hasta=6.0)
        self.assertFalse(fin["nada"])
        self.assertGreater(fin["t"], 6.0)


class VueltaDeConversacion(unittest.IsolatedAsyncioTestCase):
    """JC 30/11, modo conversación: cada vuelta graba del micrófono de fondo (sin otro pw-record), espera hasta 10 s
    y lo oído llega al núcleo como tras «Markai» (pudo ser la tele)."""

    def test_espera_hasta_10_s(self):
        self.assertEqual(oido.espera_de({"espera": 10, "por": "conversacion"}), 10.0)
        self.assertEqual(oido.espera_de({"espera": 7, "por": "conversacion"}), 7.0)
        self.assertEqual(oido.espera_de({"espera": 10}), oido.SIN_VOZ, "fuera del modo, como siempre")

    async def test_del_flujo_de_fondo_y_como_tras_la_palabra(self):
        o, mandado = oido.Oido(), []
        o.mandar = mandado.append
        o.flujo = mock.Mock(returncode=None)
        o.tras_palabra = bytearray(b"\x05\x00" * 10)   # lo de un «Markai» de antes no se cuela en esta vuelta
        carpeta = pathlib.Path(tempfile.mkdtemp())
        with mock.patch.object(oido.asyncio, "create_subprocess_exec", side_effect=AssertionError("otro pw-record")), \
                mock.patch.object(oido, "CARPETA", carpeta), mock.patch.object(o, "vigilar", new=mock.AsyncMock()):
            await o.empezar(por="conversacion")
            grabacion = o.grabando[0]
            self.assertIsInstance(grabacion, oido.GrabacionDelFlujo)
            self.assertIs(o.desde_flujo, grabacion)
            self.assertEqual(grabacion.datos, 0)
            self.assertIn({"tipo": "oido.despierto"}, mandado)
            await o.trozo_de_fondo(b"\x01\x00" * 8000)   # 0,5 s del micrófono de fondo
            self.assertEqual(grabacion.datos, 16000)
            o.llaves = mock.AsyncMock(return_value={})
            o.pasar_a_texto = mock.AsyncMock(return_value=("abre la calculadora", None, False))
            with mock.patch.object(oido, "preparar", lambda wav, probs: (wav, None)):
                await o.terminar()
        pedido = [m for m in mandado if m["tipo"] == "pedido"][-1]
        self.assertEqual(pedido["origen"], "palabra")
        self.assertEqual(list(carpeta.iterdir()), [], "el audio no se queda en ningún sitio")


class MicroQueSeCierra(unittest.IsolatedAsyncioTestCase):
    """Asus 13/11: tras el primer pedido el micro decía «no encuentro ningún micrófono» al instante."""

    async def probar(self, muertes):
        guion = pathlib.Path(tempfile.mkdtemp()) / "micro.py"
        guion.write_text(FALSO_MICRO)
        real, veces = asyncio.create_subprocess_exec, []

        async def falso(*argv, **k):
            veces.append(1)
            if len(veces) <= muertes:   # pw-record que se cierra al momento
                return await real(sys.executable, "-c", "import sys; sys.stderr.write('ocupado'); sys.exit(1)",
                                  stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
            return await real(sys.executable, str(guion), argv[-1], "300", "5000", "0.3", "1.2", "1", "0",
                              stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
        o, mandado, fin = oido.Oido(), [], asyncio.Event()
        o.mandar = lambda m: (mandado.append(m), m.get("tipo") == "oido.nada" and fin.set())

        async def terminar(nada=False):
            o.grabando[0].kill()
            o.grabando = None
            mandado.append({"tipo": "fin"})
            fin.set()
        o.terminar = terminar
        with mock.patch.object(oido.asyncio, "create_subprocess_exec", falso), \
                mock.patch.object(oido, "CARPETA", pathlib.Path(tempfile.mkdtemp())):
            await o.empezar()
            await asyncio.wait_for(fin.wait(), 20)
        return mandado

    async def test_un_cierre_suelto_se_reintenta(self):
        m = await self.probar(muertes=2)
        self.assertNotIn({"tipo": "oido.sin_micro", "falta": True}, m)
        self.assertEqual(m[-1], {"tipo": "fin"})
        self.assertEqual(sum(1 for x in m if x["tipo"] == "oido.despierto"), 1)

    async def test_parar_durante_el_reintento(self):
        # revisión 13/11: si la persona paraba mientras se reintentaba, el micro volvía a abrirse solo
        real, veces = asyncio.create_subprocess_exec, []

        async def falso(*argv, **k):
            veces.append(1)
            return await real(sys.executable, "-c", "import sys; sys.exit(1)", stdout=asyncio.subprocess.DEVNULL)
        o, mandado = oido.Oido(), []
        o.mandar = mandado.append
        with mock.patch.object(oido.asyncio, "create_subprocess_exec", falso), \
                mock.patch.object(oido, "CARPETA", pathlib.Path(tempfile.mkdtemp())):
            await o.empezar()
            for _ in range(40):          # espera a que el primero muera y empiece el reintento
                await asyncio.sleep(0.05)
                if not o.grabando:
                    break
            await o.terminar()
            await asyncio.sleep(1.5)
        self.assertEqual(len(veces), 1)
        self.assertIsNone(o.grabando)

    async def test_sin_micro_de_verdad_avisa(self):
        m = await self.probar(muertes=9)
        self.assertIn({"tipo": "oido.sin_micro", "falta": True}, m)



class VozBajita(unittest.TestCase):
    """Asus 14/11: «tengo que acercarme y vocalizar muy bien»: la voz baja se sube antes de mandarla."""

    def wav(self, muestras):
        datos = struct.pack(f"<{len(muestras)}h", *muestras)
        return (b"RIFF" + struct.pack("<I", 36 + len(datos)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 16000,
                32000, 2, 16) + b"data" + struct.pack("<I", len(datos)) + datos)

    def muestras(self, wav):
        datos = wav[wav.find(b"data") + 8:]
        return struct.unpack(f"<{len(datos) // 2}h", datos)

    def test_sube_la_voz_baja(self):
        entrada = self.wav([0, 3000, -5000, 1500] * 100)
        salida = oido.subir_volumen(entrada)
        self.assertEqual(len(salida), len(entrada))
        self.assertEqual(salida[:44], entrada[:44])           # la cabecera igual
        self.assertAlmostEqual(max(abs(m) for m in self.muestras(salida)), 0.7 * 32767, delta=30)

    def test_no_toca_la_voz_fuerte_ni_el_silencio(self):
        fuerte = self.wav([0, 30000, -28000] * 100)
        self.assertEqual(oido.subir_volumen(fuerte), fuerte)
        silencio = self.wav([0, 3, -2] * 100)
        self.assertEqual(oido.subir_volumen(silencio), silencio)

    def test_como_mucho_ocho_veces(self):
        salida = oido.subir_volumen(self.wav([0, 200, -100] * 100))
        self.assertEqual(max(abs(m) for m in self.muestras(salida)), 1600)

    def test_sin_cabecera(self):
        self.assertEqual(oido.subir_volumen(b"basura"), b"basura")


try:
    import numpy as np
except ImportError:
    np = None


def _wav16(pcm):
    return (b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 16000, 32000,
            2, 16) + b"data" + struct.pack("<I", len(pcm)) + pcm)


@unittest.skipUnless(np is not None, "sin numpy: en el equipo viene con el detector de voz")
class VozLejana(unittest.TestCase):
    """JC 20/11: «entiende mal si no me acerco y vocalizo». Una frase de verdad, lejos del micro (−45 dBFS), con
    zumbido de la red (60 Hz), ventilador y 1,5 s de silencio antes y después."""

    def setUp(self):
        frase = sorted((pathlib.Path(__file__).parents[1] / "voz" / "grabadas").glob("*.wav"))[28]
        voz = np.frombuffer(_frase_a_16k(frase), dtype="<i2").astype(np.float32)
        self.voz_s = len(voz) / 16000
        voz *= (10 ** (-45 / 20) * 32767) / np.sqrt(np.mean(voz[np.abs(voz) > 50] ** 2))
        silencio = np.zeros(24000, dtype=np.float32)
        x = np.concatenate([silencio, voz, silencio])
        t = np.arange(len(x)) / 16000
        rng = np.random.default_rng(7)
        self.zumbido = 600 * np.sin(2 * np.pi * 60 * t)          # −35 dBFS de 60 Hz: más fuerte que la voz
        x += self.zumbido + rng.normal(0, 25, len(x))            # y un siseo de fondo (−62 dBFS)
        self.entrada = _wav16(np.clip(x, -32768, 32767).astype("<i2").tobytes())

    def salida(self, probs=None):
        wav, resumen = oido.preparar(self.entrada, probs)
        self.assertTrue(wav.startswith(b"RIFF") and wav[8:16] == b"WAVEfmt ")
        datos = wav[wav.find(b"data") + 8:]
        self.assertEqual(struct.unpack("<I", wav[40:44])[0], len(datos))   # cabeza con el largo de verdad
        return np.frombuffer(datos, dtype="<i2").astype(np.float32), resumen

    def test_recorta_el_silencio(self):
        y, r = self.salida()
        self.assertAlmostEqual(r["antes"], self.voz_s + 3, delta=0.01)
        self.assertLess(r["despues"], self.voz_s + 0.8)            # 0,25 s antes y 0,35 s después, como mucho
        self.assertGreater(r["despues"], self.voz_s - 0.3)          # la frase entera

    def test_sube_la_voz_a_menos_20(self):
        y, r = self.salida()
        self.assertAlmostEqual(r["voz_dbfs"], -45, delta=4)
        self.assertGreater(r["ganancia"], 12)                       # ~×16 (el tope): de −45 a ~−21 dBFS
        self.assertLessEqual(np.abs(y).max(), 32767)

    def test_quita_el_zumbido(self):
        y, _ = self.salida()
        espectro = np.abs(np.fft.rfft(y))
        f = np.fft.rfftfreq(len(y), 1 / 16000)
        hum = espectro[(f > 55) & (f < 65)].max()
        voz = espectro[(f > 200) & (f < 3000)].max()
        self.assertLess(hum, voz / 100)   # antes el zumbido pesaba más que la voz

    def test_con_el_detector_de_voz(self):
        probs = [0.0] * (24000 // 512) + [0.9] * int(self.voz_s * 16000 / 512) + [0.0] * (24000 // 512)
        y, r = self.salida(probs)
        self.assertLess(abs(r["despues"] - (self.voz_s + 0.6)), 0.15)

    def test_voz_fuerte_no_se_baja_ni_se_recorta(self):
        fuerte = (np.sin(np.arange(16000) * 2 * np.pi * 300 / 16000) * 30000).astype("<i2").tobytes()
        wav, r = oido.preparar(_wav16(fuerte))
        y = np.frombuffer(wav[44:], dtype="<i2")
        self.assertEqual(r["ganancia"], 1.0)
        self.assertLessEqual(int(np.abs(y.astype(np.int32)).max()), 32767)   # se dobla suave, sin dar la vuelta

    def test_basura_y_corto(self):
        self.assertEqual(oido.preparar(b"basura"), (b"basura", None))
        corto = _wav16(b"\0\0" * 100)
        self.assertEqual(oido.preparar(corto)[0], corto)

    def test_barato(self):
        # 15 s (lo más largo que graba): en el Mac ~5 ms; en el Asus (sin AVX2) se mide en el registro («audio: …»)
        largo = _wav16((np.random.default_rng(1).normal(0, 300, 15 * 16000)).astype("<i2").tobytes())
        t0 = time.monotonic()
        oido.preparar(largo)
        self.assertLess(time.monotonic() - t0, 0.5)


class MicroSaturado(unittest.TestCase):
    """Asus 20/11: la voz llegaba a −1/−5 dBFS (micro al máximo y con refuerzo): se baja el micro para la siguiente."""

    def correr(self, volumen):
        hechas = []

        def falso(argv):
            hechas.append(argv)
            return type("R", (), {"stdout": f"Volume: {volumen:.2f}\n" if volumen is not None else ""})()
        return hechas, falso

    @unittest.skipUnless(np is not None, "sin numpy")
    def test_saturada_lo_baja(self):
        recortada = (np.clip(np.sin(np.arange(16000) * 2 * np.pi * 300 / 16000) * 60000, -32767, 32767)
                     ).astype("<i2").tobytes()
        _, r = oido.preparar(_wav16(recortada))
        self.assertGreater(r["voz_dbfs"], -8)
        self.assertGreater(r["recortes"], 0.01)
        hechas, falso = self.correr(1.0)
        self.assertGreaterEqual(r["recortes"], 0.03)
        self.assertEqual(oido.ajustar_micro(r, falso), 0.6, "recortada de verdad: paso largo (Asus 04/12)")
        self.assertEqual(hechas[-1], ["/usr/bin/wpctl", "set-volume", "@DEFAULT_AUDIO_SOURCE@", "0.60"])
        hechas, falso = self.correr(1.0)
        self.assertEqual(oido.ajustar_micro({"voz_dbfs": -5.0, "recortes": 0.02}, falso), 0.8,
                         "saturación leve: un paso suave (revisión 20/11)")

    def test_normal_no_lo_toca(self):
        hechas, falso = self.correr(1.0)
        self.assertIsNone(oido.ajustar_micro({"voz_dbfs": -22.0, "recortes": 0.0}, falso))
        self.assertEqual(len(hechas), 1, "solo lo mira")

    def test_nunca_por_debajo_del_45(self):
        # revisión 20/11: es el micrófono de todo el equipo (también el de una videollamada)
        self.assertEqual(oido.volumen_nuevo(0.5, {"voz_dbfs": -2.0}), 0.45)
        self.assertIsNone(oido.volumen_nuevo(0.45, {"voz_dbfs": -2.0}))
        self.assertIsNone(oido.volumen_nuevo(0.3, {"voz_dbfs": -2.0}), "si la persona lo tiene más bajo, no se toca")

    def test_recortada_de_verdad_sigue_bajando_hasta_el_25(self):
        # Asus 22/11: en el 45 % la voz seguía llegando a −5 dBFS con un 10 % recortado (unas 40 frases)
        recortada = {"voz_dbfs": -5.0, "recortes": 0.10}
        self.assertEqual(oido.volumen_nuevo(0.45, recortada), 0.27)
        self.assertEqual(oido.volumen_nuevo(0.27, recortada), 0.25)
        self.assertIsNone(oido.volumen_nuevo(0.25, recortada), "nunca por debajo del 25 %")
        self.assertIsNone(oido.volumen_nuevo(0.45, {"voz_dbfs": -5.0, "recortes": 0.02}),
                          "saturación leve: el suelo sigue en el 45 %")

    def test_instalacion_nueva_en_dos_frases(self):
        # Asus 04/12: del 64 % con la voz recortada al 22 %, antes 4 frases rotas; ahora 2
        primera = oido.volumen_nuevo(0.64, {"voz_dbfs": -3.0, "recortes": 0.216})
        self.assertEqual(primera, 0.38)
        self.assertEqual(oido.volumen_nuevo(primera, {"voz_dbfs": -4.0, "recortes": 0.078}), 0.25)

    def test_floja_sube_despacio_hasta_lo_de_antes(self):
        vol = {"v": 1.0}

        def falso(argv):
            if argv[1] == "set-volume":
                vol["v"] = float(argv[3])
            return type("R", (), {"stdout": f"Volume: {vol['v']:.2f}\n"})()
        memoria = {}
        saturada, floja = {"voz_dbfs": -3.0, "recortes": 0.0}, {"voz_dbfs": -36.0, "recortes": 0.0}
        self.assertEqual(oido.ajustar_micro(saturada, falso, memoria), 0.8)
        self.assertEqual(oido.ajustar_micro(saturada, falso, memoria), 0.64)
        self.assertEqual(memoria["antes"], 1.0)
        self.assertEqual(oido.ajustar_micro(floja, falso, memoria), 0.74)
        self.assertEqual(oido.ajustar_micro(floja, falso, memoria), 0.84)
        self.assertEqual(oido.ajustar_micro(floja, falso, memoria), 0.94)
        self.assertEqual(oido.ajustar_micro(floja, falso, memoria), 1.0, "como mucho lo de antes")
        self.assertIsNone(oido.ajustar_micro(floja, falso, memoria), "nunca más de lo que tenía")
        self.assertEqual(memoria, {})

    def test_floja_sin_haberlo_bajado_no_sube(self):
        self.assertIsNone(oido.volumen_nuevo(0.5, {"voz_dbfs": -40.0, "recortes": 0.0}))
        hechas, falso = self.correr(0.5)
        self.assertIsNone(oido.ajustar_micro({"voz_dbfs": -40.0, "recortes": 0.0}, falso, {}))
        self.assertEqual(len(hechas), 1)

    def test_si_la_persona_lo_mueve_manda_ella(self):
        memoria = {"antes": 1.0, "puesto": 0.8}
        hechas, falso = self.correr(0.6)   # lo bajó ella a mano después
        self.assertIsNone(oido.ajustar_micro({"voz_dbfs": -40.0, "recortes": 0.0}, falso, memoria))
        self.assertEqual(memoria, {})

    def test_sin_wpctl_no_pasa_nada(self):
        def roto(argv):
            raise FileNotFoundError("wpctl")
        self.assertIsNone(oido.ajustar_micro({"voz_dbfs": -2.0}, roto))
        hechas, falso = self.correr(None)
        self.assertIsNone(oido.ajustar_micro({"voz_dbfs": -2.0}, falso))


class PistaDelDictado(unittest.TestCase):
    def test_nombres_de_la_ficha(self):
        ficha = pathlib.Path(tempfile.mkdtemp()) / "perfil.json"
        ficha.write_text('{"datos": {"nombre": "Juan Carlos Pérez"}, "contactos": {"Alejandra Paz": {}, '
                         '"mamá": {}, "<script>": {}}}')
        pista = oido.pista_de_la_ficha(ficha)
        self.assertTrue(pista.startswith(oido.PISTA))
        self.assertIn("Juan Carlos Pérez, Alejandra Paz, mamá.", pista)
        self.assertNotIn("script", pista)
        self.assertEqual(oido.pista_de_la_ficha(ficha.with_name("no-hay.json")), oido.PISTA)
        ficha.write_text("roto")
        self.assertEqual(oido.pista_de_la_ficha(ficha), oido.PISTA)

    def test_eco_de_la_pista(self):
        self.assertTrue(oido.eco_de_la_pista("Markai, YouTube, WhatsApp.", oido.PISTA))
        self.assertFalse(oido.eco_de_la_pista("Abre YouTube", oido.PISTA))
        self.assertFalse(oido.eco_de_la_pista("Sí.", oido.PISTA))          # un «sí» nunca es eco
        self.assertFalse(oido.eco_de_la_pista("Markai", ""))

    def test_groq_grande_y_si_no_el_turbo(self):
        import io
        import urllib.error
        pedidos = []

        def abrir(pedido, timeout):
            pedidos.append(pedido.data)
            if len(pedidos) == 1:
                raise urllib.error.HTTPError(pedido.full_url, 429, "cupo", {}, io.BytesIO(b""))
            return io.BytesIO(b'{"text": " abre la consola "}')
        with mock.patch.object(oido.urllib.request, "urlopen", abrir):
            self.assertEqual(oido.con_groq(b"RIFF", "llave"), "abre la consola")
        self.assertIn(b'name="model"\r\n\r\nwhisper-large-v3\r\n', pedidos[0])
        self.assertIn(b'name="model"\r\n\r\nwhisper-large-v3-turbo\r\n', pedidos[1])

        def mala(pedido, timeout):
            raise urllib.error.HTTPError(pedido.full_url, 401, "llave", {}, io.BytesIO(b""))
        with mock.patch.object(oido.urllib.request, "urlopen", mala), self.assertRaises(OSError):
            oido.con_groq(b"RIFF", "llave")   # la llave mala no se reintenta con otro modelo


class LocalFalso:
    """Hace de dictado_local (el servicio con Canary): qué contesta, cuánto tarda y cuántas veces se le pidió."""

    def __init__(self, texto="abre el correo", espera=0.0, roto=False, listo=True):
        self.texto, self.espera, self.roto, self.esta = texto, espera, roto, listo
        self.pedidas, self.preparadas = 0, 0

    def listo(self):
        return self.esta

    def preparar(self):
        self.preparadas += 1
        return True

    def oir(self, wav):
        self.pedidas += 1
        time.sleep(self.espera)
        if self.roto:
            raise ConnectionRefusedError("sin servicio")
        return self.texto


class DictadoSinInternet(unittest.IsolatedAsyncioTestCase):
    """Beta 25/11: Canary en el equipo primero (haya red o no); la nube de respaldo sin que se note."""

    WAV = oido.cabecera_wav(32000) + b"\x10\x00" * 16000   # 1 s

    async def pasar(self, local, red=True, llaves=None, nube="hola desde la nube", nube_espera=0.0, solo=False):
        llamadas = []

        def groq(wav, llave, pista=None):
            llamadas.append(llave)
            time.sleep(nube_espera)
            if isinstance(nube, Exception):
                raise nube
            return nube
        o = oido.Oido()
        with mock.patch.object(oido, "dictado_local", local), \
                mock.patch.object(oido.puente, "hay_internet", return_value=red), \
                mock.patch.object(oido, "con_groq", groq), \
                mock.patch.object(oido, "solo_en_el_equipo", return_value=solo):
            texto, motivo, o.por_nube = await o.pasar_a_texto(self.WAV, {"groq": "llave"} if llaves is None else llaves)
        self.assertEqual(o.por_nube, bool(llamadas) and texto == nube, "por_nube: solo si el texto es de la nube")
        return texto, motivo, llamadas, o

    def test_elegir_segun_red(self):
        llaves = {"groq": "g"}
        self.assertEqual(oido.elegir(llaves, local=True, red=True), ["equipo", "groq"])
        self.assertEqual(oido.elegir(llaves, local=True, red=False), ["equipo"], "sin red: solo el equipo")
        self.assertEqual(oido.elegir(llaves, local=False, red=True), ["groq"], "sin Canary: como antes")
        self.assertEqual(oido.elegir(llaves, local=False, red=False), [])
        self.assertEqual(oido.elegir({}, local=True, red=True), ["equipo"], "sin llaves también se dicta")

    async def test_con_canary_la_voz_no_sale(self):
        local = LocalFalso("Marcai, abre el correo.")
        texto, motivo, nube, _ = await self.pasar(local)
        self.assertEqual((texto, motivo), ("Markai, abre el correo", None))
        self.assertEqual(nube, [], "con internet también: la nube ni se entera")
        self.assertEqual(local.pedidas, 1)

    async def test_sin_red_solo_el_equipo(self):
        texto, motivo, nube, _ = await self.pasar(LocalFalso("pon música"), red=False)
        self.assertEqual(texto, "pon música")
        self.assertEqual(nube, [])

    async def test_sin_red_y_falla_no_espera_a_la_nube(self):
        texto, motivo, nube, _ = await self.pasar(LocalFalso(roto=True), red=False)
        self.assertEqual((texto, nube), ("", []))
        self.assertIsNone(motivo)

    async def test_si_falla_la_nube_sin_que_se_note(self):
        texto, motivo, nube, o = await self.pasar(LocalFalso(roto=True))
        self.assertEqual((texto, motivo, nube), ("hola desde la nube", None, ["llave"]))
        self.assertEqual(o.local_fallos, 1)

    async def test_si_no_saca_nada_prueba_la_nube(self):
        texto, _, nube, _ = await self.pasar(LocalFalso(""))
        self.assertEqual((texto, nube), ("hola desde la nube", ["llave"]))

    async def test_si_va_lento_la_nube_a_la_vez(self):
        with mock.patch.object(oido, "LENTO_BASE", 0.2), mock.patch.object(oido, "LENTO_POR_SEGUNDO", 0.0):
            t0 = time.monotonic()
            texto, _, nube, _ = await self.pasar(LocalFalso("del equipo", espera=1.5))
            self.assertEqual((texto, nube), ("hola desde la nube", ["llave"]))
            self.assertLess(time.monotonic() - t0, 1.2, "no espera al lento")
            # y si el del equipo acaba antes que la nube, vale el suyo
            texto, _, nube, _ = await self.pasar(LocalFalso("del equipo", espera=0.4), nube_espera=1.5)
            self.assertEqual(texto, "del equipo")

    async def test_lento_sin_nube_se_le_espera(self):
        with mock.patch.object(oido, "LENTO_BASE", 0.1), mock.patch.object(oido, "LENTO_POR_SEGUNDO", 0.0):
            texto, _, nube, _ = await self.pasar(LocalFalso("del equipo", espera=0.5), red=False)
        self.assertEqual((texto, nube), ("del equipo", []))

    async def test_tras_fallar_seguido_descansa_si_hay_nube(self):
        local = LocalFalso(roto=True)
        o = oido.Oido()
        with mock.patch.object(oido, "dictado_local", local), \
                mock.patch.object(oido.puente, "hay_internet", return_value=True), \
                mock.patch.object(oido, "con_groq", return_value="de la nube"):
            for _ in range(oido.FALLOS_LOCAL + 2):
                self.assertEqual((await o.pasar_a_texto(self.WAV, {"groq": "g"}))[0], "de la nube")
            self.assertEqual(local.pedidas, oido.FALLOS_LOCAL, "tras 2 fallos, un rato sin pedírselo")
            self.assertTrue(o.local_listo(hay_nube=False), "sin nube se le vuelve a pedir")
            local.roto, local.texto = False, "ya va"
            o.local_pausa = 0
            self.assertEqual((await o.pasar_a_texto(self.WAV, {"groq": "g"}))[0], "ya va")
            self.assertEqual(o.local_fallos, 0)

    async def test_solo_en_el_equipo_la_nube_nunca_entra(self):
        """Revisión 25/11: con el ajuste «dictado solo en el equipo», la voz no va a la nube aunque falle el del equipo."""
        for local in (LocalFalso(roto=True), LocalFalso(""), LocalFalso(listo=False), None):
            texto, motivo, nube, o = await self.pasar(local, solo=True)
            self.assertEqual((texto, nube, o.por_nube), ("", [], False), local)
        self.assertEqual(motivo, "solo_equipo", "sin dictado en el equipo: se dice por qué")
        with mock.patch.object(oido, "LENTO_BASE", 0.05), mock.patch.object(oido, "LENTO_POR_SEGUNDO", 0.0):
            texto, _, nube, o = await self.pasar(LocalFalso("del equipo", espera=0.3), solo=True)
        self.assertEqual((texto, nube, o.por_nube), ("del equipo", [], False), "lento: se le espera, sin la nube")

    async def test_por_nube_se_dice(self):
        texto, _, _, o = await self.pasar(LocalFalso(roto=True))
        self.assertEqual((texto, o.por_nube), ("hola desde la nube", True))
        texto, _, _, o = await self.pasar(LocalFalso("abre el correo"))
        self.assertEqual((texto, o.por_nube), ("abre el correo", False))
        texto, _, _, o = await self.pasar(None)
        self.assertTrue(o.por_nube)
        with mock.patch.object(oido, "LENTO_BASE", 0.2), mock.patch.object(oido, "LENTO_POR_SEGUNDO", 0.0):
            _, _, _, o = await self.pasar(LocalFalso("del equipo", espera=1.5))
            self.assertTrue(o.por_nube, "ganó la nube")
            _, _, _, o = await self.pasar(LocalFalso("del equipo", espera=0.4), nube_espera=1.5)
            self.assertFalse(o.por_nube, "ganó el equipo")

    async def test_el_pedido_lleva_por_nube(self):
        o, avisos = oido.Oido(), []
        o.mandar = avisos.append
        ruta = pathlib.Path(tempfile.mkdtemp()) / "voz.wav"
        ruta.write_bytes(self.WAV)
        proceso = mock.Mock(returncode=0)
        proceso.wait = mock.AsyncMock()
        o.grabando = (proceso, ruta, 0)
        o.llaves = mock.AsyncMock(return_value={"groq": "g"})
        o.pasar_a_texto = mock.AsyncMock(return_value=("abre el correo", None, True))
        with mock.patch.object(oido, "preparar", return_value=(self.WAV, None)):
            await o.terminar()
        pedido = next(a for a in avisos if a["tipo"] == "pedido")
        self.assertIs(pedido["por_nube"], True)
        self.assertIs(next(a for a in avisos if a["tipo"] == "oido.parcial")["por_nube"], True)

    def test_el_ajuste(self):
        d = pathlib.Path(tempfile.mkdtemp())
        f = d / "ajustes.json"
        self.assertFalse(oido.solo_en_el_equipo(f), "sin ajustes: como siempre")
        for contenido, solo in (('{"dictado_solo_equipo": true, "palabra": false}', True),
                                ('{"dictado_solo_equipo": false}', False), ('{"dictado_solo_equipo": "sí"}', False),
                                ("[]", False), ("roto", False)):
            f.write_text(contenido)
            self.assertEqual(oido.solo_en_el_equipo(f), solo, contenido)
        f.write_text('{"dictado_solo_equipo": true}')
        with mock.patch.dict("os.environ", {"MARKAI_DATOS": str(d)}):
            self.assertTrue(oido.solo_en_el_equipo(), "el ajustes.json de sus datos, como el núcleo")

    async def test_sin_canary_el_dictado_de_siempre(self):
        for local in (None, LocalFalso(listo=False)):
            texto, motivo, nube, _ = await self.pasar(local)
            self.assertEqual((texto, nube), ("hola desde la nube", ["llave"]))
        import socket
        import urllib.error
        sin_red = urllib.error.URLError(socket.gaierror(-3, "sin red"))
        texto, motivo, nube, _ = await self.pasar(None, nube=sin_red)
        self.assertEqual((texto, motivo), ("", "sin_red"))
        texto, motivo, nube, _ = await self.pasar(None, red=False)
        self.assertEqual((texto, motivo, nube), ("", "sin_red", []), "sin red: se dice al momento, sin esperar")
        texto, motivo, nube, _ = await self.pasar(None, llaves={})
        self.assertEqual((texto, motivo), ("", "sin_llave"))

    async def test_al_pulsar_el_micro_canary_va_cargando(self):
        local = LocalFalso()
        o, avisos = oido.Oido(), []
        o.mandar = avisos.append

        async def falso(*argv, **k):
            return mock.Mock(returncode=None)
        with mock.patch.object(oido, "dictado_local", local), \
                mock.patch.object(oido, "CARPETA", pathlib.Path(tempfile.mkdtemp())), \
                mock.patch.object(oido.asyncio, "create_subprocess_exec", falso), \
                mock.patch.object(oido.Oido, "vigilar", mock.AsyncMock()):
            await o.empezar()
            await asyncio.sleep(0.1)
        self.assertEqual(local.preparadas, 1)

    async def test_el_oido_se_presenta_solo_con_canary(self):
        o = oido.Oido()
        o.llaves = mock.AsyncMock(return_value={"groq": None, "gemini": None})
        conectado = asyncio.Event()

        async def abrir(ruta):
            conectado.set()
            raise OSError("sin núcleo")
        with mock.patch.object(oido, "dictado_local", LocalFalso()), \
                mock.patch.object(oido.asyncio, "open_unix_connection", abrir):
            tarea = asyncio.create_task(o.vivir())
            await asyncio.wait_for(conectado.wait(), 3)
            tarea.cancel()
        with mock.patch.object(oido, "dictado_local", LocalFalso(listo=False)), \
                mock.patch.object(oido.asyncio, "open_unix_connection", abrir):
            conectado.clear()
            tarea = asyncio.create_task(o.vivir())
            await asyncio.sleep(0.3)
            self.assertFalse(conectado.is_set(), "sin Canary ni nube no hay dictado: no se presenta")
            tarea.cancel()


class MarkaiBienEscrito(unittest.TestCase):
    """25/11: sin pista, Canary oye «Marca y», «Marcai»… Se escribe «Markai» donde ya se limpiaba lo dictado."""

    def test_formas_del_nombre(self):
        for dicho, queda in [("Marca y cuánta batería le queda al computador.", "Markai, cuánta batería le queda al computador"),
                             ("Marcai, abre el correo", "Markai, abre el correo"),
                             ("markay pon música", "Markai pon música"),
                             ("Mark ai, qué hora es", "Markai, qué hora es"),
                             ("Márkai abre YouTube", "Markai abre YouTube"),
                             ("¿Marca y qué hora es?", "¿Markai, qué hora es?"),
                             ("Oye marca y, apaga el wifi", "Oye Markai, apaga el wifi"),
                             ("Marca y", "Markai"),
                             ("abre la configuración de marcai os", "abre la configuración de Markai OS"),
                             ("Markai, abre el correo", "Markai, abre el correo"),
                             # revisión 25/11: con una orden (también con «me» pegado) o una pregunta detrás
                             ("Marca y pon música", "Markai, pon música"),
                             ("Marca y muéstrame las fotos de ayer", "Markai, muéstrame las fotos de ayer"),
                             ("Marca y dime la hora", "Markai, dime la hora"),
                             ("Marca i, ¿cómo va la batería?", "Markai, ¿cómo va la batería?"),
                             ("Marca y por favor abre el correo", "Markai, por favor abre el correo"),
                             ("Marca y puedes subir el volumen", "Markai, puedes subir el volumen"),
                             ("Marca y busque mis facturas", "Markai, busque mis facturas")]:
            self.assertEqual(oido.limpio(dicho), queda, dicho)

    def test_no_es_el_nombre(self):
        for dicho in ["Me gusta esa marca y el precio", "Marcas de ropa", "Vamos al mercado", "Marcos abre la puerta",
                      "El mar Caribe", "marca el número de Ana y cuelga", "la marca i otra",
                      # revisión 25/11: «Marca y» delante sin orden ni pregunta detrás es la marca
                      "Marca y modelo de mi portátil", "Marca y precio del televisor", "Marca y que no se rompa",
                      "Marca y color del coche", "Marca y como mucho dos"]:
            self.assertEqual(oido.limpio(dicho), dicho, dicho)



class PalabraFalsa:
    """Hace de palabra.Palabra: dice «oída» cuando se le pide y cuenta lo que mira."""

    def __init__(self):
        self.mirado, self.reinicios, self.disparar = 0, 0, False

    def oir(self, datos):
        self.mirado += 1
        disparo, self.disparar = self.disparar, False
        return disparo

    def reiniciar(self):
        self.reinicios += 1

    def gasto(self):
        return 0.0, 0.0, 0.0


class PalabraDeFondo(unittest.IsolatedAsyncioTestCase):
    """JC 20/11: despertar diciendo «Markai». El micrófono de fondo, sin micrófono de verdad."""

    def nuevo(self):
        o, mandado = oido.Oido(), []
        o.mandar = mandado.append
        o.escritor = mock.Mock()
        o.palabra = PalabraFalsa()
        return o, mandado

    def test_grabacion_del_flujo_es_un_wav_bueno(self):
        import wave
        ruta = pathlib.Path(tempfile.mkdtemp()) / "d.wav"
        g = oido.GrabacionDelFlujo(ruta, b"\x01\x00" * 1600)
        g.escribir(b"\x02\x00" * 800)
        self.assertIsNone(g.returncode)
        g.terminate()
        self.assertEqual(g.returncode, 0)
        with wave.open(str(ruta)) as w:
            self.assertEqual((w.getframerate(), w.getnchannels(), w.getnframes()), (16000, 1, 2400))
        g.escribir(b"\x03\x00")   # ya cerrada: no pasa nada
        g2 = oido.GrabacionDelFlujo(ruta)
        g2.cortado()
        self.assertEqual(g2.returncode, 1)

    async def test_no_se_oye_a_si_misma(self):
        o, _ = self.nuevo()
        o.poner_hablando(True)
        await o.trozo_de_fondo(bytes(2048))
        o.poner_hablando(False)   # acaba de callar: un poco más sin mirar (el eco de la sala)
        await o.trozo_de_fondo(bytes(2048))
        self.assertEqual(o.palabra.mirado, 0)
        o.callada_hasta = 0
        await o.trozo_de_fondo(bytes(2048))
        self.assertEqual((o.palabra.mirado, o.palabra.reinicios), (1, 1), "lo de antes no cuenta: empieza de cero")

    async def test_dictando_con_el_micro_no_mira(self):
        o, _ = self.nuevo()
        o.grabando = (mock.Mock(), None, 0)
        await o.trozo_de_fondo(bytes(2048))
        self.assertEqual(o.palabra.mirado, 0)

    async def test_sin_nucleo_no_mira(self):
        o, _ = self.nuevo()
        o.escritor = None
        await o.trozo_de_fondo(bytes(2048))
        self.assertEqual(o.palabra.mirado, 0)

    async def test_markai_y_el_dictado_sigue_con_lo_dicho(self):
        o, mandado = self.nuevo()
        o.vad = mock.Mock(activo=True, probabilidades=lambda a: [0.0] * (len(a) // 1024), reiniciar=lambda: None)
        o.palabra.disparar = True
        await o.trozo_de_fondo(b"\x05\x00" * 1024)
        self.assertIn({"tipo": "oido.palabra"}, mandado)
        await o.trozo_de_fondo(b"\x06\x00" * 1024)   # «…abre YouTube», mientras el núcleo contesta
        self.assertEqual(o.palabra.mirado, 1, "tras «Markai» ya no se mira la palabra")
        o.flujo = mock.Mock(returncode=None)
        with mock.patch.object(oido, "CARPETA", pathlib.Path(tempfile.mkdtemp())):
            await o.empezar(por="palabra")
            self.assertIn({"tipo": "oido.despierto"}, mandado)
            self.assertIsInstance(o.grabando[0], oido.GrabacionDelFlujo)
            self.assertEqual(o.sin_voz, oido.SIN_VOZ_PALABRA)
            await o.trozo_de_fondo(b"\x07\x00" * 1024)
            ruta = o.grabando[1]
            datos = ruta.read_bytes()[44:]
            self.assertEqual(datos, b"\x06\x00" * 1024 + b"\x07\x00" * 1024, "lo dicho tras «Markai», sin perderlo")
            await o.terminar(nada=True)
            self.assertFalse(ruta.exists(), "el audio no se queda en ningún sitio")
        self.assertIsNone(o.desde_flujo)
        self.assertTrue(o.limpiar)
        self.assertEqual(mandado[-1], {"tipo": "oido.nada"})

    async def test_si_el_nucleo_no_la_quiere_se_olvida(self):
        o, mandado = self.nuevo()
        o.palabra.disparar = True
        await o.trozo_de_fondo(bytes(2048))
        o.tras_palabra_caduca = 0   # el núcleo no contestó (pantalla bloqueada, ocupado)
        await o.trozo_de_fondo(bytes(2048))
        self.assertIsNone(o.tras_palabra)
        self.assertEqual(o.palabra.mirado, 2, "vuelve a escuchar su nombre")

    async def test_apagar_cierra_el_micro(self):
        o, _ = self.nuevo()
        o.flujo = mock.Mock(returncode=None)
        o.poner_palabra(False)
        o.flujo.terminate.assert_called_once()
        self.assertFalse(o.palabra_activa)

    async def test_encender_sin_modelos_no_rompe(self):
        o, mandado = self.nuevo()
        o.palabra = None
        with mock.patch.object(oido.palabra_mod.Palabra, "cargar", return_value=None):
            o.poner_palabra(True)
            await asyncio.wait_for(o.tarea_flujo, 5)
        self.assertIsNone(o.flujo)
        # revisión 20/11: se dice al núcleo (que apaga el ajuste y avisa), y aquí queda apagada
        self.assertIn({"tipo": "oido.sin_palabra"}, mandado)
        self.assertFalse(o.palabra_activa)

    def test_constantes(self):
        self.assertEqual((oido.SIN_VOZ, oido.SIN_VOZ_PALABRA), (8.0, 3.0))

    async def test_sin_palabra_py_el_dictado_arranca(self):
        # revisión 20/11: la imagen no traía palabra.py y `import palabra` tiraba el dictado entero
        with mock.patch.dict(sys.modules, {"palabra": None}):
            c = importlib.machinery.SourceFileLoader("oido_sin", str(pathlib.Path(__file__).with_name("oido")))
            sin = importlib.util.module_from_spec(importlib.util.spec_from_loader("oido_sin", c))
            c.exec_module(sin)
        self.assertIsNone(sin.palabra_mod)
        o, mandado = sin.Oido(), []
        o.mandar = mandado.append
        o.poner_palabra(True)
        self.assertEqual(mandado, [{"tipo": "oido.sin_palabra"}])
        self.assertFalse(o.palabra_activa)
        self.assertIsNone(o.tarea_flujo)

    async def test_pedido_tras_markai_va_marcado(self):
        o, mandado = self.nuevo()
        o.flujo = mock.Mock(returncode=None)
        o.llaves = mock.AsyncMock(return_value={"groq": "llave"})
        with mock.patch.object(oido, "CARPETA", pathlib.Path(tempfile.mkdtemp())), \
                mock.patch.object(oido, "con_groq", return_value="abre YouTube"), \
                mock.patch.object(oido.puente, "hay_internet", return_value=True), \
                mock.patch.object(oido, "dictado_local", None), \
                mock.patch.object(oido, "ajustar_micro", return_value=None):
            await o.empezar(por="palabra")
            o.grabando[0].escribir(b"\x10\x20" * 16000)
            await o.terminar()
            self.assertEqual(mandado[-1], {"tipo": "pedido", "texto": "abre YouTube", "origen": "palabra",
                                           "por_nube": True})
            o.por_palabra = False   # el micro pulsado: como siempre
            ruta = oido.CARPETA / "otra.wav"
            o.grabando = (oido.GrabacionDelFlujo(ruta, b"\x10\x20" * 16000), ruta, 0)
            await o.terminar()
            self.assertEqual(mandado[-1]["origen"], "voz")

    async def test_micro_de_fondo_cortado_al_empezar_no_deja_sorda_la_palabra(self):
        # revisión 20/11: si el micrófono de fondo se cerraba en los primeros 0,4 s de un dictado abierto por
        # «Markai», todo lo que llegaba después iba a un archivo cerrado y la palabra no volvía a oírse nunca
        o, mandado = self.nuevo()
        o.palabra_activa = True
        abiertos = []

        async def falso(*argv, **k):
            proceso = FlujoFalso()
            abiertos.append(proceso)
            if len(abiertos) == 1:
                with mock.patch.object(oido, "CARPETA", pathlib.Path(tempfile.mkdtemp())):
                    o.flujo = proceso
                    await o.empezar(por="palabra")   # «Markai»: el dictado toma el micro de fondo…
                proceso.cerrar()                     # …que se cierra al momento
            return proceso
        with mock.patch.object(oido.asyncio, "create_subprocess_exec", falso):
            o.vad = mock.Mock(activo=True, probabilidades=lambda a: [], reiniciar=lambda: None)
            tarea = asyncio.create_task(o.escuchar_siempre())
            for _ in range(100):
                await asyncio.sleep(0.01)
                if abiertos and o.desde_flujo is None:
                    break
            self.assertIsNone(o.desde_flujo, "el dictado cortado ya no se lleva el audio de fondo")
            o.grabando = None   # vigilar() lo vio cerrado y reintentó con su propio micrófono (ya acabó)
            antes = o.palabra.mirado
            await o.trozo_de_fondo(bytes(2048))
            self.assertEqual(o.palabra.mirado, antes + 1, "vuelve a escuchar «Markai»")
            self.assertIsNone(o.flujo)
            o.palabra_activa = False
            tarea.cancel()
            await asyncio.wait({tarea}, timeout=5)

    async def test_un_dictado_cerrado_no_recibe_mas(self):
        o, _ = self.nuevo()
        g = oido.GrabacionDelFlujo(pathlib.Path(tempfile.mkdtemp()) / "d.wav")
        g.cortado()
        o.desde_flujo = g
        await o.trozo_de_fondo(bytes(2048))
        self.assertIsNone(o.desde_flujo)
        self.assertEqual(o.palabra.mirado, 1)

    async def test_apagar_y_encender_rapido_no_cierra_el_micro_nuevo(self):
        # revisión 20/11: el final de la tarea vieja cerraba (y olvidaba) el micrófono de la nueva
        o, _ = self.nuevo()
        abiertos = []

        async def falso(*argv, **k):
            abiertos.append(FlujoFalso(espera=0.1))
            return abiertos[-1]
        with mock.patch.object(oido.asyncio, "create_subprocess_exec", falso):
            o.poner_palabra(True)
            for _ in range(20):
                await asyncio.sleep(0.01)
                if abiertos:
                    break
            vieja = o.tarea_flujo
            o.poner_palabra(False)
            o.poner_palabra(True)
            await asyncio.wait({vieja}, timeout=2)
            for _ in range(50):
                await asyncio.sleep(0.01)
                if len(abiertos) >= 2 and o.flujo is abiertos[-1]:
                    break
            await asyncio.sleep(0.2)   # el final de la vieja (espera a su micrófono) ya pasó
            self.assertEqual(len(abiertos), 2)
            self.assertIs(o.flujo, abiertos[1], "el micrófono nuevo sigue ahí")
            self.assertIsNone(abiertos[1].returncode, "y abierto")
            o.poner_palabra(False)
            await asyncio.sleep(0.2)


class FlujoFalso:
    """Hace de pw-record para el micrófono de fondo: da audio hasta que se cierra."""

    def __init__(self, espera=0.0):
        self.returncode = None
        self.stdout = asyncio.StreamReader()
        self.espera = espera

    def cerrar(self):
        if self.returncode is None:
            self.returncode = 0
            self.stdout.feed_eof()

    def terminate(self):   # como un proceso de verdad: el código de salida llega al recogerlo (wait)
        if not self.stdout.at_eof():
            self.stdout.feed_eof()

    async def wait(self):
        if self.espera:
            await asyncio.sleep(self.espera)
        if self.returncode is None:
            self.returncode = 0
        return self.returncode


class SinDictado(unittest.TestCase):
    """JC 22/11: sin internet decía «No te oí». Auditoría 22/11 (hallazgo 4): el audio iba a Gemini sin su «sí»."""
    def test_gemini_solo_con_su_si(self):
        ambas = {"groq": "g", "gemini": "m"}
        self.assertEqual([n for n, _ in oido.dictados(ambas, consentido=False)], ["groq"])
        self.assertEqual([n for n, _ in oido.dictados(ambas, consentido=True)], ["groq", "gemini"])
        self.assertEqual(oido.dictados({"gemini": "m"}, consentido=False), [], "sin su «sí», el audio no va a Gemini")
        self.assertEqual([n for n, _ in oido.dictados({"gemini": "m"}, consentido=True)], ["gemini"])

    def test_gemini_mira_su_ajuste(self):
        import conectar
        d = pathlib.Path(tempfile.mkdtemp(prefix="markai-priv-"))
        with mock.patch.object(conectar, "CONFIG", d):
            self.assertEqual(oido.dictados({"gemini": "m"}), [], "sin preguntar todavía: como «no»")
            (d / "privacidad.json").write_text('{"datos_a_gemini": false}')
            self.assertEqual(oido.dictados({"gemini": "m"}), [])
            (d / "privacidad.json").write_text('{"datos_a_gemini": true}')
            self.assertEqual([n for n, _ in oido.dictados({"gemini": "m"})], ["gemini"])

    def test_por_que(self):
        import socket
        import urllib.error
        sin_red = urllib.error.URLError(socket.gaierror(-3, "Temporary failure in name resolution"))
        self.assertEqual(oido.por_que_sin_dictado(0, []), "sin_llave")
        # revisión 22/11 (M2): solo la llave de Gemini y sin su «sí»: se dice que falta el permiso, no la llave
        self.assertEqual(oido.por_que_sin_dictado(0, [], {"gemini": "m"}), "sin_permiso_gemini")
        self.assertEqual(oido.por_que_sin_dictado(0, [], {}), "sin_llave")
        self.assertEqual(oido.por_que_sin_dictado(1, [sin_red]), "sin_red")
        self.assertEqual(oido.por_que_sin_dictado(2, [sin_red, TimeoutError()]), "sin_red")
        mala = urllib.error.HTTPError("https://x", 401, "Unauthorized", {}, None)
        self.assertEqual(oido.por_que_sin_dictado(1, [mala]), "sin_llave")
        self.assertIsNone(oido.por_que_sin_dictado(1, []), "contestó vacío: no se oyó nada")
        self.assertIsNone(oido.por_que_sin_dictado(1, [urllib.error.HTTPError("https://x", 500, "x", {}, None)]))


class CerrarEscuchando(unittest.IsolatedAsyncioTestCase):
    """Revisión 25/11: la persona cierra la barra mientras escucha: el oído para sin pasar a texto («descarta»)."""

    def test_para_con_descarta_no_pasa_a_texto(self):
        fuente = pathlib.Path(__file__).with_name("oido").read_text(encoding="utf-8")
        self.assertIn('await self.terminar(nada=msg.get("descarta") is True)', fuente)

    async def test_terminar_sin_nada_no_dicta(self):
        o = oido.Oido()
        mandado = []
        o.mandar = mandado.append
        ruta = pathlib.Path(tempfile.mkdtemp()) / "voz.wav"
        ruta.write_bytes(b"\0" * (oido.TASA * 2 * 2))   # 2 s grabados

        class Proceso:
            def terminate(self):
                pass

            async def wait(self):
                return 0
        o.grabando = (Proceso(), ruta, time.monotonic())
        with mock.patch.object(o, "pasar_a_texto", side_effect=AssertionError("no se dicta lo descartado")):
            await o.terminar(nada=True)
        self.assertEqual(mandado, [{"tipo": "oido.nada"}])
        self.assertFalse(ruta.exists(), "el audio no se queda")


class CambiarDeIA(unittest.IsolatedAsyncioTestCase):
    """Amigo de JC 27/11: tras bajar la IA de 5,7 GB, «Markai» dejó de oírlo. Con la memoria apretada (la IA nueva
    cargando) abrir el micrófono de fondo puede fallar y el detector puede dar error: antes la tarea de la palabra se
    acababa sin aviso y quedaba sorda para siempre con el ajuste encendido."""

    def nuevo(self):
        o = oido.Oido()
        o.mandar = lambda m: None
        o.escritor = mock.Mock()
        o.palabra = PalabraFalsa()
        o.callada_hasta = 0
        return o

    async def test_si_no_se_puede_abrir_el_micro_se_reintenta(self):
        o = self.nuevo()
        abiertos, intentos = [], []

        async def falso(*argv, **k):
            intentos.append(1)
            if len(intentos) <= 2:
                raise OSError(12, "Cannot allocate memory")
            abiertos.append(FlujoFalso())
            return abiertos[-1]
        dormir = asyncio.sleep
        with mock.patch.object(oido.asyncio, "create_subprocess_exec", falso), \
                mock.patch.object(oido.asyncio, "sleep", lambda s: dormir(0)):
            o.poner_palabra(True)
            for _ in range(200):
                await dormir(0.005)
                if abiertos:
                    break
            self.assertTrue(abiertos, "tras fallar dos veces, el micrófono de fondo vuelve a abrirse")
            self.assertFalse(o.tarea_flujo.done())
            abiertos[-1].stdout.feed_data(bytes(2048))
            for _ in range(100):
                await dormir(0.005)
                if o.palabra.mirado:
                    break
            self.assertEqual(o.palabra.mirado, 1, "y vuelve a escuchar «Markai»")
            tarea = o.tarea_flujo
            o.poner_palabra(False)
            await asyncio.wait({tarea}, timeout=2)

    async def test_un_fallo_del_detector_no_la_deja_sorda(self):
        o = self.nuevo()
        flujo = FlujoFalso()
        fallar = [True]
        oir = o.palabra.oir

        def oir_que_falla(datos):
            if fallar[0]:
                fallar[0] = False
                raise RuntimeError("onnxruntime: bad allocation")
            return oir(datos)
        o.palabra.oir = oir_que_falla

        async def falso(*argv, **k):
            return flujo
        with mock.patch.object(oido.asyncio, "create_subprocess_exec", falso):
            o.poner_palabra(True)
            flujo.stdout.feed_data(bytes(2048))   # este trozo hace fallar al detector
            for _ in range(200):
                await asyncio.sleep(0.005)
                if not fallar[0]:
                    break
            flujo.stdout.feed_data(bytes(2048))
            for _ in range(200):
                await asyncio.sleep(0.005)
                if o.palabra.mirado:
                    break
            self.assertFalse(o.tarea_flujo.done(), "la tarea de la palabra sigue viva")
            self.assertEqual(o.palabra.mirado, 1, "el trozo siguiente ya se mira")
            o.poner_palabra(False)

    async def test_el_nucleo_la_recuerda_y_vuelve(self):
        # si aun así la tarea se hubiera acabado, el núcleo repite «palabra activa» (guardia_oido) y se reabre
        o = self.nuevo()
        o.palabra_activa = True
        o.tarea_flujo = asyncio.create_task(asyncio.sleep(0))
        await o.tarea_flujo
        abiertos = []

        async def falso(*argv, **k):
            abiertos.append(FlujoFalso())
            return abiertos[-1]
        with mock.patch.object(oido.asyncio, "create_subprocess_exec", falso):
            o.poner_palabra(True)
            for _ in range(100):
                await asyncio.sleep(0.005)
                if abiertos:
                    break
            self.assertEqual(len(abiertos), 1)
            o.poner_palabra(True)   # con el micrófono ya abierto, repetirlo no abre otro
            await asyncio.sleep(0.02)
            self.assertEqual(len(abiertos), 1)
            o.poner_palabra(False)

    def test_servicio_nunca_se_rinde(self):
        unidad = (pathlib.Path(__file__).with_name("markai-dictado.service")).read_text()
        self.assertIn("Restart=always", unidad)
        self.assertIn("StartLimitIntervalSec=0", unidad)
        local = (pathlib.Path(__file__).with_name("markai-dictado-local.service")).read_text()
        self.assertIn("StartLimitIntervalSec=0", local)
        ia = (pathlib.Path(__file__).parents[2] / "sistema" / "markai-ia.service").read_text()
        self.assertRegex(ia, r"(?m)^OOMScoreAdjust=[1-9]\d*$", "si falta memoria, primero la IA (vuelve sola)")


if __name__ == "__main__":
    unittest.main()
