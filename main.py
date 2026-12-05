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
        import json
        import time
        assistant = engine._local_assistant
        bridge.newA4()
        diagnostics = []
        try:
            if not assistant.ready:
                raise RuntimeError("Bundled assistant not ready")
            # Genuine model inference, including raw plans before the guard.
            for request, expected in (("Crea un campo llamado Fecha", "Fecha"),
                                      ("Agrega un campo con llamado numero", "numero"),
                                      ("Agregá un campo llamado Cédula", "Cédula")):
                started = time.monotonic()
                plan, raw, source = assistant._qwen.infer(request, Event())
                diagnostics.append({"request": request, "raw": raw, "guarded": plan, "source": source,
                                    "seconds": time.monotonic() - started})
                if raw["action"] != "add_field" or raw["args"].get("name") != expected:
                    raise RuntimeError(f"Raw inference wrong action/name: {raw!r}; expected {expected!r}")
                if plan["action"] != "add_field" or plan["args"]["name"] != expected:
                    raise RuntimeError(f"Real inference wrong action/name: {plan!r}; expected {expected!r}")
                assistant._request_revision = assistant._revision
                assistant._complete(plan, "", 0)
                if not assistant.canApply:
                    raise RuntimeError("Assistant proposal unavailable")
                assistant.apply()
                if not any(field.name == expected and field.is_variable() for field in bridge.project.fields):
                    raise RuntimeError("Assistant did not create the requested field")
            # Actual chat worker must use the persistent engine, not a direct exact-name route.
            assistant.submit("Cambia el tamaño de fuente a 18")
            deadline = time.monotonic() + 50
            while assistant.busy and time.monotonic() < deadline:
                app.processEvents()
                time.sleep(.02)
            if assistant.busy or not assistant.canApply or assistant._plan["action"] != "set_font_size" or assistant._plan["args"] != {"size": 18}:
                raise RuntimeError("Real QML chat inference failed: " + assistant.message)
            assistant.apply()
            if not any(field.style.font_size == 18 for field in bridge.project.fields):
                raise RuntimeError("QML chat font action did not update editor")
            count = len(bridge.project.fields)
            help_plan, help_raw, help_source = assistant._qwen.infer("¿Cómo le pongo nombre a un campo?", Event())
            diagnostics.append({"request": "¿Cómo le pongo nombre a un campo?", "raw": help_raw,
                                "guarded": help_plan, "source": help_source})
            if help_plan["action"] != "help":
                raise RuntimeError("Real help inference proposed a change")
            assistant.submit("¿Cómo le pongo nombre a un campo?")
            if assistant.canApply or assistant.guideTarget != "name" or len(bridge.project.fields) != count:
                raise RuntimeError("Help guide did not remain read-only")
            Path(sys.executable).resolve().parent.joinpath("assistant-verification.txt").write_text(
                "Bundled Qwen 0.5B: ready; real Spanish raw and guarded inference: Fecha, numero, Cédula; confirmed field created: PASS; real QML chat, read-only guide: PASS",
                encoding="utf-8")
        except Exception as exc:
            Path(sys.executable).resolve().parent.joinpath("assistant-verification.txt").write_text(str(exc), encoding="utf-8")
            return 3
        finally:
            assistant.shutdown()
            Path(sys.executable).resolve().parent.joinpath("assistant-inference-diagnostics.json").write_text(
                json.dumps(diagnostics, ensure_ascii=False, indent=2), encoding="utf-8")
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
