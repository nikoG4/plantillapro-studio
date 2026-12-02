from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _classic_requested() -> bool:
    return "--classic" in sys.argv or os.environ.get("PLANTILLAPRO_CLASSIC") == "1"


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("PlantillaPro Studio")
    from app.core.updates import VERSION
    app.setApplicationVersion(VERSION)
    app.setOrganizationName("PlantillaPro")

    icon_path = ROOT / "assets" / "plantillapro_logo.ico"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    if _classic_requested():
        from app.ui.refined_studio_main_window import RefinedStudioMainWindow
        window = RefinedStudioMainWindow()
        window.show()
        return app.exec()

    from app.qml.qml_app import create_qml_engine
    engine, bridge = create_qml_engine()
    # Keep Python-owned QML objects alive for the lifetime of the application.
    app._plantillapro_engine = engine  # type: ignore[attr-defined]
    app._plantillapro_bridge = bridge  # type: ignore[attr-defined]
    if not engine.rootObjects():
        print("No se pudo cargar la interfaz QML. Usa --classic para abrir la interfaz anterior.", file=sys.stderr)
        return 2
    if "--assistant-smoke-test" in sys.argv:
        from threading import Event
        from app.core.local_assistant import build_prompt, run_local
        from app.qml.local_assistant_bridge import LocalAssistant
        assistant = engine._local_assistant
        bridge.newA4()
        try:
            if not assistant.ready:
                raise RuntimeError("Bundled assistant not ready")
            plan = run_local(assistant._exe, assistant._model,
                             build_prompt("Agrega un campo Alumno", assistant._context()), 2, Event(), timeout=180,
                             diagnostic_path=Path(sys.executable).resolve().parent / "assistant-inference-diagnostics.json")
            if plan["action"] != "add_field":
                raise RuntimeError(f"Unexpected real inference action: {plan['action']}")
            assistant._request_revision = assistant._revision
            assistant._complete(plan, "", 0)
            if not assistant.canApply:
                raise RuntimeError("Assistant proposal unavailable")
            assistant.apply()
            if len(bridge.project.fields) != 1 or not bridge.project.fields[0].is_variable():
                raise RuntimeError("Assistant did not create a variable field")
            Path(sys.executable).resolve().parent.joinpath("assistant-verification.txt").write_text(
                "Bundled BitNet: ready; real Spanish inference: valid add_field; confirmed field created: PASS",
                encoding="utf-8")
        except Exception as exc:
            Path(sys.executable).resolve().parent.joinpath("assistant-verification.txt").write_text(str(exc), encoding="utf-8")
            return 3
        for window in engine.rootObjects():
            window.close()
        return 0
    if "--installer-smoke-test" in sys.argv:
        app.processEvents()
        for root in engine.rootObjects():
            root.close()
        return 0
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
