# SPDX-License-Identifier: GPL-3.0-or-later
"""Varios trabajos a la vez, dictado, organizar carpetas y documentos de verdad (JC 14/11: «que tenga la capacidad de
hacer un dictado, de organizar, de imprimir, de hacer varios trabajos a la vez»). Con IA, brazo e impresora falsos.

Uso: python3 -m unittest prueba_trabajos     (desde v3/nucleo)
"""
import asyncio
import contextvars
import datetime
import os
import pathlib
import subprocess
import tempfile
import time
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: datos en una carpeta temporal)
from dobles import ServidorIA
import dictado
import frases
import frenos
import herramientas
import nucleo as nucleo_mod
import rapido
from prueba_nucleo import Base, herramienta, local

HOY = datetime.date.today().isoformat()
_RUN_DE_VERDAD = subprocess.run


def es_trabajo(estado=None):
    return lambda m: m["tipo"] == "trabajo" and (estado is None or m["estado"] == estado)


def falso_convertir(origen, formato, carpeta):
    """Como LibreOffice sin ventana, sin LibreOffice: deja un archivo con el formato pedido."""
    salida = pathlib.Path(carpeta) / f"{pathlib.Path(origen).stem}.{formato}"
    salida.write_bytes(b"%PDF-falso" if formato == "pdf" else b"PK-falso " + pathlib.Path(origen).read_bytes()[:200])
    return salida


class Impresora:
    """lp y lpstat falsos: nada llega a una impresora de verdad (el Mac de pruebas tiene CUPS)."""

    def __init__(self):
        self.impreso = []

    def run(self, orden, **_):
        if orden[0] == "lpstat":
            return subprocess.CompletedProcess(orden, 0, "system default destination: Oficina\n", "")
        if orden[0] == "lp":
            self.impreso.append(pathlib.Path(orden[-1]).name)
            return subprocess.CompletedProcess(orden, 0, "request id is Oficina-1\n", "")
        return _RUN_DE_VERDAD(orden, **_)   # lo demás (mirar la red…) como siempre

    def parches(self):
        return [mock.patch("subprocess.run", self.run),
                mock.patch.object(herramientas.shutil, "which", lambda n: f"/usr/bin/{n}")]


# ───────────────────────── varios trabajos a la vez ─────────────────────────
class Fondo(Base):
    def proveedores(self):
        # cada respuesta de la IA tarda ~2 s en salir entera: da tiempo a pedir otras cosas mientras
        self.ia = ServidorIA(texto=" ".join(f"palabra{i}" for i in range(40)) + ".", pausa=0.05).arrancar()
        return [local(self.ia)]

    async def empezar_largo(self, pedido="mira mis archivos y hazme un resumen"):
        self.ia.guion = [herramienta("archivos", {"accion": "listar", "carpeta": "."})]
        await self.cara.pedir(pedido)
        # ya usó una herramienta: es un trabajo largo
        await self.cara.esperar(lambda m: m["tipo"] == "paso" and "archivos" in m["texto"], 5)
        await asyncio.sleep(0.1)
        self.assertTrue(self.nucleo.turno_actual and self.nucleo.turno_actual.largo)

    async def test_lo_rapido_no_espera(self):
        await self.empezar_largo()
        inicio = time.monotonic()
        await self.cara.mandar({"tipo": "pedido", "texto": "sube el volumen", "origen": "texto"})
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho"
                                    and "olumen" in m["texto"], 2)
        print(f"\n  «sube el volumen» con un trabajo largo en marcha: {(m['_t'] - inicio) * 1000:.0f} ms")
        self.assertLess(m["_t"] - inicio, 0.5)
        self.assertFalse(self.cara.tarjetas("respuesta"), "lo largo aún no había terminado")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta", 10)

    async def test_lo_largo_pasa_a_fondo_y_avisa(self):
        await self.empezar_largo()
        await self.cara.mandar({"tipo": "pedido", "texto": "cuéntame un chiste", "origen": "texto"})
        tr = await self.cara.esperar(es_trabajo("en_marcha"), 2)
        self.assertEqual(tr["titulo"], "mira mis archivos y hazme un resumen")
        self.assertIsInstance(tr["pasos"], list)
        self.assertEqual(set(tr) - {"_t"}, {"tipo", "id", "titulo", "estado", "pasos"})
        # «¿qué estás haciendo?» sobre lo de fondo, al momento
        await self.cara.mandar({"tipo": "pedido", "texto": "¿qué estás haciendo?", "origen": "texto"})
        q = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and "De fondo" in m.get("texto", ""), 2)
        self.assertIn("mira mis archivos", q["texto"])
        hecho = await self.cara.esperar(es_trabajo("hecho"), 10)
        self.assertEqual(hecho["id"], tr["id"])
        await self.cara.esperar(lambda m: len(self.cara.tarjetas("respuesta")) >= 3, 10)  # el «qué haces» + los dos
        self.assertEqual(self.nucleo.trabajos, {})
        self.sin_crudos()

    async def test_para_eso_para_solo_lo_de_fondo(self):
        await self.empezar_largo()
        await self.cara.mandar({"tipo": "toque", "accion": "fondo"})   # «Sigue tú, de fondo»
        tr = await self.cara.esperar(es_trabajo("en_marcha"), 2)
        await self.cara.mandar({"tipo": "pedido", "texto": "para eso", "origen": "texto"})
        fin = await self.cara.esperar(es_trabajo("fallo"), 3)
        self.assertEqual(fin["id"], tr["id"])
        self.assertIn(frases.frase("trabajo_parado"), fin["pasos"])
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and "paro" in m["texto"].lower(), 2)
        await asyncio.sleep(2.5)
        self.assertFalse(self.cara.tarjetas("respuesta"), "lo parado no siguió")
        self.assertEqual(self.brazo.llamadas, [], "«para eso» no pausó la música")

    async def test_para_lo_corta_todo(self):
        await self.empezar_largo()
        await self.cara.mandar({"tipo": "toque", "accion": "fondo"})
        await self.cara.esperar(es_trabajo("en_marcha"), 2)
        await self.cara.mandar({"tipo": "pedido", "texto": "para", "origen": "texto"})
        await self.cara.esperar(es_trabajo("fallo"), 2)
        self.assertEqual(self.nucleo.trabajos, {})

    async def test_el_progreso_del_brazo_va_a_su_trabajo(self):
        await self.empezar_largo()
        self.assertTrue(self.nucleo._a_fondo())
        await self.cara.esperar(es_trabajo("en_marcha"), 2)
        self.nucleo.al_paso_brazo("Instalando… 30 %", 0.3)
        self.nucleo.al_paso_brazo("Instalando… 40 %", 0.4)
        m = await self.cara.esperar(lambda m: m["tipo"] == "trabajo" and "Instalando… 40 %" in m["pasos"])
        self.assertNotIn("Instalando… 30 %", m["pasos"])
        self.assertFalse([x for x in self.cara.recibido if x["tipo"] == "paso" and "Instalando" in x["texto"]])

    async def test_el_deshacer_de_fondo_no_lo_borra_una_orden_rapida(self):
        (self.trabajo / "a.txt").write_text("hola")
        self.ia.guion = [herramienta("archivos", {"accion": "mover", "origen": "a.txt", "destino": "b.txt"})]
        await self.cara.pedir("cámbiale el nombre a a.txt por b.txt y cuéntame algo")
        await self.cara.esperar(lambda m: (self.trabajo / "b.txt").exists(), 5)
        await self.cara.mandar({"tipo": "pedido", "texto": "sube el volumen", "origen": "texto"})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and "olumen" in m["texto"], 2)
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta", 10)
        await self.cara.mandar({"tipo": "pedido", "texto": "deshaz eso", "origen": "texto"})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("deshecho"), 5)
        self.assertTrue((self.trabajo / "a.txt").exists())
        self.assertFalse((self.trabajo / "b.txt").exists())

    async def test_barge_in_no_corta_lo_largo(self):
        oido = await dobles.ClientePrueba(self.ruta, "oido").__aenter__()
        try:
            await self.empezar_largo()
            await oido.mandar({"tipo": "oido.despierto"})
            await self.cara.esperar(es_trabajo("en_marcha"), 2)
            await self.cara.esperar(es_trabajo("hecho"), 10)
            self.assertTrue(self.cara.tarjetas("respuesta"), "el trabajo terminó y avisó")
        finally:
            await oido.__aexit__()

    async def test_como_mucho_dos_de_fondo(self):
        bucle = asyncio.get_running_loop()
        for i in range(nucleo_mod.MAX_FONDO):
            falso = bucle.create_future()   # nunca termina: cuenta como corriendo
            self.nucleo.trabajos[f"j{i}"] = nucleo_mod.Trabajo(f"j{i}", "x", falso, nucleo_mod.Turno("x"))
        await self.empezar_largo()
        self.assertFalse(self.nucleo._a_fondo())
        await self.cara.mandar({"tipo": "pedido", "texto": "cuéntame un chiste", "origen": "texto"})
        await self.cara.esperar(lambda m: m["tipo"] == "paso" and m["texto"] == frases.frase("trabajos_llenos"), 2)
        for tr in self.nucleo.trabajos.values():
            tr.tarea.cancel()
        self.nucleo.trabajos.clear()


class PreguntasDeVariosTrabajos(Base):
    """Nunca dos preguntas a la vez: un «sí» siempre es para la que se ve."""

    def en_fondo(self, tr, funcion):
        turno = nucleo_mod.Turno("trabajo de fondo")
        turno.trabajo = tr

        def correr():
            nucleo_mod._TURNO.set(turno)
            return funcion()
        return contextvars.copy_context().run(correr)

    def trabajo_de_fondo(self):
        futuro = asyncio.get_running_loop().create_future()
        futuro.set_result(None)   # ya terminó: espera su «sí»
        tr = nucleo_mod.Trabajo("j9", "ordena descargas", futuro, nucleo_mod.Turno("ordena descargas"))
        self.nucleo.trabajos[tr.id] = tr
        return tr

    async def test_la_de_fondo_espera_a_la_que_se_ve(self):
        self.nucleo._preguntar("sistema", "apagar", {}, frenos.CON_VOZ, "", "apagar_equipo", "apaga el equipo")
        primera = self.nucleo.pendiente
        tr = self.trabajo_de_fondo()
        self.en_fondo(tr, lambda: self.nucleo._preguntar("paquetes", "instalar", {"nombre": "vlc"}, frenos.CON_VOZ, "",
                                                         "instalar_app", "instala vlc"))
        self.assertIs(self.nucleo.pendiente, primera, "la nueva no le quita el sitio a la que se ve")
        self.assertEqual(len(self.nucleo.en_espera), 1)
        # «no» a la que se ve: entonces sale la del trabajo de fondo
        await self.nucleo.toque("no", primera.id, boton=False)
        self.assertIsNot(self.nucleo.pendiente, primera)
        self.assertIs(self.nucleo.pendiente.trabajo, tr)
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta"
                                and m["id"] == self.nucleo.pendiente.id)
        # y su «no» cierra el trabajo sin hacerlo
        await self.nucleo.toque("no", self.nucleo.pendiente.id, boton=False)
        m = await self.cara.esperar(es_trabajo("fallo"))
        self.assertIn(frases.frase("trabajo_no"), m["pasos"])
        self.assertEqual(self.brazo.llamadas, [])

    async def test_si_nadie_contesta_la_que_espera_no_se_atasca(self):
        self.nucleo._preguntar("sistema", "apagar", {}, frenos.CON_VOZ, "", "apagar_equipo", "apaga el equipo")
        primera = self.nucleo.pendiente
        primera.caduca = time.monotonic() + 0.3
        tr = self.trabajo_de_fondo()
        self.en_fondo(tr, lambda: self.nucleo._preguntar("paquetes", "instalar", {"nombre": "vlc"}, frenos.CON_VOZ, "",
                                                         "instalar_app", "instala vlc"))
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == primera.id
                                and m["texto"] == frases.frase("caducado"), 3)
        self.assertIs(self.nucleo.pendiente.trabajo, tr, "salió la que esperaba")

    async def test_lo_que_acaba_de_pedir_pasa_delante(self):
        tr = self.trabajo_de_fondo()
        self.en_fondo(tr, lambda: self.nucleo._preguntar("paquetes", "instalar", {"nombre": "vlc"}, frenos.CON_VOZ, "",
                                                         "instalar_app", "instala vlc"))
        de_fondo = self.nucleo.pendiente
        self.assertIs(de_fondo.trabajo, tr)
        # la persona pide otra cosa que pregunta: la suya se ve; la de fondo vuelve después
        self.nucleo._preguntar("sistema", "apagar", {}, frenos.CON_VOZ, "", "apagar_equipo", "apaga el equipo")
        suya = self.nucleo.pendiente
        self.assertIsNot(suya, de_fondo)
        self.assertEqual(self.nucleo.en_espera, [de_fondo])
        await self.nucleo.toque("si", suya.id, boton=False)
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta" and m["id"] == de_fondo.id
                                and self.nucleo.pendiente is de_fondo)
        await self.cara.esperar(lambda m: [v for v, _, _ in self.brazo.llamadas] == ["sistema.apagar"])
        self.assertNotIn("paquetes.instalar", [v for v, _, _ in self.brazo.llamadas], "el «sí» fue solo para la suya")

    async def test_un_pedido_nuevo_no_borra_la_pregunta_de_fondo(self):
        tr = self.trabajo_de_fondo()
        self.en_fondo(tr, lambda: self.nucleo._preguntar("paquetes", "instalar", {"nombre": "vlc"}, frenos.CON_VOZ, "",
                                                         "instalar_app", "instala vlc"))
        p = self.nucleo.pendiente
        await self.cara.pedir("¿qué hora es?")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"].startswith("Son las"))
        self.assertIs(self.nucleo.pendiente, p)
        # su «sí» sigue de fondo, con su mismo trabajo
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p.id})
        m = await self.cara.esperar(es_trabajo("hecho"), 5)
        self.assertEqual(m["id"], tr.id)
        self.assertEqual(len(self.brazo.hechas("paquetes.instalar")), 1)


# ───────────────────────── dictado ─────────────────────────
class DictadoTexto(unittest.TestCase):
    def test_empieza(self):
        self.assertEqual(dictado.empieza("Voy a dictar una carta"), (f"Carta {HOY}.txt", "carta"))
        self.assertEqual(dictado.empieza("dictado")[0], f"Dictado {HOY}.txt")
        self.assertEqual(dictado.empieza("toma nota de lo que te digo")[0], f"Dictado {HOY}.txt")
        self.assertEqual(dictado.empieza("quiero dictar un documento que se llame Visita a Ana")[0], "Visita a Ana.txt")
        for no in ("hola", "dictar es difícil", "toma nota de que mañana tengo médico", "qué es un dictado"):
            self.assertIsNone(dictado.empieza(no), no)

    def test_ordenes(self):
        for fin in ("fin del dictado", "termina", "listo", "ya terminé", "termina el dictado", "Fin."):
            self.assertTrue(dictado.es_fin(fin), fin)
        self.assertFalse(dictado.es_fin("termina la carta con un saludo"))
        self.assertTrue(dictado.es_borrar("borra lo último"))
        trozos = [dictado.limpiar("querida Ana coma"), dictado.limpiar("te escribo para contarte algo"),
                  dictado.orden_sola("punto y aparte"), dictado.limpiar("el lunes llego dos puntos a las tres"),
                  dictado.limpiar("un abrazo")]
        self.assertEqual(dictado.juntar(trozos),
                         "Querida Ana, te escribo para contarte algo.\n\nEl lunes llego: a las tres un abrazo\n")
        # «coma» en medio es una palabra, no una orden
        self.assertEqual(dictado.limpiar("que el niño coma bien"), "que el niño coma bien")
        self.assertEqual(dictado.tras("imprímelo"), "imprimir")
        self.assertEqual(dictado.tras("ábrelo"), "abrir")
        self.assertEqual(dictado.tras("así está bien"), "guardar")
        self.assertIsNone(dictado.tras("pon música"))


class Dictado(Base):
    async def dictar(self, *frases_dichas):
        for f in frases_dichas:
            n = len(self.cara.recibido)
            await self.cara.mandar({"tipo": "pedido", "texto": f, "origen": "texto"})
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta", desde=n)

    async def test_de_punta_a_punta_sin_ia(self):
        await self.cara.pedir("Voy a dictar una carta")
        modo = await self.cara.esperar(lambda m: m["tipo"] == "modo_dictado")
        self.assertEqual(modo, {**modo, "activo": True, "archivo": f"Documentos/Carta {HOY}.txt"})
        await self.dictar("Querida Ana coma", "te escribo para contarte algo", "punto y aparte",
                          "sube el volumen", "borra lo último", "el lunes llego", "un abrazo")
        archivo = self.trabajo / "Documentos" / f"Carta {HOY}.txt"
        self.assertEqual(archivo.read_text(), "Querida Ana, te escribo para contarte algo.\n\nEl lunes llego un abrazo\n")
        self.assertEqual(self.brazo.llamadas, [], "dictando, «sube el volumen» se escribe, no se hace")
        await self.cara.mandar({"tipo": "pedido", "texto": "fin del dictado", "origen": "texto"})
        fin = await self.cara.esperar(lambda m: m["tipo"] == "modo_dictado" and not m["activo"])
        self.assertEqual(fin["archivo"], f"Documentos/Carta {HOY}.txt")
        pregunta = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m.get("botones") == ["abrir", "imprimir",
                                                                                                     "guardar"])
        self.assertIn("¿Lo abro, lo imprimo o lo guardo así?", pregunta["texto"])
        self.assertEqual(self.ia.pedidos, [], "el dictado no pasa por la IA")
        # «imprímelo» → a la impresora (falsa)
        impresora = Impresora()
        with impresora.parches()[0], impresora.parches()[1]:
            await self.cara.mandar({"tipo": "pedido", "texto": "imprímelo", "origen": "texto"})
            m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] in ("hecho", "aviso")
                                        and "impresora" in m["texto"], 5)
        self.assertEqual(m["clase"], "hecho", m)
        self.assertEqual(impresora.impreso, [f"Carta {HOY}.txt"])

    async def test_no_pisa_y_se_deshace(self):
        (self.trabajo / "Documentos").mkdir()
        (self.trabajo / "Documentos" / f"Dictado {HOY}.txt").write_text("lo de antes")
        await self.cara.pedir("dictado")
        modo = await self.cara.esperar(lambda m: m["tipo"] == "modo_dictado")
        self.assertEqual(modo["archivo"], f"Documentos/Dictado {HOY} (2).txt")
        await self.dictar("una idea suelta", "listo")
        self.assertEqual((self.trabajo / "Documentos" / f"Dictado {HOY}.txt").read_text(), "lo de antes")
        await self.cara.mandar({"tipo": "pedido", "texto": "guárdalo así", "origen": "texto"})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"].startswith("Guardado"))
        await self.cara.mandar({"tipo": "pedido", "texto": "deshaz eso", "origen": "texto"})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("deshecho"))
        self.assertFalse((self.trabajo / "Documentos" / f"Dictado {HOY} (2).txt").exists(), "fue a la papelera")
        self.assertTrue(any((self.trabajo / ".local/share/Trash/files").iterdir()))

    async def test_caduca_sin_voz(self):
        with mock.patch.object(dictado, "CADUCA", 0.3):
            await self.cara.pedir("toma nota de lo que te digo")
            await self.cara.esperar(lambda m: m["tipo"] == "modo_dictado" and m["activo"])
            await self.dictar("primera idea")
            await self.cara.esperar(lambda m: m["tipo"] == "modo_dictado" and not m["activo"], 3)
        self.assertIsNone(self.nucleo.dictado)
        # lo siguiente ya es un pedido normal
        await self.cara.pedir("¿qué hora es?")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"].startswith("Son las"))

    async def test_una_contrasena_no_se_escribe(self):
        await self.cara.pedir("dictado")
        await self.cara.esperar(lambda m: m["tipo"] == "modo_dictado")
        await self.dictar("mi clave es perro1234", "fin")
        self.assertFalse(list((self.trabajo / "Documentos").glob("*.txt")) and any(
            "perro1234" in f.read_text() for f in (self.trabajo / "Documentos").glob("*.txt")))

    async def test_dictando_nada_habla(self):
        voz = await dobles.ClientePrueba(self.ruta, "voz").__aenter__()
        try:
            await self.cara.pedir("dictado")
            await self.cara.esperar(lambda m: m["tipo"] == "modo_dictado")
            await voz.esperar(lambda m: m["tipo"] == "decir")   # el «te escucho…» sí, antes de entrar
            voz.recibido.clear()
            await self.dictar("hola")
            self.nucleo.tarjeta("t99", "respuesta", "Terminé lo de fondo.")   # otro trabajo que avisa
            await asyncio.sleep(0.1)
            self.assertFalse([m for m in voz.recibido if m["tipo"] == "decir"])
        finally:
            await voz.__aexit__()

    async def test_para_lo_cierra(self):
        await self.cara.pedir("dictado")
        await self.cara.esperar(lambda m: m["tipo"] == "modo_dictado" and m["activo"])
        await self.cara.mandar({"tipo": "toque", "accion": "parar"})
        await self.cara.esperar(lambda m: m["tipo"] == "modo_dictado" and not m["activo"])


class DictadoBloqueada(Base):
    bloqueada = True

    async def test_con_la_pantalla_bloqueada_no(self):
        await self.cara.pedir("voy a dictar una carta")
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("bloqueada"))
        self.assertIsNone(self.nucleo.dictado)
        self.assertFalse([m for m in self.cara.recibido if m["tipo"] == "modo_dictado"])


# ───────────────────────── organizar ─────────────────────────
def descargas(trabajo):
    d = trabajo / "Descargas"
    d.mkdir()
    for n in ("foto.jpg", "FOTO2.PNG", "factura.pdf", "cancion.mp3", "peli.mkv", "copia.tar.gz", "vlc.deb",
              "rara.xyz", ".oculto.pdf", "bajando.pdf.part"):
        (d / n).write_text(n)
    (d / "carpeta vieja").mkdir()
    (d / "Imágenes").mkdir()
    (d / "Imágenes" / "foto.jpg").write_text("la otra foto")   # mismo nombre: no se pisa
    return d


class OrganizarModulo(unittest.TestCase):
    def setUp(self):
        self.trabajo = pathlib.Path(tempfile.mkdtemp(prefix="markai-org-")).resolve()
        self.d = descargas(self.trabajo)
        herramientas.empezar_pedido()

    def test_plan(self):
        plan, fallo = herramientas.plan_organizar(self.trabajo, "Descargas")
        self.assertIsNone(fallo)
        self.assertEqual(plan, {"Imágenes": ["FOTO2.PNG", "foto.jpg"], "Documentos": ["factura.pdf"],
                                "Música": ["cancion.mp3"], "Vídeos": ["peli.mkv"], "Comprimidos": ["copia.tar.gz"],
                                "Instaladores": ["vlc.deb"]})
        self.assertEqual(herramientas.resumen_plan(plan)[0], "2 a Imágenes")

    def test_mueve_sin_pisar_y_se_deshace(self):
        r = herramientas.organizar(self.trabajo, "Descargas")
        self.assertTrue(r.ok)
        self.assertEqual(r.datos["movidos"], 7)
        self.assertEqual((self.d / "Imágenes" / "foto.jpg").read_text(), "la otra foto")
        self.assertEqual((self.d / "Imágenes" / "foto (2).jpg").read_text(), "foto.jpg")
        for queda in ("rara.xyz", ".oculto.pdf", "bajando.pdf.part"):
            self.assertTrue((self.d / queda).exists(), queda)
        self.assertTrue((self.d / "carpeta vieja").is_dir())
        herramientas.cerrar_pedido("organiza", "t1")
        texto, pasos = herramientas.tomar_deshacer("t1")
        for paso in reversed(pasos):
            self.assertTrue(herramientas.deshacer_archivo(self.trabajo, paso))
        self.assertEqual(sorted(p.name for p in self.d.iterdir()),
                         sorted([".oculto.pdf", "FOTO2.PNG", "bajando.pdf.part", "cancion.mp3", "carpeta vieja",
                                 "copia.tar.gz", "factura.pdf", "foto.jpg", "peli.mkv", "rara.xyz", "vlc.deb",
                                 "Imágenes"]), "todo vuelve y las carpetas nuevas vacías se quitan")
        self.assertEqual((self.d / "Imágenes" / "foto.jpg").read_text(), "la otra foto")

    def test_frenos(self):
        decidir = lambda carpeta, fuera=False, pedido="organiza mis descargas": frenos.decidir(
            "organizar", {"carpeta": carpeta}, pedido, self.trabajo, fuera, False, True)[0]
        self.assertEqual(decidir("Descargas"), frenos.CON_VOZ)
        for mala in (".", "", "/etc", "../", ".config", "papelera", "Descargas/../.ssh"):
            self.assertEqual(decidir(mala), frenos.BLOQUEADO, mala)
        self.assertEqual(decidir("Descargas", True, "lee mi correo"), frenos.BLOQUEADO)
        self.assertEqual(decidir("Descargas", True, "ordena mis descargas"), frenos.CON_VOZ)

    def test_frases(self):
        for dicho, carpeta in (("organiza mis descargas", "Descargas"), ("Ordena la carpeta de descargas por tipo",
                                                                          "Descargas"),
                               ("organízame el escritorio", "Escritorio"), ("acomoda mis documentos", "Documentos")):
            self.assertEqual(rapido.buscar(dicho), ("hacer", "archivos", "organizar", {"carpeta": carpeta}), dicho)
        self.assertEqual(herramientas.accion_de("archivos", "ordenar"), "organizar")


class Organizar(Base):
    async def test_una_confirmacion_con_el_plan_y_deshacer(self):
        d = descargas(self.trabajo)
        await self.cara.pedir("Organiza mis descargas")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        self.assertIn("7 archivos", p["texto"])
        self.assertIn("2 a Imágenes", p["detalle"])
        self.assertTrue((d / "foto.jpg").exists(), "nada antes del sí")
        await self.cara.mandar({"tipo": "pedido", "texto": "sí", "origen": "voz"})
        hecho = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho" and m["id"] == p["id"])
        self.assertEqual(hecho.get("botones"), ["deshacer"])
        self.assertTrue((d / "Documentos" / "factura.pdf").exists())
        await self.cara.mandar({"tipo": "toque", "accion": "deshacer", "id": hecho["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("deshecho"))
        self.assertTrue((d / "factura.pdf").exists())
        self.assertFalse((d / "Documentos").exists())
        self.assertEqual(self.ia.pedidos, [], "sin IA")

    async def test_ya_ordenada_no_pregunta(self):
        (self.trabajo / "Escritorio").mkdir()
        await self.cara.pedir("ordena el escritorio")
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] != "progreso")
        self.assertEqual(m["clase"], "hecho")
        self.assertIn("ya está ordenada", m["texto"])
        self.assertIsNone(self.nucleo.pendiente)


# ───────────────────────── documentos de verdad ─────────────────────────
class DocumentosModulo(unittest.TestCase):
    def setUp(self):
        self.trabajo = pathlib.Path(tempfile.mkdtemp(prefix="markai-doc-")).resolve()
        herramientas.empezar_pedido()

    def test_odt_con_libreoffice(self):
        # JC 23/11: el .odt sale de las plantillas (plantillas.py), sin LibreOffice; el .pdf sí pasa por él
        with mock.patch.object(herramientas, "_convertir", falso_convertir):
            r = herramientas.crear(self.trabajo, "Documentos/Carta.odt", "# Carta\nHola Ana.\n- uno\n- dos")
            p = herramientas.crear(self.trabajo, "Documentos/Carta.pdf", "# Carta\nHola Ana.\n- uno\n- dos")
        self.assertTrue(r.ok)
        self.assertEqual(r.datos["archivo"], "Documentos/Carta.odt")
        self.assertTrue((self.trabajo / "Documentos" / "Carta.odt").read_bytes().startswith(b"PK\x03\x04"))
        self.assertTrue(p.ok)
        self.assertTrue((self.trabajo / "Documentos" / "Carta.pdf").read_bytes().startswith(b"%PDF-falso"))
        html = herramientas._html("# Carta\nHola <Ana>.\n- uno\n- dos")
        self.assertIn("<h1>Carta</h1>", html)
        self.assertIn("&lt;Ana&gt;", html)
        self.assertIn("<ul><li>uno</li>", html.replace("\n", ""))

    def test_sin_libreoffice_queda_en_texto(self):
        with mock.patch.object(herramientas, "_oficina", lambda: None):
            d = herramientas.crear(self.trabajo, "Documentos/Nota.docx", "Hola Ana.")   # JC 23/11: no le hace falta
            r = herramientas.crear(self.trabajo, "Documentos/Carta.pdf", "Hola Ana.")
        self.assertTrue(d.ok)
        self.assertTrue((self.trabajo / "Documentos" / "Nota.docx").read_bytes().startswith(b"PK\x03\x04"))
        self.assertTrue(r.ok)
        self.assertEqual(r.datos["archivo"], "Documentos/Carta.txt")
        self.assertIn("Documentos/Carta.txt", r.texto)
        self.assertEqual((self.trabajo / "Documentos" / "Carta.txt").read_text(), "Hola Ana.")

    def test_imprimir_un_docx_pasa_por_pdf(self):
        (self.trabajo / "Carta.docx").write_bytes(b"PK")
        impresora = Impresora()
        with impresora.parches()[0], impresora.parches()[1], mock.patch.object(herramientas, "_convertir",
                                                                                falso_convertir):
            r = herramientas.imprimir(self.trabajo, "Carta.docx")
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(impresora.impreso, ["Carta.pdf"])
        self.assertEqual((self.trabajo / "Carta.docx").read_bytes(), b"PK", "el original no se toca")


class DocumentoEImprimir(Base):
    async def test_creame_un_documento_e_imprimelo(self):
        self.ia.guion = [
            herramienta("archivos", {"accion": "crear", "archivo": "Documentos/Lista de tareas.odt",
                                     "texto": "# Tareas\n- Llamar a Ana\n- Pagar la luz"}),
            herramienta("archivos", {"accion": "imprimir", "archivo": "Documentos/Lista de tareas.odt"})]
        self.ia.texto = "Listo: hice el documento y lo mandé a la impresora."
        impresora = Impresora()
        with impresora.parches()[0], impresora.parches()[1], mock.patch.object(herramientas, "_convertir",
                                                                                falso_convertir):
            await self.cara.pedir("Créame un documento con mis tareas de hoy e imprímelo")
            m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "respuesta", 10)
        self.assertEqual(m["texto"], "Listo: hice el documento y lo mandé a la impresora.")
        self.assertTrue((self.trabajo / "Documentos" / "Lista de tareas.odt").exists())
        self.assertEqual(impresora.impreso, ["Lista de tareas.pdf"])
        self.assertEqual(self.nucleo.ultimo_archivo, "Documentos/Lista de tareas.odt")
        # «imprímelo» otra vez, sin la IA
        pedidos = len(self.ia.pedidos)
        with impresora.parches()[0], impresora.parches()[1], mock.patch.object(herramientas, "_convertir",
                                                                                falso_convertir):
            await self.cara.pedir("imprímelo")
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho", 5)
        self.assertEqual(impresora.impreso, ["Lista de tareas.pdf"] * 2)
        self.assertEqual(len(self.ia.pedidos), pedidos)
        self.sin_crudos()

    def test_la_ia_sabe_que_puede(self):
        archivos = next(d for d in herramientas.DEFINICIONES if d["function"]["name"] == "archivos")
        self.assertIn("organizar", archivos["function"]["parameters"]["properties"]["accion"]["enum"])
        self.assertIn(".odt", archivos["function"]["description"])
        # paso 6 (17/11): 18 grupos pequeños; a cada pedido solo van los que vienen a cuento (enrutador.py)
        self.assertLessEqual(len(herramientas.DEFINICIONES), 20)   # JC 24/11: + copias y celular (a cada pedido van igual unas pocas)
        self.assertTrue(nucleo_mod.MAS_PASOS.search("crea el documento y luego imprimelo"))


# ───────────────────────── revisión independiente 14/11 (los 12 hallazgos) ─────────────────────────
class RevisionPreguntas(Base):
    en_fondo = PreguntasDeVariosTrabajos.en_fondo
    trabajo_de_fondo = PreguntasDeVariosTrabajos.trabajo_de_fondo

    async def test_1_un_si_repetido_no_confirma_la_de_fondo_que_acaba_de_salir(self):
        self.nucleo._preguntar("sistema", "apagar", {}, frenos.CON_VOZ, "", "apagar_equipo", "apaga el equipo")
        tr = self.trabajo_de_fondo()
        self.en_fondo(tr, lambda: self.nucleo._preguntar("paquetes", "instalar", {"nombre": "vlc"}, frenos.CON_VOZ, "",
                                                         "instalar_app", "instala vlc"))
        await self.cara.mandar({"tipo": "pedido", "texto": "sí", "origen": "texto"})
        await self.cara.mandar({"tipo": "pedido", "texto": "sí", "origen": "texto"})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("mira_pregunta"))
        await asyncio.sleep(0.5)
        self.assertEqual([v for v, _, _ in self.brazo.llamadas], ["sistema.apagar"])
        self.assertIs(self.nucleo.pendiente.trabajo, tr, "la de fondo sigue a la vista, sin contestar")
        # pasado el rato, su «sí» ya vale
        self.nucleo.pendiente.vista -= nucleo_mod.VISTA_MINIMA
        await self.cara.mandar({"tipo": "pedido", "texto": "sí", "origen": "texto"})
        await self.cara.esperar(lambda m: "paquetes.instalar" in [v for v, _, _ in self.brazo.llamadas], 3)

    async def test_2_un_si_hablado_no_vale_para_la_que_salio_mientras_hablaba(self):
        tr = self.trabajo_de_fondo()
        self.en_fondo(tr, lambda: self.nucleo._preguntar("paquetes", "instalar", {"nombre": "vlc"}, frenos.CON_VOZ, "",
                                                         "instalar_app", "instala vlc"))
        de_fondo = self.nucleo.pendiente
        await self.cara.mandar({"tipo": "oido.despierto"})
        await asyncio.sleep(0.1)
        self.nucleo.ultima_accion = time.monotonic()
        self.nucleo._preguntar("sistema", "apagar", {}, frenos.CON_VOZ, "", "apagar_equipo", "apaga el equipo")
        self.assertIs(self.nucleo.pendiente, de_fondo, "mientras habla no se cambia la pregunta que ve")
        # y si aun así cambiara, el «sí» hablado no vale para otra
        self.nucleo.pregunta_al_oir = "otra"
        de_fondo.vista -= nucleo_mod.VISTA_MINIMA
        await self.cara.mandar({"tipo": "pedido", "texto": "sí", "origen": "voz"})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("mira_pregunta"))
        await asyncio.sleep(0.3)
        self.assertEqual(self.brazo.llamadas, [])

    async def test_3_dejalo_es_un_no_y_no_para_lo_de_fondo(self):
        async def largo():
            await asyncio.sleep(30)
        tarea = asyncio.create_task(largo())
        self.nucleo.trabajos["j1"] = nucleo_mod.Trabajo("j1", "instala gimp", tarea, nucleo_mod.Turno("x"))
        self.nucleo._preguntar("archivos", "a_papelera", {"archivo": "a.txt"}, frenos.CON_VOZ, "", "borrar", "borra a.txt")
        await self.cara.mandar({"tipo": "pedido", "texto": "déjalo", "origen": "voz"})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("no_lo_hago"))
        self.assertFalse(tarea.cancelled())
        self.assertIsNone(self.nucleo.pendiente)
        tarea.cancel()
        self.nucleo.trabajos.clear()

    async def test_9_dictando_las_palabras_de_parar_paran(self):
        await self.cara.pedir("voy a dictar una carta")
        await self.cara.esperar(lambda m: m["tipo"] == "modo_dictado" and m["activo"])
        await self.cara.mandar({"tipo": "pedido", "texto": "hola Ana", "origen": "voz"})
        await asyncio.sleep(0.2)
        await self.cara.mandar({"tipo": "pedido", "texto": "cancela", "origen": "voz"})
        await self.cara.esperar(lambda m: m["tipo"] == "modo_dictado" and not m["activo"])
        archivo = self.trabajo / "Documentos" / f"Carta {HOY}.txt"
        self.assertEqual(archivo.read_text(), "Hola Ana\n", "«cancela» no se escribió")

    async def test_9_dictando_las_preguntas_esperan_y_el_si_no_se_escribe(self):
        self.nucleo._preguntar("sistema", "apagar", {}, frenos.CON_VOZ, "", "apagar_equipo", "apaga el equipo")
        p = self.nucleo.pendiente
        await self.cara.mandar({"tipo": "pedido", "texto": "dictado", "origen": "texto"})
        await self.cara.esperar(lambda m: m["tipo"] == "modo_dictado" and m["activo"])
        # lupa 17/11: al dictar, la pregunta de antes se suelta (dictar «vale» o «no» nunca la contesta)
        self.assertIsNone(self.nucleo.pendiente)
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["id"] == p.id and m["clase"] == "aviso")
        # otra pregunta mientras dicta: espera (no se enseña ni abre el micro)
        self.nucleo._preguntar("sistema", "reiniciar", {}, frenos.CON_VOZ, "", "reiniciar_equipo", "reinicia")
        self.assertIsNone(self.nucleo.pendiente, "la que esperaba no sale mientras dicta")
        await self.cara.mandar({"tipo": "pedido", "texto": "no", "origen": "texto"})
        await asyncio.sleep(0.1)
        await self.cara.mandar({"tipo": "pedido", "texto": "una idea", "origen": "texto"})
        await asyncio.sleep(0.1)
        self.assertEqual([x.lower() for x in self.nucleo.dictado["trozos"]], ["no", "una idea"], "dictando, «no» es texto")
        await self.cara.mandar({"tipo": "pedido", "texto": "fin del dictado", "origen": "texto"})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta" and m["id"] != p.id)
        self.assertEqual(self.brazo.llamadas, [])

    async def test_12_la_vieja_caducada_de_fondo_se_cierra(self):
        tr = self.trabajo_de_fondo()
        self.en_fondo(tr, lambda: self.nucleo._preguntar("paquetes", "instalar", {"nombre": "vlc"}, frenos.CON_VOZ, "",
                                                         "instalar_app", "instala vlc"))
        self.nucleo.pendiente.caduca = time.monotonic() - 1
        self.nucleo._preguntar("sistema", "apagar", {}, frenos.CON_VOZ, "", "apagar_equipo", "apaga el equipo")
        m = await self.cara.esperar(es_trabajo("fallo"))
        self.assertIn(frases.frase("caducado"), m["pasos"])
        self.assertNotIn(tr.id, self.nucleo.trabajos)


class RevisionUltimoArchivo(Base):
    async def test_10_lo_de_fondo_no_cambia_que_se_imprime(self):
        self.nucleo.ultimo_archivo = "Documentos/mio.txt"
        turno = nucleo_mod.Turno("x")
        turno.trabajo = nucleo_mod.Trabajo("j1", "x", None, turno)

        async def de_fondo():
            nucleo_mod._TURNO.set(turno)
            return await self.nucleo._accion("archivos", "crear", {"archivo": "otro.txt", "texto": "x"}, "crea", "t1")
        clase, _ = await asyncio.create_task(de_fondo())
        self.assertEqual(clase, "hecho")
        self.assertEqual(self.nucleo.ultimo_archivo, "Documentos/mio.txt")


class RevisionArchivos(unittest.TestCase):
    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp()).resolve()
        herramientas.empezar_pedido()
        frenos.empezar_pedido()

    def test_4_un_destino_enlazado_fuera_no_se_usa(self):
        fuera = pathlib.Path(tempfile.mkdtemp()).resolve()
        d = self.casa / "Descargas"
        d.mkdir()
        (d / "foto.jpg").write_text("x")
        (d / "carta.pdf").write_text("y")
        os.symlink(fuera, d / "Imágenes")
        plan, _ = herramientas.plan_organizar(self.casa, "Descargas")
        self.assertEqual(plan, {"Documentos": ["carta.pdf"]})
        herramientas.organizar(self.casa, "Descargas")
        self.assertEqual(list(fuera.iterdir()), [])
        self.assertTrue((d / "foto.jpg").exists())

    # la impresora de verdad del equipo donde corren las pruebas no cuenta (la nueva de la red: prueba_revision1611)
    @mock.patch.object(frenos, "_impresora_nueva", lambda args: None)
    def test_6_tras_leer_fuera_imprimir_pregunta_salvo_lo_recien_creado(self):
        (self.casa / "Documentos").mkdir()
        (self.casa / "Documentos" / "claves.txt").write_text("x")
        nivel, motivo = frenos.decidir("imprimir", {"archivo": "Documentos/claves.txt"},
                                       "lee el correo de Ana e imprímelo", self.casa, True, False, True)
        self.assertEqual(nivel, frenos.CON_VOZ)
        self.assertIn("claves.txt", motivo)
        herramientas.crear(self.casa, "Documentos/resumen.txt", "hola")
        self.assertEqual(frenos.decidir("imprimir", {"archivo": "Documentos/resumen.txt"}, "resume la web e imprímelo",
                                        self.casa, True, False, True)[0], frenos.LIBRE)
        self.assertEqual(frenos.decidir("imprimir", {"archivo": "Documentos/claves.txt"}, "imprímelo", self.casa,
                                        False, False, True)[0], frenos.LIBRE)

    def test_7_conversiones_de_una_en_una_y_el_mensaje_dice_la_verdad(self):
        import threading
        a_la_vez, maximo, cerrojo = [0], [0], threading.Lock()

        def lento(orden, **_):
            with cerrojo:
                a_la_vez[0] += 1
                maximo[0] = max(maximo[0], a_la_vez[0])
            time.sleep(0.1)
            with cerrojo:
                a_la_vez[0] -= 1
            return subprocess.CompletedProcess(orden, 1, b"", b"")   # LibreOffice no hizo nada
        with mock.patch.object(herramientas, "_oficina", lambda: "/usr/bin/soffice"), \
                mock.patch("subprocess.run", lento):
            # (un .pdf: el .odt ya no pasa por LibreOffice, JC 23/11)
            hilos = [threading.Thread(target=herramientas.crear, args=(self.casa, f"d{i}.pdf", "x")) for i in range(3)]
            [h.start() for h in hilos]
            [h.join() for h in hilos]
            r = herramientas.crear(self.casa, "e.pdf", "x")
        self.assertEqual(maximo[0], 1)
        self.assertIn("no pudo", r.texto)
        self.assertNotIn("no tiene LibreOffice", r.texto)

    def test_8_impresora_sin_poner_con_cups_en_espanol(self):
        (self.casa / "a.txt").write_text("x")
        visto = []

        def run(orden, env=None, **_):
            visto.append((orden[0], (env or {}).get("LC_ALL")))
            if orden[0] == "lpstat":   # así contesta en español sin LC_ALL=C; en inglés, con él
                salida = "no system default destination\n" if (env or {}).get("LC_ALL") == "C" else \
                    "no hay un destino predeterminado del sistema\n"
                return subprocess.CompletedProcess(orden, 0, salida, "")
            return subprocess.CompletedProcess(orden, 0, "", "")
        with mock.patch("subprocess.run", run), mock.patch.object(herramientas.shutil, "which", lambda n: "/x"):
            r = herramientas.imprimir(self.casa, "a.txt")
        self.assertFalse(r.ok)
        self.assertEqual(r.motivo, "sin_impresora")
        # Fase 1: sin impresora puesta la busca (lpstat, lpinfo) antes de rendirse; todo en inglés y nada a lp
        self.assertNotIn("lp", [o for o, _ in visto], "no se mandó nada a lp")
        self.assertEqual({entorno for _, entorno in visto}, {"C"})


class RevisionCorreo(unittest.TestCase):
    def test_5_solo_una_direccion_sola(self):
        import correo
        self.assertEqual(correo.desde_voz("manda un correo a ana@gmail.com diciendo hola"), "")
        self.assertEqual(correo.desde_voz("a ana@gmail.com"), "")
        self.assertEqual(correo.desde_voz("mi correo es ramon kar 123 arroba gmail punto com"), "ramonkar123@gmail.com")
        self.assertEqual(correo.desde_voz("sí, juan arroba hotmail punto com"), "juan@hotmail.com")
        self.assertIsNone(rapido.buscar("mi correo es muy lento"))
        self.assertEqual(rapido.buscar("mi correo es ana@gmail.com"), ("conectar_correo", "ana@gmail.com"))


class RevisionBrillo(unittest.TestCase):
    def ordenes(self, brillos):
        """gdbus falso: el atajo contesta 0 siempre; el brillo va saliendo de la lista."""
        llamadas = []

        async def orden(*argv, **_):
            llamadas.append(argv)
            if argv[0] == "gdbus" and argv[-1] == "Brightness":
                v = brillos.pop(0) if len(brillos) > 1 else brillos[0]
                return (0, f"(<{v}>,)") if v is not None else (1, "")
            if argv[0] == "gdbus" and argv[-1] == "MaxBrightness":
                return 0, "(<uint32 1000>,)"
            if argv[0] == "brightnessctl":
                return None, ""
            return 0, ""
        return orden, llamadas

    def brillo(self, brillos, modo="bajar"):
        import brazo
        orden, llamadas = self.ordenes(brillos)
        with mock.patch.object(brazo, "_orden", orden):
            return asyncio.run(brazo.BrazoSesion()._sistema_brillo(modo=modo)), llamadas

    def test_11_solo_dice_hecho_si_cambio(self):
        r, _ = self.brillo([500, 400])
        self.assertEqual(r, {"ok": True, "texto": "Brillo bajado."})
        r, llamadas = self.brillo([500, 500])
        self.assertFalse(r["ok"], r)
        self.assertIn(("brightnessctl", "set", "10%-"), llamadas)
        r, _ = self.brillo([1000, 1000], "subir")
        self.assertEqual(r["texto"], "El brillo ya está al máximo.")
        # lupa 30/11: sin poder leer el brillo ya no se dice «Listo» a ciegas
        r, _ = self.brillo([None])
        self.assertFalse(r["ok"], r)
        self.assertNotIn("Listo", r["texto"])


if __name__ == "__main__":
    unittest.main()
