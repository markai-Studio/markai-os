# SPDX-License-Identifier: GPL-3.0-or-later
"""Revisión 17/11: lo que encontró la revisión de los arreglos del Asus 17/11.

1. «imprime cuentas banco.txt» imprimía «contraseñas cuentas banco.txt»: el parecido se buscaba DESPUÉS de los frenos.
2. Rellenar y negarse a guardar «con huecos» valía para cualquier archivo (listas, tablas, código), no solo cartas; y
   ponía sus datos tras leer algo de fuera o en la carpeta Público.
3. Groq llama a una acción como herramienta: «apagar» o «abrir» son de varias herramientas; no se adivina cuál.
4. Lo corto oído para el «sí»: «para» no paraba, se repreguntaba sin fin y también con la pregunta caducada.
5. «imprime esto» imprimía lo último escrito y no lo que se ve; y lo escrito valía para siempre.
6. Tras «¿a qué dirección?», cualquier frase con una dirección completaba el correo.
7. «dile a Pedro que mi correo nuevo es juan arroba gmail»: esa dirección pasaba a ser el destinatario.
8. La actualización: --deshacer borraba el núcleo antes de sacar la copia (si fallaba, Markai sin núcleo).

Uso: python3 -m unittest prueba_revision1711     (desde v3/nucleo)
"""
import asyncio
import gzip
import pathlib
import re
import subprocess
import tarfile
import tempfile
import time
import unittest

import dobles  # noqa: F401  (antes que frenos: los datos van a una carpeta temporal)
from dobles import ClientePrueba
import correo as correo_mod
import herramientas
import nucleo as nucleo_mod
import perfil
import prueba_fase1
import puente as puente_mod
from prueba_nucleo import Base
from prueba_persona import limpiar_ficha

PLANTILLA_SH = pathlib.Path(__file__).resolve().parents[2] / "sistema" / "actualizacion" / "plantilla.sh"

CARTA = "Señores\nHotel Morrison\n\nPor medio de la presente renuncio.\n\nAtentamente,\n\n[Tu nombre]"


def tearDownModule():
    limpiar_ficha()
    herramientas.HECHOS.clear()


# ───────────────────────── 1. imprimir lo parecido, antes de los frenos ─────────────────────────
class ParecidoAntesDeLosFrenos(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        herramientas.HECHOS.clear()
        self.docs = self.trabajo / "Documentos"
        self.docs.mkdir()

    async def imprimir(self, archivo):
        with prueba_fase1.Cups([], defecto="Oficina", colas={"Oficina": "usb://x"}) as cups:
            clase, texto = await self.nucleo._accion("archivos", "imprimir", {"archivo": archivo},
                                                     f"imprime {archivo}", None)
        return clase, texto, cups

    def test_nunca_un_parecido_secreto_ni_oculto(self):
        (self.docs / "contraseñas cuentas banco.txt").write_text("clave 1234")
        (self.docs / ".cuentas banco ocultas.txt").write_text("x")
        self.assertIsNone(herramientas.documento_parecido(self.nucleo.trabajo, "cuentas banco.txt"))
        (self.docs / "cuentas del banco 2025.txt").write_text("saldo")
        self.assertEqual(herramientas.documento_parecido(self.nucleo.trabajo, "cuentas banco.txt"),
                         "Documentos/cuentas del banco 2025.txt")

    async def test_el_archivo_de_contrasenas_no_se_imprime(self):
        (self.docs / "contraseñas cuentas banco.txt").write_text("clave 1234")
        clase, texto, cups = await self.imprimir("cuentas banco.txt")
        self.assertNotEqual(clase, "hecho", texto)
        self.assertEqual(cups.impreso, [])

    async def test_un_parecido_que_no_hizo_markai_se_pregunta_con_su_nombre(self):
        (self.docs / "Informe ventas marzo.pdf").write_bytes(b"%PDF-1.4")
        clase, _, cups = await self.imprimir("informe de ventas de marzo")
        self.assertEqual(clase, "pregunta")
        self.assertEqual(cups.impreso, [])
        self.assertEqual(self.nucleo.pendiente.args["archivo"], "Documentos/Informe ventas marzo.pdf")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        self.assertIn("Informe ventas marzo.pdf", p["texto"] + " ".join(p.get("detalle") or []))

    async def test_lo_que_acaba_de_escribir_markai_se_imprime_sin_preguntar(self):
        herramientas.crear(self.nucleo.trabajo, "Documentos/Carta de renuncia.txt", "Hola.\n\nAtentamente,\nAna")
        clase, texto, cups = await self.imprimir("carta de renuncia")
        self.assertEqual(clase, "hecho", texto)
        self.assertEqual(cups.impreso, [("Oficina", "Carta de renuncia.txt")])
        self.assertIn("Carta de renuncia.txt", texto)


# ───────────────────────── 2. rellenar solo cartas ─────────────────────────
class RellenarSoloCartas(unittest.TestCase):
    def setUp(self):
        limpiar_ficha()
        perfil.guardar_dato("nombre", "Juan Carlos Gómez")
        perfil.guardar_dato("cedula", "79123456")
        self.casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-rell-")).resolve()
        (self.casa / "Documentos").mkdir()

    def tearDown(self):
        limpiar_ficha()

    def test_lo_que_no_es_una_carta_se_guarda_tal_cual(self):
        casos = {"Documentos/contactos.csv": "Nombre,Teléfono\nAna,300 123 4567\n",
                 "Documentos/tareas.md": "# TODO ____\n- Cargando......\n",
                 "Documentos/datos.txt": "Ciudad\nBogotá\n",
                 "Documentos/pendientes.txt": "Pendientes\n- Teléfono:\n- comprar pan\n",
                 "Documentos/tabla.md": "| Nombre | Cédula |\n|---|---|\nNombre\nAna\n"}
        for archivo, texto in casos.items():
            with self.subTest(archivo=archivo):
                r = herramientas.crear(self.casa, archivo, texto)
                self.assertTrue(r.ok, r.texto)
                self.assertEqual((self.casa / archivo).read_text(), texto)

    def test_en_una_carta_la_etiqueta_con_su_valor_se_queda(self):
        carta = "Señores\nACME\n\nCiudad\nBogotá\n\nRenuncio.\n\nAtentamente,\nAna Pérez"
        r = herramientas.crear(self.casa, "Documentos/carta.txt", carta)
        self.assertTrue(r.ok, r.texto)
        self.assertIn("Ciudad\nBogotá", (self.casa / "Documentos" / "carta.txt").read_text())

    def test_la_carta_si_se_rellena(self):
        r = herramientas.crear(self.casa, "Documentos/carta.txt", CARTA)
        self.assertTrue(r.ok, r.texto)
        self.assertTrue((self.casa / "Documentos" / "carta.txt").read_text().endswith("Juan Carlos Gómez"))

    def test_tras_leer_de_fuera_no_pone_sus_datos(self):
        token = herramientas.SIN_FICHA.set(True)
        try:
            r = herramientas.crear(self.casa, "Documentos/carta.txt", CARTA)
        finally:
            herramientas.SIN_FICHA.reset(token)
        self.assertFalse(r.ok)
        self.assertFalse((self.casa / "Documentos" / "carta.txt").exists())

    def test_en_la_carpeta_publico_no_pone_sus_datos(self):
        r = herramientas.crear(self.casa, "Público/carta.txt", CARTA.replace("[Tu nombre]", "Cédula:"))
        escrito = (self.casa / "Público" / "carta.txt").read_text() if r.ok else ""
        self.assertNotIn("79123456", escrito + r.texto)
        self.assertNotIn("Juan Carlos", escrito)


class RellenarEnElNucleo(Base):
    async def test_leido_de_fuera_el_nucleo_no_deja_poner_la_ficha(self):
        limpiar_ficha()
        perfil.guardar_dato("nombre", "Juan Carlos Gómez")
        try:
            (self.trabajo / "Documentos").mkdir()
            self.nucleo.leyo_de_fuera = True
            await self.nucleo._hacer("archivos", "crear", {"archivo": "Documentos/carta.txt", "texto": CARTA})
            hecho = self.trabajo / "Documentos" / "carta.txt"
            self.assertFalse(hecho.exists() and "Juan Carlos" in hecho.read_text())
        finally:
            limpiar_ficha()


# ───────────────────────── 3. rescatar solo lo que no es ambiguo ─────────────────────────
class RescateSinAdivinar(unittest.TestCase):
    def definiciones(self):
        def una(nombre, acciones):
            return {"type": "function", "function": {"name": nombre, "parameters": {
                "type": "object", "properties": {"accion": {"type": "string", "enum": acciones}}}}}
        return [una("sistema", ["apagar", "estado"]), una("red", ["apagar", "conectar"]),
                una("secretaria", ["ficha_dato"])]

    def error(self, nombre, generada):
        import json
        return json.dumps({"error": {"code": "tool_use_failed", "failed_generation": json.dumps(generada),
                                     "message": f"attempted to call tool '{nombre}' which was not in request.tools"}})

    def test_una_accion_de_varias_herramientas_no_se_rescata(self):
        llamada, pista = puente_mod.rescatar_llamada(self.error("apagar", {"name": "apagar", "arguments": {}}),
                                                     self.definiciones())
        self.assertIsNone(llamada)
        self.assertIn("apagar", pista)
        self.assertIn("sistema", pista)
        self.assertIn("red", pista)

    def test_la_de_una_sola_si(self):
        llamada, _ = puente_mod.rescatar_llamada(
            self.error("ficha_dato", {"name": "ficha_dato", "arguments": {"que": "nombre"}}), self.definiciones())
        self.assertEqual(llamada["nombre"], "secretaria")


# ───────────────────────── 4. lo corto oído para el «sí» ─────────────────────────
class LoCortoParaElSi(Base):
    async def _hasta_escucha(self, oido, n):
        for _ in range(80):
            if sum(1 for m in oido.recibido if m["tipo"] == "escucha") >= n:
                return
            await asyncio.sleep(0.1)
        self.fail(f"el micro no se abrió {n} veces")

    async def _pregunta_con_micro(self):
        oido = await ClientePrueba(self.ruta, "oido").__aenter__()
        await self.cara.mandar({"tipo": "pedido", "texto": "apaga el equipo", "origen": "voz"})
        await self._hasta_escucha(oido, 1)
        await oido.mandar({"tipo": "oido.despierto"})
        return oido

    def escuchas(self, oido):
        return sum(1 for m in oido.recibido if m["tipo"] == "escucha")

    async def test_para_para(self):
        oido = await self._pregunta_con_micro()
        try:
            parado = []
            self.nucleo.parar = lambda *a, **k: parado.append(True)
            await self.cara.mandar({"tipo": "pedido", "texto": "Basta.", "origen": "voz"})
            for _ in range(30):
                if parado:
                    break
                await asyncio.sleep(0.1)
            self.assertTrue(parado, "«basta» no paró")
            self.assertEqual(self.escuchas(oido), 1, "se repreguntó en vez de parar")
        finally:
            await oido.__aexit__()

    async def test_se_repregunta_una_vez_y_luego_no_va_a_la_ia(self):
        oido = await self._pregunta_con_micro()
        try:
            pedidos_ia = len(self.ia.pedidos)
            await self.cara.mandar({"tipo": "pedido", "texto": "Eh.", "origen": "voz"})
            await self._hasta_escucha(oido, 2)
            await oido.mandar({"tipo": "oido.despierto"})
            self.ia.texto = "¿Cómo dices?"
            await self.cara.mandar({"tipo": "pedido", "texto": "Eh.", "origen": "voz"})
            await asyncio.sleep(1.0)
            # JC 01/12 (2912e): la segunda vez ya no va a la IA (un «sí» mal oído acabó en «te voy a cantar…»): la
            # pregunta sigue a la vista, con el botón
            self.assertEqual(len(self.ia.pedidos), pedidos_ia, "la segunda vez tampoco va a la IA")
            self.assertEqual(self.escuchas(oido), 2, "solo una repregunta")
        finally:
            await oido.__aexit__()

    async def test_caducada_no_se_repregunta(self):
        oido = await self._pregunta_con_micro()
        try:
            self.nucleo.pendiente.caduca = time.monotonic() - 1
            await self.cara.mandar({"tipo": "pedido", "texto": "Eh.", "origen": "voz"})
            await asyncio.sleep(1.0)
            self.assertEqual(self.escuchas(oido), 1)
            self.assertFalse([m for m in self.cara.recibido if m.get("texto") == nucleo_mod.frase("di_si_o_no")])
        finally:
            await oido.__aexit__()


# ───────────────────────── 5. «imprime esto» ─────────────────────────
class ImprimeEsto(Base):
    async def test_esto_es_lo_que_se_ve(self):
        self.nucleo.ultimo_archivo = "Documentos/Carta.txt"
        self.nucleo.ultimo_visto = "Documentos/Factura.pdf"
        for frase in ("imprime esto", "imprime eso"):
            with self.subTest(frase=frase):
                self.assertEqual(self.nucleo._de_contexto(frase),
                                 ("hacer", "archivos", "imprimir", {"archivo": "Documentos/Factura.pdf"}))
        self.assertEqual(self.nucleo._de_contexto("imprime el documento"),
                         ("hacer", "archivos", "imprimir", {"archivo": "Documentos/Carta.txt"}))

    async def test_lo_escrito_caduca_a_la_media_hora(self):
        herramientas.HECHOS.clear()
        self.nucleo.ultimo_archivo = "Documentos/Carta.txt"
        self.nucleo._ultimo_archivo_t -= 31 * 60
        self.assertIsNone(self.nucleo._de_contexto("imprime el documento"))


# ───────────────────────── 6 y 7. la dirección del correo ─────────────────────────
class DireccionDelCorreo(unittest.TestCase):
    def test_la_dicha_como_contenido_no_es_el_destino(self):
        for frase in ("mándale a Pedro que mi correo nuevo es juan arroba gmail",
                      "escríbele a Ana que mi correo es juan@gmail.com"):
            with self.subTest(frase=frase):
                self.assertEqual(correo_mod.destinatario_dictado(frase), "")
        for frase, d in (("envía un correo a ramonkar123, ramonkar con K, arroba icloud diciendo hola",
                          "ramonkar123@icloud.com"),
                         ("Escríbele a ana@ejemplo.example que sí, a las 9", "ana@ejemplo.example"),
                         ("manda un correo para ana arroba gmail punto com", "ana@gmail.com")):
            with self.subTest(frase=frase):
                self.assertEqual(correo_mod.destinatario_dictado(frase), d)


class TrasPedirLaDireccion(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.ia.texto = "Vale."

    def esperando(self):
        self.nucleo.correo_sin_destino = {"accion": "redactar", "args": {"asunto": "Hola", "texto": "Hola"},
                                          "caduca": time.monotonic() + 300}

    async def atender(self, texto):
        calls = []
        original = self.nucleo._accion

        async def espia(h, a, args, *resto, **k):
            calls.append((h, a, dict(args)))
            return "hecho", "ok"
        self.nucleo._accion = espia
        try:
            # lupa 17/11: por el camino de verdad (pedido() y la cola), no directo a _atender_pedido
            await self.nucleo.pedido(texto)
            await asyncio.sleep(0.1)
            for _ in range(60):
                if self.nucleo.cola.empty() and not (self.nucleo.actual and not self.nucleo.actual.done()):
                    break
                await asyncio.sleep(0.05)
            await asyncio.sleep(0.1)
        finally:
            self.nucleo._accion = original
        return calls

    async def test_otra_frase_con_direccion_no_completa_el_correo(self):
        self.esperando()
        calls = await self.atender("busca los correos de ana@x.example")
        self.assertNotIn(("comunicar", "redactar"), [c[:2] for c in calls])

    async def test_un_no_cancela(self):
        self.esperando()
        calls = await self.atender("no, mejor busca los correos de ana@x.example")
        self.assertNotIn(("comunicar", "redactar"), [c[:2] for c in calls])
        self.assertIsNone(self.nucleo.correo_sin_destino)
        self.esperando()
        await self.atender("cancela")
        self.assertIn(nucleo_mod.frase("no_lo_hago"), [m.get("texto") for m in self.cara.recibido])

    async def test_la_direccion_sola_o_con_verbo_si(self):
        for texto, d in (("ana@x.example", "ana@x.example"), ("ramonkar123, ramonkar con K, arroba icloud", "ramonkar123@icloud.com"),
                         ("envíalo a pedro arroba gmail punto com", "pedro@gmail.com"),
                         ("mándalo a ana@x.example", "ana@x.example"),
                         ("es ana arroba gmail punto com", "ana@gmail.com")):
            with self.subTest(texto=texto):
                self.esperando()
                calls = await self.atender(texto)
                self.assertEqual(calls[:1], [("comunicar", "redactar", {"asunto": "Hola", "texto": "Hola", "para": d})])


# ───────────────────────── 8. la actualización: --deshacer sin quedarse sin núcleo ─────────────────────────
class DeshacerLaActualizacion(unittest.TestCase):
    def funcion(self):
        texto = PLANTILLA_SH.read_text()
        m = re.search(r"^volver_a_la_copia\(\) \{\n.*?^\}\n", texto, re.S | re.M)
        self.assertIsNotNone(m, "falta volver_a_la_copia en plantilla.sh")
        return m.group(0)

    def correr(self, copia_buena):
        raiz = pathlib.Path(tempfile.mkdtemp(prefix="markai-act-"))
        v3 = raiz / "lib" / "v3"
        (v3 / "nucleo").mkdir(parents=True)
        (v3 / "nucleo" / "nuevo.py").write_text("nuevo")
        copia = raiz / "copia.tar.gz"
        if copia_buena:
            fuente = raiz / "fuente" / "v3" / "nucleo"
            fuente.mkdir(parents=True)
            (fuente / "viejo.py").write_text("viejo")
            with tarfile.open(copia, "w:gz") as tar:
                tar.add(raiz / "fuente" / "v3", arcname="v3")
        else:
            copia.write_bytes(gzip.compress(b"esto no es un tar"))
        guion = f'set -euo pipefail\nV3={v3}\nCOPIA={copia}\n{self.funcion()}volver_a_la_copia\n'
        r = subprocess.run(["bash", "-c", guion], capture_output=True, text=True)
        return r, v3

    def test_copia_rota_deja_el_nucleo(self):
        r, v3 = self.correr(False)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual((v3 / "nucleo" / "nuevo.py").read_text(), "nuevo")

    def test_copia_buena_vuelve(self):
        r, v3 = self.correr(True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((v3 / "nucleo" / "viejo.py").read_text(), "viejo")
        self.assertFalse((v3 / "nucleo" / "nuevo.py").exists())
        self.assertEqual([p.name for p in v3.parent.iterdir()], ["v3"], "no quedan restos")

    def test_deshacer_dice_que_lo_instalado_sigue(self):
        texto = PLANTILLA_SH.read_text()
        bloque = texto.split("--deshacer ]]; then", 1)[1].split("\nfi\n", 1)[0]
        self.assertIn("volver_a_la_copia", bloque)
        self.assertNotIn("rm -rf", bloque)
        self.assertRegex(bloque, r"siguen puestos")


if __name__ == "__main__":
    unittest.main()
