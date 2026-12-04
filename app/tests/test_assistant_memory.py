from app.core.assistant_memory import GIB, MemoryPolicy

def test_pressure_and_idle():
    p = MemoryPolicy()
    total = 16 * GIB
    for percent, level, delay in [(40, 0, None), (25, 1, 300), (15, 2, 30), (5, 3, 0)]:
        assert p.sample(total * percent // 100, total) == level
        assert not p.should_unload(idle_seconds=1000, busy=True)
        if delay is None:
            assert not p.should_unload(idle_seconds=1000, busy=False)
        else:
            if delay:
                assert not p.should_unload(idle_seconds=delay - 1, busy=False)
            assert p.should_unload(idle_seconds=delay, busy=False)

def test_absolute_pressure_and_recovery():
    p = MemoryPolicy()
    assert p.sample(GIB - 1, 4 * GIB) == 3
    assert p.sample(GIB, 4 * GIB) == 3
    assert p.sample(2 * GIB, 4 * GIB) == 0

def test_hysteresis():
    p = MemoryPolicy()
    assert p.sample(15 * GIB, 100 * GIB) == 2
    assert p.sample(21 * GIB, 100 * GIB) == 2
    assert p.sample(24 * GIB, 100 * GIB) == 1
    assert p.sample(31 * GIB, 100 * GIB) == 1
    assert p.sample(34 * GIB, 100 * GIB) == 0

def test_load_reserves_memory():
    assert not MemoryPolicy.can_load(GIB, 8 * GIB)
    assert MemoryPolicy.can_load(3 * GIB, 8 * GIB)
    assert not MemoryPolicy.can_load(2 * GIB, 32 * GIB)
