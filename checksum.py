class UbxChecksum:
    __slots__ = ("ck_a", "ck_b", "count")

    def __init__(self):
        self.ck_a = 0
        self.ck_b = 0
        self.count = 0

    def update(self, data: bytes) -> bytes:
        for b in data:
            self.ck_a = (self.ck_a + b) & 0xFF
            self.ck_b = (self.ck_b + self.ck_a) & 0xFF
            self.count = self.count + 1
        return data          # pass-through, so update() composes with write()

    def digest(self) -> bytes:
        return bytes((self.ck_a, self.ck_b))
