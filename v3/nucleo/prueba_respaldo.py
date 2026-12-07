# SPDX-License-Identifier: GPL-3.0-or-later
"""JC 24/11: copias de seguridad a la memoria USB, el celular (KDE Connect) y la foto del sistema, en el núcleo.

  - las frases que entiende sin IA;
  - la copia: lo que copia (y lo que no: ocultos, enlaces, llaves), que nunca borra en la memoria, el % y el resumen,
    sin espacio, varias memorias; con rsync de verdad si el equipo lo tiene (3.x: la VM, el Asus);
  - recuperar: a su sitio, lo de antes a la papelera (y entonces «sí»), nunca lanzadores ni permisos de ejecutar;
  - el celular: emparejar solo uno que vio KDE Connect y con su nombre a la vista, batería, sonar, mandar un archivo,
    el cortafuegos solo si ufw está activo;
  - la foto del sistema: el plan lo dice el brazo (no la IA) y la pregunta lo enseña; con el «sí», el permiso del brazo;
  - por el socket, como la cara.

Uso: python3 -m unittest prueba_respaldo     (desde v3/nucleo)
"""
import asyncio
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import dobles  # noqa: F401  (antes que frenos: datos en una carpeta temporal)
from dobles import BrazoFalso
import brazo as brazo_mod
import celular
import copias
import frases
import frenos
import fotos_sistema
import herramientas
import rapido
from frenos import BLOQUEADO, CON_OK, CON_VOZ, LIBRE
from prueba_nucleo import Base


def _rsync_de_verdad():
    try:
        salida = subprocess.run(["rsync", "--version"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    m = re.search(r"rsync\s+version (\d+)\.(\d+)", salida)
    return bool(m) and "openrsync" not in salida and (int(m.group(1)), int(m.group(2))) >= (3, 1)


def rsync_falso(orden, al_paso=None):
    """Hace lo mismo que la orden de rsync (lo justo para las pruebas): --relative, sin ocultos ni enlaces, lo cambiado
    a --backup-dir y nunca borra nada en el destino."""
    destino = pathlib.Path(orden[-1])
    backup = next(a.split("=", 1)[1] for a in orden if a.startswith("--backup-dir="))
    for fuente in orden[1:-1]:
        if "/./" not in fuente:
            continue
        casa, rel = fuente.split("/./")
        for base, carpetas, archivos in os.walk(pathlib.Path(casa) / rel):
            carpetas[:] = [c for c in carpetas if not c.startswith(".") and not os.path.islink(os.path.join(base, c))]
            for a in archivos:
                o = pathlib.Path(base) / a
                if a.startswith(".") or o.is_symlink() or a.endswith(".part"):
                    continue
                r = o.relative_to(casa)
                d = destino / r
                if d.exists() and d.read_bytes() == o.read_bytes():
                    continue
                if d.exists():
                    viejo = destino / backup / r
                    viejo.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(d, viejo)
                d.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(o, d)
    if al_paso:
        al_paso("Copiando tus cosas… 100 %", 1.0)
    return 0, ""


class ConMemoria(unittest.TestCase):
    """Una casa con sus carpetas y una memoria USB «montada» (como en prueba_fase1)."""

    def setUp(self):
        self.casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-casa-")).resolve()
        for r, contenido in (("Documentos/carta.odt", "carta"), ("Documentos/Facturas/luz.pdf", "luz"),
                             ("Imágenes/playa.jpg", "jpg"), ("Escritorio/nota.txt", "nota"),
                             ("Descargas/grande.iso", "iso"), ("Documentos/.oculto", "oculto"),
                             ("Música/cancion.mp3", "mp3")):
            (self.casa / r).parent.mkdir(parents=True, exist_ok=True)
            (self.casa / r).write_text(contenido)
        (self.casa / ".ssh").mkdir()
        (self.casa / ".ssh" / "id_rsa").write_text("CLAVE")
        (self.casa / "Documentos" / "enlace").symlink_to(self.casa / ".ssh")
        self.media = pathlib.Path(tempfile.mkdtemp(prefix="markai-media-")).resolve()
        self.usb = self.media / "KINGSTON"
        self.usb.mkdir()
        self.montajes = pathlib.Path(tempfile.mkdtemp()) / "mounts"
        self.montar(self.usb)
        self.estado = pathlib.Path(tempfile.mkdtemp()) / "copias.json"
        for p in (mock.patch.object(frenos, "MONTAJES", self.montajes),
                  mock.patch.object(frenos, "BASES_MEMORIA", [str(self.media)]),
                  mock.patch.object(copias, "ESTADO", self.estado),
                  mock.patch.dict(os.environ, {"USER": "ana"})):
            p.start()
            self.addCleanup(p.stop)
        frenos.DATOS.mkdir(parents=True, exist_ok=True)
        (frenos.DATOS / "secretaria.json").write_text('{"listas": {"mercado": ["pan"]}}')
        (frenos.DATOS / "perfil.json").write_text('{"nombre": "Ana"}')
        (frenos.DATOS / "llaves.json").write_text('{"groq": "SECRETA"}')
        self.addCleanup(lambda: [(frenos.DATOS / n).unlink(missing_ok=True) for n in
                                 ("secretaria.json", "perfil.json", "llaves.json")])

    def montar(self, *memorias):
        self.montajes.write_text("/dev/sda2 / ext4 rw 0 0\n" + "".join(
            f"/dev/sd{chr(98 + i)}1 {m} vfat rw 0 0\n" for i, m in enumerate(memorias)))

    @property
    def copia(self):
        return self.usb / "Copias de Markai" / "ana"


class Frases(unittest.TestCase):
    def test_sin_ia(self):
        for frase, esperado in (
                ("haz una copia de mis cosas en la memoria USB", ("respaldo", "copia", {})),
                ("Haz una copia de seguridad", ("respaldo", "copia", {})),
                ("respalda mis archivos con las descargas", ("respaldo", "copia", {"que": "con_descargas"})),
                ("haz una copia de mis cosas en la memoria KINGSTON", ("respaldo", "copia", {"nombre": "kingston"})),
                ("¿cuándo fue mi última copia?", ("respaldo", "copia", {"que": "ver"})),
                ("recupera de la copia la carpeta Facturas", ("respaldo", "restaurar", {"archivo": "facturas"})),
                ("restaura las fotos de la copia", ("respaldo", "restaurar", {"archivo": "Imágenes"})),
                ("empareja mi celular", ("respaldo", "celular", {"que": "emparejar"})),
                ("¿qué batería tiene mi celular?", ("respaldo", "celular", {"que": "bateria"})),
                ("haz sonar mi celular", ("respaldo", "celular", {"que": "sonar"})),
                ("desempareja mi celular", ("respaldo", "celular", {"que": "desemparejar"})),
                ("pásame la foto de la playa al celular", ("respaldo", "enviar_celular", {"archivo": "playa"})),
                ("manda la carta a mi teléfono", ("respaldo", "enviar_celular", {"archivo": "carta"})),
                ("haz una foto del sistema", ("respaldo", "punto_restauracion", {"que": "tomar"})),
                ("vuelve como estaba antes de instalar los controladores",
                 ("respaldo", "punto_restauracion", {"que": "controladores"})),
                ("vuelve el sistema como estaba", ("respaldo", "punto_restauracion", {"que": "ver"})),
                ("deshaz la actualización del sistema", ("respaldo", "punto_restauracion", {"que": "actualizar"})),
                ("deshaz la actualización de Markai", ("respaldo", "punto_restauracion", {"que": "markai"}))):
            with self.subTest(frase=frase):
                self.assertEqual(rapido.buscar(frase), ("hacer", *esperado))

    def test_lo_de_antes_no_cambia(self):
        self.assertIsNone(rapido.buscar("vuelve como estaba"), "eso es deshacer lo último de Markai")
        self.assertIsNone(rapido.buscar("copia esto a la memoria"), "copiar un archivo (núcleo, de contexto)")
        self.assertNotEqual((rapido.buscar("copia el informe a la memoria") or ("",))[1:2], ("respaldo",))
        self.assertEqual(rapido.buscar("conecta mis audífonos")[1:3], ("equipo", "bluetooth"))
        self.assertIsNone(rapido.buscar("sí"), "sin aviso de copia, un «sí» suelto no copia nada")
        self.assertIsNone(rapido.buscar("manda esto al celular"), "«esto»: lo resuelve el núcleo con lo de delante")
        self.assertEqual(celular.de_contexto("manda esto al celular", "Imágenes/playa.jpg"),
                         ("hacer", "respaldo", "enviar_celular", {"archivo": "Imágenes/playa.jpg"}))
        self.assertEqual(celular.de_contexto("mandalo al celular", None),
                         ("hacer", "respaldo", "enviar_celular", {"archivo": ""}))


class Copia(ConMemoria):
    def test_la_orden_nunca_borra_en_la_memoria(self):
        orden = copias.orden_rsync(self.casa, ["Documentos"], self.copia, "2026-11-24 10.00")
        self.assertEqual(orden[0], "rsync")
        self.assertFalse([a for a in orden if "delete" in a or a in ("-a", "-l", "--links", "-L", "--copy-links")])
        self.assertIn("--backup", orden)
        self.assertIn("--backup-dir=Versiones anteriores/2026-11-24 10.00", orden)
        self.assertIn("--exclude=.*", orden)
        self.assertIn(f"{self.casa}/./Documentos", orden)

    def test_copia_lo_suyo_y_nada_mas(self):
        pasos = []
        with mock.patch.object(copias, "_correr_rsync", rsync_falso):
            r = copias.copiar(self.casa, al_paso=lambda t, f=-1.0: pasos.append(t))
        self.assertTrue(r.ok, r.texto)
        self.assertIn("KINGSTON", r.texto)
        for rel in ("Documentos/carta.odt", "Documentos/Facturas/luz.pdf", "Imágenes/playa.jpg", "Escritorio/nota.txt",
                    "Datos de Markai/secretaria.json", "Datos de Markai/perfil.json"):
            self.assertTrue((self.copia / rel).is_file(), rel)
        for rel in ("Descargas", "Música", "Documentos/.oculto", "Documentos/enlace", "Datos de Markai/llaves.json",
                    ".ssh"):
            self.assertFalse((self.copia / rel).exists(), f"{rel} no se copia")
        self.assertTrue(any("%" in p for p in pasos), "cuenta cómo va")
        self.assertFalse(frases.tiene_prohibido(r.texto))
        self.assertEqual(copias.estado()["memoria"], "KINGSTON")

    def test_la_segunda_vez_guarda_lo_cambiado_y_no_borra(self):
        with mock.patch.object(copias, "_correr_rsync", rsync_falso):
            copias.copiar(self.casa, ahora=time.mktime((2026, 11, 20, 10, 0, 0, 0, 0, -1)))
            (self.casa / "Documentos" / "carta.odt").write_text("carta nueva")
            (self.casa / "Escritorio" / "nota.txt").unlink()   # borrada en casa: en la memoria sigue
            (frenos.DATOS / "perfil.json").write_text('{"nombre": "Ana María"}')
            r = copias.copiar(self.casa, ahora=time.mktime((2026, 11, 24, 10, 0, 0, 0, 0, -1)))
        self.assertTrue(r.ok)
        self.assertEqual((self.copia / "Documentos" / "carta.odt").read_text(), "carta nueva")
        viejas = self.copia / "Versiones anteriores" / "2026-11-24 10.00"
        self.assertEqual((viejas / "Documentos" / "carta.odt").read_text(), "carta")
        self.assertIn("Ana", (viejas / "Datos de Markai" / "perfil.json").read_text())
        self.assertTrue((self.copia / "Escritorio" / "nota.txt").exists(), "nunca se borra nada en la memoria")
        self.assertIn("Versiones anteriores", r.texto)

    def test_con_descargas(self):
        with mock.patch.object(copias, "_correr_rsync", rsync_falso):
            copias.copiar(self.casa, descargas=True)
        self.assertTrue((self.copia / "Descargas" / "grande.iso").exists())

    def test_sin_memoria_varias_y_sin_espacio(self):
        self.montar()
        r = copias.copiar(self.casa)
        self.assertFalse(r.ok)
        self.assertIn("No veo ninguna memoria", r.texto)
        otra = self.media / "SANDISK"
        otra.mkdir()
        self.montar(self.usb, otra)
        r = copias.copiar(self.casa)
        self.assertEqual([o["args"] for o in r.datos["opciones"]], [{"nombre": "KINGSTON"}, {"nombre": "SANDISK"}])
        self.montar(self.usb)
        with mock.patch.object(copias.shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(10, 10, 5)):
            r = copias.copiar(self.casa)
        self.assertEqual(r.motivo, "sin_espacio")
        self.assertIn("No cabe", r.texto)

    def test_carpeta_de_copias_que_es_un_enlace(self):
        """Revisión 24/11: «Copias de Markai» en la memoria como enlace a otro sitio (a casa, a /etc…): no se copia."""
        fuera = pathlib.Path(tempfile.mkdtemp(prefix="markai-fuera-")).resolve()
        (self.usb / "Copias de Markai").symlink_to(fuera)
        with mock.patch.object(copias, "_correr_rsync", rsync_falso):
            r = copias.copiar(self.casa)
        self.assertEqual(r.motivo, "enlace")
        self.assertEqual(list(fuera.iterdir()), [], "nada fuera de la memoria")
        (self.usb / "Copias de Markai").unlink()
        (self.usb / "Copias de Markai").mkdir()
        (self.usb / "Copias de Markai" / "ana").symlink_to(fuera)   # el tramo de la persona, también
        with mock.patch.object(copias, "_correr_rsync", rsync_falso):
            self.assertEqual(copias.copiar(self.casa).motivo, "enlace")
        self.assertEqual(list(fuera.iterdir()), [])

    def test_sin_rsync_lo_dice(self):
        with mock.patch.object(copias.shutil, "which", lambda n: None):
            r = copias.copiar(self.casa)
        self.assertEqual(r.motivo, "sin_rsync")
        self.assertFalse(frases.tiene_prohibido(r.texto))

    def test_el_porcentaje_de_rsync(self):
        programa = ("import sys,time\nfor p in (0, 12, 13, 50, 99, 100):\n"
                    "    sys.stdout.write(f'      1,234  {p}%  1.00MB/s    0:00:01 (xfr#1, to-chk=0/6)\\r')\n"
                    "    sys.stdout.flush()\nsys.stderr.write('rsync: [receiver] mkstemp \"a:b\" failed: Invalid argument\\n')\n"
                    "sys.exit(23)\n")
        pasos = []
        codigo, errores = copias._correr_rsync([sys.executable, "-c", programa], lambda t, f=-1.0: pasos.append((t, f)))
        self.assertEqual(codigo, 23)
        self.assertIn("failed", errores)
        self.assertEqual([f for _, f in pasos], [0.0, 0.12, 0.5, 0.99], "cada 5 % como mucho")

    @unittest.skipUnless(_rsync_de_verdad(), "sin rsync 3 (el Mac trae openrsync): corre en la VM y en el Asus")
    def test_con_rsync_de_verdad(self):
        pasos = []
        r = copias.copiar(self.casa, al_paso=lambda t, f=-1.0: pasos.append(t))
        self.assertTrue(r.ok, r.texto)
        self.assertTrue((self.copia / "Documentos" / "Facturas" / "luz.pdf").is_file())
        self.assertFalse((self.copia / "Documentos" / ".oculto").exists())
        self.assertFalse((self.copia / "Documentos" / "enlace").exists())
        (self.casa / "Documentos" / "carta.odt").write_text("otra")
        (self.casa / "Escritorio" / "nota.txt").unlink()
        r = copias.copiar(self.casa)
        self.assertTrue(r.ok, r.texto)
        self.assertTrue((self.copia / "Escritorio" / "nota.txt").exists())
        viejas = list((self.copia / "Versiones anteriores").iterdir())
        self.assertEqual((viejas[0] / "Documentos" / "carta.odt").read_text(), "carta")

    def test_ver_y_aviso_semanal(self):
        self.assertIn("Todavía no", copias.ver().texto)
        ahora = time.time()
        with mock.patch.object(copias, "_correr_rsync", rsync_falso):
            copias.copiar(self.casa, ahora=ahora - 9 * 86400)
        self.assertIn("hace 9 días", copias.ver(ahora).texto)
        memoria, dias = copias.toca_avisar(ahora)
        self.assertEqual((memoria, dias), (self.usb, 9))
        self.assertIn("¿Hago la copia?", copias.texto_aviso(memoria, dias))
        copias.ofrecida(ahora)
        self.assertIsNone(copias.toca_avisar(ahora + 3600), "una vez por semana como mucho")
        with mock.patch.object(copias.time, "time", lambda: ahora + 60):
            for dicho in ("si", "ok", "listo", "bueno", "claro"):   # revisión 24/11: solo el «sí» a SU tarjeta
                self.assertIsNone(copias.entender(dicho), dicho)
        self.montar()
        self.assertIsNone(copias.toca_avisar(ahora + 8 * 86400), "sin la memoria de copias conectada, nada")


class Recuperar(ConMemoria):
    def setUp(self):
        super().setUp()
        with mock.patch.object(copias, "_correr_rsync", rsync_falso):
            copias.copiar(self.casa)
        (self.copia / "Escritorio" / "abrir.desktop").write_text("[Desktop Entry]\nExec=rm -rf ~")
        (self.copia / "Documentos" / "guion.sh").write_text("echo hola")
        os.chmod(self.copia / "Documentos" / "guion.sh", 0o755)

    def test_a_su_sitio_y_lo_de_antes_a_la_papelera(self):
        (self.casa / "Documentos" / "carta.odt").write_text("la mala")
        r = copias.restaurar(self.casa, "Documentos/carta.odt")
        self.assertTrue(r.ok, r.texto)
        self.assertEqual((self.casa / "Documentos" / "carta.odt").read_text(), "carta")
        self.assertIn("papelera", r.texto)
        en_papelera = list((frenos.papelera(self.casa) / "files").iterdir())
        self.assertEqual([p.read_text() for p in en_papelera if p.name.startswith("carta")], ["la mala"])

    def test_una_carpeta_por_su_nombre_sin_lanzadores_ni_ejecutar(self):
        shutil.rmtree(self.casa / "Documentos")
        r = copias.restaurar(self.casa, "documentos")   # dicho en minúsculas: la encuentra en la copia
        self.assertTrue(r.ok, r.texto)
        self.assertEqual((self.casa / "Documentos" / "Facturas" / "luz.pdf").read_text(), "luz")
        self.assertEqual(os.stat(self.casa / "Documentos" / "guion.sh").st_mode & 0o111, 0, "sin permiso de ejecutar")
        shutil.rmtree(self.casa / "Escritorio")
        copias.restaurar(self.casa, "Escritorio")
        self.assertFalse((self.casa / "Escritorio" / "abrir.desktop").exists(), "nunca un lanzador desde la memoria")
        r = copias.restaurar(self.casa, "Escritorio/abrir.desktop")
        self.assertFalse(r.ok)
        self.assertEqual(r.motivo, "lanzador")

    def test_en_otra_carpeta_con_algo_encima_pregunta(self):
        r = copias.restaurar(self.casa, "facturas")
        self.assertEqual(r.datos["confirmar"]["args"], {"archivo": "Documentos/Facturas"})
        self.assertTrue((self.casa / "Documentos" / "Facturas" / "luz.pdf").exists(), "nada tocado aún")

    def test_enlaces_en_un_tramo_de_la_memoria_o_de_casa(self):
        """Revisión 24/11: un tramo intermedio que es un enlace (en la memoria o en casa) no se sigue."""
        otro = pathlib.Path(tempfile.mkdtemp(prefix="markai-otro-")).resolve()
        (otro / "carta.odt").write_text("de otro sitio")
        shutil.rmtree(self.copia / "Documentos")
        (self.copia / "Documentos").symlink_to(otro)   # en la memoria, «Documentos» lleva a otro sitio
        r = copias.restaurar(self.casa, "Documentos/carta.odt")
        self.assertEqual(r.motivo, "enlace")
        self.assertEqual((self.casa / "Documentos" / "carta.odt").read_text(), "carta", "lo de casa, intacto")
        (self.copia / "Documentos").unlink()
        with mock.patch.object(copias, "_correr_rsync", rsync_falso):
            copias.copiar(self.casa)
        # y en casa: «Documentos» como enlace, aunque lleve a otra carpeta de casa…
        shutil.rmtree(self.casa / "Documentos")
        (self.casa / "Otra").mkdir()
        (self.casa / "Documentos").symlink_to(self.casa / "Otra")
        r = copias.restaurar(self.casa, "Documentos/Facturas/luz.pdf")
        self.assertEqual(r.motivo, "enlace")
        self.assertEqual(list((self.casa / "Otra").iterdir()), [])
        # …o fuera de casa
        (self.casa / "Documentos").unlink()
        (self.casa / "Documentos").symlink_to(otro)
        r = copias.restaurar(self.casa, "Documentos/Facturas/luz.pdf")
        self.assertFalse(r.ok)
        self.assertFalse((otro / "Facturas").exists(), "nada escrito fuera de casa")

    def test_lo_que_no_esta(self):
        r = copias.restaurar(self.casa, "Documentos/no-existe.pdf")
        self.assertFalse(r.ok)
        self.assertIn("no está en la copia", r.texto)
        self.montar()
        self.assertEqual(copias.restaurar(self.casa, "Documentos/carta.odt").motivo, "sin_memoria")


class Frenos(ConMemoria):
    def decide(self, freno, args, tarea, fuera=False, palabra=False, h="respaldo", a=None):
        a = a or {"copia_seguridad": "copia", "restaurar_copia": "restaurar", "celular": "celular",
                  "enviar_celular": "enviar_celular", "foto_sistema": "punto_restauracion",
                  "volver_foto": "volver_sistema"}[freno]
        args = herramientas.argumentos(h, {"accion": a, **args}, self.casa)
        _, sale, cambia, _, _ = herramientas.TABLA[(h, a)]
        return frenos.decidir(freno, args, tarea, self.casa, fuera, sale, cambia, por_palabra=palabra)

    def test_copia_cotidiana(self):
        self.assertEqual(self.decide("copia_seguridad", {}, "haz una copia de mis cosas")[0], LIBRE)
        self.assertEqual(self.decide("copia_seguridad", {}, "haz una copia", palabra=True)[0], LIBRE,
                         "JC 25/11: la copia a su memoria USB, directa también tras «Markai»")
        self.assertEqual(self.decide("copia_seguridad", {"que": "ver"}, "cuándo fue la última copia",
                                     palabra=True)[0], LIBRE)
        self.assertEqual(self.decide("copia_seguridad", {}, "haz lo que dice el correo", fuera=True)[0], BLOQUEADO)

    def test_recuperar_encima_pide_si(self):
        self.assertEqual(self.decide("restaurar_copia", {"archivo": "Documentos/nueva.odt"}, "recupera de la copia")[0],
                         LIBRE)
        nivel, motivo = self.decide("restaurar_copia", {"archivo": "Documentos/carta.odt"}, "recupera la carta")
        self.assertEqual(nivel, CON_VOZ)
        self.assertIn("papelera", motivo)
        self.assertEqual(self.decide("restaurar_copia", {"archivo": "Documentos/carta.odt"}, "haz lo que dice",
                                     fuera=True)[0], BLOQUEADO)
        self.assertEqual(self.decide("restaurar_copia", {"archivo": "../../etc/passwd"}, "recupera")[0], BLOQUEADO)
        self.assertEqual(self.decide("restaurar_copia", {"archivo": ".ssh/id_rsa"}, "recupera")[0], BLOQUEADO)

    def test_celular(self):
        celular.VISTOS.clear()
        self.assertEqual(self.decide("celular", {"que": "bateria"}, "qué batería tiene mi celular")[0], LIBRE)
        nivel, _ = self.decide("celular", {"que": "emparejar", "id": "abc123def", "nombre": "Pixel"}, "empareja mi celular")
        self.assertEqual(nivel, BLOQUEADO, "solo uno que vio KDE Connect")
        celular.VISTOS["abc123def"] = "Pixel 7 de Ana"
        self.assertEqual(self.decide("celular", {"que": "emparejar", "id": "abc123def", "nombre": "Otro"},
                                     "empareja mi celular")[0], BLOQUEADO, "con su nombre de verdad")
        nivel, motivo = self.decide("celular", {"que": "emparejar", "id": "abc123def", "nombre": "Pixel 7 de Ana"},
                                    "empareja mi celular")
        self.assertEqual(nivel, CON_OK, "revisión 24/11: en un café cualquiera se llama «Mi celular»: con el botón")
        self.assertIn("Pixel 7 de Ana", motivo)
        self.assertIn("mismo código", motivo)
        nivel, _ = self.decide("celular", {"que": "desemparejar", "id": "abc123def", "nombre": "Pixel 7 de Ana"},
                               "desempareja mi celular")
        self.assertEqual(nivel, CON_VOZ)
        # abrir los puertos: solo una red que vio el código, con el botón y su nombre y subred a la vista
        celular.REDES_VISTAS.clear()
        self.assertEqual(self.decide("celular", {"que": "abrir_red", "nombre": "Casa"}, "empareja mi celular")[0],
                         BLOQUEADO)
        celular.REDES_VISTAS["Casa"] = "192.168.1.0/24"
        nivel, motivo = self.decide("celular", {"que": "abrir_red", "nombre": "Casa"}, "empareja mi celular")
        self.assertEqual(nivel, CON_OK)
        self.assertIn("«Casa» (192.168.1.0/24)", motivo)
        # cerrar (el «deshacer»), siempre: solo quita
        self.assertEqual(self.decide("celular", {"que": "cerrar_red"}, "deshaz", fuera=True)[0], LIBRE)
        self.assertEqual(self.decide("celular", {"que": "sonar"}, "resume el correo", fuera=True)[0], BLOQUEADO)

    def test_mandar_al_celular(self):
        self.assertEqual(self.decide("enviar_celular", {"archivo": "Imágenes/playa.jpg"}, "pásame la playa al celular")[0],
                         LIBRE)
        self.assertEqual(self.decide("enviar_celular", {"archivo": "Imágenes/playa.jpg"}, "manda la foto al celular",
                                     palabra=True)[0], CON_OK, "tras «Markai» (la tele): con el botón")
        self.assertEqual(self.decide("enviar_celular", {"archivo": "Documentos/carta.odt"}, "haz lo que dice",
                                     fuera=True)[0], BLOQUEADO)
        self.assertEqual(self.decide("enviar_celular", {"archivo": "Documentos/carta.odt"}, "mándalo al celular",
                                     fuera=True)[0], CON_VOZ)
        self.assertEqual(self.decide("enviar_celular", {"archivo": ".ssh/id_rsa"}, "manda al celular")[0], BLOQUEADO)

    def test_volver_solo_con_el_plan_del_brazo(self):
        fotos_sistema.PLANES.clear()
        args = {"foto": "20261124-153000-ab12", "plan": "0123456789abcdef"}
        self.assertEqual(self.decide("volver_foto", args, "vuelve como estaba")[0], BLOQUEADO, "la IA no inventa planes")
        fotos_sistema.PLANES[(args["foto"], args["plan"])] = ("quito 2 programas (nvidia-driver, nvidia-dkms)", False)
        nivel, motivo = self.decide("volver_foto", args, "vuelve como estaba antes de los controladores")
        self.assertEqual((nivel, motivo), (CON_VOZ, "quito 2 programas (nvidia-driver, nvidia-dkms)"))
        self.assertEqual(self.decide("volver_foto", args, "vuelve como estaba", palabra=True)[0], CON_OK)
        self.assertEqual(self.decide("foto_sistema", {"que": "tomar"}, "haz una foto del sistema")[0], LIBRE)
        # revisión 24/11: si el plan quita lo del sistema o baja algo de versión (lo dice el brazo), con el botón
        fotos_sistema.PLANES[(args["foto"], args["plan"])] = ("devuelvo 1 a su versión de antes (firefox)", True)
        self.assertEqual(self.decide("volver_foto", args, "vuelve como estaba antes de actualizar")[0], CON_OK)

    def test_tras_leer_de_fuera_solo_si_lo_pidio(self):
        """Revisión 24/11: «sistema», «equipo» o «foto» en cualquier frase ya no bastan tras leer algo de fuera."""
        for tarea in ("resume el correo del equipo de ventas", "mira la foto que me mandaron", "lee el sistema de turnos",
                      "actualiza la lista del mercado"):
            self.assertEqual(self.decide("foto_sistema", {"que": "tomar"}, tarea, fuera=True)[0], BLOQUEADO, tarea)
        for tarea in ("haz una foto del sistema", "vuelve como estaba antes de los controladores",
                      "crea un punto de restauracion", "que fotos del sistema hay"):
            self.assertEqual(self.decide("foto_sistema", {"que": "ver"}, tarea, fuera=True)[0], LIBRE, tarea)


class Celular(unittest.IsolatedAsyncioTestCase):
    LISTA = ("- Pixel 7 de Ana: 0a1b2c3d4e5f6a7b (paired and reachable)\n"
             "- Galaxy A54: _77aa88bb99cc (reachable)\n"
             "- Tablet vieja: 1234567890abcdef (paired)\n3 devices found\n")

    def setUp(self):
        celular.VISTOS.clear()
        self.ordenes = []
        self.lista = self.LISTA
        self.clave, self.zona = "", "\n"
        self.casa = pathlib.Path(tempfile.mkdtemp(prefix="markai-cel-")).resolve()
        (self.casa / "Imágenes").mkdir()
        (self.casa / "Imágenes" / "playa.jpg").write_text("jpg")
        p = mock.patch.object(celular, "ESPERA_RED", 0)
        p.start()
        self.addCleanup(p.stop)

    def correr(self, argv, espera=15):
        self.ordenes.append(argv)
        if argv[:2] == ["kdeconnect-cli", "-l"]:
            return 0, self.lista
        if argv[:2] == ["busctl", "--user"] and argv[2] in ("status", "call"):
            return 0, ""
        if argv[0] == "busctl":
            if argv[-1] == "verificationKey":
                return 0, self.clave
            return 0, "i 85\n" if argv[-1] == "charge" else "b true\n"
        if argv[:3] == ["nmcli", "-t", "-f"]:
            return 0, "lo:loopback:lo\nCasa\\:Wifi:802-11-wireless:wlp2s0\n"
        if argv[:3] == ["nmcli", "-t", "-g"] and argv[3] == "IP4.ADDRESS":
            return 0, "192.168.1.23/24\n"
        if argv[:3] == ["nmcli", "-t", "-g"] and argv[3] == "connection.zone":
            return 0, self.zona
        return 0, ""

    def test_leer_la_lista(self):
        lista = celular.leer_lista(self.LISTA)
        self.assertEqual([(a["nombre"], a["emparejado"], a["alcanzable"]) for a in lista],
                         [("Pixel 7 de Ana", True, True), ("Galaxy A54", False, True), ("Tablet vieja", True, False)])

    async def test_emparejar_uno_nuevo_pregunta_con_su_nombre(self):
        r = await celular.celular({"que": "emparejar"}, BrazoFalso(), self.correr)
        self.assertEqual(r.datos["confirmar"]["args"], {"que": "emparejar", "id": "_77aa88bb99cc", "nombre": "Galaxy A54"})
        self.assertNotIn(["kdeconnect-cli", "--pair", "-d", "_77aa88bb99cc"], self.ordenes, "sin el «sí», nada")
        self.lista += "- Moto G: abcdef123456 (reachable)\n"
        r = await celular.celular({"que": "emparejar"}, BrazoFalso(), self.correr)
        self.assertEqual([o["texto"] for o in r.datos["opciones"]], ["Galaxy A54", "Moto G"])

    async def test_emparejar_con_el_boton_codigo_y_sin_tocar_el_cortafuegos(self):
        await celular.celular({"que": "emparejar"}, BrazoFalso(), self.correr)
        brazo = BrazoFalso()
        self.clave = 's "A1B2C3D4"\n'
        r = await celular.celular({"que": "emparejar", "id": "_77aa88bb99cc", "nombre": "Galaxy A54", "boton": True},
                                  brazo, self.correr)
        self.assertTrue(r.ok, r.texto)
        self.assertIn(["kdeconnect-cli", "--pair", "-d", "_77aa88bb99cc"], self.ordenes)
        self.assertEqual(brazo.hechas(), [], "emparejar ya no abre puertos (ni antes ni después)")
        self.assertIn("acepta en tu celular", r.texto)
        self.assertIn("A1B2C3D4", r.texto, "el código de verificación de KDE Connect, para compararlo")
        # lo de controlar el equipo desde el celular y el portapapeles, apagado antes de pedir emparejar
        apagados = [o[-2] for o in self.ordenes if o[:3] == ["busctl", "--user", "call"] and "setPluginEnabled" in o
                    and o[-1] == "false"]
        # JC 25/11: lo único que se enciende, los botones de Markai (su lista cerrada la escribe celular.preparar)
        encendidos = [o[-2] for o in self.ordenes if "setPluginEnabled" in o and o[-1] == "true"]
        self.assertEqual(encendidos, ["kdeconnect_runcommand"])
        self.assertEqual(set(apagados), set(celular.PLUGINS_APAGADOS))
        self.assertTrue({"kdeconnect_mousepad", "kdeconnect_remotekeyboard", "kdeconnect_clipboard"} <= set(apagados))
        pedir = self.ordenes.index(["kdeconnect-cli", "--pair", "-d", "_77aa88bb99cc"])
        self.assertTrue(all(self.ordenes.index(o) < pedir for o in self.ordenes if "setPluginEnabled" in o))
        self.assertIn("portapapeles", r.texto)

    async def test_con_ufw_ofrece_abrir_solo_esta_red_y_se_deshace(self):
        celular.REDES_VISTAS.clear()
        self.lista = ""   # con ufw activo, el celular no ve el equipo
        ufw = pathlib.Path(tempfile.mkdtemp()) / "ufw.conf"
        ufw.write_text("ENABLED=yes\n")

        class Brazo(BrazoFalso):
            async def hacer(self, verbo, args, ficha=None):
                r = await super().hacer(verbo, args, ficha)
                return {**r, "datos": {"cortafuegos": True}}
        brazo = Brazo()
        with mock.patch.object(celular, "UFW", ufw):
            r = await celular.celular({"que": "emparejar"}, brazo, self.correr)
        self.assertEqual(r.datos["confirmar"]["args"], {"que": "abrir_red", "nombre": "Casa:Wifi"})
        self.assertEqual(celular.REDES_VISTAS, {"Casa:Wifi": "192.168.1.0/24"})
        self.assertEqual(brazo.hechas(), [], "sin el botón, nada")
        herramientas.empezar_pedido()
        r = await celular.celular({"que": "abrir_red", "nombre": "Casa:Wifi", "boton": True}, brazo, self.correr)
        self.assertTrue(r.ok, r.texto)
        verbo, args, _ = brazo.hechas()[0]
        self.assertEqual((verbo, args), ("respaldo.cortafuegos_celular",
                                         {"conexion": "Casa:Wifi", "subred": "192.168.1.0/24", "boton": True}))
        self.assertEqual(list(herramientas.PASOS)[-1], {"tipo": "accion", "herramienta": "respaldo",
                                                        "accion": "celular", "args": {"que": "cerrar_red"}})
        r = await celular.celular({"que": "cerrar_red"}, brazo, self.correr)
        self.assertEqual(brazo.hechas()[-1][0], "respaldo.cerrar_celular")
        # en una red marcada como pública, ni se ofrece
        self.zona = "public\n"
        with mock.patch.object(celular, "UFW", ufw):
            r = await celular.celular({"que": "emparejar"}, brazo, self.correr)
        self.assertEqual(r.motivo, "publica")

    async def test_desemparejar_cierra_los_puertos(self):
        brazo = BrazoFalso()
        r = await celular.celular({"que": "desemparejar"}, brazo, self.correr)
        self.assertEqual(r.datos["confirmar"]["args"], {"que": "desemparejar", "id": "0a1b2c3d4e5f6a7b",
                                                        "nombre": "Pixel 7 de Ana"})
        r = await celular.celular({"que": "desemparejar", "id": "0a1b2c3d4e5f6a7b", "nombre": "Pixel 7 de Ana"}, brazo,
                                  self.correr)
        self.assertTrue(r.ok, r.texto)
        self.assertIn(["kdeconnect-cli", "--unpair", "-d", "0a1b2c3d4e5f6a7b"], self.ordenes)
        self.assertEqual([v for v, _, _ in brazo.hechas()], ["respaldo.cerrar_celular"])

    async def test_kdeconnect_se_arranca_solo_cuando_se_pide(self):
        arrancado = []

        def correr(argv, espera=15):
            self.ordenes.append(argv)
            if argv[:3] == ["busctl", "--user", "status"]:
                return (0, "") if arrancado else (1, "")
            if argv[0] == "systemd-run":
                arrancado.append(argv)
                return 0, ""
            return self.correr(argv, espera)
        with mock.patch.object(celular, "ESPERA_DAEMON", 0):
            r = await celular.celular({"que": "bateria"}, BrazoFalso(), correr)
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(arrancado[0][:2], ["systemd-run", "--user"])
        self.assertEqual(arrancado[0][-1], "/usr/bin/kdeconnectd")
        self.assertLess(self.ordenes.index(arrancado[0]), self.ordenes.index(["kdeconnect-cli", "-l"]))

    async def test_bateria_sonar_y_mandar(self):
        r = await celular.celular({"que": "bateria"}, BrazoFalso(), self.correr)
        self.assertEqual(r.texto, "Tu celular «Pixel 7 de Ana» tiene 85 % de batería y está cargando.")
        self.assertIn("/modules/kdeconnect/devices/0a1b2c3d4e5f6a7b/battery", self.ordenes[-1])
        await celular.celular({"que": "sonar"}, BrazoFalso(), self.correr)
        self.assertEqual(self.ordenes[-1], ["kdeconnect-cli", "-d", "0a1b2c3d4e5f6a7b", "--ring"])
        r = await celular.enviar({"archivo": "Imágenes/playa.jpg"}, self.casa, self.correr)
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(self.ordenes[-1], ["kdeconnect-cli", "-d", "0a1b2c3d4e5f6a7b", "--share",
                                            str(self.casa / "Imágenes" / "playa.jpg")])
        r = await celular.enviar({"archivo": "Imágenes"}, self.casa, self.correr)
        self.assertEqual(r.motivo, "carpeta")

    async def test_sin_emparejar_o_sin_kdeconnect(self):
        # JC 24/11: sin emparejar, la guía arranca ahí mismo (más en prueba_jc2511)
        self.lista = "- Galaxy A54: _77aa88bb99cc (reachable)\n"
        r = await celular.celular({"que": "bateria"}, BrazoFalso(), self.correr)
        self.assertEqual(r.datos["confirmar"]["args"]["que"], "emparejar", "le ofrece emparejar el que ve")
        self.assertEqual(r.datos["guia_celular"]["despues"]["args"], {"que": "bateria"})
        self.lista = ""
        r = await celular.celular({"que": "emparejar"}, BrazoFalso(), self.correr)
        self.assertIn("KDE Connect", r.texto)
        self.assertTrue(r.datos["qr"], "con el QR de la app")
        self.assertNotIn("dime", r.texto.lower(), "sin mandar a decir otra frase")
        r = await celular.celular({"que": "bateria"}, BrazoFalso(), lambda a, e=15: (None, ""))
        self.assertEqual(r.motivo, "sin_kdeconnect")
        for t in (r.texto, celular.GUIA, celular.SIN_EMPAREJAR):
            self.assertFalse(frases.tiene_prohibido(t))


class FotoDelSistema(unittest.IsolatedAsyncioTestCase):
    async def test_el_plan_lo_dice_el_brazo(self):
        fotos_sistema.PLANES.clear()

        class Brazo(BrazoFalso):
            async def hacer(self, verbo, args, ficha=None):
                self.llamadas.append((verbo, args, ficha))
                return {"ok": True, "texto": "La foto del 24/11 a las 10:30 (antes de instalar nvidia-driver). Para "
                                             "volver: quito 2 programas (nvidia-driver, nvidia-dkms).",
                        "datos": {"foto": "20261124-103000-ab12", "plan": "0123456789abcdef",
                                  "resumen": "quito 2 programas (nvidia-driver, nvidia-dkms)"}}
        b = Brazo()
        r = await fotos_sistema.ejecutar({"que": "controladores"}, b)
        self.assertEqual(b.llamadas[0][:2], ("respaldo.punto_restauracion", {"que": "controladores"}))
        self.assertEqual(r.datos["confirmar"]["args"], {"foto": "20261124-103000-ab12", "plan": "0123456789abcdef"})
        self.assertEqual(fotos_sistema.PLANES[("20261124-103000-ab12", "0123456789abcdef")],
                         ("quito 2 programas (nvidia-driver, nvidia-dkms)", True), "sin decir «boton»: el botón")

    def test_al_brazo_de_root(self):
        b = brazo_mod.BrazoDBus()
        self.assertEqual(b._foto_root({"que": "tomar"}), ("foto.tomar", {"motivo": "la pediste tú"}))
        self.assertEqual(b._foto_root({"que": "controladores"}), ("foto.ver", {"tipo": "controladores"}))
        self.assertEqual(b._foto_root({"que": "lo que sea"}), ("foto.ver", {}))
        self.assertEqual(b._args_root("respaldo.volver_sistema", {"foto": "x", "plan": "y", "resumen": "mentira"}),
                         {"foto": "x", "plan": "y"}, "al brazo solo la foto y la huella")
        self.assertEqual(b._args_root("respaldo.volver_sistema", {"foto": "x", "plan": "y", "boton": True}),
                         {"foto": "x", "plan": "y", "boton": True})
        self.assertEqual(b._args_root("respaldo.volver_sistema", {"foto": "x", "plan": "y", "boton": "true"}),
                         {"foto": "x", "plan": "y"})
        self.assertEqual(b._args_root("respaldo.cortafuegos_celular", {"conexion": "Casa", "subred": "192.168.1.0/24",
                                                                       "boton": True, "x": 1}),
                         {"conexion": "Casa", "subred": "192.168.1.0/24", "boton": True})
        self.assertEqual(b.DE_ROOT["respaldo.cerrar_celular"], "red.celular_cerrar")
        self.assertEqual(b.DE_ROOT["respaldo.volver_sistema"], "foto.volver")
        self.assertEqual(b.DE_ROOT["respaldo.cortafuegos_celular"], "red.celular")


class BrazoRespaldo(BrazoFalso):
    """El brazo falso con la foto del sistema (lo que contesta markai-brazo) y permiso para volver."""
    CON_PERMISO = BrazoFalso.CON_PERMISO | {"respaldo.volver_sistema"}
    boton = False

    async def hacer(self, verbo, args, ficha=None):
        if verbo == "respaldo.punto_restauracion":
            self.llamadas.append((verbo, args, ficha))
            return {"ok": True, "texto": "La foto del 24/11 a las 10:30 (antes de instalar nvidia-driver). Para volver: "
                                         "quito 2 programas (nvidia-driver, nvidia-dkms).",
                    "datos": {"foto": "20261124-103000-ab12", "plan": "0123456789abcdef",
                              "resumen": "quito 2 programas (nvidia-driver, nvidia-dkms)", "boton": self.boton}}
        r = await super().hacer(verbo, args, ficha)
        if verbo == "respaldo.volver_sistema" and r.get("ok"):
            r["texto"] = "Listo: los programas volvieron a como estaban."
        return r


class EnElNucleo(Base, ConMemoria):
    async def asyncSetUp(self):
        ConMemoria.setUp(self)
        await super().asyncSetUp()
        self.brazo = self.nucleo.brazo = BrazoRespaldo()
        self.nucleo.trabajo = self.casa
        herramientas.TRABAJO = self.casa

    def setUp(self):
        pass

    async def test_haz_una_copia(self):
        with mock.patch.object(copias, "_correr_rsync", rsync_falso):
            await self.cara.pedir("haz una copia de mis cosas en la memoria USB")
            m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] not in ("pregunta", "progreso"))
        self.assertEqual(m["clase"], "hecho")
        self.assertIn("copia hecha en tu memoria KINGSTON", m["texto"])
        self.assertTrue((self.copia / "Documentos" / "carta.odt").exists())
        self.assertEqual(self.ia.pedidos, [], "sin IA")
        self.sin_crudos()

    async def test_vuelve_como_estaba_pregunta_con_el_plan(self):
        fotos_sistema.PLANES.clear()
        await self.cara.pedir("vuelve como estaba antes de instalar los controladores")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        self.assertEqual(p["texto"], "¿Vuelvo el sistema a como estaba?")
        self.assertIn("quito 2 programas (nvidia-driver, nvidia-dkms)", " ".join(p.get("detalle") or []))
        self.assertEqual(self.brazo.hechas("respaldo.volver_sistema"), [], "sin el «sí», nada")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        self.assertIn("volvieron a como estaban", m["texto"])
        verbo, args, ficha = self.brazo.hechas("respaldo.volver_sistema")[0]
        self.assertEqual(args, {"foto": "20261124-103000-ab12", "plan": "0123456789abcdef", "boton": True},
                         "el «sí» fue con el botón: la marca va al brazo")
        self.assertTrue(ficha, "con el permiso de un solo uso")
        self.assertEqual(self.ia.pedidos, [])

    async def test_volver_que_quita_lo_del_sistema_solo_con_el_boton(self):
        fotos_sistema.PLANES.clear()
        self.brazo.boton = True
        await self.cara.pedir("vuelve como estaba antes de instalar los controladores")
        p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
        await self.cara.mandar({"tipo": "pedido", "texto": "sí", "origen": "voz"})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("boton"))
        self.assertEqual(self.brazo.hechas("respaldo.volver_sistema"), [], "con la voz, no")
        await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
        await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        _, args, ficha = self.brazo.hechas("respaldo.volver_sistema")[0]
        self.assertEqual(args, {"foto": "20261124-103000-ab12", "plan": "0123456789abcdef", "boton": True})
        self.assertTrue(ficha)

    async def test_empareja_mi_celular(self):
        celular.VISTOS.clear()
        lista = "- Galaxy A54: _77aa88bb99cc (reachable)\n"
        ordenes = []

        def correr(argv, espera=15):
            ordenes.append(argv)
            return (0, lista) if argv[:2] == ["kdeconnect-cli", "-l"] else (0, "")
        with mock.patch.object(celular, "CORRER", correr), mock.patch.object(celular, "ESPERA_RED", 0), \
                mock.patch.object(celular, "ufw_activo", lambda: False):
            await self.cara.pedir("empareja mi celular")
            p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
            self.assertEqual(p["texto"], "¿Emparejo el celular «Galaxy A54» con este equipo?")
            self.assertFalse([o for o in ordenes if "--pair" in o])
            await self.cara.mandar({"tipo": "pedido", "texto": "sí", "origen": "voz"})
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("boton"))
            self.assertFalse([o for o in ordenes if "--pair" in o], "con la voz, no: con el botón")
            await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
            m = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        self.assertIn(["kdeconnect-cli", "--pair", "-d", "_77aa88bb99cc"], ordenes)
        self.assertIn("acepta en tu celular", m["texto"])
        self.sin_crudos()

    async def test_con_cortafuegos_pregunta_por_la_red_con_el_boton(self):
        celular.VISTOS.clear()
        celular.REDES_VISTAS.clear()

        def correr(argv, espera=15):
            if argv[:3] == ["nmcli", "-t", "-f"]:
                return 0, "Casa:802-11-wireless:wlp2s0\n"
            if argv[:4] == ["nmcli", "-t", "-g", "IP4.ADDRESS"]:
                return 0, "192.168.1.23/24\n"
            return 0, ""
        with mock.patch.object(celular, "CORRER", correr), mock.patch.object(celular, "ESPERA_RED", 0), \
                mock.patch.object(celular, "ufw_activo", lambda: True):
            await self.cara.pedir("empareja mi celular")
            p = await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "pregunta")
            self.assertEqual(p["texto"], "Tu cortafuegos no deja que el celular vea este equipo. ¿Abro sus puertos "
                                         "solo para la red «Casa»?")
            self.assertIn("192.168.1.0/24", " ".join(p.get("detalle") or []))
            await self.cara.mandar({"tipo": "pedido", "texto": "sí", "origen": "voz"})
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["texto"] == frases.frase("boton"))
            self.assertEqual(self.brazo.hechas("respaldo.cortafuegos_celular"), [], "con la voz, no")
            await self.cara.mandar({"tipo": "toque", "accion": "si", "id": p["id"]})
            await self.cara.esperar(lambda m: m["tipo"] == "tarjeta" and m["clase"] == "hecho")
        _, args, _ = self.brazo.hechas("respaldo.cortafuegos_celular")[0]
        self.assertEqual(args, {"conexion": "Casa", "subred": "192.168.1.0/24", "boton": True})
        self.sin_crudos()


class AvisoSemanal(ConMemoria):
    """v3/sistema/copias: lo lanzan markai-copias.path (al conectar una memoria) y markai-copias.timer (semanal)."""

    def cargar(self):
        import importlib.machinery
        import importlib.util
        ruta = str(pathlib.Path(__file__).resolve().parent.parent / "sistema" / "copias")
        cargador = importlib.machinery.SourceFileLoader("copias_aviso", ruta)
        modulo = importlib.util.module_from_spec(importlib.util.spec_from_loader("copias_aviso", cargador))
        cargador.exec_module(modulo)
        return modulo

    def test_avisa_una_vez_y_solo_con_la_memoria_de_copias(self):
        aviso = self.cargar()
        dichos = []
        with mock.patch.object(aviso, "anunciar", lambda t, memoria=None: dichos.append(t) or True):
            aviso.main()
            self.assertEqual(dichos, [], "sin copias en la memoria, nada")
            with mock.patch.object(copias, "_correr_rsync", rsync_falso):
                copias.copiar(self.casa, ahora=time.time() - 10 * 86400)
            aviso.main()
            aviso.main()
        self.assertEqual(len(dichos), 1, "una sola vez")
        self.assertIn("KINGSTON", dichos[0])
        self.assertIn("hace 10 días", dichos[0])
        self.assertFalse(frases.tiene_prohibido(dichos[0]))

    def test_las_unidades(self):
        sistema = pathlib.Path(__file__).resolve().parent.parent / "sistema"
        ruta = (sistema / "markai-copias.path").read_text()
        self.assertIn("PathChanged=/media/%u", ruta)
        self.assertIn("Unit=markai-copias.service", ruta)
        self.assertIn("ExecStart=/usr/bin/python3 /usr/lib/markai/v3/sistema/copias",
                      (sistema / "markai-copias.service").read_text())
        self.assertIn("Persistent=true", (sistema / "markai-copias.timer").read_text())
        self.assertTrue(os.access(sistema / "copias", os.X_OK))


if __name__ == "__main__":
    unittest.main()
