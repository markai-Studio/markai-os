// SPDX-License-Identifier: GPL-3.0-or-later
// Solo pruebas automáticas (MARKAI_CARA_PRUEBA=1): un clic de verdad (pulsar y soltar) en un punto de la barra, por el
// mismo camino que el ratón (QtTest). Lo carga Cara.qml solo en pruebas; sin el módulo QtTest no carga y la prueba usa
// otro camino. En el producto no se carga nunca.
import QtQuick
import QtTest

Item {
    TestEvent { id: raton }
    function clic(item, x, y) { return raton.mouseClick(item, x, y, Qt.LeftButton, Qt.NoModifier, -1) }
}
