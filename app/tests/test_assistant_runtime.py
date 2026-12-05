"""Lifecycle tests with a fake transport; these are not model inference tests."""
from threading import Event, Thread

import pytest

from app.core.assistant_memory import GIB
from app.core.assistant_runtime import PersistentRuntime


class FakeServer:
    def __init__(self):
        self.started = 0
        self.closed = 0
        self.entered = Event()
        self.block = False

    def start(self, cancel, deadline):
        self.started += 1

    def complete(self, prompt, grammar, cancel, deadline):
        self.entered.set()
        if self.block:
            while not cancel.is_set():
                self.entered.wait(.01)
                # Wait without spinning on the already-set event.
                Event().wait(.01)
            raise InterruptedError("Cancelado.")
        return "raw-test-transport"

    def close(self):
        self.closed += 1


@pytest.fixture
def setup_runtime():
    state = {"available": 8 * GIB, "now": 0}
    servers = []

    def factory():
        server = FakeServer()
        servers.append(server)
        return server

    runtime = PersistentRuntime(factory, memory=lambda: (state["available"], 16 * GIB),
                                clock=lambda: state["now"], monitor_interval=3600)
    try:
        yield runtime, state, servers
    finally:
        runtime.close()


def test_reuse_unload_and_reload(setup_runtime):
    runtime, state, servers = setup_runtime
    assert runtime.complete("p", "g", Event()) == "raw-test-transport"
    runtime.complete("p", "g", Event())
    assert len(servers) == 1 and servers[0].started == 1
    state["available"] = 4 * GIB
    state["now"] = 299
    assert not runtime.poll_memory()
    state["now"] = 300
    assert runtime.poll_memory()
    assert servers[0].closed == 1
    state["available"] = 8 * GIB
    runtime.complete("p", "g", Event())
    assert len(servers) == 2


def test_critical_pressure_refuses_new_load(setup_runtime):
    runtime, state, servers = setup_runtime
    state["available"] = GIB // 2
    with pytest.raises(MemoryError):
        runtime.complete("p", "g", Event())
    assert not servers


def test_critical_pressure_unloads_idle(setup_runtime):
    runtime, state, servers = setup_runtime
    runtime.complete("p", "g", Event())
    state["available"] = GIB // 2
    assert runtime.poll_memory()
    assert servers[0].closed == 1


def test_cancel_busy_and_exclusive_request(setup_runtime):
    runtime, state, servers = setup_runtime
    runtime.complete("p", "g", Event())
    server = servers[0]
    server.entered.clear()
    server.block = True
    cancel = Event()
    errors = []

    def work():
        try:
            runtime.complete("p", "g", cancel)
        except Exception as exc:
            errors.append(exc)

    thread = Thread(target=work, daemon=True)
    thread.start()
    try:
        assert server.entered.wait(2)
        state["available"] = GIB // 2
        assert not runtime.poll_memory()
        assert server.closed == 0
        with pytest.raises(RuntimeError, match="en curso"):
            runtime.complete("p", "g", Event())
    finally:
        cancel.set()
        thread.join(2)
    assert not thread.is_alive()
    assert len(errors) == 1 and isinstance(errors[0], InterruptedError)
    assert server.closed == 1


def test_close_prevents_new_requests(setup_runtime):
    runtime, _, servers = setup_runtime
    runtime.complete("p", "g", Event())
    runtime.close()
    assert servers[0].closed == 1
    with pytest.raises(InterruptedError):
        runtime.complete("p", "g", Event())
