"""voz_local · las voces sin internet (JC 26/11): la rápida (Piper davefx, en la ISO) y la natural (Kokoro ef_dora,
bajada en equipos modernos). Huellas y fuentes fijas, lo vetado (la ald con licencia de investigación) por su huella,
cómo se arma davefx para sherpa-onnx, estructuras, el servicio por su socket (cuál habla, la medida, «para»), la
bajada, el paso de root, quitar la ald de antes y el empaquetado.  python3 v3/sistema/prueba_voz_local.py

Sin los modelos, todo se prueba con dobles (también en el Mac). Con la voz en el equipo (/usr/lib/markai/voz/… y las
librerías del dictado, Linux x86-64), además dice frases de verdad y mide cuánto tarda.
De verdad en el Mac (descargas en el scratchpad, nunca en el repositorio):
  MARKAI_PRUEBA_SHERPA=carpeta-de-libsherpa (la de macOS: sin mirar la huella de las librerías)
  MARKAI_PRUEBA_PIPER=carpeta-de-davefx-armada   MARKAI_PRUEBA_KOKORO=carpeta-de-kokoro
  MARKAI_PRUEBA_CANARY=carpeta-de-canary (encoder/decoder/tokens): oye si dice bien la primera palabra
  MARKAI_PRUEBA_FUENTES=carpeta con es_ES-davefx-medium.onnx(.json), MODEL_CARD y espeak-ng-data.tar.bz2: la fábrica
"""
import array
import asyncio
import hashlib
import json
import os
import pathlib
import platform
import re
import shutil
import socket
import struct
import sys
import tempfile
import time
import unicodedata
import unittest
from unittest import mock

AQUI = pathlib.Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
import dictado_local as d  # noqa: E402
import voz_local as v  # noqa: E402
from prueba_dictado_local import Respuesta, tar_bz2  # noqa: E402

BANCO = RAIZ / "sistema/voz-banco/markai-medir-voz.sh"
LA_ALD = {   # la ald: nunca entra (26/11)
    "c60cf7bc853eb01a875fba0756523fecf9d9f46c763b19785d223fc981fb4fb6",   # vits-piper-es_MX-ald-medium.tar.bz2 (lessac)
    "b8198f4e0495029a686db2f7a7cb70bd4b3d6fe4300e3ee743d8a82602194389",   # su modelo.onnx
    "6ca4b9bc22b3fa19792c212822186fa0f34cb73c1bdced6be83e4038aa946e10",   # la reentrenada (se come la primera palabra)
}


def _todas_las_huellas():
    salida = set()
    for tabla in (v.PIEZAS, v.PIEZAS_NATURAL):
        salida |= {sha for _u, _t, sha, _q in tabla.values()}
    for tabla in (v.ARCHIVOS, v.ARCHIVOS_NATURAL):
        salida |= {sha for _t, sha in tabla.values()}
    return salida


class Huellas(unittest.TestCase):
    """Fuentes fijas (revisión de Hugging Face, archivos de sherpa-onnx) y una huella para cada archivo."""

    def test_davefx_de_la_revision_fijada(self):
        self.assertTrue(v.PUBLICAR, "JC 26/11: davefx, elegida: la ISO la lleva y la actualización la baja")
        self.assertEqual(v.REVISION_HF, "5ec43b186ef915a195d3ddbcfd9916e76c503c3f")
        base = f"https://huggingface.co/rhasspy/piper-voices/resolve/{v.REVISION_HF}/es/es_ES/davefx/medium/"
        self.assertEqual(v.PIEZAS["davefx-onnx"][:3], (base + "es_ES-davefx-medium.onnx", 63221984,
                                                       "d2c9224e122321aac3c33343957fff4d0f465226cb74c66b0f520ca3f8c0dd07"))
        self.assertEqual(v.PIEZAS["davefx-json"][:3], (base + "es_ES-davefx-medium.onnx.json", 6175,
                                                       "7d82d069eccca0f87963bd23c33166fe1ef6d24a6b231543931bfe692397f256"))
        self.assertEqual(v.PIEZAS["davefx-ficha"][0], base + "MODEL_CARD")
        self.assertNotIn("vits-piper-es_ES-davefx", json.dumps(v.PIEZAS), "la davefx de sherpa es la VIEJA (lessac)")
        self.assertEqual(v.PIEZAS["espeak"][:3], ("https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/"
                                                  "espeak-ng-data.tar.bz2", 7252012,
                                                  "4135ccf82e1f40613491c0874d4945ae9e9c7840933d8e25a6f9e003d9ebf533"))
        for url, *_ in v.PIEZAS.values():
            self.assertTrue(url.startswith("https://"), url)

    def test_los_parametros_de_la_muestra_de_jc(self):
        self.assertEqual(v.VOZ_ESPEAK, "es-419")
        self.assertEqual(v.RUIDO, (0.5, 0.333), "los de su ficha y los de la muestra que oyó JC")
        with tempfile.TemporaryDirectory() as d:   # sin ficha (o con la de davefx): el de davefx
            self.assertEqual(v.ruido_de(d), v.RUIDO)

    def test_serena_la_que_eligio_jc(self):
        """JC 15/12: en italiano, Serena, con sus fonemas, su ruido y los datos de espeak-ng del italiano."""
        self.assertEqual((v.VOZ_ESPEAK_IT, v.RUIDO_IT, v.SID_KOKORO_IT), ("it", (0.6, 0.4), 35))
        quiero = v.PIEZAS_IT["espeak"][3]
        self.assertEqual(set(quiero.values()) | {"modelo.onnx", "tokens.txt", "MODEL_CARD"}, set(v.ARCHIVOS_IT))
        self.assertEqual(v.PIEZAS_IT["espeak"][:3], v.PIEZAS["espeak"][:3])
        self.assertNotEqual(v.DE_LA_ISO_IT, v.DE_LA_ISO_EN)

    def test_kristin_la_que_eligio_jc(self):
        """JC 15/12: en inglés, Kristin (la n.º 2), con sus fonemas, su ruido y sus datos de espeak-ng."""
        self.assertEqual((v.VOZ_ESPEAK_EN, v.RUIDO_EN, v.SID_KOKORO_EN), ("en", (0.667, 0.8), 3))
        quiero = v.PIEZAS_EN["espeak"][3]
        self.assertEqual(set(quiero.values()) | {"modelo.onnx", "tokens.txt", "MODEL_CARD"}, set(v.ARCHIVOS_EN))
        self.assertEqual(v.PIEZAS_EN["espeak"][:3], v.PIEZAS["espeak"][:3], "los mismos datos de espeak-ng")
        self.assertIn(v.REVISION_HF_EN, v.PIEZAS_EN["kristin-onnx"][0])
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "MODEL_CARD").write_bytes(b"x")
            self.assertEqual(v.ruido_de(d), v.RUIDO)

    def test_kokoro_la_del_banco(self):
        banco = BANCO.read_text()
        gh = re.search(r'^GH = "([^"]+)"', banco, re.M).group(1)
        m = re.search(r'"kokoro": \(f"\{GH\}([^"]+)", (\d+),\s*"([0-9a-f]{64})"', banco)
        url, tamano, sha, quiero = v.PIEZAS_NATURAL["kokoro"]
        self.assertEqual((url, tamano, sha), (gh + m.group(1), int(m.group(2)), m.group(3)))
        self.assertEqual(set(quiero.values()), set(v.ARCHIVOS_NATURAL), "cada archivo que se saca tiene su huella")
        self.assertEqual(v.SID_KOKORO, 28, "ef_dora, como el banco (--sid=28)")
        self.assertIn("--sid=28", banco)

    def test_cada_archivo_con_su_huella(self):
        for tabla in (v.ARCHIVOS, v.ARCHIVOS_NATURAL):
            for rel, (tamano, sha) in tabla.items():
                self.assertRegex(sha, r"^[0-9a-f]{64}$", rel)
                self.assertGreater(tamano, 0, rel)
        sacados = {r for *_x, q in v.PIEZAS.values() if isinstance(q, dict) for r in q.values()}
        sueltos = {q for *_x, q in v.PIEZAS.values() if isinstance(q, str)}
        self.assertEqual(sueltos, {"onnx", "json", "MODEL_CARD"})
        self.assertEqual(set(v.ARCHIVOS), sacados | {"modelo.onnx", "tokens.txt", "MODEL_CARD"})
        self.assertIn("espeak-ng-data/lang/roa/es-419", v.ARCHIVOS)
        self.assertEqual({r: v.ARCHIVOS[r] for r in sacados}, {r: v.ARCHIVOS_NATURAL[r] for r in sacados},
                         "los mismos datos de espeak-ng en las dos voces")


class LaAldNuncaEntra(unittest.TestCase):
    """JC 26/11: la ald con licencia de investigación («lessac») ni en la ISO ni en la bajada, por su huella."""

    def setUp(self):
        self.t = pathlib.Path(tempfile.mkdtemp(prefix="mvl-ald-"))
        self.addCleanup(shutil.rmtree, self.t, True)

    def test_vetada_por_su_huella(self):
        self.assertEqual(set(v.VETADAS), LA_ALD)
        self.assertFalse(_todas_las_huellas() & LA_ALD, "ninguna tabla de lo que va la nombra")
        banco = BANCO.read_text()
        sha_banco = re.search(r'"piper": \(f"\{GH\}[^"]+", \d+,\s*"([0-9a-f]{64})"', banco).group(1)
        self.assertIn(sha_banco, v.VETADAS, "la ald del banco de voz es justo la vetada")
        self.assertNotIn("es_MX-ald", json.dumps([v.PIEZAS, v.PIEZAS_NATURAL]))

    def test_si_aparece_no_pasa_ni_cuenta(self):
        falsa = b"la ald de lessac"
        (self.t / "bajado").mkdir()
        (self.t / "bajado/modelo.onnx").write_bytes(falsa)
        with mock.patch.dict(v.VETADAS, {hashlib.sha256(falsa).hexdigest(): "prueba"}):
            self.assertEqual(v.vetadas(self.t / "bajado"), ["modelo.onnx"])
            self.assertEqual(v.pasar(origen=self.t / "bajado", destino=self.t / "usr"), 1)
            self.assertFalse((self.t / "usr").exists(), "root no copia nada")
            # la vieja en /usr/lib/markai/voz/piper (el Asus): la actualización la quita entera
            (self.t / "piper/espeak-ng-data").mkdir(parents=True)
            (self.t / "piper/modelo.onnx").write_bytes(falsa)
            self.assertEqual(v.quitar_vieja(self.t / "piper"), 0)
            self.assertFalse((self.t / "piper").exists())

    def test_quitar_vieja_no_toca_davefx_buena(self):
        archivos = {"modelo.onnx": (3, hashlib.sha256(b"dfx").hexdigest())}
        (self.t / "piper").mkdir()
        (self.t / "piper/modelo.onnx").write_bytes(b"dfx")
        with mock.patch.object(v, "ARCHIVOS", archivos):
            self.assertEqual(v.quitar_vieja(self.t / "piper"), 0)
            self.assertTrue((self.t / "piper/modelo.onnx").exists())
            (self.t / "piper/modelo.onnx").write_bytes(b"ald")   # otra voz (la de antes): fuera
            v.quitar_vieja(self.t / "piper")
            self.assertFalse((self.t / "piper").exists())
        self.assertEqual(v.quitar_vieja(self.t / "no-hay"), 0)

    def test_la_comprobacion_de_la_iso_la_rechaza(self):
        falsa = b"otra ald"
        (self.t / "voz").mkdir()
        (self.t / "voz/x.onnx").write_bytes(falsa)
        with mock.patch.dict(v.VETADAS, {hashlib.sha256(falsa).hexdigest(): "prueba"}), \
                mock.patch.object(v, "ARCHIVOS", {"x.onnx": (len(falsa), hashlib.sha256(falsa).hexdigest())}), \
                mock.patch.object(sys, "argv", ["voz_local.py", "comprobar", str(self.t / "voz")]), \
                self.assertRaises(SystemExit) as fin:
            _main()
        self.assertIn("x.onnx", str(fin.exception.code), "aunque cuadre con la tabla, lo vetado no pasa")


def _main():
    """Corre voz_local.py como programa con las tablas (parcheadas) del módulo ya cargado."""
    codigo = (AQUI / "voz_local.py").read_text()
    main = codigo[codigo.index('if __name__ == "__main__":'):]
    exec(compile(main, "voz_local.py", "exec"), {**vars(v), "__name__": "__main__"})


def _onnx_y_json(t):
    """Un .onnx y un .onnx.json de Piper de mentira (para armar sin bajar 63 MB)."""
    onnx = t / "voz.onnx"
    onnx.write_bytes(b"\x08\x07" + bytes(range(256)) * 40)
    mapa = {"_": [0], "^": [1], "$": [2], " ": [3], "a": [14], "ˈ": [120], "aɪ": [158], "s": [31]}
    js = t / "voz.onnx.json"
    js.write_text(json.dumps({"num_speakers": 1, "audio": {"sample_rate": 22050}, "phoneme_id_map": mapa,
                              "inference": {"noise_scale": 0.5, "noise_w": 0.333}}), encoding="utf-8")
    return onnx, js


class ArmarPiper(unittest.TestCase):
    """modelo.onnx y tokens.txt para sherpa-onnx, armados en la fábrica y en la bajada: siempre los mismos bytes."""

    def test_reproducible_y_lo_que_lleva(self):
        t = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        onnx, js = _onnx_y_json(t)
        v.armar_piper(onnx, js, t / "a")
        v.armar_piper(onnx, js, t / "b")
        for n in ("modelo.onnx", "tokens.txt"):
            self.assertEqual((t / "a" / n).read_bytes(), (t / "b" / n).read_bytes(), n)
            self.assertEqual((t / "a" / n).stat().st_mode & 0o777, 0o644)
        modelo = (t / "a/modelo.onnx").read_bytes()
        self.assertTrue(modelo.startswith(onnx.read_bytes()), "el modelo, intacto; los metadatos, detrás")
        extra = modelo[len(onnx.read_bytes()):]
        for k, x in (("model_type", "vits"), ("comment", "piper"), ("voice", "es-419"), ("has_espeak", "1"),
                     ("n_speakers", "1"), ("sample_rate", "22050")):
            self.assertIn(b"\x0a" + bytes([len(k)]) + k.encode() + b"\x12" + bytes([len(x)]) + x.encode(), extra, k)
        self.assertEqual(extra[0], 14 << 3 | 2, "campo 14 de ModelProto (metadata_props)")
        self.assertEqual((t / "a/tokens.txt").read_text(encoding="utf-8"),
                         "_ 0\n^ 1\n$ 2\n  3\na 14\ns 31\nˈ 120\n", "por id, solo los de un carácter")

    @unittest.skipUnless(os.environ.get("MARKAI_PRUEBA_FUENTES"), "sin las fuentes de verdad (MARKAI_PRUEBA_FUENTES)")
    def test_con_las_fuentes_de_verdad_da_las_huellas_fijas(self):
        t = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        v.poner(os.environ["MARKAI_PRUEBA_FUENTES"], t / "voz", limite_bps=0, abrir=None)
        self.assertEqual(d.comprobar(t / "voz", v.ARCHIVOS), [])
        self.assertEqual(sorted(str(p.relative_to(t / "voz")) for p in (t / "voz").rglob("*") if p.is_file()),
                         sorted(v.ARCHIVOS))


class Estructuras(unittest.TestCase):
    """Las de c-api.h 1.13.8 (offsetof/sizeof del compilador, 26/11): si no cuadran, no se llama a nada."""

    def test_tamano_y_posiciones(self):
        self.assertEqual(v.ctypes.sizeof(v._ConfigTts), v.TAMANO_CONFIG)
        for ruta, pos in v.POSICIONES.items():
            self.assertEqual(v.posicion(ruta), pos, ruta)
        self.assertEqual(v.ctypes.sizeof(v._Audio), 16)

    def test_librerias_malas_no_se_cargan(self):
        t = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        for n in ("libsherpa-onnx-c-api.so", "libonnxruntime.so"):
            (t / n).write_bytes(b"no es")
        for motor in (v.Piper, v.Kokoro):
            with self.assertRaisesRegex(OSError, "no es la que debe"):
                motor(t, libreria=t / "libsherpa-onnx-c-api.so")
        self.assertEqual(v.MOTORES, {"rapida": v.Piper, "natural": v.Kokoro})


class Trozos(unittest.TestCase):
    def test_por_frases_y_las_largas_en_comas(self):
        self.assertEqual(v.trozos("Hola. ¿Qué tal? Bien"), ["Hola.", "¿Qué tal?", "Bien"])
        larga = ", ".join(["una cosa más que decir"] * 20) + "."
        partes = v.trozos(larga)
        self.assertGreater(len(partes), 1)
        self.assertTrue(all(len(p) <= v.TROZO_MAX for p in partes))
        self.assertEqual(" ".join(partes).replace(" ", ""), larga.replace(" ", ""))
        self.assertEqual(v.trozos("…  ,"), [])


class DondeEsta(unittest.TestCase):
    def test_solo_de_usr_lib_y_con_las_librerias_del_dictado(self):
        self.assertEqual(v.CARPETAS, [pathlib.Path("/usr/lib/markai/voz/piper")])
        self.assertEqual(v.CARPETAS_NATURAL, [pathlib.Path("/usr/lib/markai/voz/kokoro")])
        self.assertEqual(v.LIBRERIAS, pathlib.Path("/usr/lib/markai/dictado/lib"))
        t = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, t, True)
        archivos = {"modelo.onnx": (3, hashlib.sha256(b"abc").hexdigest())}
        natural = {"model.int8.onnx": (2, hashlib.sha256(b"kk").hexdigest())}
        libs = {"lib/a.so": (2, hashlib.sha256(b"xy").hexdigest())}
        with mock.patch.object(v, "ARCHIVOS", archivos), mock.patch.object(v, "CARPETAS", [t / "voz"]), \
                mock.patch.object(v, "ARCHIVOS_NATURAL", natural), mock.patch.object(v, "CARPETAS_NATURAL", [t / "k"]), \
                mock.patch.object(v, "LIBRERIAS", t / "dictado/lib"), mock.patch.object(d, "ARCHIVOS", libs):
            self.assertIsNone(v.buscar())
            (t / "voz").mkdir()
            (t / "voz/modelo.onnx").write_bytes(b"abc")
            self.assertIsNone(v.buscar(), "sin las librerías del dictado no hay voz")
            (t / "dictado/lib").mkdir(parents=True)
            (t / "dictado/lib/a.so").write_bytes(b"xy")
            self.assertEqual(v.buscar(), t / "voz")
            self.assertIsNone(v.buscar("natural"))
            (t / "k").mkdir()
            (t / "k/model.int8.onnx").write_bytes(b"kk")
            self.assertEqual(v.buscar("natural"), t / "k")

    def test_da_para_la_natural(self):
        """El criterio de la IA (equipo.py: AVX2) y ≥ 4 núcleos."""
        self.assertTrue(v.da_para_natural(rapido=True, nucleos=4))
        self.assertFalse(v.da_para_natural(rapido=True, nucleos=2))
        self.assertFalse(v.da_para_natural(rapido=False, nucleos=8), "el Asus (i7-3537U, sin AVX2): la rápida")
        sys.path.insert(0, str(RAIZ / "v3/nucleo"))
        import equipo
        with mock.patch.object(equipo, "procesador_rapido", return_value=False):
            self.assertFalse(v.da_para_natural(nucleos=16))
        with mock.patch.object(equipo, "procesador_rapido", return_value=True):
            self.assertTrue(v.da_para_natural(nucleos=16))


class MotorFalso:
    NOMBRE = "falso"

    def __init__(self, carpeta=None, lento=0.0, tasa=22050):
        self.dichos, self.lento, self.cerrado, self.tasa = [], lento, False, tasa

    def decir(self, texto, velocidad=1.0):
        time.sleep(self.lento)
        if texto == "falla":
            raise OSError("roto")
        self.dichos.append((texto, velocidad))
        return self.tasa, bytes(int(len(texto) * 100 / velocidad) * 2)

    def cerrar(self):
        self.cerrado = True


class ElServicio(unittest.IsolatedAsyncioTestCase):
    """Por su socket, como lo usa el núcleo: trozo a trozo; «para» (colgar) deja de fabricar; cuál de las dos habla."""

    async def asyncSetUp(self):
        self.t = pathlib.Path(tempfile.mkdtemp(prefix="mvl-", dir="/tmp"))
        self.ruta = self.t / "voz.sock"
        self.motor, self.natural = MotorFalso(), MotorFalso(tasa=24000)
        self.cargadas = []
        self.carpetas = {"rapida": self.t, "natural": None}
        self.da_para = True

        def fabrica(cual, motor):
            def hacer(carpeta):
                self.cargadas.append(cual)
                motor.cerrado = False
                return motor
            return hacer
        self.servicio = v.Servicio(carpetas=self.carpetas, medida=self.t / "estado/voz-medida.json",
                                   fabricas={"rapida": fabrica("rapida", self.motor),
                                             "natural": fabrica("natural", self.natural)},
                                   da_para=lambda: self.da_para)
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.bind(str(self.ruta))
        s.listen(4)
        s.setblocking(False)
        self.vida = asyncio.ensure_future(self.servicio.vivir(s, dormir=0.3, de_systemd=True))

    async def asyncTearDown(self):
        self.vida.cancel()
        try:
            await self.vida
        except (asyncio.CancelledError, Exception):
            pass
        shutil.rmtree(self.t, ignore_errors=True)

    async def pedir(self, msg):
        lector, escritor = await asyncio.open_unix_connection(str(self.ruta))
        escritor.write((json.dumps(msg) + "\n").encode())
        await escritor.drain()
        salida = []
        while True:
            linea = await asyncio.wait_for(lector.readline(), 5)
            if not linea:
                break
            r = json.loads(linea)
            if r.get("bytes"):
                r["audio"] = await lector.readexactly(r["bytes"])
            salida.append(r)
            if r.get("fin") or not r.get("ok") or "cargado" in r:
                break
        escritor.close()
        return salida

    async def test_decir_por_trozos(self):
        r = await self.pedir({"tipo": "decir", "texto": "Hola. ¿Qué tal estás hoy?", "velocidad": 1.0})
        self.assertEqual([x.get("tasa") for x in r[:-1]], [22050, 22050])
        self.assertTrue(r[-1]["fin"])
        self.assertEqual([t for t, _ in self.motor.dichos], ["Hola.", "¿Qué tal estás hoy?"])
        self.assertEqual(len(r[0]["audio"]), r[0]["bytes"])

    async def test_velocidad(self):
        await self.pedir({"tipo": "decir", "texto": "Más despacio.", "velocidad": 0.8})
        self.assertEqual(self.motor.dichos[-1][1], 0.8)

    async def test_pedidos_malos(self):
        for msg in ({"tipo": "decir", "texto": ""}, {"tipo": "decir", "texto": "x" * 5000},
                    {"tipo": "decir", "texto": "hola", "velocidad": "rápido"}, {"tipo": "otra"},
                    {"tipo": "decir", "texto": "hola", "velocidad": True},
                    {"tipo": "decir", "texto": "hola", "voz": "ald"}, {"tipo": "estado", "voz": 3}):
            r = await self.pedir(msg)
            self.assertEqual(r, [{"ok": False, "error": "pedido"}], msg)
        r = await self.pedir({"tipo": "decir", "texto": "falla"})
        self.assertEqual(r[-1], {"ok": False, "error": "OSError"}, "el fallo se dice; el núcleo pasa a las grabadas")

    async def test_preparar_y_estado(self):
        r = await self.pedir({"tipo": "estado"})
        self.assertEqual((r[0]["cargado"], r[0]["voz"], r[0]["hay"]), (False, "rapida", {"rapida": True, "natural": False}))
        await self.pedir({"tipo": "preparar"})
        await asyncio.sleep(0.2)
        self.assertTrue((await self.pedir({"tipo": "estado"}))[0]["cargado"])

    async def test_sin_ninguna_voz(self):
        self.carpetas["rapida"] = None
        self.assertEqual((await self.pedir({"tipo": "estado"}))[0]["voz"], None)
        r = await self.pedir({"tipo": "decir", "texto": "Hola."})
        self.assertEqual(r, [{"ok": False, "error": "OSError"}], "sin voz: el núcleo pasa a las grabadas")

    async def test_la_pedida_y_si_no_esta_la_rapida(self):
        await self.pedir({"tipo": "decir", "texto": "Hola.", "voz": "natural"})
        self.assertEqual(self.cargadas, ["rapida"], "la natural aún no está: habla la rápida")
        self.carpetas["natural"] = self.t
        r = await self.pedir({"tipo": "decir", "texto": "Ya llegó.", "voz": "natural"})
        self.assertEqual(r[0]["tasa"], 24000)
        self.assertEqual(self.cargadas, ["rapida", "natural"])
        self.assertTrue(self.motor.cerrado, "nunca dos voces en memoria")
        self.assertFalse((self.t / "estado").exists(), "pedida por la persona: no se mide")
        await self.pedir({"tipo": "decir", "texto": "Otra vez rápida.", "voz": "rapida"})
        self.assertEqual(self.cargadas[-1], "rapida")
        self.assertTrue(self.natural.cerrado)

    async def test_sola_la_natural_si_da_y_pasa_la_medida(self):
        self.carpetas["natural"] = self.t
        await self.pedir({"tipo": "decir", "texto": "Hola, ¿qué tal?"})
        self.assertEqual(self.cargadas, ["natural"])
        self.assertEqual([x for x, _ in self.natural.dichos], ["Hola.", v.FRASE_MEDIDA, "Hola, ¿qué tal?"],
                         "se calienta, se mide una vez con su frase fija y habla")
        medida = json.loads((self.t / "estado/voz-medida.json").read_text())
        self.assertIs(medida["natural"], True)
        self.assertEqual(set(medida), {"natural", "tiempo_real", "primero"}, "solo números: ni texto ni audio")
        await self.pedir({"tipo": "decir", "texto": "Otra."})
        self.assertEqual(self.natural.dichos[-1][0], "Otra.")
        self.assertEqual(sum(1 for x, _ in self.natural.dichos if x == v.FRASE_MEDIDA), 1, "se mide una sola vez")

    async def test_si_no_pasa_la_medida_sigue_la_rapida(self):
        self.carpetas["natural"] = self.t
        with mock.patch.object(v, "LIMITE_TIEMPO_REAL", -1.0):
            await self.pedir({"tipo": "decir", "texto": "Hola, ¿qué tal?"})
        self.assertEqual(self.cargadas, ["natural", "rapida"])
        self.assertEqual(self.motor.dichos[-1][0], "Hola, ¿qué tal?")
        self.assertIs(json.loads((self.t / "estado/voz-medida.json").read_text())["natural"], False)
        await self.pedir({"tipo": "decir", "texto": "Otra."})
        self.assertEqual(self.cargadas, ["natural", "rapida"], "ya medida: ni se vuelve a cargar")
        self.assertEqual((await self.pedir({"tipo": "estado"}))[0]["voz"], "rapida")
        await self.pedir({"tipo": "decir", "texto": "La pido yo.", "voz": "natural"})
        self.assertEqual(self.natural.dichos[-1][0], "La pido yo.", "si la persona la pide, la tiene")

    async def test_equipo_viejo_la_rapida(self):
        self.carpetas["natural"] = self.t
        self.da_para = False
        await self.pedir({"tipo": "decir", "texto": "Hola."})
        self.assertEqual(self.cargadas, ["rapida"])
        r = await self.pedir({"tipo": "estado"})
        self.assertEqual((r[0]["voz"], r[0]["da_para_natural"]), ("rapida", False))

    async def test_colgar_deja_de_fabricar(self):
        """«Para»: el núcleo cuelga; lo que falta de ese pedido ya no se fabrica."""
        self.motor.lento = 0.15
        lector, escritor = await asyncio.open_unix_connection(str(self.ruta))
        texto = " ".join(f"Frase número {i}." for i in range(20))
        escritor.write((json.dumps({"tipo": "decir", "texto": texto}) + "\n").encode())
        await escritor.drain()
        await asyncio.wait_for(lector.readline(), 5)   # el primer trozo ya llegó
        escritor.close()
        await asyncio.sleep(0.8)
        self.assertLess(len(self.motor.dichos), 8, "siguió fabricando tras colgar")

    async def test_se_duerme_sin_pedidos(self):
        await self.pedir({"tipo": "decir", "texto": "Hola."})
        await asyncio.wait_for(self.vida, 5)   # de_systemd: se va y suelta la memoria; el socket lo despierta
        # Asus 30/11: el archivo de la puerta es de systemd. Al dormirse no se borra: si no, el primer pedido tras
        # dormir no encontraba la puerta («la voz del equipo no habló (sin su puerta)»)
        self.assertTrue(self.ruta.exists(), "la puerta sigue para el siguiente pedido")


class LaBajada(unittest.TestCase):
    """La rápida: la misma unidad del dictado la baja (tras actualizar por USB); la natural, la suya, solo en equipos
    que dan para ella. Con sus huellas; root solo copia lo bueno."""

    def setUp(self):
        self.t = pathlib.Path(tempfile.mkdtemp(prefix="markai-voz-bajar-"))
        self.addCleanup(shutil.rmtree, self.t, True)
        onnx, js = _onnx_y_json(self.t)
        v.armar_piper(onnx, js, self.t / "armada")
        espeak = {"espeak-ng-data/es_dict": b"es" * 9, "espeak-ng-data/lang/roa/es-419": b"name Spanish\n"}
        ficha = b"# Model card for davefx (medium)\n"
        self.archivos = {r: (len(b), hashlib.sha256(b).hexdigest()) for r, b in espeak.items()}
        for n in ("modelo.onnx", "tokens.txt"):
            b = (self.t / "armada" / n).read_bytes()
            self.archivos[n] = (len(b), hashlib.sha256(b).hexdigest())
        self.archivos["MODEL_CARD"] = (len(ficha), hashlib.sha256(ficha).hexdigest())
        miembros = {f"espeak-ng-data/{r.split('/', 1)[1]}": b for r, b in espeak.items()}
        miembros["espeak-ng-data/ru_dict"] = b"no se usa"
        tar = tar_bz2(miembros)
        self.datos = {"https://hf/voz.onnx": onnx.read_bytes(), "https://hf/voz.onnx.json": js.read_bytes(),
                      "https://hf/MODEL_CARD": ficha, "https://gh/espeak-ng-data.tar.bz2": tar}
        piezas = {"onnx": ("https://hf/voz.onnx", None, None, "onnx"), "json": ("https://hf/voz.onnx.json", None, None, "json"),
                  "ficha": ("https://hf/MODEL_CARD", None, None, "MODEL_CARD"),
                  "espeak": ("https://gh/espeak-ng-data.tar.bz2", None, None, {m: m for m in espeak})}
        piezas = {k: (u, len(self.datos[u]), hashlib.sha256(self.datos[u]).hexdigest(), q) for k, (u, _t, _s, q) in piezas.items()}
        # la natural: un .tar.bz2 como el de sherpa-onnx
        natural = {"model.int8.onnx": b"kokoro" * 50, "voices.bin": b"dora" * 10, "tokens.txt": b"a 1\n", **espeak}
        self.archivos_natural = {r: (len(b), hashlib.sha256(b).hexdigest()) for r, b in natural.items()}
        self.datos["https://gh/kokoro.tar.bz2"] = tar_bz2({f"k/{r}": b for r, b in natural.items()})
        piezas_natural = {"kokoro": ("https://gh/kokoro.tar.bz2", len(self.datos["https://gh/kokoro.tar.bz2"]),
                                     hashlib.sha256(self.datos["https://gh/kokoro.tar.bz2"]).hexdigest(),
                                     {f"k/{r}": r for r in natural})}
        for p in (mock.patch.object(v, "PIEZAS", piezas), mock.patch.object(v, "ARCHIVOS", self.archivos),
                  mock.patch.object(v, "PIEZAS_NATURAL", piezas_natural),
                  mock.patch.object(v, "ARCHIVOS_NATURAL", self.archivos_natural),
                  mock.patch.object(v, "DE_LA_ISO", self.t / "iso"), mock.patch.object(v, "NATURAL", self.t / "kokoro"),
                  mock.patch.object(d, "LIMITE_BPS", 0)):
            p.start()
            self.addCleanup(p.stop)
        self.pedidos = []

    def abrir(self, pedido, timeout=None):
        self.pedidos.append(pedido.full_url)
        return Respuesta(self.datos[pedido.full_url], 200)

    def bajar(self, cual="rapida", da_para=True):
        return v.bajar(cual, base=self.t / "estado", abrir=self.abrir, maquina="x86_64", medida=lambda: False,
                       da_para=lambda: da_para)

    def test_baja_arma_comprueba_pasa_y_limpia(self):
        self.assertEqual(self.bajar(), 0)
        final = self.t / "estado/voz-davefx-v1"
        self.assertEqual(d.comprobar(final, self.archivos), [])
        self.assertEqual((final / "modelo.onnx").read_bytes(), (self.t / "armada/modelo.onnx").read_bytes(),
                         "la bajada arma lo mismo que la fábrica")
        self.assertFalse((final / "espeak-ng-data/ru_dict").exists(), "solo lo que usa el español")
        self.assertEqual(sorted(p.name for p in (self.t / "estado").iterdir()), ["voz-davefx-v1"], "las fuentes, fuera")
        self.assertEqual(v.pasar(origen=final, destino=self.t / "iso"), 0)
        self.assertEqual(d.comprobar(self.t / "iso", self.archivos), [])
        for f in (self.t / "iso").rglob("*"):
            self.assertEqual(f.stat().st_mode & 0o777, 0o755 if f.is_dir() else 0o644, f)
        self.assertEqual(v.limpiar(base=self.t / "estado"), 0)
        self.assertFalse(final.exists())
        n = len(self.pedidos)
        self.assertEqual(self.bajar(), 0)
        self.assertEqual(len(self.pedidos), n, "ya está: una sola vez")

    def test_huella_mala_no_pasa(self):
        self.assertEqual(self.bajar(), 0)
        final = self.t / "estado/voz-davefx-v1"
        b = (final / "tokens.txt").read_bytes()
        (final / "tokens.txt").write_bytes(b[:-2] + b"9\n")   # mismo tamaño, otra huella
        self.assertEqual(v.pasar(origen=final, destino=self.t / "iso"), 1)
        self.assertFalse((self.t / "iso").exists(), "nada a medias en /usr/lib")

    def test_descarga_mala_se_borra(self):
        u = "https://hf/voz.onnx"
        self.datos[u] = self.datos[u][:-1] + bytes([self.datos[u][-1] ^ 1])
        self.assertEqual(self.bajar(), 1)
        self.assertFalse((self.t / "estado/voz-davefx-v1").exists())
        self.assertEqual([p.name for p in (self.t / "estado").iterdir() if not p.name.startswith(".")], [])

    def test_la_ald_de_antes_se_cambia_por_davefx(self):
        """El Asus de pruebas: tenía la ald (y lo bajado de b0b580f). La actualización la quita; la unidad pone davefx."""
        (self.t / "iso/espeak-ng-data").mkdir(parents=True)
        (self.t / "iso/modelo.onnx").write_bytes(b"ald" * 30)
        (self.t / "iso/MODEL_CARD").write_bytes(b"ald")
        (self.t / "estado/voz-v1").mkdir(parents=True)
        (self.t / "estado/voz-v1/modelo.onnx").write_bytes(b"ald")
        self.assertEqual(v.quitar_vieja(self.t / "iso"), 0)
        self.assertFalse((self.t / "iso").exists())
        self.assertEqual(self.bajar(), 0)
        self.assertEqual(v.pasar(destino=self.t / "iso", origen=self.t / "estado/voz-davefx-v1"), 0)
        self.assertEqual(d.comprobar(self.t / "iso", self.archivos), [])
        self.assertEqual(sorted(str(p.relative_to(self.t / "iso")) for p in (self.t / "iso").rglob("*") if p.is_file()),
                         sorted(self.archivos), "de la ald no queda nada")
        v.limpiar(base=self.t / "estado")
        self.assertFalse((self.t / "estado/voz-v1").exists(), "lo bajado de la ald, fuera")

    def test_natural_solo_en_equipos_que_dan(self):
        self.assertEqual(self.bajar("natural", da_para=False), 0)
        self.assertEqual(self.pedidos, [], "el Asus (sin AVX2): ni la pide")
        self.assertEqual(self.bajar("natural"), 0)
        self.assertEqual(self.pedidos, ["https://gh/kokoro.tar.bz2"])
        final = self.t / "estado/kokoro-v1"
        self.assertEqual(d.comprobar(final, self.archivos_natural), [])
        self.assertEqual(v.pasar("natural", origen=final, destino=self.t / "kokoro"), 0)
        self.assertEqual(d.comprobar(self.t / "kokoro", self.archivos_natural), [])
        self.assertEqual(v.limpiar("natural", base=self.t / "estado"), 0)
        self.assertFalse(final.exists())
        self.assertEqual(self.bajar("natural"), 0)
        self.assertEqual(len(self.pedidos), 1, "ya está: una sola vez")

    def test_sin_publicar_ni_baja_ni_fabrica(self):
        with mock.patch.object(v, "PUBLICAR", False):
            self.assertEqual(self.bajar(), 0)
            self.assertEqual(self.bajar("natural"), 0)
            with mock.patch.object(sys, "argv", ["voz_local.py", "fabricar", str(self.t / "f"), str(self.t / "c")]), \
                    self.assertRaises(SystemExit) as fin:
                _main()
            self.assertIn("no se publica", str(fin.exception.code))
        self.assertEqual(self.pedidos, [])
        self.assertFalse((self.t / "c").exists())

    def test_la_fabrica(self):
        """La ISO: «fabricar» pone davefx en la carpeta con sus huellas (sin límite de velocidad) y «comprobar» la mira."""
        for u, b in self.datos.items():   # las fuentes ya bajadas en /srv/markai-fuentes
            (self.t / "f").mkdir(exist_ok=True)
            (self.t / "f" / u.rsplit("/", 1)[1]).write_bytes(b)
        with mock.patch.object(sys, "argv", ["voz_local.py", "fabricar", str(self.t / "f"), str(self.t / "c")]):
            _main()
        self.assertEqual(d.comprobar(self.t / "c", self.archivos), [])
        with mock.patch.object(sys, "argv", ["voz_local.py", "comprobar", str(self.t / "c")]), \
                self.assertRaises(SystemExit) as fin:
            _main()
        self.assertEqual(fin.exception.code, 0)

    def test_no_toca(self):
        self.assertEqual(v.bajar(base=self.t / "e", abrir=self.abrir, maquina="aarch64", medida=lambda: False), 0)
        self.assertEqual(v.bajar(base=self.t / "e", abrir=self.abrir, maquina="x86_64", medida=lambda: True), 0)
        self.assertEqual(v.bajar("natural", base=self.t / "e", abrir=self.abrir, maquina="x86_64", medida=lambda: True,
                                 da_para=lambda: True), 0)
        self.assertEqual(self.pedidos, [], "ni en ARM ni con los datos del celular")


class Empaquetado(unittest.TestCase):
    """En la ISO (davefx con su huella y licencias; Kokoro no), en montar-sistema y en la actualización."""

    def test_unidades(self):
        servicio = (AQUI / "markai-voz-local.service").read_text()
        for cosa in ("RestrictAddressFamilies=AF_UNIX\n", "NoNewPrivileges=yes", "SystemCallFilter=@system-service",
                     "ExecStart=/usr/bin/python3 -s -E /usr/lib/markai/v3/sistema/voz_local.py servir", "MemoryMax=",
                     "Requires=markai-voz-local.socket"):
            self.assertIn(cosa, servicio)
        socket_ = (AQUI / "markai-voz-local.socket").read_text()
        self.assertIn("ListenStream=%t/markai/voz-local.sock", socket_)
        self.assertIn("SocketMode=0600", socket_)
        bajar = (AQUI / "markai-dictado-bajar.service").read_text()
        for cosa in ("ConditionPathExists=|!/usr/lib/markai/voz/piper/modelo.onnx",
                     "ExecStart=-/usr/bin/python3 -s -E /usr/lib/markai/v3/sistema/voz_local.py bajar\n",
                     "ExecStartPost=-+/usr/bin/python3 -I /usr/lib/markai/v3/sistema/voz_local.py pasar\n",
                     "ExecStartPost=-/usr/bin/python3 -s -E /usr/lib/markai/v3/sistema/voz_local.py limpiar\n"):
            self.assertIn(cosa, bajar)
        self.assertLess(bajar.index("voz_local.py bajar"), bajar.index("voz_local.py pasar"))
        self.assertLess(bajar.index("voz_local.py pasar"), bajar.index("voz_local.py limpiar"))
        self.assertEqual(v.ruta_socket().name, "voz-local.sock")

    def test_la_unidad_de_la_natural(self):
        """Kokoro: el mismo camino que el dictado (usuario de usar y tirar y copia de root), solo con AVX2."""
        u = (AQUI / "markai-voz-natural-bajar.service").read_text()
        for cosa in ("DynamicUser=yes\n", "NoNewPrivileges=yes", "CapabilityBoundingSet=\n", "ProtectSystem=strict",
                     "ProtectHome=yes", "StateDirectory=markai-voz\n", "StateDirectoryMode=0700", "ConditionCPUFeature=avx2",
                     "ConditionArchitecture=x86-64", "ConditionKernelCommandLine=!boot=live",
                     "ConditionPathExists=!/usr/lib/markai/voz/kokoro/model.int8.onnx",
                     "ExecStart=-/usr/bin/python3 -s -E /usr/lib/markai/v3/sistema/voz_local.py bajar natural\n",
                     "ExecStartPost=-/usr/bin/python3 -s -E /usr/lib/markai/v3/sistema/voz_local.py limpiar natural\n",
                     "IOSchedulingClass=idle"):
            self.assertIn(cosa, u)
        self.assertNotRegex(u, r"(?m)^(User|Group)=")
        self.assertEqual(re.findall(r"(?m)^Exec\w*=[-@:!]*\+.*", u),
                         ["ExecStartPost=-+/usr/bin/python3 -I /usr/lib/markai/v3/sistema/voz_local.py pasar natural"],
                         "solo copiar es de root")
        self.assertNotIn("dictado_local", re.sub(r"(?m)^#.*\n", "", u))
        self.assertEqual(str(v.BAJADO_NATURAL), "/var/lib/markai-voz")
        self.assertEqual(str(v.NATURAL / "model.int8.onnx"), "/usr/lib/markai/voz/kokoro/model.int8.onnx")
        self.assertIn("WantedBy=timers.target", (AQUI / "markai-voz-natural-bajar.timer").read_text())

    def test_la_iso_lleva_davefx_y_no_kokoro(self):
        iso = (RAIZ / "sistema/ubuntu/hacer-iso-ubuntu.sh").read_text()
        for cosa in ('voz_local.py" fabricar /srv/markai-fuentes "$A/voz-piper"', 'voz_local.py" comprobar "$A/voz-piper"',
                     'voz_local.py" comprobar "$C/usr/lib/markai/voz/piper"', "voz_local.py --probar",
                     "cp -a \\$I/voz-piper/. /usr/lib/markai/voz/piper/", "usr/lib/markai/voz > config/rootfs/excludes",
                     'cp -al "$C/usr/lib/markai/voz" capa-modelos/usr/lib/markai/', "LICENCIA-piper-es_ES-davefx.txt",
                     "LICENCIA-kokoro.txt", "LICENCIA-espeak-ng.txt", "markai-voz-local.socket",
                     '[ ! -e "$C/usr/lib/markai/voz/kokoro" ]', "v.vetadas(sys.argv[2])",
                     "markai-voz-natural-bajar.timer"):
            self.assertIn(cosa, iso)
        codigo = "\n".join(l for l in iso.splitlines() if not l.lstrip().startswith("#"))
        for cosa in ("es_MX-ald", "kokoro-int8", "voz_local.py\" fabricar /srv/markai-fuentes \"$A/voz-kokoro"):
            self.assertNotIn(cosa, codigo)

    def test_montar_sistema(self):
        montar = (RAIZ / "sistema/montar-sistema.sh").read_text()
        self.assertIn('install -m 644 "$ORIGEN/v3/sistema/voz_local.py" "$V3/sistema/"', montar)
        self.assertIn("{LICENCIA-piper-es_ES-davefx.txt,LICENCIA-piper-en_US-kristin.txt,LICENCIA-piper-it_IT-serena.txt,LICENCIA-espeak-ng.txt,LICENCIA-kokoro.txt}", montar)
        self.assertNotIn("es_MX-ald", montar)
        self.assertIn("markai-{nucleo,dictado-local,voz-local}.socket", montar)
        self.assertRegex(montar, r'UNIDADES="[^"]*markai-voz-local\.socket')
        self.assertIn("markai-voz-natural-bajar.timer", montar)
        for n in ("LICENCIA-piper-es_ES-davefx.txt", "LICENCIA-espeak-ng.txt", "LICENCIA-kokoro.txt"):
            self.assertTrue((AQUI / "modelos" / n).is_file(), n)
        self.assertFalse((AQUI / "modelos/LICENCIA-piper-es_MX-ald.txt").exists(), "la ald ya no va")

    def test_la_actualizacion_sin_modelos_quita_la_vieja_y_reinicia(self):
        hacer = (RAIZ / "sistema/actualizacion/hacer-actualizacion.sh").read_text()
        plantilla = (RAIZ / "sistema/actualizacion/plantilla.sh").read_text()
        self.assertIn('cp "$T/v3/sistema/voz_local.py" "$C/sistema/"', hacer)
        self.assertIn('cp "$T"/v3/sistema/markai-voz-local.{socket,service} "$C/usuario/"', hacer)
        self.assertIn("markai-{dictado-bajar,voz-natural-bajar}.{service,timer}", hacer)
        self.assertIn("{LICENCIA-piper-es_ES-davefx.txt,LICENCIA-piper-en_US-kristin.txt,LICENCIA-piper-it_IT-serena.txt,LICENCIA-espeak-ng.txt,LICENCIA-kokoro.txt}", hacer)
        for cosa in ("davefx-medium.onnx", "espeak-ng-data", "kokoro-int8", "es_MX-ald-medium.onnx"):
            self.assertNotIn(cosa, hacer, "los modelos no van en el archivo: se bajan")
        for cosa in ('install -m 644 "$C/sistema/voz_local.py" "$V3/sistema/" || return 1',
                     "{LICENCIA-piper-es_ES-davefx.txt,LICENCIA-piper-en_US-kristin.txt,LICENCIA-piper-it_IT-serena.txt,LICENCIA-espeak-ng.txt,LICENCIA-kokoro.txt}",
                     'rm -f "$V3/sistema/modelos/LICENCIA-piper-es_MX-ald.txt"',
                     "systemctl --global enable markai-voz-local.socket", '"$V3/sistema/voz_local.py"',
                     'python3 -I "$V3/sistema/voz_local.py" quitar-vieja',
                     "systemctl enable --now markai-voz-natural-bajar.timer",
                     'systemctl --user -M "$u@" start markai-voz-local.socket',
                     'systemctl --user -M "$u@" try-restart markai-voz-local.service'):
            self.assertIn(cosa, plantilla)
        # la ald de antes fuera ANTES de que arranque la bajada (si no, su modelo.onnx la frena)
        self.assertLess(plantilla.index("voz_local.py\" quitar-vieja"),
                        plantilla.index("systemctl start --no-block markai-dictado-bajar.service"))
        rutas = re.search(r'^RUTAS_SISTEMA="([^"]+)"', plantilla, re.M).group(1).split()
        for r in ("usr/lib/systemd/user/markai-voz-local.socket", "usr/lib/systemd/user/markai-voz-local.service",
                  "etc/systemd/system/markai-voz-natural-bajar.service", "etc/systemd/system/markai-voz-natural-bajar.timer"):
            self.assertIn(r, rutas, "--deshacer la quita")
        self.assertNotIn("usr/lib/markai/voz", " ".join(rutas), "--deshacer nunca devuelve una voz (ni la ald)")
        self.assertIn("markai-voz-local.socket", re.search(r'NUEVAS_UNIDADES="([^"]+)"', plantilla)[1])
        self.assertIn("markai-voz-local.service", re.search(r'UNIDADES_DE_SESION="([^"]+)"', plantilla)[1])


class Licencias(unittest.TestCase):
    def test_licencias_con_cadena_y_fuentes(self):
        davefx = (AQUI / "modelos/LICENCIA-piper-es_ES-davefx.txt").read_text()
        for cosa in (v.REVISION_HF, "cf910fb59f1d", v.PIEZAS["davefx-onnx"][2], v.PIEZAS["davefx-json"][2],
                     v.PIEZAS["davefx-ficha"][2], v.ARCHIVOS["modelo.onnx"][1], v.ARCHIVOS["tokens.txt"][1], "CC0",
                     "rdh", "https://github.com/OHF-Voice/voice-datasets", "https://github.com/r-dh/dutch-vl-tts",
                     "MODEL_CARD", "es-419", "voz_local.py", "lessac", *LA_ALD):
            self.assertIn(cosa, davefx)
        espeak = (AQUI / "modelos/LICENCIA-espeak-ng.txt").read_text()
        self.assertIn("GPL-3.0-or-later", espeak)
        self.assertIn(v.PIEZAS["espeak"][2], espeak)
        for r in v.PIEZAS["espeak"][3].values():
            self.assertIn(v.ARCHIVOS[r][1], espeak, r)
        kokoro = (AQUI / "modelos/LICENCIA-kokoro.txt").read_text()
        for cosa in ("Apache", v.PIEZAS_NATURAL["kokoro"][2], "ef_dora", "Koniwa", "SIWIS", "hexgrad"):
            self.assertIn(cosa, kokoro)
        for n in ("model.int8.onnx", "voices.bin", "tokens.txt", "LICENSE"):
            self.assertIn(v.ARCHIVOS_NATURAL[n][1], kokoro, n)

    def test_creditos(self):
        creditos = (RAIZ / "CREDITOS.md").read_text()
        filas = [l for l in creditos.splitlines() if l.startswith("|")]
        davefx = next(l for l in filas if "es_ES-davefx-medium" in l)
        self.assertIn("| Sí", davefx)
        self.assertIn("CC0", davefx)
        self.assertFalse([l for l in filas if "es_MX-ald" in l], "la ald no es un crédito: no va")
        self.assertIn("es_MX-ald-medium» que publica sherpa-onnx", creditos, "dicho que nunca va")
        kokoro = next(l for l in filas if "Kokoro-82M" in l)
        self.assertIn("no va en la ISO", kokoro)
        self.assertIn("Apache-2.0", kokoro)
        canary = next(l for l in filas if "Canary" in l)
        self.assertIn("| Sí", canary, "el dictado Canary va en la ISO desde 381729a")
        self.assertIn("CC-BY-4.0", canary)
        self.assertIn("NVIDIA", canary)
        self.assertIn("eSpeak NG", creditos)
        espeak = next(l for l in filas if "eSpeak NG" in l)
        self.assertIn("| Sí", espeak)
        for cosa in ("Kvantum", "breeze-gtk-theme", "Syncthing", "KDE Connect", "sherpa-onnx 1.13.8", "bienvenida"):
            self.assertIn(cosa, creditos, cosa)


# ------------------------------------------------------------------ de verdad (con las voces y sherpa-onnx)
def _libreria():
    if os.environ.get("MARKAI_PRUEBA_SHERPA"):
        sherpa = pathlib.Path(os.environ["MARKAI_PRUEBA_SHERPA"])
        return next((sherpa / n for n in ("libsherpa-onnx-c-api.so", "libsherpa-onnx-c-api.dylib")
                     if (sherpa / n).exists()), None)
    return None


def _carpeta(cual):
    """La voz con que hablar de verdad: la de las variables o la del equipo (con huellas)."""
    var = {"rapida": "MARKAI_PRUEBA_PIPER", "natural": "MARKAI_PRUEBA_KOKORO"}[cual]
    if os.environ.get(var) and _libreria():
        return pathlib.Path(os.environ[var])
    if platform.system() == "Linux" and platform.machine() == "x86_64":
        return v.buscar(cual)
    return None


def _plano(texto):
    texto = unicodedata.normalize("NFD", texto.lower())
    return re.sub(r"[^a-zñ ]", "", "".join(c for c in texto if unicodedata.category(c) != "Mn")).split()


def _oido():
    """Canary (el dictado) para oír lo que dice la voz: la del equipo o la de MARKAI_PRUEBA_CANARY."""
    if os.environ.get("MARKAI_PRUEBA_CANARY") and _libreria():
        return d.Canary(pathlib.Path(os.environ["MARKAI_PRUEBA_CANARY"]), libreria=_libreria(), comprobar=False)
    if platform.system() == "Linux" and platform.machine() == "x86_64" and d.buscar():
        return d.Canary(d.buscar())
    return None


def _a_16k(audio, tasa):
    x = array.array("h")
    x.frombytes(audio)
    n = int(len(x) * 16000 / tasa)
    y = array.array("h", (x[min(len(x) - 1, int(i * tasa / 16000))] for i in range(n))).tobytes()
    return (b"RIFF" + struct.pack("<I", 36 + len(y)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 16000, 32000, 2, 16)
            + b"data" + struct.pack("<I", len(y)) + y)


# frases de varias palabras: Canary no sabe con qué idioma va una palabra suelta («Listo.» → «Easter»)
PRIMERA_PALABRA = ("Listo, ya abrí el correo.", "No encontré esa carpeta.",
                   "Tienes tres mensajes nuevos; el más reciente es de Camila.",
                   "Voy a instalar el programa; tardará unos dos minutos.")


class DeVerdad(unittest.TestCase):
    def _motor(self, cual):
        carpeta = _carpeta(cual)
        if carpeta is None:
            self.skipTest(f"sin la voz {cual} en este equipo")
        lib = _libreria()
        if lib is None:
            self.assertEqual(d.comprobar(carpeta, v.ARCHIVOS if cual == "rapida" else v.ARCHIVOS_NATURAL), [],
                             "las huellas, dentro")
        self.assertEqual(v.vetadas(carpeta), [])
        t0 = time.monotonic()
        motor = v.MOTORES[cual](carpeta, libreria=lib, comprobar=lib is None)
        self.addCleanup(motor.cerrar)
        return motor, time.monotonic() - t0

    def test_dice_frases_y_mide(self):
        for cual, tasa_buena in (("rapida", 22050), ("natural", 24000)):
            with self.subTest(cual=cual):
                if _carpeta(cual) is None:
                    continue
                motor, carga = self._motor(cual)
                for texto in ("Listo, ya abrí el correo.", "Son las diez y treinta y tienes mil euros."):
                    t0 = time.monotonic()
                    tasa, audio = motor.decir(texto)
                    tarda, dura = time.monotonic() - t0, len(audio) / 2 / tasa
                    print(f"\n  {motor.NOMBRE}: carga {carga:.2f} s · «{texto}» {dura:.1f} s en {tarda:.2f} s "
                          f"(RTF {tarda / dura:.2f})")
                    self.assertEqual(tasa, tasa_buena)
                    self.assertGreater(dura, 0.5)
                    self.assertLess(dura, 10)
                _, normal = motor.decir("Hola, ¿qué tal?")
                _, lenta = motor.decir("Hola, ¿qué tal?", 0.8)
                self.assertGreater(len(lenta), len(normal) * 1.1, "más despacio: más largo")

    def test_dice_bien_la_primera_palabra(self):
        """Lo que hundió a la ald reentrenada: davefx (y Kokoro) dicen la primera palabra (oído con Canary)."""
        oido = _oido()
        if oido is None:
            self.skipTest("sin Canary para oírla")
        probadas = 0
        for cual in ("rapida", "natural"):
            if _carpeta(cual) is None:
                continue
            motor, _ = self._motor(cual)
            for texto in PRIMERA_PALABRA:
                tasa, audio = motor.decir(texto)
                p, n, _g = d.muestras_de(_a_16k(audio, tasa))
                oido_ = oido.oir((p, n))
                print(f"\n  {motor.NOMBRE}: «{texto}» → «{oido_}»")
                with self.subTest(cual=cual, texto=texto):
                    self.assertEqual(_plano(oido_)[:1], _plano(texto)[:1])
            probadas += 1
        if not probadas:
            self.skipTest("sin voces en este equipo")


if __name__ == "__main__":
    unittest.main()
