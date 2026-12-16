#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""voz_local · Markai dice TODO en voz alta en el propio equipo, sin internet (JC 26/11: «dale»).

Dos voces por niveles, como la IA (JC 26/11: «el Asus es el piso, no la referencia»), las dos con el mismo
sherpa-onnx 1.13.8 del dictado (sus dos librerías, de /usr/lib/markai/dictado/lib, con su huella): no entra otro motor.
  - «rápida» (el piso, en la ISO): Piper es_ES-davefx-medium, la reentrenada del 09/11 con cadena CC0 (base rdh CC0,
    datos de Nabu Casa CC0), leída con los fonemas del español de Latinoamérica (espeak-ng «es-419») y el ruido de su
    propia ficha (0,5 · 0,333): la muestra que eligió JC el 26/11. Va en /usr/lib/markai/voz/piper.
  - «natural» (equipos modernos): Kokoro-82M v1.0 int8, voz ef_dora (Apache-2.0), 132 MB. NO va en la ISO: se baja una
    vez, con wifi y su huella, en los equipos que dan para ella (AVX2 y ≥ 4 núcleos, el criterio de la IA: equipo.py),
    por el mismo camino del dictado (usuario de usar y tirar y copia de root). Va en /usr/lib/markai/voz/kokoro.
    Al primer uso se mide (tiempo real < 0,5 y primer audio < 1,5 s con una frase fija); si no llega, sigue la rápida.
  Cuál habla: la que pida la persona («usa la voz más natural» / «usa la voz rápida»: el núcleo la manda en cada
  pedido) o, si no pidió ninguna, la natural si está, el equipo da para ella y pasó la medida; si no, la rápida.
  Sin la natural bajada, habla la rápida. Nunca las dos cargadas a la vez.
Medido en el Asus de JC (i7-3537U, sin AVX2) con sistema/voz-banco/markai-medir-voz.sh (con la ald, mismo tamaño que
davefx): primer audio en 0,41 s, 0,15 s por segundo de voz, ~210 MB, carga en 1,3 s.

Usos (como dictado_local.py):
  voz_local.py servir    el servicio de la sesión de cada persona (markai-voz-local.socket/.service). Arranca con el
                         primer pedido del núcleo, carga la voz una vez y se va a los DORMIR s sin pedidos (suelta la
                         memoria: la IA local ya ocupa ~1,6 GB de los 8). Sin red (solo AF_UNIX) y sin sonido propio:
                         devuelve el audio al núcleo, que lo reproduce. Ni texto ni audio en disco ni en el registro.
  voz_local.py bajar [natural]   dentro de markai-dictado-bajar (la rápida) o markai-voz-natural-bajar (la natural),
                         con un usuario de usar y tirar (DynamicUser): la baja UNA vez con wifi, con las huellas.
  voz_local.py pasar [natural]   el paso de root de esa unidad (ExecStartPost=+): mira la huella de cada archivo MIENTRAS
                         lo copia a /usr/lib/markai/voz/{piper,kokoro} (de root, 0644). La voz solo carga de ahí.
  voz_local.py limpiar [natural] ya pasada, borra lo bajado (sin privilegios).
  voz_local.py quitar-vieja      root, en la actualización: si /usr/lib/markai/voz/piper no es davefx (la ald de antes,
                         con licencia de investigación), fuera; markai-dictado-bajar pone davefx.
  voz_local.py fabricar FUENTES CARPETA · comprobar CARPETA   la fábrica de la ISO (solo la rápida).
  voz_local.py --probar ["texto"] [--guardar x.wav] [--natural]   prueba a mano (carga, tiempo y tiempo real).

Protocolo del socket: una línea JSON por conexión. «voz»: "auto" (o nada), "natural" o "rapida" (lo que pidió la persona).
  {"tipo": "preparar", "voz": …} → carga la voz sin esperar · {"tipo": "estado", "voz": …} → cuál habla y cuáles hay.
  {"tipo": "decir", "texto": "…", "velocidad": 1.0, "voz": …} → por cada trozo (frase o parte de una frase larga) una
  línea {"ok": true, "tasa": 22050, "bytes": N} y N bytes de audio (16 bits, mono); al final {"ok": true, "fin": true}.
  Si quien pidió cuelga (la persona dijo «para»), se deja de fabricar en ese trozo. Error → {"ok": false, "error": …}.
El texto llega ya preparado para oírse (v3/nucleo/pronunciar.py: números, horas, siglas, sin emojis).

Licencias (26/11): la ald de antes (b0b580f, la de sherpa-onnx) desciende de «lessac» (licencia de investigación) y la
ald reentrenada se come la primera palabra: ninguna entra (VETADAS, por su huella). Detalle y fuentes en
modelos/LICENCIA-piper-es_ES-davefx.txt, LICENCIA-kokoro.txt y LICENCIA-espeak-ng.txt.
"""
import array
import asyncio
import ctypes
import json
import logging
import os
import pathlib
import platform
import re
import shutil
import socket
import sys
import tarfile
import threading
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import dictado_local as D  # noqa: E402  (las librerías de sherpa-onnx, la bajada y el paso a /usr/lib)

registro = logging.getLogger("markai.voz_local")
HILOS = int(os.environ.get("MARKAI_VOZ_HILOS", "2") or 2)   # el Asus tiene 2 núcleos
DORMIR = 300.0          # sin pedidos en 5 min se va (suelta la memoria); el socket lo vuelve a despertar
MAX_TEXTO = 4000        # letras por pedido (el núcleo manda frase a frase: esto ya es basura)
TROZO_MAX = 220         # una frase más larga se parte en una coma: empieza a sonar antes

# ------------------------------------------------------------------ qué se usa y de dónde viene
# JC 26/11: davefx limpia, elegida: la ISO la lleva y la actualización la baja. (False = ni la fábrica ni la bajada
# ponen ninguna voz; la que ya esté en el equipo, si cuadra con su tabla, se sigue usando.)
PUBLICAR = True
_GH = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
# rhasspy/piper-voices en Hugging Face, revisión fijada (24/11/2026): la davefx reentrenada (commit cf910fb59f1d,
# 09/11/2026) va en ella. La de sherpa-onnx (tts-models) es la davefx VIEJA, afinada sobre «lessac»: esa no.
REVISION_HF = "5ec43b186ef915a195d3ddbcfd9916e76c503c3f"
_HF = f"https://huggingface.co/rhasspy/piper-voices/resolve/{REVISION_HF}/es/es_ES/davefx/medium"
# Del espeak-ng-data (18 MB, 100 idiomas) solo lo que usa el español de Latinoamérica: probado con los datos enteros y
# con esto (26/11, sin ruido), cada frase de prueba dura lo mismo, muestra a muestra: los mismos fonemas.
_ESPEAK = ("phontab", "phonindex", "phondata", "intonations", "es_dict", "lang/roa/es-419")
VOZ_ESPEAK = "es-419"      # los fonemas del español de Latinoamérica (con seseo): los de la muestra de JC
RUIDO = (0.5, 0.333)       # los de su ficha (MODEL_CARD y .onnx.json) y los de la muestra que oyó JC
_ARCHIVO_ESPEAK = {f"espeak-ng-data/{n}": f"espeak-ng-data/{n}" for n in _ESPEAK}
# nombre: (url, bytes, sha256, destino). Destino: {miembro del .tar.bz2: archivo} o, para un archivo suelto, qué es
# ("onnx", "json": de ellos se arman modelo.onnx y tokens.txt; o el nombre con que se queda, como MODEL_CARD).
PIEZAS = {
    "davefx-onnx": (f"{_HF}/es_ES-davefx-medium.onnx", 63221984,
                    "d2c9224e122321aac3c33343957fff4d0f465226cb74c66b0f520ca3f8c0dd07", "onnx"),
    "davefx-json": (f"{_HF}/es_ES-davefx-medium.onnx.json", 6175,
                    "7d82d069eccca0f87963bd23c33166fe1ef6d24a6b231543931bfe692397f256", "json"),
    "davefx-ficha": (f"{_HF}/MODEL_CARD", 418,
                     "2d55d0d84100cde9d9ed88866c2625c89d333a45507d88aa8bae40f6de94c134", "MODEL_CARD"),
    # los datos de espeak-ng que publica sherpa-onnx para sus voces (los mismos bytes que traía la ald y que trae Kokoro)
    "espeak": (f"{_GH}/tts-models/espeak-ng-data.tar.bz2", 7252012,
               "4135ccf82e1f40613491c0874d4945ae9e9c7840933d8e25a6f9e003d9ebf533", _ARCHIVO_ESPEAK),
}
# Lo que queda en el equipo: tamaño y huella de cada archivo. modelo.onnx y tokens.txt los arma armar_piper() con el
# .onnx y el .onnx.json de arriba, siempre igual (byte a byte): sus huellas, fijas aquí.
ARCHIVOS = {
    "modelo.onnx": (63222116, "c69520ca218dfa887df2555b9132975d9f1273ec81edbaa88a19465812adb09a"),
    "tokens.txt": (968, "e8a50ae0c75612d18cfcf3f90800dca79f961e3ed97f9574f3535194469187fd"),
    "MODEL_CARD": (418, "2d55d0d84100cde9d9ed88866c2625c89d333a45507d88aa8bae40f6de94c134"),
    "espeak-ng-data/phontab": (55796, "886f3fa402cb0ba73d483aa8ad000af47a6b7cc06293c75a97913fba68a530f6"),
    "espeak-ng-data/phonindex": (39074, "3ca7b8fa3b42624e4b0f152707e7a39245fce569aa99ea47c055d9e622fcf0c4"),
    "espeak-ng-data/phondata": (550424, "4e0288957874029a8c3c9f41a8f517ad4bf18127046decbdd4b9d1d6807ce3a3"),
    "espeak-ng-data/intonations": (2040, "3f8af65fd3eda9759a10f021d61361c120871f463515229c925995c7f90918cc"),
    "espeak-ng-data/es_dict": (49252, "3fa93e251eab80838a2d6207ee58c9c847270a65fe3fae98850e0185b5a2186c"),
    "espeak-ng-data/lang/roa/es-419": (167, "ff0f84457ac40e3bcf61d6de58028312be74e0e6cbc3b742f31b3ce729c2aa0c"),
}
# JC 15/12 (edición en inglés): la rápida en inglés es Piper en_US-kristin-medium (la n.º 2 de las muestras, la que
# eligió JC). Cadena limpia: entrenada desde cero con 11,5 h de audiolibros de LibriVox (dominio público), según su
# MODEL_CARD. Revisión fijada de rhasspy/piper-voices (15/12/2026). Lee con los fonemas «en» de espeak-ng (los de su
# .onnx.json: así sonó la muestra). Va en la ISO junto a davefx, en /usr/lib/markai/voz/piper-en; solo se usa con el
# sistema en inglés. La natural en inglés (Kokoro, af_heart) toma de aquí los datos de espeak-ng del inglés.
IDIOMA = (os.environ.get("MARKAI_IDIOMA") or os.environ.get("LANG") or "es")[:2].lower()
REVISION_HF_EN = "58a8b9408e89ae616f72cdef2df05ebce43aa58d"
_HF_EN = f"https://huggingface.co/rhasspy/piper-voices/resolve/{REVISION_HF_EN}/en/en_US/kristin/medium"
_ESPEAK_EN = ("phontab", "phonindex", "phondata", "intonations", "en_dict", "lang/gmw/en", "lang/gmw/en-US")
VOZ_ESPEAK_EN = "en"       # la de su .onnx.json
VOZ_ESPEAK_KOKORO_EN = "en-us"
RUIDO_EN = (0.667, 0.8)    # los de su .onnx.json
PIEZAS_EN = {
    "kristin-onnx": (f"{_HF_EN}/en_US-kristin-medium.onnx", 63531379,
                     "5849957f929cbf720c258f8458692d6103fff2f0e3d3b19c8259474bb06a18d4", "onnx"),
    "kristin-json": (f"{_HF_EN}/en_US-kristin-medium.onnx.json", 4968,
                     "5681426d4aead22195de70531eeeeddb46493cfaffc5764b2ea3db73428b651c", "json"),
    "kristin-ficha": (f"{_HF_EN}/MODEL_CARD", 479,
                      "8c181b1d5f7d8152b914faab941fcbe6b8f0495e63e5189d6f27b8c68c8393fc", "MODEL_CARD"),
    "espeak": (PIEZAS["espeak"][0], PIEZAS["espeak"][1], PIEZAS["espeak"][2],
               {f"espeak-ng-data/{n}": f"espeak-ng-data/{n}" for n in _ESPEAK_EN}),
}
ARCHIVOS_EN = {
    "modelo.onnx": (63531507, "f9a5c375c70ddc33ccdb3969c76a4d7cc5255ac08119a312b0034a1d07041be6"),
    "tokens.txt": (940, "a150821b57f584b5b76219e3d26441d85b857a4ea55675eafa9168c79bdfa54c"),
    "MODEL_CARD": (479, "8c181b1d5f7d8152b914faab941fcbe6b8f0495e63e5189d6f27b8c68c8393fc"),
    **{f"espeak-ng-data/{n}": ARCHIVOS[f"espeak-ng-data/{n}"] for n in ("phontab", "phonindex", "phondata", "intonations")},
    "espeak-ng-data/en_dict": (166944, "71bd330ba8a2e3e8076e631508208ef49449d6147c17b7bd2b4b1e1468292e35"),
    "espeak-ng-data/lang/gmw/en": (140, "4605d5330801de3641c6e366d15f129ea1f5ffbce8722642aba01ace07ab9c83"),
    "espeak-ng-data/lang/gmw/en-US": (257, "41534c2a22df5dd4f1052ff9e1a33a3ea7bff5a26b5c02bdad5ba8ddb7524704"),
}
SID_KOKORO_EN = 3          # af_heart (americana)
# JC 15/12 (italiano): la rápida en italiano es Piper it_IT-serena-medium (la que eligió JC tras oír a Paola y a Serena).
# Entrenada desde cero con «serena-synthetic-it-27h» (CC-BY-4.0, de Marco Baccarani: audio sintético hecho con
# Qwen3-TTS, frases de Tatoeba CC BY 2.0 FR): pide atribución (CREDITOS.md, LICENCIA-piper-it_IT-serena.txt). Misma
# revisión fijada que Kristin. Fonemas «it» de espeak-ng (los de su .onnx.json). En /usr/lib/markai/voz/piper-it.
_HF_IT = f"https://huggingface.co/rhasspy/piper-voices/resolve/{REVISION_HF_EN}/it/it_IT/serena/medium"
_ESPEAK_IT = ("phontab", "phonindex", "phondata", "intonations", "it_dict", "lang/roa/it")
VOZ_ESPEAK_IT = "it"
RUIDO_IT = (0.6, 0.4)      # los de su .onnx.json
PIEZAS_IT = {
    "serena-onnx": (f"{_HF_IT}/it_IT-serena-medium.onnx", 63516051,
                    "fe4e26b2c1236e2a44d2e295cad564d94a0d8b0a9fca1ccdfd70dd4af3116eb5", "onnx"),
    "serena-json": (f"{_HF_IT}/it_IT-serena-medium.onnx.json", 5254,
                    "14cb4995874138b2792ae07753b5540942124761af9ae6609f9b520f28837881", "json"),
    "serena-ficha": (f"{_HF_IT}/MODEL_CARD", 266,
                     "1d0dbdc0182d19f6510fd3dcd2893587912a65f8cafe6da57754863f168bbe7e", "MODEL_CARD"),
    "espeak": (PIEZAS["espeak"][0], PIEZAS["espeak"][1], PIEZAS["espeak"][2],
               {f"espeak-ng-data/{n}": f"espeak-ng-data/{n}" for n in _ESPEAK_IT}),
}
ARCHIVOS_IT = {
    "modelo.onnx": (63516179, "9b54c874b1dd040efa38594b5a655b4d576f468b25f504350f5c1b0b43318c05"),
    "tokens.txt": (968, "e8a50ae0c75612d18cfcf3f90800dca79f961e3ed97f9574f3535194469187fd"),
    "MODEL_CARD": (266, "1d0dbdc0182d19f6510fd3dcd2893587912a65f8cafe6da57754863f168bbe7e"),
    **{f"espeak-ng-data/{n}": ARCHIVOS[f"espeak-ng-data/{n}"] for n in ("phontab", "phonindex", "phondata", "intonations")},
    "espeak-ng-data/it_dict": (152889, "111f968359c9ebe36b107a2565ba9f258bab337d3cbe37e44871980a8f21ce6b"),
    "espeak-ng-data/lang/roa/it": (109, "0d9069eb9a96db1c55c131b2bb7d1f5255c68fbddc2199ffd3295b52519a3256"),
}
SID_KOKORO_IT = 35         # if_sara (italiana)
# La natural: Kokoro-82M v1.0 int8 de sherpa-onnx (la del banco de voz, sistema/voz-banco/markai-medir-voz.sh)
_KOKORO = "kokoro-int8-multi-lang-v1_0"
SID_KOKORO = 28            # ef_dora (la que eligió JC; también la de las frases grabadas, v3/voz/hacer_grabadas.py)
PIEZAS_NATURAL = {
    "kokoro": (f"{_GH}/tts-models/{_KOKORO}.tar.bz2", 132353410,
               "72c347230107ef8a31098ec4d468a605244beef5f1ed00db97efa13518800653",
               {**{f"{_KOKORO}/{n}": n for n in ("model.int8.onnx", "voices.bin", "tokens.txt", "LICENSE")},
                **{f"{_KOKORO}/{m}": r for m, r in _ARCHIVO_ESPEAK.items()}}),
}
ARCHIVOS_NATURAL = {
    "model.int8.onnx": (114202993, "75635ea3b85a32d00094dcdd61a258aba87c160f7c264c304a7b3ae9d734195e"),
    "voices.bin": (28200960, "1c5a5b983d3d50d8586d437a51f3faa2da7919ce76a013c081e65671a3447c29"),
    "tokens.txt": (687, "6ebb6bb288f20f3ae8d004d3c2ca27697da27c037d75e81a60e2a6a663f95425"),
    "LICENSE": (11358, "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"),
    **{r: ARCHIVOS[r] for r in _ARCHIVO_ESPEAK.values()},
}
# Lo que nunca entra (26/11), por su huella: si aparece, ni se carga, ni se pasa a /usr/lib, ni la ISO se hace.
VETADAS = {
    "c60cf7bc853eb01a875fba0756523fecf9d9f46c763b19785d223fc981fb4fb6":
        "la ald de sherpa-onnx (vits-piper-es_MX-ald-medium.tar.bz2), afinada sobre «lessac»: licencia de investigación",
    "b8198f4e0495029a686db2f7a7cb70bd4b3d6fe4300e3ee743d8a82602194389":
        "su modelo (es_MX-ald-medium.onnx con los metadatos de sherpa): licencia de investigación",
    "6ca4b9bc22b3fa19792c212822186fa0f34cb73c1bdced6be83e4038aa946e10":
        "la ald reentrenada (HF 17/11): limpia, pero se come la primera palabra de cada frase",
}
DE_LA_ISO = pathlib.Path("/usr/lib/markai/voz/piper")
NATURAL = pathlib.Path("/usr/lib/markai/voz/kokoro")
BAJADO = D.BAJADO                 # la rápida: el mismo StateDirectory de markai-dictado-bajar (la misma unidad)
BAJADO_NATURAL = pathlib.Path("/var/lib/markai-voz")   # la natural: el de markai-voz-natural-bajar
LIBRERIAS = D.DE_LA_ISO / "lib"   # las del dictado: una sola copia de sherpa-onnx en el equipo
CARPETAS = [DE_LA_ISO]
DE_LA_ISO_EN = pathlib.Path("/usr/lib/markai/voz/piper-en")
CARPETAS_EN = [DE_LA_ISO_EN]
DE_LA_ISO_IT = pathlib.Path("/usr/lib/markai/voz/piper-it")
CARPETAS_IT = [DE_LA_ISO_IT]
CARPETAS_NATURAL = [NATURAL]
# La medida de la natural al primer uso (JC 26/11): con una frase fija, ya cargada
# Habla frase a frase: con un tiempo real < 1 va por delante de lo que dice; 0,8 deja margen con la IA trabajando.
# (0,5 era demasiado: un Mac M4 con 4 hilos daba 0,47-0,49 y muchos PC modernos se quedaban con la rápida.)
LIMITE_TIEMPO_REAL = 0.8
LIMITE_PRIMERO = 2.0
FRASE_MEDIDA = "Listo, ya abrí el correo."
# JC 28/11 (Kokoro «se tiene que bajar sola» y usarse): la medida se hace al primer uso, que suele ser justo cuando la IA
# del equipo está pensando (el procesador ocupado). Una mala medida ya no la descarta para siempre: se vuelve a medir
# a las OTRA_VEZ_S, y solo tras MEDIDAS_MAX malas se queda la rápida (la persona siempre puede pedir la natural).
MEDIDAS_MAX = 3
OTRA_VEZ_S = 2 * 3600


def ruta_socket():
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/markai-{os.getuid()}"
    return pathlib.Path(base) / "markai" / "voz-local.sock"


def _tabla(cual):
    """(carpetas, archivos, piezas, bajado, subcarpeta de lo bajado) de «rapida» o «natural» (leídas al llamar: las
    pruebas las cambian)."""
    if cual == "natural":
        return CARPETAS_NATURAL, ARCHIVOS_NATURAL, PIEZAS_NATURAL, BAJADO_NATURAL, "kokoro-v1"
    if cual == "rapida_en":
        return CARPETAS_EN, ARCHIVOS_EN, PIEZAS_EN, BAJADO, "voz-kristin-v1"
    if cual == "rapida_it":
        return CARPETAS_IT, ARCHIVOS_IT, PIEZAS_IT, BAJADO, "voz-serena-v1"
    return CARPETAS, ARCHIVOS, PIEZAS, BAJADO, "voz-davefx-v1"


def buscar(cual="rapida"):
    """La carpeta con esa voz, o None (también si faltan las librerías del dictado)."""
    if not D.completa(LIBRERIAS.parent, {n: v for n, v in D.ARCHIVOS.items() if n.startswith("lib/")}):
        return None
    if cual == "rapida" and IDIOMA in ("en", "it"):   # en inglés, Kristin; en italiano, Serena; si no, la de siempre
        propia = buscar("rapida_" + IDIOMA)
        if propia is not None:
            return propia
    carpetas, archivos, *_ = _tabla(cual)
    return next((c for c in carpetas if D.completa(c, archivos)), None)


def hay_modelo(cual="rapida"):
    return buscar(cual) is not None


def da_para_natural(rapido=None, nucleos=None):
    """¿El equipo da para la voz natural? El mismo criterio que la IA (v3/nucleo/equipo.py: procesador con AVX2) y al
    menos 4 núcleos. La medida al primer uso decide el resto."""
    if rapido is None:
        try:
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "nucleo"))
            import equipo
            rapido = equipo.procesador_rapido()
        except Exception as e:   # noqa: BLE001 — sin saberlo, no se baja nada grande (y queda en el registro)
            print(f"No pude mirar el procesador ({type(e).__name__}: {e}): no bajo la voz natural.", file=sys.stderr)
            rapido = False
    return bool(rapido) and (nucleos if nucleos is not None else (os.cpu_count() or 1)) >= 4


def vetadas(carpeta):
    """Los archivos de la carpeta que nunca deben estar (VETADAS, por su huella). Vacía: bien."""
    carpeta = pathlib.Path(carpeta)
    if not carpeta.is_dir():
        return []
    return sorted(str(f.relative_to(carpeta)) for f in carpeta.rglob("*")
                  if f.is_file() and not f.is_symlink() and D.huella(f) in VETADAS)


def armar_piper(onnx, json_, destino, idioma="Spanish", voz=None):
    """El .onnx y el .onnx.json de Piper (Hugging Face) → modelo.onnx y tokens.txt para sherpa-onnx, siempre los mismos
    bytes (sus huellas, en ARCHIVOS). Al modelo se le añaden al final los metadatos que lee sherpa (campo 14 de
    ModelProto, metadata_props: añadir un campo repetido al final de un protobuf es lo mismo que tenerlo dentro); el
    resto, intacto. tokens.txt: «símbolo id» de su phoneme_id_map, por id (los de un solo carácter: los que usa sherpa)."""
    info = json.loads(pathlib.Path(json_).read_text(encoding="utf-8"))

    def varint(n):
        salida = bytearray()
        while True:
            b, n = n & 0x7F, n >> 7
            salida.append(b | (0x80 if n else 0))
            if not n:
                return bytes(salida)

    def campo(numero, datos):
        return varint(numero << 3 | 2) + varint(len(datos)) + datos

    meta = [("model_type", "vits"), ("comment", "piper"), ("language", idioma), ("voice", voz or VOZ_ESPEAK),
            ("has_espeak", "1"), ("n_speakers", str(int(info["num_speakers"]))),
            ("sample_rate", str(int(info["audio"]["sample_rate"])))]
    extra = b"".join(campo(14, campo(1, k.encode()) + campo(2, x.encode())) for k, x in meta)
    destino = pathlib.Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    with open(onnx, "rb") as origen, open(destino / "modelo.onnx", "wb") as f:
        shutil.copyfileobj(origen, f, 1 << 20)
        f.write(extra)
    lineas = [f"{k} {ids[0]}\n" for k, ids in sorted(info["phoneme_id_map"].items(), key=lambda x: x[1][0])
              if len(k) == 1]
    (destino / "tokens.txt").write_text("".join(lineas), encoding="utf-8")
    for n in ("modelo.onnx", "tokens.txt"):
        (destino / n).chmod(0o644)


def poner(fuentes, destino, abrir=urllib.request.urlopen, limite_bps=D.LIMITE_BPS, cual="rapida"):
    """Deja en `destino` los archivos de esa voz, con sus huellas: baja (o toma de `fuentes`) cada pieza con la suya,
    saca de los .tar.bz2 solo lo que se usa y arma lo de Piper. La fábrica de la ISO y la bajada."""
    _c, archivos, piezas, *_ = _tabla(cual)
    destino = pathlib.Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    sueltos = {}
    for nombre, (_url, _t, _sha, que) in piezas.items():
        ruta = D.traer(fuentes, nombre, abrir, limite_bps, piezas)
        if isinstance(que, dict):
            D.sacar(ruta, que, destino, archivos)
        else:
            sueltos[que] = ruta
    if "onnx" in sueltos:
        if cual == "rapida_en":
            armar_piper(sueltos.pop("onnx"), sueltos.pop("json"), destino, "English", VOZ_ESPEAK_EN)
        elif cual == "rapida_it":
            armar_piper(sueltos.pop("onnx"), sueltos.pop("json"), destino, "Italian", VOZ_ESPEAK_IT)
        else:
            armar_piper(sueltos.pop("onnx"), sueltos.pop("json"), destino)
    for que, ruta in sueltos.items():   # la ficha (MODEL_CARD): tal cual
        shutil.copyfile(ruta, destino / que)
        (destino / que).chmod(0o644)
    for d in [destino, *(p for p in destino.rglob("*") if p.is_dir())]:
        d.chmod(0o755)
    malos = D.comprobar(destino, archivos) + vetadas(destino)
    if malos:
        raise ValueError(f"no cuadran: {malos}")


# ------------------------------------------------------------------ sherpa-onnx por dentro (C API 1.13.8, con ctypes)
# Copia exacta de sherpa-onnx/c-api/c-api.h de la 1.13.8 (las de la voz: OfflineTts*). Medido con offsetof/sizeof del
# compilador (26/11, igual en x86-64 y arm64): si ctypes no da lo mismo, no se llama a nada.
_p, _i, _f = ctypes.c_char_p, ctypes.c_int32, ctypes.c_float


def _estructura(nombre, campos):
    return type(nombre, (ctypes.Structure,), {"_fields_": campos})


_Vits = _estructura("TtsVits", [("model", _p), ("lexicon", _p), ("tokens", _p), ("data_dir", _p),
                                ("noise_scale", _f), ("noise_scale_w", _f), ("length_scale", _f), ("dict_dir", _p)])
_Matcha = _estructura("TtsMatcha", [("acoustic_model", _p), ("vocoder", _p), ("lexicon", _p), ("tokens", _p),
                                    ("data_dir", _p), ("noise_scale", _f), ("length_scale", _f), ("dict_dir", _p)])
_Kokoro = _estructura("TtsKokoro", [("model", _p), ("voices", _p), ("tokens", _p), ("data_dir", _p),
                                    ("length_scale", _f), ("dict_dir", _p), ("lexicon", _p), ("lang", _p)])
_Kitten = _estructura("TtsKitten", [("model", _p), ("voices", _p), ("tokens", _p), ("data_dir", _p),
                                    ("length_scale", _f)])
_Zipvoice = _estructura("TtsZipvoice", [("tokens", _p), ("encoder", _p), ("decoder", _p), ("vocoder", _p),
                                        ("data_dir", _p), ("lexicon", _p), ("feat_scale", _f), ("t_shift", _f),
                                        ("target_rms", _f), ("guidance_scale", _f)])
_Pocket = _estructura("TtsPocket", [("lm_flow", _p), ("lm_main", _p), ("encoder", _p), ("decoder", _p),
                                    ("text_conditioner", _p), ("vocab_json", _p), ("token_scores_json", _p),
                                    ("voice_embedding_cache_capacity", _i)])
_Supertonic = _estructura("TtsSupertonic", [(n, _p) for n in ("duration_predictor", "text_encoder", "vector_estimator",
                                                              "vocoder", "tts_json", "unicode_indexer", "voice_style")])
_ModeloTts = _estructura("OfflineTtsModelConfig", [
    ("vits", _Vits), ("num_threads", _i), ("debug", _i), ("provider", _p), ("matcha", _Matcha), ("kokoro", _Kokoro),
    ("kitten", _Kitten), ("zipvoice", _Zipvoice), ("pocket", _Pocket), ("supertonic", _Supertonic)])
_ConfigTts = _estructura("OfflineTtsConfig", [("model", _ModeloTts), ("rule_fsts", _p), ("max_num_sentences", _i),
                                             ("rule_fars", _p), ("silence_scale", _f)])
_Audio = _estructura("GeneratedAudio", [("samples", ctypes.POINTER(_f)), ("n", _i), ("sample_rate", _i)])
TAMANO_CONFIG = 448
POSICIONES = {"model.vits.data_dir": 24, "model.vits.length_scale": 40, "model.num_threads": 56,
              "model.provider": 64, "model.matcha": 72, "model.kokoro": 128, "model.kokoro.lang": 184,
              "model.kitten": 192, "model.zipvoice": 232, "model.pocket": 296, "model.supertonic": 360,
              "rule_fsts": 416, "max_num_sentences": 424, "rule_fars": 432, "silence_scale": 440}


def posicion(ruta):
    """La posición de un campo («model.vits.data_dir») según ctypes (para compararla con la del compilador)."""
    tipo, total = _ConfigTts, 0
    for parte in ruta.split("."):
        campo = getattr(tipo, parte)
        total += campo.offset
        tipo = dict(tipo._fields_)[parte]
    return total


def _a_16bits(puntero, n):
    """Muestras float (−1…1) de sherpa-onnx → bytes de 16 bits. Con numpy si está; si no, con array (sin copiar
    muestra a muestra en Python más de una vez)."""
    crudo = ctypes.string_at(puntero, n * 4)
    try:
        import numpy as np
        x = np.frombuffer(crudo, dtype=np.float32)
        return (np.clip(x, -1.0, 1.0) * 32767).astype("<i2").tobytes()
    except ImportError:
        flotantes = array.array("f")
        flotantes.frombytes(crudo)
        salida = array.array("h", (int(max(-1.0, min(1.0, v)) * 32767) for v in flotantes))
        if sys.byteorder != "little":
            salida.byteswap()
        return salida.tobytes()


class _Sherpa:
    """Una voz cargada una vez. decir(texto, velocidad) → (tasa, bytes de 16 bits). Un uso a la vez (lo cuida el
    servicio). Las hijas rellenan su parte de la configuración (_configurar) y su hablante (SID)."""
    SID = 0
    NOMBRE = ""

    def __init__(self, carpeta, libreria=None, hilos=HILOS, comprobar=True):
        carpeta = pathlib.Path(carpeta)
        libreria = pathlib.Path(libreria or LIBRERIAS / "libsherpa-onnx-c-api.so")
        if comprobar:   # las librerías son código: su huella, siempre (como el dictado)
            for n in ("libsherpa-onnx-c-api.so", "libonnxruntime.so"):
                if D.huella(libreria.parent / n) != D.ARCHIVOS[f"lib/{n}"][1]:
                    raise OSError(f"{n} no es la que debe")
        if ctypes.sizeof(_ConfigTts) != TAMANO_CONFIG or any(posicion(r) != p for r, p in POSICIONES.items()):
            raise OSError("las estructuras de sherpa-onnx no cuadran")
        lib = ctypes.CDLL(str(libreria))
        lib.SherpaOnnxCreateOfflineTts.restype = ctypes.c_void_p
        lib.SherpaOnnxCreateOfflineTts.argtypes = [ctypes.POINTER(_ConfigTts)]
        lib.SherpaOnnxDestroyOfflineTts.argtypes = [ctypes.c_void_p]
        lib.SherpaOnnxOfflineTtsSampleRate.restype = _i
        lib.SherpaOnnxOfflineTtsSampleRate.argtypes = [ctypes.c_void_p]
        lib.SherpaOnnxOfflineTtsGenerate.restype = ctypes.POINTER(_Audio)
        lib.SherpaOnnxOfflineTtsGenerate.argtypes = [ctypes.c_void_p, _p, _i, _f]
        lib.SherpaOnnxDestroyOfflineTtsGeneratedAudio.argtypes = [ctypes.POINTER(_Audio)]
        self.lib = lib
        c = _ConfigTts()
        self._textos = self._configurar(c, carpeta)   # los char* tienen que vivir lo que viva la voz
        c.model.num_threads = max(1, int(hilos))
        c.model.provider = b"cpu"
        c.max_num_sentences = 1
        c.silence_scale = 0.2
        self._config = c
        self.tts = lib.SherpaOnnxCreateOfflineTts(ctypes.byref(c))
        if not self.tts:
            raise OSError("sherpa-onnx no pudo cargar la voz")
        self.tasa = int(lib.SherpaOnnxOfflineTtsSampleRate(self.tts))

    def _configurar(self, c, carpeta):
        raise NotImplementedError

    def decir(self, texto, velocidad=1.0):
        audio = self.lib.SherpaOnnxOfflineTtsGenerate(self.tts, texto.encode("utf-8"), self.SID,
                                                      float(min(2.0, max(0.5, velocidad))))
        if not audio:
            raise OSError("sin audio")
        try:
            a = audio.contents
            return int(a.sample_rate or self.tasa), (_a_16bits(a.samples, a.n) if a.n > 0 else b"")
        finally:
            self.lib.SherpaOnnxDestroyOfflineTtsGeneratedAudio(audio)

    def cerrar(self):
        if self.tts:
            self.lib.SherpaOnnxDestroyOfflineTts(self.tts)
            self.tts = None


def ruido_de(carpeta):
    """El ruido de la ficha de la voz de esa carpeta: Kristin y Serena el suyo; davefx (y cualquier otra) el de davefx."""
    ficha = pathlib.Path(carpeta) / "MODEL_CARD"
    huella = D.huella(ficha) if ficha.is_file() else None
    return {ARCHIVOS_EN["MODEL_CARD"][1]: RUIDO_EN, ARCHIVOS_IT["MODEL_CARD"][1]: RUIDO_IT}.get(huella, RUIDO)


class Piper(_Sherpa):
    """La rápida: davefx (VITS) con los fonemas es-419 (van en sus metadatos) y el ruido de su ficha."""
    NOMBRE = "piper-es_ES-davefx-medium"

    def __init__(self, carpeta, libreria=None, hilos=HILOS, comprobar=True, ruido=None):
        self.ruido = ruido or ruido_de(carpeta)   # (casi 0, casi 0) da siempre el mismo audio: lo usan las pruebas
        super().__init__(carpeta, libreria, hilos, comprobar)

    def _configurar(self, c, carpeta):
        textos = [str(x).encode() for x in (carpeta / "modelo.onnx", carpeta / "tokens.txt",
                                            carpeta / "espeak-ng-data")]
        c.model.vits.model, c.model.vits.tokens, c.model.vits.data_dir = textos
        c.model.vits.noise_scale, c.model.vits.noise_scale_w = self.ruido
        c.model.vits.length_scale = 1.0
        return textos


class Kokoro(_Sherpa):
    """La natural: Kokoro v1.0 int8, voz ef_dora, con los fonemas es-419 de espeak-ng (sin léxicos: solo español)."""
    SID = SID_KOKORO
    NOMBRE = "kokoro-ef_dora"

    def __init__(self, carpeta, libreria=None, hilos=None, comprobar=True):
        # solo va en equipos de ≥ 4 núcleos: con 4 hilos rinde más (medido en un M4: tiempo real 0,5 → 0,41)
        super().__init__(carpeta, libreria, hilos or max(HILOS, min(4, os.cpu_count() or 1)), comprobar)

    def _configurar(self, c, carpeta):
        datos, voz = carpeta / "espeak-ng-data", VOZ_ESPEAK
        if IDIOMA == "en":   # JC 15/12: en inglés, af_heart con los fonemas del inglés de EE. UU. (los de Kristin)
            en = buscar("rapida_en")
            if en is not None:
                datos, voz, self.SID = en / "espeak-ng-data", VOZ_ESPEAK_KOKORO_EN, SID_KOKORO_EN
        elif IDIOMA == "it":   # en italiano, if_sara con los fonemas del italiano (los de Serena)
            it = buscar("rapida_it")
            if it is not None:
                datos, voz, self.SID = it / "espeak-ng-data", VOZ_ESPEAK_IT, SID_KOKORO_IT
        textos = [str(x).encode() for x in (carpeta / "model.int8.onnx", carpeta / "voices.bin",
                                            carpeta / "tokens.txt", datos)] + [voz.encode()]
        k = c.model.kokoro
        k.model, k.voices, k.tokens, k.data_dir, k.lang = textos
        k.length_scale = 1.0
        return textos


MOTORES = {"rapida": Piper, "natural": Kokoro}


def trozos(texto):
    """El texto (una o varias frases) → los trozos que se fabrican uno tras otro: por frases y, si una es muy larga,
    partida en una coma (el primero suena antes)."""
    partes = [p.strip() for p in re.split(r"(?<=[.!?…;:])\s+|\n+", texto) if p.strip()]
    salida = []
    for p in partes:
        while len(p) > TROZO_MAX:
            coma = p.rfind(",", 40, TROZO_MAX)
            corte = coma + 1 if coma > 0 else (p.rfind(" ", 40, TROZO_MAX) if p.rfind(" ", 40, TROZO_MAX) > 0
                                               else TROZO_MAX)
            salida.append(p[:corte].strip())
            p = p[corte:].strip()
        if p:
            salida.append(p)
    return [t for t in salida if re.search(r"\w", t)]


# ------------------------------------------------------------------ el servicio de la sesión
PEDIDAS = ("auto", "natural", "rapida")


def ruta_medida():
    """Lo que salió al medir la natural en este equipo (solo números: ni texto ni audio)."""
    base = os.environ.get("XDG_STATE_HOME") or str(pathlib.Path.home() / ".local/state")
    return pathlib.Path(base) / "markai" / "voz-medida.json"


class Servicio:
    """Carga la voz que toca (una sola a la vez) y la usa. `carpetas`: {"rapida": …, "natural": …} fijas (pruebas);
    sin ellas, buscar(). `fabricas`: los motores (pruebas: dobles)."""

    def __init__(self, carpetas=None, fabricas=None, medida=None, da_para=None):
        self.carpetas, self.fabricas = carpetas, fabricas or MOTORES
        self.ruta_medida = pathlib.Path(medida) if medida else ruta_medida()
        self._da_para = da_para
        self.motor = self.cual = None
        self.candado = threading.RLock()   # elegir, cargar y fabricar, uno a la vez
        self.ultimo = time.monotonic()
        self.ocupado = 0

    def _carpeta(self, cual):
        return self.carpetas.get(cual) if self.carpetas is not None else buscar(cual)

    def da_para(self):
        if self._da_para is None:
            self._da_para = da_para_natural()
        return self._da_para() if callable(self._da_para) else bool(self._da_para)

    def medida(self):
        try:
            m = json.loads(self.ruta_medida.read_text())
            return m if isinstance(m, dict) else {}
        except (OSError, ValueError):
            return {}

    def hay(self):
        return {c: self._carpeta(c) is not None for c in ("rapida", "natural")}

    def elegir(self, pedida="auto"):
        """Cuál habla: la pedida si está; si no pidió ninguna, la natural si está, el equipo da para ella y no
        suspendió la medida; si no, la rápida. None: ninguna en el equipo."""
        hay = self.hay()
        if pedida in ("rapida", "natural") and hay[pedida]:
            return pedida
        if pedida not in ("rapida", "natural") and hay["natural"] and not self._descartada() and self.da_para():
            return "natural"
        return "rapida" if hay["rapida"] else ("natural" if hay["natural"] else None)

    def _descartada(self):
        """¿La natural no pasó la medida (y aún no toca volver a medirla)?"""
        m = self.medida()
        if m.get("natural") is not False:
            return False
        otra = m.get("otra_vez")
        return not (isinstance(otra, (int, float)) and not isinstance(otra, bool) and time.time() >= otra)

    def _toca_medir(self):
        m = self.medida()
        return m.get("natural") is None or (m.get("natural") is False and not self._descartada())

    def _medir(self, motor):
        """La medida rápida de la natural al primer uso (JC 26/11): una frase fija ya cargada (y de paso la calienta).
        True si va bien en este equipo; se apunta y no se vuelve a medir. La primera frase de una voz recién cargada
        tarda más (prepara onnxruntime): se calienta con «Hola.» y se mide la siguiente, como sonará al hablar."""
        motor.decir("Hola.")
        t0 = time.monotonic()
        tasa, audio = motor.decir(FRASE_MEDIDA)
        tarda = time.monotonic() - t0
        tiempo_real = tarda / max(len(audio) / 2 / (tasa or 1), 0.01)
        vale = tiempo_real < LIMITE_TIEMPO_REAL and tarda < LIMITE_PRIMERO
        datos = {"natural": vale, "tiempo_real": round(tiempo_real, 3), "primero": round(tarda, 3)}
        if not vale:
            antes = self.medida().get("fallos")
            fallos = (antes if isinstance(antes, int) and not isinstance(antes, bool) else 0) + 1
            datos["fallos"] = fallos
            if fallos < MEDIDAS_MAX:
                datos["otra_vez"] = round(time.time() + OTRA_VEZ_S)
        registro.info("voz natural medida: tiempo real %.2f, primer audio %.2f s → %s", tiempo_real, tarda,
                      "se queda" if vale else f"sigue la rápida (medida mala {datos['fallos']} de {MEDIDAS_MAX})")
        try:
            self.ruta_medida.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            temporal = self.ruta_medida.with_name(f".{self.ruta_medida.name}.{os.getpid()}")
            temporal.write_text(json.dumps(datos))
            os.replace(temporal, self.ruta_medida)
        except OSError as e:
            registro.warning("no pude apuntar la medida de la voz: %s", e)
        return vale

    def _poner(self, cual):
        if self.motor is not None and self.cual == cual:
            return
        self.soltar()   # nunca dos voces en memoria
        t0 = time.monotonic()
        self.motor, self.cual = self.fabricas[cual](self._carpeta(cual)), cual
        registro.info("voz %s cargada en %.1f s", cual, time.monotonic() - t0)

    def cargar(self, pedida="auto"):
        with self.candado:
            cual = self.elegir(pedida)
            if cual is None:
                raise OSError("sin voz")
            self._poner(cual)
            if cual == "natural" and pedida not in ("natural", "rapida") and self._toca_medir() \
                    and not self._medir(self.motor) and self.hay()["rapida"]:
                self._poner("rapida")
            return self.motor

    def _cargar_callado(self, pedida="auto"):
        try:
            self.cargar(pedida)
        except Exception as e:   # noqa: BLE001 — el núcleo lo verá al pedir; aquí solo se apunta
            registro.warning("no pude cargar la voz sin internet: %s", e)

    def fabricar(self, texto, velocidad, pedida="auto"):
        with self.candado:
            return self.cargar(pedida).decir(texto, velocidad)

    def soltar(self):
        with self.candado:
            if self.motor is not None and hasattr(self.motor, "cerrar"):
                self.motor.cerrar()
            self.motor = self.cual = None

    @staticmethod
    async def _linea(escritor, msg, datos=b""):
        escritor.write((json.dumps(msg) + "\n").encode() + datos)
        await escritor.drain()

    async def atender(self, lector, escritor):
        self.ocupado += 1
        try:
            linea = await asyncio.wait_for(lector.readline(), 10)
            msg = json.loads(linea or b"{}")
            tipo = msg.get("tipo") if isinstance(msg, dict) else None
            pedida = msg.get("voz", "auto") if isinstance(msg, dict) else None
            if pedida not in PEDIDAS:
                tipo = None
            if tipo == "preparar":   # al empezar un pedido: carga mientras la IA piensa
                asyncio.get_running_loop().run_in_executor(None, self._cargar_callado, pedida)
                await self._linea(escritor, {"ok": True, "cargado": self.motor is not None})
            elif tipo == "estado":   # «qué voz tienes»: cuál habla y cuáles hay (sin cargar nada)
                voz = await asyncio.to_thread(self.elegir, pedida)
                await self._linea(escritor, {"ok": True, "cargado": self.motor is not None, "voz": voz,
                                             "hay": self.hay(), "da_para_natural": self.da_para(),
                                             "modelo": getattr(self.motor, "NOMBRE", None)})
            elif tipo == "decir":
                texto, velocidad = msg.get("texto"), msg.get("velocidad", 1.0)
                if not isinstance(texto, str) or not texto.strip() or len(texto) > MAX_TEXTO \
                        or isinstance(velocidad, bool) or not isinstance(velocidad, (int, float)):
                    await self._linea(escritor, {"ok": False, "error": "pedido"})
                    return
                t0, primero = time.monotonic(), None
                for trozo in trozos(texto):
                    tasa, audio = await asyncio.to_thread(self.fabricar, trozo, float(velocidad), pedida)
                    if escritor.is_closing():   # «para»: el núcleo colgó; lo que falta no se fabrica
                        return
                    primero = primero or time.monotonic() - t0
                    await self._linea(escritor, {"ok": True, "tasa": tasa, "bytes": len(audio)}, audio)
                # sin el texto: solo cuánto tardó (para medir en el Asus)
                registro.info("%d letras · %s · primer audio en %.2f s · todo en %.2f s", len(texto), self.cual,
                              primero or 0, time.monotonic() - t0)
                await self._linea(escritor, {"ok": True, "fin": True})
            else:
                await self._linea(escritor, {"ok": False, "error": "pedido"})
        except (ConnectionError, BrokenPipeError):
            pass   # colgó a mitad («para»)
        except Exception as e:   # noqa: BLE001 — cualquier fallo, dicho; el núcleo pasa a las frases grabadas
            try:
                await self._linea(escritor, {"ok": False, "error": type(e).__name__})
            except (OSError, RuntimeError):
                pass
        finally:
            try:
                escritor.close()
            except (OSError, RuntimeError):
                pass
            self.ocupado -= 1
            self.ultimo = time.monotonic()

    async def vivir(self, sock, dormir=DORMIR, de_systemd=False):
        # Asus 30/11: el archivo de la puerta es de systemd. Python (3.13+) lo borraba al cerrarse el servidor (al
        # dormirse): systemd seguía escuchando, pero sin archivo nadie podía llamar y el primer pedido tras dormir no
        # llegaba. Con el socket de systemd, no se borra (como el núcleo)
        extra = {"cleanup_socket": False} if de_systemd and sys.version_info >= (3, 13) else {}
        servidor = await asyncio.start_unix_server(self.atender, sock=sock, limit=1 << 16, **extra)
        async with servidor:
            while True:
                await asyncio.sleep(min(15.0, dormir))
                if self.ocupado or time.monotonic() - self.ultimo < dormir:
                    continue
                if de_systemd:   # se va: systemd vuelve a arrancarlo con el siguiente pedido
                    registro.info("sin pedidos: me duermo")
                    return
                if self.motor is not None:
                    self.soltar()


def servir():
    sock, de_systemd = D.socket_de_systemd(), True
    if sock is None:   # a mano (pruebas): su propio socket
        de_systemd = False
        ruta = ruta_socket()
        ruta.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        ruta.unlink(missing_ok=True)
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(str(ruta))
        os.chmod(ruta, 0o600)
        sock.listen(8)
        sock.setblocking(False)
    asyncio.run(Servicio().vivir(sock, de_systemd=de_systemd))


# ------------------------------------------------------------------ bajarla (la rápida tras una actualización por USB;
# la natural en los equipos que dan para ella)
def _destino(cual):
    return NATURAL if cual == "natural" else DE_LA_ISO


def _que(cual):
    return "la voz natural" if cual == "natural" else "la voz sin internet"


def bajar(cual="rapida", base=None, abrir=urllib.request.urlopen, maquina=None, medida=D.conexion_medida,
          da_para=None):
    """La baja una vez a base/<subcarpeta> (sin privilegios; luego «pasar», de root, la pone en /usr/lib). 0 si ya
    está, quedó bajada o no toca en este equipo; 1 si falló (el temporizador vuelve a probar). Mientras no esté la
    rápida, Markai dice solo las frases grabadas (o todo con ElevenLabs); mientras no esté la natural, habla la rápida."""
    _c, archivos, piezas, bajado, sub = _tabla(cual)
    que = _que(cual)
    if not PUBLICAR:
        print(f"{que.capitalize()} no se publica (voz_local.PUBLICAR): no la bajo.")
        return 0
    if (maquina or platform.machine()) not in ("x86_64", "AMD64"):
        print(f"Este equipo no es x86-64: {que} aún no viene para él.")
        return 0
    if cual == "natural" and not (da_para() if da_para else da_para_natural()):
        print(f"Este equipo no da para la voz natural (procesador sin AVX2 o menos de 4 núcleos; tiene "
              f"{os.cpu_count() or '?'}): sigue la rápida.")
        return 0
    destino = _destino(cual)
    if D.completa(destino, archivos) and not D.comprobar(destino, archivos):
        print(f"{que.capitalize()} ya está.")
        return 0
    if medida():
        print("Conexión medida (datos del celular): no bajo nada; lo intento con otra red.")
        return 0
    base = pathlib.Path(base or bajado)
    base.mkdir(parents=True, exist_ok=True)
    final = base / sub
    if final.is_dir() and not D.comprobar(final, archivos):
        print(f"{que.capitalize()} ya está bajada: falta pasarla al sistema.")
        return 0
    libre = 1_000_000_000 if cual == "natural" else 500_000_000
    if shutil.disk_usage(base).free < libre:
        print(f"Queda menos de {libre // 1_000_000} MB libres: no la bajo.")
        return 1
    preparando = base / f".preparando-{sub}"
    shutil.rmtree(preparando, ignore_errors=True)
    try:
        poner(base, preparando, abrir=abrir, limite_bps=D.LIMITE_BPS, cual=cual)
        shutil.rmtree(final, ignore_errors=True)
        os.replace(preparando, final)
        for url, *_resto in piezas.values():   # lo bajado ya sacado no se queda ocupando sitio
            (base / url.rsplit("/", 1)[1]).unlink(missing_ok=True)
        print(f"{que.capitalize()} bajada en {final}.")
        return 0
    except (OSError, ValueError, KeyError, tarfile.TarError) as e:
        print(f"No pude poner {que} ({e}). Lo intento más tarde.")
        shutil.rmtree(preparando, ignore_errors=True)
        return 1


def pasar(cual="rapida", origen=None, destino=None):
    """Root (ExecStartPost=+ de su unidad): lo bajado pasa a /usr/lib/markai/voz/{piper,kokoro} con las huellas
    comprobadas sobre lo que se copia (dictado_local.pasar con la tabla de esa voz). Lo vetado, nunca."""
    _c, archivos, _p, bajado, sub = _tabla(cual)
    origen = pathlib.Path(origen or bajado / sub)
    if vetadas(origen):
        print(f"Lo bajado trae algo que nunca entra ({', '.join(vetadas(origen))}): no lo paso.")
        return 1
    return D.pasar(origen, pathlib.Path(destino or _destino(cual)), archivos, _que(cual))


def limpiar(cual="rapida", base=None):
    """Sin privilegios, tras «pasar»: lo bajado ya no hace falta. Si no cuadra, también fuera (la próxima, de cero).
    Y lo de la ald de antes (voz-v1, b0b580f), siempre fuera."""
    _c, archivos, _p, bajado, sub = _tabla(cual)
    base = pathlib.Path(base or bajado)
    final = base / sub
    destino = _destino(cual)
    if (D.completa(destino, archivos) and not D.comprobar(destino, archivos)) \
            or (final.is_dir() and D.comprobar(final, archivos)):
        shutil.rmtree(final, ignore_errors=True)
    if cual == "rapida":
        shutil.rmtree(base / "voz-v1", ignore_errors=True)
        shutil.rmtree(base / ".preparando-voz", ignore_errors=True)
    return 0


def quitar_vieja(destino=None):
    """Root, en la actualización (JC 26/11): si en /usr/lib/markai/voz/piper hay otra voz que no es davefx (la ald de
    antes, con licencia de investigación), fuera entera; markai-dictado-bajar pone davefx. 0 siempre (si no se pudo,
    tampoco se carga: buscar() solo acepta la tabla de davefx)."""
    destino = pathlib.Path(destino or DE_LA_ISO)
    if not destino.exists():
        return 0
    if not vetadas(destino) and not D.comprobar(destino, ARCHIVOS):
        return 0
    try:
        shutil.rmtree(destino)
        print(f"Quité la voz de antes de {destino}: llega davefx.")
    except OSError as e:
        print(f"No pude quitar la voz de antes ({e}).")
    return 0


# ------------------------------------------------------------------ a mano
def guardar_wav(ruta, tasa, audio):
    import wave
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(tasa)
        w.writeframes(audio)


def _probar(texto="Listo, ya abrí el correo. Mañana estará nublado.", guardar=None, cual="rapida", carpeta=None,
            libreria=None):
    carpeta = carpeta or buscar(cual)
    if carpeta is None:
        sys.exit(f"No está {_que(cual)}.")
    t0 = time.monotonic()
    motor = MOTORES[cual](carpeta, libreria=libreria, comprobar=libreria is None)
    carga = time.monotonic() - t0
    t0 = time.monotonic()
    tasa, audio = motor.decir(texto)
    tarda = time.monotonic() - t0
    dura = len(audio) / 2 / tasa
    print(f"{motor.NOMBRE}: carga {carga:.1f} s · {dura:.1f} s de voz en {tarda:.2f} s "
          f"(tiempo real {tarda / max(dura, 0.01):.2f})")
    if guardar:
        guardar_wav(guardar, tasa, audio)
    motor.cerrar()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    orden = sys.argv[1:] or ["?"]
    voz = "natural" if orden[1:2] == ["natural"] else "rapida"
    if orden[0] == "servir":
        servir()
    elif orden[0] == "bajar":
        sys.exit(bajar(voz))
    elif orden[0] == "pasar":   # root, solo desde su unidad (ExecStartPost=+)
        sys.exit(pasar(voz))
    elif orden[0] == "limpiar":
        sys.exit(limpiar(voz))
    elif orden[0] == "quitar-vieja":   # root, solo desde la actualización
        sys.exit(quitar_vieja())
    elif orden[0] == "fabricar" and len(orden) in (3, 4):   # la ISO: fabricar /srv/markai-fuentes CARPETA [rapida_en]
        if not PUBLICAR:
            sys.exit("La voz sin internet no se publica (voz_local.PUBLICAR): no va en la ISO.")
        cual = orden[3] if orden[3:] and orden[3] in ("rapida_en", "rapida_it") else "rapida"
        poner(orden[1], orden[2], limite_bps=0, cual=cual)
    elif orden[0] == "comprobar" and len(orden) in (2, 3):   # la ISO: las huellas de lo que quedó dentro
        tabla = {"natural": ARCHIVOS_NATURAL, "rapida_en": ARCHIVOS_EN, "rapida_it": ARCHIVOS_IT}.get(
            (orden[2:] or [""])[0], ARCHIVOS)
        malos = D.comprobar(orden[1], tabla) + vetadas(orden[1])
        sys.exit(f"La voz sin internet no cuadra: {', '.join(malos)}" if malos else 0)
    elif orden[0] == "--probar":
        resto = orden[1:]
        destino, cual = None, "rapida"
        if "--natural" in resto:
            resto.remove("--natural")
            cual = "natural"
        if "--guardar" in resto:
            i = resto.index("--guardar")
            destino = resto[i + 1] if i + 1 < len(resto) else None
            resto = resto[:i] + resto[i + 2:]
        _probar(" ".join(resto) or "Listo, ya abrí el correo. Mañana estará nublado.", destino, cual)
    else:
        sys.exit(__doc__)
