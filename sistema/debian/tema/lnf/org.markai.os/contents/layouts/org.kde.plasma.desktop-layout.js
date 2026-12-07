// Escritorio de Markai OS (kit, sección 3.5): barra arriba y, abajo, el dock de Markai (markai-dock) con la esfera en
// el centro y los Ajustes siempre a la vista. Arriba, como en un Mac (JC, 06/11: la hora con fecha en el centro no le gustaba y la
// franja se veía vacía): a la izquierda el menú del programa abierto; a la derecha la red, el sonido, la batería y
// solo la hora («2:14 p. m.»); la fecha y el calendario, al tocarla.
var escritorios = desktopsForActivity(currentActivity());
for (var i = 0; i < escritorios.length; i++) {
    var d = escritorios[i];
    d.wallpaperPlugin = "org.kde.image";
    d.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
    d.writeConfig("Image", "file:///usr/share/wallpapers/Markai/");
}

var arriba = new Panel;
arriba.location = "top";
// Alto según la pantalla (JC 20/11: «todo se ve muy grande»): 28 px a 768 de alto lógico (como la barra del Mac) y
// 38 a 1080 o más (JC, 31/10: más legible que los 32 del kit), en medio a proporción. Mismas cuentas en
// v3/sistema/prueba_pantalla.py. El tamaño de todo (JC 22/11, v3/nucleo/tamano.py) la ajusta luego por plasmashell.
var altoPantalla = 768;
try { altoPantalla = screenGeometry(arriba.screen).height || 768; } catch (err) {}
arriba.height = Math.round(Math.max(28, Math.min(38, 28 + (altoPantalla - 768) * 10 / 312)));
arriba.hiding = "none";
arriba.floating = false;
// JC 24/11: siempre de vidrio, el mismo del panel y del dock (antes se volvía negra opaca con una ventana maximizada;
// el tema también lo apaga en su plasmarc, así llega a los equipos ya instalados)
arriba.opacity = "translucent";
// Arriba a la izquierda, el modo agente (JC 14/11: «el botón de inicio no tiene sentido»; las aplicaciones ya están
// en el dock, que abre su propia pantalla de aplicaciones): el sitio de la manzana del Mac es del agente.
var agente = arriba.addWidget("org.kde.plasma.icon");
agente.currentConfigGroup = ["General"];
agente.writeConfig("url", "file:///usr/share/applications/markai-agente.desktop");
arriba.addWidget("org.kde.plasma.appmenu");
arriba.addWidget("org.kde.plasma.panelspacer");
arriba.addWidget("org.kde.plasma.systemtray");
var reloj = arriba.addWidget("org.kde.plasma.digitalclock");
reloj.currentConfigGroup = ["Appearance"];
reloj.writeConfig("showDate", "false");
reloj.writeConfig("use24hFormat", "0");   // 12 horas, como se dice en Colombia
reloj.writeConfig("showSeconds", "0");   // nunca (JC 22/11: salía «12:21:18 PM»; el «Never» de antes no lo entendía)
reloj.writeConfig("autoFontAndSize", "false");
reloj.writeConfig("fontFamily", "Schibsted Grotesk");
reloj.writeConfig("fontWeight", "500");
reloj.writeConfig("fontSize", altoPantalla < 900 ? "10" : "11");   // la hora, a la medida de la barra

// El dock ya no es un panel de Plasma: es markai-dock (v3/dock, opción B de JC el 07/11), porque el de Plasma no
// amplía los iconos. Su botón de aplicaciones abre la pantalla de aplicaciones de Markai (markai-cara --apps).
