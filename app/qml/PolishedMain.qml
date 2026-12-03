import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

ApplicationWindow {
    id: root
    width: 1520
    height: 940
    minimumWidth: 1180
    minimumHeight: 720
    visible: true
    title: "PlantillaPro Studio"
    color: "#f6f7fb"

    readonly property color ink: "#111827"
    readonly property color muted: "#64748b"
    readonly property color border: "#e5e7eb"
    readonly property color primary: "#4f46e5"
    readonly property color primarySoft: "#eef2ff"
    readonly property color panel: "#ffffff"
    property string inspectorTab: "properties"
    property bool chatOpen: false
    readonly property string guideTarget: ((localAssistant.guideTarget === "name" || localAssistant.guideTarget === "font") && inspectorTab !== "properties") ? "properties" : localAssistant.guideTarget

    component GuideRing: Rectangle {
        anchors.fill: parent
        anchors.margins: -2
        color: "transparent"
        border.color: "#d97706"
        border.width: 3
        radius: 10
        z: 100
    }

    component SoftButton: Button {
        id: c
        property bool active: false
        hoverEnabled: true
        implicitHeight: 38
        leftPadding: 15; rightPadding: 15
        contentItem: Text {
            text: c.text
            color: c.active ? root.primary : root.ink
            font.pixelSize: 13
            font.weight: c.active ? Font.DemiBold : Font.Medium
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle {
            radius: 11
            color: c.active ? root.primarySoft : (c.hovered ? "#f8fafc" : "transparent")
        }
    }

    component PrimaryButton: Button {
        id: c
        property string iconKind: "export"
        property bool secondary: false
        hoverEnabled: true
        implicitHeight: 44
        contentItem: RowLayout {
            anchors.centerIn: parent
            spacing: 8
            StudioIcon { kind: c.iconKind; width: 18; height: 18; stroke: c.secondary ? root.ink : "white" }
            Text { text: c.text; color: c.secondary ? root.ink : "white"; font.pixelSize: 13; font.weight: Font.DemiBold }
        }
        background: Rectangle {
            radius: 12
            color: c.secondary ? (c.hovered ? "#f8fafc" : "white") : (c.hovered ? "#4338ca" : root.primary)
            border.width: c.secondary ? 1 : 0
            border.color: root.border
        }
    }

    component FieldBox: TextField {
        id: c
        implicitHeight: 40
        color: root.ink
        font.pixelSize: 13
        leftPadding: 11; rightPadding: 11
        background: Rectangle {
            radius: 10
            color: "#f8fafc"
            border.width: 1
            border.color: c.activeFocus ? root.primary : root.border
        }
    }

    component Card: Rectangle {
        color: root.panel
        radius: 16
        border.width: 1
        border.color: root.border
    }

    Dialog {
        id: updateDialog
        title: "Configuración · Actualizaciones"
        modal: true
        width: Math.min(460,root.width-40)
        anchors.centerIn: parent
        standardButtons: Dialog.Close
        contentItem: ColumnLayout {
            spacing: 12
            Text { text:"Versión instalada: "+updates.version; color:root.ink; font.weight:Font.DemiBold }
            Text { text:"Canal de actualizaciones"; color:root.muted }
            ModernSelect {
                Layout.fillWidth:true
                model:["Estable","Beta experimental"]
                currentIndex:updates.channel === "beta" ? 1 : 0
                onActivated:updates.setChannel(index === 1 ? "beta" : "stable")
            }
            Text { Layout.fillWidth:true; wrapMode:Text.WordWrap; color:root.muted; text:"El canal estable no incluye IA experimental. Beta puede contener errores. Elige el instalador y ejecútalo manualmente." }
            PrimaryButton { text:"Buscar versiones"; Layout.fillWidth:true; enabled:!updates.busy; onClicked:updates.checkNow() }
            Text { Layout.fillWidth:true; wrapMode:Text.WordWrap; color:root.ink; text:updates.status }
            PrimaryButton { text:"Descargar instalador"; Layout.fillWidth:true; enabled:updates.available; onClicked:updates.download() }
            SoftButton { text:"Ver SHA-256"; enabled:updates.available; onClicked:updates.checksum() }
            Text { Layout.fillWidth:true; wrapMode:Text.WordWrap; color:root.muted; text:"Instaladores sin firma digital. Verifica el checksum antes de ejecutar." }
        }
    }

    // The chat is a dock, not a modal overlay; all guided editor controls stay accessible.
    Rectangle {
        id: chatPanel
        objectName: "trazalioChat"
        visible: root.chatOpen
        width: visible ? Math.min(370, Math.max(310, root.width * 0.26)) : 0
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        z: 10
        color: "#ffffff"
        border.width: 1
        border.color: root.border

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 14
            spacing: 12
            RowLayout {
                Layout.fillWidth: true
                Rectangle {
                    width: 34; height: 34; radius: 11; color: root.primary
                    Text { anchors.centerIn: parent; text: "T"; color: "white"; font.pixelSize: 18; font.weight: Font.Bold }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    Text { text: "Trazalio"; color: root.ink; font.pixelSize: 17; font.weight: Font.DemiBold }
                    Text { text: localAssistant.ready ? "Asistente local · Experimental" : "Ayuda integrada · Sin motor"; color: root.muted; font.pixelSize: 11 }
                }
                SoftButton { text: "×"; onClicked: root.chatOpen = false }
            }
            Rectangle { Layout.fillWidth: true; height: 1; color: root.border }
            ListView {
                id: chatMessages
                objectName: "trazalioMessages"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 12
                model: localAssistant.messages
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                onCountChanged: Qt.callLater(function() { chatMessages.positionViewAtEnd() })
                delegate: Item {
                    id: chatMessage
                    required property var modelData
                    width: chatMessages.width - 10
                    height: bubble.height + 4
                    Rectangle {
                        id: bubble
                        width: chatMessage.width * 0.91
                        height: messageText.implicitHeight + 24
                        x: chatMessage.modelData.role === "user" ? chatMessage.width - width : 0
                        radius: 14
                        color: chatMessage.modelData.role === "user" ? root.primary : "#f1f5f9"
                        Text {
                            id: messageText
                            x: 12; y: 12
                            width: parent.width - 24
                            text: chatMessage.modelData.text
                            textFormat: Text.PlainText
                            wrapMode: Text.Wrap
                            color: chatMessage.modelData.role === "user" ? "white" : root.ink
                            font.pixelSize: 13
                        }
                    }
                }
            }
            Rectangle {
                visible: root.guideTarget !== ""
                Layout.fillWidth: true
                implicitHeight: guideInfo.implicitHeight + 18
                radius: 10
                color: "#fffbeb"
                border.color: "#f59e0b"
                RowLayout {
                    id: guideInfo
                    anchors.fill: parent; anchors.margins: 9
                    Text { Layout.fillWidth: true; text: "Seguí el control resaltado en el editor."; wrapMode: Text.WordWrap; color: "#92400e"; font.pixelSize: 12 }
                    SoftButton { text: "Listo"; onClicked: localAssistant.clearGuide() }
                }
            }
            RowLayout {
                visible: localAssistant.canApply
                Layout.fillWidth: true
                PrimaryButton { text: "Aplicar"; iconKind: "plus"; Layout.fillWidth: true; onClicked: localAssistant.apply() }
                SoftButton { text: "Descartar"; onClicked: localAssistant.cancel() }
            }
            RowLayout {
                visible: localAssistant.busy
                Layout.fillWidth: true
                BusyIndicator { running: localAssistant.busy; Layout.preferredWidth: 28; Layout.preferredHeight: 28 }
                Text { text: "Pensando…"; Layout.fillWidth: true; color: root.muted; font.pixelSize: 12 }
                SoftButton { text: "Detener"; onClicked: localAssistant.cancel() }
            }
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 88
                radius: 13
                border.width: 1
                border.color: assistantInput.activeFocus ? root.primary : root.border
                color: "#f8fafc"
                TextArea {
                    id: assistantInput
                    objectName: "trazalioInput"
                    anchors.fill: parent
                    anchors.margins: 9
                    background: null
                    placeholderText: "Escribí una pregunta o instrucción…"
                    placeholderTextColor: root.muted
                    color: root.ink
                    font.pixelSize: 13
                    wrapMode: TextEdit.Wrap
                    selectByMouse: true
                    enabled: !localAssistant.busy
                    Keys.onReturnPressed: function(event) {
                        if (event.modifiers & Qt.ShiftModifier) { event.accepted = false; return }
                        chatPanel.sendMessage()
                        event.accepted = true
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                SoftButton { text: "Nuevo chat"; enabled: !localAssistant.busy; onClicked: localAssistant.resetChat() }
                Item { Layout.fillWidth: true }
                PrimaryButton { text: "Enviar"; iconKind: "front"; enabled: !localAssistant.busy && assistantInput.text.trim().length > 0; opacity: enabled ? 1 : 0.5; onClicked: chatPanel.sendMessage() }
            }
            Text { Layout.fillWidth: true; text: "La IA puede equivocarse. Confirmá las acciones antes de aplicarlas."; wrapMode: Text.WordWrap; color: root.muted; font.pixelSize: 10 }
        }
        function sendMessage() {
            var request = assistantInput.text.trim()
            if (request.length === 0 || localAssistant.busy) return
            localAssistant.submit(request)
            assistantInput.clear()
            assistantInput.forceActiveFocus()
        }
    }

    header: Rectangle {
        height: 70
        color: "#ffffff"
        border.width: 1
        border.color: root.border
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 22
            anchors.rightMargin: 20
            spacing: 10
            Rectangle {
                width: 38; height: 38; radius: 12; color: root.primary
                Text { anchors.centerIn: parent; text: "P"; color: "white"; font.pixelSize: 19; font.weight: Font.Bold }
            }
            ColumnLayout {
                spacing: 0
                Text { text: "PlantillaPro Studio"; color: root.ink; font.pixelSize: 15; font.weight: Font.DemiBold }
                Text { text: studio.projectName; color: root.muted; font.pixelSize: 10 }
            }
            Item { Layout.preferredWidth: 18 }
            Rectangle {
                width: 224; height: 42; radius: 13; color: "#f1f5f9"
                RowLayout {
                    anchors.fill: parent; anchors.margins: 4; spacing: 3
                    SoftButton { text: "Diseño"; active: studio.mode === "design"; Layout.fillWidth: true; onClicked: studio.setMode("design"); GuideRing { visible: root.guideTarget === "design" } }
                    SoftButton { text: "Producción"; active: studio.mode === "production"; Layout.fillWidth: true; onClicked: studio.setMode("production"); GuideRing { visible: root.guideTarget === "production" } }
                }
            }
            Item { Layout.fillWidth: true }
            SoftButton { text:"Trazalio β"; active:root.chatOpen; onClicked:root.chatOpen = !root.chatOpen }
            SoftButton { text:"Actualizaciones"; onClicked:updateDialog.open() }
            ModernIconButton { iconKind: "new"; tip: "Nuevo A4"; onClicked: studio.newA4(); GuideRing { visible: root.guideTarget === "new" } }
            ModernIconButton { iconKind: "open"; tip: "Abrir proyecto"; onClicked: studio.openProject() }
            ModernIconButton { iconKind: "save"; tip: "Guardar proyecto"; onClicked: studio.saveProject(); GuideRing { visible: root.guideTarget === "save" } }
            Rectangle { width: 1; height: 28; color: root.border }
            ModernIconButton { iconKind: "export"; tip: "Ir a Producción"; accent: true; onClicked: studio.setMode("production") }
        }
    }

    StackLayout {
        anchors.fill: parent
        anchors.rightMargin: chatPanel.width
        currentIndex: studio.mode === "welcome" ? 0 : (studio.mode === "design" ? 1 : 2)

        Item {
            Rectangle { anchors.fill: parent; color: "#f6f7fb" }
            ColumnLayout {
                anchors.centerIn: parent
                width: Math.min(parent.width - 90, 980)
                spacing: 24
                Text { Layout.alignment: Qt.AlignHCenter; text: "Empieza tu diseño"; color: root.ink; font.pixelSize: 36; font.weight: Font.Bold }
                Text { Layout.alignment: Qt.AlignHCenter; text: "Elige una base. Puedes cambiar tamaño, fondo y contenido después."; color: root.muted; font.pixelSize: 14 }
                RowLayout {
                    Layout.fillWidth: true; spacing: 16
                    Repeater {
                        model: [
                            {title:"Lienzo A4", sub:"2480 × 3508 px · 300 DPI", kind:"new", action:"a4"},
                            {title:"Desde imagen", sub:"Usa una imagen como base", kind:"image", action:"image"},
                            {title:"Abrir proyecto", sub:"Continúa un archivo existente", kind:"open", action:"open"}
                        ]
                        delegate: Rectangle {
                            required property var modelData
                            Layout.fillWidth: true; Layout.preferredHeight: 188
                            radius: 18; color: hover.containsMouse ? "#ffffff" : "#fbfcff"
                            border.width: 1; border.color: hover.containsMouse ? "#c7d2fe" : root.border
                            Behavior on color { ColorAnimation { duration: 120 } }
                            MouseArea {
                                id: hover; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    if (modelData.action === "a4") studio.newA4()
                                    else if (modelData.action === "open") studio.openProject()
                                    else { studio.newA4(); studio.loadBackground() }
                                }
                            }
                            Column {
                                anchors.centerIn: parent; spacing: 12
                                Rectangle { width: 58; height: 58; radius: 18; color: root.primarySoft; anchors.horizontalCenter: parent.horizontalCenter
                                    StudioIcon { anchors.centerIn: parent; kind: modelData.kind; width: 27; height: 27; stroke: root.primary }
                                }
                                Text { text: modelData.title; color: root.ink; font.pixelSize: 17; font.weight: Font.DemiBold; anchors.horizontalCenter: parent.horizontalCenter }
                                Text { text: modelData.sub; color: root.muted; font.pixelSize: 11; anchors.horizontalCenter: parent.horizontalCenter }
                            }
                        }
                    }
                }
                Text { text: "Tamaños rápidos"; color: root.ink; font.pixelSize: 13; font.weight: Font.DemiBold }
                RowLayout {
                    Layout.fillWidth: true; spacing: 9
                    Repeater {
                        model: [{n:"A4",w:2480,h:3508},{n:"A5",w:1748,h:2480},{n:"Tarjeta",w:1050,h:600},{n:"Post",w:1080,h:1080},{n:"Ticket",w:1200,h:600}]
                        delegate: Button {
                            required property var modelData
                            text: modelData.n; Layout.fillWidth: true; implicitHeight: 48
                            onClicked: studio.newDocument(modelData.w, modelData.h, "#ffffff", false)
                            contentItem: Text { text: parent.text; color: root.ink; font.pixelSize: 12; font.weight: Font.Medium; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                            background: Rectangle { radius: 12; color: parent.hovered ? root.primarySoft : "white"; border.width: 1; border.color: root.border }
                        }
                    }
                }
            }
        }

        RowLayout {
            spacing: 0
            Rectangle {
                Layout.preferredWidth: 82; Layout.fillHeight: true; color: "#ffffff"
                border.width: 1; border.color: root.border
                ColumnLayout {
                    anchors.fill: parent; anchors.topMargin: 14; anchors.bottomMargin: 14; spacing: 9
                    ModernIconButton { Layout.alignment: Qt.AlignHCenter; iconKind: "text"; tip: "Texto fijo"; onClicked: studio.addStaticText() }
                    ModernIconButton { Layout.alignment: Qt.AlignHCenter; iconKind: "variable"; tip: "Campo variable"; onClicked: studio.addVariableText(); GuideRing { objectName:"guideVariable"; visible: root.guideTarget === "variable" } }
                    ModernIconButton { Layout.alignment: Qt.AlignHCenter; iconKind: "image"; tip: "Imagen"; onClicked: studio.addImage() }
                    ModernIconButton { Layout.alignment: Qt.AlignHCenter; iconKind: "shape"; tip: "Rectángulo"; onClicked: studio.addRectangle() }
                    Item { Layout.fillHeight: true }
                    ModernIconButton { Layout.alignment: Qt.AlignHCenter; iconKind: "image"; tip: "Imagen de fondo"; onClicked: studio.loadBackground(); GuideRing { visible: root.guideTarget === "background" } }
                }
            }

            Rectangle {
                id: workspace
                Layout.fillWidth: true; Layout.fillHeight: true; color: "#eef1f6"
                GuideRing { visible: root.guideTarget === "canvas" }
                property real docScale: Math.max(0.04, Math.min((width - 150) / Math.max(1, studio.documentWidth), (height - 150) / Math.max(1, studio.documentHeight)))

                Rectangle {
                    visible: studio.selectedId !== ""
                    z: 2000; width: 232; height: 48; radius: 14
                    anchors.horizontalCenter: parent.horizontalCenter; anchors.top: parent.top; anchors.topMargin: 16
                    color: "#ffffff"; border.width: 1; border.color: root.border
                    RowLayout {
                        anchors.centerIn: parent; spacing: 3
                        ModernIconButton { iconKind:"duplicate"; tip:"Duplicar"; onClicked: studio.duplicateSelected() }
                        ModernIconButton { iconKind:"front"; tip:"Traer al frente"; onClicked: studio.bringSelectedToFront() }
                        ModernIconButton { iconKind:"back"; tip:"Enviar atrás"; onClicked: studio.sendSelectedToBack() }
                        ModernIconButton { iconKind:"lock"; tip:"Bloquear"; onClicked: studio.toggleSelectedLock() }
                        ModernIconButton { iconKind:"delete"; tip:"Eliminar"; onClicked: studio.deleteSelected() }
                    }
                }

                Rectangle {
                    id: shadow
                    width: artboard.width + 18; height: artboard.height + 18; radius: 10
                    anchors.centerIn: artboard
                    color: "#170f172a"
                }
                Item {
                    id: artboard
                    width: studio.documentWidth * workspace.docScale
                    height: studio.documentHeight * workspace.docScale
                    anchors.centerIn: parent
                    Rectangle { anchors.fill: parent; color: studio.documentTransparent ? "#ffffff" : studio.documentBackground; border.width: 1; border.color: "#d7dce5" }
                    Image { anchors.fill: parent; source: studio.backgroundSource; visible: source.toString().length > 0; fillMode: Image.Stretch; asynchronous: true }
                    Repeater {
                        model: studio.canvasModel
                        delegate: Item {
                            id: objectItem
                            required property var elementData
                            readonly property var modelData: elementData
                            objectName: "canvasElement_" + modelData.id
                            property bool showImageHandles: modelData.kind === "image" && studio.selectedId === modelData.id && !Boolean(modelData.locked)
                            property bool imageStretchPreview: false
                            property var resizePreview: null
                            x: (resizePreview ? resizePreview.x : modelData.x) * workspace.docScale
                            y: (resizePreview ? resizePreview.y : modelData.y) * workspace.docScale
                            width: Math.max(modelData.kind === "image" ? 1 : 8, (resizePreview ? resizePreview.width : modelData.width) * workspace.docScale)
                            height: Math.max(modelData.kind === "image" ? 1 : 8, (resizePreview ? resizePreview.height : modelData.height) * workspace.docScale)
                            rotation: -Number(modelData.rotation || 0); opacity: Number(modelData.opacity === undefined ? 1 : modelData.opacity); z: Number(modelData.z || 0)
                            Rectangle { anchors.fill: parent; visible: modelData.kind === "shape"; color: modelData.fillColor || "#eef2ff"; border.color: modelData.strokeColor || "#c7d2fe"; border.width: Math.max(0, Number(modelData.strokeWidth || 0)*workspace.docScale); radius: modelData.shapeType === "ellipse" ? width/2 : Math.min(20, Number(modelData.cornerRadius || 0)*workspace.docScale) }
                            Image { anchors.fill: parent; visible: modelData.kind === "image"; source: modelData.source || ""; cache: true; smooth: true; fillMode: objectItem.imageStretchPreview || modelData.fitMode === "stretch" ? Image.Stretch : (modelData.fitMode === "contain" ? Image.PreserveAspectFit : Image.PreserveAspectCrop); asynchronous: true }
                            Image { objectName: "fieldTextPreview"; anchors.fill: parent; visible: modelData.kind === "text" || modelData.kind === "variable"; source: modelData.textPreview || ""; fillMode: Image.Stretch; smooth: true; asynchronous: false }
                            Rectangle { anchors.fill: parent; color:"transparent"; border.width: studio.selectedId === modelData.id ? 2 : 0; border.color: root.primary; radius: 4 }
                            MouseArea { anchors.fill: parent; enabled: !Boolean(modelData.locked); cursorShape: enabled ? Qt.SizeAllCursor : Qt.ArrowCursor; drag.target: objectItem; onPressed: studio.selectItem(modelData.id); onReleased: { studio.moveItem(modelData.id, objectItem.x/workspace.docScale, objectItem.y/workspace.docScale); objectItem.x = Qt.binding(function(){ return (objectItem.resizePreview ? objectItem.resizePreview.x : objectItem.modelData.x)*workspace.docScale }); objectItem.y = Qt.binding(function(){ return (objectItem.resizePreview ? objectItem.resizePreview.y : objectItem.modelData.y)*workspace.docScale }) } }
                            Repeater {
                                model: objectItem.showImageHandles ? ["nw","n","ne","e","se","s","sw","w"] : []
                                delegate: Rectangle {
                                    id: imageHandle
                                    required property string modelData
                                    objectName: "imageResizeHandle_" + modelData
                                    visible: objectItem.modelData.kind === "image" && studio.selectedId === objectItem.modelData.id && !Boolean(objectItem.modelData.locked)
                                    width:12; height:12; radius:3; color:"white"; border.width:2; border.color:root.primary; z:100
                                    property int hx: modelData.indexOf("w") >= 0 ? -1 : (modelData.indexOf("e") >= 0 ? 1 : 0)
                                    property int hy: modelData.indexOf("n") >= 0 ? -1 : (modelData.indexOf("s") >= 0 ? 1 : 0)
                                    x: (hx+1)*objectItem.width/2-width/2
                                    y: (hy+1)*objectItem.height/2-height/2
                                    MouseArea {
                                        anchors.fill:parent
                                        anchors.margins:-3
                                        preventStealing:true
                                        hoverEnabled:true
                                        cursorShape: imageHandle.hx === 0 ? Qt.SizeVerCursor : (imageHandle.hy === 0 ? Qt.SizeHorCursor : (imageHandle.hx === imageHandle.hy ? Qt.SizeFDiagCursor : Qt.SizeBDiagCursor))
                                        property point origin
                                        property real scaleAtPress:1
                                        property real deltaX:0
                                        property real deltaY:0
                                        function resetPreview() {
                                            objectItem.resizePreview = null
                                            objectItem.imageStretchPreview = false
                                        }
                                        onPressed: function(m) {
                                            origin = mapToItem(artboard,m.x,m.y)
                                            scaleAtPress = workspace.docScale
                                            deltaX=0
                                            deltaY=0
                                        }
                                        onPositionChanged: function(m) {
                                            if (!pressed) return
                                            var p = mapToItem(artboard,m.x,m.y)
                                            deltaX = (p.x-origin.x)/scaleAtPress
                                            deltaY = (p.y-origin.y)/scaleAtPress
                                            var g = studio.imageResizeGeometry(objectItem.modelData.id,imageHandle.modelData,deltaX,deltaY)
                                            if (g.width === undefined) return
                                            objectItem.resizePreview = g
                                            objectItem.imageStretchPreview = imageHandle.modelData.length === 1 && (g.width !== objectItem.modelData.width || g.height !== objectItem.modelData.height)
                                        }
                                        onReleased: function(m) {
                                            var p = mapToItem(artboard,m.x,m.y)
                                            deltaX = (p.x-origin.x)/scaleAtPress
                                            deltaY = (p.y-origin.y)/scaleAtPress
                                            studio.commitImageResize(objectItem.modelData.id,imageHandle.modelData,deltaX,deltaY)
                                            resetPreview()
                                        }
                                        onCanceled: resetPreview()
                                    }
                                }
                            }
                            Rectangle { visible: modelData.kind !== "image" && studio.selectedId === modelData.id && !Boolean(modelData.locked); width: 12; height: 12; radius: 6; color: "white"; border.width: 2; border.color: root.primary; x: objectItem.width-width/2; y: objectItem.height-height/2; z: 100
                                MouseArea { anchors.fill: parent; cursorShape: Qt.SizeFDiagCursor; property real sw:0; property real sh:0; property real sx:0; property real sy:0; onPressed:function(m){sw=objectItem.width;sh=objectItem.height;sx=m.x;sy=m.y}; onPositionChanged:function(m){if(!pressed)return;objectItem.width=Math.max(24,sw+m.x-sx);objectItem.height=Math.max(24,sh+m.y-sy)}; onReleased: { studio.resizeItem(modelData.id, objectItem.width/workspace.docScale, objectItem.height/workspace.docScale); objectItem.width = Qt.binding(function(){ return Math.max(8,objectItem.modelData.width*workspace.docScale) }); objectItem.height = Qt.binding(function(){ return Math.max(8,objectItem.modelData.height*workspace.docScale) }) } }
                            }
                        }
                    }
                }
                Rectangle { anchors.left: parent.left; anchors.bottom: parent.bottom; anchors.margins: 14; width: 196; height: 32; radius: 10; color: "#f8ffffff"; border.width:1; border.color: root.border
                    Text { anchors.centerIn: parent; text: studio.documentWidth + " × " + studio.documentHeight + " px"; color: root.muted; font.pixelSize: 11 }
                }
            }

            Rectangle {
                Layout.preferredWidth: 360; Layout.fillHeight: true; color: "#ffffff"; border.width:1; border.color: root.border
                ColumnLayout {
                    anchors.fill: parent; spacing: 0
                    RowLayout { Layout.fillWidth: true; Layout.preferredHeight: 56; anchors.leftMargin: 8; anchors.rightMargin: 8
                        SoftButton { text:"Propiedades"; active: root.inspectorTab === "properties"; Layout.fillWidth:true; onClicked: root.inspectorTab="properties"; GuideRing { visible: root.guideTarget === "properties" } }
                        SoftButton { text:"Capas"; active: root.inspectorTab === "layers"; Layout.fillWidth:true; onClicked: root.inspectorTab="layers" }
                    }
                    Rectangle { Layout.fillWidth:true; height:1; color:root.border }
                    StackLayout {
                        Layout.fillWidth:true; Layout.fillHeight:true; currentIndex: root.inspectorTab === "properties" ? 0 : 1
                        ScrollView {
                            id: inspectorScroll
                            objectName: "inspectorScroll"
                            clip:true
                            contentWidth: availableWidth
                            contentHeight: inspectorContent.implicitHeight + 24
                            ScrollBar.vertical.policy: ScrollBar.AlwaysOn
                            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                            ColumnLayout {
                                id: inspectorContent
                                x:12; y:8
                                width: Math.max(0,inspectorScroll.availableWidth-32)
                                height: implicitHeight
                                spacing:12
                                Item { height:4 }
                                Text { text: studio.selectedId === "" ? "Lienzo" : (studio.selectedData.name || "Selección"); color:root.ink; font.pixelSize:20; font.weight:Font.Bold }
                                Text { visible: studio.selectedId === ""; text:"Ajustes del documento"; color:root.muted; font.pixelSize:11 }
                                Card {
                                    visible: studio.selectedId === ""; Layout.fillWidth:true; Layout.preferredHeight:152
                                    ColumnLayout { anchors.fill:parent; anchors.margins:14; spacing:8
                                        Text { text:"Tamaño"; color:root.muted; font.pixelSize:11 }
                                        Text { text:studio.documentWidth+" × "+studio.documentHeight+" px"; color:root.ink; font.pixelSize:13; font.weight:Font.Medium }
                                        Text { text:"Fondo"; color:root.muted; font.pixelSize:11 }
                                        FieldBox { Layout.fillWidth:true; text:studio.documentBackground; onEditingFinished: studio.setDocumentBackground(text) }
                                    }
                                }
                                Switch { visible: studio.selectedId === ""; text:"Transparente"; checked:studio.documentTransparent; onToggled:studio.setDocumentTransparent(checked) }
                                PrimaryButton { visible:studio.selectedId === ""; text:"Cambiar imagen de fondo"; iconKind:"image"; secondary:true; Layout.fillWidth:true; onClicked:studio.loadBackground() }

                                Rectangle { visible: studio.selectedId !== ""; implicitWidth: kindLabel.implicitWidth+18; implicitHeight:26; radius:8; color:root.primarySoft
                                    Text { id:kindLabel; anchors.centerIn:parent; text:studio.selectedData.kind === "variable" ? "CAMPO VARIABLE" : (studio.selectedData.kind === "text" ? "TEXTO FIJO" : (studio.selectedData.kind === "image" ? "IMAGEN" : "FORMA")); color:root.primary; font.pixelSize:10; font.weight:Font.DemiBold }
                                }
                                Text { visible:studio.selectedId !== ""; text:"Nombre"; color:root.muted; font.pixelSize:11 }
                                FieldBox { visible:studio.selectedId !== ""; Layout.fillWidth:true; text:studio.selectedData.name || ""; onEditingFinished:studio.setSelectedName(text); GuideRing { objectName:"guideName"; visible: root.guideTarget === "name" } }
                                Text { visible:studio.selectedData.kind === "text"; text:"Contenido"; color:root.muted; font.pixelSize:11 }
                                TextArea { visible:studio.selectedData.kind === "text"; Layout.fillWidth:true; Layout.preferredHeight:84; text:studio.selectedData.template || ""; color:root.ink; font.pixelSize:13; wrapMode:TextEdit.Wrap; background:Rectangle{radius:10;color:"#f8fafc";border.width:1;border.color:root.border}; onEditingFinished:studio.setSelectedText(text) }
                                Text { visible: studio.selectedData.kind === "text" || studio.selectedData.kind === "variable"; text:"Fuente"; color:root.muted; font.pixelSize:11 }
                                ModernSelect { objectName: "fontSelector"; visible: studio.selectedData.kind === "text" || studio.selectedData.kind === "variable"; Layout.fillWidth:true; model:studio.fontFamilies; currentIndex:find(studio.selectedData.fontFamily || ""); onActivated:studio.setSelectedFontFamily(currentText); GuideRing { visible: root.guideTarget === "font" } }
                                Text { visible: (studio.selectedData.kind === "text" || studio.selectedData.kind === "variable") && !studio.selectedData.fontAvailable; Layout.fillWidth:true; wrapMode:Text.WordWrap; text:"Fuente no instalada: " + (studio.selectedData.fontFamily || ""); color:"#b45309"; font.pixelSize:11 }
                                RowLayout { visible: studio.selectedData.kind === "text" || studio.selectedData.kind === "variable"; Layout.fillWidth:true
                                    CheckBox { text:"Negrita"; checked:Boolean(studio.selectedData.bold); onClicked:studio.setSelectedBold(checked) }
                                    CheckBox { text:"Cursiva"; checked:Boolean(studio.selectedData.italic); onClicked:studio.setSelectedItalic(checked) }
                                }
                                RowLayout { visible:studio.selectedData.kind === "text" || studio.selectedData.kind === "variable"; Layout.fillWidth:true; spacing:8
                                    ColumnLayout { Layout.fillWidth:true; Text{text:"Tamaño";color:root.muted;font.pixelSize:11}; SpinBox{from:6;to:500;editable:true;value:Number(studio.selectedData.fontSize||32);Layout.fillWidth:true;onValueModified:studio.setSelectedFontSize(value)} }
                                    ColumnLayout { Layout.fillWidth:true; Text{text:"Color";color:root.muted;font.pixelSize:11}; FieldBox{Layout.fillWidth:true;text:studio.selectedData.color||studio.selectedData.fillColor||"#000000";onEditingFinished:studio.setSelectedColor(text)} }
                                }
                                Text { visible:studio.selectedId !== ""; text:"Opacidad"; color:root.muted; font.pixelSize:11 }
                                Slider { visible:studio.selectedId !== ""; Layout.fillWidth:true; from:0;to:1;value:Number(studio.selectedData.opacity===undefined?1:studio.selectedData.opacity);onMoved:studio.setSelectedOpacity(value) }
                                Text { visible:studio.selectedId !== ""; text:"Rotación"; color:root.muted; font.pixelSize:11 }
                                SpinBox { visible:studio.selectedId !== ""; Layout.fillWidth:true; from:-360;to:360;editable:true;value:Math.round(Number(studio.selectedData.rotation||0));onValueModified:studio.setSelectedRotation(value) }
                                Item { height:10 }
                            }
                        }
                        ListView {
                            id:layersList; clip:true; model:studio.layers; spacing:6; leftMargin:10;rightMargin:10;topMargin:10;bottomMargin:10
                            delegate: Rectangle {
                                required property var modelData
                                width:layersList.width-20;height:54;radius:12;color:studio.selectedId===modelData.id?root.primarySoft:"white";border.width:1;border.color:studio.selectedId===modelData.id?"#c7d2fe":root.border
                                RowLayout { anchors.fill:parent;anchors.margins:10;spacing:9
                                    Rectangle{width:32;height:32;radius:9;color:"#f1f5f9";Text{anchors.centerIn:parent;text:modelData.kind==="variable"?"{}":(modelData.kind==="text"?"T":(modelData.kind==="image"?"I":"S"));color:root.ink;font.weight:Font.DemiBold}}
                                    Text{text:modelData.name;Layout.fillWidth:true;color:root.ink;font.pixelSize:12;elide:Text.ElideRight}
                                }
                                MouseArea{anchors.fill:parent;cursorShape:Qt.PointingHandCursor;onClicked:studio.selectItem(modelData.id)}
                            }
                        }
                    }
                }
            }
        }

        RowLayout {
            spacing:0
            Rectangle {
                Layout.fillWidth:true;Layout.fillHeight:true;color:"#f6f7fb"
                ColumnLayout {
                    anchors.fill:parent;anchors.margins:22;spacing:14
                    Text{text:"Producción";color:root.ink;font.pixelSize:30;font.weight:Font.Bold}
                    Text{text:"Conecta cada campo variable con una lista o numeración. Después genera tus archivos.";color:root.muted;font.pixelSize:13}
                    RowLayout { Layout.fillWidth:true; spacing:10
                        Repeater { model:["1  Campos variables","2  Datos","3  Exportar"]; delegate:Rectangle{required property string modelData;Layout.fillWidth:true;height:42;radius:12;color:"white";border.width:1;border.color:root.border;Text{anchors.centerIn:parent;text:modelData;color:root.ink;font.pixelSize:12;font.weight:Font.DemiBold}} }
                    }
                    SplitView {
                        Layout.fillWidth:true;Layout.fillHeight:true;orientation:Qt.Horizontal
                        ScrollView {
                            id: productionMappingsScroll
                            SplitView.fillWidth:true;SplitView.minimumWidth:560;clip:true
                            contentWidth: availableWidth
                            contentHeight: productionMappingsContent.implicitHeight + 12
                            ScrollBar.vertical.policy: ScrollBar.AsNeeded
                            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                            ColumnLayout {
                                id: productionMappingsContent
                                x:2;width:Math.max(0,productionMappingsScroll.availableWidth-16);height:implicitHeight;spacing:12
                                Repeater {
                                    model:studio.variableMappings
                                    delegate: Card {
                                        required property var modelData
                                        Layout.fillWidth:true;Layout.preferredHeight:modelData.source === "numbering" ? 250 : 164
                                        ColumnLayout { anchors.fill:parent;anchors.margins:15;spacing:8
                                            RowLayout { Layout.fillWidth:true
                                                ColumnLayout { Layout.fillWidth:true;spacing:1;Text{text:modelData.name;color:root.ink;font.pixelSize:15;font.weight:Font.DemiBold};Text{text:"Campo variable";color:root.muted;font.pixelSize:10} }
                                                ComboBox { model:["Lista / columna","Numeración automática"]; currentIndex:modelData.source === "numbering" ? 1 : 0; onActivated:studio.setVariableSource(modelData.id,index===1?"numbering":"column"); GuideRing { visible: root.guideTarget === "numbering" } }
                                            }
                                            RowLayout { visible:modelData.source !== "numbering";Layout.fillWidth:true;Text{text:"Columna";color:root.muted;font.pixelSize:11};ComboBox{Layout.fillWidth:true;model:modelData.columns;currentIndex:modelData.columns.indexOf(modelData.column);onActivated:studio.setVariableColumn(modelData.id,currentText)} }
                                            GridLayout { visible:modelData.source === "numbering";columns:4;Layout.fillWidth:true;columnSpacing:8;rowSpacing:6
                                                Text{text:"Inicio";color:root.muted;font.pixelSize:10};Text{text:"Incremento";color:root.muted;font.pixelSize:10};Text{text:"Dígitos";color:root.muted;font.pixelSize:10};Text{text:"Cantidad";color:root.muted;font.pixelSize:10}
                                                FieldBox{text:String(modelData.start);Layout.fillWidth:true;onEditingFinished:studio.setNumberSetting(modelData.id,"start",text)}
                                                FieldBox{text:String(modelData.step);Layout.fillWidth:true;onEditingFinished:studio.setNumberSetting(modelData.id,"step",text)}
                                                FieldBox{text:String(modelData.digits);Layout.fillWidth:true;onEditingFinished:studio.setNumberSetting(modelData.id,"digits",text)}
                                                FieldBox{text:String(modelData.count);Layout.fillWidth:true;onEditingFinished:studio.setNumberSetting(modelData.id,"count",text)}
                                                Text{text:"Prefijo";color:root.muted;font.pixelSize:10};Text{text:"Sufijo";color:root.muted;font.pixelSize:10};Item{};Item{}
                                                FieldBox{text:modelData.prefix;Layout.fillWidth:true;onEditingFinished:studio.setNumberSetting(modelData.id,"prefix",text)}
                                                FieldBox{text:modelData.suffix;Layout.fillWidth:true;onEditingFinished:studio.setNumberSetting(modelData.id,"suffix",text)}
                                            }
                                        }
                                    }
                                }
                                Card { visible:studio.variableMappings.length===0;Layout.fillWidth:true;Layout.preferredHeight:120;Text{anchors.centerIn:parent;width:parent.width-40;horizontalAlignment:Text.AlignHCenter;wrapMode:Text.WordWrap;text:"No hay campos variables. Vuelve a Diseño y agrega uno con el icono {}.";color:root.muted;font.pixelSize:13} }
                            }
                        }
                        Rectangle {
                            SplitView.preferredWidth:420;SplitView.minimumWidth:360;color:"white";radius:16;border.width:1;border.color:root.border
                            ColumnLayout { anchors.fill:parent;anchors.margins:16;spacing:12
                                Text{text:"Datos";color:root.ink;font.pixelSize:18;font.weight:Font.Bold}
                                Text{text:studio.dataRowCount+" filas cargadas";color:root.muted;font.pixelSize:11}
                                RowLayout {
                                    Layout.fillWidth: true
                                    ModernSelect { id: csvMode; Layout.fillWidth: true; model: ["CSV: automático", "Con encabezados", "Sin encabezados"] }
                                    ModernIconButton { iconKind:"data"; tip:"Importar CSV / Excel / TXT"; onClicked: studio.importDataMode(["auto","header","no_header"][csvMode.currentIndex]); GuideRing { visible: root.guideTarget === "import" } }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    PrimaryButton { text:"Agregar fila"; iconKind:"plus"; secondary:true; Layout.fillWidth:true; onClicked:studio.addEmptyDataRow(); GuideRing { visible: root.guideTarget === "addrow" } }
                                    PrimaryButton { text:"Limpiar filas"; iconKind:"trash"; secondary:true; Layout.fillWidth:true; enabled:studio.dataRowCount>0; onClicked:clearRowsDialog.open() }
                                }
                                Dialog {
                                    id: clearRowsDialog
                                    title: "Limpiar todas las filas"
                                    modal: true
                                    anchors.centerIn: parent
                                    standardButtons: Dialog.Yes | Dialog.No
                                    contentItem: Text { text:"Se eliminarán los datos cargados. El diseño y los campos se conservarán."; wrapMode:Text.WordWrap; width:300; color:root.ink }
                                    onAccepted: studio.clearDataRows()
                                }
                                ListView {
                                    Layout.fillWidth:true; Layout.fillHeight:true; clip:true; model:studio.dataRowCount; spacing:8
                                    delegate: Rectangle {
                                        id: dataRow
                                        required property int index
                                        width:ListView.view.width; height:rowContent.implicitHeight+20; radius:9; color:"#f8fafc"
                                        ColumnLayout {
                                            id:rowContent
                                            anchors.left:parent.left; anchors.right:parent.right; anchors.top:parent.top; anchors.margins:10
                                            spacing:5
                                            RowLayout {
                                                Layout.fillWidth:true
                                                Text { text:"Fila "+(dataRow.index+1); color:root.muted; font.pixelSize:11; Layout.fillWidth:true }
                                                ModernIconButton { iconKind:"trash"; tip:"Eliminar fila"; implicitWidth:30; implicitHeight:30; onClicked:studio.deleteDataRow(dataRow.index) }
                                            }
                                            Repeater {
                                                model:studio.dataColumns
                                                delegate: RowLayout {
                                                    required property string modelData
                                                    Layout.fillWidth:true
                                                    Text { text:modelData; color:root.muted; font.pixelSize:11; Layout.preferredWidth:85; elide:Text.ElideRight }
                                                    FieldBox {
                                                        objectName:"productionCell_"+dataRow.index+"_"+modelData
                                                        Layout.fillWidth:true
                                                        text: String((studio.dataRows[dataRow.index] || {})[modelData] || "")
                                                        placeholderText:"Escribir valor"
                                                        onTextEdited: studio.setDataCell(dataRow.index,modelData,text)
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                                Rectangle{Layout.fillWidth:true;height:1;color:root.border}
                                Text{text:"Resumen";color:root.ink;font.pixelSize:15;font.weight:Font.DemiBold}
                                Text{text:studio.productionSummary;color:root.muted;font.pixelSize:11;wrapMode:Text.WordWrap;Layout.fillWidth:true}
                                PrimaryButton{text:"Generar PDF";iconKind:"export";Layout.fillWidth:true;onClicked:studio.exportPdf(); GuideRing { visible: root.guideTarget === "pdf" } }
                                PrimaryButton{text:"Exportar imágenes";iconKind:"image";secondary:true;Layout.fillWidth:true;onClicked:studio.exportImages()}
                            }
                        }
                    }
                }
            }
        }
    }

    Connections {
        target: studio
        function onToast(message) { toastText.text = message; toastBox.visible = true; toastTimer.restart() }
    }
    Rectangle {
        id:toastBox;visible:false;z:9999;width:Math.min(420,toastText.implicitWidth+40);height:46;radius:13;color:"#111827";anchors.horizontalCenter:parent.horizontalCenter;anchors.bottom:parent.bottom;anchors.bottomMargin:24
        Text{id:toastText;anchors.centerIn:parent;color:"white";font.pixelSize:12}
    }
    Timer{id:toastTimer;interval:2600;onTriggered:toastBox.visible=false}
}
