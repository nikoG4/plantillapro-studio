"""Pure memory-pressure policy for the future reusable local inference process."""
from dataclasses import dataclass

GIB = 1024 ** 3

@dataclass
class MemoryPolicy:
    """Sample every ten seconds; recovery requires three percentage points of headroom."""
    level: int = 0

    def sample(self, available: int, total: int) -> int:
        if total <= 0 or available < 0 or available > total:
            raise ValueError("Invalid memory sample")
        ratio = available / total
        target = 3 if available < GIB or ratio < .10 else 2 if ratio < .20 else 1 if ratio <= .30 else 0
        if target >= self.level:
            self.level = target
        else:
            recovery = {3: .13, 2: .23, 1: .33}
            while self.level > target and ratio >= recovery[self.level] and available >= (GIB * 5 // 4 if self.level == 3 else GIB):
                self.level -= 1
        return self.level

    def should_unload(self, *, idle_seconds: float, busy: bool) -> bool:
        if busy:
            return False
        return self.level != 0 and idle_seconds >= {1: 300, 2: 30, 3: 0}[self.level]

    @staticmethod
    def can_load(available: int, total: int, estimated_bytes: int = 600 * 1024 ** 2) -> bool:
        return total > 0 and 0 <= available <= total and estimated_bytes > 0 and available - estimated_bytes >= max(GIB, total // 10)
