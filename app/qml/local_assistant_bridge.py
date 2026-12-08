from __future__ import annotations

import copy
import os
import sys
import threading
import time
from pathlib import Path

from PIL.ImageQt import ImageQt
from PySide6.QtCore import QObject, Property, QSettings, Signal, Slot, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QFileDialog, QLabel, QVBoxLayout, QApplication

from app.core.document_base import document_base_path
from app.core.document_renderer import render_document
from app.core.local_assistant import MUTATIONS, parse_plan
from app.core.assistant_qwen import QwenAssistant
from app.core.assistant_help import HELP, help_topic, exact_plan, is_question
from app.core import assistant_editor_actions as editor_actions
from app.core import assistant_certificate as certificate
import json
from app.core.models import TextField
from app.core.production import build_production_rows, production_errors


class LocalAssistant(QObject):
    changed = Signal()
    _finished = Signal(object, str, float)

    def __init__(self, studio, parent=None):
        super().__init__(parent)
        self.studio = studio
        self.settings = QSettings("PlantillaPro", "LocalAssistant")
        root = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
        if getattr(sys, "frozen", False) and os.environ.get("PLANTILLAPRO_INSTALL_ROOT"):
            root = Path(os.environ["PLANTILLAPRO_INSTALL_ROOT"])
        default_exe = root / "trazalio" / "engine" / ("llama-server.exe" if os.name == "nt" else "llama-server")
        default_model = root / "trazalio" / "models" / "qwen2.5-0.5b-instruct-q4_k_m.gguf"

        def configured_path(env, key, default):
            # Installed builds always prefer the bundled, verified runtime.
            if getattr(sys, "frozen", False):
                return str(default)
            explicit = os.environ.get(env)
            if explicit:
                return explicit
            saved = self.settings.value(key, "", type=str)
            if saved and Path(saved).is_file():
                return saved
            return str(default) if default.is_file() or not saved else saved

        self._exe = configured_path("PLANTILLAPRO_QWEN_EXE", "qwen_exe", default_exe)
        self._model = configured_path("PLANTILLAPRO_QWEN_MODEL", "qwen_model", default_model)
        self._threads = max(1, min(2, os.cpu_count() or 1))
        self._qwen = QwenAssistant(self._exe, self._model, self._threads)
        self._busy = False
        self._message = "¡Hola! Soy Trazalio. Puedo ayudarte a diseñar, explicarte cómo usar PlantillaPro y mostrarte dónde hacer clic."
        self._messages = [{"role": "assistant", "text": self._message}]
        self._guide = ""
        self._question = False
        self._last_request = ""
        self._plan = None
        self._revision = 0
        self._request_revision = 0
        self._names_pending = None
        self._cancel = threading.Event()
        self._worker = None
        self._preview = None
        self._finished.connect(self._complete, Qt.ConnectionType.QueuedConnection)
        studio.projectChanged.connect(self._invalidate)
        studio.dataValuesChanged.connect(self._invalidate)
        studio.selectionChanged.connect(self._invalidate)
        studio.modeChanged.connect(self._invalidate)
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.shutdown)

    def _invalidate(self):
        self._revision += 1
        if self._names_pending is not None:
            self._names_pending = None
            self._message = "El certificado cambió. Volvé a pedir la carga de nombres."
            self._append("assistant", self._message)
            self.changed.emit()
        if self._plan is not None:
            self._plan = None
            self._message = "El editor cambió. Volvé a pedir la acción."
            self._append("assistant", self._message)
            self.changed.emit()
        elif self._guide:
            self.changed.emit()

    def _append(self, role, text):
        self._messages = (self._messages + [{"role": role, "text": str(text)}])[-80:]

    @Property("QVariantList", notify=changed)
    def messages(self):
        return self._messages

    @Property(str, notify=changed)
    def guideTarget(self):
        guide = self._guide
        mode = self.studio.mode
        if not guide:
            return ""
        if mode == "welcome":
            return "new"
        if guide in ("variable", "name", "font", "background"):
            if mode != "design":
                return "design"
            if guide in ("name", "font") and not self.studio.selectedId:
                return "canvas" if self.studio.project.fields else "variable"
        if guide in ("import", "addrow", "numbering", "pdf") and mode != "production":
            return "production"
        return guide

    @Slot()
    def clearGuide(self):
        self._guide = ""
        self.changed.emit()

    @Slot()
    def resetChat(self):
        if self._busy:
            return
        self._plan = None
        self._names_pending = None
        self._guide = ""
        self._messages = [{"role": "assistant", "text": "¿En qué te puedo ayudar?"}]
        self.changed.emit()

    @Property(bool, notify=changed)
    def busy(self):
        return self._busy

    @Property(bool, notify=changed)
    def ready(self):
        return Path(self._exe).is_file() and Path(self._model).is_file() and self._model.lower().endswith(".gguf")

    @Property(str, notify=changed)
    def message(self):
        return self._message

    @Property(str, notify=changed)
    def configSummary(self):
        return (Path(self._exe).name if self._exe else "Sin motor") + " · " + (Path(self._model).name if self._model else "Sin modelo")

    @Property(int, notify=changed)
    def threads(self):
        return self._threads

    @Property(bool, notify=changed)
    def canApply(self):
        return self._plan is not None and not self._busy

    def _reset_runtime(self):
        self._qwen.close()
        self._qwen = QwenAssistant(self._exe, self._model, self._threads)

    @Slot(int)
    def setThreads(self, value):
        if not self._busy:
            self._threads = max(1, min(2, value, os.cpu_count() or 1))
            self._reset_runtime()
            self.settings.setValue("threads", self._threads)
            self.changed.emit()

    @Slot()
    def chooseEngine(self):
        if self._busy or getattr(sys, "frozen", False):
            return
        path, _ = QFileDialog.getOpenFileName(None, "Seleccionar llama-server de desarrollo", self._exe)
        if path:
            self._exe = path
            self.settings.setValue("qwen_exe", path)
            self._reset_runtime()
            self.changed.emit()

    @Slot()
    def chooseModel(self):
        if self._busy or getattr(sys, "frozen", False):
            return
        path, _ = QFileDialog.getOpenFileName(None, "Seleccionar modelo Qwen verificado", self._model, "Modelo GGUF (*.gguf)")
        if path:
            self._model = path
            self.settings.setValue("qwen_model", path)
            self._reset_runtime()
            self.changed.emit()

    def _context(self):
        studio = self.studio
        selected = studio.selectedData
        # No student names, rows, document contents, file paths or image data.
        return {
            "mode": studio.mode, "dimensions": [studio.documentWidth, studio.documentHeight],
            "field_names": [f.name[:40] for f in studio.project.fields[:10]],
            "field_count": len(studio.project.fields),
            "selected": {k: selected[k] for k in ("kind", "name", "fontSize", "locked") if k in selected},
            "data_row_count": studio.dataRowCount, "columns": [str(c)[:40] for c in studio.dataColumns[:10]],
            "production_warnings": production_errors(studio.project.fields[:10], studio.project.data)[:4],
        }

    @Slot(str)
    def submit(self, request):
        if self._busy:
            return
        request = request.strip()
        batch = certificate.parse_request(request)
        if self._names_pending is not None or batch is not None:
            self._submit_names(request, batch)
            return
        if not request or len(request) > 600:
            self._message = "Escribí una solicitud de hasta 600 caracteres."
            self.changed.emit()
            return
        self._plan = None
        self._guide = ""
        self._question = is_question(request)
        self._last_request = request
        self._append("user", request)
        self._request_revision = self._revision
        self._cancel = threading.Event()
        topic = help_topic(request)
        if topic:
            self._message, self._guide = HELP[topic]
            self._append("assistant", self._message)
            self.changed.emit()
            return
        direct = exact_plan(request)
        if direct:
            self._complete(parse_plan(json.dumps(direct)), "", 0)
            return
        local = editor_actions.editor_plan(request)
        if local:
            try:
                editor_actions.validate(self.studio, local)
                self._complete(local, "", 0)
            except ValueError as exc:
                self._message = str(exc)
                self._append("assistant", self._message)
                self.changed.emit()
            return
        if not self.ready:
            self._message = "El motor local no está disponible. Reinstalá la beta completa; la ayuda integrada sigue funcionando."
            self._append("assistant", self._message)
            self.changed.emit()
            return
        try:
            self._context()  # Preserve validation of the editor snapshot; compact prompt is single-turn.
        except Exception:
            self._message = "No se pudo preparar el contexto del editor. Revisá el documento y volvé a intentar."
            self._append("assistant", self._message)
            self.changed.emit()
            return
        self._request_revision = self._revision
        self._cancel = threading.Event()
        self._busy = True
        self._message = "Procesando localmente… Podés continuar trabajando."
        candidate, cancel = self._qwen, self._cancel
        self.changed.emit()

        def work():
            started = time.monotonic()
            try:
                result, _, _ = candidate.infer(request, cancel)
                self._finished.emit(result, "", time.monotonic() - started)
            except Exception as exc:
                self._finished.emit(None, str(exc), time.monotonic() - started)

        self._worker = threading.Thread(target=work, name="PlantillaPro-Qwen", daemon=True)
        try:
            self._worker.start()
        except RuntimeError:
            self._worker = None
            self._busy = False
            self._message = "No se pudo iniciar la inferencia. Volvé a intentar."
            self._append("assistant", self._message)
            self.changed.emit()

    def _submit_names(self, request, batch):
        payload = batch["payload"] if batch is not None else None
        numbering = batch["numbering"] if batch is not None else bool(self._names_pending and self._names_pending["numbering"])
        settings = batch.get("settings", {}) if batch is not None else (self._names_pending or {}).get("settings", {})
        self._plan = None
        self._guide = ""
        self._question = False
        self._request_revision = self._revision
        self._cancel = threading.Event()
        # Never pass literal names to the model or retain them in the chat log.
        self._append("user", "Lista de nombres para el certificado" if payload or self._names_pending is not None else request[:600])
        if request.casefold().strip() in ("cancelar", "cancela", "no", "olvidalo", "olvídalo"):
            self._names_pending = None
            self._message = "Carga de nombres cancelada."
        elif self.studio.mode == "welcome":
            self._names_pending = None
            self._message = "Abrí primero el certificado que querés personalizar."
        elif batch is not None and batch["unsupported_settings"]:
            self._names_pending = None
            self._message = "Primero prepará la lista con numeración automática; después podrás ajustar inicio, incremento, dígitos, prefijo y sufijo en Producción. No modifiqué el documento."
        elif payload == "":
            self._names_pending = {"revision": self._revision, "numbering": numbering, "settings": settings}
            self._message = certificate.ask_names(numbering)
            if settings:
                labels = {"number_start": "inicio", "number_step": "incremento", "number_digits": "dígitos"}
                self._message += " Configuración solicitada: " + ", ".join(f"{labels[k]} {v}" for k, v in settings.items()) + "."
        else:
            try:
                names = certificate.parse_names(request if payload is None else payload)
                plan = certificate.prepare(self.studio, names, numbering, settings)
            except ValueError as exc:
                self._names_pending = {"revision": self._revision, "numbering": numbering, "settings": settings}
                self._message = str(exc) + " Podés cancelar escribiendo «cancelar»."
            else:
                self._names_pending = None
                self._complete(plan, "", 0)
                return
        self._append("assistant", self._message)
        self.changed.emit()

    @Slot()
    def cancel(self):
        if self._busy:
            self._cancel.set()
            self._message = "Cancelando…"
        else:
            self._plan = None
            self._names_pending = None
            self._message = "Solicitud descartada."
            self._append("assistant", self._message)
        self.changed.emit()

    @Slot()
    def shutdown(self):
        self._cancel.set()
        if self._worker and self._worker.is_alive():
            self._worker.join(2)
        self._qwen.close()

    @Slot(object, str, float)
    def _complete(self, plan, error, elapsed):
        self._busy = False
        self._plan = None
        if self._cancel.is_set():
            self._message = "Solicitud cancelada."
        elif error:
            self._message = "No se pudo interpretar la solicitud: " + error[:350]
        elif self._revision != self._request_revision:
            self._message = "El editor cambió durante la inferencia. Volvé a pedir la acción."
        elif self._question and plan["action"] not in ("help", "recommend"):
            self._message = "Puedo explicarte cómo hacerlo. Decime qué parte del editor querés aprender; no se realizó ninguna acción."
        elif plan["action"] in ("help", "recommend"):
            self._message = plan["message"]
            if plan["action"] == "recommend":
                warnings = production_errors(self.studio.project.fields, self.studio.project.data)
                if warnings:
                    self._message += "\n\nComprobaciones del editor:\n" + "\n".join(warnings[:5])

        else:
            self._plan = plan
            self._message = "Acción propuesta: " + self._describe(plan) + ". Confirmá para aplicar."
        self._append("assistant", self._message)
        self.changed.emit()

    def _describe(self, plan):
        action, args = plan["action"], plan["args"]
        labels = {
            "add_field": "Crear campo variable", "add_text": "Crear texto fijo",
            "rename_field": "Renombrar campo seleccionado", "set_font_size": "Cambiar tamaño de fuente",
            "set_color": "Cambiar color", "center_field": "Centrar campo en la página",
            "preview": "Mostrar vista previa", "production": "Abrir Producción",
        }
        if action == "certificate_names":
            return certificate.describe(plan)
        if action in editor_actions.LABELS:
            label = editor_actions.LABELS[action]
            if action == "fit_image":
                return label + " (" + {"contain": "conservar proporciones", "cover": "rellenar recortando", "stretch": "estirar"}[args["mode"]] + ")"
            if action in ("bold", "italic"):
                return ("Aplicar" if args["enabled"] else "Quitar") + (" negrita" if action == "bold" else " cursiva")
            if action == "rotate_item":
                return label + f": {args['degrees']}°"
            if action == "opacity_item":
                return label + f": {args['percent']}%"
            if action == "add_rows":
                return label + f": {args['count']}"
            if action == "add_shape":
                return label + ": " + next(name for name, kind in editor_actions.SHAPES.items() if kind == args["shape"])
            return label
        return labels[action] + (": " + ", ".join(str(v) for v in args.values()) if args else "")

    @Slot()
    def apply(self):
        plan = self._plan
        if not plan or self._busy or self._revision != self._request_revision:
            return
        self._plan = None
        try:
            self._execute(plan)
            if plan["action"] == "certificate_names":
                self._message = "Lista cargada en Producción. " + ("El campo Nombre está seleccionado en una posición provisional; arrastralo al lugar correcto del documento." if not plan["args"]["field_id"] else "Conservé la ubicación del campo Nombre existente.")
                if plan["args"]["numbering"]:
                    self._message += (" Conservé la numeración existente." if plan["args"]["number_id"] else " Creé Número con numeración automática; ajustá también su posición provisional.")
                self._message += " Revisá los datos en Producción antes de generar las copias."
            else:
                self._message = "Acción realizada: " + self._describe(plan)
        except Exception as exc:
            self._message = "No se pudo aplicar: " + str(exc)
        self._append("assistant", self._message)
        self.changed.emit()

    def _execute(self, plan):
        action, args = plan["action"], plan["args"]
        studio = self.studio
        if studio.mode == "welcome":
            raise ValueError("Abrí o creá un documento primero.")
        if action == "certificate_names":
            certificate.execute(studio, plan)
            self._guide = "canvas"
            return
        if action in editor_actions.LABELS:
            editor_actions.execute(studio, plan, self._last_request)
            return
        if action == "preview":
            self._show_preview()
            return
        if action == "production":
            studio.setMode("production")
            return
        if action not in MUTATIONS:
            raise ValueError("Acción no permitida.")
        item = studio._find_item(studio.selectedId)
        if action not in ("add_field", "add_text"):
            if not isinstance(item, TextField) or item.locked:
                raise ValueError("Seleccioná un campo de texto desbloqueado.")
        if action in ("add_field", "rename_field"):
            key = studio._safe_key(args["name"])
            if action == "add_field" or item.is_variable():
                if any(f.is_variable() and f.variable_key() == key and (action == "add_field" or f.id != item.id)
                       for f in studio.project.fields):
                    raise ValueError("Ya existe un campo variable con ese nombre.")
            if action == "add_field":
                studio.addVariableText()
                item = studio._find_item(studio.selectedId)
            studio.setSelectedName(args["name"])
            if item.is_variable():
                # Preserve a valid old mapping when renaming, otherwise use the new key.
                if action == "add_field" or item.source_column not in studio.dataColumns:
                    item.source_column = item.variable_key()
                studio.projectChanged.emit()
            if action == "add_field":
                self._fit_new_field(item)
        elif action == "add_text":
            studio.addStaticText()
            studio.setSelectedText(args["text"])
            self._fit_new_field(studio._find_item(studio.selectedId))
        elif action == "set_font_size":
            studio.setSelectedFontSize(args["size"])
        elif action == "set_color":
            studio.setSelectedColor(args["color"])
        elif action == "center_field":
            studio.moveItem(item.id, (studio.documentWidth - item.width) / 2,
                            (studio.documentHeight - item.height) / 2)

    def _fit_new_field(self, item):
        studio = self.studio
        studio.resizeItem(item.id, min(item.width, studio.documentWidth), min(item.height, studio.documentHeight))
        studio.moveItem(item.id, max(0, min(item.x, studio.documentWidth - item.width)),
                        max(0, min(item.y, studio.documentHeight - item.height)))

    def _show_preview(self):
        project = self.studio.project
        width, height = project.document_size()
        if width * height > 15_000_000:
            raise ValueError("Vista previa experimental limitada a 15 megapíxeles.")
        fields = copy.deepcopy(project.fields)
        for field in fields:
            field.number_count = 1
        rows = build_production_rows(fields, project.data[:1])
        row = rows[0]
        for field in fields:
            if field.is_variable() and not row.get(field.variable_key()):
                row[field.variable_key()] = "[" + field.name + "]"
        image = render_document(document_base_path(project), fields, row, project.elements)
        image.thumbnail((1050, 700))
        if self._preview is not None:
            self._preview.close()
        dialog = QDialog()
        dialog.setWindowTitle("Trazalio · Vista previa de un documento")
        layout = QVBoxLayout(dialog)
        info = QLabel("Primera fila disponible; campos sin datos aparecen entre corchetes. No imprime ni exporta.")
        info.setWordWrap(True)
        layout.addWidget(info)
        label = QLabel()
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setPixmap(QPixmap.fromImage(ImageQt(image.convert("RGBA"))))
        layout.addWidget(label)
        self._preview = dialog
        dialog.show()
