"""Qt Quick artboard text images rendered using the same Pillow routine as PDF."""
from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import asdict
from math import sqrt

from PIL import Image
from PySide6.QtGui import QImage
from PySide6.QtQuick import QQuickImageProvider

from app.core.renderer import _draw_field


def preview_key(field):
    payload = json.dumps(asdict(field), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def render_field_preview(field):
    local = copy.deepcopy(field)
    local.x = local.y = 0
    local.style.rotation = 0  # QML applies rotation to the containing item.
    local.opacity = 1        # QML applies object opacity.
    if local.is_variable():
        local.template = local.name
        local.text_mode = "static"
    w, h = max(1, local.width), max(1, local.height)
    scale = min(1, 4096 / max(w, h), sqrt(8_000_000 / (w * h)))
    local.width, local.height = max(1, round(w * scale)), max(1, round(h * scale))
    for key in ("font_size", "min_font_size", "padding"):
        setattr(local.style, key, max(0 if key == "padding" else 1, round(getattr(local.style, key) * scale)))
    image = Image.new("RGBA", (local.width, local.height), (0, 0, 0, 0))
    _draw_field(image, local, {})
    return image


class TextPreviewProvider(QQuickImageProvider):
    def __init__(self, bridge):
        super().__init__(QQuickImageProvider.ImageType.Image)
        self.bridge = bridge

    def requestImage(self, identifier, size, requestedSize):
        field_id, _, key = identifier.partition("/")
        entry = self.bridge._text_previews.get(field_id)
        if not entry or entry[0] != key:
            return QImage()
        image = render_field_preview(entry[1])
        result = QImage(image.tobytes(), image.width, image.height, image.width * 4, QImage.Format.Format_RGBA8888).copy()
        size.setWidth(result.width())
        size.setHeight(result.height())
        return result
