#!/usr/bin/python3 -I
# SPDX-License-Identifier: GPL-3.0-or-later
"""markai-brazo · servicio del bus del sistema `org.markai.Brazo` (root, activado por D-Bus y systemd).

Solo hace de puerta: averigua de verdad quién llama y se lo pasa a verbos.py, que decide.
  - uid de quien llama: GetConnectionCredentials (lo dice el bus, no el que llama)
  - que sea el núcleo de esa persona: el cgroup de su proceso (por pidfd, para que no valga un PID reciclado)
    termina en markai-nucleo.service dentro de user@UID.service
  - y que ese proceso sea DE VERDAD el núcleo instalado (auditoría 22/11): el cgroup lo decide la persona (cualquier
    programa suyo podía ponerse ahí con un añadido en ~/.config/systemd/user o systemd-run --user). Se mira en /proc:
    el ejecutable es el python3 del sistema, la orden es exactamente la de la unidad (con -s -E: sin paquetes de la
    casa ni PYTHON*), el programa es de root y nadie más puede cambiarlo, sin LD_PRELOAD ni parecidos en su entorno,
    nadie lo depura (TracerPid) y vive en los mismos espacios de nombres que el systemd de esa persona (no dentro de
    un bwrap/unshare que le ponga otros archivos delante). Para leer eso, el brazo tiene CAP_SYS_PTRACE (solo eso;
    el filtro de llamadas sigue sin ptrace).
  - polkit (org.markai.brazo.usar) sobre ese proceso: sesión local y activa y del grupo markai-brazo
  - logind: la sesión gráfica de esa persona está activa, no es remota y NO está bloqueada (LockedHint)

Interfaz org.markai.Brazo1 en /org/markai/Brazo:
  Permiso(s verbo, s args_json) → s ficha                (error org.markai.Brazo1.Error.Rechazado con el porqué)
  Hacer(s verbo, s args_json, s ficha) → s resultado_json
  ConectarWifi(s args_json, s ficha, s clave) → s resultado_json   (solo red.conectar; la clave la escribe la persona)
  señal Paso(s texto, d fraccion)  → solo a quien hizo el pedido (fraccion -1 si no se sabe)
Si nadie lo usa en 10 minutos y no hay fichas vivas, se cierra (D-Bus lo vuelve a arrancar al llamarlo).
"""
import json
import logging
import os
import re
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gi  # noqa: E402
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from sistema import Sistema  # noqa: E402
import verbos as verbos_mod  # noqa: E402
from verbos import Auditoria, Brazo, Llamador  # noqa: E402

NOMBRE, RUTA, INTERFAZ = "org.markai.Brazo", "/org/markai/Brazo", "org.markai.Brazo1"
ACCION_POLKIT = "org.markai.brazo.usar"
ACCION_TERMINAL = "org.markai.brazo.terminal"   # M-c: con contraseña (apagado: verbos.TERMINAL_ROOT_CON_CONTRASENA)
UNIDADES = set(os.environ.get("MARKAI_BRAZO_UNIDADES", "markai-nucleo.service").split())
REPOSO = 600  # segundos sin uso para cerrarse

log = logging.getLogger("markai.brazo")

XML = f"""<node>
 <interface name="{INTERFAZ}">
  <method name="Permiso">
   <arg type="s" name="verbo" direction="in"/><arg type="s" name="args_json" direction="in"/>
   <arg type="s" name="ficha" direction="out"/>
  </method>
  <method name="Hacer">
   <arg type="s" name="verbo" direction="in"/><arg type="s" name="args_json" direction="in"/>
   <arg type="s" name="ficha" direction="in"/><arg type="s" name="resultado_json" direction="out"/>
  </method>
  <method name="ConectarWifi">
   <arg type="s" name="args_json" direction="in"/><arg type="s" name="ficha" direction="in"/>
   <arg type="s" name="clave" direction="in"/><arg type="s" name="resultado_json" direction="out"/>
  </method>
  <signal name="Paso"><arg type="s" name="texto"/><arg type="d" name="fraccion"/></signal>
 </interface>
</node>"""

CGROUP = re.compile(r"^0::/user\.slice/user-(\d+)\.slice/user@(\d+)\.service/(?:.+/)?([^/]+\.service)$")

# Quién es el núcleo de verdad (auditoría 22/11): la orden exacta de v3/sistema/markai-nucleo.service
NUCLEO_PROGRAMA = "/usr/lib/markai/v3/nucleo/nucleo.py"
NUCLEO_ORDEN = ["/usr/bin/python3", "-s", "-E", NUCLEO_PROGRAMA]
PYTHON = "/usr/bin/python3"
# Nada de código metido en el python del núcleo (LD_PRELOAD, módulos de GIO, de OpenSSL o de glibc…): todo lo que tiene
# cargado como ejecutable (/proc/PID/maps, «x») tiene que ser de root y que nadie más pueda escribirlo. Se mira lo cargado
# y no el entorno porque /proc/PID/environ es 0400 de la persona: el brazo (sin CAP_DAC_*) no puede leerlo (VM 22/11).


def _solo_de_root(ruta):
    """El archivo y todas sus carpetas hasta / son de root y nadie más puede escribirlos."""
    ruta = os.path.realpath(ruta)
    while True:
        st = os.stat(ruta)
        if st.st_uid != 0 or st.st_mode & 0o022:
            return False
        if ruta == "/":
            return True
        ruta = os.path.dirname(ruta)


def es_el_nucleo(pid, uid, gestor, proc="/proc", orden=None, python=PYTHON, programa_seguro=_solo_de_root):
    """¿El proceso `pid` es el núcleo instalado, sin nada metido? `gestor`: el PID del systemd de esa persona
    (user@UID.service). → (sí, motivo del no)."""
    orden = NUCLEO_ORDEN if orden is None else orden
    base = f"{proc}/{pid}"
    try:
        with open(f"{base}/status") as f:
            estado = dict(l.split(":", 1) for l in f.read().splitlines() if ":" in l)
        if {int(x) for x in estado["Uid"].split()} != {uid}:
            return False, "uid"
        if int(estado.get("TracerPid", "0").strip() or 0) != 0:
            return False, "depurado"
        with open(f"{base}/cmdline", "rb") as f:
            argv = [a.decode(errors="replace") for a in f.read().split(b"\0")[:-1]]
        if argv != orden:
            return False, "orden"
        exe, real = os.stat(f"{base}/exe"), os.stat(python)
        if (exe.st_dev, exe.st_ino) != (real.st_dev, real.st_ino):
            # tras una actualización de python, el que corre es el de antes (borrado): vale si estaba en el mismo sitio
            if os.readlink(f"{base}/exe") != os.path.realpath(python) + " (deleted)":
                return False, "ejecutable"
        if not programa_seguro(orden[-1]):
            return False, "programa"
        vistos = set()
        with open(f"{base}/maps") as f:
            for linea in f:
                partes = linea.split(None, 5)
                if len(partes) < 6 or "x" not in partes[1] or not partes[5].startswith("/"):
                    continue
                ruta = partes[5].rstrip("\n")
                if ruta.endswith(" (deleted)"):   # tras un parche, la biblioteca de antes: vale su carpeta
                    ruta = os.path.dirname(ruta[:-len(" (deleted)")]) or "/"
                if ruta in vistos:
                    continue
                vistos.add(ruta)
                if not programa_seguro(ruta):
                    return False, "cargado"
        for ns in ("mnt", "user", "pid"):
            if os.readlink(f"{base}/ns/{ns}") != os.readlink(f"{proc}/{gestor}/ns/{ns}"):
                return False, f"ns {ns}"
    except (OSError, ValueError, KeyError, TypeError) as e:
        return False, f"no se pudo mirar ({type(e).__name__})"
    return True, ""


class Servicio:
    def __init__(self, bus):
        self.bus = bus
        registro = os.environ.get("LOGS_DIRECTORY", "/var/log/markai-v3").split(":")[0]
        sistema = Sistema()
        sistema.base()  # la foto de lo que trae el sistema, antes de instalar nada (si la ISO no trae la lista)
        self.brazo = Brazo(sistema, Auditoria(os.path.join(registro, "brazo.jsonl")))
        self.lazo = GLib.MainLoop()
        self.en_marcha = 0
        self._cerrojo = threading.Lock()
        self._reposo = None
        self._armar_reposo()

    # ---------- quién llama ----------
    def _dbus(self, destino, ruta, interfaz, metodo, args, firma, espera=5000):
        return self.bus.call_sync(destino, ruta, interfaz, metodo, args, GLib.VariantType(firma), 0, espera,
                                  None).unpack()

    def _proceso(self, remitente):
        """→ (uid, pid, fd del pidfd o -1). El uid y el proceso los da el bus, no quien llama."""
        resp, fds = self.bus.call_with_unix_fd_list_sync(
            "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetConnectionCredentials",
            GLib.Variant("(s)", (remitente,)), GLib.VariantType("(a{sv})"), 0, 5000, None, None)
        datos = resp.unpack()[0]
        uid, pid, pidfd = int(datos["UnixUserID"]), int(datos.get("ProcessID", 0)), -1
        if "ProcessFD" in datos and fds is not None:
            try:
                pidfd = fds.get(datos["ProcessFD"])
                pid = self._pid_de(pidfd) or pid
            except GLib.Error:
                pidfd = -1
        return uid, pid, pidfd

    @staticmethod
    def _pid_de(pidfd):
        try:
            with open(f"/proc/self/fdinfo/{pidfd}") as f:
                m = re.search(r"^Pid:\s*(-?\d+)", f.read(), re.M)
            return int(m.group(1)) if m and int(m.group(1)) > 0 else 0
        except OSError:
            return 0

    def _unidad(self, uid, pid, pidfd):
        """La unidad de systemd del proceso si es de esa persona (user@UID.service), o ""."""
        try:
            if pid <= 0 or os.stat(f"/proc/{pid}").st_uid != uid:
                return ""
            with open(f"/proc/{pid}/cgroup") as f:
                linea = f.read().strip().splitlines()[-1]
            if pidfd >= 0 and self._pid_de(pidfd) != pid:  # el proceso murió y el PID es de otro
                return ""
        except (OSError, IndexError):
            return ""
        m = CGROUP.match(linea)
        if not m or int(m.group(1)) != uid or int(m.group(2)) != uid:
            return ""
        return m.group(3)

    def _gestor(self, uid):
        """El PID del systemd de esa persona (MainPID de user@UID.service, lo dice el systemd del sistema), o 0."""
        try:
            unidad, = self._dbus("org.freedesktop.systemd1", "/org/freedesktop/systemd1",
                                 "org.freedesktop.systemd1.Manager", "GetUnit", GLib.Variant("(s)", (f"user@{uid}.service",)),
                                 "(o)")
            pid, = self._dbus("org.freedesktop.systemd1", unidad, "org.freedesktop.DBus.Properties", "Get",
                              GLib.Variant("(ss)", ("org.freedesktop.systemd1.Service", "MainPID")), "(v)")
            return int(pid)
        except (GLib.Error, ValueError, TypeError) as e:
            log.info("systemd: %s", getattr(e, "message", e))
            return 0

    def _de_verdad(self, unidad, uid, pid, pidfd):
        """Para markai-nucleo.service, que el proceso sea el núcleo instalado (es_el_nucleo). Las unidades de prueba
        (MARKAI_BRAZO_UNIDADES, solo en la máquina de pruebas) siguen solo con el cgroup."""
        if unidad != "markai-nucleo.service":
            return True
        gestor = self._gestor(uid)
        si, motivo = es_el_nucleo(pid, uid, gestor) if gestor > 0 else (False, "sin systemd de la persona")
        if si and pidfd >= 0 and self._pid_de(pidfd) != pid:   # murió mientras se miraba y el PID es de otro
            si, motivo = False, "pid reciclado"
        if not si:
            log.warning("se hace pasar por el núcleo (%s): pid %s", motivo, pid)
        return si

    def _polkit(self, uid, pid, pidfd):
        """¿Deja polkit a ESE proceso usar el brazo? Se le pasa el proceso (por pidfd si lo hay) y no el nombre en el
        bus: con «system-bus-name», polkit 126 no ve la sesión de un servicio de usuario (systemd --user) y dice que
        no; con el proceso usa la sesión gráfica de la persona (comprobado en la máquina de pruebas)."""
        if pid <= 0:
            return False
        try:
            fds = None
            if pidfd >= 0:
                fds = Gio.UnixFDList.new()
                datos = {"pidfd": GLib.Variant("h", fds.append(pidfd)), "uid": GLib.Variant("i", uid)}
            else:
                with open(f"/proc/{pid}/stat") as f:
                    inicio = int(f.read().rsplit(")", 1)[1].split()[19])
                datos = {"pid": GLib.Variant("u", pid), "start-time": GLib.Variant("t", inicio),
                         "uid": GLib.Variant("i", uid)}
            resp, _ = self.bus.call_with_unix_fd_list_sync(
                "org.freedesktop.PolicyKit1", "/org/freedesktop/PolicyKit1/Authority",
                "org.freedesktop.PolicyKit1.Authority", "CheckAuthorization",
                GLib.Variant("((sa{sv})sa{ss}us)", (("unix-process", datos), ACCION_POLKIT, {}, 0, "")),
                GLib.VariantType("((bba{ss}))"), 0, 10000, fds, None)
            (si, _, _), = resp.unpack()
            return bool(si)
        except (GLib.Error, OSError, ValueError, IndexError) as e:
            log.warning("polkit: %s", getattr(e, "message", e))
            return False

    def polkit_terminal(self, uid, pid, orden, autoridad=None):
        """M-c: la contraseña de la persona en la ventana del sistema, con la orden a la vista. → "" si sí; si no, el
        porqué: «contrasena_cancelada» (la cerró), «contrasena_tiempo» (pasaron los 5 minutos), «contrasena»."""
        if pid <= 0:
            return "contrasena"
        try:
            with open(f"/proc/{pid}/stat") as f:
                inicio = int(f.read().rsplit(")", 1)[1].split()[19])
            datos = {"pid": GLib.Variant("u", pid), "start-time": GLib.Variant("t", inicio), "uid": GLib.Variant("i", uid)}
            detalles = {"polkit.message": f"Markai quiere ejecutar como administrador:\n{orden[:300]}", "orden": orden[:300]}
            llamar = autoridad or (lambda *a: self.bus.call_sync(*a))
            resp = llamar("org.freedesktop.PolicyKit1", "/org/freedesktop/PolicyKit1/Authority",
                          "org.freedesktop.PolicyKit1.Authority", "CheckAuthorization",
                          GLib.Variant("((sa{sv})sa{ss}us)", (("unix-process", datos), ACCION_TERMINAL, detalles, 1, "")),
                          GLib.VariantType("((bba{ss}))"), 0, 300000, None)
            (si, _, detalles_r), = resp.unpack()
            if si:
                return ""
            return "contrasena_cancelada" if str(detalles_r.get("polkit.dismissed", "")).lower() == "true" \
                else "contrasena"
        except GLib.Error as e:
            log.warning("polkit (terminal): %s", e.message)
            return "contrasena_tiempo" if "imeout" in e.message or e.code == 24 else "contrasena"
        except (OSError, ValueError, IndexError) as e:
            log.warning("polkit (terminal): %s", e)
            return "contrasena"

    def _sesion(self, uid):
        """→ (activa, bloqueada) de la sesión gráfica de esa persona, según logind."""
        try:
            usuario, = self._dbus("org.freedesktop.login1", "/org/freedesktop/login1",
                                  "org.freedesktop.login1.Manager", "GetUser", GLib.Variant("(u)", (uid,)), "(o)")

            def prop(ruta, interfaz, nombre):
                return self._dbus("org.freedesktop.login1", ruta, "org.freedesktop.DBus.Properties", "Get",
                                  GLib.Variant("(ss)", (interfaz, nombre)), "(v)")[0]

            _, sesion = prop(usuario, "org.freedesktop.login1.User", "Display")
            if sesion == "/":
                return False, True
            s = "org.freedesktop.login1.Session"
            activa = prop(sesion, s, "Active") and not prop(sesion, s, "Remote")
            return bool(activa), bool(prop(sesion, s, "LockedHint"))
        except GLib.Error as e:
            log.info("logind: %s", e.message)
            return False, True

    def llamador(self, remitente):
        uid, pid, pidfd = self._proceso(remitente)
        try:
            unidad = self._unidad(uid, pid, pidfd)
            if unidad and not self._de_verdad(unidad, uid, pid, pidfd):
                unidad = ""
            autorizado = bool(unidad) and self._polkit(uid, pid, pidfd)
        finally:
            if pidfd >= 0:
                os.close(pidfd)
        activa, bloqueada = self._sesion(uid)
        quien = Llamador(uid=uid, nombre=remitente, unidad=unidad, es_nucleo=unidad in UNIDADES,
                         autorizado=autorizado, sesion_activa=activa, bloqueada=bloqueada)
        if not (quien.es_nucleo and quien.autorizado):
            log.info("llamada rechazada: %s", quien)
        return quien

    # ---------- llamadas ----------
    def al_llamar(self, conexion, remitente, ruta, interfaz, metodo, parametros, invocacion):
        with self._cerrojo:
            self.en_marcha += 1
        hilo = threading.Thread(target=self._atender, args=(remitente, metodo, parametros.unpack(), invocacion),
                                daemon=True)
        hilo.start()

    def _atender(self, remitente, metodo, valores, invocacion):
        try:
            llamador = self.llamador(remitente)

            def al_paso(texto, fraccion=-1.0):
                self.bus.emit_signal(remitente, RUTA, INTERFAZ, "Paso", GLib.Variant("(sd)", (texto, fraccion)))

            if metodo == "Permiso":
                confirmar = None
                if valores[0] == "terminal.root" and verbos_mod.TERMINAL_ROOT_CON_CONTRASENA:
                    def confirmar(orden):   # la contraseña, antes de la ficha (no le resta tiempo a la ficha)
                        uid, pid, pidfd = self._proceso(remitente)
                        if pidfd >= 0:
                            os.close(pidfd)
                        return self.polkit_terminal(uid, pid, orden)
                ficha, rechazo = self.brazo.permiso(llamador, *valores, confirmar=confirmar)
                if ficha is None:
                    invocacion.return_dbus_error(INTERFAZ + ".Error.Rechazado", json.dumps(rechazo, ensure_ascii=False))
                else:
                    invocacion.return_value(GLib.Variant("(s)", (ficha,)))
            elif metodo == "Hacer":
                verbo, args_json, ficha = valores
                r = self.brazo.hacer(llamador, verbo, args_json, ficha, al_paso)
                invocacion.return_value(GLib.Variant("(s)", (json.dumps(r, ensure_ascii=False),)))
            elif metodo == "ConectarWifi":
                args_json, ficha, clave = valores
                r = self.brazo.hacer(llamador, "red.conectar", args_json, ficha, al_paso, clave=clave)
                del clave
                invocacion.return_value(GLib.Variant("(s)", (json.dumps(r, ensure_ascii=False),)))
            else:
                invocacion.return_dbus_error(INTERFAZ + ".Error.NoExiste", "")
        except Exception:
            log.exception("atender %s", metodo)
            invocacion.return_dbus_error(INTERFAZ + ".Error.Fallo", "")
        finally:
            with self._cerrojo:
                self.en_marcha -= 1
            GLib.idle_add(self._armar_reposo)

    # ---------- cerrarse si nadie lo usa ----------
    def _armar_reposo(self):
        if self._reposo:
            GLib.source_remove(self._reposo)
        self._reposo = GLib.timeout_add_seconds(REPOSO, self._quizas_cerrar)
        return False

    def _quizas_cerrar(self):
        if self.en_marcha or self.brazo.fichas.pendientes() or self.brazo.retos_vivos():
            return True  # vuelve a mirar dentro de REPOSO segundos
        log.info("sin uso: me cierro")
        self.lazo.quit()
        return False


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if os.geteuid() != 0:
        log.error("markai-brazo tiene que correr como root (lo arranca systemd)")
        return 1
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    servicio = Servicio(bus)
    nodo = Gio.DBusNodeInfo.new_for_xml(XML)
    bus.register_object(RUTA, nodo.interfaces[0], servicio.al_llamar, None, None)
    nombre = Gio.bus_own_name_on_connection(bus, NOMBRE, Gio.BusNameOwnerFlags.NONE, None,
                                            lambda *a: servicio.lazo.quit())
    log.info("markai-brazo listo")
    servicio.lazo.run()
    Gio.bus_unown_name(nombre)
    return 0


if __name__ == "__main__":
    sys.exit(main())
