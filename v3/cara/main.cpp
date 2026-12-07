// SPDX-License-Identifier: GPL-3.0-or-later
// markai-cara · la cara de Markai OS v3: la barra de cristal y sus tarjetas.
//
// Un programa pequeño en C++ que solo hace de anfitrión: carga la interfaz (qml/Cara.qml), la pone en la capa
// Overlay de Wayland (layer-shell), pide a KWin el desenfoque detrás del cristal y habla con el núcleo por su
// socket Unix (v3/CONTRATO.md). Todo lo que se ve está en QML.
//
// Por qué C++ y no Python ni el «qml» suelto: QML no sabe abrir sockets Unix; Qt sí (QLocalSocket), y con C++
// no hace falta instalar nada al usarlo (Qt, layer-shell-qt y KWindowSystem ya vienen con Plasma).
//
//   markai-cara              se queda cargado y oculto (servicio de la sesión)
//   markai-cara --mostrar    abre la barra como un aviso (lo usa el núcleo): sin quitarle el teclado a nadie
//   markai-cara --ocultar | --alternar    (--alternar: la tecla Super y el lanzador; abre la barra para escribir)
//   markai-cara --esfera     como --alternar y, si abre, con el micro abierto (la esfera del dock)
//   markai-cara --agente     modo agente (pantalla completa; otra vez, lo cierra)
//   markai-cara --panel      panel lateral (a la derecha, reserva su sitio; otra vez, lo cierra)
//   markai-cara --apps       el inicio (el botón de aplicaciones del dock)
//
// Variables: MARKAI_NUCLEO (ruta del socket; por defecto $XDG_RUNTIME_DIR/markai/nucleo.sock),
//            MARKAI_LIGERO=1 (efectos «básico»: sin shader, sin desenfoque, duraciones ×0,6),
//            MARKAI_CARA_PRUEBA=1 (modo de pruebas automáticas).

#include <QDBusConnection>
#include <QDBusConnectionInterface>
#include <QDBusMessage>
#include <QDBusPendingCallWatcher>
#include <QDBusReply>
#include <QDateTime>
#include <QDir>
#include <QElapsedTimer>
#include <QFileInfo>
#include <QFileSystemWatcher>
#include <QGuiApplication>
#include <QJsonDocument>
#include <QJsonObject>
#include <QKeyEvent>
#include <QLocalSocket>
#include <QPainterPath>
#include <QFile>
#include <QIcon>
#include <QProcess>
#include <QQmlApplicationEngine>
#include <QQuickImageProvider>
#include <QStandardPaths>
#include <QQmlContext>
#include <QQuickWindow>
#include <QRegion>
#include <QTimer>

#include <KWindowEffects>
#include <LayerShellQt/Window>

#include <malloc.h>
#include <pwd.h>
#include <unistd.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <memory>
#include <thread>

// Revisión de seguridad 28/11 (H1): la cara instalada NO lee las variables de prueba (MARKAI_CARA_QML cargaría otra
// interfaz, que vería los códigos de la terminal; MARKAI_NUCLEO, otro núcleo). Solo la compilación de pruebas
// (MARKAI_CARA_PRUEBAS=1 sh construir.sh → markai-cara-prueba) las usa.
#ifdef MARKAI_CARA_DE_PRUEBA
static QString soloPruebas(const char *v) { return qEnvironmentVariable(v); }
static int soloPruebasInt(const char *v) { return qEnvironmentVariableIntValue(v); }
#else
static QString soloPruebas(const char *) { return QString(); }
static int soloPruebasInt(const char *) { return 0; }
#endif

static const char *SERVICIO = "org.markai.Cara";

static qint64 ahoraMs() { return QDateTime::currentMSecsSinceEpoch(); }

// Registro: detalle técnico solo aquí (stderr → diario de la sesión). A la persona nunca le llega.
static void registro(const QString &s)
{
    std::fprintf(stderr, "cara %lld %s\n", (long long)ahoraMs(), qPrintable(s));
    std::fflush(stderr);
}

class Puente : public QObject
{
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.markai.Cara")
    Q_PROPERTY(bool conectado READ conectado NOTIFY conectadoCambia)
    Q_PROPERTY(bool ligero MEMBER m_ligero CONSTANT)
    Q_PROPERTY(bool prueba MEMBER m_prueba CONSTANT)
    Q_PROPERTY(bool agenteAbierto MEMBER m_agenteAbierto NOTIFY agenteCambia)
    Q_PROPERTY(bool appsAbierta MEMBER m_appsAbierta NOTIFY agenteCambia)
    Q_PROPERTY(bool panelAbierto MEMBER m_panelAbierto NOTIFY agenteCambia)
    // KWin desenfoca detrás del panel (efecto «blur» cargado). Si no (efectos ligeros, VM sin gráfica), el panel se
    // pinta más opaco: un translúcido sin desenfoque deja ver el escritorio nítido y no se lee (JC 20/11, vidrio)
    Q_PROPERTY(bool desenfoque MEMBER m_desenfoque NOTIFY desenfoqueCambia)

public:
    explicit Puente(QObject *padre = nullptr)
        : QObject(padre)
    {
        m_ligero = qEnvironmentVariableIntValue("MARKAI_LIGERO") == 1;
        m_prueba = soloPruebasInt("MARKAI_CARA_PRUEBA") == 1;
        m_ruta = soloPruebas("MARKAI_NUCLEO");
        if (m_ruta.isEmpty())
            m_ruta = qEnvironmentVariable("XDG_RUNTIME_DIR") + QStringLiteral("/markai/nucleo.sock");

        connect(&m_sock, &QLocalSocket::connected, this, &Puente::alConectar);
        connect(&m_sock, &QLocalSocket::disconnected, this, &Puente::alPerder);
        connect(&m_sock, &QLocalSocket::errorOccurred, this, [this](QLocalSocket::LocalSocketError e) {
            registro(QStringLiteral("socket: error %1 (%2)").arg(int(e)).arg(m_sock.errorString()));
            alPerder();
        });
        connect(&m_sock, &QLocalSocket::readyRead, this, &Puente::leer);
        // Sin sondeos: si el núcleo no está, se espera a que aparezca su socket (inotify) y solo entonces se reintenta.
        connect(&m_vigia, &QFileSystemWatcher::directoryChanged, this, [this] { vigilar(); conectar(); });
        m_reintento.setSingleShot(true);
        connect(&m_reintento, &QTimer::timeout, this, &Puente::conectar);
    }

    bool conectado() const { return m_sock.state() == QLocalSocket::ConnectedState; }
    void setVentana(QQuickWindow *v) { m_ventana = v; }
    void setAgente(QQuickWindow *v) { m_agente = v; }
    void setApps(QQuickWindow *v) { m_apps = v; }
    void setPanel(QQuickWindow *v) { m_panel = v; }
    void prepararPantallaCompleta(QQuickWindow *w, bool wayland, const QString &ambito)
    {
        if (!wayland || !w)
            return;
        auto *capa = LayerShellQt::Window::get(w);
        capa->setLayer(LayerShellQt::Window::LayerOverlay);
        capa->setAnchors(LayerShellQt::Window::Anchors(LayerShellQt::Window::AnchorTop) | LayerShellQt::Window::AnchorBottom
                         | LayerShellQt::Window::AnchorLeft | LayerShellQt::Window::AnchorRight);
        capa->setExclusiveZone(-1);
        capa->setKeyboardInteractivity(LayerShellQt::Window::KeyboardInteractivityExclusive);
        capa->setScope(ambito);
    }

    // JC 28/11 (visto al grabar): sin la parte QML de layer-shell-qt, la bienvenida y el protector eran una ventana
    // normal y salían en el dock como una app desconocida («W»). Desde aquí también son capa de Plasma (como el modo
    // agente), siempre antes de mostrarse. True si quedó como capa.
    Q_INVOKABLE bool capaPantallaCompleta(QObject *ventana, const QString &ambito)
    {
        auto *w = qobject_cast<QQuickWindow *>(ventana);
        if (!m_wayland || !w || w->isVisible())
            return false;
        prepararPantallaCompleta(w, true, ambito);
        return true;
    }

    // ── la pantalla de aplicaciones (el botón de aplicaciones del dock) ──
    Q_INVOKABLE void apps(bool abrir)
    {
        if (!m_apps)
            return;
        if (abrir) {
            if (pantallaBloqueada())
                return;
            if (m_agenteAbierto)
                agente(false);
            if (m_abierta)
                Q_EMIT pideCerrar();
            m_appsAbierta = true;
            Q_EMIT agenteCambia();
            if (!m_apps->isVisible())
                m_apps->setVisible(true);   // el desenfoque lo pide Inicio.qml (cristal), solo detrás del menú
            QMetaObject::invokeMethod(m_apps, "abrir");
        } else if (m_appsAbierta) {
            m_appsAbierta = false;   // ya: la barra puede abrirse mientras se recoge
            Q_EMIT agenteCambia();
            QMetaObject::invokeMethod(m_apps, "salir");
        }
    }
    Q_INVOKABLE void appsRetirada()
    {
        if (m_appsAbierta) {
            m_appsAbierta = false;
            Q_EMIT agenteCambia();
        }
        if (m_apps && m_apps->isVisible()) {
            m_apps->setVisible(false);
            m_apps->releaseResources();
            QTimer::singleShot(500, this, [] { malloc_trim(0); });
        }
    }

    // ── el modo agente (JC 14/11): toda la pantalla, por encima de todo, con el teclado ──
    void prepararAgente(bool wayland)
    {
        prepararPantallaCompleta(m_agente, wayland, QStringLiteral("markai-agente"));   // tapa también los paneles
    }
    Q_INVOKABLE void agente(bool abrir)
    {
        if (!m_agente)
            return;
        if (abrir) {
            if (pantallaBloqueada()) {
                registro(QStringLiteral("pantalla bloqueada: el modo agente no se abre"));
                return;
            }
            if (m_appsAbierta)
                apps(false);
            if (m_panelAbierto) {   // el panel se aparta (la pantalla completa lo taparía) y vuelve al salir
                m_panelTrasAgente = true;
                panel(false);
            }
            m_agenteAbierto = true;
            Q_EMIT agenteCambia();
            if (m_abierta)
                Q_EMIT pideCerrar();          // la barra se recoge: la conversación sigue aquí
            if (!m_agente->isVisible()) {
                m_agente->setVisible(true);
                // el escritorio desenfocado detrás (en «ligero», solo el velo oscuro: lo mide medir.sh)
                if (m_wayland && !m_ligero)
                    KWindowEffects::enableBlurBehind(m_agente, true, QRegion());
            }
            QMetaObject::invokeMethod(m_agente, "abrir");
            registro(QStringLiteral("modo agente"));
            Q_EMIT AgenteAbierto(true);
        } else if (m_agenteAbierto) {
            QMetaObject::invokeMethod(m_agente, "salir");   // se recoge y luego llama a agenteRetirado()
        }
    }
    Q_INVOKABLE void agenteRetirado()
    {
        m_agenteAbierto = false;
        Q_EMIT agenteCambia();
        if (m_agente && m_agente->isVisible()) {
            m_agente->setVisible(false);
            m_agente->releaseResources();
            QTimer::singleShot(500, this, [] { malloc_trim(0); });
        }
        registro(QStringLiteral("fuera del modo agente"));
        Q_EMIT AgenteAbierto(false);
        if (m_panelTrasAgente) {
            m_panelTrasAgente = false;
            QTimer::singleShot(0, this, [this] { panel(true); });
        }
    }

    // ── el panel lateral (maqueta 14/11): a la derecha, de arriba abajo, reservando su sitio ──
    void prepararPanel(bool wayland)
    {
        if (!wayland || !m_panel)
            return;
        auto *capa = LayerShellQt::Window::get(m_panel);
        capa->setLayer(LayerShellQt::Window::LayerTop);
        capa->setAnchors(LayerShellQt::Window::Anchors(LayerShellQt::Window::AnchorTop) | LayerShellQt::Window::AnchorBottom
                         | LayerShellQt::Window::AnchorRight);
        capa->setKeyboardInteractivity(LayerShellQt::Window::KeyboardInteractivityOnDemand);
        capa->setScope(QStringLiteral("markai-panel"));
        // La zona exclusiva, con la capa ya configurada y la ventana ya conocida (en el dock se pedía antes de existir
        // la ventana y no se aplicaba: Asus 14/11). Ancho = lo que se aparta todo lo maximizado.
        capa->setExclusiveZone(m_panel->width());
        connect(m_panel, &QWindow::widthChanged, this, [this](int w) {
            LayerShellQt::Window::get(m_panel)->setExclusiveZone(w);
        });
    }
    Q_INVOKABLE void panel(bool abrir)
    {
        if (!m_panel)
            return;
        if (abrir) {
            if (pantallaBloqueada()) {
                registro(QStringLiteral("pantalla bloqueada: el panel no se abre"));
                return;
            }
            if (m_agenteAbierto) {
                m_panelTrasAgente = false;   // se pidió el panel: ya se abre aquí
                agente(false);
            }
            m_panelAbierto = true;
            Q_EMIT agenteCambia();
            if (m_abierta)
                Q_EMIT pideCerrar();         // la barra se recoge: la conversación sigue en el panel
            const bool d = m_wayland && !m_ligero && KWindowEffects::isEffectAvailable(KWindowEffects::BlurBehind);
            if (d != m_desenfoque) {
                m_desenfoque = d;
                Q_EMIT desenfoqueCambia();
            }
            if (!m_panel->isVisible()) {
                m_panel->setVisible(true);
                // desenfoque fijo detrás de todo el panel (no se anima); en «ligero», el fondo es casi opaco
                if (m_wayland && !m_ligero)
                    KWindowEffects::enableBlurBehind(m_panel, true, QRegion());
            }
            QMetaObject::invokeMethod(m_panel, "abrir");
            registro(QStringLiteral("panel"));
            Q_EMIT PanelAbierto(true);
        } else if (m_panelAbierto) {
            m_panelAbierto = false;
            Q_EMIT agenteCambia();
            QMetaObject::invokeMethod(m_panel, "salir");   // se recoge y luego llama a panelRetirado()
            registro(QStringLiteral("fuera del panel"));
            Q_EMIT PanelAbierto(false);
        }
    }
    Q_INVOKABLE void panelRetirado()
    {
        if (m_panelAbierto)   // se volvió a pedir mientras se recogía
            return;
        if (m_panel && m_panel->isVisible()) {
            m_panel->setVisible(false);   // sin superficie: la zona exclusiva se va con ella
            m_panel->releaseResources();
            QTimer::singleShot(500, this, [] { malloc_trim(0); });
        }
    }

    // Desenfoque detrás de unas zonas de otra ventana (el inicio: solo detrás del menú). Cada zona: {x, y, w, h, r}.
    Q_INVOKABLE void cristal(QObject *ventana, const QVariantList &zonas)
    {
        auto *w = qobject_cast<QWindow *>(ventana);
        if (!w || m_ligero || !m_wayland)
            return;
        const QRegion c = redondeadas(zonas);
        KWindowEffects::enableBlurBehind(w, !c.isEmpty(), c);
    }

    // JC 30/11: el inicio tapa toda la pantalla (capa de encima): mientras se arrastra un programa desde él, deja pasar
    // el ratón (un punto de entrada) para que lo reciban el dock o el escritorio de debajo; al terminar, vuelve entero.
    Q_INVOKABLE void dejaPasar(QObject *ventana, bool pasa)
    {
        if (auto *w = qobject_cast<QWindow *>(ventana))
            w->setMask(pasa ? QRegion(0, 0, 1, 1) : QRegion());
    }

    // ── hacia el núcleo ──
    Q_INVOKABLE void enviar(const QVariantMap &m)
    {
        if (!conectado()) {
            registro(QStringLiteral("sin núcleo; no se envía %1").arg(m.value("tipo").toString()));
            return;
        }
        QByteArray l = QJsonDocument(QJsonObject::fromVariantMap(m)).toJson(QJsonDocument::Compact);
        l.append('\n');
        m_sock.write(l);
        m_sock.flush();
        l.fill('\0'); // puede llevar la contraseña del wifi: no se deja la copia propia en memoria
    }

    // ── la ventana ──
    // Zonas que reciben clics (lo demás deja pasar el ratón a las ventanas de debajo) y zonas con desenfoque.
    // Cada zona: {x, y, w, h, r}.
    Q_INVOKABLE void zonas(const QVariantList &entrada, const QVariantList &cristal)
    {
        if (!m_ventana)
            return;
        QRegion e;
        for (const QVariant &z : entrada)
            e += rect(z.toMap()).toRect();
        if (e.isEmpty())
            e = QRegion(0, 0, 1, 1); // máscara vacía = toda la ventana en Qt; un píxel = nada
        m_ventana->setMask(e);
        // ¿se queda con los clics de casi toda la pantalla? (la barra abierta por la persona; abierta por un aviso,
        // solo la barra y la hoja). Lo mira el vigilante del latido.
        const QRect b = e.boundingRect();
        m_pantalla = qint64(b.width()) * b.height() * 2 >= qint64(m_ventana->width()) * m_ventana->height();
        vigilarSiAgarra();
        if (m_ligero || !m_wayland)
            return;
        const QRegion c = redondeadas(cristal);
        if (c != m_cristal) {
            m_cristal = c;
            KWindowEffects::enableBlurBehind(m_ventana, !c.isEmpty(), c);
        }
    }

    // Teclado: «exclusivo» mientras la barra está abierta (JC 24/11: abierta por voz o por la esfera, «a demanda» no le
    // daba el teclado y Esc no la cerraba); al cerrarse, «a demanda» otra vez. Lo pide Cara.qml (abrir y cerrar).
    Q_INVOKABLE void teclado(bool exclusivo)
    {
        m_exclusivo = exclusivo;
        vigilarSiAgarra();
        if (!m_ventana || !m_wayland)
            return;
        LayerShellQt::Window::get(m_ventana)->setKeyboardInteractivity(
            exclusivo ? LayerShellQt::Window::KeyboardInteractivityExclusive : LayerShellQt::Window::KeyboardInteractivityOnDemand);
    }

    // La interfaz terminó de recogerse: se quita la superficie (0 fotogramas, 0 % de CPU).
    Q_INVOKABLE void retirar()
    {
        if (m_ventana && m_ventana->isVisible()) {
            // red de seguridad (JC 24/11): abierta, la barra recibe los clics de toda la pantalla y tiene el teclado;
            // al retirarse, nada de eso se queda, aunque la interfaz no lo hubiera devuelto
            m_ventana->setMask(QRegion(0, 0, 1, 1));
            m_pantalla = false;
            teclado(false);
            m_ventana->setVisible(false);
            m_cristal = QRegion();
            // Oculta no necesita cachés de dibujo; y lo liberado se devuelve al sistema (si no, el montón solo crece).
            if (soloPruebasInt("MARKAI_CARA_SIN_LIMPIEZA") != 1) {
                m_ventana->releaseResources();
                QTimer::singleShot(500, this, [] { malloc_trim(0); });
            }
            registro(QStringLiteral("oculta"));
        }
    }

    Q_INVOKABLE void log(const QString &s) { registro(s); }

    // ── red de seguridad (revisión 25/11): abierta por la persona, la barra tiene los clics de toda la pantalla y el
    // teclado. Si la interfaz se cuelga así, el escritorio se queda sin ratón ni teclado. Cara.qml late cada segundo
    // mientras está abierta (y dice si lo está). Dos vigilantes:
    //   · aquí mismo (hilo de la interfaz): si deja de latir unos segundos, o late «cerrada» y aún se queda con la
    //     pantalla, se devuelven la máscara vacía y el teclado;
    //   · un hilo aparte, por si el hilo de la interfaz se queda bloqueado del todo (ahí no corre nada de Qt): pasado
    //     un rato sin latido, el programa sale con error; al salir, KWin quita su superficie (ratón y teclado vuelven)
    //     y systemd lo arranca de nuevo (Restart=on-failure).
    Q_INVOKABLE void latido(bool abierta)
    {
        m_latido.store(ahoraMs());
        m_qmlAbierta = abierta;
    }
    void empezarVigilante()
    {
        const int ms = soloPruebasInt("MARKAI_CARA_VIGIA_MS");   // solo pruebas: más corto
        m_limite = ms > 0 ? ms : 4000;
        m_limiteHilo = ms > 0 ? ms * 3 : 12000;
        m_vigiaLatido.setInterval(qMin(1000, m_limite / 2));
        connect(&m_vigiaLatido, &QTimer::timeout, this, &Puente::vigilarLatido);
        std::thread([this] {
            for (;;) {
                std::this_thread::sleep_for(std::chrono::milliseconds(250));
                const qint64 l = m_latido.load();
                if (m_agarra.load() && l > 0 && ahoraMs() - l > m_limiteHilo) {
                    registro(QStringLiteral("la interfaz no responde con la pantalla tomada: salgo para devolver el ratón y el teclado"));
                    _exit(70);
                }
            }
        }).detach();
    }

    // Solo pruebas: una tecla de verdad a la barra (Esc), como si se pulsara con ella delante.
    Q_INVOKABLE void pruebaTecla(int tecla)
    {
        if (!m_prueba || !m_ventana || !tecla)
            return;
        QKeyEvent pulsa(QEvent::KeyPress, tecla, Qt::NoModifier);
        QKeyEvent suelta(QEvent::KeyRelease, tecla, Qt::NoModifier);
        QCoreApplication::sendEvent(m_ventana, &pulsa);
        QCoreApplication::sendEvent(m_ventana, &suelta);
    }

    void prepararCapa(bool wayland)
    {
        m_wayland = wayland;
        if (!wayland || !m_ventana)
            return;
        auto *capa = LayerShellQt::Window::get(m_ventana);
        capa->setLayer(LayerShellQt::Window::LayerOverlay);
        capa->setAnchors(LayerShellQt::Window::AnchorBottom);
        capa->setExclusiveZone(-1); // no empuja a nadie ni se aparta de nadie: se coloca con su margen
        const int margen = soloPruebasInt("MARKAI_CARA_MARGEN");
        // Donde está el dock: al abrirse, el dock se aparta y la barra ocupa su sitio (JC, 07/11, «el dock se vuelve
        // la barra»). La barra deja 34 px abajo para el aura.
        capa->setMargins(QMargins(0, 0, 0, margen > 0 ? margen : 0));
        capa->setKeyboardInteractivity(LayerShellQt::Window::KeyboardInteractivityOnDemand);
        capa->setScope(QStringLiteral("markai-cara"));
    }

    // Un guion de KWin que avisa (OtraVentana) cada vez que se activa una ventana. Se carga una vez por sesión; si la
    // cara se reinicia, se quita el de antes y se vuelve a cargar. Sin KWin (pruebas, X11), no hace nada.
    void vigilarFoco()
    {
        if (!m_wayland || m_prueba)
            return;
        const QString nombre = QStringLiteral("markai-cara-foco");
        const QString ruta = qEnvironmentVariable("XDG_RUNTIME_DIR") + QStringLiteral("/markai-cara-foco.js");
        QFile f(ruta);
        if (!f.open(QIODevice::WriteOnly | QIODevice::Truncate)) {
            registro(QStringLiteral("no se pudo escribir el guion del foco"));
            return;
        }
        f.write(guionFoco().toUtf8());
        f.close();
        auto kwin = [](const QString &objeto, const QString &interfaz, const QString &metodo, const QVariantList &args) {
            QDBusMessage m = QDBusMessage::createMethodCall(QStringLiteral("org.kde.KWin"), objeto, interfaz, metodo);
            m.setArguments(args);
            return QDBusConnection::sessionBus().call(m, QDBus::Block, 2000);
        };
        const QString scripting = QStringLiteral("org.kde.kwin.Scripting");
        kwin(QStringLiteral("/Scripting"), scripting, QStringLiteral("unloadScript"), {nombre});
        const QDBusMessage r = kwin(QStringLiteral("/Scripting"), scripting, QStringLiteral("loadScript"), {ruta, nombre});
        const int id = r.arguments().isEmpty() ? -1 : r.arguments().first().toInt();
        if (r.type() != QDBusMessage::ReplyMessage || id < 0) {
            registro(QStringLiteral("KWin no cargó el guion del foco"));
            return;
        }
        // KWin 6: /Scripting/ScriptN; antes, /N
        for (const QString &objeto : {QStringLiteral("/Scripting/Script%1").arg(id), QStringLiteral("/%1").arg(id)}) {
            if (kwin(objeto, QStringLiteral("org.kde.kwin.Script"), QStringLiteral("run"), {}).type() == QDBusMessage::ReplyMessage) {
                registro(QStringLiteral("vigilo el foco (guion de KWin %1)").arg(id));
                return;
            }
        }
        registro(QStringLiteral("KWin no ejecutó el guion del foco"));
    }
    // Solo dice qué programa (pid) y qué clase; nunca títulos (pueden ser privados). Todo en texto: callDBus manda los
    // números de JS como «double» y el método espera texto.
    static QString guionFoco()
    {
        return QStringLiteral(
            "workspace.windowActivated.connect(function (w) {\n"
            "    if (!w) return;\n"
            "    callDBus(\"org.markai.Cara\", \"/Cara\", \"org.markai.Cara\", \"OtraVentana\",\n"
            "             String(w.pid), String(w.resourceClass || \"\"));\n"
            "});\n");
    }

    // Primer dibujo en frío al arrancar (sin enseñar nada), para que abrir luego sea inmediato.
    void calentar()
    {
        if (!m_ventana)
            return;
        m_calentando = true;
        m_ventana->setMask(QRegion(0, 0, 1, 1));
        QElapsedTimer t;
        t.start();
        auto c = std::make_shared<QMetaObject::Connection>();
        *c = connect(m_ventana, &QQuickWindow::frameSwapped, this, [this, t, c] {
            disconnect(*c);
            registro(QStringLiteral("calentada en %1 ms").arg(t.elapsed()));
            m_calentando = false;
            QTimer::singleShot(0, this, [this] { if (!m_abierta) retirar(); });
        });
        m_ventana->setVisible(true);
    }

public Q_SLOTS:
    // D-Bus: org.markai.Cara /Cara
    // El núcleo (un aviso, la alarma, el resumen de la mañana, «Markai» por voz): la barra sale sin quitarle el teclado
    // a nadie ni tomar la pantalla (revisión 25/11); lo de la persona va por Alternar o Esfera.
    Q_SCRIPTABLE void Mostrar() { mostrar(QStringLiteral("aviso")); }
    Q_SCRIPTABLE void Ocultar()
    {
        if (m_agenteAbierto)
            agente(false);
        Q_EMIT pideCerrar();
    }
    // El botón de arriba a la izquierda: abre el modo agente, o lo cierra si ya está abierto
    Q_SCRIPTABLE void Agente() { agente(!m_agenteAbierto); }
    // KWin avisa de que la persona activó otra ventana (guion de vigilarFoco). JC 24/11: con la barra abierta, un clic
    // fuera (el navegador, el escritorio) no la cerraba si la barra no tenía el teclado. Esto no depende del teclado.
    Q_SCRIPTABLE void OtraVentana(const QString &pid, const QString &clase)
    {
        if (pid.toLongLong() == QCoreApplication::applicationPid() || !m_ventana)
            return;   // la propia barra, el panel o el modo agente
        QMetaObject::invokeMethod(m_ventana, "otraVentana", Q_ARG(QVariant, clase.left(80)));
    }
    // El panel lateral: lo abre, o lo cierra si ya está abierto
    Q_SCRIPTABLE void Panel() { panel(!m_panelAbierto); }
    // El botón de aplicaciones del dock (false: no hay pantalla de aplicaciones; el dock usa KRunner)
    Q_SCRIPTABLE bool Apps()
    {
        if (!m_apps)
            return false;
        apps(!m_appsAbierta);
        return true;
    }
    Q_SCRIPTABLE void Alternar()
    {
        if (m_appsAbierta)
            apps(false);   // Meta con las aplicaciones abiertas: se cierran y sale la barra
        if (m_agenteAbierto)
            agente(false);
        else if (m_panelAbierto && m_panel) {   // con el panel: la primera vez, el foco al panel; la segunda, se cierra
            if (m_panel->isActive())
                panel(false);
            else
                QMetaObject::invokeMethod(m_panel, "enfocar");
        } else if (m_abierta)
            Q_EMIT pideCerrar();   // abierta por un aviso, la interfaz no la cierra: pasa a ser de la persona
        else
            mostrar(QStringLiteral("persona"));
    }

    // La esfera del dock (JC 20/11): como Alternar, pero si con ello se abre la barra (o se enfoca el panel), el micro
    // se abre de una (la cara decide si hay oído y si toca; sin hablar en ~4,5 s se apaga solo). El teclado no.
    Q_SCRIPTABLE void Esfera()
    {
        const bool abre = !m_agenteAbierto && (m_panelAbierto ? !(m_panel && m_panel->isActive()) : !m_abierta);
        Alternar();
        if (abre && !pantallaBloqueada() && (m_panelAbierto || m_abierta))
            Q_EMIT pideEscuchar();
    }

    // También la llama la interfaz cuando el núcleo cambia de estado.
    void mostrar(const QString &motivo = QString())
    {
        if (pantallaBloqueada()) {
            registro(QStringLiteral("pantalla bloqueada: no se abre"));
            return;
        }
        if (m_agenteAbierto || m_appsAbierta)   // en pantalla completa la barra no sale encima (no tendría teclado)
            return;
        if (m_panelAbierto) {   // con el panel abierto, la barra no sale encima: los pedidos van al panel
            // solo lo que pide la persona le da el teclado al panel (un aviso no se lo quita a la app en la que escribe)
            if (deLaPersona(motivo))
                QMetaObject::invokeMethod(m_panel, "enfocar");
            return;
        }
        m_abierta = true;
        if (!m_ventana)
            return;
        if (!m_ventana->isVisible() || m_calentando) {
            // Se mide hasta el primer fotograma entregado a KWin cuya sincronización empezó después de pedirla.
            QElapsedTimer t;
            t.start();
            const qint64 t0 = ahoraMs();
            auto sinc = std::make_shared<std::atomic_bool>(false);
            auto c1 = std::make_shared<QMetaObject::Connection>();
            auto c2 = std::make_shared<QMetaObject::Connection>();
            *c1 = connect(m_ventana, &QQuickWindow::beforeSynchronizing, this, [sinc, c1] {
                sinc->store(true);
                QObject::disconnect(*c1);
            }, Qt::DirectConnection);
            *c2 = connect(m_ventana, &QQuickWindow::frameSwapped, this, [t, t0, sinc, c2, motivo] {
                if (!sinc->load())
                    return;
                QObject::disconnect(*c2);
                registro(QStringLiteral("visible en %1 ms (pedida %2, %3)").arg(t.elapsed()).arg(t0).arg(motivo));
            }, Qt::DirectConnection);
            m_ventana->setVisible(true);
        } else if (!m_ventana->isActive() && m_wayland && deLaPersona(motivo)) {
            // JC 24/11: se volvió a abrir mientras se recogía (sin volver a salir en pantalla, KWin no le da el
            // teclado): sin teclado, el siguiente clic fuera no se notaba y la barra se quedaba abierta. Solo si la
            // abre la persona: un aviso nunca le quita el teclado a nadie (revisión 25/11)
            m_ventana->requestActivate();
        }
        Q_EMIT pideAbrir(motivo);
        Q_EMIT Abierta(true);
    }
    void cerrada() { m_abierta = false; }
    // Quién la abre: la persona (Super, la esfera del dock, «Markai» por voz, el inicio) o el sistema (un aviso, un
    // cambio de estado). Lo decide del todo Cara.qml; aquí solo para el panel y para pedir el teclado.
    static bool deLaPersona(const QString &motivo)
    {
        return motivo == QLatin1String("persona") || motivo == QLatin1String("oido") || motivo == QLatin1String("inicio");
    }
    // La interfaz empieza a recogerse: el dock vuelve a su sitio a la vez (el dock «se convierte» en la barra).
    Q_INVOKABLE void cerrando() { Q_EMIT Abierta(false); }

Q_SIGNALS:
    // D-Bus (org.markai.Cara): la barra se abre o empieza a cerrarse. La oye el dock (v3/dock).
    Q_SCRIPTABLE void Abierta(bool abierta);
    Q_SCRIPTABLE void AgenteAbierto(bool abierto);
    Q_SCRIPTABLE void PanelAbierto(bool abierto);
    void agenteCambia();
    void mensaje(const QVariantMap &m);
    void conectadoCambia();
    void pideAbrir(const QString &motivo);   // «persona», «oido», «inicio», «aviso», «estado», «tarjeta», «voz»
    void pideEscuchar();
    void desenfoqueCambia();
    void pideCerrar();

private Q_SLOTS:
    void alConectar()
    {
        m_intentos = 0;
        registro(QStringLiteral("conectada al núcleo"));
        enviar({{"tipo", "hola"}, {"soy", "cara"}});
        Q_EMIT conectadoCambia();
    }
    void alPerder()
    {
        if (m_sock.state() != QLocalSocket::UnconnectedState)
            m_sock.abort();
        m_buf.clear();
        Q_EMIT conectadoCambia();
        // Unos pocos reintentos cortos (arranque del núcleo); después, solo cuando cambie su carpeta.
        if (m_intentos < 6)
            m_reintento.start(250 << qMin(m_intentos++, 4));
        vigilar();
    }
    void leer()
    {
        m_buf += m_sock.readAll();
        if (m_buf.size() > (1 << 20)) { // una línea de más de 1 MB no es del núcleo
            registro(QStringLiteral("línea demasiado larga; se descarta"));
            m_buf.clear();
            return;
        }
        int i;
        while ((i = m_buf.indexOf('\n')) >= 0) {
            const QByteArray l = m_buf.left(i);
            m_buf.remove(0, i + 1);
            if (l.trimmed().isEmpty())
                continue;
            QJsonParseError err;
            const QJsonDocument d = QJsonDocument::fromJson(l, &err);
            if (!d.isObject()) {
                registro(QStringLiteral("JSON no válido: %1").arg(err.errorString()));
                continue;
            }
            Q_EMIT mensaje(d.object().toVariantMap());
        }
    }

public:
    void conectar()
    {
        if (m_sock.state() != QLocalSocket::UnconnectedState)
            return;
        if (!QFileInfo::exists(m_ruta)) {
            vigilar();
            return;
        }
        m_sock.connectToServer(m_ruta);
    }

private:
    void vigilar()
    {
        // Vigila la carpeta del socket (o la de arriba si aún no existe).
        const QString dir = QFileInfo(m_ruta).absolutePath();
        const QString objetivo = QFileInfo::exists(dir) ? dir : QFileInfo(dir).absolutePath();
        if (!m_vigia.directories().contains(objetivo)) {
            if (!m_vigia.directories().isEmpty())
                m_vigia.removePaths(m_vigia.directories());
            m_vigia.addPath(objetivo);
        }
    }
    void vigilarSiAgarra()
    {
        const bool agarra = m_exclusivo || m_pantalla;
        m_agarra.store(agarra);
        if (agarra && m_limite > 0 && !m_vigiaLatido.isActive())
            m_vigiaLatido.start();
        else if (!agarra)
            m_vigiaLatido.stop();
    }
    void vigilarLatido()
    {
        const qint64 l = m_latido.load();
        if (!m_agarra.load() || l <= 0)   // sin latido nunca (otra interfaz): no se toca nada
            return;
        const bool callada = ahoraMs() - l > m_limite;
        if (!callada && m_qmlAbierta)
            return;
        registro(callada ? QStringLiteral("la interfaz no late con la pantalla tomada: devuelvo el ratón y el teclado")
                         : QStringLiteral("la barra está cerrada y aún tenía la pantalla: la devuelvo"));
        if (m_ventana)
            m_ventana->setMask(QRegion(0, 0, 1, 1));
        m_pantalla = false;
        teclado(false);
    }
    bool pantallaBloqueada()
    {
        if (m_prueba)
            return false;
        QDBusMessage m = QDBusMessage::createMethodCall(QStringLiteral("org.freedesktop.ScreenSaver"), QStringLiteral("/ScreenSaver"),
                                                        QStringLiteral("org.freedesktop.ScreenSaver"), QStringLiteral("GetActive"));
        QDBusReply<bool> r = QDBusConnection::sessionBus().call(m, QDBus::Block, 300);
        return r.isValid() && r.value();
    }
    static QRectF rect(const QVariantMap &m)
    {
        return QRectF(m.value("x").toReal(), m.value("y").toReal(), m.value("w").toReal(), m.value("h").toReal());
    }
    static QRegion redondeadas(const QVariantList &zonas)
    {
        QRegion c;
        for (const QVariant &z : zonas) {
            const QVariantMap m = z.toMap();
            QPainterPath p;
            p.addRoundedRect(rect(m), m.value("r").toReal(), m.value("r").toReal());
            c += QRegion(p.toFillPolygon().toPolygon());
        }
        return c;
    }

    QLocalSocket m_sock;
    QFileSystemWatcher m_vigia;
    QTimer m_reintento;
    QByteArray m_buf;
    QString m_ruta;
    QQuickWindow *m_ventana = nullptr;
    QQuickWindow *m_agente = nullptr;
    QQuickWindow *m_apps = nullptr;
    QQuickWindow *m_panel = nullptr;
    bool m_agenteAbierto = false, m_appsAbierta = false, m_panelAbierto = false, m_panelTrasAgente = false;
    QRegion m_cristal;
    int m_intentos = 0;
    bool m_ligero = false, m_prueba = false, m_wayland = false, m_abierta = false, m_calentando = false;
    bool m_desenfoque = false;
    // el latido de la interfaz (ver latido)
    QTimer m_vigiaLatido;
    std::atomic<qint64> m_latido{0};
    std::atomic_bool m_agarra{false};
    bool m_qmlAbierta = false, m_exclusivo = false, m_pantalla = false;
    int m_limite = 0;
    qint64 m_limiteHilo = 12000;
};

// ── Aplicaciones (JC 14/11): el inicio de Markai (Inicio.qml; maqueta 14/11: menú compacto sobre el dock). Lee los
// lanzadores (.desktop) que se ven en el menú, con su nombre en español, y los abre como los abre Plasma. También
// bloquea, reinicia y apaga (por el diálogo de Plasma).
class Programas : public QObject
{
    Q_OBJECT
public:
    using QObject::QObject;

    // El nombre de la persona para el pie del inicio (el nombre completo de su cuenta; si no hay, el de usuario)
    Q_INVOKABLE QString persona() const
    {
        if (const passwd *pw = getpwuid(getuid())) {
            const QString completo = QString::fromLocal8Bit(pw->pw_gecos).section(',', 0, 0).trimmed();
            return completo.isEmpty() ? QString::fromLocal8Bit(pw->pw_name) : completo;
        }
        return qEnvironmentVariable("USER");
    }

    // ¿Está el diálogo de Plasma para apagar y reiniciar? (pregunta, cuenta atrás y deja guardar lo abierto)
    Q_INVOKABLE bool hayDialogo() const
    {
        QDBusConnectionInterface *bus = QDBusConnection::sessionBus().interface();
        if (!bus)
            return false;
        const QString nombre = QStringLiteral("org.kde.LogoutPrompt");
        if (bus->isServiceRegistered(nombre).value())
            return true;
        const QDBusReply<QStringList> activables = bus->activatableServiceNames();
        return activables.isValid() && activables.value().contains(nombre);
    }

    // Bloquear, reiniciar o apagar desde el inicio. Reiniciar y apagar pasan por el diálogo de Plasma; solo si no
    // existe, el inicio pregunta él mismo y luego pide «reiniciar-ya» o «apagar-ya» (systemctl).
    Q_INVOKABLE void sistema(const QString &accion)
    {
        if (soloPruebasInt("MARKAI_CARA_PRUEBA") == 1) {   // en las pruebas no se apaga nada
            registro(QStringLiteral("sistema (prueba) %1").arg(accion));
            return;
        }
        registro(QStringLiteral("sistema %1").arg(accion));
        if (accion == QLatin1String("bloquear")) {
            // loginctl; desde un servicio de usuario puede no saber cuál es la sesión: entonces, el salvapantallas
            auto *p = new QProcess(this);
            connect(p, &QProcess::finished, this, [p](int codigo, QProcess::ExitStatus estado) {
                if (estado != QProcess::NormalExit || codigo != 0)
                    bloquearPorDBus();
                p->deleteLater();
            });
            connect(p, &QProcess::errorOccurred, this, [p](QProcess::ProcessError e) {
                if (e == QProcess::FailedToStart) {
                    bloquearPorDBus();
                    p->deleteLater();
                }
            });
            p->start(QStringLiteral("loginctl"), {QStringLiteral("lock-session")});
        } else if (accion == QLatin1String("suspender")) {
            // logind (lo que hace Plasma): al volver, la pantalla de bloqueo de KDE
            QProcess::startDetached(QStringLiteral("systemctl"), {QStringLiteral("suspend")});
        } else if (accion == QLatin1String("cambiar")) {
            // el «Cambiar de usuario» de Plasma (ksmserver); si no contesta, la pantalla de bloqueo, que también lo tiene
            QDBusMessage m = QDBusMessage::createMethodCall(QStringLiteral("org.kde.ksmserver"), QStringLiteral("/KSMServer"),
                                                            QStringLiteral("org.kde.KSMServerInterface"),
                                                            QStringLiteral("openSwitchUserDialog"));
            auto *espera = new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(m, 5000), this);
            connect(espera, &QDBusPendingCallWatcher::finished, this, [espera] {
                if (espera->isError()) {
                    registro(QStringLiteral("cambiar de usuario: %1").arg(espera->error().name()));
                    bloquearPorDBus();
                }
                espera->deleteLater();
            });
        } else if (accion == QLatin1String("salir-ya")) {   // sin el diálogo de Plasma (el inicio ya preguntó)
            QDBusMessage m = QDBusMessage::createMethodCall(QStringLiteral("org.kde.Shutdown"), QStringLiteral("/Shutdown"),
                                                            QStringLiteral("org.kde.Shutdown"), QStringLiteral("logout"));
            QDBusConnection::sessionBus().asyncCall(m, 5000);
        } else if (accion == QLatin1String("reiniciar") || accion == QLatin1String("apagar") || accion == QLatin1String("salir")) {
            QDBusMessage m = QDBusMessage::createMethodCall(QStringLiteral("org.kde.LogoutPrompt"), QStringLiteral("/LogoutPrompt"),
                                                            QStringLiteral("org.kde.LogoutPrompt"),
                                                            accion == QLatin1String("reiniciar") ? QStringLiteral("promptReboot")
                                                            : accion == QLatin1String("salir")   ? QStringLiteral("promptLogout")
                                                                                                 : QStringLiteral("promptShutDown"));
            auto *espera = new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(m, 5000), this);
            connect(espera, &QDBusPendingCallWatcher::finished, this, [espera] {
                if (espera->isError())
                    registro(QStringLiteral("diálogo de apagar: %1").arg(espera->error().name()));
                espera->deleteLater();
            });
        } else if (accion == QLatin1String("reiniciar-ya")) {
            QProcess::startDetached(QStringLiteral("systemctl"), {QStringLiteral("reboot")});
        } else if (accion == QLatin1String("apagar-ya")) {
            QProcess::startDetached(QStringLiteral("systemctl"), {QStringLiteral("poweroff")});
        }
    }

    // Cuántas cuentas de personas hay en el equipo (uid ≥ 1000 con un intérprete de entrada): «Cambiar de usuario»
    // solo sale con más de una. Inicio.qml también lo usa para saber que este programa sabe suspender y lo demás.
    Q_INVOKABLE int cuentas() const
    {
        int n = 0;
        setpwent();
        while (const passwd *pw = getpwent()) {
            const QString shell = QString::fromLocal8Bit(pw->pw_shell);
            if (pw->pw_uid >= 1000 && pw->pw_uid < 60000 && !shell.endsWith(QLatin1String("nologin"))
                && !shell.endsWith(QLatin1String("/false")))
                n++;
        }
        endpwent();
        return n;
    }

    Q_INVOKABLE QVariantList lista() const
    {
        QStringList carpetas = QStandardPaths::standardLocations(QStandardPaths::ApplicationsLocation);
        QHash<QString, QVariantMap> vistos;   // el de la persona (~/.local) tapa al del sistema: va primero
        for (const QString &c : carpetas) {
            const QFileInfoList archivos = QDir(c).entryInfoList({QStringLiteral("*.desktop")}, QDir::Files | QDir::Readable);
            for (const QFileInfo &f : archivos) {
                if (vistos.contains(f.fileName()))
                    continue;
                QVariantMap app = leer(f.absoluteFilePath());
                vistos.insert(f.fileName(), app);   // también los ocultos: así no sale el del sistema que tapan
            }
        }
        QVariantList r;
        for (const QVariantMap &app : std::as_const(vistos))
            if (!app.isEmpty())
                r << app;
        std::sort(r.begin(), r.end(), [](const QVariant &a, const QVariant &b) {
            return QString::localeAwareCompare(a.toMap().value("nombre").toString(), b.toMap().value("nombre").toString()) < 0;
        });
        return r;
    }

    Q_INVOKABLE void abrir(const QString &ruta) const
    {
        if (!ruta.endsWith(QLatin1String(".desktop")) || !QFileInfo::exists(ruta))
            return;
        // como lo abre Plasma (con su aviso de arranque); si no está, gio
        if (!QProcess::startDetached(QStringLiteral("kioclient"), {QStringLiteral("exec"), ruta}))
            QProcess::startDetached(QStringLiteral("gio"), {QStringLiteral("launch"), ruta});
        registro(QStringLiteral("abre %1").arg(QFileInfo(ruta).fileName()));
    }

private:
    static void bloquearPorDBus()
    {
        QDBusMessage m = QDBusMessage::createMethodCall(QStringLiteral("org.freedesktop.ScreenSaver"), QStringLiteral("/ScreenSaver"),
                                                        QStringLiteral("org.freedesktop.ScreenSaver"), QStringLiteral("Lock"));
        QDBusConnection::sessionBus().asyncCall(m);
    }

    static QVariantMap leer(const QString &ruta)
    {
        QFile f(ruta);
        if (!f.open(QIODevice::ReadOnly | QIODevice::Text))
            return {};
        QHash<QString, QString> c;
        bool dentro = false;
        while (!f.atEnd()) {
            const QString l = QString::fromUtf8(f.readLine()).trimmed();
            if (l.startsWith('[')) {
                if (dentro)
                    break;
                dentro = l == QLatin1String("[Desktop Entry]");
                continue;
            }
            const int i = l.indexOf('=');
            if (dentro && i > 0 && !c.contains(l.left(i).trimmed()))
                c.insert(l.left(i).trimmed(), l.mid(i + 1).trimmed());
        }
        // los de terminal (vim…) no: para una persona sin experiencia son una trampa
        if (c.value("Type") != QLatin1String("Application") || c.value("NoDisplay") == QLatin1String("true")
            || c.value("Hidden") == QLatin1String("true") || c.value("Terminal") == QLatin1String("true")
            || c.value("Name").isEmpty())
            return {};
        // solo lo que se enseña en Plasma (OnlyShowIn / NotShowIn)
        const QString solo = c.value("OnlyShowIn"), no = c.value("NotShowIn");
        if ((!solo.isEmpty() && !solo.split(';').contains(QLatin1String("KDE"))) || no.split(';').contains(QLatin1String("KDE")))
            return {};
        auto local = [&c](const QString &k) {
            for (const QString &s : {k + "[es_CO]", k + "[es_419]", k + "[es]", k})
                if (!c.value(s).isEmpty())
                    return c.value(s);
            return QString();
        };
        QVariantMap app;
        app["nombre"] = local("Name");
        app["detalle"] = local("GenericName");
        app["icono"] = c.value("Icon");
        app["ruta"] = ruta;
        app["claves"] = (local("Keywords") + ";" + c.value("Keywords") + ";" + local("GenericName") + ";" + c.value("Name")).toLower();
        return app;
    }
};

// Los iconos del tema (o un archivo) para Apps.qml: image://icono/<nombre>
class Iconos : public QQuickImageProvider
{
public:
    Iconos() : QQuickImageProvider(QQuickImageProvider::Pixmap) {}
    // Lupa 30/11: Inicio.qml pide «nombre?claro» u «nombre?oscuro» para que, al cambiar de esquema, el icono se pida
    // otra vez (los de línea se repintan con la paleta nueva, que KDE ya cambió) y no salga el de la caché.
    QPixmap requestPixmap(const QString &pedidoId, QSize *tam, const QSize &pedido) override
    {
        const QString id = pedidoId.section(QLatin1Char('?'), 0, 0);
        const int lado = pedido.width() > 0 ? pedido.width() : 96;
        QIcon icono = id.startsWith('/') ? QIcon(id) : QIcon::fromTheme(id);
        if (icono.isNull()) {
            static int avisos = 0;
            if (avisos++ < 3)   // una pista en el registro si el tema de iconos no aparece (sin llenarlo)
                registro(QStringLiteral("sin icono «%1» en el tema «%2»").arg(id, QIcon::themeName()));
            icono = QIcon::fromTheme(QStringLiteral("application-x-executable"));
        }
        QPixmap p = icono.pixmap(QSize(lado, lado));
        if (tam)
            *tam = p.size();
        return p;
    }
};

// Modo «mando»: otra instancia ya está cargada; se le pide por D-Bus y se sale (sin cargar Qt Quick).
static int mando(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    const QString a = QString::fromLocal8Bit(argv[1]);
    const QString metodo = a == "--ocultar" ? "Ocultar" : a == "--alternar" ? "Alternar" : a == "--esfera" ? "Esfera" : a == "--agente" ? "Agente"
                         : a == "--apps" ? "Apps" : a == "--panel" ? "Panel" : "Mostrar";
    std::fprintf(stderr, "mando %lld %s\n", (long long)ahoraMs(), qPrintable(metodo));
    QDBusMessage m = QDBusMessage::createMethodCall(SERVICIO, "/Cara", SERVICIO, metodo);
    QDBusMessage r = QDBusConnection::sessionBus().call(m, QDBus::Block, 2000);
    return r.type() == QDBusMessage::ErrorMessage ? 1 : 0;
}

int main(int argc, char **argv)
{
    if (argc > 1 && QByteArray(argv[1]).startsWith("--"))
        return mando(argc, argv);

    // Pocas arenas de memoria: con 8 GB y la IA al lado, cada MB cuenta (medido: −9 MB al arrancar).
    mallopt(M_ARENA_MAX, 2);
    // Nada de Vulkan (Intel Gen6/7): Qt Quick con OpenGL.
    if (qEnvironmentVariableIsEmpty("QSG_RHI_BACKEND"))
        qputenv("QSG_RHI_BACKEND", "opengl");
    QGuiApplication app(argc, argv);
    app.setApplicationName(QStringLiteral("markai-cara"));
    app.setDesktopFileName(QStringLiteral("markai-cara"));
    app.setQuitOnLastWindowClosed(false);

    const bool wayland = QGuiApplication::platformName().startsWith(QLatin1String("wayland"));
#ifndef MARKAI_CARA_DE_PRUEBA
    // Tercera revisión 28/11 (A1): la cara instalada solo se pinta en el compositor de la persona (nunca en xcb, un VNC
    // u otra pantalla donde otro podría leer el código de la terminal)
    if (!wayland) {
        registro(QStringLiteral("no es wayland (%1): me cierro").arg(QGuiApplication::platformName()));
        return 1;
    }
#endif
    Puente puente;

    if (!puente.property("prueba").toBool()) {
        QDBusConnection bus = QDBusConnection::sessionBus();
        if (bus.isConnected()) {
            if (!bus.registerService(SERVICIO)) {
                registro(QStringLiteral("ya hay una cara en marcha"));
                return 0;
            }
            bus.registerObject("/Cara", &puente, QDBusConnection::ExportScriptableSlots | QDBusConnection::ExportScriptableSignals);
        }
    }

    QQmlApplicationEngine motor;
    motor.rootContext()->setContextProperty(QStringLiteral("puente"), &puente);
    // Iconos: el tema de la persona (kdeglobals) y, si no hay, Breeze (sin tema, los iconos no salían)
    if (QIcon::themeName().isEmpty() || QIcon::themeName() == QLatin1String("hicolor")) {
        QString tema;   // el de la persona y, si no, el del sistema (/etc/xdg/kdeglobals)
        const QStringList globales = QStandardPaths::locateAll(QStandardPaths::GenericConfigLocation, QStringLiteral("kdeglobals"));
        for (const QString &ruta : globales) {
            QFile g(ruta);
            if (!tema.isEmpty() || !g.open(QIODevice::ReadOnly | QIODevice::Text))
                continue;
            bool enIconos = false;
            while (!g.atEnd()) {
                const QString l = QString::fromUtf8(g.readLine()).trimmed();
                if (l.startsWith('['))
                    enIconos = l == QLatin1String("[Icons]");
                else if (enIconos && l.startsWith(QLatin1String("Theme=")))
                    tema = l.mid(6);
            }
        }
        QIcon::setThemeName(tema.isEmpty() ? QStringLiteral("breeze") : tema);
    }
    QIcon::setFallbackThemeName(QStringLiteral("breeze"));
    Programas programas;
    motor.rootContext()->setContextProperty(QStringLiteral("programas"), &programas);
    motor.addImageProvider(QStringLiteral("icono"), new Iconos);
    QString qml = soloPruebas("MARKAI_CARA_QML");
    if (qml.isEmpty()) {
        const QString junto = QCoreApplication::applicationDirPath() + QStringLiteral("/qml/Cara.qml");
        qml = QFileInfo::exists(junto) ? junto : QStringLiteral("/usr/share/markai/cara/qml/Cara.qml");
    }
    QElapsedTimer carga;
    carga.start();
    motor.load(QUrl::fromLocalFile(qml));
    if (motor.rootObjects().isEmpty()) {
        registro(QStringLiteral("no se pudo cargar %1").arg(qml));
        return 1;
    }
    auto *ventana = qobject_cast<QQuickWindow *>(motor.rootObjects().first());
    if (!ventana) {
        registro(QStringLiteral("Cara.qml no es una ventana"));
        return 1;
    }
    registro(QStringLiteral("interfaz cargada en %1 ms (%2)").arg(carga.elapsed()).arg(QGuiApplication::platformName()));
    puente.setVentana(ventana);
    puente.prepararCapa(wayland);
    if (auto *ag = qobject_cast<QQuickWindow *>(ventana->property("ventanaAgente").value<QObject *>())) {
        puente.setAgente(ag);
        puente.prepararAgente(wayland);
    } else {
        registro(QStringLiteral("sin modo agente (Agente.qml no cargó)"));
    }
    if (auto *ap = qobject_cast<QQuickWindow *>(ventana->property("ventanaApps").value<QObject *>())) {
        puente.setApps(ap);
        puente.prepararPantallaCompleta(ap, wayland, QStringLiteral("markai-apps"));
    } else {
        registro(QStringLiteral("sin inicio (Inicio.qml no cargó)"));
    }
    if (auto *pa = qobject_cast<QQuickWindow *>(ventana->property("ventanaPanel").value<QObject *>())) {
        puente.setPanel(pa);
        puente.prepararPanel(wayland);
    } else {
        registro(QStringLiteral("sin panel (Panel.qml no cargó)"));
    }
    QObject::connect(ventana, &QWindow::activeChanged, &puente, [ventana] {
        registro(ventana->isActive() ? QStringLiteral("con el teclado") : QStringLiteral("sin el teclado"));
        QMetaObject::invokeMethod(ventana, "activaCambia", Q_ARG(QVariant, ventana->isActive()));
    });
    QObject::connect(ventana, SIGNAL(cerrada()), &puente, SLOT(cerrada()));
    puente.empezarVigilante();
    if (wayland) {
        puente.calentar();
        QTimer::singleShot(0, &puente, [&puente] { puente.vigilarFoco(); });
    }
    puente.conectar();
    return app.exec();
}

#include "main.moc"
