"""Reading keys from the console, one at a time."""

import atexit
from collections.abc import Iterator
from contextlib import contextmanager
import time
from typing import Optional


# ── keyboard ──────────────────────────────────────────────────────
class Keyboard:
    """Source of normalised keys: ``up`` ``down`` ``enter`` ``esc`` or one char."""

    def poll(self, timeout: float) -> Optional[str]:
        raise NotImplementedError

    @contextmanager
    def cooked(self) -> Iterator[None]:
        """Normal console input (Ctrl+C interrupts) while a child program runs."""
        yield

    def close(self) -> None:
        """Give the console back exactly as it was found."""


_ENABLE_PROCESSED_INPUT = 0x0001


class WindowsKeyboard(Keyboard):
    """Reads keys with ``msvcrt``.

    Ctrl+C normally reaches every program on the console as a signal; cmd then
    asks "Terminate batch job (Y/N)?" while the launcher is still running. The
    panel switches that signal off so Ctrl+C arrives as an ordinary key, and
    switches it back on for child programs and when it exits.
    """

    def __init__(self) -> None:
        import ctypes
        import msvcrt

        self._msvcrt = msvcrt
        self._kernel = ctypes.windll.kernel32
        self._handle = self._kernel.GetStdHandle(-10)  # STD_INPUT_HANDLE
        mode = ctypes.c_uint32()
        self._usable = bool(
            self._kernel.GetConsoleMode(self._handle, ctypes.byref(mode))
        )
        self._original = mode.value
        self._closed = False
        self._set(self._original & ~_ENABLE_PROCESSED_INPUT)
        atexit.register(self.close)

    def _set(self, mode: int) -> None:
        if self._usable:
            self._kernel.SetConsoleMode(self._handle, mode)

    @contextmanager
    def cooked(self) -> Iterator[None]:
        self._set(self._original)
        try:
            yield
        finally:
            if not self._closed:
                self._set(self._original & ~_ENABLE_PROCESSED_INPUT)

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self._set(self._original)

    def poll(self, timeout: float) -> Optional[str]:
        deadline = time.monotonic() + timeout
        while True:
            if self._msvcrt.kbhit():
                return self._read()
            if time.monotonic() >= deadline:
                return None
            time.sleep(0.01)

    def _read(self) -> Optional[str]:
        char = self._msvcrt.getwch()
        if char in ("\x00", "\xe0"):  # arrow and function keys come in two parts
            code = self._msvcrt.getwch()
            return {"H": "up", "P": "down", "K": "left", "M": "right"}.get(code)
        if char == "\x03":
            return "ctrl-c"
        if char == "\r":
            return "enter"
        if char == "\x1b":
            return "esc"
        return char.lower()
