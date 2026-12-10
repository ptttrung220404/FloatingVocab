"""System-wide hotkeys via Win32 RegisterHotKey.

Qt shortcuts only fire while the app has keyboard focus, and the widget never takes focus,
so global hotkeys need the native API. Hotkeys are registered to the thread (hwnd=NULL),
so they survive the widget's native window being re-created when its flags change.

On other platforms the class loads but reports `supported = False`; nothing Windows-only
is imported there (ctypes.wintypes can fail to import outside Windows).
"""

import ctypes
import logging
import sys
from collections.abc import Callable

if sys.platform == "win32":
    from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QByteArray, QCoreApplication, Qt
from PySide6.QtGui import QKeySequence

log = logging.getLogger(__name__)

WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000

_SPECIAL_KEYS = {
    Qt.Key.Key_Space: 0x20,
    Qt.Key.Key_PageUp: 0x21,
    Qt.Key.Key_PageDown: 0x22,
    Qt.Key.Key_End: 0x23,
    Qt.Key.Key_Home: 0x24,
    Qt.Key.Key_Left: 0x25,
    Qt.Key.Key_Up: 0x26,
    Qt.Key.Key_Right: 0x27,
    Qt.Key.Key_Down: 0x28,
    Qt.Key.Key_Insert: 0x2D,
    Qt.Key.Key_Delete: 0x2E,
}


def parse_hotkey(text: str) -> tuple[int, int] | None:
    """"Ctrl+Alt+N" -> (Win32 modifiers, virtual-key code); None if unsupported.

    Requires Ctrl, Alt or Win so a hotkey can never swallow plain typing.
    """
    seq = QKeySequence.fromString(text, QKeySequence.SequenceFormat.PortableText)
    if seq.count() != 1:
        return None
    combo = seq[0]
    key, mods = combo.key(), combo.keyboardModifiers()

    win_mods = 0
    if mods & Qt.KeyboardModifier.ControlModifier:
        win_mods |= MOD_CONTROL
    if mods & Qt.KeyboardModifier.AltModifier:
        win_mods |= MOD_ALT
    if mods & Qt.KeyboardModifier.MetaModifier:
        win_mods |= MOD_WIN
    if not win_mods:
        return None
    if mods & Qt.KeyboardModifier.ShiftModifier:
        win_mods |= MOD_SHIFT

    code = key.value
    if Qt.Key.Key_A.value <= code <= Qt.Key.Key_Z.value or Qt.Key.Key_0.value <= code <= Qt.Key.Key_9.value:
        vk = code  # Qt and Win32 share ASCII codes for letters and digits
    elif Qt.Key.Key_F1.value <= code <= Qt.Key.Key_F24.value:
        vk = 0x70 + code - Qt.Key.Key_F1.value
    elif key in _SPECIAL_KEYS:
        vk = _SPECIAL_KEYS[key]
    else:
        return None
    return win_mods, vk


class GlobalHotkeys(QAbstractNativeEventFilter):
    def __init__(self) -> None:
        super().__init__()
        self._callbacks: dict[int, Callable[[], None]] = {}
        self._next_id = 1
        self._user32 = ctypes.WinDLL("user32", use_last_error=True) if sys.platform == "win32" else None
        if self._user32 is not None:
            self._user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
            self._user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
            QCoreApplication.instance().installNativeEventFilter(self)

    @property
    def supported(self) -> bool:
        return self._user32 is not None

    def register(self, text: str, callback: Callable[[], None]) -> str | None:
        """Register a hotkey. Returns None on success, else a user-facing reason."""
        if not text:
            return None  # disabled
        parsed = parse_hotkey(text)
        if parsed is None:
            return f"“{text}” is not supported (use Ctrl, Alt or Win plus a letter, digit, F-key or arrow)."
        if self._user32 is None:
            return "Global hotkeys are only available on Windows."
        mods, vk = parsed
        hotkey_id = self._next_id
        if not self._user32.RegisterHotKey(None, hotkey_id, mods | MOD_NOREPEAT, vk):
            err = ctypes.get_last_error()
            log.warning("RegisterHotKey(%s) failed: WinError %s", text, err)
            return f"“{text}” is already used by another application."
        self._next_id += 1
        self._callbacks[hotkey_id] = callback
        return None

    def unregister_all(self) -> None:
        if self._user32:
            for hotkey_id in self._callbacks:
                self._user32.UnregisterHotKey(None, hotkey_id)
        self._callbacks.clear()

    def nativeEventFilter(self, event_type: QByteArray | bytes, message: int) -> tuple[bool, int]:
        # Thread messages (hwnd=NULL) arrive as "windows_dispatcher_MSG".
        if bytes(event_type) in (b"windows_dispatcher_MSG", b"windows_generic_MSG"):
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.wParam in self._callbacks:
                try:
                    self._callbacks[msg.wParam]()
                except Exception:  # noqa: BLE001 - never let a callback break the event loop
                    log.exception("Hotkey handler failed")
                return True, 0
        return False, 0
