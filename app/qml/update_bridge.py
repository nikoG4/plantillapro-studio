from __future__ import annotations

import threading
from PySide6.QtCore import QObject, Property, QSettings, Signal, Slot, QUrl
from PySide6.QtGui import QDesktopServices
from app.core.updates import VERSION, check


class UpdateBridge(QObject):
    changed = Signal()
    completed = Signal(int, object, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.settings = QSettings("PlantillaPro", "Updates")
        self._channel = self.settings.value("channel", "stable", type=str)
        if self._channel not in {"stable", "beta"}:
            self._channel = "stable"
        self._busy = False
        self._result = None
        self._request = 0
        self._status = "Selecciona un canal y busca versiones."
        self.completed.connect(self._finish)

    @Property(str, constant=True)
    def version(self):
        return VERSION

    @Property(str, notify=changed)
    def channel(self):
        return self._channel

    @Property(bool, notify=changed)
    def busy(self):
        return self._busy

    @Property(str, notify=changed)
    def status(self):
        return self._status

    @Property(bool, notify=changed)
    def available(self):
        return self._result is not None

    @Slot(str)
    def setChannel(self, channel):
        if channel not in {"stable", "beta"} or channel == self._channel:
            return
        self._channel = channel
        self.settings.setValue("channel", channel)
        self.settings.sync()
        self._request += 1
        self._busy = False
        self._result = None
        self._status = "Canal guardado. Busca versiones."
        self.changed.emit()

    @Slot()
    def checkNow(self):
        if self._busy:
            return
        self._request += 1
        request, channel = self._request, self._channel
        self._busy = True
        self._result = None
        self._status = "Consultando GitHub…"
        self.changed.emit()
        def work():
            try:
                result, error = check(channel), ""
            except Exception:
                result, error = None, "No se pudo consultar GitHub. Intenta nuevamente."
            try:
                self.completed.emit(request, result, error)
            except RuntimeError:
                pass
        threading.Thread(target=work, daemon=True).start()

    @Slot(int, object, str)
    def _finish(self, request, result, error):
        if request != self._request:
            return
        self._busy = False
        self._result = result
        self._status = error or (f"Disponible: {result['tag']}" if result else "No hay instalador publicado para este canal.")
        if result and result["tag"] == "v" + VERSION:
            self._status += " (versión instalada)"
        self.changed.emit()

    @Slot()
    def download(self):
        if self._result:
            QDesktopServices.openUrl(QUrl(self._result["url"]))

    @Slot()
    def checksum(self):
        if self._result:
            QDesktopServices.openUrl(QUrl(self._result["checksum"]))
