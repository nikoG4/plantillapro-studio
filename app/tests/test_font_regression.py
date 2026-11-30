import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QSG_RHI_BACKEND", "software")

from PIL import Image, ImageChops
from pypdf import PdfReader
from PySide6.QtWidgets import QApplication

from app.core.fonts import families, resolve
from app.core.models import FieldStyle, TextField, ExportSettings, project_from_dict, project_to_dict
from app.core.renderer import load_font
from app.core.document_renderer import render_document
from app.core.pdf_exporter import export_pdf
from app.qml.qml_app import create_qml_engine
from app.qml.text_preview import render_field_preview


def _two_families():
    choices = ("Arial", "Times New Roman") if os.name == "nt" else ("DejaVu Sans", "DejaVu Serif")
    assert all(resolve(name) for name in choices), (choices, families())
    return choices


def test_font_family_and_variant_resolve_to_real_faces():
    for name in _two_families():
        normal = load_font(FieldStyle(font_family=name), 48)
        bold = load_font(FieldStyle(font_family=name, bold=True), 48)
        italic = load_font(FieldStyle(font_family=name, italic=True), 48)
        assert normal.getname()[0] == bold.getname()[0] == italic.getname()[0] == name
        assert "bold" in bold.getname()[1].lower()
        assert any(s in italic.getname()[1].lower() for s in ("italic", "oblique"))


def test_qml_selection_preview_pdf_and_project_roundtrip(tmp_path):
    app = QApplication.instance() or QApplication([])
    engine, bridge = create_qml_engine()
    assert engine.rootObjects()
    root = engine.rootObjects()[0]
    bridge.newDocument(600, 180, "#ffffff", False)
    bridge.addStaticText()
    bridge.setSelectedText("Familia Ñandutí 123")
    bridge.moveItem(bridge.selectedId, 0, 0)
    bridge.resizeItem(bridge.selectedId, 600, 180)
    bridge.setSelectedFontSize(42)
    base = tmp_path / "base.png"
    Image.new("RGB", (600, 180), "white").save(base)
    results = []
    for name in _two_families():
        bridge.setSelectedFontFamily(name)
        app.processEvents()
        field = bridge.project.fields[0]
        assert bridge.selectedData["fontFamily"] == name
        assert bridge.selectedData["textPreview"].startswith("image://plantillatext/")
        assert project_from_dict(project_to_dict(bridge.project)).fields[0].style.font_family == name
        image = render_field_preview(field)
        expected = Image.new("RGBA", image.size, "white")
        expected.alpha_composite(image)
        document = render_document(base, [field], {})
        assert ImageChops.difference(expected.convert("RGB"), document.convert("RGB")).getbbox() is None
        pdf = tmp_path / (name + ".pdf")
        assert export_pdf(base, [field], [{}], ExportSettings(), pdf) == 1
        embedded = PdfReader(pdf).pages[0].images[0].image.convert("RGB")
        assert ImageChops.difference(embedded, document.convert("RGB")).getbbox() is None
        results.append(document.convert("RGB"))
    assert ImageChops.difference(*results).getbbox() is not None
    root.close()
    app.processEvents()
