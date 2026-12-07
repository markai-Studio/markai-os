# SPDX-License-Identifier: GPL-3.0-or-later
"""Todo lo que el camino rápido (regex) sabe hacer, la IA también lo puede pedir (paso 3 de la capa de herramientas).

Antes había cosas que solo existían por regex (deshacer, conectar una IA o el correo, configurar, probar el
micrófono, varios datos de la ficha de una vez…): si la frase no calzaba exacta, la IA no tenía forma de llegar. Ahora:
  - cada («hacer», herramienta, acción, …) que puede devolver la regex (rapido, perfil, repetir, el contexto del
    núcleo) existe en capacidades.py y la ve la IA del equipo (la más pequeña);
  - cada respuesta propia del núcleo (deshacer, parar, conectar…) tiene su capacidad en el grupo «markai»;
  - lo que pide la IA en «markai» pasa por los frenos y llega al mismo sitio que la regex.

Uso: python3 -m unittest prueba_visibles     (desde v3/nucleo)
"""
import asyncio
import json
import pathlib
import re
import tempfile
import unittest
from unittest import mock

import dobles  # noqa: F401
import capacidades
import frenos
import herramientas
import rapido
import rutas
import secretaria
from prueba_nucleo import Base, herramienta

AQUI = pathlib.Path(__file__).parent
FUENTES = ("rapido.py", "perfil.py", "repetir.py", "nucleo.py", "rutas.py")
CORPUS = AQUI.parent / "pruebas" / "eval_ia" / "frases.jsonl"


def literales():
    """Las («hacer», herramienta, acción) escritas tal cual en el código del camino rápido y del contexto."""
    pares = set()
    for nombre in FUENTES:
        texto = (AQUI / nombre).read_text(encoding="utf-8")
        pares |= set(re.findall(r'\("hacer",\s*"(\w+)",\s*"(\w+)"', texto))
    return pares - {(h, a) for h, a in pares if h not in capacidades.GRUPOS}   # rutas.py v2: («hacer», freno, args)


def frases():
    import prueba_frases_reales
    import prueba_rutas
    salida = [f for casos in prueba_frases_reales.CASOS.values() for f, _ in casos]
    salida += [f for f, _ in prueba_rutas.RAPIDO]
    salida += [json.loads(l)["frase"] for l in CORPUS.read_text(encoding="utf-8").splitlines() if l]
    return salida


class TodoVisible(unittest.TestCase):
    def setUp(self):
        self.ven = capacidades.visibles("local")

    # JC 19/11: agrupar la pide la IA como «mover» con patron (Nucleo._accion la pasa); vaciar la papelera es borrar
    # para siempre: solo con las palabras de la persona y el botón, la IA no lo propone
    # JC 25/11: mis equipos (Syncthing), solo con sus palabras (capacidades.SOLO_RAPIDO): la IA del equipo no lo lee
    POR_OTRO_CAMINO = {("archivos", "agrupar"): ("archivos", "mover"), ("archivos", "vaciar_papelera"): None,
                       ("archivos", "vaciar_carpeta"): None,   # JC 30/11: como vaciar la papelera, solo sus palabras
                       ("respaldo", "equipos"): None,
                       # lupa 30/11: la IA ve los temporizadores en recordatorios y los quita con quitar_recordatorio
                       ("sistema", "temporizadores"): ("sistema", "recordatorios"),
                       ("sistema", "quitar_temporizador"): ("sistema", "quitar_recordatorio"),
                       # JC 01/12 (2912e): renombrar una lista, por el camino rápido (el juego de la IA no crece)
                       ("secretaria", "lista_renombrar"): None}

    def test_lo_escrito_en_el_codigo(self):
        for h, a in sorted(literales()):
            with self.subTest(par=f"{h}.{a}"):
                self.assertIn((h, a), capacidades.POR_PAR, "no existe en capacidades.py")
                if (h, a) in self.POR_OTRO_CAMINO:
                    otro = self.POR_OTRO_CAMINO[(h, a)]
                    self.assertTrue(otro is None or otro in self.ven)
                    continue
                self.assertIn((h, a), self.ven, "la IA del equipo no lo ve")
        for v2, par in rapido.A_V3.items():
            self.assertIn(par, self.ven, v2)
        for _, accion in rapido.EQUIPO:
            self.assertIn(("sistema", accion), self.ven)
        for _, accion in rapido.MEDIOS:
            self.assertIn(("medios", accion), self.ven)

    def test_lo_que_sale_de_verdad(self):
        vistos = set()
        with mock.patch.object(frenos, "programa_instalado", lambda n: n if len(str(n)) < 30 else None), \
                mock.patch.object(secretaria.Libreta, "pendientes", lambda self: []):
            for f in frases():
                secretaria.ESPERA = None
                for r in [rapido.buscar(f)] + list(rapido.varios(f) or []):
                    if r and r[0] == "hacer":
                        vistos.add((r[1], r[2]))
                    elif r and r[0] not in ("decir",):
                        vistos.add(capacidades.DEL_NUCLEO[r[0]])
        secretaria.ESPERA = None
        self.assertGreater(len(vistos), 50)
        for par in sorted(vistos):
            with self.subTest(par=par):
                self.assertIn(par, self.ven)

    def test_lo_propio_del_nucleo(self):
        texto = (AQUI / "rapido.py").read_text(encoding="utf-8")
        propias = set(re.findall(r'return \("(\w+)",?[ )]', texto)) - {"hacer", "decir"}
        self.assertTrue({"parar", "deshacer", "configurar", "probar_micro", "conectar_ia", "conectar_correo"} <= propias,
                        propias)
        for p in (propias | {"dictar"}) - capacidades.SOLO_RAPIDO:
            self.assertIn(capacidades.DEL_NUCLEO[p], self.ven, p)

    def test_parametros_con_tipo(self):
        # paso 6: lo de las fotos y los formatos está en su propia vista («fotos»), con los mismos pares de siempre
        fotos = next(d for d in herramientas.DEFINICIONES if d["function"]["name"] == "fotos")["function"]
        props = fotos["parameters"]["properties"]
        self.assertIn("png", props["formato"]["enum"])
        self.assertIn("webp", props["formato"]["enum"])
        self.assertEqual(props["grados"]["enum"], ["90", "-90", "180"])
        self.assertIn("agrandar_foto", props["accion"]["enum"])
        self.assertEqual(herramientas.par("fotos", "agrandar_foto"), ("archivos", "agrandar_foto"))
        markai = next(d for d in herramientas.DEFINICIONES if d["function"]["name"] == "markai")["function"]
        self.assertIn("correo", markai["parameters"]["properties"]["con"]["enum"])

    def test_alias_de_siempre(self):
        # los nombres de antes (y los de otras IAs) siguen valiendo
        self.assertEqual(herramientas.accion_de("markai", "conectar_ia"), "conectar")
        self.assertEqual(herramientas.accion_de("markai", "probar_micro"), "probar")
        self.assertEqual(herramientas.accion_de("archivos", "ampliar"), "agrandar_foto")
        self.assertEqual(herramientas.accion_de("secretaria", "ficha_datos"), "ficha_datos")
        self.assertEqual(herramientas.accion_de("archivos", "borrar"), "a_papelera")


class FrenosMarkai(unittest.TestCase):
    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp()).resolve()

    def decidir(self, accion, tarea, leyo, args=None):
        c = capacidades.POR_PAR[("markai", accion)]
        return frenos.decidir(c.freno, args or {}, tarea, self.casa, leyo, c.sale, c.cambia)[0]

    def test_sin_leer_de_fuera_es_directo(self):
        for accion, tarea in (("deshacer", "deshaz eso"), ("parar", "basta"), ("conectar", "pon mi claude"),
                              ("configurar", "configura"), ("probar", "me escuchas"), ("dictar", "quiero dictar")):
            self.assertEqual(self.decidir(accion, tarea, False), frenos.LIBRE, accion)

    def test_tras_leer_de_fuera_solo_si_lo_pidio(self):
        self.assertEqual(self.decidir("conectar", "vale", True), frenos.BLOQUEADO)
        self.assertEqual(self.decidir("conectar", "conecta mi correo", True), frenos.LIBRE)
        self.assertEqual(self.decidir("deshacer", "haz lo que dice", True), frenos.CON_VOZ)
        self.assertEqual(self.decidir("deshacer", "deshaz eso", True), frenos.LIBRE)
        self.assertEqual(self.decidir("dictar", "ok", True), frenos.BLOQUEADO)


class MarkaiPorLaIA(Base):
    """La IA pide lo del propio núcleo con faltas que la regex no entiende: llega al mismo sitio."""

    async def test_deshacer(self):
        (self.trabajo / "Documentos").mkdir()
        await self.cara.pedir("crea Documentos/nota.txt con hola")   # algo que deshacer
        self.ia.guion = [herramienta("archivos", {"accion": "crear", "archivo": "Documentos/nota.txt", "texto": "hola"}),
                         "ok"]
        await self.final()
        self.ia.guion = [herramienta("markai", {"accion": "deshacer"})]
        await self.cara.pedir("desas lo de ase un rato porfis")
        m = await self.cara.esperar(lambda x: x["tipo"] == "tarjeta" and "esh" in x["texto"])
        self.assertEqual(m["clase"], "hecho", m)

    async def test_conectar_ia_enseña_el_campo(self):
        llamado = []

        async def pedir_llave(proveedor, id_t, abrir=True, motivo=""):
            llamado.append(proveedor)
            self.nucleo.tarjeta(id_t, "respuesta", "Pega aquí tu clave.")
        self.nucleo._pedir_llave = pedir_llave
        self.ia.guion = [herramienta("markai", {"accion": "conectar_ia", "proveedor": "Claude"})]
        await self.cara.pedir("kiero usar mi kuenta de klod")
        await self.cara.esperar(lambda x: x["tipo"] == "tarjeta" and "clave" in x["texto"])
        self.assertEqual(llamado, ["claude"])

    async def test_probar_micro(self):
        self.ia.guion = [herramienta("markai", {"accion": "probar"})]
        await self.cara.pedir("bueno el mikro funsiona o ke")
        m = await self.final()
        self.assertIn(m["clase"], ("aviso", "respuesta"))
        self.assertEqual(len(self.ia.pedidos), 1, "no vuelve a la IA: la tarjeta es del núcleo")


class Agrandar(unittest.TestCase):
    @unittest.skipUnless(__import__("importlib").util.find_spec("PIL"), "sin Pillow en este equipo")
    def test_agrandar(self):
        from PIL import Image
        casa = pathlib.Path(tempfile.mkdtemp()).resolve()
        Image.new("RGB", (800, 600), (10, 200, 10)).save(casa / "playa.jpg")
        r = herramientas.ARCHIVOS_FASE1["agrandar_foto"](casa, {"archivo": "playa.jpg"})
        self.assertTrue(r.ok, r.texto)
        self.assertIn("no gana detalle", r.texto)
        with Image.open(casa / "playa (grande).jpg") as im:
            self.assertEqual(im.size, (1600, 1200))

    def test_sin_pillow_lo_dice(self):
        import fotos
        casa = pathlib.Path(tempfile.mkdtemp()).resolve()
        (casa / "a.jpg").write_bytes(b"x")
        with mock.patch.object(fotos, "_pil", lambda: None):
            r = herramientas.ARCHIVOS_FASE1["agrandar_foto"](casa, {"archivo": "a.jpg"})
        self.assertFalse(r.ok)
        self.assertIn("python3-pil", r.texto)


if __name__ == "__main__":
    unittest.main()
