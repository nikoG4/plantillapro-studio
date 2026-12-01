from __future__ import annotations

import copy
import uuid
from pathlib import Path

from PySide6.QtCore import QAbstractListModel, QModelIndex, Property, Qt, QUrl, Signal, Slot

from app.core.models import ShapeElement, TextField

from .studio_bridge import StudioBridge
from .text_preview import preview_key


class CanvasElementModel(QAbstractListModel):
    """Keep QML delegates and their loaded textures alive on geometry edits."""

    ElementRole = int(Qt.ItemDataRole.UserRole) + 1

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows = []

    def roleNames(self):
        return {self.ElementRole: b"elementData"}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if index.isValid() and 0 <= index.row() < len(self._rows) and role == self.ElementRole:
            return self._rows[index.row()]
        return None

    def sync(self, rows):
        if [row["id"] for row in self._rows] != [row["id"] for row in rows]:
            self.beginResetModel()
            self._rows = rows
            self.endResetModel()
            return
        for i, row in enumerate(rows):
            if self._rows[i] != row:
                self._rows[i] = row
                index = self.index(i, 0)
                self.dataChanged.emit(index, index, [self.ElementRole])


class ModernStudioBridge(StudioBridge):
    """QML-specific view properties layered over the stable StudioBridge model API."""

    backgroundChanged = Signal()

    _SHAPE_PRESETS = {
        "rectangle": {
            "name": "Rectángulo",
            "width": 620,
            "height": 300,
            "corner_radius": 0,
            "fill_color": "#eef2ff",
            "stroke_color": "#c7d2fe",
            "stroke_width": 2,
        },
        "rounded_rectangle": {
            "name": "Rectángulo redondeado",
            "width": 620,
            "height": 300,
            "corner_radius": 48,
            "fill_color": "#eef2ff",
            "stroke_color": "#c7d2fe",
            "stroke_width": 2,
        },
        "ellipse": {
            "name": "Elipse",
            "width": 520,
            "height": 340,
            "corner_radius": 0,
            "fill_color": "#dbeafe",
            "stroke_color": "#93c5fd",
            "stroke_width": 2,
        },
        "circle": {
            "name": "Círculo",
            "width": 360,
            "height": 360,
            "corner_radius": 0,
            "fill_color": "#dcfce7",
            "stroke_color": "#86efac",
            "stroke_width": 2,
        },
        "triangle": {
            "name": "Triángulo",
            "width": 480,
            "height": 420,
            "corner_radius": 0,
            "fill_color": "#fef3c7",
            "stroke_color": "#fbbf24",
            "stroke_width": 3,
        },
        "diamond": {
            "name": "Rombo",
            "width": 420,
            "height": 420,
            "corner_radius": 0,
            "fill_color": "#f3e8ff",
            "stroke_color": "#c084fc",
            "stroke_width": 3,
        },
        "line": {
            "name": "Línea",
            "width": 620,
            "height": 80,
            "corner_radius": 0,
            "fill_color": "#ffffff",
            "stroke_color": "#475569",
            "stroke_width": 8,
        },
    }

    def __init__(self) -> None:
        super().__init__()
        self._text_previews = {}
        self._canvas_model = CanvasElementModel(self)
        self.projectChanged.connect(self._prune_text_previews)
        self.projectChanged.connect(self._sync_canvas_model)
        self._sync_canvas_model()
        # PySide6 can crash when a subclass Property uses an inherited Signal descriptor
        # directly as its notify signal. Mirror project changes through a local signal.
        self.projectChanged.connect(self.backgroundChanged.emit)

    @Property(QAbstractListModel, constant=True)
    def canvasModel(self):
        return self._canvas_model

    def _sync_canvas_model(self):
        self._canvas_model.sync(self.elements)

    def _prune_text_previews(self):
        ids = {field.id for field in self.project.fields}
        self._text_previews = {key: value for key, value in self._text_previews.items() if key in ids}

    def _item_dict(self, item):
        result = super()._item_dict(item)
        if isinstance(item, TextField):
            key = preview_key(item)
            previous = self._text_previews.get(item.id)
            if not previous or previous[0] != key:
                self._text_previews[item.id] = (key, copy.deepcopy(item))
            result["textPreview"] = f"image://plantillatext/{item.id}/{key}"
        return result

    def _background_source(self) -> str:
        path = (self.project.image_path or "").strip()
        if not path:
            return ""
        candidate = Path(path)
        if not candidate.exists():
            return ""
        return QUrl.fromLocalFile(str(candidate.resolve())).toString()

    backgroundSource = Property(str, _background_source, notify=backgroundChanged)

    @Slot(str)
    def previewSelectedText(self, text: str) -> None:
        """Update static text while typing without rebuilding the whole inspector."""
        item = self._find_item(self._selected_id)
        if isinstance(item, TextField) and not item.is_variable() and item.template != text:
            item.template = text
            # The canvas listens to projectChanged. Avoid selectionChanged here so the
            # TextArea keeps focus/cursor position during continuous typing.
            self.projectChanged.emit()

    @Slot(str)
    def addShape(self, shape_type: str) -> None:
        preset = self._SHAPE_PRESETS.get(shape_type)
        if preset is None:
            return
        width = int(preset["width"])
        height = int(preset["height"])
        shape = ShapeElement(
            id=str(uuid.uuid4()),
            name=str(preset["name"]),
            shape_type=shape_type,
            x=max(20, (self.documentWidth - width) // 2),
            y=max(20, (self.documentHeight - height) // 2),
            width=width,
            height=height,
            corner_radius=int(preset["corner_radius"]),
            fill_color=str(preset["fill_color"]),
            stroke_color=str(preset["stroke_color"]),
            stroke_width=int(preset["stroke_width"]),
            z_index=self._next_z(),
        )
        self.project.elements.append(shape)
        self._select_and_emit(shape.id)

    @Slot(str, float, float)
    def resizeItem(self, item_id: str, width: float, height: float) -> None:
        item = self._find_item(item_id)
        if isinstance(item, ShapeElement) and item.shape_type == "circle":
            size = max(20.0, max(width, height))
            super().resizeItem(item_id, size, size)
            return
        super().resizeItem(item_id, width, height)
