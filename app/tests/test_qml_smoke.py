from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QSG_RHI_BACKEND", "software")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtWidgets import QApplication

from app.qml.qml_app import create_qml_engine


def test_qml_shell_loads_offscreen() -> None:
    app = QApplication.instance() or QApplication([])
    engine, bridge = create_qml_engine()
    app.processEvents()
    assert engine.rootObjects(), "Main.qml no pudo cargarse"
    root = engine.rootObjects()[0]
    assert root.property("title") == "PlantillaPro Studio"
    bridge.newA4()
    app.processEvents()
    assert bridge.mode == "design"
    root.close()


def test_image_handles_and_inspector_at_minimum_window_height():
    from PySide6.QtCore import QObject
    from app.core.models import ImageElement

    app = QApplication.instance() or QApplication([])
    engine, bridge = create_qml_engine()
    assert engine.rootObjects()
    root = engine.rootObjects()[0]
    try:
        root.resize(1180, 720)
        bridge.newA4()
        bridge.project.elements.append(ImageElement(id="photo", width=400, height=200))
        bridge.projectChanged.emit()
        bridge.selectItem("photo")
        app.processEvents()

        def visual_items(item):
            yield item
            for child in item.childItems():
                yield from visual_items(child)

        names = {item.objectName() for item in visual_items(root.contentItem())}
        assert {"imageResizeHandle_" + direction for direction in
                ("nw", "n", "ne", "e", "se", "s", "sw", "w")} <= names
        bridge.addStaticText()
        app.processEvents()
        inspector = root.findChild(QObject, "inspectorScroll")
        assert inspector is not None
        assert inspector.property("contentHeight") > 0
        assert inspector.property("contentWidth") > 0
    finally:
        root.close()


def test_canvas_keeps_image_delegate_when_resize_is_committed(tmp_path):
    from PIL import Image
    from PySide6.QtTest import QSignalSpy
    from app.core.models import ImageElement

    app = QApplication.instance() or QApplication([])
    engine, bridge = create_qml_engine()
    assert engine.rootObjects()
    root = engine.rootObjects()[0]
    try:
        bridge.newA4()
        path = tmp_path / "sample.png"
        Image.new("RGB", (400, 200), "red").save(path)
        bridge.project.elements.append(
            ImageElement(id="stable-image", path=str(path), width=400, height=200)
        )
        bridge.projectChanged.emit()
        bridge.selectItem("stable-image")
        app.processEvents()

        def find(item):
            if item.objectName() == "canvasElement_stable-image":
                return item
            for child in item.childItems():
                match = find(child)
                if match is not None:
                    return match
            return None

        before = find(root.contentItem())
        assert before is not None
        resets = QSignalSpy(bridge.canvasModel.modelReset)
        changes = QSignalSpy(bridge.canvasModel.dataChanged)
        bridge.commitImageResize("stable-image", "se", 200, 100)
        app.processEvents()
        assert resets.count() == 0
        assert changes.count() == 1
        assert find(root.contentItem()) is before
        assert bridge.project.elements[0].width == 600
    finally:
        root.close()
