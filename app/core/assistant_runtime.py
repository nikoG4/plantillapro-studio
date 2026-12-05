"""Candidate persistent CPU runtime. No production routing until acceptance tests pass."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
from threading import Event, Lock, Thread
import time
import urllib.request

from app.core.assistant_memory import MemoryPolicy

MODEL_SHA256 = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"


def available_memory():
    import psutil
    memory = psutil.virtual_memory()
    return memory.available, memory.total


def _check(cancel, deadline):
    if cancel.is_set():
        raise InterruptedError("Cancelado.")
    if time.monotonic() >= deadline:
        raise TimeoutError("El motor local superó el tiempo permitido.")


class _Cancellation:
    def __init__(self, *events):
        self.events = events

    def is_set(self):
        return any(event.is_set() for event in self.events)


class LlamaServer:
    """One authenticated loopback process; never contacts an external server."""

    def __init__(self, executable, model, *, model_sha256=MODEL_SHA256, threads=2):
        self.exe = Path(executable).expanduser().resolve()
        self.model = Path(model).expanduser().resolve()
        self.model_sha256 = model_sha256
        self.threads = max(1, min(2, int(threads), os.cpu_count() or 1))
        self.process = None
        self.base = None
        self.key = secrets.token_urlsafe(32)
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _json(self, path, data=None, timeout=2):
        body = None if data is None else json.dumps(data, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            self.base + path, data=body,
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.key},
        )
        with self.opener.open(req, timeout=timeout) as response:
            raw = response.read(65537)
        if len(raw) > 65536:
            raise ValueError("Respuesta del motor demasiado larga.")
        return json.loads(raw)

    def start(self, cancel, deadline):
        if os.name == "nt":
            import ctypes
            if not ctypes.windll.kernel32.IsProcessorFeaturePresent(40):  # PF_AVX2_INSTRUCTIONS_AVAILABLE
                raise RuntimeError("Trazalio requiere una CPU con AVX2.")
        if not self.exe.is_file() or not self.model.is_file() or self.model.suffix.lower() != ".gguf":
            raise ValueError("Motor llama.cpp o modelo GGUF no disponible.")
        digest = hashlib.sha256()
        with self.model.open("rb") as f:
            while chunk := f.read(1024 * 1024):
                _check(cancel, deadline)
                digest.update(chunk)
        if digest.hexdigest() != self.model_sha256:
            raise ValueError("SHA-256 del modelo no coincide.")
        _check(cancel, deadline)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.base = f"http://127.0.0.1:{port}"
        command = [str(self.exe), "-m", str(self.model), "--host", "127.0.0.1",
                   "--port", str(port), "--api-key", self.key, "-t", str(self.threads),
                   "-tb", str(self.threads), "-c", "1024", "-np", "1", "-ngl", "0"]
        options = {}
        if os.name == "nt":
            options["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
        self.process = subprocess.Popen(
            command, cwd=str(self.exe.parent), stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, shell=False, **options
        )
        try:
            if os.name != "nt":
                os.setpriority(os.PRIO_PROCESS, self.process.pid, 10)
            while True:
                _check(cancel, deadline)
                if self.process.poll() is not None:
                    raise RuntimeError(f"llama.cpp terminó al iniciar: {self.process.returncode}.")
                try:
                    if self._json("/health", timeout=.25).get("status") == "ok":
                        _check(cancel, deadline)
                        if self.process.poll() is None:
                            return
                except (OSError, ValueError):
                    pass
                time.sleep(.10)
        except BaseException:
            self.close()
            raise

    def complete(self, prompt, grammar, cancel, deadline):
        _check(cancel, deadline)
        if self.process is None or self.process.poll() is not None:
            raise RuntimeError("Motor local no disponible.")
        # urllib blocks while receiving a response. The caller polls cancellation
        # and kills this specific process on timeout; the worker is bounded too.
        done = Event()
        result = {}
        payload = {"prompt": prompt, "grammar": grammar, "n_predict": 96,
                   "temperature": 0, "seed": 42, "cache_prompt": False, "stream": False}

        def request():
            try:
                result["content"] = self._json(
                    "/completion", payload, timeout=max(.1, deadline - time.monotonic())
                )["content"]
            except Exception as exc:
                result["error"] = exc
            finally:
                done.set()

        worker = Thread(target=request, name="trazalio-http", daemon=True)
        worker.start()
        while not done.wait(.05):
            _check(cancel, deadline)
        _check(cancel, deadline)
        if "error" in result:
            raise result["error"]
        if not isinstance(result.get("content"), str):
            raise ValueError("Respuesta del motor inválida.")
        return result["content"]

    def close(self):
        process = self.process
        if process is not None:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=2)
            self.process = None


class PersistentRuntime:
    """Serializes requests and unloads idle processes under memory pressure."""

    def __init__(self, factory, *, memory=available_memory, clock=time.monotonic,
                 monitor_interval=10, startup_timeout=25, inference_timeout=20):
        self._factory = factory
        self._memory = memory
        self._clock = clock
        self._interval = monitor_interval
        self._startup_timeout = startup_timeout
        self._inference_timeout = inference_timeout
        self._policy = MemoryPolicy()
        self._server = None
        self._last_used = clock()
        self._lock = Lock()
        self._stop = Event()
        self._monitor = None

    def _unload(self):
        if self._server is not None:
            self._server.close()
            self._server = None

    def _sample_locked(self):
        if self._server is None:
            return False
        try:
            available, total = self._memory()
            self._policy.sample(available, total)
        except (OSError, ValueError):
            # Memory measurement failure is not permission to keep a model idle.
            self._unload()
            return True
        if self._policy.should_unload(idle_seconds=max(0, self._clock() - self._last_used), busy=False):
            self._unload()
            return True
        return False

    def poll_memory(self):
        # Never unload while a request holds the lock.
        if not self._lock.acquire(blocking=False):
            return False
        try:
            return self._sample_locked()
        finally:
            self._lock.release()

    def _watch(self):
        while not self._stop.wait(self._interval):
            self.poll_memory()

    def complete(self, prompt, grammar, cancel):
        if not self._lock.acquire(blocking=False):
            raise RuntimeError("Ya hay una solicitud en curso.")
        token = _Cancellation(cancel, self._stop)
        try:
            _check(token, time.monotonic() + self._startup_timeout)
            if self._server is None:
                available, total = self._memory()
                if not self._policy.can_load(available, total):
                    raise MemoryError("Memoria disponible insuficiente para Trazalio.")
                self._policy.sample(available, total)
                self._server = self._factory()
                self._server.start(token, time.monotonic() + self._startup_timeout)
            if self._monitor is None:
                self._monitor = Thread(target=self._watch, name="trazalio-memory", daemon=True)
                self._monitor.start()
            raw = self._server.complete(prompt, grammar, token, time.monotonic() + self._inference_timeout)
            _check(token, time.monotonic() + 1)
            self._last_used = self._clock()
            self._sample_locked()
            return raw
        except BaseException:
            self._unload()
            raise
        finally:
            self._lock.release()

    def close(self):
        self._stop.set()
        with self._lock:
            self._unload()
        if self._monitor is not None:
            self._monitor.join(timeout=2)
