# SPDX-License-Identifier: GPL-3.0-or-later
"""prueba_oido.py · el oído sin micrófono ni modelos (dobles falsos). Corre con `python3 -m unittest prueba_oido`.

Lo que vigila: «oido.despierto» al momento; pedido sin el nombre y con `origen: voz`; lo que no empieza por «Markai»
no sale ni se registra; Whisper no se usa si nadie dijo «Markai»; «Markai» a secas espera el pedido; mientras
Markai habla (sin cancelador de eco) solo vale «Markai, para»; «pulsa y habla»; el canal guarda los pedidos si el
núcleo aún no está.
"""
import io
import json
import logging
import os
import pathlib
import socket
import sys
import tempfile
import threading
import time
import unittest

AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
try:
    import oido as O
    np = O.np
    FALTA = None
except ImportError as e:  # sin numpy (p. ej. en el Mac): estas pruebas son para Linux con la carga de Markai
    FALTA = f"falta numpy: {e}"
import canal  # noqa: E402


def load_tests(cargador, pruebas, patron):
    return unittest.TestSuite([_Omitida(FALTA)]) if FALTA else pruebas


class _Omitida(unittest.TestCase):
    def __init__(self, motivo):
        super().__init__("omitir")
        self.motivo = motivo

    def omitir(self):
        self.skipTest(self.motivo)

VOZ, CALLA = 0.2, 0.0  # bloques falsos: con voz o en silencio


def bloque(valor, marca=False):
    x = np.full(O.BLOQUE, valor, np.float32)
    if marca:
        x[0] = 0.99  # el despertador falso «oye Markai» aquí
    return x


class DespertadorFalso:
    def __init__(self):
        self.oidos = 0

    def oir(self, x):
        self.oidos += 1
        return bool(x[0] == np.float32(0.99))

    def reiniciar(self):
        pass


class VadFalso:
    def reiniciar(self):
        pass

    def prob(self, x):
        return 1.0 if abs(float(x[1])) > 0.05 else 0.0


class SttFalso:
    def __init__(self, *textos):
        self.textos, self.llamadas = list(textos), 0

    def __call__(self, audio):
        self.llamadas += 1
        return self.textos.pop(0) if self.textos else ""


def crear(final=("Markai, abre la calculadora.",), parcial=(), **kw):
    eventos = []
    rapido, fiable = SttFalso(*parcial), SttFalso(*final)
    o = O.Oido(lambda **e: eventos.append(e), DespertadorFalso(), VadFalso(), rapido, fiable, en_hilo=False, **kw)
    return o, eventos, rapido, fiable


def decir(o, segundos_voz=1.0, marca=True, silencio=1.5):
    if marca:
        o.bloque(bloque(VOZ, marca=True))
    for _ in range(int(segundos_voz / O.SEG)):
        o.bloque(bloque(VOZ))
    for _ in range(int(silencio / O.SEG)):
        o.bloque(bloque(CALLA))


class PruebaOido(unittest.TestCase):
    def test_despierta_al_momento_y_manda_el_pedido(self):
        o, ev, _, fiable = crear()
        o.bloque(bloque(VOZ, marca=True))
        self.assertEqual(ev, [{"tipo": "oido.despierto"}], "el aviso sale en el mismo bloque de 32 ms")
        decir(o, marca=False)
        self.assertEqual(ev[-1], {"tipo": "pedido", "texto": "abre la calculadora", "origen": "voz"})
        self.assertEqual(fiable.llamadas, 1)

    def test_sin_markai_no_se_pasa_a_texto(self):
        o, ev, rapido, fiable = crear()
        decir(o, segundos_voz=3, marca=False)
        self.assertEqual(ev, [])
        self.assertEqual((rapido.llamadas, fiable.llamadas), (0, 0), "sin «Markai», Whisper ni se despierta")

    def test_lo_que_no_es_para_markai_no_sale_ni_se_registra(self):
        secreto = "mañana cobro la nómina en el banco"
        o, ev, _, _ = crear(final=(secreto,), parcial=(secreto,))
        salida = io.StringIO()
        manejador = logging.StreamHandler(salida)
        logging.getLogger().addHandler(manejador)
        logging.getLogger().setLevel(logging.DEBUG)
        try:
            decir(o, segundos_voz=2)
        finally:
            logging.getLogger().removeHandler(manejador)
        self.assertEqual([e["tipo"] for e in ev], ["oido.despierto", "oido.nada"])
        self.assertNotIn("nómina", json.dumps(ev, ensure_ascii=False))
        self.assertNotIn("nómina", salida.getvalue())

    def test_markai_a_secas_y_luego_el_pedido(self):
        o, ev, _, _ = crear(final=("Markai.", "Abre el correo."))
        decir(o, segundos_voz=0.3)
        self.assertEqual([e["tipo"] for e in ev], ["oido.despierto"], "aún no hay pedido: espera")
        decir(o, segundos_voz=1.0, marca=False)
        self.assertEqual(ev[-1], {"tipo": "pedido", "texto": "Abre el correo", "origen": "voz"})

    def test_markai_a_secas_y_nada_mas(self):
        o, ev, _, _ = crear(final=("Markai.",))
        decir(o, segundos_voz=0.3)
        reloj = [time.monotonic() + 100]
        o.reloj = lambda: reloj[0]
        o.bloque(bloque(CALLA))
        self.assertEqual(ev[-1], {"tipo": "oido.nada"})

    def test_mientras_habla_solo_vale_para(self):
        # Lo que oye mezcla su propia voz con la persona: «…tres documentos sobre Markai para».
        o, ev, _, _ = crear(parcial=("Markai, para.",) * 6)
        o.mensaje({"tipo": "estado", "estado": "hablo"})
        decir(o, segundos_voz=1.5)
        self.assertEqual(ev, [], "de serie, sin cancelador de eco no se escucha mientras habla (ni su propia voz)")
        o, ev, rapido, fiable = crear(parcial=("hay tres documentos sobre", "tres documentos sobre la Markai, para."),
                                      con_vigia=True)
        o.mensaje({"tipo": "estado", "estado": "hablo"})
        decir(o, segundos_voz=1.5, marca=False)
        self.assertEqual(ev, [{"tipo": "pedido", "texto": "para", "origen": "voz"}],
                         "sin despierto (podría ser su propia voz) y sin esperar al detector de «Markai»")
        self.assertEqual(fiable.llamadas, 0, "basta el Whisper ligero")
        self.assertEqual(o.despertador.oidos, 0, "sin cancelador de eco, el detector no se usa mientras habla")
        o, ev, _, _ = crear(parcial=("Markai, abre la calculadora.",) * 6, con_vigia=True)
        o.mensaje({"tipo": "estado", "estado": "hablo"})
        decir(o, segundos_voz=1.5)
        self.assertEqual(ev, [], "otra cosa mientras habla: se ignora")
        o.mensaje({"tipo": "estado", "estado": "reposo"})
        self.assertEqual(len(o.vigia), 0, "al callar, la vigía olvida lo oído")

    def test_pide_parar(self):
        for si in ("Markai, para.", "bla bla Markai para uno de ellos", "marca y calla", "Márkai, basta"):
            self.assertTrue(O.pide_parar(si), si)
        for no in ("para qué quieres eso", "Markai, abre el correo", "la parada del bus", "Marcos para"):
            self.assertFalse(O.pide_parar(no), no)

    def test_con_cancelador_de_eco_se_le_puede_interrumpir(self):
        o, ev, _, _ = crear(hay_eco=True, parcial=("",) * 10)
        o.mensaje({"tipo": "estado", "estado": "hablo"})
        decir(o)
        self.assertEqual(ev[0], {"tipo": "oido.despierto"})
        self.assertEqual(ev[-1]["texto"], "abre la calculadora")

    def test_pulsa_y_habla(self):
        o, ev, _, _ = crear(final=("abre la calculadora",))
        o.mensaje({"tipo": "escuchar"})
        self.assertEqual(ev, [{"tipo": "oido.despierto"}])
        decir(o, marca=False)
        self.assertEqual(ev[-1], {"tipo": "pedido", "texto": "abre la calculadora", "origen": "voz"})

    def test_pulsa_y_calla(self):
        o, ev, _, fiable = crear()
        o.mensaje({"tipo": "escuchar"})
        for _ in range(int(4.5 / O.SEG)):
            o.bloque(bloque(CALLA))
        self.assertEqual(ev[-1], {"tipo": "oido.nada"})
        self.assertEqual(fiable.llamadas, 0, "el silencio no se pasa a Whisper (se inventa frases)")

    def test_parciales_solo_tras_el_nombre(self):
        o, ev, _, _ = crear(parcial=("Markai, abre la", "Markai, abre la calcu"))
        decir(o, segundos_voz=2.5)
        parciales = [e["texto"] for e in ev if e["tipo"] == "oido.parcial"]
        self.assertEqual(parciales, ["abre la", "abre la calcu"])
        o, ev, _, _ = crear(final=("hola qué tal",), parcial=("hola qué tal", "hola qué tal"))
        decir(o, segundos_voz=2.5)
        self.assertFalse([e for e in ev if e["tipo"] == "oido.parcial"], "sin nombre no se enseña nada")


class FinFalso:
    def __init__(self, p):
        self.p, self.llamadas = p, 0

    def completa(self, audio):
        self.llamadas += 1
        return self.p


class PruebaFinDeFrase(unittest.TestCase):
    def _cuanto_espera(self, p):
        o, ev, _, _ = crear()
        o.fin_de_frase = FinFalso(p)
        o.bloque(bloque(VOZ, marca=True))
        for _ in range(30):
            o.bloque(bloque(VOZ))
        n = 0
        while not any(e["tipo"] == "pedido" for e in ev) and n < 200:
            o.bloque(bloque(CALLA))
            n += 1
        return n * O.SEG, o.fin_de_frase.llamadas

    def test_frase_acabada_se_cierra_antes(self):
        espera, llamadas = self._cuanto_espera(0.9)
        self.assertLess(espera, 0.35)
        self.assertEqual(llamadas, 1, "se le pregunta una vez por silencio")

    def test_frase_a_medias_espera_mas(self):
        espera, _ = self._cuanto_espera(0.1)
        self.assertGreaterEqual(espera, O.TURNO_ESPERA - O.SEG)


class PruebaPuerta(unittest.TestCase):
    def test_en_silencio_el_detector_descansa(self):
        o, ev, _, _ = crear()
        for _ in range(200):
            o.bloque(bloque(CALLA))
        self.assertEqual(o.despertador.oidos, 0, "6 s de silencio: el detector ni se entera")
        o.bloque(bloque(VOZ))
        self.assertEqual(o.despertador.oidos, 1 + O.PREVIO_PUERTA, "al sonar algo, oye también lo de justo antes")
        for _ in range(O.COLA_PUERTA + 5):
            o.bloque(bloque(CALLA))
        antes = o.despertador.oidos
        o.bloque(bloque(CALLA))
        self.assertEqual(o.despertador.oidos, antes, "tras 1,5 s de silencio se vuelve a cerrar")


class PruebaNombre(unittest.TestCase):
    def test_formas_del_nombre(self):
        for texto, resto in [("Markai, abre la calculadora.", "abre la calculadora"), ("Marca y qué hora es", "qué hora es"),
                             ("marcai para", "para"), ("Mark ai, pon música", "pon música"), ("Oye Markai, hola", "hola"),
                             ("¿Marca y qué hora es?", "qué hora es"), ("Márkai abre", "abre")]:
            corte = O.buscar_nombre(texto)
            self.assertIsNotNone(corte, texto)
            self.assertEqual(O.limpiar_pedido(texto[corte:]), resto, texto)

    def test_no_es_el_nombre(self):
        for texto in ["Marcas", "Vamos al mercado", "Me gusta esa marca y el precio", "El mar Caribe",
                      "Más que la lluvia", "Marcos abre la puerta", "Mercadona cierra a las nueve"]:
            self.assertIsNone(O.buscar_nombre(texto), texto)


class PruebaCanal(unittest.TestCase):
    def test_guarda_el_pedido_hasta_que_llega_el_nucleo(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = pathlib.Path(d) / "nucleo.sock"
            recibido = []
            c = canal.Canal("oido", recibido.append, ruta=ruta).arrancar()
            self.assertFalse(c.mandar(tipo="oido.parcial", texto="abre"))
            self.assertFalse(c.mandar(tipo="pedido", texto="abre la calculadora", origen="voz"))
            servidor = socket.socket(socket.AF_UNIX)
            servidor.bind(str(ruta))
            servidor.listen()
            servidor.settimeout(10)
            cliente, _ = servidor.accept()
            cliente.settimeout(5)
            lector = cliente.makefile("rb")
            lineas = [json.loads(lector.readline()) for _ in range(2)]
            self.assertEqual(lineas[0], {"tipo": "hola", "soy": "oido"})
            self.assertEqual(lineas[1]["tipo"], "pedido", "el pedido llega; el parcial viejo, no")
            cliente.sendall(b'{"tipo": "estado", "estado": "hablo"}\n')
            limite = time.monotonic() + 5
            while not recibido and time.monotonic() < limite:
                time.sleep(0.01)
            self.assertEqual(recibido, [{"tipo": "estado", "estado": "hablo"}])
            c.cerrar()
            cliente.close()
            servidor.close()


@unittest.skipUnless(os.path.exists("/usr/lib/markai/oido/vad.onnx") and (AQUI / "liboido-whisper.so").exists(),
                     "sin los modelos de la máquina de pruebas")
class PruebaConModelos(unittest.TestCase):
    """Con los modelos de verdad (solo en la máquina de pruebas): el silencio y el ruido no despiertan a nadie."""

    def test_silencio_y_ruido_no_hacen_nada(self):
        eventos = []
        o = O.crear(lambda **e: eventos.append(e))
        rng = np.random.default_rng(1)
        for x in (np.zeros(16000 * 5, np.float32), rng.normal(0, 0.05, 16000 * 5).astype(np.float32),
                  (0.1 * np.sin(np.arange(16000 * 5) / 16000 * 2 * np.pi * 50)).astype(np.float32)):
            O.dar_archivo(o, x)
        self.assertEqual(eventos, [])


if __name__ == "__main__":
    unittest.main()
