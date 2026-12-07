# SPDX-License-Identifier: GPL-3.0-or-later
# prueba_alucinacion.py · ¿el oído se inventa «Markai, …» en silencio, ruido o voz ajena? Debe dar 0. Uso: python3 prueba_alucinacion.py /usr/lib/markai/escuchar
import sys, subprocess, wave, os, importlib.machinery, importlib.util
sys.path.insert(0, "/usr/lib/markai/voz/py")
import numpy as np
l = importlib.machinery.SourceFileLoader("e", sys.argv[1]); e = importlib.util.module_from_spec(importlib.util.spec_from_loader("e", l)); l.exec_module(e)
def guarda(y):
    o = wave.open("/tmp/a.wav", "wb"); o.setnchannels(1); o.setsampwidth(2); o.setframerate(16000); o.writeframes(y.astype(np.int16).tobytes()); o.close()
rng = np.random.default_rng(3)
pruebas = {"silencio": np.zeros(16000 * 3), "ruido suave": rng.normal(0, 300, 16000 * 3), "ruido fuerte": rng.normal(0, 3000, 16000 * 3),
           "zumbido": 2000 * np.sin(np.arange(16000 * 3) / 16000 * 2 * np.pi * 50)}
for frase in ["Y ahora pasamos a la información del tiempo para mañana.", "Pon la mesa que ya vamos a cenar.", "Hace mucho frío en la calle."]:
    subprocess.run(["/usr/lib/markai/decir", "--guardar", "/tmp/v.wav", frase], env=dict(os.environ, MARKAI_VOZ="em_alex"), check=True)
    w = wave.open("/tmp/v.wav"); x = np.frombuffer(w.readframes(w.getnframes()), np.int16); r = w.getframerate()
    pruebas["voz ajena: " + frase[:25]] = np.interp(np.arange(0, len(x), r / 16000), np.arange(len(x)), x)
peligro = 0
for nombre, y in pruebas.items():
    guarda(y)
    for m in ("rapido.bin", "modelo.bin"):
        t = e.oir("/tmp/a.wav", m)
        mala = bool(e.NOMBRE.match(t))
        peligro += mala
        print(f"{'⚠' if mala else '·'} {nombre:35} {m:11} «{t}»")
print("activaciones falsas:", peligro)
