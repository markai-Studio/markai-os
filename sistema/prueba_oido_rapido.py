# SPDX-License-Identifier: GPL-3.0-or-later
# ¿El oído rápido acierta las órdenes conocidas? ¿Cuánto tiempo ahorra? (voz sintética em_alex y ef_dora)
import sys, subprocess, wave, os, time, importlib.machinery, importlib.util
sys.path.insert(0, "/usr/lib/markai/voz/py"); sys.path.append("/usr/lib/markai")
import numpy as np
l = importlib.machinery.SourceFileLoader("e", "/usr/lib/markai/escuchar")
e = importlib.util.module_from_spec(importlib.util.spec_from_loader("e", l)); l.exec_module(e)
import rutas
ORDENES = ["¿Qué hora es?", "Sube el volumen", "Baja el volumen", "Abre la calculadora", "Cierra la calculadora", "Silencia el sonido",
           "¿Cuánto es 15 por 12?", "Pon un temporizador de cinco minutos", "¿Cuánta batería queda?", "Haz una captura de pantalla",
           "¿Qué día es hoy?", "Sube el brillo", "Abre el navegador", "Busca el archivo del contrato", "Convierte cinco kilómetros a metros",
           "¿A qué wifi estoy conectado?", "Deshaz eso", "Activa el sonido", "Baja el brillo", "Abre el editor de texto"]
def wav(texto, voz):
    subprocess.run(["/usr/lib/markai/decir", "--guardar", "/tmp/v.wav", "Markai, " + texto], env=dict(os.environ, MARKAI_VOZ=voz), check=True)
    w = wave.open("/tmp/v.wav"); x = np.frombuffer(w.readframes(w.getnframes()), np.int16); r = w.getframerate()
    y = np.interp(np.arange(0, len(x), r / 16000), np.arange(len(x)), x).astype(np.int16)
    o = wave.open("/tmp/f.wav", "wb"); o.setnchannels(1); o.setsampwidth(2); o.setframerate(16000); o.writeframes(y.tobytes()); o.close()
for voz in ["em_alex", "ef_dora"]:
    bien = rapidas = 0; t_rapido = t_fiable = 0
    for texto in ORDENES:
        wav(texto, voz)
        t0 = time.time(); rap = e.oir("/tmp/f.wav", "rapido.bin"); t1 = time.time()
        fia = e.oir("/tmp/f.wav"); t2 = time.time()
        t_rapido += t1 - t0; t_fiable += t2 - t1
        orden = e.NOMBRE.sub("", rap).strip()
        usa_rapido = bool(e.NOMBRE.match(rap)) and e.es_orden_conocida(orden)
        quiero = rutas.buscar(texto)
        sale = rutas.buscar(orden if usa_rapido else e.NOMBRE.sub("", fia).strip())
        ok = sale is not None and quiero is not None and sale[:3] == quiero[:3] if quiero else sale is None
        bien += bool(ok); rapidas += usa_rapido
        if not ok: print(f"  ✗ {voz} «{texto}» → rápido «{rap}» fiable «{fia}»")
    n = len(ORDENES)
    print(f"{voz}: acierta {bien}/{n} · el rápido basta en {rapidas}/{n} · oído rápido {1000*t_rapido/n:.0f} ms vs fiable {1000*t_fiable/n:.0f} ms por orden")
