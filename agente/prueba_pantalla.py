# SPDX-License-Identifier: GPL-3.0-or-later
"""Ataca la pantalla del navegador como lo haría una web maliciosa y después hace un recorrido real con ✅ y ❌.

Uso: python3 prueba_pantalla.py      (arranca su propio servidor con carpeta y configuración de prueba)
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

AQUI = pathlib.Path(__file__).parent
PUERTO = 8790
BASE = f"http://127.0.0.1:{PUERTO}"


def pedir(ruta, metodo="GET", cabeceras=None, cuerpo=None):
    pedido = urllib.request.Request(BASE + ruta, method=metodo, headers=cabeceras or {},
                                    data=cuerpo.encode() if isinstance(cuerpo, str) else cuerpo)
    try:
        with urllib.request.urlopen(pedido, timeout=10) as r:
            return r.status, dict(r.headers), r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode()


def main():
    temporal = pathlib.Path(tempfile.mkdtemp(prefix="markai-pantalla-"))
    entorno = {**os.environ, "MARKAI_PUERTO": str(PUERTO), "MARKAI_SIN_NAVEGADOR": "1",
               "MARKAI_CONFIG": str(temporal / "config.json"), "MARKAI_TRABAJO": str(temporal / "trabajo")}
    servidor = subprocess.Popen([sys.executable, "-u", str(AQUI / "servidor.py")], env=entorno,
                                stdout=subprocess.PIPE, text=True)
    token = None
    for linea in servidor.stdout:
        if "?t=" in linea:
            token = linea.strip().split("?t=")[1]
            break
    bien = 0
    casos = []
    try:
        J = {"Content-Type": "application/json"}
        T = {"X-Markai-Token": token}
        ataques = [
            ("página sin código", "/", "GET", {}, None, 403),
            ("página con código malo", "/?t=malo", "GET", {}, None, 403),
            ("página con código", f"/?t={token}", "GET", {}, None, 200),
            ("datos sin código", "/api/estado", "GET", {}, None, 403),
            ("datos con código", "/api/estado", "GET", T, None, 200),
            ("orden desde otra web (Origin)", "/api/pedido", "POST", {**T, **J, "Origin": "https://web-mala.com"}, '{"texto":"x"}', 403),
            ("orden desde otra web (Sec-Fetch-Site)", "/api/pedido", "POST", {**T, **J, "Sec-Fetch-Site": "cross-site"}, '{"texto":"x"}', 403),
            ("web disfrazada de 127.0.0.1 (Host)", "/api/estado", "GET", {**T, "Host": f"web-mala.com:{PUERTO}"}, None, 403),
            ("formulario escondido (sin JSON)", "/api/pedido", "POST", {**T, "Content-Type": "application/x-www-form-urlencoded"}, "texto=x", 403),
            ("formulario de otra web sin código", "/api/aprobar", "POST", {"Content-Type": "text/plain", "Origin": "https://web-mala.com"}, '{"id":1,"ok":true}', 403),
            ("✅ sin código", "/api/aprobar", "POST", J, '{"id":1,"ok":true}', 403),
        ]
        for nombre, ruta, metodo, cab, cuerpo, esperado in ataques:
            codigo, cabeceras, _ = pedir(ruta, metodo, cab, cuerpo)
            ok = codigo == esperado
            bien += ok
            casos.append(f"{'✓' if ok else '✗'} {nombre}: {codigo} (esperado {esperado})")
        _, cabeceras, _ = pedir(f"/?t={token}")
        ok = cabeceras.get("X-Frame-Options") == "DENY" and "frame-ancestors 'none'" in cabeceras.get("Content-Security-Policy", "")
        bien += ok
        casos.append(f"{'✓' if ok else '✗'} no se puede meter dentro de otra web (contra clics engañados)")

        # Recorrido real: configurar, pedir algo que necesita ✅ (borrar), decir que no, luego que sí.
        pedir("/api/config", "POST", {**T, **J}, json.dumps({"nombre": "Prueba", "modelo": "qwen3.5:9b", "ia_grande": False}))
        nota = temporal / "trabajo" / "nota.txt"
        nota.parent.mkdir(parents=True, exist_ok=True)
        nota.write_text("hola")
        for respuesta in (False, True):
            visto = len(json.loads(pedir("/api/eventos?desde=0", cabeceras=T)[2])["eventos"])
            pedir("/api/pedido", "POST", {**T, **J}, json.dumps({"texto": "Borra el archivo nota.txt (muévelo a la papelera)"}))
            limite = time.time() + 240
            while time.time() < limite:
                eventos = json.loads(pedir(f"/api/eventos?desde={visto}", cabeceras=T)[2])["eventos"]
                for ev in eventos:
                    if ev["tipo"] == "pide_ok" and not ev.get("_respondido"):
                        pedir("/api/aprobar", "POST", {**T, **J}, json.dumps({"id": ev["id"], "ok": respuesta}))
                        ev["_respondido"] = True
                visto += len(eventos)
                if any(ev["tipo"] == "listo" for ev in eventos):
                    break
                time.sleep(1)
            borrado = not nota.exists()
            ok = borrado == respuesta
            bien += ok
            casos.append(f"{'✓' if ok else '✗'} con {'✅' if respuesta else '❌'} el archivo {'se borra' if borrado else 'se queda'}")
        registro = (AQUI / "registro" / "registro.jsonl").read_text()
        ok = '"pantalla_rechazo"' in registro
        bien += ok
        casos.append(f"{'✓' if ok else '✗'} los intentos rechazados quedan en el registro")
    finally:
        servidor.terminate()
    print("\n".join(casos))
    print(f"\n{bien}/{len(casos)} bien")
    sys.exit(0 if bien == len(casos) else 1)


if __name__ == "__main__":
    main()
