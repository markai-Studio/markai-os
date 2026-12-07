# SPDX-License-Identifier: GPL-3.0-or-later
"""equipo · qué tarjeta de video usa la IA y qué IA se propone (python3 v3/sistema/prueba_ia.py)."""
import json
import pathlib
import sys
import re
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "nucleo"))
import equipo  # noqa: E402


class Tarjeta(unittest.TestCase):
    def test_elige_la_que_sirve(self):
        casos = {
            "Available devices:\n  (none)": None,
            # la HD 4000 del Asus (hasvk): su Vulkan nunca estuvo completo
            "Available devices:\n  Vulkan0: Intel(R) HD Graphics 4000 (IVB GT2) (2048 MiB, 2000 MiB free)": None,
            "Available devices:\n  Vulkan0: Intel(R) HD Graphics 4600 (HSW GT2) (2048 MiB, 2000 MiB free)": None,
            "Available devices:\n  Vulkan0: NVIDIA GeForce GTX 1050 (4096 MiB, 3900 MiB free)": "Vulkan0",
            # la dedicada antes que la integrada, aunque la integrada diga tener más memoria (es la del sistema)
            "Available devices:\n  Vulkan0: Intel(R) UHD Graphics 620 (KBL GT2) (3907 MiB, 3907 MiB free)\n"
            "  Vulkan1: NVIDIA GeForce MX150 (2048 MiB, 1990 MiB free)": "Vulkan1",
            "Available devices:\n  Vulkan0: llvmpipe (LLVM 20.1.2, 256 bits) (7900 MiB, 7900 MiB free)": None,
            "Available devices:\n  Vulkan0: NVIDIA GeForce GT 740M (1024 MiB, 990 MiB free)": None,  # no cabe
        }
        for listado, esperado in casos.items():
            with self.subTest(listado=listado.splitlines()[-1]):
                t = equipo.tarjeta_util(listado)
                self.assertEqual(t and t[0], esperado)

    def test_la_tarjeta_sube_la_ia(self):
        nivel = lambda *a: (equipo.proponer(*a) or (0, None))[1]
        self.assertEqual(nivel(7.6, 0, False, False), "básica")      # el Asus: 8 GB, sin AVX2, sin tarjeta útil
        self.assertEqual(nivel(7.6, 4, False, False), "media")       # 8 GB y una GTX 1050 de 4 GB
        self.assertEqual(nivel(7.6, 8, False, True), "alta")
        self.assertEqual(nivel(15.5, 0, False, True), "media")
        self.assertEqual(nivel(15.5, 0, False, False), "básica")     # sin AVX2 y sin tarjeta: la básica


def cargar_ia():
    """v3/sistema/ia (un programa sin .py) como módulo."""
    import importlib.machinery
    import importlib.util
    cargador = importlib.machinery.SourceFileLoader("ia_sistema", str(pathlib.Path(__file__).parent / "ia"))
    spec = importlib.util.spec_from_loader("ia_sistema", cargador)
    modulo = importlib.util.module_from_spec(spec)
    cargador.exec_module(modulo)
    return modulo


ia = cargar_ia()
RTX = "Available devices:\n  Vulkan0: NVIDIA GeForce RTX 3060 (12288 MiB, 11800 MiB free)\n"


class LoQueVeElServicio(unittest.TestCase):
    """Revisión 17/11: la IA que se propone tiene que ser la que el servicio puede mover (la tarjeta que ve él)."""

    def setUp(self):
        import tempfile
        from unittest import mock
        self.d = pathlib.Path(tempfile.mkdtemp(prefix="markai-tarjeta-"))
        self.motor = self.d / "llama-server"
        self.motor.write_text("")
        self.parches = [mock.patch.object(equipo, "MOTOR", str(self.motor)),
                        mock.patch.object(equipo, "IA_CONF", self.d / "ia.conf"),
                        mock.patch.object(equipo, "TARJETA_IA", self.d / "run" / "tarjeta.json"),
                        mock.patch.object(equipo.platform, "system", lambda: "Linux"),
                        mock.patch.object(equipo, "_salida", lambda orden: RTX),
                        mock.patch.object(ia, "CONF", self.d / "ia.conf"),
                        mock.patch.object(ia, "print", lambda *a, **k: None, create=True)]
        for p in self.parches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in self.parches])

    def test_sin_servicio_mira_como_el(self):
        self.assertEqual(equipo.tarjeta_grafica()["dispositivo"], "Vulkan0")

    def test_manda_lo_que_vio_el_servicio(self):
        (self.d / "run").mkdir()
        ia.aceleracion(None, "Available devices:\n")   # el servicio no vio ninguna: se apunta
        self.assertEqual(json.loads((self.d / "run" / "tarjeta.json").read_text()), {})
        self.assertIsNone(equipo.tarjeta_grafica(), "lo que el servicio no ve no sube la IA")
        self.assertEqual(equipo.proponer(15.5, 0, False, True)[1], "media", "16 GB sin tarjeta: por memoria")
        ia.aceleracion(None, RTX)
        self.assertEqual(equipo.tarjeta_grafica(), {"dispositivo": "Vulkan0", "nombre": "NVIDIA GeForce RTX 3060",
                                                    "memoria_gb": 12.0, "integrada": False})

    def test_gpu_no_elige_solo_por_memoria(self):
        (self.d / "ia.conf").write_text("MODELO=x\nGPU=no\n")
        self.assertIsNone(equipo.tarjeta_grafica())
        (self.d / "run").mkdir()
        self.assertEqual(ia.aceleracion(None, RTX), ["--device", "none"])
        self.assertEqual(json.loads((self.d / "run" / "tarjeta.json").read_text()), {})

    def test_sin_carpeta_del_servicio_no_escribe(self):
        ia.aceleracion(None, RTX)
        self.assertFalse((self.d / "run").exists())

    def test_la_unidad_ve_la_tarjeta(self):
        unidad = (pathlib.Path(__file__).parents[2] / "sistema" / "markai-ia.service").read_text()
        self.assertNotRegex(unidad, r"(?m)^PrivateDevices=yes")
        self.assertRegex(unidad, r"(?m)^SupplementaryGroups=.*\brender\b.*\bvideo\b")
        self.assertRegex(unidad, r"(?m)^RuntimeDirectory=markai-ia$")


class EstadoDeLaBajada(unittest.TestCase):
    """Revisión 17/11: el núcleo da por muerta una bajada sin noticias en 180 s; en las fases largas se late."""

    def setUp(self):
        import tempfile
        from unittest import mock
        self.d = pathlib.Path(tempfile.mkdtemp(prefix="markai-estado-"))
        self.parches = [mock.patch.object(equipo, "ESTADO_MEJORA", self.d / "estado.json"),
                        mock.patch.object(ia, "print", lambda *a, **k: None, create=True)]
        for p in self.parches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in self.parches])

    def leer(self):
        return json.loads((self.d / "estado.json").read_text())

    def test_late_mientras_dura(self):
        import time
        e = ia.Estado("Qwen3.5-2B-Q4_K_M")
        e.poner(fase="probando")
        primera = self.leer()["cuando"]
        e.latir(cada=0.05)
        time.sleep(0.3)
        e.parar()
        self.assertGreater(self.leer()["cuando"], primera)
        self.assertEqual(self.leer()["fase"], "probando")
        self.assertLessEqual(ia.LATIDO_S, 30)

    def test_la_huella_late(self):
        import tempfile
        latidos = []
        with tempfile.NamedTemporaryFile() as f:
            f.write(b"x" * (3 << 20))
            f.flush()
            ia.huella(f.name, latido=lambda: latidos.append(1))
        self.assertEqual(len(latidos), 3)

    def test_una_ia_desconocida_lo_apunta(self):
        with self.assertRaises(SystemExit):
            ia.mejorar("../../etc/passwd")
        self.assertEqual((self.leer()["fase"], self.leer()["motivo"]), ("fallo", "desconocida"))
        (self.d / "estado.json").unlink()
        with self.assertRaises(SystemExit):
            ia.bajar("enorme")
        self.assertEqual(self.leer()["fase"], "fallo")

    def test_si_no_carga_equipo_lo_apunta(self):
        import os
        import subprocess
        import tempfile
        vacia = tempfile.mkdtemp()
        guion = (f"import sys, runpy; sys.modules['equipo'] = None; sys.argv = ['ia', 'mejorar', 'x']\n"
                 f"runpy.run_path({str(pathlib.Path(__file__).parent / 'ia')!r}, run_name='__main__')")
        r = subprocess.run([sys.executable, "-I", "-c", guion], cwd=vacia, capture_output=True, text=True,
                           env={**os.environ, "MARKAI_IA_ESTADO": str(self.d / "estado.json")})
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.leer()["fase"], "fallo")

    def test_cancelar_no_se_corta_a_medias(self):
        """Tras el SIGTERM, volver a la de antes ya no se interrumpe; y la unidad espera lo bastante."""
        texto = (pathlib.Path(__file__).parent / "ia").read_text()
        bloque = texto.split("except Cancelada:", 1)[1].split("except Exception", 1)[0]
        self.assertIn("signal.SIG_IGN", bloque.split("reiniciar()")[0])
        verbos = (pathlib.Path(__file__).parents[1] / "brazo" / "verbos.py").read_text()
        self.assertIn('"TimeoutStopSec=360"', verbos)


class FormaDeLasIA(unittest.TestCase):
    def test_capas_comprobadas(self):
        """block_count de la cabecera de cada GGUF fijado (comprobado el 17/11/2026)."""
        self.assertEqual({k: v[0] for k, v in equipo.FORMA.items()},
                         {"Qwen3.6-35B-A3B-UD-IQ4_XS": 40, "Qwen3.5-35B-A3B-UD-IQ4_XS": 40, "Qwen3.5-9B-Q4_K_M": 32,
                          "Qwen3.5-4B-Q4_K_M": 32, "Qwen3.5-2B-Q4_K_M": 24})
        self.assertEqual(set(equipo.FORMA), set(equipo.ARCHIVOS))

    def test_equipo_es_el_mismo_en_los_dos_sitios(self):
        raiz = pathlib.Path(__file__).parents[2]
        self.assertEqual((raiz / "agente" / "equipo.py").read_bytes(), (raiz / "v3" / "nucleo" / "equipo.py").read_bytes())



class LlaveYDormir(unittest.TestCase):
    """Auditoría 22/11: llama-server con llave (una página web no puede usarlo) y que suelta la memoria sin pedidos."""

    def setUp(self):
        import tempfile
        from unittest import mock
        self.d = pathlib.Path(tempfile.mkdtemp(prefix="markai-llave-"))
        self.parches = [mock.patch.object(ia, "aceleracion", lambda modelo=None, listado=None: ["--device", "none"]),
                        mock.patch.object(ia, "LLAVE", self.d / "ia.llave")]
        for p in self.parches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in self.parches])

    def test_arranca_con_llave_cors_propio_y_duerme(self):
        (self.d / "ia.llave").write_text("x" * 64 + "\n")
        a = ia.argumentos_servidor("/m.gguf", {"MODELO": "/m.gguf"})
        self.assertEqual(a[a.index("--api-key-file") + 1], str(self.d / "ia.llave"))
        self.assertEqual(a[a.index("--cors-origins") + 1], "http://127.0.0.1:8090", "ninguna web de fuera")
        self.assertEqual(a[a.index("--sleep-idle-seconds") + 1], "600")
        self.assertIn("--slot-save-path", a, "lo ya leído sigue en el disco: despertar sale barato")
        self.assertNotIn("--api-key", a, "la llave nunca en la línea de órdenes (la vería cualquiera en ps)")
        self.assertNotIn("--sleep-idle-seconds", ia.argumentos_servidor("/m.gguf", {"DORMIR": "no"}))

    def test_en_el_procesador_lotes_pequenos_para_poder_parar(self):
        """Asus 24/11: con lotes de 2.048 tokens, «para» tardaba ~100 s en soltar el motor (solo corta entre lotes)."""
        (self.d / "ia.llave").write_text("x" * 64 + "\n")
        a = ia.argumentos_servidor("/m.gguf", {"MODELO": "/m.gguf"})
        self.assertLessEqual(int(a[a.index("-b") + 1]), 256)
        self.assertLessEqual(int(a[a.index("-ub") + 1]), 256)
        from unittest import mock
        with mock.patch.object(ia, "aceleracion", lambda modelo=None, listado=None: ["--device", "Vulkan0", "-ngl", "99"]):
            a = ia.argumentos_servidor("/m.gguf", {"MODELO": "/m.gguf"})
        self.assertNotIn("-b", a, "con tarjeta de video, los lotes de siempre")

    def test_lo_ya_leido_en_memoria_con_tope(self):
        """Asus 25/11: sin tope, llama-server guardaba en memoria hasta 8 GB de lo ya leído (el equipo tiene 8)."""
        (self.d / "ia.llave").write_text("x" * 64 + "\n")
        a = ia.argumentos_servidor("/m.gguf", {"MODELO": "/m.gguf"})
        self.assertLessEqual(int(a[a.index("--cache-ram") + 1]), 1024)
        self.assertGreater(int(a[a.index("--cache-ram") + 1]), 0, "apagado del todo, la conversación se relee entera")

    def test_sin_llave_no_arranca(self):
        with self.assertRaises(SystemExit):
            ia.argumentos_servidor("/m.gguf", {})

    def test_crea_la_llave_una_vez_y_mete_a_las_personas(self):
        from unittest import mock
        grupo = mock.Mock(gr_gid=4242, gr_mem=["ana"])
        ordenes, dueños = [], []
        with mock.patch.object(ia.grp, "getgrnam", lambda n: grupo), \
                mock.patch.object(ia.grp, "getgrgid", lambda g: grupo), \
                mock.patch.object(ia.os, "chown", lambda r, u, g: dueños.append((u, g))), \
                mock.patch.object(ia.subprocess, "run", lambda orden, **k: ordenes.append(orden)):
            ruta = ia.llave(personas=["ana", "invitado"])
            primera = ruta.read_text()
            ia.llave(personas=[])
        self.assertRegex(primera, r"^[0-9a-f]{64}\n$")
        self.assertEqual(ruta.read_text(), primera, "una por equipo: no cambia en cada arranque")
        self.assertEqual(ruta.stat().st_mode & 0o777, 0o640)
        self.assertEqual(dueños[-1], (0, 4242), "root:markai-llave-ia")
        self.assertEqual(ordenes, [["usermod", "-aG", "markai-llave-ia", "invitado"]], "solo quien faltaba")

    def test_la_unidad_crea_la_llave_y_la_lee_por_el_grupo(self):
        unidad = (pathlib.Path(__file__).parents[2] / "sistema" / "markai-ia.service").read_text()
        self.assertIn("ExecStartPre=+/usr/bin/python3 /usr/lib/markai/ia llave", unidad)
        self.assertRegex(unidad, r"(?m)^SupplementaryGroups=.*\bmarkai-llave-ia\b")

    def test_ningun_grupo_se_llama_como_un_usuario_dinamico(self):
        """Asus 23/11: el grupo «markai-ia» se llamaba igual que el usuario dinámico de markai-ia.service. Con la IA
        encendida getent lo veía, no se creó el de verdad y tras reiniciar la IA no arrancaba (216/GROUP); si existe
        de verdad, DynamicUser falla (217/USER). Ningún grupo pedido puede llamarse como una unidad con DynamicUser."""
        raiz = pathlib.Path(__file__).parents[2]
        unidades = [u for d in ("sistema", "v3") for u in (raiz / d).glob("**/*.service")]
        dinamicos = {u.name.removesuffix(".service") for u in unidades if "DynamicUser=yes" in u.read_text()
                     and not re.search(r"(?m)^User=", u.read_text())}
        self.assertIn("markai-ia", dinamicos)
        for u in unidades:
            for linea in re.findall(r"(?m)^SupplementaryGroups=(.*)$", u.read_text()):
                self.assertFalse(set(linea.split()) & dinamicos, f"{u.name}: {linea}")
        for f in ("sistema/montar-sistema.sh", "sistema/actualizacion/plantilla.sh"):
            texto = (raiz / f).read_text()
            self.assertIn("<<<'g markai-llave-ia -'", texto, f"{f}: systemd-sysusers lo recrea en cada arranque")
            self.assertIn("groupdel markai-ia", texto, f"{f}: fuera el grupo viejo que choca")
        self.assertEqual(ia.GRUPO, "markai-llave-ia")

    def test_la_prueba_de_la_ia_nueva_lleva_la_llave(self):
        (self.d / "ia.llave").write_text("abc\n")
        self.assertEqual(ia.cabeceras({"X": "1"}), {"X": "1", "Authorization": "Bearer abc"})


class LaIAElegidaSeQueda(unittest.TestCase):
    """Amigo de JC 30/11: bajó la IA alta con la 2611b y, tras la actualización 2911, volvió a la básica. La 2911 contó
    su Arc integrada por la memoria del equipo: la propuesta bajó de alta a media y elegir() se quedaba con la mejor
    instalada que no pasara de ella (la básica). Regla: una actualización nunca cambia la IA que la persona eligió."""

    def setUp(self):
        import tempfile
        from unittest import mock
        self.d = pathlib.Path(tempfile.mkdtemp(prefix="markai-elegida-"))
        (self.d / "ia").mkdir()
        self.propuesta = "Qwen3.5-4B-Q4_K_M"   # lo que da ahora el equipo (16 GB, Arc integrada): la media

        def revisar():
            return {"propuesta": {"archivo": self.propuesta} if self.propuesta else None}
        self.parches = [mock.patch.object(equipo, "CARPETA_IA", str(self.d / "ia")),
                        mock.patch.object(equipo, "revisar", revisar),
                        mock.patch.object(equipo, "ESTADO_MEJORA", self.d / "estado.json"),
                        mock.patch.object(ia, "CONF", self.d / "ia.conf"),
                        mock.patch.object(ia, "CONFIG", self.d / "config.json"),
                        mock.patch.object(ia, "ARRANQUES", self.d / "arranques.json"),
                        mock.patch.object(ia, "LO_LEIDO", self.d / "leido"),
                        mock.patch.object(ia, "print", lambda *a, **k: None, create=True)]
        for p in self.parches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in self.parches])

    def poner(self, *archivos):
        for a in archivos:
            (self.d / "ia" / f"{a}.gguf").write_text("x")

    def modelo(self):
        return pathlib.Path(ia.leer_conf()["MODELO"]).name.removesuffix(".gguf")

    def mejorar(self, archivo):
        return ia.mejorar(archivo, reiniciar=lambda: None, prueba=lambda a: True,
                          estado=ia.Estado(archivo, self.d / "estado.json"))

    def test_el_caso_del_amigo_sin_apunte(self):
        """Bajada con la 2611b (sin ELEGIDA): tras actualizar y reiniciar sigue la alta, no la básica."""
        self.poner("Qwen3.5-9B-Q4_K_M", "Qwen3.5-2B-Q4_K_M")
        (self.d / "ia.conf").write_text("MODELO=/usr/share/markai/ia/Qwen3.5-9B-Q4_K_M.gguf\nGPU=no\n")
        ia.elegir(contar=True)
        self.assertEqual(self.modelo(), "Qwen3.5-9B-Q4_K_M")
        self.assertEqual(ia.leer_conf()["GPU"], "no", "lo demás de ia.conf se queda")
        self.assertEqual(ia.por_equipo(equipo.instaladas(), self.propuesta), "Qwen3.5-2B-Q4_K_M",
                         "lo que pasaba antes: la del equipo, la básica")

    def test_lo_que_baja_con_su_si_queda_apuntado_y_manda(self):
        self.propuesta = "Qwen3.5-9B-Q4_K_M"
        self.poner("Qwen3.5-9B-Q4_K_M", "Qwen3.5-2B-Q4_K_M")
        self.assertEqual(self.mejorar("Qwen3.5-9B-Q4_K_M"), "lista")
        self.assertEqual(ia.leer_conf()["ELEGIDA"], "Qwen3.5-9B-Q4_K_M")
        for propuesta in ("Qwen3.5-4B-Q4_K_M", "Qwen3.5-2B-Q4_K_M", None):   # una actualización, otro arranque…
            self.propuesta = propuesta
            ia.elegir(contar=True)
            self.assertEqual(self.modelo(), "Qwen3.5-9B-Q4_K_M", f"con propuesta {propuesta}")
        (self.d / "arranques.json").unlink()

    def test_la_apuntada_manda_sobre_otra_bajada(self):
        self.poner("Qwen3.5-9B-Q4_K_M", "Qwen3.5-4B-Q4_K_M", "Qwen3.5-2B-Q4_K_M")
        (self.d / "ia.conf").write_text("MODELO=x\nELEGIDA=Qwen3.5-4B-Q4_K_M\n")
        ia.elegir()
        self.assertEqual(self.modelo(), "Qwen3.5-4B-Q4_K_M")

    def test_sin_su_archivo_la_del_equipo(self):
        self.poner("Qwen3.5-2B-Q4_K_M")
        (self.d / "ia.conf").write_text("MODELO=x\nELEGIDA=Qwen3.5-9B-Q4_K_M\n")
        ia.elegir()
        self.assertEqual(self.modelo(), "Qwen3.5-2B-Q4_K_M")
        self.assertEqual(ia.escoger(["Qwen3.5-4B-Q4_K_M", "Qwen3.5-2B-Q4_K_M"], "", "", "Qwen3.5-4B-Q4_K_M"),
                         "Qwen3.5-4B-Q4_K_M")
        self.assertEqual(ia.escoger(["Qwen3.5-2B-Q4_K_M"], "", "", None), "Qwen3.5-2B-Q4_K_M")

    def test_si_no_arranca_vuelve_a_la_del_equipo_hasta_el_proximo_encendido(self):
        self.poner("Qwen3.5-9B-Q4_K_M", "Qwen3.5-2B-Q4_K_M")
        (self.d / "ia.conf").write_text("MODELO=x\nELEGIDA=Qwen3.5-9B-Q4_K_M\n")
        for _ in range(ia.ARRANQUES_MAX):
            ia.elegir(contar=True)
            self.assertEqual(self.modelo(), "Qwen3.5-9B-Q4_K_M")
        ia.elegir(contar=True)   # el servicio cae y vuelve una y otra vez: la elegida no carga
        self.assertEqual(self.modelo(), "Qwen3.5-2B-Q4_K_M")
        self.assertEqual(ia.leer_conf()["ELEGIDA"], "Qwen3.5-9B-Q4_K_M", "el apunte se queda")
        (self.d / "arranques.json").unlink()   # /run se vacía al apagar
        ia.elegir(contar=True)
        self.assertEqual(self.modelo(), "Qwen3.5-9B-Q4_K_M")
        import time
        (self.d / "arranques.json").write_text(json.dumps([time.time() - ia.ARRANQUES_S - 1] * 10))
        ia.elegir(contar=True)
        self.assertEqual(self.modelo(), "Qwen3.5-9B-Q4_K_M", "los arranques de hace rato no cuentan")

    def test_mejorar_no_pone_una_que_el_equipo_no_da(self):
        self.propuesta = "Qwen3.5-4B-Q4_K_M"
        self.poner("Qwen3.5-9B-Q4_K_M", "Qwen3.5-4B-Q4_K_M", "Qwen3.5-2B-Q4_K_M")
        (self.d / "ia.conf").write_text("MODELO=x\nELEGIDA=Qwen3.5-4B-Q4_K_M\n")
        self.assertEqual(self.mejorar("Qwen3.5-9B-Q4_K_M"), "fallo")
        self.assertEqual(ia.leer_conf()["ELEGIDA"], "Qwen3.5-4B-Q4_K_M")

    def test_si_la_nueva_falla_vuelve_la_elegida_de_antes(self):
        self.propuesta = "Qwen3.5-9B-Q4_K_M"
        self.poner("Qwen3.5-9B-Q4_K_M", "Qwen3.5-4B-Q4_K_M", "Qwen3.5-2B-Q4_K_M")
        (self.d / "ia.conf").write_text("MODELO=x\nELEGIDA=Qwen3.5-4B-Q4_K_M\n")
        vistas = []
        fase = ia.mejorar("Qwen3.5-9B-Q4_K_M", reiniciar=lambda: vistas.append(self.modelo()), prueba=lambda a: False,
                          estado=ia.Estado("Qwen3.5-9B-Q4_K_M", self.d / "estado.json"))
        self.assertEqual(fase, "fallo")
        self.assertEqual(vistas, ["Qwen3.5-9B-Q4_K_M", "Qwen3.5-4B-Q4_K_M"], "se probó la nueva y volvió la de antes")
        self.assertEqual(self.modelo(), "Qwen3.5-4B-Q4_K_M")
        self.assertEqual(ia.leer_conf()["ELEGIDA"], "Qwen3.5-4B-Q4_K_M")

    def test_el_servicio_cuenta_sus_arranques(self):
        texto = (pathlib.Path(__file__).parent / "ia").read_text()
        self.assertIn('elegir(contar=True)', texto.split('if orden[0] == "elegir":', 1)[1].split("elif", 1)[0])
        unidad = (pathlib.Path(__file__).parents[2] / "sistema" / "markai-ia.service").read_text()
        self.assertIn("ExecStartPre=+/usr/bin/python3 /usr/lib/markai/ia elegir", unidad)


if __name__ == "__main__":
    unittest.main()
