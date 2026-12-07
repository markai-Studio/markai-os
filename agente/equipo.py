# SPDX-License-Identifier: GPL-3.0-or-later
"""Mira el equipo (Mac o Linux) y propone la IA local que le cabe: básica, media, alta o muy alta.

Uso: python3 equipo.py        (muestra el equipo y la propuesta)
"""
import json
import math
import os
import pathlib
import platform
import re
import shutil
import subprocess

# Memoria total del equipo (lo que dice el sistema: 8 GB se ven como ~7,6) → IA (Qwen3.5, Apache-2.0, en GGUF para
# llama.cpp). Medido (29/10): la 2B saca 30/30 en el banco de oficina; la 4B igual pero más lenta en un PC sin
# tarjeta; la 9B, para equipos con memoria de sobra.
# La básica viene en la ISO; las otras se ofrecen para descargar si el equipo da para ellas.
# Muy alta (JC 17/11, equipos potentes: 32 GB o una tarjeta de 12 GB): Qwen3.6-35B-A3B (Alibaba, abril de 2026,
# Apache-2.0), de «expertos»: 35.000 millones de piezas pero solo usa 3.000 por palabra, así que en un procesador
# moderno va casi tan rápida como la de 4B y es mucho más lista (agentes, herramientas, español). Formato IQ4_XS de
# unsloth (17,7 GB): con 32 GB deja sitio al escritorio y al navegador. Mismo formato de herramientas que las demás.
NIVELES = [
    # (memoria mínima en GB, nivel, modelo de Ollama, archivo GGUF, descarga en GB, para qué)
    (30, "muy alta", "qwen3.6:35b-a3b", "Qwen3.6-35B-A3B-UD-IQ4_XS", 17.7, "la más lista, para equipos potentes"),
    (22, "alta", "qwen3.5:9b", "Qwen3.5-9B-Q4_K_M", 5.7, "tareas largas y razonamiento; más lenta"),
    (11, "media", "qwen3.5:4b", "Qwen3.5-4B-Q4_K_M", 2.7, "más lista, para equipos normales"),
    (5.5, "básica", "qwen3.5:2b", "Qwen3.5-2B-Q4_K_M", 1.3, "rápida, para equipos modestos"),
]
# De dónde se baja cada una: versión fija (commit de Hugging Face), tamaño y huella sha256 (las de la API de Hugging
# Face para ese commit, comprobadas el 17/11/2026); si no casa, no se usa.
DESCARGAS = {
    "Qwen3.6-35B-A3B-UD-IQ4_XS": ("unsloth/Qwen3.6-35B-A3B-GGUF", "a483e9e6cbd595906af30beda3187c2663a1118c",
                                  17730509792, "649d7508507b84638732c4f52c24c8b15843c6dca2f3ff793ae07c14a67ebbb3"),
    "Qwen3.5-35B-A3B-UD-IQ4_XS": ("unsloth/Qwen3.5-35B-A3B-GGUF", "bc014a17be43adabd7066b7a86075ff935c6a4e2",
                                  17486174848, "745def087c9ec34d12a94eb9b31eb52dba958b36def510b7e8f6f2e6bf1be123"),
    "Qwen3.5-9B-Q4_K_M": ("unsloth/Qwen3.5-9B-GGUF", "3885219b6810b007914f3a7950a8d1b469d598a5",
                          5680522464, "03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8"),
    "Qwen3.5-4B-Q4_K_M": ("unsloth/Qwen3.5-4B-GGUF", "e87f176479d0855a907a41277aca2f8ee7a09523",
                          2740937888, "00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4"),
    "Qwen3.5-2B-Q4_K_M": ("unsloth/Qwen3.5-2B-GGUF", "f6d5376be1edb4d416d56da11e5397a961aca8ae",
                          1280835840, "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223"),
}
# Las versiones fijadas de cada nivel, de la más nueva a la más vieja. Si alguien tiene una vieja, Markai le ofrece la
# nueva (una sola pregunta); la lista llega con las actualizaciones del sistema, nunca se cambia sola.
VERSIONES = {
    "muy alta": ["Qwen3.6-35B-A3B-UD-IQ4_XS", "Qwen3.5-35B-A3B-UD-IQ4_XS"],
    "alta": ["Qwen3.5-9B-Q4_K_M"],
    "media": ["Qwen3.5-4B-Q4_K_M"],
    "básica": ["Qwen3.5-2B-Q4_K_M"],
}
ARCHIVOS = [a for n in NIVELES for a in VERSIONES[n[1]]]   # de la más potente a la más sencilla; la nueva antes
# (capas, de expertos): para repartir la IA entre la tarjeta de video y el procesador si no cabe entera.
# Comprobado el 17/11/2026 en la cabecera de cada GGUF fijado (block_count: 40, 40, 32, 32, 24; las 35B con
# expert_count 256) y en el config.json de Qwen (num_hidden_layers). Para volver a mirarlo sin bajar la IA: pedir
# solo los primeros MB del .gguf (Range) y leer «<arquitectura>.block_count».
FORMA = {"Qwen3.6-35B-A3B-UD-IQ4_XS": (40, True), "Qwen3.5-35B-A3B-UD-IQ4_XS": (40, True),
         "Qwen3.5-9B-Q4_K_M": (32, False), "Qwen3.5-4B-Q4_K_M": (32, False), "Qwen3.5-2B-Q4_K_M": (24, False)}
CARPETA_IA = "/usr/share/markai/ia"
# Cómo va la descarga de una IA (lo escribe «ia mejorar», como root; lo lee cualquiera)
ESTADO_MEJORA = pathlib.Path(os.environ.get("MARKAI_IA_ESTADO", "/run/markai-ia-mejorar/estado.json"))
VELOCIDAD_NORMAL = 6 * 1024**2   # bytes por segundo de «un internet normal» (unos 50 Mb/s) para decir cuánto tarda
MARGEN_DISCO_GB = 5              # lo que se deja libre además de la IA


def _salida(orden):
    try:
        return subprocess.run(orden, capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def memoria_gb():
    if platform.system() == "Darwin":
        return int(_salida(["sysctl", "-n", "hw.memsize"]) or 0) / 1024**3
    with open("/proc/meminfo") as f:
        for linea in f:
            if linea.startswith("MemTotal:"):
                return int(linea.split()[1]) / 1024**2
    return 0


def chip():
    if platform.system() == "Darwin":
        return _salida(["sysctl", "-n", "machdep.cpu.brand_string"]) or platform.machine()
    try:
        with open("/proc/cpuinfo") as f:
            for linea in f:
                if linea.startswith("model name"):
                    return linea.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.machine()


MOTOR = "/usr/lib/markai/llama/llama-server"
# Tarjetas que no sirven para la IA aunque digan tener Vulkan: las que dibujan con el procesador y las Intel de
# 2012-2015 (hasvk: Ivy Bridge, Haswell, Bay Trail, Broadwell, Cherry Trail), cuyo Vulkan nunca estuvo completo
# (investigación 06/11: la HD 4000 del Asus, fuera).
NO_SIRVEN = re.compile(r"llvmpipe|lavapipe|softpipe|swiftshader|\((?:IVB|HSW|BYT|BDW|CHV)\b|HD Graphics (?:2500|3000|4000)",
                       re.I)
MIN_MIB = 1500  # con menos memoria de video, la IA (1,3 GB) más su lectura no caben y va mejor en el procesador
IA_CONF = pathlib.Path(os.environ.get("MARKAI_IA_CONF", "/etc/markai/ia.conf"))
# La tarjeta que usa el servicio de la IA (la escribe «ia servir» al arrancar; {} = el procesador). Se borra al pararlo.
TARJETA_IA = pathlib.Path(os.environ.get("MARKAI_IA_TARJETA", "/run/markai-ia/tarjeta.json"))


# Con memoria propia: NVIDIA, Radeon RX/Pro y las Arc de verdad (A380, A770, B580, Pro A60…). Amigo de JC 27/11 (Intel
# Core Ultra): su Arc integrada («Intel(R) Arc(tm) Graphics (MTL)») contaba como tarjeta dedicada y Vulkan le da como
# «memoria de video» ~3/4 de la memoria del equipo: con 16 GB se le ofrecía la IA alta (5,7 GB) por la tarjeta, que en
# realidad sale de la misma memoria que el escritorio, el oído y la voz.
DEDICADA = re.compile(r"NVIDIA|GeForce|Quadro|RTX|GTX|Radeon (?:RX|Pro)|Arc(?:\(tm\)|™)?\s+(?:Pro\s+)?[AB]\d{2,3}\b",
                      re.I)


def es_dedicada(nombre):
    """¿Tiene memoria propia? Las integradas (Intel UHD/Iris/Arc integrada, Radeon de los Ryzen) usan la del equipo."""
    return bool(DEDICADA.search(str(nombre or "")))


def tarjeta_util(listado):
    """La salida de «llama-server --list-devices» → (dispositivo, nombre, MiB) de la tarjeta que vale la pena usar,
    o None. Si hay varias, la dedicada (NVIDIA, Radeon RX, Arc) antes que la integrada, y luego la de más memoria."""
    buenas = []
    for linea in listado.splitlines():
        m = re.match(r"\s*(\S+): (.+) \((\d+) MiB, (\d+) MiB free\)\s*$", linea)
        if m and not NO_SIRVEN.search(linea) and int(m.group(3)) >= MIN_MIB:
            dedicada = es_dedicada(m.group(2))
            buenas.append((dedicada, int(m.group(3)), m.group(1), m.group(2)))
    if not buenas:
        return None
    _, mib, dispositivo, nombre = max(buenas)
    return dispositivo, nombre, mib


def _gpu_apagada():
    """GPU=no en /etc/markai/ia.conf: la IA no usa la tarjeta (por si una da problemas)."""
    try:
        return any(l.strip().lower() in ("gpu=no", "gpu=0", "gpu=false") for l in IA_CONF.read_text().splitlines())
    except OSError:
        return False


def tarjeta_grafica():
    """La tarjeta de video que la IA puede usar DE VERDAD (con Vulkan, también sin el controlador de NVIDIA); en Mac
    la memoria ya es compartida. Revisión 17/11: se proponía la muy alta por una tarjeta que el servicio de la IA no
    veía, y se iba toda al procesador. Por eso manda lo que vio el propio servicio al arrancar (TARJETA_IA); si no
    está en marcha, se mira igual que él. Con GPU=no o sin tarjeta que sirva, la IA se elige solo por la memoria."""
    if platform.system() == "Darwin" or not os.path.exists(MOTOR) or _gpu_apagada():
        return None
    try:
        vista = json.loads(TARJETA_IA.read_text())
        if isinstance(vista, dict):
            if not vista.get("dispositivo"):
                return None
            return {"dispositivo": vista["dispositivo"], "nombre": vista.get("nombre", ""),
                    "memoria_gb": round(float(vista.get("mib", 0)) / 1024, 1),
                    "integrada": not es_dedicada(vista.get("nombre", ""))}
    except (OSError, ValueError, TypeError):
        pass
    t = tarjeta_util(_salida([MOTOR, "--list-devices"]) or "")
    return {"dispositivo": t[0], "nombre": t[1], "memoria_gb": round(t[2] / 1024, 1),
            "integrada": not es_dedicada(t[1])} if t else None


def procesador_rapido():
    """En PC, los procesadores sin AVX2 (anteriores a 2013-2015, como el i7-3537U) van con la IA básica: con más,
    cada respuesta tardaría demasiado. ARM y Mac no tienen esa limitación."""
    if platform.machine() not in ("x86_64", "AMD64"):
        return True
    try:
        with open("/proc/cpuinfo") as f:
            return " avx2" in f.read()
    except OSError:
        return False


def proponer(memoria, memoria_grafica, apple, rapido=True):
    """Por memoria total del equipo; en PC sin AVX2, como mucho la básica. Con una tarjeta de video que sirve, la
    tarjeta hace el trabajo (también en un procesador viejo): 4 GB → la media, 7 GB → la alta, 12 GB (con 16 GB de
    memoria, para lo que no quepa en la tarjeta) → la muy alta."""
    opciones = [n for n in NIVELES if (memoria if apple else memoria) >= n[0]]
    if not rapido:
        opciones = opciones[-1:]
    umbral = {"muy alta": 12, "alta": 7, "media": 3.5, "básica": 1.4}
    # la muy alta no cabe entera en 12 GB: parte va al procesador, que tiene que ser moderno (AVX2)
    por_tarjeta = [n for n in NIVELES if memoria_grafica >= umbral[n[1]] and (n[1] != "muy alta" or (memoria >= 15
                                                                                                    and rapido))]
    mejor = [o for o in (opciones[:1] + por_tarjeta[:1]) if o]
    return min(mejor, key=NIVELES.index) if mejor else None


def instaladas():
    """Las IA (GGUF) que ya están en el equipo, de la más potente a la más sencilla (de un nivel, la nueva antes)."""
    return [a for a in ARCHIVOS if os.path.exists(f"{CARPETA_IA}/{a}.gguf")]


def nivel_de(archivo):
    return next((n for n, versiones in VERSIONES.items() if archivo in versiones), None)


def gb_de(archivo):
    return round(DESCARGAS[archivo][2] / 1e9, 1) if archivo in DESCARGAS else 0


def minutos_de(archivo, velocidad=VELOCIDAD_NORMAL):
    """Cuánto tarda en bajar con un internet normal, redondeado a 5 minutos (como mínimo 5)."""
    segundos = DESCARGAS[archivo][2] / velocidad if archivo in DESCARGAS else 0
    return max(5, int(math.ceil(segundos / 60 / 5) * 5))


def plan_mejora(nivel=None, info=None):
    """Qué IA bajar si la persona dice «mejora tu IA» (o la del nivel que dijo). Solo mira, no baja nada.
    → {"ok": True, "tipo": mejorar|actualizar, "nivel", "archivo", "gb", "minutos"}
    o {"ok": False, "motivo": justo|no_da|ya|sin_sitio, ...datos para la frase}."""
    r = info or revisar()
    orden = [n[1] for n in NIVELES]
    propuesta = (r.get("propuesta") or {}).get("nivel")
    if propuesta not in orden:
        return {"ok": False, "motivo": "justo"}
    nivel = str(nivel or "").strip().lower().replace("_", " ")
    objetivo = nivel if nivel in orden else propuesta
    if orden.index(objetivo) < orden.index(propuesta):
        return {"ok": False, "motivo": "no_da", "nivel": objetivo, "propuesta": propuesta}
    hay = [a for a in r.get("instaladas", []) if a in ARCHIVOS]
    nuevo = VERSIONES[objetivo][0]
    if nuevo in hay:
        return {"ok": False, "motivo": "ya", "nivel": objetivo}
    tipo = "actualizar" if any(a in hay for a in VERSIONES[objetivo]) else "mejorar"
    mejor = min((orden.index(nivel_de(a)) for a in hay), default=len(orden))
    if tipo == "mejorar" and mejor <= orden.index(objetivo):   # ya tiene una igual o más potente
        return {"ok": False, "motivo": "ya", "nivel": orden[mejor]}
    hace_falta = gb_de(nuevo) + MARGEN_DISCO_GB
    libres = r.get("disco_ia_gb", r.get("disco_libre_gb", 0))
    if libres < hace_falta:
        return {"ok": False, "motivo": "sin_sitio", "nivel": objetivo, "hace_falta": round(hace_falta),
                "libres": round(libres)}
    return {"ok": True, "tipo": tipo, "nivel": objetivo, "archivo": nuevo, "gb": gb_de(nuevo),
            "minutos": minutos_de(nuevo)}


def oferta(info=None):
    """La IA que Markai puede ofrecer sin que se la pidan (una vez): la que le va al equipo si aún no la tiene, o la
    versión nueva de la que tiene. None si no hay nada que ofrecer (o si esto no es Markai OS). Nunca se baja sola."""
    if not os.path.isdir(CARPETA_IA):
        return None
    plan = plan_mejora(None, info)
    return plan if plan.get("ok") else None


def estado_mejora():
    """Cómo va la descarga de una IA ({"fase", "nivel", "hecho", "total", "falta_s", ...}) o None."""
    try:
        datos = json.loads(ESTADO_MEJORA.read_text())
        return datos if isinstance(datos, dict) else None
    except (OSError, ValueError):
        return None


def reparto(tamano_gb, capas, de_expertos, memoria_grafica_gb, margen=1.5):
    """Los argumentos de llama.cpp para usar la tarjeta: entera si cabe (-ngl 99). Si no cabe y es de expertos, lo
    común va en la tarjeta y los expertos de algunas capas se quedan en el procesador (--n-cpu-moe), que es lo que
    menos se nota; si no es de expertos, solo las capas que caben. margen: lo que ocupa la memoria de la conversación."""
    libre = max(0.0, memoria_grafica_gb - margen)
    if tamano_gb <= libre:
        return ["-ngl", "99"]
    if de_expertos:
        fuera = min(capas, int(math.ceil(capas * (1 - libre / tamano_gb))) + 1)
        return ["-ngl", "99", "--n-cpu-moe", str(fuera)]
    dentro = int(capas * libre / tamano_gb)
    return ["-ngl", str(dentro)] if dentro > 0 else []


def revisar():
    sistema = {"Darwin": "Mac", "Linux": "Linux"}.get(platform.system(), platform.system())
    if sistema == "Linux" and os.path.exists("/etc/os-release"):
        with open("/etc/os-release") as f:
            datos = dict(l.strip().split("=", 1) for l in f if "=" in l)
        sistema = datos.get("PRETTY_NAME", "Linux").strip('"')
        version = datos.get("VERSION_ID", "").strip('"')
        if version and version not in sistema:
            sistema += " " + version
    memoria = memoria_gb()
    grafica = tarjeta_grafica()
    disco = shutil.disk_usage(os.path.expanduser("~")).free / 1024**3
    disco_ia = shutil.disk_usage(CARPETA_IA if os.path.isdir(CARPETA_IA) else "/").free / 1e9
    apple = platform.system() == "Darwin" and platform.machine() == "arm64"
    # una integrada acelera, pero su «memoria de video» es la del equipo: la IA se elige por la memoria (amigo 27/11)
    propia = grafica["memoria_gb"] if grafica and not grafica.get("integrada") else 0
    propuesta = proponer(memoria, propia, apple, procesador_rapido())
    aviso = None
    if propuesta and disco < propuesta[4] + 5:
        aviso = f"Hay {disco:.0f} GB libres; la IA necesita {propuesta[4]} GB y conviene dejar margen."
    if not propuesta:
        aviso = "Este equipo es justo para IA local. Se puede usar solo con la IA grande por internet."
    return {
        "sistema": sistema, "chip": chip(), "memoria_gb": round(memoria, 1), "grafica": grafica,
        "disco_libre_gb": round(disco, 1), "disco_ia_gb": round(disco_ia, 1), "ollama": bool(shutil.which("ollama")), "instaladas": instaladas(),
        "propuesta": dict(zip(["memoria_min", "nivel", "modelo", "archivo", "descarga_gb", "para_que"], propuesta)) if propuesta else None,
        "aviso": aviso,
    }


if __name__ == "__main__":
    r = revisar()
    print(f"Equipo: {r['sistema']} · {r['chip']} · {r['memoria_gb']} GB de memoria · {r['disco_libre_gb']} GB libres")
    if r["grafica"]:
        print(f"Gráfica: {r['grafica']['nombre']} ({r['grafica']['memoria_gb']} GB)")
    if r["propuesta"]:
        p = r["propuesta"]
        print(f"Propuesta: IA {p['nivel']} → {p['modelo']} ({p['descarga_gb']} GB): {p['para_que']}")
    if r["aviso"]:
        print(f"Ojo: {r['aviso']}")
    if "--json" in os.sys.argv:
        print(json.dumps(r, ensure_ascii=False))
