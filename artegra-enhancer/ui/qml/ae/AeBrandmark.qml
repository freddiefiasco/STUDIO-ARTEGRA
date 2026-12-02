import QtQuick

// The Studio Artegra brandmark: a keystone block over two legs, three units square (the brand kit's three-block mark).
Item {
    id: mark
    property real unit: 6
    property color color: Ae.text1
    implicitWidth: 3 * unit
    implicitHeight: 3 * unit
    width: implicitWidth
    height: implicitHeight
    Accessible.role: Accessible.Graphic
    Accessible.name: "Studio Artegra"
    Rectangle { x: 0; y: mark.unit; width: mark.unit; height: 2 * mark.unit; color: mark.color; antialiasing: false }
    Rectangle { x: mark.unit; y: 0; width: mark.unit; height: mark.unit; color: mark.color; antialiasing: false }
    Rectangle { x: 2 * mark.unit; y: mark.unit; width: mark.unit; height: 2 * mark.unit; color: mark.color; antialiasing: false }
}
