"""P4 prototype: same _StateJSONReader semantics, with regex whitespace skipping and fewer method calls."""
import re

_WS = re.compile(r'[ \t\r\n]*')


def _skip_ws(self):
    while True:
        self.pos = _WS.match(self.buffer, self.pos).end()
        if self.pos < len(self.buffer) or self.eof:
            return
        self._fill()


def _peek(self):
    if self.pos >= len(self.buffer):
        while self.pos >= len(self.buffer) and not self.eof:
            self._fill()
    return self.buffer[self.pos] if self.pos < len(self.buffer) else ""


def _take(self, expected):
    self._skip_ws()
    ch = self._peek()
    if ch != expected:
        raise ModelPackError("MODEL_STATE_JSON_INVALID: expected %r, got %r" % (expected, ch))
    self.pos += 1


def install(pmp):
    cls = pmp._StateJSONReader
    cls._skip_ws = _skip_ws
    cls._peek = _peek
    cls._take = _take
    return cls
