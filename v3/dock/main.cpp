// SPDX-License-Identifier: GPL-3.0-or-later
// markai-dock · el dock de Markai OS (JC, 07/11: «opción B»): cristal con profundidad, los iconos crecen suave al
// pasar, una luz recorre el cristal siguiendo el cursor y la esfera del agente en el centro.
//
// Por qué propio: el dock de Plasma no amplía iconos (KDE: «que lo haga un añadido», bug 495100) y desde Plasma 6.6
// no se pueden retocar sus piezas. Mismo esquema que la barra (v3/cara): un anfitrión pequeño en C++ que pone la
// interfaz (qml/Dock.qml) en la capa de arriba de Wayland (layer-shell), pide el desenfoque a KWin y oye al núcleo
// solo para saber el estado de la esfera. Las ventanas y lanzadores los da el gestor de tareas de Plasma
// (org.kde.taskmanager), el mismo que usa su dock.
//
// Las apps fijas (JC 27/11: «que sea fácil quitar y meter iconos») viven en ~/.config/markai/dock.json (v3/nucleo/dock.py,
// el mismo formato): el dock lo lee, lo vigila (inotify: si el núcleo lo cambia por voz, se recoloca solo) y lo escribe
// al arrastrar un programa dentro, sacarlo arrastrando o con «Quitar del dock». La papelera vigila su carpeta para
// enseñar el icono lleno o vacío.
//
//   markai-dock             se queda en marcha (servicio de la sesión)
// Variables: MARKAI_NUCLEO (socket del núcleo), MARKAI_LIGERO=1 (sin desenfoque ni luz que sigue al cursor).

#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QFileSystemWatcher>
#include <QJsonArray>
#include <QRegularExpression>
#include <QSaveFile>
#include <QStandardPaths>
#include <QDBusConnection>
#include <QDBusConnectionInterface>
#include <QDBusServiceWatcher>
#include <QDBusMessage>
#include <QDBusPendingCall>
#include <QDBusPendingReply>
#include <QGuiApplication>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLocalSocket>
#include <QPainterPath>
#include <QProcess>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QQuickWindow>
#include <QRegion>
#include <QTimer>
#include <QUrl>

#include <KWindowEffects>
#include <LayerShellQt/Window>

#include <malloc.h>

#include <cmath>
#include <cstdio>

static int avisosQml = 0;

static void registro(const QString &s)
{
    std::fprintf(stderr, "dock %s\n", qPrintable(s));
    std::fflush(stderr);
}

class Puente : public QObject
{
    Q_OBJECT
    Q_PROPERTY(QString estado MEMBER m_estado NOTIFY estadoCambia)
    Q_PROPERTY(bool ligero MEMBER m_ligero CONSTANT)
    Q_PROPERTY(bool caraAbierta MEMBER m_caraAbierta NOTIFY caraCambia)
    // ¿Sigue el inicio de Plasma (ksplash) en pantalla? Su esfera aterriza donde está la del dock; el dock se despliega
    // cuando el inicio se ha ido (JC 23/11: sin saltos ni esferas que desaparecen y vuelven).
    Q_PROPERTY(bool splash MEMBER m_splash NOTIFY splashCambia)
    // Las apps fijas (nombres de lanzador sin «.desktop»), en su orden; la papelera va aparte, siempre al final
    Q_PROPERTY(QStringList fijas READ fijas NOTIFY fijasCambian)
    // Dónde está el agente (la esfera): cuántas apps fijas quedan a su izquierda (JC 01/12: se puede mover; las demás
    // van a su derecha). No se quita nunca. Mismo campo «agente» de dock.json que v3/nucleo/dock.py.
    Q_PROPERTY(int agente READ agente NOTIFY fijasCambian)
    Q_PROPERTY(bool papeleraLlena MEMBER m_papeleraLlena NOTIFY papeleraCambia)

public:
    Puente()
    {
        leerFijas();
        // inotify: sin preguntar en bucle. Se vigila la carpeta (el núcleo reemplaza el archivo de una vez) y el archivo
        const QString carpeta = QFileInfo(rutaFijas()).absolutePath();
        QDir().mkpath(carpeta);
        m_vigia.addPath(carpeta);
        if (QFileInfo::exists(rutaFijas()))
            m_vigia.addPath(rutaFijas());
        connect(&m_vigia, &QFileSystemWatcher::directoryChanged, this, [this] { releer(); });
        connect(&m_vigia, &QFileSystemWatcher::fileChanged, this, [this] { releer(); });
        const QString basura = QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation) + QStringLiteral("/Trash/files");
        QDir().mkpath(basura);
        m_vigiaPapelera.addPath(basura);
        connect(&m_vigiaPapelera, &QFileSystemWatcher::directoryChanged, this, [this] { mirarPapelera(); });
        mirarPapelera();
        m_ligero = qEnvironmentVariableIntValue("MARKAI_LIGERO") == 1;
        m_ruta = qEnvironmentVariable("MARKAI_NUCLEO");
        if (m_ruta.isEmpty())
            m_ruta = qEnvironmentVariable("XDG_RUNTIME_DIR") + QStringLiteral("/markai/nucleo.sock");
        connect(&m_sock, &QLocalSocket::connected, this, [this] {
            m_sock.write(QByteArrayLiteral("{\"tipo\":\"hola\",\"soy\":\"dock\"}\n"));
        });
        connect(&m_sock, &QLocalSocket::readyRead, this, [this] {
            m_buf += m_sock.readAll();
            int i;
            while ((i = m_buf.indexOf('\n')) >= 0) {
                const QJsonObject m = QJsonDocument::fromJson(m_buf.left(i)).object();
                m_buf.remove(0, i + 1);
                const QString tipo = m.value("tipo").toString();
                if (tipo == QLatin1String("estado")) {
                    m_estado = m.value("estado").toString();
                    Q_EMIT estadoCambia();
                } else if (tipo == QLatin1String("usa")) {
                    Q_EMIT usa(m.value("app").toString());
                }
            }
        });
        // Sin núcleo (aún arrancando o reiniciado): la esfera se queda en reposo y se reintenta sin prisa.
        connect(&m_sock, &QLocalSocket::disconnected, this, [this] { reintentar(); });
        connect(&m_sock, &QLocalSocket::errorOccurred, this, [this] { reintentar(); });
        // La barra se abre o se recoge: el dock se aparta o vuelve (el dock «se convierte» en la barra).
        QDBusConnection::sessionBus().connect(QStringLiteral("org.markai.Cara"), QStringLiteral("/Cara"),
                                              QStringLiteral("org.markai.Cara"), QStringLiteral("Abierta"), this,
                                              SLOT(caraAbre(bool)));
        auto *bus = QDBusConnection::sessionBus().interface();
        m_splash = bus && bus->isServiceRegistered(QStringLiteral("org.kde.KSplash")).value();
        if (m_splash) {
            auto *vigia = new QDBusServiceWatcher(QStringLiteral("org.kde.KSplash"), QDBusConnection::sessionBus(),
                                                  QDBusServiceWatcher::WatchForUnregistration, this);
            connect(vigia, &QDBusServiceWatcher::serviceUnregistered, this, [this, vigia] {
                m_splash = false;
                Q_EMIT splashCambia();
                vigia->deleteLater();
            });
        }
    }

    void setVentana(QQuickWindow *v) { m_ventana = v; }
    void conectar() { m_sock.connectToServer(m_ruta); }

    void prepararCapa()
    {
        auto *capa = LayerShellQt::Window::get(m_ventana);
        capa->setLayer(LayerShellQt::Window::LayerTop);
        capa->setAnchors(LayerShellQt::Window::AnchorBottom);
        capa->setKeyboardInteractivity(LayerShellQt::Window::KeyboardInteractivityNone);
        capa->setScope(QStringLiteral("markai-dock"));
        if (m_pedido > 0)
            reservar(m_pedido);
    }

    // Lo que ocupa abajo (las ventanas maximizadas se quedan encima del dock, no detrás).
    // Ojo: el QML lo pide en Component.onCompleted, antes de que exista la ventana; se guarda y se aplica en
    // prepararCapa (Asus 14/11: sin esto el dock tapaba el «Enviar» de Gmail con la ventana maximizada).
    Q_INVOKABLE void reservar(int alto)
    {
        m_pedido = alto;
        if (m_ventana && alto != m_reservado) {
            m_reservado = alto;
            LayerShellQt::Window::get(m_ventana)->setExclusiveZone(alto);
        }
    }

    // Zonas que reciben el ratón (el resto lo deja pasar) y zona de cristal con desenfoque: {x, y, w, h, r}.
    Q_INVOKABLE void zonas(const QVariantMap &entrada, const QVariantMap &cristal)
    {
        if (!m_ventana)
            return;
        m_ventana->setMask(rect(entrada).toRect());
        if (m_ligero)
            return;
        QPainterPath p;
        p.addRoundedRect(rect(cristal), cristal.value("r").toReal(), cristal.value("r").toReal());
        const QRegion c(p.toFillPolygon().toPolygon());
        if (c != m_cristal) {
            m_cristal = c;
            // Región vacía = sin desenfoque; con «true» KWin desenfocaba la ventana entera del dock (Asus 08/11)
            KWindowEffects::enableBlurBehind(m_ventana, !c.isEmpty(), c);
        }
    }

    // Una app abierta desde el dock suma en «Más usadas» del inicio (JC 20/11). Solo {"tipo": "apps.usada", "app": id}
    // y, desde la lupa del 30/11, {"tipo": "papelera.vaciar"} (sin nada más: el núcleo pide el botón, como por voz).
    // El dock no manda nada más al núcleo. Dock.qml lo usa solo si existe (con un programa anterior, no hace nada).
    Q_INVOKABLE void enviar(const QVariantMap &m)
    {
        const QString tipo = m.value("tipo").toString();
        if (m_sock.state() != QLocalSocket::ConnectedState)
            return;
        QJsonObject o;
        if (tipo == QLatin1String("apps.usada")) {
            o.insert(QStringLiteral("tipo"), QStringLiteral("apps.usada"));
            o.insert(QStringLiteral("app"), m.value("app").toString().left(200));
        } else if (tipo == QLatin1String("papelera.vaciar")) {
            o.insert(QStringLiteral("tipo"), QStringLiteral("papelera.vaciar"));
        } else {
            return;
        }
        m_sock.write(QJsonDocument(o).toJson(QJsonDocument::Compact) + '\n');
    }

    // Lupa 30/11 («como en el Mac»): soltar archivos en la papelera del dock los manda a la papelera (se recuperan
    // desde ella; no es borrar). Solo archivos de este equipo que existen; nunca la carpeta personal, ni algo que la
    // contenga, ni la propia papelera. Lo hace KIO (kioclient, el mismo «Mover a la papelera» de Dolphin) y, si no
    // está, gio trash (la misma papelera, freedesktop). → cuántos se mandan.
    Q_INVOKABLE int aLaPapelera(const QStringList &urls)
    {
        const QString casa = QDir::cleanPath(QDir::homePath());
        const QString basura = QDir::cleanPath(QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation) + QStringLiteral("/Trash"));
        QStringList rutas;
        for (const QString &u : urls) {
            const QUrl url(u.trimmed());
            if (!url.isLocalFile())
                continue;
            const QString r = QDir::cleanPath(url.toLocalFile());
            const QFileInfo fi(r);
            if (!fi.exists() && !fi.isSymLink())
                continue;
            if (r == QLatin1String("/") || r == casa || casa.startsWith(r + QLatin1Char('/'))
                || r == basura || r.startsWith(basura + QLatin1Char('/')) || rutas.contains(r))
                continue;
            rutas << r;
        }
        if (rutas.isEmpty())
            return 0;
        rutas = rutas.mid(0, 500);
        const QString kio = QStandardPaths::findExecutable(QStringLiteral("kioclient"));
        bool ok = false;
        if (!kio.isEmpty()) {
            QStringList args{QStringLiteral("--noninteractive"), QStringLiteral("move")};
            for (const QString &r : rutas)
                args << QUrl::fromLocalFile(r).toString();
            args << QStringLiteral("trash:/");
            ok = QProcess::startDetached(kio, args);
        }
        if (!ok) {
            const QString gio = QStandardPaths::findExecutable(QStringLiteral("gio"));
            if (!gio.isEmpty())
                ok = QProcess::startDetached(gio, QStringList{QStringLiteral("trash"), QStringLiteral("--")} + rutas);
        }
        registro(ok ? QStringLiteral("a la papelera: %1").arg(rutas.size()) : QStringLiteral("no se pudo mandar a la papelera"));
        return ok ? rutas.size() : 0;
    }

    // La esfera: abre o cierra la barra del agente (la cara), como el atajo de teclado, y al abrirla el micro ya
    // escucha (JC 20/11: «Esfera»). Una cara anterior sin «Esfera»: «Alternar», como antes.
    Q_INVOKABLE void alternarCara()
    {
        QDBusMessage m = QDBusMessage::createMethodCall("org.markai.Cara", "/Cara", "org.markai.Cara", "Esfera");
        auto *vigia = new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(m), this);
        connect(vigia, &QDBusPendingCallWatcher::finished, this, [](QDBusPendingCallWatcher *w) {
            if (w->isError() && w->error().type() == QDBusError::UnknownMethod) {
                QDBusMessage a = QDBusMessage::createMethodCall("org.markai.Cara", "/Cara", "org.markai.Cara", "Alternar");
                QDBusConnection::sessionBus().asyncCall(a);
            }
            w->deleteLater();
        });
    }

    // El botón de las aplicaciones: la pantalla de aplicaciones de Markai (JC 14/11, como el Launchpad del Mac). Si
    // la cara no contesta, KRunner (el buscador de Plasma).
    Q_INVOKABLE void menuApps()
    {
        QDBusMessage m = QDBusMessage::createMethodCall("org.markai.Cara", "/Cara", "org.markai.Cara", "Apps");
        auto *vigia = new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(m), this);
        connect(vigia, &QDBusPendingCallWatcher::finished, this, [](QDBusPendingCallWatcher *w) {
            QDBusPendingReply<bool> r = *w;
            if (r.isError() || !r.value()) {   // sin la pantalla de Markai: KRunner (siempre está en Plasma)
                QDBusMessage p = QDBusMessage::createMethodCall("org.kde.krunner", "/App", "org.kde.krunner.App", "display");
                QDBusConnection::sessionBus().asyncCall(p);
            }
            w->deleteLater();
        });
    }

    QStringList fijas() const { return m_fijas; }
    int agente() const { return qMin(m_agente, int(m_fijas.size())); }

    // Guarda las apps fijas (las del dock al soltar, quitar o reordenar) y, si se da (≥ 0), dónde queda el agente
    // (cuántas apps a su izquierda). Solo nombres de lanzador que existen.
    Q_INVOKABLE void fijar(const QStringList &apps, int agente = -1)
    {
        QStringList limpio;
        for (const QString &a : apps)
            if (valeId(a) && a != QLatin1String("markai-papelera") && !limpio.contains(a))
                limpio << a;
        limpio = limpio.mid(0, 14);
        escribir(limpio, agente < 0 ? m_agente : agente);
    }

    // Mover el agente (arrastrar la esfera): las apps no cambian, solo cuántas quedan a su izquierda.
    Q_INVOKABLE void fijarAgente(int izquierda) { escribir(m_fijas, izquierda); }

    // Lo que se suelta en el dock → el nombre del lanzador, o "" si no es un programa (un documento no se fija).
    // Vale «file:///usr/share/applications/org.kde.kcalc.desktop» (Dolphin, el menú de Plasma) y
    // «applications:org.kde.kcalc.desktop».
    Q_INVOKABLE QString idDeUrl(const QString &url) const
    {
        QString t = url.trimmed();
        QString nombre;
        if (t.startsWith(QLatin1String("applications:")))
            nombre = t.mid(13).contains(QLatin1Char('/')) ? QString() : t.mid(13);   // un nombre, nunca una ruta
        else if (t.startsWith(QLatin1String("file://")))
            nombre = QUrl(t).toLocalFile();
        else if (t.startsWith(QLatin1Char('/')))   // la ruta suelta (algunos orígenes mandan solo texto)
            nombre = t;
        else
            return {};
        if (!nombre.endsWith(QLatin1String(".desktop")))
            return {};
        const QString id = QFileInfo(nombre).completeBaseName();
        if (!valeId(id))
            return {};
        // solo un programa instalado (no un .desktop suelto de la carpeta Descargas: un lanzador así no se fija)
        return QStandardPaths::locate(QStandardPaths::ApplicationsLocation, id + QStringLiteral(".desktop")).isEmpty() ? QString() : id;
    }

public Q_SLOTS:
    void caraAbre(bool abierta)
    {
        if (abierta != m_caraAbierta) {
            m_caraAbierta = abierta;
            Q_EMIT caraCambia();
        }
    }

Q_SIGNALS:
    void estadoCambia();
    void caraCambia();
    void splashCambia();
    void usa(const QString &app); // el agente trabaja con esa app: hilo de luz desde la esfera
    void fijasCambian();
    void papeleraCambia();

private:
    static QString rutaFijas()
    {
        const QString propia = qEnvironmentVariable("MARKAI_DOCK");
        return propia.isEmpty() ? QStandardPaths::writableLocation(QStandardPaths::GenericConfigLocation) + QStringLiteral("/markai/dock.json")
                                : propia;
    }
    static bool valeId(const QString &id)
    {
        static const QRegularExpression re(QStringLiteral("^[A-Za-z0-9][A-Za-z0-9._+-]{0,119}$"));
        return re.match(id).hasMatch();
    }
    void escribir(const QStringList &limpio, int agente)
    {
        agente = qBound(0, agente, int(limpio.size()));
        if (limpio == m_fijas && agente == m_agente)
            return;
        QJsonObject o;
        o.insert(QStringLiteral("version"), 1);
        o.insert(QStringLiteral("apps"), QJsonArray::fromStringList(limpio));
        if (agente != 3 || m_agenteGuardado)   // de serie no se escribe (igual que dock.py)
            o.insert(QStringLiteral("agente"), agente);
        QSaveFile f(rutaFijas());   // de una vez: quien lea nunca ve un archivo a medias
        if (!f.open(QIODevice::WriteOnly)) {
            registro(QStringLiteral("no se pudo guardar el dock"));
            return;
        }
        f.write(QJsonDocument(o).toJson(QJsonDocument::Compact));
        if (!f.commit())
            return;
        QFile::setPermissions(rutaFijas(), QFile::ReadOwner | QFile::WriteOwner);
        m_fijas = limpio;
        m_agente = agente;
        m_agenteGuardado = o.contains(QStringLiteral("agente"));
        Q_EMIT fijasCambian();
    }
    void leerFijas()
    {
        QStringList apps;
        int agente = 3;
        bool guardado = false;
        QFile f(rutaFijas());
        const QJsonObject o = f.open(QIODevice::ReadOnly) ? QJsonDocument::fromJson(f.read(64 * 1024)).object() : QJsonObject();
        if (o.value(QStringLiteral("apps")).isArray()) {
            for (const QJsonValue &v : o.value(QStringLiteral("apps")).toArray())
                if (valeId(v.toString()) && v.toString() != QLatin1String("markai-papelera") && !apps.contains(v.toString()))
                    apps << v.toString();
            apps = apps.mid(0, 14);
            const QJsonValue a = o.value(QStringLiteral("agente"));
            if (a.isDouble() && a.toDouble() >= 0 && a.toDouble() == std::floor(a.toDouble())) {
                agente = int(qMin(a.toDouble(), 100.0));
                guardado = true;
            }
        } else {   // sin archivo (o roto): las de serie (las mismas que v3/nucleo/dock.py)
            apps = {QStringLiteral("org.kde.dolphin"), QStringLiteral("firefox"), QStringLiteral("org.kde.okular"),
                    QStringLiteral("org.kde.kate"), QStringLiteral("systemsettings")};
        }
        m_agenteGuardado = guardado;
        if (apps != m_fijas || agente != m_agente) {
            m_fijas = apps;
            m_agente = agente;
            Q_EMIT fijasCambian();
        }
    }
    void releer()
    {
        if (QFileInfo::exists(rutaFijas()) && !m_vigia.files().contains(rutaFijas()))
            m_vigia.addPath(rutaFijas());   // el archivo nuevo (se reemplaza entero al guardar)
        leerFijas();
    }
    void mirarPapelera()
    {
        const QString basura = QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation) + QStringLiteral("/Trash/files");
        const bool llena = !QDir(basura).isEmpty(QDir::AllEntries | QDir::NoDotAndDotDot | QDir::Hidden | QDir::System);
        if (llena != m_papeleraLlena) {
            m_papeleraLlena = llena;
            Q_EMIT papeleraCambia();
        }
    }
    static QRectF rect(const QVariantMap &m)
    {
        return QRectF(m.value("x").toReal(), m.value("y").toReal(), m.value("w").toReal(), m.value("h").toReal());
    }
    void reintentar()
    {
        if (m_estado != QLatin1String("reposo")) {
            m_estado = QStringLiteral("reposo");
            Q_EMIT estadoCambia();
        }
        if (!m_espera) {
            m_espera = true;
            QTimer::singleShot(3000, this, [this] {
                m_espera = false;
                if (m_sock.state() == QLocalSocket::UnconnectedState)
                    conectar();
            });
        }
    }

    QLocalSocket m_sock;
    QFileSystemWatcher m_vigia, m_vigiaPapelera;
    QStringList m_fijas;
    int m_agente = 3;
    bool m_agenteGuardado = false;
    bool m_papeleraLlena = false;
    QByteArray m_buf;
    QString m_ruta, m_estado = QStringLiteral("reposo");
    QQuickWindow *m_ventana = nullptr;
    QRegion m_cristal;
    int m_reservado = -1;
    int m_pedido = 0;
    bool m_ligero = false, m_espera = false, m_caraAbierta = false, m_splash = false;
};

int main(int argc, char **argv)
{
    mallopt(M_ARENA_MAX, 2);
    if (qEnvironmentVariableIsEmpty("QSG_RHI_BACKEND"))
        qputenv("QSG_RHI_BACKEND", "opengl"); // Intel Gen6/7: OpenGL, nada de Vulkan
    // --probar: carga la interfaz sin pantalla y sale (0 = cargó). La fábrica de la ISO lo usa para no sacar un
    // sistema sin dock.
    const bool probar = argc > 1 && QByteArray(argv[1]) == "--probar";
    if (probar) {
        qputenv("QT_QPA_PLATFORM", "offscreen");
        // Cualquier aviso de QML (un error de la interfaz) hace fallar la prueba
        qInstallMessageHandler([](QtMsgType tipo, const QMessageLogContext &, const QString &m) {
            if (tipo != QtDebugMsg && tipo != QtInfoMsg && m.contains(QLatin1String(".qml"))) {
                ++avisosQml;
                std::fprintf(stderr, "%s\n", qPrintable(m));
            }
        });
    }
    QGuiApplication app(argc, argv);
    app.setApplicationName(QStringLiteral("markai-dock"));
    app.setDesktopFileName(QStringLiteral("markai-dock"));
    if (!probar && !QGuiApplication::platformName().startsWith(QLatin1String("wayland"))) {
        registro(QStringLiteral("solo funciona en Wayland"));
        return 1;
    }
    Puente puente;
    QQmlApplicationEngine motor;
    motor.rootContext()->setContextProperty(QStringLiteral("puente"), &puente);
    const QString junto = QCoreApplication::applicationDirPath() + QStringLiteral("/qml/Dock.qml");
    motor.load(QUrl::fromLocalFile(qEnvironmentVariable("MARKAI_DOCK_QML", junto)));
    auto *ventana = motor.rootObjects().isEmpty() ? nullptr : qobject_cast<QQuickWindow *>(motor.rootObjects().first());
    if (!ventana) {
        registro(QStringLiteral("no se pudo cargar Dock.qml"));
        return 1;
    }
    if (probar) {
        QTimer::singleShot(500, &app, &QCoreApplication::quit); // deja que se creen los delegados
        app.exec();
        registro(avisosQml ? QStringLiteral("interfaz con %1 avisos").arg(avisosQml) : QStringLiteral("interfaz cargada"));
        return avisosQml ? 1 : 0;
    }
    puente.setVentana(ventana);
    puente.prepararCapa();
    ventana->setVisible(true);
    puente.conectar();
    return app.exec();
}

#include "main.moc"
