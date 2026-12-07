# SPDX-License-Identifier: GPL-3.0-or-later
"""fondo · «quítale el fondo» (JC 19/11): una copia en PNG con el fondo transparente, al lado de la foto. Sin internet.

Con U²-Net pequeño (u2netp, Apache-2.0, 4,4 MB, v3/sistema/modelos) y onnxruntime (python3-onnxruntime, ya viene en la
ISO para el oído). Pensado para un equipo flojo (el Asus: 2 núcleos, sin AVX2): el modelo mira la foto a 320×320 y la
máscara se agranda al tamaño de la foto. Se carga solo al pedirlo y se suelta al acabar (no ocupa memoria el resto del
tiempo). Antes de cargarlo se comprueba su huella (sha256): un modelo cambiado o roto no se usa.
Nunca se pisa nada: la original sigue igual y la nueva es «foto (sin fondo).png».
"""
import hashlib
import os
import pathlib

import frenos
import herramientas as h

MODELO = pathlib.Path(os.environ.get("MARKAI_FONDO", pathlib.Path(__file__).resolve().parent.parent / "sistema" /
                                     "modelos" / "u2netp.onnx"))
# la misma huella que fija hacer-iso-ubuntu.sh (y el md5 que fija rembg: 8e83ca70e441ab06c318d82300c84806)
HUELLA = "309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8"
LADO_MODELO = 320
LADO_MAX = 4096   # fotos más grandes se hacen a este lado (una de 48 MP en RGBA serían ~200 MB de memoria)
MEDIA = (0.485, 0.456, 0.406)
DESVIO = (0.229, 0.224, 0.225)


def _huella(ruta):
    s = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(1 << 20), b""):
            s.update(trozo)
    return s.hexdigest()


def disponible():
    """None si se puede, o la frase de por qué no."""
    try:
        import numpy  # noqa: F401
        import onnxruntime  # noqa: F401
    except ImportError:
        return h.t_("fondo_sin_motor")
    if not MODELO.is_file():
        return h.t_("fondo_sin_modelo")
    return None


def _sesion():
    import onnxruntime as ort
    if _huella(MODELO) != HUELLA:
        raise ValueError("huella")
    opciones = ort.SessionOptions()
    # el Asus tiene 2 núcleos: los dos para esto (dura unos segundos), uno solo dentro de cada operación pequeña
    opciones.intra_op_num_threads = max(1, min(2, os.cpu_count() or 1))
    opciones.inter_op_num_threads = 1
    opciones.log_severity_level = 3
    return ort.InferenceSession(str(MODELO), sess_options=opciones, providers=["CPUExecutionProvider"])


def mascara(imagen, sesion=None):
    """La foto (PIL, RGB) → la máscara (PIL «L», mismo tamaño): 255 lo que se queda, 0 el fondo."""
    import numpy as np
    from PIL import Image
    sesion = sesion or _sesion()
    chica = imagen.convert("RGB").resize((LADO_MODELO, LADO_MODELO), Image.BILINEAR)
    x = np.asarray(chica, dtype=np.float32) / 255.0
    x = (x - np.array(MEDIA, dtype=np.float32)) / np.array(DESVIO, dtype=np.float32)
    x = x.transpose(2, 0, 1)[np.newaxis, ...].astype(np.float32)
    salida = sesion.run(None, {sesion.get_inputs()[0].name: x})[0][0, 0]
    bajo, alto = float(salida.min()), float(salida.max())
    salida = (salida - bajo) / (alto - bajo) if alto > bajo else np.zeros_like(salida)
    m = Image.fromarray((salida * 255).clip(0, 255).astype(np.uint8), mode="L")
    return m.resize(imagen.size, Image.BILINEAR)


def quitar(trabajo, archivo):
    """Una copia en PNG sin fondo al lado de la foto («playa (sin fondo).png»)."""
    import fotos
    trabajo = pathlib.Path(trabajo)
    falta = disponible()
    if falta:
        return h.Resultado(falta, ok=False, motivo="sin_fondo")
    abierto, fallo = fotos._abrir(trabajo, archivo)
    if fallo:
        return fallo
    ruta, imagen, Image = abierto
    if max(imagen.size) > LADO_MAX:
        imagen.thumbnail((LADO_MAX, LADO_MAX), Image.LANCZOS)
    try:
        sesion = _sesion()
    except ValueError:
        return h.Resultado(h.t_("fondo_modelo_roto"), ok=False, motivo="sin_fondo")
    except Exception:   # onnxruntime sin poder cargar el modelo (memoria, procesador): se dice, no se rompe el turno
        return h.Resultado(h.t_("fondo_no_pude"), ok=False, motivo="sin_fondo")
    try:
        m = mascara(imagen, sesion)
    finally:
        del sesion   # la memoria del modelo, fuera ya
    copia = imagen.convert("RGBA")
    if imagen.mode in ("RGBA", "LA", "PA"):   # lo que ya era transparente sigue siéndolo
        from PIL import ImageChops
        m = ImageChops.multiply(m, imagen.convert("RGBA").getchannel("A"))
    copia.putalpha(m)
    import comprimidos
    destino = comprimidos.libre(ruta.parent, f"{ruta.stem} (sin fondo)", ".png")
    # sin exif (ni la ubicación ni el modelo del celular) y sin «optimize»: con una foto de 12 MP tardaba 3,8 s en
    # guardar (0,6 s así) por un 12 % menos de peso
    copia.save(destino, "PNG", compress_level=6)
    h.PASOS.append({"tipo": "nuevo", "ruta": str(destino)})
    frenos.archivo_creado(destino)
    dicho = h._relativa(trabajo.resolve(), destino)
    return h.Resultado(h.t_("fondo_listo", archivo=dicho), datos={"archivo": dicho, "ruta": str(destino)})
