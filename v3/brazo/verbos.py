# SPDX-License-Identifier: GPL-3.0-or-later
"""verbos · el corazón del brazo, sin D-Bus (se prueba en el Mac con un sistema falso).

    permiso(llamador, verbo, args_json)                       → (ficha | None, resultado si se niega)
    hacer(llamador, verbo, args_json, ficha, al_paso, clave)  → {"ok", "texto", "motivo"?, "datos"?, "deshacer"?}

Quién llama lo averigua servicio.py (uid, si es el núcleo de esa persona, polkit, sesión activa y bloqueo) y lo
pasa en un `Llamador`. Aquí se decide con eso; nunca se fía de nada que diga el propio llamador.
Todo lo que pasa (aceptado o no) va al registro de auditoría, sin la clave del wifi ni las fichas.
Los textos son para personas: nada técnico; el detalle va al registro.
"""
import dataclasses
import hmac
import json
import logging
import os
import re
import threading
import time

import canal
import formas_root
import fuentes_oficiales
import reglas
from fichas import Fichas
from reglas import ArgumentosMalos

log = logging.getLogger("markai.brazo")

ORIGENES = {"Debian", "Ubuntu"}  # de dónde se instala con apt (origen de la versión candidata, firmada); Markai OS 1 va sobre Ubuntu
VIGENCIA_REVISION = 3600.0     # controladores.instalar solo con una revisión de hace menos de una hora
# La descarga de una IA: una unidad aparte de systemd, de fondo (tarda de minutos a una hora). Deja cómo va en
# /run/markai-ia-mejorar/estado.json, que el núcleo lee; «ia.cancelar» la para.
UNIDAD_IA = "markai-ia-mejorar"
PROGRAMA_IA = "/usr/lib/markai/ia"
APT_OPCIONES = ["-o", "APT::Status-Fd=1", "-o", "DPkg::Lock::Timeout=120",
                "-o", "Dpkg::Options::=--force-confdef", "-o", "Dpkg::Options::=--force-confold"]

# Cuando el complemento falla (Asus 23/11): la causa una sola vez y sin volver a ofrecerlo (el núcleo no lo reofrece
# en un rato al ver el motivo «fallo_hp»)
HP_NO_ABRE = ("El complemento de HP se bajó con su firma, pero no se pudo abrir en este equipo. No es tu impresora ni "
              "tu internet. Lo he dejado como estaba.")
HP_NO_INSTALA = ("El instalador de HP no terminó en este equipo (no es tu impresora ni tu internet). Lo he dejado "
                 "como estaba.")

# El complemento de HP (JC 20/11): su web oficial (la misma que usa hp-plugin, pluginhandler.PLUGIN_FALLBACK_LOCATION),
# un tope de tamaño, dónde dice HPLIP si está puesto y las llaves de HP con sus huellas completas. Llaves sacadas de
# keyserver.ubuntu.com el 20/11 y comprobadas contra estas huellas (las publica HP; 4ABA… la usa también Arch para
# hplip y 82FF… es la nueva desde 2025, lp#2120738). Las dos dicen «HPLIP (HP Linux Imaging and Printing)
# <hplip@hp.com>».
# JC 20/11 en el Asus: la web de HP contesta 403 a curl (deja pasar solo navegadores). Primero la copia de OpenPrinting
# (Linux Foundation; trae la misma firma de HP, comprobada con gpgv el 20/11) y luego la de HP. Da igual de dónde
# venga: sin la firma de HP no se ejecuta.
HP_FUENTES = ("https://www.openprinting.org/download/printdriver/auxfiles/HP/plugins/",
              "https://developers.hp.com/sites/default/files/")
HP_TOPE = 200_000_000
HP_ESTADO = "/var/lib/hp/hplip.state"
HP_HUELLAS = {"82FFA7C6AA7411D934BDE173AC69536A2CF3A243", "4ABA2F66DBD5A95894910E0673D770CDA59047B9"}
HP_LLAVES = """
-----BEGIN PGP PUBLIC KEY BLOCK-----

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
6saq
=0wLi
-----END PGP PUBLIC KEY BLOCK-----
-----BEGIN PGP PUBLIC KEY BLOCK-----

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
SZrBNxqApLCGJTE=
=6+zy
-----END PGP PUBLIC KEY BLOCK-----
"""

# La actualización de Markai por internet (beta pública, 25/11; canal.py). Tras comprobarlo todo, markai-actualizar la
# pone en una unidad aparte, de fondo: al terminar vuelve a arrancar el brazo y el núcleo (plantilla.sh), así que
# no se puede esperar aquí dentro. Si falla a medias, se deshace solo (markai-actualizar --del-canal).
UNIDAD_MARKAI = "markai-actualizar-canal"
ACTUALIZAR = "/usr/sbin/markai-actualizar"
MARKAI_NO = {
    "sin_canal": "Las actualizaciones de Markai por internet aún no están activadas en este equipo.",
    "medida": "Estás en una conexión que cobra por datos. Pongo la actualización de Markai cuando estés en un wifi "
              "normal.",
    "red": "No pude bajar la actualización de Markai. ¿Hay internet?",
    "web": "La web de las actualizaciones de Markai no contesta bien ahora. Lo intento más tarde.",
    "a_medias": "La descarga de la actualización de Markai se cortó a medias. No puse nada; lo intento más tarde.",
    "firma": "Lo que bajé no lleva la firma de Markai Studio, así que no lo pongo.",
    "hash": "Lo que bajé no es lo que firmó Markai Studio, así que no lo pongo.",
    "repetido": "Me ofrecieron una actualización más vieja que la última que vi, así que no la pongo.",
    "caducado": "No he podido comprobar si hay novedades de Markai: la web de las actualizaciones no está al día. No "
                "puse nada; lo intento más tarde.",
    "vieja": "Markai ya está al día: no hay una versión más nueva que la tuya.",
    "minima": "Tu Markai es demasiado viejo para saltar directamente a esta versión. Pide a Markai Studio la "
              "actualización de en medio.",
    "cambio": "La actualización de Markai cambió desde que te pregunté. No puse nada: te ofrezco la nueva en un rato.",
}
MARKAI_MOTIVO = {"tope": "web", "disco": "fallo", "formato": "firma"}

# La foto del sistema (JC 24/11): sin ella no se hace el cambio grande (es lo que deja volver atrás)
FOTO_NO = "No pude guardar la foto del sistema de antes (¿el disco está lleno?), así que no lo toco."
# KDE Connect (JC 24/11): sus puertos, solo para la subred de la conexión de ahora y con el botón (revisión 24/11).
PUERTOS_CELULAR = "1714:1764"
# JC 25/11: Syncthing (v3/nucleo/equipos.py): un puerto por persona del equipo (22000-22099, tcp y quic/udp) y los
# anuncios de la red de casa (21027/udp)
PUERTOS_EQUIPOS = (("tcp", "22000:22099"), ("udp", "22000:22099"), ("udp", "21027"))
# Las reglas que abría la primera versión (las tres de direcciones privadas, para siempre): cerrar las quita también
REDES_VIEJAS = ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")
# Zonas de NetworkManager en las que nunca se abren (las demás, o sin zona, con el botón y el nombre de la red)
ZONAS_FUERA = {"public", "external", "block", "drop", "dmz"}
# Como mucho una foto «manual» por hora: una IA engañada no puede echar las buenas a fuerza de tomar fotos nuevas
FOTO_MANUAL_CADA = 3600

# Revisión 28/11 (M-c): root con la contraseña de la persona además del código (polkit, org.markai.brazo.terminal, con
# la orden en el mensaje). ENCENDIDO de fábrica por recomendación de la revisión 28/11, pendiente de que JC lo confirme:
# si dice que no, basta con poner False.
TERMINAL_ROOT_CON_CONTRASENA = True
# La terminal con permiso (JC 27/11): el código de cada orden vale 5 minutos, una vez, y se tira tras 2 intentos malos
RETO_VIGENCIA = 300.0
RETO_FALLOS = 2
RETOS_POR_PERSONA = 4
ESPERA_TERMINAL = 30 * 60     # una orden de administrador, como mucho
TOPE_SALIDA_TERMINAL = 8000   # letras de lo que salió que vuelven al núcleo (principio y final)
TERMINAL_FUERA = ("Como administrador solo hago unas cosas concretas (instalar o actualizar programas, añadir un "
                  "repositorio y su llave, flatpak para todo el equipo, encender o apagar un servicio). Esa orden no "
                  "es una de ellas, así que no la ejecuto.")
TERMINAL_YA_EXISTE = ("Esa fuente de programas o esa llave ya existen en el equipo; no las piso. Si hay que cambiarlas, "
                      "es mejor hacerlo a mano.")
TERMINAL_NO = ("Esa orden toca algo que no se hace nunca, ni con código (los frenos de Markai, el sistema entero o un "
               "disco). No la ejecuto.")

TEXTOS = {
    "no_autorizado": "Eso no me lo puede pedir nadie más que tu Markai.",
    "bloqueada": "La pantalla está bloqueada. Desbloquéala y lo hago.",
    "sin_sesion": "Solo lo hago con alguien delante del equipo.",
    "sin_ficha": "Para eso necesito antes tu «sí».",
    "argumentos": "No he entendido bien qué hay que hacer.",
    "no_existe": "Eso no lo puedo hacer.",
    "fallo": "No ha salido bien. Lo he dejado como estaba.",
    "ocupado": "Estoy terminando otra cosa del sistema. En cuanto acabe, lo hago.",
    "codigo": "El código no coincide, así que no ejecuto la orden.",
    "contrasena_cancelada": "Cancelaste la contraseña: no cambié nada.",
    "contrasena_tiempo": "Pasó el tiempo para escribir la contraseña: no cambié nada.",
    "contrasena": "La contraseña no se aceptó: no cambié nada.",
    "no_es_de_markai": "Esa fuente de programas no la añadió Markai, así que no la quito.",
    # JC 29/11: el nivel de las cuentas estándar
    "no_admin": "Eso lo hace el administrador del equipo.",
    "cuenta_no_existe": "Esa cuenta no existe en este equipo.",
    "cuenta_admin": "Esa cuenta es de administrador: eso no se cambia desde Markai.",
    "cuenta_codigo": "El código no coincide, así que no cambio nada.",
}

# JC 29/11: el nivel de cada cuenta estándar («trabajo» de fábrica o «verificados»). Lo lee el núcleo de cada persona
# (cuenta.py) y solo lo escribe este verbo: de root, 0644, en su carpeta (la única de /etc que el brazo puede escribir)
CUENTAS_ARCHIVO = "/etc/markai/cuentas/niveles.json"
GRUPOS_ADMIN = frozenset({"markai-brazo", "sudo", "admin", "wheel"})
UID_PERSONAS = (1000, 60000)


@dataclasses.dataclass
class Llamador:
    uid: int
    nombre: str = ""            # nombre en el bus (:1.42); solo para el registro
    unidad: str = ""            # la unidad de systemd de quien llama
    es_nucleo: bool = False     # su proceso es markai-nucleo.service de esa persona
    autorizado: bool = False    # polkit dijo que sí
    sesion_activa: bool = False  # tiene una sesión local, activa, delante de la pantalla
    bloqueada: bool = True      # la pantalla de esa sesión está bloqueada


def _no(motivo, texto=None, **extra):
    return {"ok": False, "motivo": motivo, "texto": texto or TEXTOS.get(motivo, TEXTOS["fallo"]), **extra}


def _si(texto, **extra):
    return {"ok": True, "texto": texto, **{k: v for k, v in extra.items() if v is not None}}


SECRETOS = re.compile(r"clave|psk|pass|contrase|secret|ficha|token|codigo", re.IGNORECASE)


def _limpios(args):
    """Argumentos para el registro: nada que parezca una clave."""
    if not isinstance(args, dict):
        return {}
    return {k: ("***" if SECRETOS.search(str(k)) else v) for k, v in args.items()}


class Auditoria:
    """Registro de lo que hace el brazo: una línea JSON por acción, solo root lo lee (0600)."""

    def __init__(self, ruta):
        self.ruta = ruta
        self._cerrojo = threading.Lock()

    def apuntar(self, **datos):
        linea = json.dumps({"cuando": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **datos}, ensure_ascii=False)
        with self._cerrojo:
            try:
                fd = os.open(self.ruta, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
                with os.fdopen(fd, "a", encoding="utf-8") as f:
                    f.write(linea + "\n")
            except OSError:
                log.exception("no se pudo escribir el registro de auditoría")


class Brazo:
    def __init__(self, sistema, auditoria, reloj=time.monotonic):
        self.sistema = sistema
        self.auditoria = auditoria
        self.fichas = Fichas(reloj)
        self._uno = threading.Lock()  # lo que cambia el sistema, de uno en uno (dos apt a la vez se pisan)
        self.reloj = reloj
        self._retos = {}   # uid → {orden: [código, caduca, fallos]} (JC 27/11: la terminal; solo en memoria)
        self._cerrojo_retos = threading.Lock()

    # ---------- la terminal con permiso: el código de cada orden (JC 27/11) ----------
    def _poner_reto(self, uid, clave, codigo):
        """`clave`: la orden de terminal (texto) o («cuentas», cuenta, nivel): nunca se confunden entre sí."""
        with self._cerrojo_retos:
            ahora = self.reloj()
            mios = {o: r for o, r in self._retos.get(uid, {}).items() if r[1] > ahora}
            mios[clave] = [codigo, ahora + RETO_VIGENCIA, 0]
            while len(mios) > RETOS_POR_PERSONA:   # los más viejos fuera
                del mios[min(mios, key=lambda o: mios[o][1])]
            self._retos[uid] = mios
        return _si("", datos={"vigente": RETO_VIGENCIA})

    def _canjear_reto(self, uid, clave, codigo):
        """¿Llegó lo mismo (la orden, o la cuenta y su nivel) con el código que el núcleo dejó antes de preguntar? De
        un solo uso; caduca; dos códigos malos lo tiran."""
        with self._cerrojo_retos:
            mios = self._retos.get(uid, {})
            reto = mios.get(clave)
            if reto is None:
                return False
            if reto[1] <= self.reloj():
                del mios[clave]
                return False
            if hmac.compare_digest(reto[0].encode(), codigo.encode()):
                del mios[clave]
                return True
            reto[2] += 1
            if reto[2] >= RETO_FALLOS:
                del mios[clave]
            return False

    # ---------- el nivel de una cuenta estándar (JC 29/11) ----------
    def _cuenta_mal(self, uid, args):
        """None si quien pide es administrador y la cuenta destino existe y es estándar; si no, el motivo."""
        if uid != 0 and not (self.sistema.grupos(uid) or set()) & GRUPOS_ADMIN:
            return "no_admin"
        destino = self.sistema.cuenta(args["cuenta"])
        if not destino or not (UID_PERSONAS[0] <= destino["uid"] < UID_PERSONAS[1]):
            return "cuenta_no_existe"
        if set(destino["grupos"]) & GRUPOS_ADMIN:
            return "cuenta_admin"
        return None

    def _cuentas_nivel(self, args, al_paso):
        motivo = self._cuenta_mal(0, args)   # la cuenta destino, otra vez justo antes de escribir
        if motivo:
            return _no(motivo)
        texto = self.sistema.archivo(CUENTAS_ARCHIVO) if self.sistema.existe(CUENTAS_ARCHIVO) else ""
        try:
            tabla = reglas.niveles_cuentas(json.loads(texto)) if texto.strip() else {}
        except ValueError:
            tabla = None
        if tabla is None:   # roto o con cosas raras: el núcleo ya no le hacía caso (todas en «trabajo»); se rehace
            log.warning("niveles de cuentas ilegibles: se rehacen")
            tabla = {}
        if args["nivel"] == "trabajo":
            tabla.pop(args["cuenta"], None)   # lo de fábrica no se apunta
        else:
            tabla[args["cuenta"]] = args["nivel"]
        nuevo = json.dumps(dict(sorted(tabla.items())), ensure_ascii=False, indent=1) + "\n"
        if not self.sistema.escribir_cuentas(CUENTAS_ARCHIVO, nuevo):
            return _no("fallo")
        return _si("Listo.", datos={"cuenta": args["cuenta"], "nivel": args["nivel"]})

    def retos_vivos(self):
        with self._cerrojo_retos:
            ahora = self.reloj()
            return sum(1 for mios in self._retos.values() for r in mios.values() if r[1] > ahora)

    # ---------- comprobaciones comunes ----------
    def _quien(self, llamador, cambia):
        if not (llamador.autorizado and llamador.es_nucleo):
            return "no_autorizado"
        if cambia and not llamador.sesion_activa:
            return "sin_sesion"
        if cambia and llamador.bloqueada:
            return "bloqueada"
        return None

    def _apuntar(self, metodo, llamador, verbo, args, r, **extra):
        self.auditoria.apuntar(metodo=metodo, uid=llamador.uid, bus=llamador.nombre, unidad=llamador.unidad,
                               verbo=verbo, args=_limpios(args), ok=bool(r.get("ok")), motivo=r.get("motivo", ""),
                               **extra)

    # ---------- Permiso ----------
    def permiso(self, llamador, verbo, args_json, confirmar=None):
        """`confirmar(orden)` (solo terminal.root, lo pone servicio.py con la contraseña de polkit): se pregunta DESPUÉS
        del código y ANTES de dar la ficha (la ficha de 2 minutos empieza a contar con la contraseña ya puesta; polkit
        espera hasta 5). → "" si sí; si no, el porqué («contrasena_cancelada», «contrasena_tiempo», «contrasena»)."""
        args = {}
        try:
            if verbo not in reglas.VERBOS:
                raise ArgumentosMalos("verbo desconocido")
            args = reglas.leer_args(verbo, args_json)
        except ArgumentosMalos as e:
            r = _no("no_existe" if verbo not in reglas.VERBOS else "argumentos")
            self._apuntar("Permiso", llamador, verbo, args, r, detalle=str(e))
            return None, r
        necesita, cambia, _ = reglas.VERBOS[verbo]
        motivo = self._quien(llamador, True)
        if motivo:
            r = _no(motivo)
            self._apuntar("Permiso", llamador, verbo, args, r)
            return None, r
        if not necesita:
            r = _no("argumentos", "Eso no necesita permiso.")
            self._apuntar("Permiso", llamador, verbo, args, r)
            return None, r
        if verbo == "terminal.root":
            if reglas.terminal_prohibida(args["orden"]):
                r = _no("prohibida", TERMINAL_NO)
                self._apuntar("Permiso", llamador, verbo, args, r, detalle=reglas.terminal_prohibida(args["orden"]))
                return None, r
            pasos_r, fuera_r = formas_root.analizar(args["orden"])
            if fuera_r:   # fuera de la lista cerrada: ni permiso (A4)
                r = _no("fuera_de_lista", TERMINAL_FUERA)
                self._apuntar("Permiso", llamador, verbo, args, r)
                return None, r
            if any(self.sistema.existe(x) for x in formas_root.rutas_nuevas(pasos_r)):   # M-a
                r = _no("ya_existe", TERMINAL_YA_EXISTE)
                self._apuntar("Permiso", llamador, verbo, args, r)
                return None, r
            if not self._canjear_reto(llamador.uid, args["orden"], args["codigo"]):   # sin el código, no hay permiso
                r = _no("codigo")
                self._apuntar("Permiso", llamador, verbo, args, r)
                return None, r
            if confirmar is not None:
                motivo = confirmar(args["orden"])
                if motivo:
                    r = _no(motivo if motivo in TEXTOS else "contrasena")
                    self._apuntar("Permiso", llamador, verbo, args, r)
                    return None, r
        if verbo == "cuentas.nivel":   # JC 29/11: solo un administrador, a una cuenta estándar que existe, con código
            motivo = self._cuenta_mal(llamador.uid, args)
            if not motivo and not self._canjear_reto(llamador.uid, ("cuentas", args["cuenta"], args["nivel"]),
                                                     args["codigo"]):
                motivo = "cuenta_codigo"
            if motivo:
                r = _no(motivo)
                self._apuntar("Permiso", llamador, verbo, args, r)
                return None, r
        ficha = self.fichas.emitir(llamador.uid, verbo, reglas.canonico(args))
        self._apuntar("Permiso", llamador, verbo, args, {"ok": True})
        return ficha, None

    # ---------- Hacer ----------
    def hacer(self, llamador, verbo, args_json, ficha="", al_paso=None, clave=None):
        al_paso = al_paso or (lambda texto, fraccion=-1.0: None)
        args = {}
        if verbo not in reglas.VERBOS:
            r = _no("no_existe")
            self._apuntar("Hacer", llamador, verbo, {}, r)
            return r
        necesita, cambia, _ = reglas.VERBOS[verbo]
        try:
            args = reglas.leer_args(verbo, args_json)
        except ArgumentosMalos as e:
            self.fichas.canjear(llamador.uid, verbo, "", ficha)  # la ficha se quema igual
            r = _no("argumentos")
            self._apuntar("Hacer", llamador, verbo, {}, r, detalle=str(e))
            return r
        motivo = self._quien(llamador, cambia)
        if motivo:
            self.fichas.canjear(llamador.uid, verbo, "", ficha)
            r = _no(motivo)
            self._apuntar("Hacer", llamador, verbo, args, r)
            return r
        if clave is not None and verbo != "red.conectar":
            self.fichas.canjear(llamador.uid, verbo, "", ficha)
            r = _no("argumentos")
            self._apuntar("Hacer", llamador, verbo, args, r, detalle="clave en un verbo que no la admite")
            return r
        if verbo == "terminal.reto":   # el código de una orden de terminal, antes de preguntar (con alguien delante)
            motivo = self._quien(llamador, True)
            r = _no(motivo) if motivo else self._poner_reto(llamador.uid, args["orden"], args["codigo"])
            self._apuntar("Hacer", llamador, verbo, args, r)
            return r
        if verbo == "cuentas.reto":   # JC 29/11: el código del nivel de una cuenta, antes de preguntar
            motivo = self._quien(llamador, True) or self._cuenta_mal(llamador.uid, args)
            r = _no(motivo) if motivo else self._poner_reto(llamador.uid, ("cuentas", args["cuenta"], args["nivel"]),
                                                            args["codigo"])
            self._apuntar("Hacer", llamador, verbo, args, r)
            return r
        if necesita and not self.fichas.canjear(llamador.uid, verbo, reglas.canonico(args), ficha):
            r = _no("sin_ficha")
            self._apuntar("Hacer", llamador, verbo, args, r)
            return r
        metodo = getattr(self, "_" + verbo.replace(".", "_"))
        inicio = time.monotonic()
        try:
            if cambia:
                if not self._uno.acquire(timeout=0.1):
                    al_paso(TEXTOS["ocupado"], -1.0)
                    self._uno.acquire()
                try:
                    r = metodo(args, al_paso, clave) if verbo == "red.conectar" else metodo(args, al_paso)
                finally:
                    self._uno.release()
            else:
                r = metodo(args, al_paso)
        except Exception:  # nunca un error crudo hacia fuera
            log.exception("verbo %s", verbo)
            r = _no("fallo")
        self._apuntar("Hacer", llamador, verbo, args, r, segundos=round(time.monotonic() - inicio, 1),
                      paquetes=(r.get("datos") or {}).get("paquetes"),
                      **({"codigo_salida": (r.get("datos") or {}).get("codigo_salida")} if verbo == "terminal.root"
                         else {}))
        return r

    # ---------- ayudas ----------
    def _correr(self, *argv, espera=30):
        codigo, salida = self.sistema.correr(list(argv), espera)
        if codigo not in (0, None):
            log.info("%s → %s: %s", argv[0], codigo, salida[-400:])
        return codigo, salida or ""

    def _dpkg(self, nombre):
        codigo, salida = self._correr("dpkg-query", "-W", "-f", "${db:Status-Abbrev}|${Essential}|${Priority}",
                                      "--", nombre)
        if codigo != 0:
            return {"instalado": False, "esencial": False, "prioridad": ""}
        return reglas.dpkg_estado(salida)

    def _de_debian(self, nombre):
        c = self.sistema.candidato(nombre)
        return bool(c and c.get("existe") and ORIGENES & set(c.get("origenes", ())))

    def _tarea(self, argv, al_paso, texto, espera=3600, entrada=None, carpeta=None):
        """Lo que cambia el sistema: en una unidad aparte de systemd, con la orden fija que se construye aquí."""
        ultimo = [-1]

        def linea(l):
            estado = reglas.apt_estado(l)
            if estado is None:
                m = re.search(r"(\d{1,3})%", l) if argv[0] == "flatpak" else None
                estado = (texto, int(m.group(1)) / 100) if m else None
            elif estado[0].startswith("Instalando"):
                estado = (texto, estado[1])
            else:
                estado = (estado[0].rstrip("…"), estado[1])
            if estado is not None:
                que, fraccion = estado
                marca = (que, int(fraccion * 100) // 5)
                if marca != ultimo[0]:  # cada 5 %, no más (no inundar el bus)
                    ultimo[0] = marca
                    al_paso(f"{que}… {int(fraccion * 100)} %", fraccion)

        al_paso(f"{texto}…", 0.0)
        if entrada is None and carpeta is None:
            return self.sistema.tarea(argv, linea, espera)
        return self.sistema.tarea(argv, linea, espera, entrada=entrada, carpeta=carpeta)

    def _simular(self, *argv):
        codigo, salida = self._correr("apt-get", "-s", *argv, espera=120)
        if codigo != 0:
            return None, None
        return reglas.apt_simulacion(salida)

    # ---------- paquete.instalar / paquete.quitar ----------
    def _paquete_instalar(self, args, al_paso):
        n = args["nombre"]
        if reglas.es_flatpak(n):
            return self._flatpak_instalar(n, al_paso)
        c = self.sistema.candidato(n)
        if not c or not c.get("existe"):
            return _no("no_esta", f"No encuentro «{n}» en los programas del sistema.")
        if c.get("instalado"):
            return _si(f"{n} ya estaba instalado.")
        if not ORIGENES & set(c.get("origenes", ())):
            return _no("fuente", f"«{n}» no viene de las fuentes oficiales del sistema, así que no lo instalo.")
        instala, quita = self._simular("install", "--no-install-recommends", "--", n)
        if instala is None:
            return _no("fallo")
        if quita:
            return _no("quitaria", f"Instalar «{n}» obligaría a quitar otros programas. No lo hago.",
                       datos={"quitaria": quita[:10]})
        codigo = self._tarea(["apt-get", "install", "-y", "--no-install-recommends", *APT_OPCIONES, "--", n],
                             al_paso, f"Instalando {n}")
        if codigo != 0 or not self._dpkg(n)["instalado"]:
            return _no("fallo")
        return _si(f"Instalado {n}.", datos={"paquetes": instala},
                   deshacer={"verbo": "paquete.quitar", "args": {"nombre": n}})

    def _paquete_quitar(self, args, al_paso):
        n, boton = args["nombre"], args.get("boton") is True
        if reglas.es_flatpak(n):
            return self._flatpak_quitar(n, al_paso, boton)
        nunca_txt = f"«{n}» es una pieza básica del sistema; sin ella el equipo podría no arrancar. No lo quito."
        if reglas.nunca(n):
            return _no("del_sistema", nunca_txt)
        e = self._dpkg(n)
        if not e["instalado"]:
            return _no("no_instalado", f"«{n}» no está instalado.")
        if e["esencial"] or e["prioridad"] in reglas.PRIORIDADES_DEL_SISTEMA:
            return _no("del_sistema", nunca_txt)
        if (reglas.protegido(n) or n in self.sistema.base()) and not boton:
            return _no("boton", f"«{n}» venía con el sistema. Para quitarlo, toca el botón «Sí» en la pantalla.")
        _, quita = self._simular("remove", "--", n)
        if quita is None:
            return _no("fallo")
        arrastra = [p for p in quita if p != n and (reglas.protegido(p) or p in self.sistema.base())]
        if arrastra:
            return _no("del_sistema", f"Quitar «{n}» se llevaría por delante partes del sistema. No lo quito.",
                       datos={"arrastra": arrastra[:10]})
        codigo = self._tarea(["apt-get", "remove", "-y", *APT_OPCIONES, "--", n], al_paso, f"Quitando {n}")
        if codigo != 0 or self._dpkg(n)["instalado"]:
            return _no("fallo")
        return _si(f"Quitado {n}.", datos={"paquetes": quita},
                   deshacer={"verbo": "paquete.instalar", "args": {"nombre": n}})

    def _flathub(self):
        codigo, salida = self._correr("flatpak", "remotes", "--system", "--columns=name")
        return codigo == 0 and "flathub" in salida.split()

    def _flatpak_instalado(self, n):
        return self._correr("flatpak", "info", "--system", n)[0] == 0

    def _flatpak_instalar(self, n, al_paso):
        if not self._flathub():
            return _no("fuente", "Flathub no está activado en este equipo, así que no puedo instalar eso.")
        if self._flatpak_instalado(n):
            return _si(f"{n} ya estaba instalado.")
        codigo, salida = self._correr("flatpak", "remote-info", "--system", "flathub", n, espera=60)
        if codigo != 0 and reglas.flatpak_no_esta(salida):
            return _no("no_esta", f"No encuentro «{n}» en Flathub.")
        if codigo != 0:
            # JC 02/12 (Asus, Obsidian): «Unable to load summary… Read-only file system» se tomaba por «no está» y el
            # núcleo lo mandaba a la terminal (código y contraseña). Un fallo al mirar no es «no está»: se intenta
            # instalar igual (la unidad aparte puede escribir; flatpak vuelve a comprobar que esté en Flathub)
            log.info("flatpak remote-info falló sin decir «no está»: se intenta instalar igual")
        codigo = self._tarea(["flatpak", "install", "--system", "--noninteractive", "-y", "flathub", n],
                             al_paso, f"Instalando {n}")
        if codigo != 0 or not self._flatpak_instalado(n):
            return _no("fallo")
        return _si(f"Instalado {n}.", datos={"paquetes": [n]},
                   deshacer={"verbo": "paquete.quitar", "args": {"nombre": n}})

    def _flatpak_quitar(self, n, al_paso, boton=False):
        if not self._flatpak_instalado(n):
            return _no("no_instalado", f"«{n}» no está instalado.")
        if "flatpak:" + n in self.sistema.base() and not boton:
            return _no("boton", f"«{n}» venía con el sistema. Para quitarlo, toca el botón «Sí» en la pantalla.")
        codigo = self._tarea(["flatpak", "uninstall", "--system", "--noninteractive", "-y", n],
                             al_paso, f"Quitando {n}")
        if codigo != 0 or self._flatpak_instalado(n):
            return _no("fallo")
        return _si(f"Quitado {n}.", datos={"paquetes": [n]},
                   deshacer={"verbo": "paquete.instalar", "args": {"nombre": n}})

    # ---------- controladores ----------
    def _controladores_revisar(self, args, al_paso):
        al_paso("Mirando qué piezas tiene tu equipo…", -1.0)
        codigo, salida = self._correr("ubuntu-drivers", "list", espera=120)  # Markai OS 1 (Ubuntu): su detector
        if codigo is not None:
            candidatos = reglas.ubuntu_drivers(salida)
        else:
            _, salida = self._correr("isenkram-lookup", espera=120)
            candidatos = reglas.isenkram(salida)
        instalados = {p for p in candidatos if self._dpkg(p)["instalado"]}
        de_debian = {p for p in candidatos if p not in instalados and self._de_debian(p)}
        dispositivos = reglas.lspci(self._correr("lspci", "-nnk")[1])
        firmware = reglas.firmware_que_falta(self._correr("journalctl", "-k", "-b", "--no-pager", "-o", "cat",
                                                          espera=30)[1])
        arranque_seguro = "SecureBoot enabled" in self._correr("mokutil", "--sb-state")[1]
        r = reglas.clasificar(candidatos, instalados, de_debian, dispositivos, firmware, arranque_seguro)
        _, usb = self._correr("lsusb")
        r["usb"] = len([l for l in usb.splitlines() if l.strip()])
        r["pci"] = len(dispositivos)
        r["cuando"] = time.time()
        self.sistema.guardar("revision", r)
        return _si(reglas.resumen_controladores(r), datos=r)

    def _controladores_instalar(self, args, al_paso):
        rev = self.sistema.leer("revision")
        if not rev or time.time() - rev.get("cuando", 0) > VIGENCIA_REVISION:
            return _no("revisar_antes", "Primero tengo que volver a revisar el equipo.")
        pedidos = args["paquetes"]
        con_llave = [p for p in pedidos if p in rev.get("con_llave", [])]
        if con_llave and rev.get("arranque_seguro"):
            # Nunca se propone desactivar el arranque seguro. La llave MOK con pantalla azul aún no está hecha.
            return _no("llave", "Ese controlador necesita registrar una llave al reiniciar, con el arranque seguro "
                                "activo. Eso todavía no lo hago yo.")
        permitidos = set(rev.get("instalables", [])) | set(rev.get("con_llave", []))
        if any(p not in permitidos for p in pedidos):
            return _no("no_revisado", "Solo instalo los controladores que salieron al revisar el equipo.")
        if not all(self._de_debian(p) for p in pedidos):
            return _no("fuente", "Alguno de esos controladores ya no está en las fuentes del sistema.")
        lista = list(pedidos)
        if con_llave:
            _, arq = self._correr("dpkg", "--print-architecture")
            cabeceras = f"linux-headers-{arq.strip()}"
            if reglas.NOMBRE_APT.fullmatch(cabeceras) and cabeceras not in lista:
                lista.append(cabeceras)  # para compilar el controlador hace falta esto (de Debian también)
        instala, quita = self._simular("install", "--", *lista)
        if instala is None:
            return _no("fallo")
        if quita:
            return _no("quitaria", "Instalar eso obligaría a quitar otros programas. No lo hago.",
                       datos={"quitaria": quita[:10]})
        if not self._foto_antes("controladores", f"antes de instalar {', '.join(pedidos)[:60]}", al_paso):
            return _no("sin_foto", FOTO_NO)
        codigo = self._tarea(["apt-get", "install", "-y", *APT_OPCIONES, "--", *lista], al_paso,
                             "Instalando controladores")
        faltan = [p for p in lista if not self._dpkg(p)["instalado"]]
        if codigo != 0 or faltan:
            return _no("fallo", datos={"faltan": faltan})
        texto = (f"Instalado: {', '.join(pedidos)}. Reinicia el equipo cuando puedas para que empiece a usarlo."
                 " Si algo va peor, dime «vuelve como estaba antes de los controladores».")
        deshacer = {"verbo": "paquete.quitar", "args": {"nombre": pedidos[0]}} if len(pedidos) == 1 else None
        return _si(texto, datos={"paquetes": instala, "para_deshacer": pedidos}, deshacer=deshacer)

    # ---------- sistema.actualizar ----------
    def _sistema_actualizar(self, args, al_paso):
        if self._tarea(["apt-get", "update", *APT_OPCIONES], al_paso, "Buscando actualizaciones") != 0:
            return _no("sin_red", "No he podido mirar si hay actualizaciones. ¿Hay internet?")
        instala, _ = self._simular("--with-new-pkgs", "upgrade")
        hecho = 0
        if instala:
            if not self._foto_antes("actualizar", "antes de actualizar el sistema", al_paso):
                return _no("sin_foto", FOTO_NO)
            codigo = self._tarea(["apt-get", "-y", "--with-new-pkgs", *APT_OPCIONES, "upgrade"], al_paso,
                                 "Actualizando el sistema")
            if codigo != 0:
                # Lupa 30/11: decía «Lo he dejado como estaba» y no era verdad (apt ya había cambiado paquetes y no se
                # vuelve atrás solo). Se intenta terminar lo que quedó a medias una vez y se dice lo que pasó de verdad
                # Lupa 5 (30/11): «apt-get -f install -y» puede QUITAR programas para arreglar dependencias. Se simula
                # antes (como en _apt_oficial) y, si quitaría algo, no se hace y se dice; la de verdad va con
                # --no-remove (por si cambia algo entre la simulación y la orden)
                volver = " Guardé cómo estaba antes: si algo va mal, dime «vuelve como estaba antes de actualizar»."
                arreglado = self._tarea(["dpkg", "--configure", "-a"], al_paso, "Terminando lo que quedó a medias") == 0
                if arreglado:
                    _, quitaria = self._simular("-f", "install")
                    if quitaria:
                        return _no("a_medias", "La actualización se cortó a medias. Para terminarla habría que quitar "
                                   f"{', '.join(quitaria[:5])}, y eso no lo hago sin que lo veas. Algunos programas "
                                   "quedaron sin acabar de poner." + volver, datos={"quitaria": quitaria[:10]})
                    arreglado = quitaria is not None and self._tarea(
                        ["apt-get", "-f", "install", "-y", "--no-remove", *APT_OPCIONES], al_paso,
                        "Terminando lo que quedó a medias") == 0
                if arreglado:
                    return _no("a_medias", "La actualización se cortó a medias. Ya dejé los programas en orden, pero "
                               "no todo quedó al día: dímelo otra vez y lo intento de nuevo." + volver)
                return _no("a_medias", "La actualización se cortó a medias y no pude terminarla, así que algunos "
                           "programas quedaron sin acabar de poner." + volver)
            hecho = len(instala)
        apps_mal = False
        if self._flathub():
            apps_mal = self._tarea(["flatpak", "update", "--system", "--noninteractive", "-y"], al_paso,
                                   "Actualizando las aplicaciones") != 0
        reiniciar = self.sistema.existe("/run/reboot-required")
        texto = (f"Sistema al día: {hecho} actualizacion{'es' if hecho != 1 else ''} instalada{'s' if hecho != 1 else ''}."
                 if hecho else "El sistema ya estaba al día." if apps_mal else "Ya estaba todo al día.")
        if apps_mal:   # antes se callaba: el sistema sí, las aplicaciones (Flathub) no
            texto += " Las aplicaciones no se pudieron poner al día; lo intento la próxima vez."
        if reiniciar:
            texto += " Reinicia el equipo cuando puedas para terminar."
        return _si(texto, datos={"paquetes": instala or [], "reiniciar": reiniciar, "apps_al_dia": not apps_mal})

    # ---------- red ----------
    def _red_conectar(self, args, al_paso, clave=None):
        red = args["red"]
        if clave is not None and (not isinstance(clave, str) or not 8 <= len(clave) <= 64
                                  or any(ord(c) < 32 for c in clave)):
            return _no("clave", "Esa contraseña no parece de wifi: tiene que tener entre 8 y 64 letras o números.")
        anterior = self.sistema.wifi_actual()
        if anterior == red and clave is None:
            return _si(f"Ya estás conectado a «{red}».")
        al_paso(f"Conectando a «{red}»…", -1.0)
        resultado = self.sistema.wifi_conectar(red, clave)
        if resultado == "ok":
            deshacer = {"verbo": "red.conectar", "args": {"red": anterior}} if anterior and anterior != red else None
            return _si(f"Conectado a «{red}».", deshacer=deshacer)
        textos = {"sin_wifi": "Este equipo no tiene wifi, o está apagado.",
                  "no_encontrada": f"No veo ninguna red que se llame «{red}». ¿Está cerca?",
                  "clave": f"La red «{red}» pide contraseña, o la que he usado no vale. Escríbela en el campo de la "
                           "contraseña."}
        return _no(resultado if resultado in textos else "fallo", textos.get(resultado))

    def _red_diagnosticar(self, args, al_paso):
        al_paso("Mirando la conexión…", -1.0)
        _, general = self._correr("nmcli", "-t", "-f", "STATE,CONNECTIVITY", "general")
        _, ahora = self._correr("nmcli", "-t", "networking", "connectivity", "check", espera=15)
        if ahora.strip():
            general = general.split(":")[0] + ":" + ahora.strip()
        _, dispositivos = self._correr("nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device")
        _, rfkill = self._correr("rfkill", "list")
        dns_ok = any(self._correr("getent", "hosts", h, espera=8)[0] == 0 for h in ("archive.ubuntu.com", "deb.debian.org"))
        texto, datos = reglas.diagnostico_red(general, dispositivos, rfkill, dns_ok)
        return _si(texto, datos=datos)

    # ---------- programa.oficial (JC 30/11): lo que no está en la tienda, desde la web de su fabricante ----------
    def _programa_oficial(self, args, al_paso):
        """Un programa de la LISTA CERRADA de fuentes_oficiales (AnyDesk, Google Chrome…), con el «sí» de la persona.
        De quien llama solo llega el nombre: las direcciones, la llave y el paquete salen de la copia del brazo.
        Primero su repositorio de apt (la llave, comprobada con la huella que publica el fabricante si la hay; la fuente
        con signed-by y prioridad baja para lo demás de ese repositorio, como la terminal); si falla, su .deb oficial
        (apt pone lo que le falte). Si apt dice que hay dependencias rotas, «apt-get -f install» una vez (solo si no
        quita nada) y otra vez. Si nada sale, lo que salió vuelve al núcleo para arreglarlo o decirlo."""
        k = args["nombre"]
        r = fuentes_oficiales.RECETAS[k]
        if self._dpkg(k)["instalado"]:
            return _si(f"{r['nombre']} ya estaba instalado.")
        salidas, codigo, via = [], 1, ""
        if r["linea"]:
            via = "repositorio"
            codigo, salida = self._oficial_repositorio(k, r, al_paso)
            salidas.append(salida)
        if (codigo != 0 or not self._dpkg(k)["instalado"]) and r["deb"]:
            via = "deb"
            codigo, salida = self._oficial_deb(k, r, al_paso)
            salidas.append(salida)
        if codigo == 0 and self._dpkg(k)["instalado"]:
            return _si(f"Instalado {r['nombre']}.", datos={"paquetes": [k], "via": via},
                       deshacer={"verbo": "paquete.quitar", "args": {"nombre": k}})
        salida = "\n".join(s.strip() for s in salidas if s and s.strip())
        if len(salida) > TOPE_SALIDA_TERMINAL:
            salida = salida[:TOPE_SALIDA_TERMINAL // 3] + "\n[…]\n" + salida[-2 * TOPE_SALIDA_TERMINAL // 3:]
        return _no("oficial", f"No pude instalar {r['nombre']} desde su web oficial.",
                   datos={"salida": salida, "codigo_salida": codigo or 1, "via": via,
                          "causa": fuentes_oficiales.causa(salida)})

    def _oficial_repositorio(self, k, r, al_paso):
        """La llave, la fuente y el paquete. Las rutas son las de la receta (fijas): se reescriben si ya estaban (un
        intento de antes a medias no debe bloquear el siguiente). Si «apt-get update» falla, la fuente se quita: una
        fuente rota haría fallar también la tienda."""
        al_paso(f"Preparando la fuente oficial de {r['nombre']}…", 0.05)
        codigo, salida = self.sistema.terminal(["install", "-m", "0755", "-d", fuentes_oficiales.LLAVEROS.rstrip("/")],
                                               60)
        if codigo != 0:
            return codigo, salida
        carpeta = self.sistema.carpeta_nueva("oficial")
        if not carpeta:
            return 1, "no pude preparar la carpeta de la llave"
        bajada = f"{carpeta}/llave"
        al_paso(f"Bajando la llave de {r['nombre']}…", 0.1)
        fallo = self.sistema.bajar(r["llave"], bajada, fuentes_oficiales.TOPE_LLAVE, espera=120)
        if fallo:
            return 1, f"no pude bajar la llave de {r['llave']} ({'sin red' if fallo == 'red' else fallo})"
        if not fuentes_oficiales.llave_buena(k, self.sistema.bytes_de(bajada, fuentes_oficiales.TOPE_LLAVE)):
            self.sistema.borrar(bajada)
            log.warning("programa.oficial %s: la llave no casa con las huellas de la receta", k)
            return 1, ("la llave bajada no es la que tengo apuntada del fabricante (puede que la haya cambiado, o que "
                       "alguien la cambiara por el camino): no la pongo")
        # Lupa 5 (30/11): lo que ESTE intento pone (y no estaba antes) se quita si al final no se instala: el
        # repositorio del fabricante no se queda activo para root sin el programa (cada «actualiza» lo consultaría).
        # Lo que ya estaba (la llave de Microsoft que comparten VS Code y Edge, un pin de antes…) no se toca
        pin = formas_root.pin_de({"contenido": r["linea"]})
        ruta_pin = f"/etc/apt/preferences.d/markai-terminal-{pin[0]}" if pin else ""
        nuevos = [ruta for ruta in (r["llave_ruta"], r["lista"], ruta_pin) if ruta and not self.sistema.existe(ruta)]
        codigo, salida = self.sistema.terminal(["install", "-D", "-m", "0644", bajada, r["llave_ruta"]], 60)
        self.sistema.borrar(bajada)
        if codigo != 0:
            return codigo, salida
        codigo, salida = self.sistema.terminal(["tee", r["lista"]], 60, entrada=r["linea"] + "\n")
        if codigo != 0:
            self._oficial_deshacer(nuevos)
            return codigo, salida
        self._prioridad_baja({"tipo": "fuente", "contenido": r["linea"]}, [k])
        al_paso(f"Mirando los programas de {r['nombre']}…", 0.25)
        codigo, actualizar = self.sistema.terminal(["apt-get", "update", *APT_OPCIONES], ESPERA_TERMINAL)
        if codigo != 0:
            # una fuente rota haría fallar también la tienda: la .list se quita siempre (ya llevaba nuestra línea)
            self._oficial_deshacer(nuevos if r["lista"] in nuevos else [r["lista"], *nuevos])
            return codigo, actualizar
        al_paso(f"Instalando {r['nombre']}…", 0.35)
        codigo, salida = self._apt_oficial(k)
        if codigo != 0 or not self._dpkg(k)["instalado"]:
            self._oficial_deshacer(nuevos)
        return codigo, salida

    def _oficial_deshacer(self, rutas):
        """Quita la fuente, la llave y el pin que puso este intento (solo esas rutas fijas de la receta) y vuelve a
        leer las fuentes para que apt deje de ver ese repositorio."""
        if not rutas:
            return
        self.sistema.terminal(["rm", "-f", "--", *rutas], 60)
        self.sistema.terminal(["apt-get", "update", *APT_OPCIONES], ESPERA_TERMINAL)

    def _oficial_deb(self, k, r, al_paso):
        """El .deb del fabricante (solo https, también al redirigir), que tiene que ser ESE paquete."""
        carpeta = self.sistema.carpeta_nueva("oficialdeb")
        if not carpeta:
            return 1, "no pude preparar la carpeta de la descarga"
        deb = f"{carpeta}/{k}.deb"
        al_paso(f"Bajando {r['nombre']} de su web oficial…", 0.5)
        fallo = self.sistema.bajar(r["deb"], deb, fuentes_oficiales.TOPE_DEB, espera=ESPERA_TERMINAL)
        if fallo:
            return 1, f"no pude bajar {r['deb']} ({'sin red' if fallo == 'red' else fallo})"
        try:
            codigo, salida = self._correr("dpkg-deb", "-f", deb, "Package", espera=60)
            if codigo != 0 or salida.strip() != k:
                return 1, f"lo bajado de {r['deb']} no es el paquete {k}"
            al_paso(f"Instalando {r['nombre']}…", 0.8)
            return self._apt_oficial(deb)
        finally:
            self.sistema.borrar(deb)

    def _apt_oficial(self, objetivo):
        """«apt-get install» de un paquete o de un .deb bajado; nunca si quitaría algo. Con dependencias rotas,
        «apt-get -f install» una vez (también sin quitar nada) y se vuelve a intentar."""
        salidas, codigo = [], 1
        for intento in (1, 2):
            codigo, simulado = self._correr("apt-get", "-s", "install", "--", objetivo, espera=120)
            if codigo == 0:
                _, quita = reglas.apt_simulacion(simulado)
                if quita:
                    return 1, f"instalarlo quitaría {', '.join(quita[:10])}; no lo hago"
                codigo, salida = self.sistema.terminal(["apt-get", "install", "-y", *APT_OPCIONES, "--", objetivo],
                                                       ESPERA_TERMINAL)
                salidas.append(salida)
                if codigo == 0:
                    break
            else:
                salidas.append(simulado)
            if intento == 2 or fuentes_oficiales.causa("\n".join(salidas)) != "dependencias":
                break
            codigo_f, simulado_f = self._correr("apt-get", "-s", "-f", "install", espera=120)
            if codigo_f != 0 or reglas.apt_simulacion(simulado_f)[1]:
                break   # arreglarlo quitaría algo (o ni se puede simular): no
            salidas.append(self.sistema.terminal(["apt-get", "install", "-f", "-y", "--no-remove", *APT_OPCIONES],
                                                 ESPERA_TERMINAL)[1])
        return codigo if codigo is not None else 1, "\n".join(s for s in salidas if s)

    # ---------- terminal.root / terminal.parar (JC 27/11) ----------
    def _terminal_root(self, args, al_paso):
        """La orden que vio la persona (con su código), como root, SOLO si cada trozo es una forma de la lista cerrada
        (formas_root, revisión 28/11: A4). Nunca pasa por una shell: cada paso es una orden fija que se construye aquí,
        en una unidad aparte de systemd (sin teclado, sin ver las casas, lo de Markai en solo lectura)."""
        if reglas.terminal_prohibida(args["orden"]):
            return _no("prohibida", TERMINAL_NO)
        pasos, motivo = formas_root.analizar(args["orden"])
        if motivo:
            return _no("fuera_de_lista", TERMINAL_FUERA)
        if any(self.sistema.existe(r) for r in formas_root.rutas_nuevas(pasos)):   # M-a: nunca sobre una que ya está
            return _no("ya_existe", TERMINAL_YA_EXISTE)
        salidas, codigo = [], 0
        for n, paso in enumerate(pasos, 1):
            al_paso(f"Paso {n} de {len(pasos)}…", (n - 1) / len(pasos))
            codigo, salida = self._paso_root(paso)
            salidas.append(salida or "")
            if codigo == 0 and paso["tipo"] in ("repositorio", "fuente"):
                pedidos = [x for q in pasos[n:] if q["tipo"] == "apt" and q["accion"] == "install" for x in q["paquetes"]]
                codigo, salida = self._prioridad_baja(paso, pedidos)
                salidas.append(salida or "")
            if codigo != 0:
                break
        salida = "\n".join(salidas)
        if len(salida) > TOPE_SALIDA_TERMINAL:
            salida = salida[:TOPE_SALIDA_TERMINAL // 3] + "\n[…]\n" + salida[-2 * TOPE_SALIDA_TERMINAL // 3:]
        datos = {"salida": salida, "codigo_salida": codigo}
        if codigo == 0:
            return _si("Orden ejecutada.", datos=datos)
        return _no("orden", "La orden terminó con error.", datos=datos)

    LISTAS_APT = "/var/lib/apt/lists"
    NOMBRE_PAQUETE = re.compile(r"^[a-z0-9][a-z0-9+.-]{0,100}$")

    def _hermanos(self, paso, pedidos):
        """Prueba en Linux 28/11: con «apt install git» desde ppa:git-core/ppa, git (a 500) pide git-man de su misma
        versión, que quedaba a 100: apt no podía instalar nada. Lo pedido sube a 500 con los paquetes que salen del
        MISMO paquete fuente en ese repositorio (git → git-man, gitk…); lo demás del repositorio sigue a 100. Los nombres
        vienen del repositorio (de fuera): solo nombres de paquete válidos, como mucho 200."""
        fuente = (paso.get("fuente") or "").strip()
        m = re.match(r"^ppa:([a-z0-9.+-]+)/([a-z0-9.+-]+)$", fuente)
        if not m or not pedidos:
            return list(pedidos)
        prefijo = f"ppa.launchpadcontent.net_{m.group(1)}_{m.group(2)}_ubuntu_dists_"
        fuentes, paquetes = {}, []
        try:
            nombres = [n for n in os.listdir(self.LISTAS_APT) if n.startswith(prefijo) and n.endswith("_Packages")]
        except OSError:
            return list(pedidos)
        for nombre in nombres:
            try:
                with open(os.path.join(self.LISTAS_APT, nombre), encoding="utf-8", errors="replace") as f:
                    for bloque in f.read(20_000_000).split("\n\n"):
                        campos = dict(l.split(": ", 1) for l in bloque.splitlines() if ": " in l and l[:1] != " ")
                        paquete = campos.get("Package", "").strip()
                        if self.NOMBRE_PAQUETE.match(paquete):
                            origen = campos.get("Source", paquete).split()[0].strip()
                            fuentes[paquete] = origen
                            paquetes.append(paquete)
            except OSError:
                continue
        de_lo_pedido = {fuentes[p] for p in pedidos if p in fuentes}
        lista = list(dict.fromkeys([*pedidos, *[p for p in paquetes if fuentes.get(p) in de_lo_pedido]]))
        return lista[:200]

    def _prioridad_baja(self, paso, pedidos):
        """M-2 (tercera revisión 28/11): lo de un repositorio nuevo va con prioridad 100 (/etc/apt/preferences.d): nunca
        reemplaza un programa del sistema. Lo que se pidió instalar en la misma orden, 500 (como el sistema: gana la
        versión más nueva), así se instala desde ese repositorio. Nunca pisa una preferencia que ya existe."""
        pin = formas_root.pin_de(paso)
        if not pin:
            return 0, ""
        nombre, linea = pin
        ruta = f"/etc/apt/preferences.d/markai-terminal-{nombre}"
        if self.sistema.existe(ruta):
            return 0, ""
        texto = ("# Markai (terminal): lo de esta fuente no reemplaza los programas del sistema\n"
                 f"Package: *\nPin: {linea}\nPin-Priority: 100\n")
        pedidos = self._hermanos(paso, pedidos)
        if pedidos:
            texto += f"\nPackage: {' '.join(pedidos)}\nPin: {linea}\nPin-Priority: 500\n"
        return self.sistema.terminal(["tee", ruta], 60, entrada=texto)

    def _quitar_repositorio(self, paso):
        """Quita un PPA o una fuente .list y su pin, SOLO si lo añadió la terminal (tiene su pin markai-terminal-*)."""
        if paso["tipo"] == "quitar_fuente":
            contenido = self.sistema.archivo(paso["ruta"])
            if not contenido:
                return 1, "esa fuente no existe"
            pin = formas_root.pin_de({"contenido": contenido})
        else:
            pin = formas_root.pin_de({"fuente": paso["fuente"]})
        ruta_pin = f"/etc/apt/preferences.d/markai-terminal-{pin[0]}" if pin else ""
        if not ruta_pin or not self.sistema.existe(ruta_pin):
            return 1, TEXTOS["no_es_de_markai"]
        if paso["tipo"] == "quitar_fuente":
            codigo, salida = self.sistema.terminal(["rm", "-f", "--", paso["ruta"]], 60)
        else:
            codigo, salida = self.sistema.terminal(["add-apt-repository", "-r", "-y", paso["fuente"]], ESPERA_TERMINAL)
        if codigo != 0:
            return codigo, salida
        codigo2, salida2 = self.sistema.terminal(["rm", "-f", "--", ruta_pin], 60)
        return codigo2, f"{salida}\n{salida2}".strip()

    def _paso_root(self, paso):
        """Un paso de formas_root → (código, salida). Las órdenes, fijas; los datos, ya comprobados por formas_root."""
        t = paso["tipo"]
        if t == "apt":
            nombres = paso["paquetes"]
            if paso["accion"] == "update":
                return self.sistema.terminal(["apt-get", "update", *APT_OPCIONES], ESPERA_TERMINAL)
            sim = ("--with-new-pkgs", "upgrade") if paso["accion"] == "upgrade" else ("install", "--", *nombres)
            _, quita = self._simular(*sim)
            if quita is None:
                return 1, "apt: no pude simular la instalación"
            if quita:   # instalar o actualizar nunca quita nada (y menos lo del sistema)
                return 1, f"apt: quitaría {', '.join(quita[:10])}; no lo hago"
            if paso["accion"] == "upgrade":
                return self.sistema.terminal(["apt-get", "-y", "--with-new-pkgs", *APT_OPCIONES, "upgrade"],
                                             ESPERA_TERMINAL)
            return self.sistema.terminal(["apt-get", "install", "-y", *APT_OPCIONES, "--", *nombres], ESPERA_TERMINAL)
        if t == "repositorio":
            return self.sistema.terminal(["add-apt-repository", "-y", paso["fuente"]], ESPERA_TERMINAL)
        if t in ("quitar_repositorio", "quitar_fuente"):
            return self._quitar_repositorio(paso)
        if t == "fuente":
            return self.sistema.terminal(["tee", paso["ruta"]], 60, entrada=paso["contenido"])
        if t == "llavero":
            return self.sistema.terminal(["install", "-m", "0755", "-d", "/etc/apt/keyrings"], 60)
        if t == "leer_llave":
            return self.sistema.terminal(["chmod", "a+r", paso["ruta"]], 60)
        if t == "llave":
            carpeta = self.sistema.carpeta_nueva("llave")
            if not carpeta:
                return 1, "no pude preparar la carpeta de la llave"
            bajada = f"{carpeta}/llave"
            fallo = self.sistema.bajar(paso["url"], bajada, 1_000_000, espera=120)
            if fallo:
                return 1, f"no pude bajar la llave ({fallo})"
            if paso["dearmor"]:
                return self.sistema.terminal(["gpg", "--homedir", "/tmp", "--batch", "--yes", "--dearmor", "-o",
                                              paso["ruta"], bajada], 60)
            return self.sistema.terminal(["install", "-D", "-m", "0644", bajada, paso["ruta"]], 60)
        if t == "flatpak_remoto":
            return self.sistema.terminal(["flatpak", "remote-add", "--system", "--if-not-exists", paso["nombre"],
                                          paso["url"]], 300)
        if t == "flatpak":
            return self.sistema.terminal(["flatpak", "install", "--system", "--noninteractive", "-y", paso["remoto"],
                                          paso["id"]], ESPERA_TERMINAL)
        if t == "servicio":
            return self.sistema.terminal(["systemctl", paso["verbo"], *(["--now"] if paso["ahora"] else []),
                                          *paso["unidades"]], 300)
        return 1, "paso desconocido"

    def _terminal_parar(self, args, al_paso):
        self.sistema.parar_terminal()
        return _si("Orden parada.")

    # ---------- ia.mejorar / ia.cancelar ----------
    def _ia_mejorar(self, args, al_paso):
        if self.sistema.activa(UNIDAD_IA):
            return _si("Ya estoy bajando una IA. Te aviso al terminar.", datos={"vigilar": True})
        # TimeoutStopSec=360: al cancelar, «ia mejorar» vuelve a la IA de antes y la reinicia (hasta 300 s); con 90 s
        # systemd la mataba a medias (revisión 17/11)
        props = ["RuntimeDirectory=" + UNIDAD_IA, "RuntimeDirectoryPreserve=yes", "RuntimeDirectoryMode=0755",
                 "Nice=10", "IOSchedulingClass=idle", "ProtectHome=yes", "PrivateTmp=yes", "TimeoutStopSec=360",
                 "After=network-online.target"]
        if not self.sistema.lanzar(UNIDAD_IA, ["/usr/bin/python3", "-I", PROGRAMA_IA, "mejorar", args["archivo"]],
                                   props):
            return _no("fallo")
        return _si("Empiezo a bajar la IA. Te aviso al terminar.", datos={"vigilar": True})

    def _ia_cancelar(self, args, al_paso):
        if not self.sistema.activa(UNIDAD_IA):
            return _si("No estoy bajando ninguna IA ahora.", datos={"nada": True})
        codigo, _ = self._correr("systemctl", "stop", "--no-block", UNIDAD_IA + ".service")
        return _si("Descarga cancelada.") if codigo == 0 else _no("fallo")

    # ---------- impresora.complemento_hp (JC 20/11) ----------
    def _impresora_complemento_hp(self, args, al_paso):
        """El complemento de HP (hplip-VERSION-plugin.run) para impresoras como la LaserJet M1120 MFP: sin él, hpcups
        falla («Plugin version is not matching») y los trabajos se quedan en la cola. Lo mismo que hace «hp-plugin»,
        sin preguntas: se baja de la web de HP (solo https), se comprueba la firma de HP con sus llaves fijadas aquí
        (huella completa; gpgv, sin llaveros del sistema ni servidores de llaves) y solo entonces se abre y corre su
        installPlugin.py, en una unidad aparte (Asus 23/11: el envoltorio de HP ya no funciona en Ubuntu, ver abajo). El «sí» de la persona (que vio «Licencia de HP») es la respuesta a su pregunta de la
        licencia. Si la firma no cuadra, no se ejecuta nada y se borra lo bajado."""
        version = reglas.version_hplip(self.sistema.archivo("/etc/hp/hplip.conf"))
        if not version:
            return _no("no_esta", "No encuentro el programa de impresoras de HP en el equipo.")
        if reglas.complemento_hp_puesto(self.sistema.archivo(HP_ESTADO), version):
            return _si("El complemento de HP ya estaba puesto.", datos={"ya": True})
        carpeta = self.sistema.carpeta_nueva("hp")
        if not carpeta:
            return _no("fallo")
        nombre = f"hplip-{version}-plugin.run"
        run, asc, anillo = f"{carpeta}/{nombre}", f"{carpeta}/{nombre}.asc", f"{carpeta}/hp.gpg"
        try:
            al_paso("Descargando el complemento de HP…", 0.1)
            # Con Python, no con curl: la ISO no trae curl y el 22/11 en el Asus las dos webs «fallaron» al instante
            # sin decir nada (no había programa) y Markai preguntó «¿Hay internet?» con internet.
            motivos = []
            for web in HP_FUENTES:
                for url, destino in ((web + nombre, run), (web + nombre + ".asc", asc)):
                    motivo = self.sistema.bajar(url, destino, HP_TOPE, espera=600)
                    if motivo:
                        log.warning("complemento de HP: no bajó de %s (%s)", url, motivo)
                        motivos.append(motivo)
                        self.sistema.borrar(run)
                        self.sistema.borrar(asc)
                        break
                else:
                    break
            else:
                if all(m == "red" for m in motivos):
                    return _no("sin_red", "No pude descargar el complemento de HP. ¿Hay internet?")
                if "disco" in motivos:
                    return _no("fallo", "No pude guardar el complemento de HP en el equipo. Lo he dejado como estaba.")
                return _no("no_disponible", "Las webs de HP no me dejan bajar el complemento ahora mismo. "
                                            "Puedo intentarlo más tarde.")
            al_paso("Comprobando la firma de HP…", 0.6)
            if not self.sistema.escribir(anillo, reglas.desarmar(HP_LLAVES)):
                return _no("fallo")
            codigo, estado = self._correr("gpgv", "--homedir", carpeta, "--status-fd", "1", "--keyring", anillo,
                                          "--", asc, run, espera=60)
            if codigo != 0 or not reglas.firma_buena(estado, HP_HUELLAS):
                log.warning("complemento de HP sin firma buena: %s", estado[-400:])
                return _no("firma", "Lo que bajé no lleva la firma de HP, así que no lo instalo.")
            # Asus 23/11: «sh hplip-3.24.4-plugin.run -- -i» fallaba siempre con «Unable to load pkit...is HPLIP
            # installed?». Su plugin_install.py (el envoltorio de HP, líneas 161-176) importa base.pkit sin condición y
            # sale con error si no está; Ubuntu lo quitó en hplip 3.24.4+dfsg0-0ubuntu12 (CVE-2026-91XXX.patch borra
            # base/pkit.py y PolicyKit), así que tampoco el hp-plugin de Ubuntu puede ya. Ese envoltorio solo enseña la
            # licencia y pide la contraseña (su/sudo) para lanzar installPlugin.py, que es quien copia según
            # plugin.spec con el pluginhandler del sistema (el de Ubuntu, que además solo copia a sus carpetas
            # permitidas). Así que: el brazo abre el archivo ya firmado sin ejecutar nada suyo (es un makeself: un
            # tar.gz detrás de un guion de shell; se saca con tarfile y el filtro «data», sin dueños ni rutas fuera) y
            # root corre solo installPlugin.py. La licencia ya la aceptó la persona con su «sí».
            destino = f"{carpeta}/plugin"
            al_paso("Abriendo el complemento de HP…", 0.7)
            if not self.sistema.abrir_makeself(run, destino):
                return _no("fallo_hp", HP_NO_ABRE)
            # lo que trae dentro tiene que ser de esta versión (la firma cubre el archivo, no su nombre)
            if self.sistema.archivo(f"{destino}/version.txt").strip() != version:
                log.warning("complemento de HP: dentro dice %r y el sistema tiene %s",
                            self.sistema.archivo(f"{destino}/version.txt")[:40], version)
                return _no("fallo_hp", HP_NO_ABRE)
            # -I: sin PYTHONPATH ni la carpeta del script en sys.path; installPlugin.py añade él mismo /usr/share/hplip
            codigo = self._tarea(["/usr/bin/python3", "-I", f"{destino}/installPlugin.py"], al_paso,
                                 "Instalando el complemento de HP", espera=600, carpeta=destino)
            if not reglas.complemento_hp_puesto(self.sistema.archivo(HP_ESTADO), version):
                return _no("fallo_hp", HP_NO_INSTALA)
            if codigo != 0:
                # copyFiles ya apuntó la versión en hplip.state (lo último que hace tras copiar); lo que falló después
                # es la línea del escáner en /etc/sane.d/dll.conf, que no impide imprimir
                log.warning("complemento de HP: puesto, pero installPlugin.py acabó con %s", codigo)
            return _si("Listo: puse el complemento de HP. Tu impresora ya puede imprimir.", datos={"version": version})
        finally:
            self.sistema.borrar_carpeta(carpeta)

    # ---------- markai.actualizar (beta pública, 25/11) ----------
    def _markai_no(self, motivo):
        if motivo == "disco":
            return _no("fallo", "No pude guardar la actualización de Markai en el equipo (¿el disco está lleno?).")
        return _no(MARKAI_MOTIVO.get(motivo, motivo), MARKAI_NO.get(MARKAI_MOTIVO.get(motivo, motivo)))

    def _markai_visto(self, m, visto):
        """Apunta la fecha del último manifiesto bueno (firmado): uno más viejo ya no se acepta (repetición)."""
        if m["fecha"] > (visto.get("fecha") or 0):
            self.sistema.guardar("canal", {"fecha": m["fecha"], "version": m["version"]})

    def _markai_actualizar(self, args, al_paso):
        """Tras el «sí» a «Hay una actualización de Markai… ¿La pongo?» (v3/sistema/novedades). Nada de la sesión se
        cree: el brazo vuelve a bajar el manifiesto de la URL de /etc/markai/actualizaciones.conf, mira su firma, que no
        sea repetido ni más viejo que lo puesto, que sea la versión que vio la persona, baja el .sh (tamaño y sha256 del
        manifiesto), mira su propia firma con markai-actualizar y su versión, y solo entonces lo lanza de fondo."""
        base = canal.url_base(self.sistema.archivo(canal.CONF))
        if not base:
            return _no("sin_canal", MARKAI_NO["sin_canal"])
        if self.sistema.activa(UNIDAD_MARKAI):
            return _si("Ya estoy poniendo la actualización de Markai. Te aviso al terminar.", datos={"vigilar": True})
        red = canal.red(self._correr(*canal.ORDEN_METERED, espera=10)[1],
                        self._correr(*canal.ORDEN_CONECTIVIDAD, espera=10)[1])
        if red != "ok":
            return _no(red, MARKAI_NO["medida"] if red == "medida" else MARKAI_NO["red"])
        carpeta = self.sistema.carpeta_nueva("markai")
        if not carpeta:
            return _no("fallo")
        lanzada = False
        try:
            al_paso("Buscando la actualización de Markai…", 0.05)
            visto = self.sistema.leer("canal") or {}
            if not isinstance(visto, dict) or type(visto.get("fecha")) is not int:
                visto = {}
            puesta = canal.instalada(self.sistema.archivo(canal.INSTALADA))

            def bajar(url, destino, tope):
                return self.sistema.bajar(url, destino, tope, espera=1800, agente=canal.AGENTE)
            try:
                m = canal.buscar(base, carpeta, bajar, lambda argv: self._correr(*argv)[0], canal.LLAVES, puesta,
                                 visto.get("fecha", 0))
            except canal.Rechazo as e:
                log.warning("markai.actualizar: %s", e)
                if getattr(e, "manifiesto", None):
                    self._markai_visto(e.manifiesto, visto)
                return self._markai_no(e.motivo)
            self._markai_visto(m, visto)
            if m["version"] != args["version"]:
                return self._markai_no("cambio")
            archivo = f"{carpeta}/markai-{m['version']}.sh"
            al_paso(f"Bajando la actualización de Markai {m['version']}…", 0.2)
            try:
                canal.bajar_archivo(m, archivo, bajar)
            except canal.Rechazo as e:
                log.warning("markai.actualizar: %s", e)
                return self._markai_no(e.motivo)
            al_paso("Comprobando la firma de Markai Studio…", 0.8)
            if (self._correr(ACTUALIZAR, "--comprobar", archivo, espera=300)[0] != 0
                    or canal.version_del_sh(self.sistema.archivo(archivo)) != m["version"]):
                log.warning("markai.actualizar: el .sh %s no pasa su firma o no es la versión %s", archivo, m["version"])
                return self._markai_no("firma")
            if not self.sistema.lanzar(UNIDAD_MARKAI, [ACTUALIZAR, "--del-canal", archivo, m["version"]],
                                       ["Nice=5", "After=network-online.target"]):
                return _no("fallo")
            lanzada = True
            return _si(f"Empiezo a poner la actualización de Markai {m['version']}. Tarda unos minutos; al terminar, "
                       "Markai se reinicia solo y te lo digo.", datos={"vigilar": True, "version": m["version"]})
        finally:
            if not lanzada:
                self.sistema.borrar_carpeta(carpeta)

    # ---------- la foto del sistema (JC 24/11) ----------
    def _foto_antes(self, tipo, motivo, al_paso):
        al_paso("Guardando cómo está el sistema, por si hay que volver atrás…", -1.0)
        return bool(self.sistema.foto_tomar(tipo, motivo))

    @staticmethod
    def _cuando(info):
        try:
            return time.strftime("del %d/%m a las %H:%M", time.localtime(float(info.get("cuando", 0))))
        except (TypeError, ValueError, OverflowError):
            return ""

    def _plan(self, info):
        """(plan, huella) para volver a esa foto, o (None, None) si no se pudo leer algo. El plan lleva lo que apt
        pondría o quitaría de más (su simulación), así la persona lo ve y la huella lo ata."""
        antes = self.sistema.foto_paquetes(info["id"])
        ahora = self.sistema.paquetes_instalados()
        if not antes or not ahora:
            return None, None
        plan = reglas.plan_volver(antes, ahora, self.sistema.disponible, self.sistema.base())
        if not reglas.plan_vacio(plan) and not reglas.plan_grande(plan):
            try:
                ordenes = reglas.ordenes_plan(plan)
            except ArgumentosMalos:
                log.warning("foto %s con nombres raros", info["id"])
                return None, None
            instala, quita = self._simular("install", "--allow-downgrades", "--no-install-recommends", "--", *ordenes)
            if instala is None:
                return None, None
            plan = reglas.plan_con_ademas(plan, instala, quita)
        return plan, reglas.huella_plan(plan)

    def _foto_tomar(self, args, al_paso):
        manual = next((f for f in self.sistema.fotos() if f.get("tipo") == "manual"), None)
        try:
            hace = abs(time.time() - float((manual or {}).get("cuando", 0)))
        except (TypeError, ValueError):
            hace = FOTO_MANUAL_CADA
        if manual and hace < FOTO_MANUAL_CADA:
            return _si("Ya guardé una foto del sistema hace menos de una hora: esa vale.", datos={"foto": manual["id"]})
        if not self._foto_antes("manual", args["motivo"], al_paso):
            return _no("sin_foto", "No pude guardar la foto del sistema (¿el disco está lleno?).")
        return _si("Listo: guardé una foto de cómo está el sistema. Si algo se tuerce, dime «vuelve el sistema como "
                   "estaba» y lo dejo así.")

    def _foto_ver(self, args, al_paso):
        tipo = args.get("tipo", "")
        fotos = [f for f in self.sistema.fotos() if (f.get("tipo") == tipo if tipo else f.get("tipo") != "volver")]
        if not fotos:
            return _si("No tengo ninguna foto del sistema de antes de eso. La guardo yo solo antes de instalar "
                       "controladores o actualizar el sistema.", datos={"nada": True})
        f = fotos[0]
        plan, huella = self._plan(f)
        if plan is None:
            return _no("fallo")
        cuando = self._cuando(f)
        if reglas.plan_vacio(plan) and plan["sin_vuelta"]:
            n = len(plan["sin_vuelta"])
            return _si(f"Desde la foto {cuando} cambiaron {n} programa{'s' if n != 1 else ''}, pero sus versiones de "
                       "antes ya no están en las fuentes: así no puedo volver atrás.", datos={"nada": True})
        if reglas.plan_vacio(plan):
            return _si(f"El sistema tiene los mismos programas que en la foto {cuando}: no hay nada que volver.",
                       datos={"nada": True})
        resumen = reglas.resumen_plan(plan)
        if reglas.plan_grande(plan):
            return _si(f"Desde la foto {cuando} cambió demasiado para volver atrás sin riesgo ({resumen}). No lo "
                       "haría.", datos={"nada": True})
        if plan.get("quitaria"):
            return _si(f"Volver a la foto {cuando} obligaría a quitar otros programas que ya estaban en ella "
                       f"({reglas._nombres(plan['quitaria'])}). No lo haría.", datos={"nada": True})
        return _si(f"La foto {cuando} ({f.get('motivo', '')}). Para volver: {resumen}.",
                   datos={"foto": f["id"], "plan": huella, "resumen": resumen, "cuando": cuando,
                          "boton": bool(plan["boton"])})

    def _foto_volver(self, args, al_paso):
        info = next((f for f in self.sistema.fotos() if f["id"] == args["foto"]), None)
        if info is None:
            return _no("no_esta", "Ya no tengo esa foto del sistema.")
        al_paso("Mirando qué cambió desde la foto…", -1.0)
        plan, huella = self._plan(info)
        if plan is None:
            return _no("fallo")
        if huella != args["plan"]:
            return _no("cambio", "El sistema cambió desde que te lo pregunté. Pídemelo otra vez y te digo qué haría.")
        if reglas.plan_vacio(plan):
            return _si("El sistema ya estaba como en la foto.")
        if reglas.plan_grande(plan):
            return _no("grande", "Cambió demasiado desde esa foto para volver atrás sin riesgo. No lo hago.")
        if plan["boton"] and not args.get("boton"):
            # quita lo que trae el sistema o baja algo de versión (un parche que se pierde): solo con el botón
            return _no("boton", "Volver así quita partes del sistema o devuelve programas a una versión de antes. Para "
                                "eso, toca el botón «Sí» en la pantalla.")
        if plan.get("quitaria"):
            return _no("quitaria", "Volver así obligaría a quitar otros programas que ya estaban en la foto. No lo "
                                   "hago.", datos={"quitaria": plan["quitaria"][:10]})
        ordenes = reglas.ordenes_plan(plan)   # ya miradas en _plan
        permitidos = {reglas.base_paquete(p) for p in plan["quitar"]}
        # y ahora otra foto: la vuelta también se puede deshacer
        if not self._foto_antes("volver", f"antes de volver a la foto {self._cuando(info)}", al_paso):
            return _no("sin_foto", FOTO_NO)
        codigo = self._tarea(["apt-get", "install", "-y", "--allow-downgrades", "--no-install-recommends",
                              *APT_OPCIONES, "--", *ordenes], al_paso, "Volviendo el sistema a como estaba")
        ahora = self.sistema.paquetes_instalados() or {}
        siguen = [p for p in plan["quitar"] if p in ahora]
        faltan = [p for p, v in plan["poner"] + plan["bajar"] if ahora.get(p) != v]
        if codigo != 0 or siguen or faltan:
            return _no("fallo", "No pude dejarlo todo como estaba. Lo que se pudo, quedó; el resto sigue igual.",
                       datos={"siguen": siguen[:10], "faltan": faltan[:10]})
        return _si(f"Listo: los programas volvieron a como estaban {self._cuando(info)}. Reinicia el equipo cuando "
                   "puedas para terminar.", datos={"paquetes": sorted(permitidos)[:50]})

    # ---------- red.celular (JC 24/11; revisión 24/11) ----------
    def _ufw_activo(self):
        # (sin «ufw status»: llama a iptables, que aquí dentro no se puede; lo dice su configuración)
        activo = re.search(r"^\s*ENABLED\s*=\s*yes\s*$", self.sistema.archivo("/etc/ufw/ufw.conf"), re.M | re.I)
        return bool(activo and self.sistema.existe("/usr/sbin/ufw"))

    def _ufw(self, accion, red, al_paso, texto, puertos=None, comentario="Markai: KDE Connect"):
        puertos = puertos or (("tcp", PUERTOS_CELULAR), ("udp", PUERTOS_CELULAR))
        bien = True
        for proto, puerto in puertos:
            orden = ["/usr/sbin/ufw", *(["delete"] if accion == "delete" else []), "allow", "proto", proto, "from",
                     red, "to", "any", "port", puerto]
            if accion != "delete":
                orden += ["comment", comentario]
            bien = self._tarea(orden, al_paso, texto, espera=60) == 0 and bien
        return bien

    def _red_celular(self, args, al_paso):
        """KDE Connect habla por los puertos 1714-1764. Si el cortafuegos (ufw) está activo, se abren solo esos, solo
        para la subred de la conexión de AHORA (la que vio la persona en la pregunta, con su nombre) y solo con el
        botón. Nunca en una red marcada como pública. Si ufw no está activo, no se toca nada."""
        if not args.get("boton"):
            return _no("boton", "Para abrir los puertos del celular en tu cortafuegos, toca el botón «Sí» en la "
                                "pantalla.")
        red = self.sistema.red_actual()
        if not red or red.get("conexion") != args["conexion"] or args["subred"] not in red.get("subredes", ()):
            return _no("cambio", "Ya no estás conectado a esa red. Pídemelo otra vez y te digo cuál abriría.")
        if str(red.get("zona") or "").lower() in ZONAS_FUERA:
            return _no("publica", f"La red «{args['conexion']}» está marcada como pública: ahí no abro los puertos del "
                                  "celular.")
        if not self._ufw_activo():
            return _si("", datos={"cortafuegos": False})
        al_paso("Abriendo en el cortafuegos los puertos del celular…", -1.0)
        abiertas = list((self.sistema.leer("celular") or {}).get("redes") or [])
        if args["subred"] not in abiertas:   # se apunta antes: si algo falla a medias, cerrar también la quita
            self.sistema.guardar("celular", {"redes": abiertas + [args["subred"]]})
        if not self._ufw("allow", args["subred"], al_paso, "Abriendo el cortafuegos"):
            return _no("fallo", "No pude abrir los puertos del celular en tu cortafuegos.")
        return _si(f"Tu cortafuegos estaba activo: abrí solo los puertos de KDE Connect (1714 a 1764), y solo para la "
                   f"red «{args['conexion']}» ({args['subred']}).", datos={"cortafuegos": True})

    def _red_celular_cerrar(self, args, al_paso):
        """Quita las reglas de KDE Connect que puso Markai (al deshacer o al desemparejar). Solo quita: sin permiso."""
        redes = list((self.sistema.leer("celular") or {}).get("redes") or [])
        if not self._ufw_activo() and not redes:
            return _si("", datos={"cortafuegos": False})
        if not self.sistema.existe("/usr/sbin/ufw"):
            return _si("", datos={"cortafuegos": False})
        al_paso("Cerrando en el cortafuegos los puertos del celular…", -1.0)
        bien = True
        for red in [r for r in redes if reglas.subred_valida(r)] + [r for r in REDES_VIEJAS if r not in redes]:
            bien = self._ufw("delete", red, al_paso, "Cerrando el cortafuegos") and bien
        if not bien:
            return _no("fallo", "No pude cerrar del todo los puertos del celular en tu cortafuegos.")
        self.sistema.guardar("celular", {"redes": []})
        return _si("Cerré en tu cortafuegos los puertos de KDE Connect.", datos={"cortafuegos": True})

    # ---------- red.equipos (JC 25/11) ----------
    def _red_equipos(self, args, al_paso):
        """Syncthing: como red.celular, pero con sus puertos (PUERTOS_EQUIPOS), solo para la subred de la conexión de
        ahora, con el botón y nunca en una red pública. Si ufw no está activo, no se toca nada."""
        if not args.get("boton"):
            return _no("boton", "Para abrir la puerta a tus equipos en el cortafuegos, toca el botón «Sí» en la "
                                "pantalla.")
        red = self.sistema.red_actual()
        if not red or red.get("conexion") != args["conexion"] or args["subred"] not in red.get("subredes", ()):
            return _no("cambio", "Ya no estás conectado a esa red. Pídemelo otra vez y te digo cuál abriría.")
        if str(red.get("zona") or "").lower() in ZONAS_FUERA:
            return _no("publica", f"La red «{args['conexion']}» está marcada como pública: ahí no abro la puerta a tus "
                                  "equipos.")
        if not self._ufw_activo():
            return _si("", datos={"cortafuegos": False})
        al_paso("Abriendo en el cortafuegos la puerta de tus equipos…", -1.0)
        abiertas = list((self.sistema.leer("equipos") or {}).get("redes") or [])
        if args["subred"] not in abiertas:   # se apunta antes: si algo falla a medias, cerrar también la quita
            self.sistema.guardar("equipos", {"redes": abiertas + [args["subred"]]})
        if not self._ufw("allow", args["subred"], al_paso, "Abriendo el cortafuegos", PUERTOS_EQUIPOS,
                         "Markai: mis equipos"):
            return _no("fallo", "No pude abrir la puerta a tus equipos en el cortafuegos.")
        return _si(f"Tu cortafuegos estaba activo: abrí solo la puerta de tus equipos, y solo para la red "
                   f"«{args['conexion']}» ({args['subred']}).", datos={"cortafuegos": True})

    def _red_equipos_cerrar(self, args, al_paso):
        """Quita las reglas de mis equipos que puso Markai. Solo quita: sin permiso."""
        redes = [r for r in (self.sistema.leer("equipos") or {}).get("redes") or [] if reglas.subred_valida(r)]
        if not redes or not self.sistema.existe("/usr/sbin/ufw"):
            return _si("", datos={"cortafuegos": False})
        al_paso("Cerrando en el cortafuegos la puerta de tus equipos…", -1.0)
        bien = all([self._ufw("delete", red, al_paso, "Cerrando el cortafuegos", PUERTOS_EQUIPOS) for red in redes])
        if not bien:
            return _no("fallo", "No pude cerrar del todo la puerta de tus equipos en el cortafuegos.")
        self.sistema.guardar("equipos", {"redes": []})
        return _si("Cerré en tu cortafuegos la puerta de tus equipos.", datos={"cortafuegos": True})

    # ---------- equipo.info ----------
    def _equipo_info(self, args, al_paso):
        so = dict(re.findall(r'^(\w+)="?(.*?)"?$', self.sistema.archivo("/etc/os-release"), re.M))
        cpu = re.search(r"^(?:model name|Hardware|Model)\s*:\s*(.+)$", self.sistema.archivo("/proc/cpuinfo"), re.M)
        nucleos = self.sistema.archivo("/proc/cpuinfo").count("processor\t:") or os.cpu_count() or 1
        mem = re.search(r"^MemTotal:\s+(\d+)", self.sistema.archivo("/proc/meminfo"), re.M)
        memoria = round(int(mem.group(1)) / 1024 / 1024, 1) if mem else 0
        total, libre = self.sistema.disco("/")
        graficas = [d["nombre"] for d in reglas.lspci(self._correr("lspci", "-nnk")[1]) if d["clase"][:2] == "03"]
        bateria = self.sistema.archivo("/sys/class/power_supply/BAT0/capacity").strip()
        _, nucleo_linux = self._correr("uname", "-r")
        _, arq = self._correr("dpkg", "--print-architecture")
        datos = {"sistema": so.get("PRETTY_NAME", ""), "procesador": cpu.group(1).strip() if cpu else "",
                 "nucleos": nucleos, "memoria_gb": memoria, "disco_gb": round(total / 1e9), "libre_gb": round(libre / 1e9),
                 "graficas": graficas, "bateria": int(bateria) if bateria.isdigit() else None,
                 "linux": nucleo_linux.strip(), "arquitectura": arq.strip(),
                 "arranque_seguro": "SecureBoot enabled" in self._correr("mokutil", "--sb-state")[1]}
        texto = (f"Tu equipo tiene {datos['nucleos']} núcleos, {str(memoria).replace('.', ',')} GB de memoria y "
                 f"{datos['libre_gb']} GB libres de {datos['disco_gb']} GB.")
        if datos["bateria"] is not None:
            texto += f" Batería al {datos['bateria']} %."
        return _si(texto, datos=datos)
