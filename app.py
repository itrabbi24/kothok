"""Kothok (কথক) - portable, offline, tray-based push-to-talk dictation for Windows.

Hold (or toggle) a global hotkey anywhere, speak Bangla (and/or English), and the text is
inserted where the cursor is. Everything runs locally with sherpa-onnx; no cloud APIs.

Previous version is preserved in legacy/app_v1.py.
"""
from __future__ import annotations

import ctypes
import json
import logging
import os
import queue
import re
import struct
import sys
import threading
import time
import tkinter as tk
import traceback
import wave
import winreg
from ctypes import wintypes
from pathlib import Path
from tkinter import messagebox

import numpy as np

APP_NAME = "Kothok"          # কথক - "the one who speaks"
APP_BN = "কথক"
APP_ID = "Kothok"
VERSION = "2.11.1"
WEBSITE = "https://rotexit.com"
UPDATE_REPO = "itrabbi24/kothok"   # GitHub releases are checked for new versions
UPDATE_ASSET = "Kothok-update.zip"  # app-only zip (no models) attached to every release

# UI palette - (light, dark) pairs; customtkinter picks one from the appearance mode
# (was dark only: C_BG, C_CARD, C_BORDER, C_KEY = "#0d1210", "#141b18", "#24302b", "#1b2420";
#  C_TEXT, C_MUTED = "#eef1f6", "#8b93a5")
C_BG, C_CARD = ("#f4f7f5", "#0d1210"), ("#ffffff", "#141b18")
C_BORDER, C_KEY = ("#dde5e0", "#24302b"), ("#eaf0ec", "#1b2420")
C_TEXT, C_MUTED = ("#14201b", "#eef1f6"), ("#5f6b66", "#8b93a5")
C_SEL, C_SEL_H = ("#bfe6cf", "#0f9d58"), ("#a9dcbe", "#0b7d46")   # selected segment (light tint / green)
POSITIONS = {"bottom-center": "Bottom centre", "bottom-right": "Bottom right",
             "bottom-left": "Bottom left", "top-center": "Top centre"}
THEMES = {"light": "Light", "dark": "Dark", "system": "System"}
C_ACCENT, C_ACCENT_H = "#0f9d58", "#0b7d46"   # Bangladesh green
C_GREEN, C_AMBER, C_RED, C_GREY = "#22c55e", "#f59e0b", "#ef4444", "#6b7280"

# --------------------------------------------------------------------------- paths
FROZEN = getattr(sys, "frozen", False)
ROOT = Path(sys.executable).parent if FROZEN else Path(__file__).resolve().parent
MODELS = ROOT / "models"


def _data_dir() -> Path:
    """Portable first: keep config next to the exe. Fall back to %APPDATA% if read-only."""
    try:
        probe = ROOT / ".write_test"
        probe.write_text("x"); probe.unlink()
        return ROOT
    except OSError:
        d = Path(os.environ.get("APPDATA", str(Path.home()))) / APP_ID
        d.mkdir(parents=True, exist_ok=True)
        return d


DATA = _data_dir()
CONFIG_FILE = DATA / "config.json"
LOG_FILE = DATA / "app.log"
HISTORY_FILE = DATA / "history.json"   # saved dictations (v2.8), newest last

logging.basicConfig(filename=str(LOG_FILE), level=logging.INFO, encoding="utf-8",
                    format="%(asctime)s %(levelname)s %(threadName)s: %(message)s")
log = logging.getLogger(APP_ID)

# --------------------------------------------------------------------------- win32
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
LRESULT = ctypes.c_ssize_t
ULONG_PTR = ctypes.c_size_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

user32.SetWindowsHookExW.argtypes = (ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD)
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.CallNextHookEx.argtypes = (wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
user32.CallNextHookEx.restype = LRESULT
user32.UnhookWindowsHookEx.argtypes = (wintypes.HHOOK,)
user32.GetMessageW.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT)
user32.PostThreadMessageW.argtypes = (wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
user32.GetForegroundWindow.restype = wintypes.HWND
user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
user32.IsWindow.argtypes = (wintypes.HWND,)
user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.OpenClipboard.argtypes = (wintypes.HWND,)
user32.GetClipboardData.argtypes = (wintypes.UINT,)
user32.GetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = (wintypes.UINT, wintypes.HANDLE)
user32.SetClipboardData.restype = wintypes.HANDLE
user32.IsClipboardFormatAvailable.argtypes = (wintypes.UINT,)
user32.GetParent.argtypes = (wintypes.HWND,)
user32.GetParent.restype = wintypes.HWND
user32.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
user32.SetWindowPos.argtypes = (wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT)
user32.GetWindowLongPtrW.argtypes = (wintypes.HWND, ctypes.c_int)
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = (wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t)
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
kernel32.GlobalAlloc.argtypes = (wintypes.UINT, ctypes.c_size_t)
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = (wintypes.HGLOBAL,)
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = (wintypes.HGLOBAL,)
kernel32.GlobalFree.argtypes = (wintypes.HGLOBAL,)
kernel32.GetModuleHandleW.argtypes = (wintypes.LPCWSTR,)
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
kernel32.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
kernel32.CreateMutexW.restype = wintypes.HANDLE

WH_KEYBOARD_LL = 13
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP, WM_QUIT = 0x100, 0x101, 0x104, 0x105, 0x12
LLKHF_INJECTED = 0x10
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x2, 0x4
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x2
# Developer testing only: KOTHOK_TEST_INPUT=1 lets SendInput keys tagged with this extra-info value
# through the hook (normally every injected key is ignored, so the hook could not be tested at all).
TEST_TAG = 0x4B54 if os.environ.get("KOTHOK_TEST_INPUT") == "1" else 0
VK_MASK = 0xE8  # unassigned VK; used to stop Alt/Win from opening menus after a swallowed hotkey


WM_TIMER = 0x113


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


user32.GetLastInputInfo.argtypes = (ctypes.POINTER(LASTINPUTINFO),)
user32.SetTimer.argtypes = (wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p)
user32.SetTimer.restype = ctypes.c_size_t
kernel32.GetTickCount.restype = wintypes.DWORD


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)


def send_keys(events):
    """events: list of (vk, scan, flags)."""
    arr = (INPUT * len(events))()
    for i, (vk, scan, flags) in enumerate(events):
        arr[i].type = INPUT_KEYBOARD
        arr[i].u.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    return user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))  # 0 = blocked (e.g. admin window)


# --------------------------------------------------------------------------- keys
MOD_GROUPS = {
    "CTRL": (0x11, 0xA2, 0xA3),
    "ALT": (0x12, 0xA4, 0xA5),
    "SHIFT": (0x10, 0xA0, 0xA1),
    "WIN": (0x5B, 0x5C),
}
MOD_VK = {vk: name for name, vks in MOD_GROUPS.items() for vk in vks}
MOD_ORDER = ["CTRL", "ALT", "SHIFT", "WIN"]
KEY_NAMES = {**{chr(c): c for c in range(65, 91)}, **{str(i): 0x30 + i for i in range(10)},
             **{f"F{i}": 0x6F + i for i in range(1, 25)},
             "SPACE": 0x20, "TAB": 0x09, "CAPSLOCK": 0x14, "INSERT": 0x2D, "HOME": 0x24, "END": 0x23,
             "PAGEUP": 0x21, "PAGEDOWN": 0x22, "PAUSE": 0x13, "SCROLLLOCK": 0x91,
             "`": 0xC0, "-": 0xBD, "=": 0xBB, "[": 0xDB, "]": 0xDD, "\\": 0xDC, ";": 0xBA,
             "'": 0xDE, ",": 0xBC, ".": 0xBE, "/": 0xBF,
             **{f"NUM{i}": 0x60 + i for i in range(10)}}
VK_TO_NAME = {v: k for k, v in KEY_NAMES.items()}


def parse_hotkey(text: str):
    """'ALT+R' -> (frozenset({'ALT'}), 0x52)."""
    parts = [p.strip().upper() for p in text.split("+") if p.strip()]
    mods = frozenset(p for p in parts if p in MOD_GROUPS)
    keys = [p for p in parts if p not in MOD_GROUPS]
    if len(keys) != 1:
        raise ValueError("Hotkey needs exactly one non-modifier key, e.g. ALT+R or F9")
    k = keys[0]
    if k in KEY_NAMES:
        vk = KEY_NAMES[k]
    elif re.fullmatch(r"VK_[0-9A-F]{2}", k):
        vk = int(k[3:], 16)
    else:
        raise ValueError(f"Unknown key: {k}")
    return mods, vk


def format_hotkey(mods, vk) -> str:
    name = VK_TO_NAME.get(vk, f"VK_{vk:02X}")
    return "+".join([m for m in MOD_ORDER if m in mods] + [name])


class KeyboardHook:
    """Global low-level keyboard hook. Swallows the hotkey so it never reaches the target app."""

    def __init__(self, on_event):
        self.on_event = on_event          # called with "press" / "release" / ("captured", str)
        self.mods: frozenset = frozenset()
        self.vk = 0
        self.held: set = set()            # modifier names currently physically down
        self.active = False               # hotkey main key currently down (swallowed)
        self.last_down = 0.0              # time of the last key-down of the hotkey (incl. repeats)
        self.capture = False
        self.esc_cancels = False          # True while dictating: Esc cancels (and is swallowed) - v2.8
        self.typer = None                 # PhoneticTyper (v2.9), gets every other key while enabled
        self.expander = None              # TextExpander (v2.10), watches keys while Bangla typing is off
        self.typer_mods, self.typer_vk, self.typer_down = frozenset(), 0, False
        self._kb = None
        self._mproc = HOOKPROC(self._mouse)
        self.thread_id = None
        self._proc = HOOKPROC(self._hook)  # keep reference alive
        self._thread = threading.Thread(target=self._run, name="KeyboardHook", daemon=True)

    def set_hotkey(self, text):
        self.mods, self.vk = parse_hotkey(text)

    def set_typer_key(self, text):
        self.typer_mods, self.typer_vk = parse_hotkey(text) if text else (frozenset(), 0)

    def start(self):
        self._thread.start()

    def stop(self):
        if self.thread_id:
            user32.PostThreadMessageW(self.thread_id, WM_QUIT, 0, 0)

    def _install(self):
        hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc, kernel32.GetModuleHandleW(None), 0)
        if not hook:
            log.error("SetWindowsHookEx failed: %s", ctypes.get_last_error())
        # mouse hook (v2.9): a click moves the caret, so phonetic typing must start a new word
        if getattr(self, "mhook", None):
            user32.UnhookWindowsHookEx(self.mhook)
        self.mhook = user32.SetWindowsHookExW(14, self._mproc, kernel32.GetModuleHandleW(None), 0)  # WH_MOUSE_LL
        return hook

    def _mouse(self, code, wparam, lparam):
        self.last_seen = kernel32.GetTickCount()  # mouse input is not "missed input" for the watchdog
        try:
            if code == 0 and wparam in (0x201, 0x204, 0x207) and self.typer:  # L/R/M button down
                self.typer.reset()
            if code == 0 and wparam in (0x201, 0x204, 0x207) and self.expander:
                self.expander.reset()
        except Exception:
            log.exception("mouse hook")
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def _run(self):
        # Windows silently removes a low-level hook whose callback is too slow (LowLevelHooksTimeout),
        # which happens at boot / resume from sleep while the models load and the PC is busy. Nothing
        # tells us, so a timer checks every few seconds: if the user typed (GetLastInputInfo moved)
        # but our hook saw nothing for a while, the hook is reinstalled. Also reinstalled periodically.
        self.thread_id = kernel32.GetCurrentThreadId()
        hook = self._install()
        installed = time.monotonic()
        self.last_seen = kernel32.GetTickCount()
        user32.SetTimer(None, 0, 3000, None)
        msg = wintypes.MSG()
        lii = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message != WM_TIMER:
                continue
            stale = False
            if user32.GetLastInputInfo(ctypes.byref(lii)):
                # input happened >4 s after the last event our hook saw -> suspicious
                stale = ((lii.dwTime - self.last_seen) & 0xFFFFFFFF) < 0x7FFFFFFF and \
                        ((lii.dwTime - self.last_seen) & 0xFFFFFFFF) > 4000
            if not hook or (stale and time.monotonic() - installed > 10) or time.monotonic() - installed > 600:
                if hook:
                    user32.UnhookWindowsHookEx(hook)
                hook = self._install()
                installed = time.monotonic()
                self.last_seen = kernel32.GetTickCount()
                # (stale also fires after pure mouse use - reinstalling is cheap and harmless)
                log.debug("keyboard hook reinstalled (hook=%s mouse=%s)", bool(hook), bool(self.mhook))
        if hook:
            user32.UnhookWindowsHookEx(hook)

    def _hook(self, code, wparam, lparam):
        self.last_seen = kernel32.GetTickCount()
        try:
            if code == 0:
                kb = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                self._kb = kb
                real = not kb.flags & LLKHF_INJECTED or (TEST_TAG and kb.dwExtraInfo == TEST_TAG)
                if real and self._handle(kb.vkCode, wparam):
                    return 1
        except Exception:  # never let an exception escape into Windows
            log.exception("hook error")
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def _handle(self, vk, wparam) -> bool:
        down = wparam in (WM_KEYDOWN, WM_SYSKEYDOWN)
        up = wparam in (WM_KEYUP, WM_SYSKEYUP)
        if vk in MOD_VK:
            (self.held.add if down else self.held.discard)(MOD_VK[vk])
            return False
        if self.capture and down:
            if vk == 0x1B and not self.held:  # Esc cancels capture
                self.capture = False
                self.on_event(("captured", None))
                return True
            self.capture = False
            self.on_event(("captured", format_hotkey(frozenset(self.held), vk)))
            return True
        if vk == 0x1B and down and self.esc_cancels:
            self.esc_cancels = False
            self.on_event("cancel")
            return True
        # Avro Keyboard / OpenBangla running (v2.11.1): their toggle key is F12 too. We sat first in the hook
        # chain and swallowed it, so Avro never switched - leave the key (and all typing) to them.
        if self.typer_vk and vk == self.typer_vk and (down or up) and getattr(self, "external_ime", False):
            self.typer_down = False
            return False
        if self.typer_vk and vk == self.typer_vk and (down or up):
            if up and self.typer_down:
                self.typer_down = False
                return True
            if down and self.typer_down:
                return True  # auto-repeat of the toggle key
            if down and frozenset(n for v, n in MOD_VK.items() if user32.GetAsyncKeyState(v) & 0x8000) == self.typer_mods:
                self.typer_down = True
                if self.typer_mods & {"ALT", "WIN"}:
                    send_keys([(VK_MASK, 0, 0), (VK_MASK, 0, KEYEVENTF_KEYUP)])
                self.on_event("phonetic")
                return True
            log.debug("typing key seen but modifiers differ: %s", sorted(n for v, n in MOD_VK.items() if user32.GetAsyncKeyState(v) & 0x8000))
        if vk != self.vk:
            # (was: typer only, else return False) - the text expander gets keys while Bangla typing is off
            return self._to_typer(vk, down, up)
        if down:
            now = time.monotonic()
            if self.active:
                # Auto-repeat: while the key is held Windows repeats key-down every ~30 ms (after an
                # initial delay of at most 1 s). GetAsyncKeyState can't tell us - we swallow the key, so
                # Windows never marks it as down (that check made hold-to-talk restart ~30x a second).
                if now - self.last_down < 1.5:
                    self.last_down = now
                    return True
                # no repeat for a while -> the key-up was missed (sleep, lock screen, hook dropped)
                self.active = False
                self.on_event("release")
            self.last_down = now
            # Re-read the real modifier state: a key-up missed during sleep/lock/UAC used to leave
            # e.g. ALT stuck in `held`, and then the hotkey never matched again.
            self.held = {name for v, name in MOD_VK.items() if user32.GetAsyncKeyState(v) & 0x8000}
            if frozenset(self.held) == self.mods:
                self.active = True
                if self.held & {"ALT", "WIN"}:
                    send_keys([(VK_MASK, 0, 0), (VK_MASK, 0, KEYEVENTF_KEYUP)])
                self.on_event("press")
                return True
            return self._to_typer(vk, down, up)  # e.g. plain R while the shortcut is ALT+R (was: return False,
                                                 # so "drag" came out as "দrাগ" in Bangla typing)
        if up and self.active:
            self.active = False
            self.on_event("release")
            return True
        return self._to_typer(vk, down, up)

    def _to_typer(self, vk, down, up):
        if self.typer and self.typer.enabled and not getattr(self, "external_ime", False):
            return self.typer.key(vk, down, up, self._kb)
        if self.expander:
            return self.expander.key(vk, down, up, self._kb)
        return False


def modifiers_down() -> bool:
    return any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in (0x10, 0x11, 0x12, 0x5B, 0x5C))


# --------------------------------------------------------------------------- clipboard / output
def _open_clipboard():
    for _ in range(20):
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.025)
    return False


def clipboard_get():
    if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT) or not _open_clipboard():
        return None
    try:
        h = user32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return None
        p = kernel32.GlobalLock(h)
        try:
            return ctypes.wstring_at(p) if p else None
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


def clipboard_set(text: str) -> bool:
    data = text.encode("utf-16-le") + b"\x00\x00"
    if not _open_clipboard():
        return False
    try:
        user32.EmptyClipboard()
        h = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        p = kernel32.GlobalLock(h)
        ctypes.memmove(p, data, len(data))
        kernel32.GlobalUnlock(h)
        if not user32.SetClipboardData(CF_UNICODETEXT, h):
            kernel32.GlobalFree(h)
            return False
        return True
    finally:
        user32.CloseClipboard()


def type_unicode(text: str):
    events = []
    raw = text.encode("utf-16-le")
    for i in range(0, len(raw), 2):
        unit = struct.unpack("<H", raw[i:i + 2])[0]
        if unit == 0x0A:  # "new line" voice command -> real Enter key (unicode LF is ignored by many apps)
            events += [(0x0D, 0, 0), (0x0D, 0, KEYEVENTF_KEYUP)]
            continue
        events +=[(0, unit, KEYEVENTF_UNICODE), (0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)]
    # one character (down+up) at a time: some apps drop bursts of injected unicode input
    for i in range(0, len(events), 2):
        send_keys(events[i:i + 2])
        time.sleep(0.012)


def insert_text(text: str, target_hwnd, method: str, restore_clipboard: bool):
    # Wait for the user to let go of Ctrl/Alt/Shift/Win, otherwise Ctrl+V becomes Ctrl+Alt+V etc.
    deadline = time.time() + 2.0
    while modifiers_down() and time.time() < deadline:
        time.sleep(0.02)
    if target_hwnd and user32.IsWindow(target_hwnd) and user32.GetForegroundWindow() != target_hwnd:
        user32.SetForegroundWindow(target_hwnd)
        time.sleep(0.08)
    if method == "type":
        type_unicode(text)
        return
    previous = clipboard_get() if restore_clipboard else None
    if not clipboard_set(text):
        log.warning("clipboard busy - falling back to typing")
        type_unicode(text)
        return
    time.sleep(0.03)
    send_keys([(0x11, 0, 0), (0x56, 0, 0), (0x56, 0, KEYEVENTF_KEYUP), (0x11, 0, KEYEVENTF_KEYUP)])
    if previous is not None:
        time.sleep(0.6)  # give the target app time to read the clipboard
        clipboard_set(previous)


# --------------------------------------------------------------------------- phonetic typing (v2.9)
# Avro-style typing: type "ami bangla" -> "আমি বাংলা" in any app. Conversion uses the avro.py
# library (MIT, the Avro Phonetic rules). The keyboard hook only buffers keys (it must stay fast);
# a worker thread converts and rewrites the current word with backspaces + unicode input, like Avro.
PUNCT_KEYS = {0xBA: (";", ":"), 0xBB: ("=", "+"), 0xBC: (",", "<"), 0xBD: ("-", "_"), 0xBE: (".", ">"),
              0xBF: ("/", "?"), 0xC0: ("`", "~"), 0xDB: ("[", "{"), 0xDC: ("\\", "|"), 0xDD: ("]", "}"),
              0xDE: ("'", '"'), **{0x30 + i: (str(i), ")!@#$%^&*("[i]) for i in range(10)}}
PHONETIC_KEYS = {"": "Off", "F12": "F12", "CTRL+SPACE": "Ctrl+Space", "CTRL+ALT+B": "Ctrl+Alt+B"}
VK_BACK, LLKHF_EXTENDED, KEYEVENTF_EXTENDEDKEY = 0x08, 0x01, 0x01


class AvroDictionary:
    """Avro-style dictionary suggestions, ported from OpenBangla's upodesh (MIT, dict/LICENSE-upodesh.txt):
    the roman word is cut into the longest known pieces, every piece expands into its possible Bangla
    spellings, and only branches that are still the start of a real word (dict/words.txt) survive."""

    def __init__(self):
        import bisect
        base = Path(getattr(sys, "_MEIPASS", ROOT)) / "dict"
        self._bisect = bisect.bisect_left
        self.words = sorted({w.strip() for w in (base / "words.txt").read_text(encoding="utf-8").splitlines() if w.strip()})
        self.wset = set(self.words)
        raw = json.loads((base / "patterns.json").read_text(encoding="utf-8"))
        self.pat = {k: v["transliterate"] for k, v in raw.items()}
        self.optional = {k for k, v in raw.items() if v.get("entireBlockOptional")}
        self.keys = sorted(self.pat, key=len, reverse=True)
        self.suffixes = [l for l in (base / "suffixes.txt").read_text(encoding="utf-8").splitlines() if l]

    def _prefix(self, p):
        i = self._bisect(self.words, p)
        return i < len(self.words) and self.words[i].startswith(p)

    @staticmethod
    def _fix(s):
        out, prev = [], " "
        for c in s.strip():
            if c in "oO" and not (prev.isascii() and prev.isalpha()):
                out.append("O")  # word-initial o -> the "O" pattern (as upodesh)
            elif (c.isascii() and c.isalnum()) or c == "`":
                out.append(c.lower())
            prev = c
        return "".join(out)

    def suggest(self, roman, limit=600):
        s, nodes = self._fix(roman), None
        while s:
            k = next((k for k in self.keys if s.startswith(k)), None)
            if not k:
                return []
            s = s[len(k):]
            alts = self.pat[k]
            new = [p for p in alts if self._prefix(p)] if nodes is None else \
                  [n + p for n in nodes for p in alts if self._prefix(n + p)]
            nodes = (nodes + new) if (nodes is not None and k in self.optional) else new
            nodes = list(dict.fromkeys(nodes + [n + x for n in nodes for x in self.suffixes if self._prefix(n + x)]))[:limit]
        return [n for n in dict.fromkeys(nodes or []) if n in self.wset]


def _distance(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


LEARNED_FILE = DATA / "typing_learned.json"   # roman word -> the suggestion the user picked
USAGE_FILE = DATA / "typing_usage.json"       # v2.11.1: how often each Bangla word was written


class WordUsage:
    """Remembers the words the user writes (typed or dictated) so suggestions put them first.
    {"words": {bangla: count}, "roman": {roman: {bangla: count}}}. Saved at most every 10 s."""

    def __init__(self):
        try:
            d = json.loads(USAGE_FILE.read_text(encoding="utf-8"))
            self.words, self.roman = dict(d.get("words", {})), dict(d.get("roman", {}))
        except Exception:
            self.words, self.roman = {}, {}
        self.lock = threading.Lock()
        self.dirty, self.saved = False, 0.0

    def add(self, word, roman=None):
        word = word.strip()
        if not word or not re.search(r"[ঀ-৿]", word):
            return
        with self.lock:
            self.words[word] = self.words.get(word, 0) + 1
            if roman:
                r = self.roman.setdefault(roman.lower(), {})
                r[word] = r.get(word, 0) + 1
            self.dirty = True
        self.save()

    def add_text(self, text):
        """Dictated text -> every Bangla word counts once."""
        for w in re.findall(r"[ঀ-৿]+", text or ""):
            self.add(w)

    def score(self, word, roman):
        """Typed with this exact roman spelling weighs most; written anywhere (also by voice) helps too."""
        return self.roman.get(roman.lower(), {}).get(word, 0) * 3 + self.words.get(word, 0)

    def save(self, force=False):
        if not self.dirty or (not force and time.monotonic() - self.saved < 10):
            return
        with self.lock:
            data = json.dumps({"words": self.words, "roman": self.roman}, ensure_ascii=False)
            self.dirty, self.saved = False, time.monotonic()
        try:
            USAGE_FILE.write_text(data, encoding="utf-8")
        except OSError:
            log.exception("save word usage")


class PhoneticTyper:
    def __init__(self):
        self.enabled = False
        self.buf_len = 0          # roman letters in the current word (hook thread's view)
        self.pending = 0          # queued operations not yet sent
        self.hwnd = None
        self.swallowed = set()    # keys whose key-down we ate -> eat their key-up too
        self.q = queue.Queue()
        self.buf, self.shown = "", ""   # worker thread's state
        self._parse = None
        self.suggestions = True   # dictionary suggestions (Avro style); off = classic phonetic only
        self.on_candidates = None # callback(list | None, selected index) -> popup (called from the worker)
        self.cands, self.sel, self.sel_moved = [], 0, False
        self.dict = None
        self.snippets = {}        # text shortcuts (v2.10), checked when a word ends with Space/Enter/Tab
        try:
            self.learned = json.loads(LEARNED_FILE.read_text(encoding="utf-8"))
        except Exception:
            self.learned = {}
        self.usage = WordUsage()
        threading.Thread(target=self._run, name="Phonetic", daemon=True).start()

    def put(self, *op):
        self.pending += 1
        self.q.put(op)

    def reset(self):
        if self.buf_len:
            self.buf_len = 0
            self.put("reset")

    def key(self, vk, down, up, kb) -> bool:
        """Called from the keyboard hook for every non-hotkey key. True = swallow it."""
        if up and vk in self.swallowed:
            self.swallowed.discard(vk)
            return True
        if vk in MOD_VK:
            return False
        if down:
            ctrl_alt_win = any(user32.GetAsyncKeyState(v) & 0x8000 for v in (0x11, 0x12, 0x5B, 0x5C))
            shift = bool(user32.GetAsyncKeyState(0x10) & 0x8000)
            ch = None
            if not ctrl_alt_win:
                if 0x41 <= vk <= 0x5A:
                    ch = chr(vk) if shift else chr(vk).lower()
                elif vk in PUNCT_KEYS:
                    ch = PUNCT_KEYS[vk][shift]
            if ch is not None:
                fg = user32.GetForegroundWindow()
                if fg != self.hwnd:  # switched window -> never touch text in the old one
                    self.hwnd = fg
                    self.reset()
                self.buf_len += 1
                self.put("char", ch)
                self.swallowed.add(vk)
                return True
            if vk == VK_BACK and self.buf_len and not ctrl_alt_win:
                self.buf_len -= 1
                self.put("back")
                self.swallowed.add(vk)
                return True
            if vk in (0x26, 0x28) and self.buf_len and not ctrl_alt_win and self.suggestions:
                self.put("sel", -1 if vk == 0x26 else 1)  # Up / Down: pick another suggestion
                self.swallowed.add(vk)
                return True
            if vk in TextExpander.TERMINATORS and self.buf_len and self.snippets and not ctrl_alt_win:
                self.put("snip")  # ";addr" + Space -> saved text (worker knows the word)
            self.reset()  # space, enter, arrows, shortcuts... end the word
        if self.pending:
            # our output is still being sent: re-send this key after it, so the order stays right
            flags = (KEYEVENTF_KEYUP if up else 0) | (KEYEVENTF_EXTENDEDKEY if kb.flags & LLKHF_EXTENDED else 0)
            self.put("key", vk, kb.scanCode, flags)
            return True
        return False

    def parse(self, text):
        if self._parse is None:
            import avro
            self._parse = avro.parse
        return self._parse(text)

    def _run(self):
        while True:
            op = self.q.get()
            try:
                if op[0] == "char":
                    self.buf += op[1]; self._sync()
                elif op[0] == "back":
                    self.buf = self.buf[:-1]; self._sync()
                elif op[0] == "reset":
                    self._learn()
                    self.buf, self.shown, self.cands, self.sel = "", "", [], 0
                    self._popup(None)
                elif op[0] == "sel":
                    if len(self.cands) > 1:
                        self.sel = (self.sel + op[1]) % len(self.cands)
                        self.sel_moved = True
                        self._write(self.cands[self.sel])
                        self._popup(self.cands)
                elif op[0] == "key":
                    send_keys([(op[1], op[2], op[3])])
                elif op[0] == "snip" and self.buf in self.snippets:
                    send_keys([(VK_BACK, 0, 0), (VK_BACK, 0, KEYEVENTF_KEYUP)] * len(self.shown))
                    type_unicode(self.snippets[self.buf])
                    self.shown, self.cands, self.sel_moved = "", [], False
            except Exception:
                log.exception("phonetic")
            finally:
                self.pending -= 1

    def _popup(self, cands):
        if self.on_candidates:
            try:
                self.on_candidates(cands, self.sel)
            except Exception:
                log.exception("candidates")

    def _learn(self):
        """Remember the suggestion picked with the arrow keys for this roman word."""
        # v2.11.1: every finished Bangla word is counted, so frequent words move up in the list
        core = re.sub(r"[^A-Za-z0-9`]+$", "", self.buf)
        word = re.sub(r"[^ঀ-৿]+$", "", self.shown)
        if core and word:
            self.usage.add(word, core)
        if self.sel_moved and self.cands:
            core = re.sub(r"[^A-Za-z0-9`]+$", "", self.buf)
            if core:
                self.learned[core] = self.cands[self.sel]
                try:
                    LEARNED_FILE.write_text(json.dumps(self.learned, ensure_ascii=False), encoding="utf-8")
                except OSError:
                    log.exception("save learned words")
        self.sel_moved = False

    def candidates(self, buf):
        """[best..., classic Avro, roman]. Punctuation at the end ("ami,") is converted separately."""
        classic = self.parse(buf)
        m = re.fullmatch(r"([A-Za-z`]+)([^A-Za-z0-9`]*)", buf)
        if not (self.suggestions and m):
            return [classic], 0
        core, tail = m.group(1), m.group(2)
        tail_bn = self.parse(tail) if tail else ""
        if self.dict is None:
            self.dict = AvroDictionary()
        core_classic = self.parse(core)
        # (was: ranked by distance only) - words the user writes often come first (v2.11.1)
        found = sorted(self.dict.suggest(core), key=lambda w: (_distance(w, core_classic), len(w)))[:8]
        own = [w for w in self.usage.roman.get(core.lower(), {}) if w not in found]  # e.g. names not in the dictionary
        found = sorted(found + own, key=lambda w: -self.usage.score(w, core))  # stable: ties keep distance order
        cands = list(dict.fromkeys(found + [core_classic]))
        if core in self.learned:
            cands = list(dict.fromkeys([self.learned[core]] + cands))
        cands.append(core)  # English as typed, last (like Avro)
        cands = list(dict.fromkeys(c + tail_bn if c != core else c + tail for c in cands))
        return cands, 0

    def _sync(self):
        if not self.buf:
            self.cands, self.sel = [], 0
            self._write("")
            self._popup(None)
            return
        self.cands, self.sel = self.candidates(self.buf)
        self.sel_moved = False
        self._write(self.cands[self.sel])
        self._popup(self.cands if len(self.cands) > 1 else None)

    def _write(self, new):
        p = 0
        while p < min(len(new), len(self.shown)) and new[p] == self.shown[p]:
            p += 1
        events = [(VK_BACK, 0, 0), (VK_BACK, 0, KEYEVENTF_KEYUP)] * (len(self.shown) - p)
        raw = new[p:].encode("utf-16-le")
        for i in range(0, len(raw), 2):
            unit = struct.unpack("<H", raw[i:i + 2])[0]
            events += [(0, unit, KEYEVENTF_UNICODE), (0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)]
        if events:
            if not send_keys(events):
                log.warning("phonetic: SendInput blocked (error %s) - target app may run as administrator",
                            ctypes.get_last_error())
        if not self.shown and new:
            log.debug("phonetic: word started, foreground=%s", self.hwnd)
        self.shown = new


class TextExpander:
    """Text shortcuts while typing (v2.10): type a trigger such as ";addr" and press Space / Enter / Tab
    -> the trigger is erased and the saved text is put in its place. Only watches keys, never swallows
    them, except the one Space/Enter/Tab that completes a trigger (re-sent after the text).
    In Bangla typing mode PhoneticTyper does the same with its own word buffer."""
    TERMINATORS = (0x20, 0x0D, 0x09)

    def __init__(self):
        self.snippets = {}
        self.buf, self.hwnd, self.busy = "", None, False
        self.swallowed = set()

    def reset(self):
        self.buf = ""

    def key(self, vk, down, up, kb) -> bool:
        if up and vk in self.swallowed:
            self.swallowed.discard(vk)
            return True
        if not self.snippets or not down or vk in MOD_VK:
            return False
        if any(user32.GetAsyncKeyState(v) & 0x8000 for v in (0x11, 0x12, 0x5B, 0x5C)):
            self.buf = ""
            return False
        fg = user32.GetForegroundWindow()
        if fg != self.hwnd:
            self.hwnd, self.buf = fg, ""
        if vk in self.TERMINATORS:
            text, n, self.buf = self.snippets.get(self.buf), len(self.buf), ""
            if text is None or self.busy:
                return False
            self.busy = True
            self.swallowed.add(vk)
            threading.Thread(target=self._expand, args=(n, text, vk), daemon=True).start()
            return True
        shift = bool(user32.GetAsyncKeyState(0x10) & 0x8000)
        ch = None
        if 0x41 <= vk <= 0x5A:
            ch = chr(vk) if shift else chr(vk).lower()
        elif 0x30 <= vk <= 0x39 and not shift:
            ch = chr(vk)
        elif vk in PUNCT_KEYS:
            ch = PUNCT_KEYS[vk][shift]
        if vk == VK_BACK:
            self.buf = self.buf[:-1]
        elif ch:
            self.buf = (self.buf + ch)[-40:]
        else:
            self.buf = ""
        return False

    def _expand(self, n, text, vk):
        try:
            time.sleep(0.02)
            send_keys([(VK_BACK, 0, 0), (VK_BACK, 0, KEYEVENTF_KEYUP)] * n)
            if len(text) > 60 or "\n" in text:
                insert_text(text, None, "paste", True)
            else:
                type_unicode(text)
            send_keys([(vk, 0, 0), (vk, 0, KEYEVENTF_KEYUP)])
        except Exception:
            log.exception("text shortcut")
        finally:
            self.busy = False


# --------------------------------------------------------------------------- config
DEFAULTS = {
    "hotkey": "ALT+R",
    "mode": "hold",              # hold | toggle
    "engine": "mixed",           # mixed (Bangla + English) | bangla (fast, Bangla only)
                                 # ("whisper" = old turbo engine, disabled - see WhisperEngine)
    "language": "auto",          # whisper only: auto (Bangla+English mixed) | bn | en
    "device": "",                # "" = system default microphone
    "output": "paste",           # paste | type
    "restore_clipboard": True,
    "trailing_space": True,
    "word_fixes": "",            # one "wrong = right" per line, applied to every dictation
    "hotwords": "",              # v2.10: names / terms, one per line - boosted while decoding + close matches fixed
    "snippets": "",              # v2.10: text shortcuts, "trigger = text" per line (";addr = House 12, ...")
    "voice_commands": True,      # say "দাঁড়ি" / "comma" / "নতুন লাইন" -> punctuation (v2.8)
    "digits": "keep",            # keep | bangla (০-৯) | english (0-9)
    "keep_history": True,
    "typing_bar": True,          # Avro-style floating bar, top right (v2.9)
    "bar_pos": None,             # [x, y] after the user drags it
    "bar_position": "top-right", # preset spot (BAR_POSITIONS); "hidden" = no bar
    "typing_suggestions": True,  # Avro-style dictionary suggestions while typing Bangla (v2.9)
    "phonetic_key": "F12",       # Avro-style Bangla typing on/off key ("" = feature off) - v2.9        # save dictations to history.json (searchable History window)
    "stats": {"total_words": 0, "day": "", "today_words": 0},
    "sounds": True,
    "autostart": False,
    "auto_update": True,         # silently download + install new GitHub releases
    "theme": "light",            # light | dark | system
    "popup_position": "bottom-center",  # where the listening popup appears (see POSITIONS)
    "first_run": True,
}


def load_config():
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
    except FileNotFoundError:
        pass
    except Exception:
        log.exception("bad config, using defaults")
    if cfg.get("engine") not in ("mixed", "bangla"):
        cfg["engine"] = "mixed"
    return cfg


def save_config(cfg):
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart_command():
    if FROZEN:
        return f'"{sys.executable}" --tray'
    pyw = Path(sys.executable).with_name("pythonw.exe")
    return f'"{pyw if pyw.exists() else sys.executable}" "{Path(__file__).resolve()}" --tray'


def autostart_registered() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_ID)
            return True
    except OSError:
        return False


def set_autostart(enabled: bool):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, APP_ID, 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(k, APP_ID)
            except FileNotFoundError:
                pass


def disable_old_autostarts():
    """Older builds started themselves in other ways: v1 ("Bangla Voice to Text", BanglaVoiceToText.exe)
    put a shortcut in the Startup folder, and install-startup.ps1 added a Kothok.lnk there. Those ran next
    to Kothok's own Run-key entry, so two apps came up at login. Such shortcuts are renamed to
    *.disabled-by-kothok (not deleted) and old v1 Run entries are removed. Returns what was changed."""
    changed = []
    startup = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    names = ("banglavoicetotext.exe", "kothok.exe")
    try:
        for lnk in startup.glob("*.lnk"):
            raw = lnk.read_bytes().lower()
            if any(n.encode("ascii") in raw or n.encode("utf-16-le") in raw for n in names):
                target = lnk.with_name(lnk.name + ".disabled-by-kothok")
                lnk.replace(target)
                changed.append(lnk.name)
    except OSError:
        log.exception("startup folder cleanup")
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
            i, old = 0, []
            while True:
                try:
                    name, value, _ = winreg.EnumValue(k, i)
                except OSError:
                    break
                if name != APP_ID and "banglavoicetotext.exe" in str(value).lower():
                    old.append(name)
                i += 1
            for name in old:
                winreg.DeleteValue(k, name)
                changed.append("Run\\" + name)
    except OSError:
        log.exception("run key cleanup")
    if changed:
        log.info("disabled old autostart entries: %s", changed)
    return changed


# --------------------------------------------------------------------------- auto update
def _ver(text: str):
    return tuple(int(n) for n in re.findall(r"\d+", text)[:3]) or (0,)


class Updater:
    """Checks GitHub releases in the background. A newer release's app-only zip is downloaded and
    unpacked into a staging folder; the app swaps the files in (and restarts) once the user is idle.
    Models, config.json and history.json are never touched."""

    CHECK_EVERY = 6 * 3600

    def __init__(self, app):
        self.app = app
        self.staging = DATA / "_update"
        self.ready = None   # (version, folder with the new files)

    @staticmethod
    def supported():
        # only the portable exe, and only when its folder is writable (config lives next to it)
        return FROZEN and DATA == ROOT

    def start(self):
        if self.supported():
            threading.Thread(target=self._loop, name="Updater", daemon=True).start()

    def _loop(self):
        time.sleep(90)  # let the engine load first
        while True:
            if self.app.cfg.get("auto_update", True) and not self.ready:
                try:
                    self.check()
                except Exception as exc:
                    log.info("update check failed: %s", exc)
            time.sleep(self.CHECK_EVERY)

    def check(self):
        import urllib.request
        import zipfile
        req = urllib.request.Request(f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest",
                                     headers={"User-Agent": f"{APP_ID}/{VERSION}",
                                              "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            rel = json.loads(r.read().decode("utf-8"))
        latest = rel.get("tag_name", "")
        if rel.get("draft") or rel.get("prerelease") or _ver(latest) <= _ver(VERSION):
            return
        asset = next((a for a in rel.get("assets", []) if a.get("name") == UPDATE_ASSET), None)
        if not asset:
            log.info("release %s has no %s", latest, UPDATE_ASSET)
            return
        log.info("downloading update %s", latest)
        import shutil
        if self.staging.exists():
            shutil.rmtree(self.staging, ignore_errors=True)
        self.staging.mkdir(parents=True)
        zpath = self.staging / UPDATE_ASSET
        dl = urllib.request.Request(asset["browser_download_url"], headers={"User-Agent": f"{APP_ID}/{VERSION}"})
        with urllib.request.urlopen(dl, timeout=60) as r, open(zpath, "wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
        if asset.get("size") and zpath.stat().st_size != asset["size"]:
            raise OSError("download incomplete")
        with zipfile.ZipFile(zpath) as z:
            z.extractall(self.staging / "new")
        zpath.unlink()
        exe = next((self.staging / "new").rglob("Kothok.exe"), None)
        if not exe:
            raise OSError("Kothok.exe missing in update")
        self.ready = (latest, exe.parent)
        log.info("update %s ready in %s", latest, exe.parent)
        self.app.ui.put(("update", latest))

    def apply(self):
        """Write a tiny batch file that waits for us to exit, copies the new files, and restarts."""
        import subprocess
        import tempfile
        version, src = self.ready
        script = Path(tempfile.gettempdir()) / f"kothok-update-{os.getpid()}.cmd"
        lines = [
            "@echo off",
            ":wait",
            f'tasklist /FI "PID eq {os.getpid()}" | find "{os.getpid()}" >nul && (timeout /t 1 /nobreak >nul & goto wait)',
            f'robocopy "{src}" "{ROOT}" /E /XD models /XF config.json app.log history.json typing_learned.json typing_usage.json /R:10 /W:1 /NFL /NDL /NJH /NJS >nul',
            f'rmdir /s /q "{self.staging}"',
            f'start "" "{ROOT / "Kothok.exe"}" --tray',
            'del "%~f0"',
        ]
        script.write_text("".join(x + chr(13) + chr(10) for x in lines), encoding="utf-8")
        subprocess.Popen(["cmd.exe", "/c", str(script)], creationflags=0x08000000 | 0x00000008,  # no window, detached
                         close_fds=True)
        log.info("installing update %s and restarting", version)


# --------------------------------------------------------------------------- speech engines
def _threads():
    return max(1, min(4, (os.cpu_count() or 2) // 2))


def _find(folder: Path, pattern: str):
    hits = sorted(folder.glob(pattern))
    return hits[0] if hits else None


ENGINE_LABELS = {
    "mixed": "Bangla + English",
    # "whisper": "Bangla + English (best quality)",  # disabled: turbo engine, see WhisperEngine
    "bangla": "Bangla streaming (fast, Bangla only)",
}
LANG_LABELS = {"auto": "Auto — Bangla + English (recommended)", "bn": "Bangla only", "en": "English only"}


def engine_available(name):
    if name == "mixed":
        d = MODELS / "lid"
        return engine_available("bangla") and bool(d.exists() and _find(d, "*encoder*.onnx")
                                                   and _find(d, "*decoder*.onnx") and _find(d, "*tokens.txt"))
    if name == "bangla":
        return all((MODELS / "bn" / f).exists() for f in ("encoder.onnx", "decoder.onnx", "joiner.onnx", "tokens.txt"))
    d = MODELS / "whisper"
    return bool(d.exists() and _find(d, "*encoder*.onnx") and _find(d, "*decoder*.onnx") and _find(d, "*tokens.txt"))


LIVE_CFG: dict = {}   # the running app's config; engines get a copy at load time, hotwords are read live


def _bpe_vocab(model_dir: Path) -> str:
    """The Bangla model ships only tokens.txt. Hotword boosting needs to split a word into the model's
    pieces, so a vocab is made from tokens.txt (longer pieces score higher = longest-match split)."""
    out = Path(os.environ.get("TEMP", str(model_dir))) / "kothok-bn-bpe.vocab"
    try:
        if not out.exists() or out.stat().st_mtime < (model_dir / "tokens.txt").stat().st_mtime:
            lines = []
            for line in (model_dir / "tokens.txt").read_text(encoding="utf-8").splitlines():
                tok = line.rsplit(" ", 1)[0]
                if tok and tok not in ("<blk>", "<sos/eos>", "<unk>", "__DUMMY__"):
                    lines.append(f"{tok}\t{-1.0 / len(tok):.4f}")
            out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return str(out)
    except OSError:
        log.exception("bpe vocab")
        return ""


class BanglaEngine:
    """Streaming zipformer (Vosk-derived) - low latency, live preview, Bangla script only."""

    def __init__(self, _cfg):
        import sherpa_onnx
        d = MODELS / "bn"
        vocab = _bpe_vocab(d)
        extra = dict(modeling_unit="bpe", bpe_vocab=vocab, hotwords_score=2.0) if vocab else {}
        self.rec = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=str(d / "tokens.txt"), encoder=str(d / "encoder.onnx"),
            decoder=str(d / "decoder.onnx"), joiner=str(d / "joiner.onnx"),
            num_threads=_threads(), sample_rate=16000, feature_dim=80,
            # beam search (was greedy_search) keeps 4 hypotheses -> fewer wrong letters/words, small CPU cost
            decoding_method="modified_beam_search", max_active_paths=4, enable_endpoint_detection=True,
            rule1_min_trailing_silence=2.4, rule2_min_trailing_silence=1.0, rule3_min_utterance_length=30,
            **extra,
        )
        self.hotwords_ok = bool(vocab)

    def session(self):
        hot = [w for w in hotword_list(LIVE_CFG) if re.search(r"[\u0980-\u09FF]", w)] if self.hotwords_ok else []
        return _BanglaSession(self.rec, "/".join(hot))


class _BanglaSession:
    def __init__(self, rec, hotwords=""):
        self.rec, self.done, self.sr = rec, [], 16000
        self.stream = None
        if hotwords:
            try:  # boost the user's own words while decoding
                self.stream = rec.create_stream(hotwords=hotwords)
            except Exception:
                log.exception("hotwords")
        if self.stream is None:
            self.stream = rec.create_stream()

    def _current(self):
        return self.rec.get_result(self.stream).strip()

    def feed(self, sr, samples):
        self.sr = sr
        self.stream.accept_waveform(sr, samples)
        while self.rec.is_ready(self.stream):
            self.rec.decode_stream(self.stream)
        if self.rec.is_endpoint(self.stream):
            t = self._current()
            if t:
                self.done.append(t)
            self.rec.reset(self.stream)

    def partial(self):
        return " ".join(self.done + [self._current()]).strip()

    def finish(self):
        self.stream.accept_waveform(self.sr, np.zeros(int(self.sr * 0.4), dtype=np.float32))
        self.stream.input_finished()
        while self.rec.is_ready(self.stream):
            self.rec.decode_stream(self.stream)
        t = self._current()
        if t:
            self.done.append(t)
        return " ".join(self.done)


class WhisperEngine:
    """Whisper large-v3-turbo (int8).
    DISABLED (2026-11-10): sherpa-onnx turns each token into text separately, so Bangla letters
    (split across byte-level tokens) are dropped -> empty output; auto language-ID also picked
    Hindi/Gujarati for Bangla speech, and output is truncated. Replaced by MixedEngine. Kept for reference."""
    CHUNK_SECONDS = 28

    def __init__(self, cfg):
        import sherpa_onnx
        d = MODELS / "whisper"
        enc = _find(d, "*encoder.int8.onnx") or _find(d, "*encoder*.onnx")
        dec = _find(d, "*decoder.int8.onnx") or _find(d, "*decoder*.onnx")
        lang = {"auto": ""}.get(cfg["language"], cfg["language"])
        self.rec = sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=str(enc), decoder=str(dec), tokens=str(_find(d, "*tokens.txt")),
            language=lang, task="transcribe", num_threads=max(2, (os.cpu_count() or 2) - 1),
            tail_paddings=600,
        )

    def session(self):
        return _WhisperSession(self.rec, self.CHUNK_SECONDS)


class _WhisperSession:
    def __init__(self, rec, chunk):
        self.rec, self.chunk, self.parts, self.sr = rec, chunk, [], 16000

    def feed(self, sr, samples):
        self.sr = sr
        self.parts.append(samples)

    def partial(self):
        return None

    def finish(self):
        if not self.parts:
            return ""
        audio = np.concatenate(self.parts)
        # Whisper hallucinates on silence ("Thank you", subtitles credits...) - skip quiet / tiny clips
        if len(audio) < self.sr * 0.35 or float(np.sqrt(np.mean(audio ** 2))) < 0.003:
            log.info("skipped: too short/quiet (%.2fs)", len(audio) / self.sr)
            return ""
        peak = float(np.max(np.abs(audio)))
        if 0 < peak < 0.5:
            audio = audio * min(4.0, 0.7 / peak)  # gentle normalisation for quiet mics
        out, step = [], int(self.sr * self.chunk)
        for i in range(0, len(audio), step):
            s = self.rec.create_stream()
            s.accept_waveform(self.sr, audio[i:i + step].astype(np.float32))
            self.rec.decode_stream(s)
            out.append(s.result.text.strip())
        return " ".join(t for t in out if t)


def to_16k(sr, x):
    if sr == 16000:
        return x.astype(np.float32)
    n = int(len(x) * 16000 / sr)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


def split_on_pauses(x, sr=16000, min_pause=0.36):
    """Cut a recording into phrases at pauses (simple adaptive energy VAD)."""
    hop = int(sr * 0.03)
    n = len(x) // hop
    if n == 0:
        return []
    rms = np.sqrt(np.mean(x[:n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    voiced = rms > max(float(np.percentile(rms, 15)) * 3, 0.006)
    need = int(min_pause / 0.03)
    spans, start, silent = [], None, 0
    for i, v in enumerate(voiced):
        if v:
            start = i if start is None else start
            silent = 0
        elif start is not None:
            silent += 1
            if silent >= need:
                spans.append((start, i - silent + 1)); start, silent = None, 0
    if start is not None:
        spans.append((start, n))
    return [x[max(0, (a - 6) * hop): min(len(x), (b + 10) * hop)] for a, b in spans if (b - a) * 0.03 >= 0.25]


class MixedEngine:
    """Bangla + English, fully offline.
    Bangla is written by the streaming Bangla model (accurate, Bangla script). Each phrase
    (split at short pauses) is language-checked by a small multilingual model (whisper base);
    phrases detected as English are written in English with punctuation."""

    def __init__(self, cfg):
        import sherpa_onnx
        self.bangla = BanglaEngine(cfg)
        d = MODELS / "lid"
        enc = _find(d, "*encoder.int8.onnx") or _find(d, "*encoder*.onnx")
        dec = _find(d, "*decoder.int8.onnx") or _find(d, "*decoder*.onnx")
        self.en = sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=str(enc), decoder=str(dec), tokens=str(_find(d, "*tokens.txt")),
            language="", task="transcribe", num_threads=max(2, (os.cpu_count() or 2) - 1))

    def session(self):
        return _MixedSession(self)


class _MixedSession:
    def __init__(self, eng):
        self.eng, self.live, self.parts = eng, eng.bangla.session(), []

    def feed(self, sr, samples):
        self.live.feed(sr, samples)          # live Bangla preview in the overlay
        self.parts.append(to_16k(sr, samples))

    def partial(self):
        return self.live.partial()

    def _bangla(self, seg):
        s = self.eng.bangla.session()
        s.feed(16000, seg)
        return s.finish()

    def finish(self):
        if not self.parts:
            return ""
        audio = np.concatenate(self.parts)
        out = []
        segs = split_on_pauses(audio)
        for seg in segs:
            s = self.eng.en.create_stream()
            s.accept_waveform(16000, seg)
            self.eng.en.decode_stream(s)
            lang = s.result.lang.strip("<|> ")
            english = s.result.text.strip()
            if lang == "en" and re.search(r"[A-Za-z]", english):
                # ("Thank you." on silence is a known phantom - but only drop it when it is the whole
                #  recording; inside longer speech it was really said. Was: clean_text on every phrase.)
                out.append(clean_text(english) if len(segs) == 1 else re.sub(r"\s+", " ", english))
                log.info("phrase %.1fs -> en", len(seg) / 16000)
            else:
                out.append(self._bangla(seg))
                log.info("phrase %.1fs -> bn (detected %s)", len(seg) / 16000, lang)
        text = " ".join(t for t in out if t)
        if not text:  # VAD found nothing usable - fall back to the live Bangla result
            text = self.live.finish()
        return text


def load_audio_file(path: str) -> np.ndarray:
    """Any audio file -> 16 kHz mono float32. soundfile reads wav, mp3, ogg/opus (WhatsApp), flac;
    other formats (m4a, mp4, aac, amr...) work when ffmpeg is installed on the PC."""
    try:
        import soundfile as sf
        data, sr = sf.read(path, dtype="float32", always_2d=True)
        return to_16k(sr, data.mean(axis=1))
    except Exception as exc:
        log.info("soundfile could not read %s: %s", path, exc)
    import shutil
    import subprocess
    ff = shutil.which("ffmpeg")
    if ff:
        r = subprocess.run([ff, "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                           capture_output=True, creationflags=0x08000000)
        if r.returncode == 0 and r.stdout:
            return np.frombuffer(r.stdout, dtype=np.float32).copy()
    raise ValueError("এই ফাইলটা পড়া গেল না। wav, mp3, ogg / opus (WhatsApp) বা flac দিন।\n"
                     "(m4a / mp4-এর জন্য পিসিতে ffmpeg থাকতে হবে।)")


def audio_blocks(x: np.ndarray, sr=16000, size=20.0):
    """Cut long audio into ~20 s blocks, each cut at the quietest moment of its last 5 s (not mid-word)."""
    hop, i, n = int(sr * 0.03), 0, len(x)
    while i < n:
        end = i + int(sr * size)
        if end >= n:
            yield x[i:]; return
        lo = end - int(sr * 5)
        seg = x[lo:end][: (end - lo) // hop * hop].reshape(-1, hop)
        cut = lo + int(np.argmin(np.sqrt(np.mean(seg ** 2, axis=1)))) * hop + hop // 2
        yield x[i:cut]
        i = cut


# "whisper": WhisperEngine disabled - see its docstring
ENGINES = {"mixed": MixedEngine, "bangla": BanglaEngine}

HALLUCINATIONS = re.compile(
    r"^(thank you\.?|thanks for watching!?|subtitles? by.*|ধন্যবাদ।?|\[.*\]|\(.*\))$", re.IGNORECASE)


def apply_word_fixes(text: str, rules: str) -> str:
    """User dictionary: lines like "কতক = কথক" or "rotex it = rotexit". Whole-word, case-insensitive."""
    for line in (rules or "").splitlines():
        if "=" not in line or line.strip().startswith("#"):
            continue
        wrong, right = (p.strip() for p in line.split("=", 1))
        if wrong:
            text = re.sub(r"(?<!\w)" + re.escape(wrong) + r"(?!\w)", lambda m: right, text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip()


# Spoken punctuation (v2.8). Longest phrases first so "প্রশ্নবোধক চিহ্ন" wins over "প্রশ্নবোধক".
VOICE_COMMANDS = [
    ("নতুন অনুচ্ছেদ", "\n\n"), ("new paragraph", "\n\n"),
    ("নতুন লাইন", "\n"), ("new line", "\n"), ("next line", "\n"),
    ("প্রশ্নবোধক চিহ্ন", "?"), ("প্রশ্নবোধক", "?"), ("question mark", "?"),
    ("বিস্ময়সূচক চিহ্ন", "!"), ("বিস্ময়সূচক", "!"), ("exclamation mark", "!"),
    ("দাঁড়ি", "।"), ("দারি", "।"), ("দাড়ি", "।"), ("full stop", "."), ("period", "."),
    ("কমা", ","), ("comma", ","), ("কোলন", ":"), ("colon", ":"),
    ("সেমিকোলন", ";"), ("semicolon", ";"), ("হাইফেন", "-"), ("hyphen", "-"),
]
BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
EN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def apply_voice_commands(text: str) -> str:
    for phrase, mark in VOICE_COMMANDS:
        text = re.sub(r"[ \t]*(?<!\w)" + re.escape(phrase) + r"(?!\w)[ \t]*",
                      lambda m: mark if mark.startswith("\n") else mark + " ", text, flags=re.I)
    text = re.sub(r"[ \t]+([।.,?!:;])", r"\1", text)      # no space before a mark
    text = re.sub(r"[ \t]*\n[ \t]*", "\n", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip(" \t")


def hotword_list(cfg) -> list:
    return [w.strip() for w in (cfg.get("hotwords") or "").splitlines() if w.strip() and not w.strip().startswith("#")]


# Bangla letters that sound (almost) the same - used to match a misheard word to one of the user's hotwords
_SOUNDALIKE = str.maketrans({"থ": "ত", "ধ": "দ", "ভ": "ব", "ফ": "প", "খ": "ক", "ঘ": "গ", "ছ": "চ", "ঝ": "জ",
                             "ঠ": "ট", "ঢ": "ড", "শ": "স", "ষ": "স", "ণ": "ন", "য": "জ", "ড়": "র", "ঢ়": "র",
                             "ী": "ি", "ূ": "ু", "ঈ": "ই", "ঊ": "উ", "ৎ": "ত", "ং": "ঙ", "়": None, "্": None})


def _sound_key(word: str) -> str:
    w = re.sub(r"[^\wঀ-৿]|[।]", "", word.lower())   # keep Bangla vowel signs (\w drops them)
    w = w.replace("ড়", "র").replace("ঢ়", "র")   # ড় ঢ় typed as two characters
    return w.translate(_SOUNDALIKE)


def apply_hotwords(text: str, words: list) -> str:
    """After decoding: words (or 2-3 word runs, "rotex it") that sound like one of the user's hotwords
    become that hotword. Exact sound-alike = replaced; otherwise only long words that are >=85% similar."""
    if not words or not text.strip():
        return text
    from difflib import SequenceMatcher
    targets = [(hw, _sound_key(hw), len(hw.split())) for hw in words if len(_sound_key(hw)) >= 3]
    toks = text.split(" ")
    out, i = [], 0
    while i < len(toks):
        best = None
        for hw, key, n in targets:
            for size in sorted({n, n + 1, max(1, n - 1)}, reverse=True):
                if i + size > len(toks):
                    continue
                chunk = toks[i:i + size]
                core = "".join(chunk)
                trail = re.search(r"[^\w]*$", chunk[-1]).group(0)
                k = _sound_key(core)
                if not k:
                    continue
                score = 1.0 if k == key else SequenceMatcher(None, k, key).ratio()
                if score == 1.0 or (len(key) >= 5 and score >= 0.85):
                    if best is None or (score, size) > (best[0], best[1]):
                        best = (score, size, hw + trail)
        if best:
            out.append(best[2]); i += best[1]
        else:
            out.append(toks[i]); i += 1
    return " ".join(out)


def snippet_map(cfg) -> dict:
    """"trigger = text" lines -> {trigger: text}; "\\n" in the text = new line."""
    out = {}
    for line in (cfg.get("snippets") or "").splitlines():
        if "=" not in line or line.strip().startswith("#"):
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().replace("\\n", "\n")
        if k and v:
            out[k] = v
    return out


def apply_snippets(text: str, snippets: dict) -> str:
    """Spoken triggers ("my address") expand in dictation too."""
    for k, v in sorted(snippets.items(), key=lambda kv: -len(kv[0])):
        text = re.sub(r"(?<!\w)" + re.escape(k) + r"(?!\w)", lambda m: v, text, flags=re.I)
    return text


def post_process(text: str, cfg) -> str:
    """Everything applied to a finished dictation: word fixes -> hotwords -> shortcuts -> voice commands -> digits."""
    try:
        text = apply_word_fixes(text, cfg.get("word_fixes", ""))
    except re.error:
        log.exception("word fixes")
    try:
        text = apply_hotwords(text, hotword_list(cfg))
        text = apply_snippets(text, snippet_map(cfg))
    except Exception:
        log.exception("hotwords / shortcuts")
    if cfg.get("voice_commands", True):
        text = apply_voice_commands(text)
    if cfg.get("digits") == "bangla":
        text = text.translate(BN_DIGITS)
    elif cfg.get("digits") == "english":
        text = text.translate(EN_DIGITS)
    return text


def clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    if HALLUCINATIONS.fullmatch(text):
        return ""
    return text


# --------------------------------------------------------------------------- sounds / icons
def _make_tone(path: Path, freqs):
    sr = 22050
    chunks = []
    for f in freqs:
        t = np.arange(int(sr * 0.07)) / sr
        env = np.minimum(1, np.minimum(t, t[::-1]) * 200)
        chunks.append(0.25 * np.sin(2 * np.pi * f * t) * env)
    data = (np.concatenate(chunks) * 32767).astype("<i2").tobytes()
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(data)


SOUND_DIR = Path(os.environ.get("TEMP", str(DATA))) / APP_ID
SOUNDS = {"start": (660, 990), "stop": (990, 660), "error": (300, 220)}


def play(name):
    try:
        import winsound
        p = SOUND_DIR / f"{name}.wav"
        if not p.exists():
            SOUND_DIR.mkdir(parents=True, exist_ok=True)
            _make_tone(p, SOUNDS[name])
        winsound.PlaySound(str(p), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    except Exception:
        log.exception("sound")


def make_icon(state="idle", size=64):
    """Kothok logo v2: green gradient tile, white speech bubble with sound-wave bars, red sun dot.
    State: idle=green bars + red sun, rec=red bars + white-ringed sun, busy=amber, error=grey."""
    from PIL import Image, ImageDraw
    sun = {"idle": "#f42a41", "rec": "#ff1f3d", "busy": "#f59e0b", "error": "#9ca3af"}[state]
    bars = {"idle": "#006a4e", "rec": "#e11d2e", "busy": "#b45309", "error": "#6b7280"}[state]
    s = 512
    top, bottom = (0x14, 0xa8, 0x63), (0x00, 0x5c, 0x43)
    grad = Image.new("RGBA", (1, s))
    for y in range(s):
        t = y / (s - 1)
        grad.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)) + (255,))
    grad = grad.resize((s, s))
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle((8, 8, s - 8, s - 8), radius=118, fill=255)
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    img.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(img)
    # speech bubble with a tail at the bottom left
    d.rounded_rectangle((88, 132, 424, 372), radius=84, fill="white")
    d.polygon([(150, 340), (122, 430), (236, 362)], fill="white")
    # sound wave
    for cx, h in ((172, 56), (214, 112), (256, 160), (298, 112), (340, 56)):
        d.rounded_rectangle((cx - 13, 252 - h / 2, cx + 13, 252 + h / 2), radius=13, fill=bars)
    # red sun (Bangladesh flag)
    if state == "rec":
        d.ellipse((350, 52, 466, 168), fill="white")
    d.ellipse((362, 64, 454, 156), fill=sun)
    return img.resize((size, size), Image.LANCZOS)


def make_icon_v1(state="idle", size=64):
    """Kept for reference (replaced by the speech-bubble logo above).
    Kothok logo: flag-green tile, red sun, white microphone, shapla petals.
    State tints the sun: idle=red (flag), rec=bright red + white ring, busy=amber, error=grey."""
    from PIL import Image, ImageDraw
    sun = {"idle": "#f42a41", "rec": "#ff1f3d", "busy": "#f59e0b", "error": "#6b7280"}[state]
    s = 512
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((8, 8, s - 8, s - 8), radius=112, fill="#006a4e")
    # shapla (water lily) petals fanning out from the base, behind the sun
    import math
    base_x, base_y = 256, 452
    for ang, length, colour in ((-64, 250, "#0b7a5a"), (64, 250, "#0b7a5a"),
                                (-34, 300, "#12936c"), (34, 300, "#12936c"), (0, 330, "#18a679")):
        a = math.radians(ang)
        pts = []
        for i in range(41):  # vesica petal: pointed at both ends
            t = i / 40
            half = 58 * math.sin(math.pi * t)
            along = length * t
            for sign in (1,):
                pts.append((along, sign * half))
        pts += [(along, -half) for along, half in reversed(pts)]
        d.polygon([(base_x + x * math.sin(a) + y * math.cos(a), base_y - x * math.cos(a) + y * math.sin(a))
                   for x, y in pts], fill=colour)
    if state == "rec":
        d.ellipse((76, 56, 436, 416), outline="#ffffff", width=14)
    d.ellipse((106, 86, 406, 386), fill=sun)
    w = "white"
    d.rounded_rectangle((216, 136, 296, 276), radius=40, fill=w)
    d.arc((176, 196, 336, 316), 0, 180, fill=w, width=18)
    d.line((256, 316, 256, 352), fill=w, width=18)
    d.rounded_rectangle((212, 346, 300, 362), radius=8, fill=w)
    return img.resize((size, size), Image.LANCZOS)


# --------------------------------------------------------------------------- overlay
class Overlay:
    """Small floating pill near the bottom of the screen. Never takes keyboard focus."""
    W, H = 360, 46
    KEY = "#010203"

    def __init__(self, root):
        self.top = tk.Toplevel(root)
        self.top.overrideredirect(True)
        self.top.attributes("-topmost", True)
        self.top.configure(bg=self.KEY)
        self.top.attributes("-transparentcolor", self.KEY)
        self.c = tk.Canvas(self.top, width=self.W, height=self.H, bg=self.KEY, highlightthickness=0)
        self.c.pack()
        self._pill(2, 2, self.W - 2, self.H - 2, 21, fill="#1f2430")
        self.dot = self.c.create_oval(16, 16, 30, 30, fill="#e53935", outline="")
        self.label = self.c.create_text(42, self.H // 2, anchor="w", fill="white", font=("Nirmala UI", 11),
                                        text="", width=self.W - 130)
        # live sound bars on the right, driven by the microphone level while listening
        self.level, self.heights = 0.0, [3.0] * 5
        self.bars = [self.c.create_rectangle(0, 0, 0, 0, fill="#22c55e", outline="") for _ in range(5)]
        # was always bottom centre: sw, sh = screen size; geometry(+{(sw - W) // 2}+{sh - H - 90})
        self.place("bottom-center")
        self.top.update_idletasks()
        self.hwnd = user32.GetParent(self.top.winfo_id()) or self.top.winfo_id()
        GWL_EXSTYLE, WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW, WS_EX_TOPMOST = -20, 0x08000000, 0x80, 0x8
        ex = user32.GetWindowLongPtrW(self.hwnd, GWL_EXSTYLE)
        user32.SetWindowLongPtrW(self.hwnd, GWL_EXSTYLE, ex | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST)
        self.visible = False
        self.pulse_on = True
        self.hide()
        self._tick()
        self._animate()

    def place(self, position):
        """Put the popup at a corner/edge of the work area (screen minus taskbar)."""
        r = wintypes.RECT()
        if not user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0):  # SPI_GETWORKAREA
            r.left, r.top = 0, 0
            r.right, r.bottom = self.top.winfo_screenwidth(), self.top.winfo_screenheight()
        m = 16
        x = {"bottom-right": r.right - self.W - m, "bottom-left": r.left + m}.get(
            position, (r.left + r.right - self.W) // 2)
        y = r.top + m if position == "top-center" else r.bottom - self.H - (m if position in ("bottom-right", "bottom-left") else 40)
        self.top.geometry(f"{self.W}x{self.H}+{x}+{y}")
        if getattr(self, "hwnd", None):  # Tk ignores geometry changes once Win32 has shown the window
            SWP_NOSIZE, SWP_NOZORDER, SWP_NOACTIVATE = 1, 4, 0x10
            user32.SetWindowPos(self.hwnd, None, x, y, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)

    def _pill(self, x1, y1, x2, y2, r, **kw):
        c = self.c
        c.create_oval(x1, y1, x1 + 2 * r, y2, outline="", **kw)
        c.create_oval(x2 - 2 * r, y1, x2, y2, outline="", **kw)
        c.create_rectangle(x1 + r, y1, x2 - r, y2, outline="", **kw)

    def show(self, text, colour="#e53935"):
        self.c.itemconfigure(self.label, text=text)
        self.c.itemconfigure(self.dot, fill=colour)
        self.colour = colour
        if not self.visible:
            SW_SHOWNOACTIVATE, HWND_TOPMOST, SWP_NOMOVE, SWP_NOSIZE, SWP_NOACTIVATE = 4, -1, 2, 1, 0x10
            user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
            user32.SetWindowPos(self.hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
            self.visible = True

    def text(self, text):
        """Live preview: one line only, showing the newest words (it used to wrap and spill out of the pill)."""
        from tkinter import font as tkfont
        if not hasattr(self, "_font"):
            self._font = tkfont.Font(family="Nirmala UI", size=11)
        room = self.W - 140
        text = " ".join(text.split())
        if self._font.measure(text) > room:
            words = text.split(" ")
            while len(words) > 1 and self._font.measure("… " + " ".join(words)) > room:
                words.pop(0)
            text = "… " + " ".join(words)
        self.c.itemconfigure(self.label, text=text)

    def hide(self):
        user32.ShowWindow(self.hwnd, 0)
        self.visible = False

    def _animate(self):
        import random
        listening = self.visible and getattr(self, "colour", "") == "#e53935"
        level = min(1.0, self.level * 12) if listening else 0.0
        for i, bar in enumerate(self.bars):
            if not listening:
                self.c.coords(bar, 0, 0, 0, 0)
                continue
            shape = (0.55, 0.85, 1.0, 0.85, 0.55)[i]
            target = 3 + 24 * level * shape * random.uniform(0.6, 1.0)
            self.heights[i] += (target - self.heights[i]) * 0.45
            h, x = self.heights[i], self.W - 78 + i * 11
            self.c.coords(bar, x, self.H / 2 - h / 2, x + 5, self.H / 2 + h / 2)
        self.top.after(50, self._animate)

    def _tick(self):
        if self.visible:
            self.pulse_on = not self.pulse_on
            self.c.itemconfigure(self.dot, fill=self.colour if self.pulse_on else "#1f2430")
        self.top.after(450, self._tick)


BAR_POSITIONS = {"hidden": "Hidden", "top-right": "Top right", "top-center": "Top centre", "top-left": "Top left",
                 "bottom-right": "Bottom right", "bottom-left": "Bottom left"}


class TypingBarV1:  # pragma: no cover - first bar design (canvas shapes, emoji mic), replaced by TypingBar
    """Avro-style small floating bar (v2.9), top-right by default, draggable, never takes focus:
    [logo] [বাংলা / English]  [mic].  Click the language to switch typing, the mic to dictate."""
    W, H = 196, 36
    KEY = "#010203"

    def __init__(self, root, app):
        from PIL import ImageTk
        self.app = app
        self.top = tk.Toplevel(root)
        self.top.overrideredirect(True)
        self.top.title("Kothok bar")
        self.top.attributes("-topmost", True)
        self.top.configure(bg=self.KEY)
        self.top.attributes("-transparentcolor", self.KEY)
        c = self.c = tk.Canvas(self.top, width=self.W, height=self.H, bg=self.KEY, highlightthickness=0)
        c.pack()
        Overlay._pill(self, 1, 1, self.W - 1, self.H - 1, 17, fill="#0d1210")
        self._img = ImageTk.PhotoImage(make_icon("idle", 64).resize((24, 24)))
        self.logo = c.create_image(20, self.H // 2, image=self._img)
        # language "button"
        self.lang_bg = c.create_rectangle(38, 6, 128, self.H - 6, fill="#1b2420", outline="")
        self.lang = c.create_text(83, self.H // 2, text="English", fill="white", font=("Nirmala UI", 11, "bold"))
        # mic "button"
        self.mic_bg = c.create_oval(140, 5, 166, self.H - 5, fill="#1b2420", outline="")
        self.mic = c.create_text(153, self.H // 2, text="🎙", fill="white", font=("Segoe UI Emoji", 11))
        self.grip = c.create_text(182, self.H // 2, text="⋮", fill="#5f6b66", font=("Segoe UI", 12, "bold"))
        for item in (self.lang_bg, self.lang):
            c.tag_bind(item, "<Button-1>", lambda e: app.toggle_phonetic())
        for item in (self.mic_bg, self.mic):
            c.tag_bind(item, "<Button-1>", lambda e: app.bar_mic())
        for item in (self.logo, self.grip):  # drag the bar by its logo / grip
            c.tag_bind(item, "<Button-1>", self._drag_start)
            c.tag_bind(item, "<B1-Motion>", self._drag)
            c.tag_bind(item, "<ButtonRelease-1>", self._drag_end)
        self.top.update_idletasks()
        self.hwnd = user32.GetParent(self.top.winfo_id()) or self.top.winfo_id()
        ex = user32.GetWindowLongPtrW(self.hwnd, -20)
        user32.SetWindowLongPtrW(self.hwnd, -20, ex | 0x08000000 | 0x80 | 0x8)  # NOACTIVATE|TOOLWINDOW|TOPMOST
        self.move(*(app.cfg.get("bar_pos") or self.default_pos(app.cfg.get("bar_position", "top-right"))))
        self.refresh()

    def default_pos(self, where="top-right"):
        r = wintypes.RECT()
        user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)  # work area
        x = {"top-left": r.left + 140, "bottom-left": r.left + 16, "top-center": (r.left + r.right - self.W) // 2,
             "bottom-right": r.right - self.W - 16}.get(where, r.right - self.W - 140)
        y = r.bottom - self.H - 70 if where.startswith("bottom") else r.top + 10
        return x, y

    def move(self, x, y):
        self.x, self.y = int(x), int(y)
        user32.SetWindowPos(self.hwnd, None, self.x, self.y, 0, 0, 0x1 | 0x4 | 0x10)

    def _drag_start(self, e):
        self._off = (e.x_root - self.x, e.y_root - self.y)

    def _drag(self, e):
        self.move(e.x_root - self._off[0], e.y_root - self._off[1])

    def _drag_end(self, e):
        self.app.cfg["bar_pos"] = [self.x, self.y]; self.app.persist()  # dragged: overrides the preset

    def refresh(self):
        on = self.app.typer.enabled
        self.c.itemconfigure(self.lang, text="বাংলা" if on else "English")
        self.c.itemconfigure(self.lang_bg, fill=C_ACCENT if on else "#1b2420")
        rec = self.app.recording
        self.c.itemconfigure(self.mic_bg, fill="#e53935" if rec else ("#f59e0b" if self.app.busy else "#1b2420"))

    def show(self, visible):
        if visible:
            user32.ShowWindow(self.hwnd, 4)  # SW_SHOWNOACTIVATE
            user32.SetWindowPos(self.hwnd, wintypes.HWND(-1), 0, 0, 0, 0, 0x1 | 0x2 | 0x10)
        else:
            user32.ShowWindow(self.hwnd, 0)


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD), ("hwndActive", wintypes.HWND),
                ("hwndFocus", wintypes.HWND), ("hwndCapture", wintypes.HWND), ("hwndMenuOwner", wintypes.HWND),
                ("hwndMoveSize", wintypes.HWND), ("hwndCaret", wintypes.HWND), ("rcCaret", wintypes.RECT)]


EXTERNAL_IME_NAMES = ("avro keyboard.exe", "avro.exe", "openbangla-keyboard.exe", "openbangla keyboard.exe")


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]


def external_bangla_keyboard():
    """Name of a running Avro Keyboard / OpenBangla process, or "" (v2.11.1)."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if not snap or snap == wintypes.HANDLE(-1).value:
        return ""
    try:
        pe = PROCESSENTRY32W(dwSize=ctypes.sizeof(PROCESSENTRY32W))
        ok = k32.Process32FirstW(snap, ctypes.byref(pe))
        while ok:
            name = pe.szExeFile.lower()
            if name in EXTERNAL_IME_NAMES or name.startswith("avro"):
                return pe.szExeFile
            ok = k32.Process32NextW(snap, ctypes.byref(pe))
    finally:
        k32.CloseHandle(snap)
    return ""


class _VARIANT(ctypes.Structure):
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort),
                ("val", ctypes.c_longlong)]


_ole_ready = False


def caret_position_msaa():
    """Caret rect via MSAA (OBJID_CARET) - works in Chrome, Edge, Electron, Word, new Notepad, where
    GetGUIThreadInfo reports nothing or a stale caret (v2.11.1: suggestions used to pop up at the mouse)."""
    global _ole_ready
    if not _ole_ready:
        ctypes.windll.ole32.CoInitialize(None); _ole_ready = True
    gti = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    fg = user32.GetForegroundWindow()
    tid = user32.GetWindowThreadProcessId(fg, None)
    hwnd = gti.hwndFocus if user32.GetGUIThreadInfo(tid, ctypes.byref(gti)) and gti.hwndFocus else fg
    # IID_IAccessible {618736E0-3C3D-11CF-810C-00AA00389B71}
    iid = (ctypes.c_byte * 16).from_buffer_copy(
        (0x618736E0).to_bytes(4, "little") + (0x3C3D).to_bytes(2, "little") + (0x11CF).to_bytes(2, "little")
        + bytes([0x81, 0x0C, 0x00, 0xAA, 0x00, 0x38, 0x9B, 0x71]))
    acc = ctypes.c_void_p()
    if ctypes.windll.oleacc.AccessibleObjectFromWindow(hwnd, ctypes.c_long(-8), ctypes.byref(iid), ctypes.byref(acc)) or not acc:
        return None
    try:
        vtbl = ctypes.cast(ctypes.cast(acc, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        LP = ctypes.POINTER(ctypes.c_long)
        loc = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, LP, LP, LP, LP, _VARIANT)(vtbl[22])
        x, y, w, h = ctypes.c_long(), ctypes.c_long(), ctypes.c_long(), ctypes.c_long()
        if loc(acc, ctypes.byref(x), ctypes.byref(y), ctypes.byref(w), ctypes.byref(h), _VARIANT(vt=3)) != 0:
            return None
        if (x.value, y.value) == (0, 0) or h.value <= 0 or h.value > 200:
            return None
        r = wintypes.RECT(); user32.GetWindowRect(fg, ctypes.byref(r))
        if not (r.left - 50 <= x.value <= r.right + 50 and r.top - 50 <= y.value <= r.bottom + 50):
            return None  # stale caret from another window
        return x.value, y.value + h.value + 4
    finally:
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])(acc)


def caret_position():
    """Screen position just below the text cursor, or None."""
    try:
        p = caret_position_msaa()
        if p:
            return p
    except Exception:
        log.exception("caret msaa")
    try:
        gti = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
        tid = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
        if user32.GetGUIThreadInfo(tid, ctypes.byref(gti)) and gti.hwndCaret:
            pt = wintypes.POINT(gti.rcCaret.left, gti.rcCaret.bottom)
            user32.ClientToScreen(gti.hwndCaret, ctypes.byref(pt))
            if pt.x or pt.y:
                return pt.x, pt.y + 4
    except Exception:
        log.exception("caret")
    return None


class CandidateWindow:
    """Avro-style suggestion list shown while a Bangla word is being typed. Never takes focus."""

    def __init__(self, root):
        self.top = tk.Toplevel(root)
        self.top.overrideredirect(True)
        self.top.title("Kothok suggestions")
        self.top.attributes("-topmost", True)
        self.top.configure(bg="#26332d")
        self.frame = tk.Frame(self.top, bg="#111915")
        self.frame.pack(padx=1, pady=1)
        self.rows = []
        self.hint = tk.Label(self.frame, text="↑ ↓ বাছাই   •   Space লিখুন", bg="#111915", fg="#6f7d76",
                             font=("Nirmala UI", 9), anchor="w")
        self.top.update_idletasks()
        self.hwnd = user32.GetParent(self.top.winfo_id()) or self.top.winfo_id()
        ex = user32.GetWindowLongPtrW(self.hwnd, -20)
        user32.SetWindowLongPtrW(self.hwnd, -20, ex | 0x08000000 | 0x80 | 0x8)
        try:
            ctypes.windll.dwmapi.DwmSetWindowAttribute(self.hwnd, 33, ctypes.byref(ctypes.c_int(3)), 4)  # small round
        except Exception:
            pass
        self.visible = False
        self.anchor = None
        user32.ShowWindow(self.hwnd, 0)

    def show(self, cands, sel):
        if not cands:
            return self.hide()
        while len(self.rows) < len(cands):
            self.rows.append(tk.Label(self.frame, font=("Nirmala UI", 13), anchor="w", padx=10, pady=1))
        self.hint.pack_forget()
        for i, row in enumerate(self.rows):
            if i < len(cands):
                on = i == sel
                row.configure(text=f"{i + 1}.  {cands[i]}", bg=C_ACCENT if on else "#111915",
                              fg="white" if on else "#d6e2dc")
                row.pack(fill="x")
            else:
                row.pack_forget()
        self.hint.pack(fill="x", padx=10, pady=(2, 4))
        if not self.visible:
            self.anchor = caret_position()
            if not self.anchor:
                pt = wintypes.POINT(); user32.GetCursorPos(ctypes.byref(pt))
                self.anchor = (pt.x + 16, pt.y + 20)
        self.top.update_idletasks()
        w, h = self.top.winfo_reqwidth(), self.top.winfo_reqheight()
        r = wintypes.RECT(); user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)
        x = min(max(self.anchor[0], r.left), r.right - w)
        y = self.anchor[1] if self.anchor[1] + h <= r.bottom else self.anchor[1] - h - 30
        user32.SetWindowPos(self.hwnd, wintypes.HWND(-1), x, y, 0, 0, 0x1 | 0x10 | 0x40)  # NOSIZE|NOACTIVATE|SHOW
        self.visible = True

    def hide(self):
        if self.visible:
            user32.ShowWindow(self.hwnd, 0)
            self.visible = False


def _font(name, size, index=0):
    from PIL import ImageFont
    for path in (Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / name,):
        try:
            return ImageFont.truetype(str(path), size, index=index)
        except OSError:
            pass
    return ImageFont.load_default()


class TypingBarV2:  # pragma: no cover - v2.9 bar, replaced by TypingBar below (v2.10)
    """Avro-style floating bar (v2.9, redesigned): logo | বাংলা / EN switch | mic | grip.
    Drawn with Pillow at 3x and scaled down, so edges and text are smooth; Win11 rounds the window corners.
    Never takes focus (WS_EX_NOACTIVATE), so clicks keep the cursor in the app you are typing in."""
    W, H, S = 214, 40, 3

    def __init__(self, root, app):
        self.app = app
        self.top = tk.Toplevel(root)
        self.top.overrideredirect(True)
        self.top.title("Kothok bar")
        self.top.attributes("-topmost", True)
        self.lbl = tk.Label(self.top, bd=0, highlightthickness=0, bg="#111915")
        self.lbl.pack()
        self.hover, self._key, self._off = None, None, None
        self.f_bn = _font("Nirmala.ttc", 15 * self.S, index=1)   # Nirmala UI Bold
        self.f_en = _font("segoeuib.ttf", 13 * self.S)
        self.logo = make_icon("idle", 128).resize((26 * self.S, 26 * self.S))
        self.lbl.bind("<Button-1>", self._down)
        self.lbl.bind("<B1-Motion>", self._drag)
        self.lbl.bind("<ButtonRelease-1>", self._up)
        self.lbl.bind("<Motion>", lambda e: self._set_hover(self._zone(e.x)))
        self.lbl.bind("<Leave>", lambda e: self._set_hover(None))
        self.top.update_idletasks()
        self.hwnd = user32.GetParent(self.top.winfo_id()) or self.top.winfo_id()
        ex = user32.GetWindowLongPtrW(self.hwnd, -20)
        user32.SetWindowLongPtrW(self.hwnd, -20, ex | 0x08000000 | 0x80 | 0x8)  # NOACTIVATE|TOOLWINDOW|TOPMOST
        try:  # Windows 11: smooth rounded corners (DWMWA_WINDOW_CORNER_PREFERENCE = ROUND)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(self.hwnd, 33, ctypes.byref(ctypes.c_int(2)), 4)
        except Exception:
            pass
        self.move(*(app.cfg.get("bar_pos") or self.default_pos(app.cfg.get("bar_position", "top-right"))))
        self.refresh()

    # zones (x in px): logo 0-40 | বাংলা 40-98 | EN 98-140 | mic 146-180 | grip 180-214
    def _zone(self, x):
        return "drag" if x < 40 or x >= 182 else "bn" if x < 98 else "en" if x < 142 else "mic"

    def _set_hover(self, z):
        if z != self.hover:
            self.hover = z; self.refresh()

    # The whole bar drags. A press that doesn't move more than 4 px is a click (acted on at release).
    # (was: drag only on the logo/grip, buttons acted on press - users grabbed the middle and it didn't move)
    def _down(self, e):
        self._off = (e.x_root - self.x, e.y_root - self.y)
        self._start, self._moved = (e.x_root, e.y_root), False

    def _drag(self, e):
        if not self._off:
            return
        if not self._moved and abs(e.x_root - self._start[0]) + abs(e.y_root - self._start[1]) > 4:
            self._moved = True
            self.lbl.configure(cursor="fleur")
        if self._moved:
            r = wintypes.RECT()  # keep the bar on screen
            user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)
            x = min(max(e.x_root - self._off[0], r.left - self.W + 60), r.right - 60)
            y = min(max(e.y_root - self._off[1], r.top), r.bottom - self.H)
            self.move(x, y)

    def _up(self, e):
        if not self._off:
            return
        self._off = None
        if self._moved:
            self.app.cfg["bar_pos"] = [self.x, self.y]; self.app.persist()
            self._key = None; self.refresh()
            return
        z = self._zone(e.x)
        if z == "bn" and not self.app.typer.enabled or z == "en" and self.app.typer.enabled:
            self.app.toggle_phonetic()
        elif z == "mic":
            self.app.bar_mic()

    def default_pos(self, where="top-right"):
        r = wintypes.RECT()
        user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)  # work area
        x = {"top-left": r.left + 140, "bottom-left": r.left + 16, "top-center": (r.left + r.right - self.W) // 2,
             "bottom-right": r.right - self.W - 16}.get(where, r.right - self.W - 140)
        y = r.bottom - self.H - 70 if where.startswith("bottom") else r.top + 10
        return x, y

    def move(self, x, y):
        self.x, self.y = int(x), int(y)
        user32.SetWindowPos(self.hwnd, None, self.x, self.y, 0, 0, 0x1 | 0x4 | 0x10)

    def show(self, visible):
        if visible:
            user32.ShowWindow(self.hwnd, 4)  # SW_SHOWNOACTIVATE
            user32.SetWindowPos(self.hwnd, wintypes.HWND(-1), 0, 0, 0, 0, 0x1 | 0x2 | 0x10)
        else:
            user32.ShowWindow(self.hwnd, 0)

    def refresh(self):
        a = self.app
        mic = "rec" if a.recording else "busy" if a.busy else "idle"
        key = (a.typer.enabled, mic, self.hover)
        if key == self._key:
            return
        self._key = key
        from PIL import Image, ImageDraw, ImageTk
        s = self.S
        im = Image.new("RGB", (self.W * s, self.H * s), "#111915")
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, self.W * s - 1, self.H * s - 1), outline="#26332d", width=s)
        im.paste(self.logo, (8 * s, 7 * s), self.logo)
        # language switch: one track, the active half filled
        d.rounded_rectangle((40 * s, 7 * s, 140 * s, 33 * s), radius=13 * s, fill="#1d2722")
        on = a.typer.enabled
        if on:
            d.rounded_rectangle((42 * s, 9 * s, 98 * s, 31 * s), radius=11 * s, fill=C_ACCENT)
        else:
            d.rounded_rectangle((98 * s, 9 * s, 138 * s, 31 * s), radius=11 * s, fill="#3a4a42")
        hov_bn, hov_en = self.hover == "bn" and not on, self.hover == "en" and on
        d.text((70 * s, 20 * s), "বাংলা", font=self.f_bn, anchor="mm",
               fill="#ffffff" if on else ("#d6e2dc" if hov_bn else "#7f8c86"))
        d.text((118 * s, 20 * s), "EN", font=self.f_en, anchor="mm",
               fill="#ffffff" if not on else ("#d6e2dc" if hov_en else "#7f8c86"))
        # mic button
        ring = {"rec": "#e53935", "busy": "#f59e0b"}.get(mic, "#2c3a33" if self.hover == "mic" else "#1d2722")
        d.ellipse((147 * s, 6 * s, 175 * s, 34 * s), fill=ring)
        cx = 161 * s
        d.rounded_rectangle((cx - 3 * s, 11 * s, cx + 3 * s, 22 * s), radius=3 * s, fill="white")
        d.arc((cx - 6 * s, 14 * s, cx + 6 * s, 26 * s), 0, 180, fill="white", width=int(1.6 * s))
        d.line((cx, 26 * s, cx, 29 * s), fill="white", width=int(1.6 * s))
        # grip
        for i in range(3):
            y = (14 + i * 6) * s
            d.ellipse((195 * s, y - s, 197 * s + s, y + 2 * s), fill="#5f6b66")
        self._img = ImageTk.PhotoImage(im.resize((self.W, self.H), Image.LANCZOS))
        self.lbl.configure(image=self._img, cursor="fleur" if self.hover == "drag" else "hand2" if self.hover else "")


class TypingBarV3:  # first v2.10 draft (menu + hide buttons); TypingBar below builds on it
    """Avro-style floating bar (v2.10): logo | বাংলা / EN | mic | menu | hide-to-tray.
    - Smooth drag: while the button is down the cursor is polled ~120x a second (Tk motion events
      arrive in bursts, so the old bar jumped). Drop it on the taskbar to send it to the tray.
    - Click menu (☰ or right-click anywhere), like Avro's toolbar menu.
    - Each look (language x mic x hover) is rendered once with Pillow at 3x and cached.
    Never takes focus (WS_EX_NOACTIVATE); after the menu closes, focus goes back to the app you were in."""
    W, H, S = 246, 40, 3

    def __init__(self, root, app):
        self.app = app
        self.top = tk.Toplevel(root)
        self.top.overrideredirect(True)
        self.top.title("Kothok bar")
        self.top.attributes("-topmost", True)
        self.lbl = tk.Label(self.top, bd=0, highlightthickness=0, bg="#111915")
        self.lbl.pack()
        self.hover, self._key, self._drag_on = None, None, False
        self._cache = {}
        self.f_bn = _font("Nirmala.ttc", 15 * self.S, index=1)   # Nirmala UI Bold
        self.f_en = _font("segoeuib.ttf", 13 * self.S)
        self.f_ui = _font("segoeuib.ttf", 15 * self.S)
        self.logo = make_icon("idle", 128).resize((26 * self.S, 26 * self.S))
        self.lbl.bind("<Button-1>", self._down)
        self.lbl.bind("<Button-3>", lambda e: self.open_menu())
        self.lbl.bind("<Motion>", lambda e: self._set_hover(self._zone(e.x)))
        self.lbl.bind("<Leave>", lambda e: self._set_hover(None))
        self.top.update_idletasks()
        self.hwnd = user32.GetParent(self.top.winfo_id()) or self.top.winfo_id()
        ex = user32.GetWindowLongPtrW(self.hwnd, -20)
        user32.SetWindowLongPtrW(self.hwnd, -20, ex | 0x08000000 | 0x80 | 0x8)  # NOACTIVATE|TOOLWINDOW|TOPMOST
        try:  # Windows 11: smooth rounded corners (DWMWA_WINDOW_CORNER_PREFERENCE = ROUND)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(self.hwnd, 33, ctypes.byref(ctypes.c_int(2)), 4)
        except Exception:
            pass
        self.move(*(app.cfg.get("bar_pos") or self.default_pos(app.cfg.get("bar_position", "top-right"))))
        self.refresh()

    # zones (x px): logo 0-38 | বাংলা 38-96 | EN 96-138 | mic 142-176 | menu 178-210 | hide 210-246
    def _zone(self, x):
        if x < 38:
            return "drag"
        if x < 96:
            return "bn"
        if x < 140:
            return "en"
        if x < 177:
            return "mic"
        return "menu" if x < 210 else "hide"

    def _set_hover(self, z):
        if z != self.hover and not self._drag_on:
            self.hover = z; self.refresh()

    # ---- dragging (whole bar). A press that moves less than 4 px is a click.
    def _cursor(self):
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y

    def _down(self, e):
        cx, cy = self._cursor()
        self._start = (cx, cy)
        self._origin = (self.x, self.y)
        self._off = (cx - self.x, cy - self.y)
        self._moved, self._drag_on = False, True
        self._poll()

    def _poll(self):
        if not self._drag_on:
            return
        cx, cy = self._cursor()
        if not self._moved and abs(cx - self._start[0]) + abs(cy - self._start[1]) > 4:
            self._moved = True
            self.lbl.configure(cursor="fleur")
        if self._moved:
            r = wintypes.RECT()
            user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)
            sh = user32.GetSystemMetrics(1)
            x = min(max(cx - self._off[0], r.left - self.W + 60), r.right - 60)
            y = min(max(cy - self._off[1], r.top), sh - self.H // 2)   # may go over the taskbar (= drop to tray)
            if (x, y) != (self.x, self.y):
                self.move(x, y)
        if user32.GetAsyncKeyState(0x01) & 0x8000:   # left button still down
            self.top.after(8, self._poll)
        else:
            self._release(cx, cy)

    def _release(self, cx, cy):
        self._drag_on = False
        self.lbl.configure(cursor="")
        if self._moved:
            r = wintypes.RECT()
            user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)
            if cy >= r.bottom or self.y + self.H // 2 > r.bottom:   # dropped on the taskbar -> tray
                self.move(*self._origin)
                self.app.hide_bar_to_tray()
            else:
                self.app.cfg["bar_pos"] = [self.x, self.y]; self.app.persist()
            self._key = None; self.refresh()
            return
        z = self._zone(cx - self.x)
        if z == "bn" and not self.app.typer.enabled or z == "en" and self.app.typer.enabled:
            self.app.toggle_phonetic()
        elif z == "mic":
            self.app.bar_mic()
        elif z == "menu":
            self.open_menu()
        elif z == "hide":
            self.app.hide_bar_to_tray()

    # ---- Avro-style menu
    def open_menu(self):
        a = self.app
        fg = user32.GetForegroundWindow()
        m = tk.Menu(self.top, tearoff=0, font=("Segoe UI", 10), bg="#ffffff", fg="#14201b",
                    activebackground="#d9efe2", activeforeground="#14201b", bd=0, relief="flat")
        key = PHONETIC_KEYS.get(a.cfg.get("phonetic_key", "F12"), "F12")
        bn = tk.BooleanVar(value=a.typer.enabled)
        m.add_checkbutton(label="বাংলা টাইপিং" + (f"   ({key})" if a.cfg.get("phonetic_key", "F12") else ""),
                          variable=bn, command=a.toggle_phonetic)
        m.add_command(label=("Stop dictation" if a.recording else "Voice dictation   (" + a.cfg["hotkey"] + ")"),
                      command=a.bar_mic)
        m.add_separator()
        sug = tk.BooleanVar(value=a.cfg.get("typing_suggestions", True))
        m.add_checkbutton(label="Typing suggestions", variable=sug, command=a.toggle_suggestions)
        keys = tk.Menu(m, tearoff=0, font=("Segoe UI", 10), bg="#ffffff", fg="#14201b", activebackground="#d9efe2")
        cur = tk.StringVar(value=a.cfg.get("phonetic_key", "F12"))
        for k, label in PHONETIC_KEYS.items():
            keys.add_radiobutton(label=label, value=k, variable=cur, command=lambda k=k: a.set_phonetic_key(k))
        m.add_cascade(label="Bangla key", menu=keys)
        where = tk.Menu(m, tearoff=0, font=("Segoe UI", 10), bg="#ffffff", fg="#14201b", activebackground="#d9efe2")
        pos = tk.StringVar(value=a.cfg.get("bar_position", "top-right"))
        for k, label in BAR_POSITIONS.items():
            if k != "hidden":
                where.add_radiobutton(label=label, value=k, variable=pos, command=lambda k=k: a.set_bar_position(k))
        m.add_cascade(label="Bar position", menu=where)
        m.add_separator()
        m.add_command(label="Open Kothok settings", command=a.show_window)
        m.add_command(label="Hide bar (to tray)", command=a.hide_bar_to_tray)
        m.add_separator()
        m.add_command(label="Exit Kothok", command=a.quit)
        self._menu_vars = (bn, sug, cur, pos)  # keep Tk variables alive while the menu is open
        r = wintypes.RECT()
        user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)
        y = self.y + self.H + 2 if self.y + self.H + 300 < r.bottom else self.y - 2
        try:
            m.tk_popup(self.x + 178, y)
        finally:
            m.grab_release()
        if fg:  # give the keyboard back to the app the user was typing in
            self.top.after(50, lambda: user32.SetForegroundWindow(fg))

    def default_pos(self, where="top-right"):
        r = wintypes.RECT()
        user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)  # work area
        x = {"top-left": r.left + 140, "bottom-left": r.left + 16, "top-center": (r.left + r.right - self.W) // 2,
             "bottom-right": r.right - self.W - 16}.get(where, r.right - self.W - 140)
        y = r.bottom - self.H - 70 if where.startswith("bottom") else r.top + 10
        return x, y

    def move(self, x, y):
        self.x, self.y = int(x), int(y)
        user32.SetWindowPos(self.hwnd, None, self.x, self.y, 0, 0, 0x1 | 0x4 | 0x10)

    def show(self, visible):
        if visible:
            user32.ShowWindow(self.hwnd, 4)  # SW_SHOWNOACTIVATE
            user32.SetWindowPos(self.hwnd, wintypes.HWND(-1), 0, 0, 0, 0, 0x1 | 0x2 | 0x10)
        else:
            user32.ShowWindow(self.hwnd, 0)

    def refresh(self):
        a = self.app
        mic = "rec" if a.recording else "busy" if a.busy else "idle"
        key = (a.typer.enabled, mic, self.hover)
        if key == self._key:
            return
        self._key = key
        img = self._cache.get(key)
        if img is None:
            img = self._cache[key] = self._render(*key)
        self.lbl.configure(image=img, cursor="fleur" if self.hover == "drag" else "hand2" if self.hover else "")

    def _render(self, on, mic, hover):
        from PIL import Image, ImageDraw, ImageTk
        s = self.S
        im = Image.new("RGB", (self.W * s, self.H * s), "#111915")
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, self.W * s - 1, self.H * s - 1), outline="#26332d", width=s)
        im.paste(self.logo, (7 * s, 7 * s), self.logo)
        # language switch: one track, the active half filled
        d.rounded_rectangle((38 * s, 7 * s, 138 * s, 33 * s), radius=13 * s, fill="#1d2722")
        if on:
            d.rounded_rectangle((40 * s, 9 * s, 96 * s, 31 * s), radius=11 * s, fill=C_ACCENT)
        else:
            d.rounded_rectangle((96 * s, 9 * s, 136 * s, 31 * s), radius=11 * s, fill="#3a4a42")
        hov_bn, hov_en = hover == "bn" and not on, hover == "en" and on
        d.text((68 * s, 20 * s), "বাংলা", font=self.f_bn, anchor="mm",
               fill="#ffffff" if on else ("#d6e2dc" if hov_bn else "#7f8c86"))
        d.text((116 * s, 20 * s), "EN", font=self.f_en, anchor="mm",
               fill="#ffffff" if not on else ("#d6e2dc" if hov_en else "#7f8c86"))
        # mic
        ring = {"rec": "#e53935", "busy": "#f59e0b"}.get(mic, "#2c3a33" if hover == "mic" else "#1d2722")
        d.ellipse((145 * s, 6 * s, 173 * s, 34 * s), fill=ring)
        cx = 159 * s
        d.rounded_rectangle((cx - 3 * s, 11 * s, cx + 3 * s, 22 * s), radius=3 * s, fill="white")
        d.arc((cx - 6 * s, 14 * s, cx + 6 * s, 26 * s), 0, 180, fill="white", width=int(1.6 * s))
        d.line((cx, 26 * s, cx, 29 * s), fill="white", width=int(1.6 * s))
        # menu (three lines) and hide-to-tray (a dash)
        for zone, x0 in (("menu", 179), ("hide", 211)):
            if hover == zone:
                d.rounded_rectangle((x0 * s, 7 * s, (x0 + 30) * s, 33 * s), radius=8 * s, fill="#2c3a33")
        for i in range(3):
            y = (14 + i * 6) * s
            d.rounded_rectangle((187 * s, y, 201 * s, y + int(1.8 * s)), radius=s, fill="#c9d3ce")
        d.rounded_rectangle((219 * s, 25 * s, 233 * s, 25 * s + int(2 * s)), radius=s, fill="#c9d3ce")
        return ImageTk.PhotoImage(im.resize((self.W, self.H), Image.LANCZOS))


def _dark_ui():
    try:
        import customtkinter as ctk
        return ctk.get_appearance_mode() == "Dark"
    except Exception:
        return False


def _icon_font():
    """Segoe Fluent Icons (Windows 11) or Segoe MDL2 Assets (Windows 10) - same code points."""
    try:
        from tkinter import font as tkfont
        fams = set(tkfont.families())
        return "Segoe Fluent Icons" if "Segoe Fluent Icons" in fams else "Segoe MDL2 Assets"
    except Exception:
        return "Segoe MDL2 Assets"


class BarMenu:
    """Right-click menu of the floating bar (v2.10): a small rounded card with switches and chips instead
    of the old grey Win32 menu. It never takes focus (WS_EX_NOACTIVATE), so the cursor stays in the app
    you are typing in; a click anywhere outside or Esc closes it (polled, no global grab)."""
    PAD, ROW = 6, 36

    def __init__(self, bar):
        self.bar = bar
        self.top = None

    @property
    def app(self):
        return self.bar.app

    def is_open(self):
        return self.top is not None

    def close(self):
        if self.top is not None:
            try:
                self.top.destroy()
            except tk.TclError:
                pass
            self.top = None

    def colors(self):
        if _dark_ui():
            return dict(bg="#171f1b", line="#2a3631", hov="#22302a", fg="#eef1f6", mut="#8b978f",
                        chip="#202a25", chip_on="#0f9d58", off="#3a4741", danger="#ff6b6b")
        return dict(bg="#ffffff", line="#e6ece8", hov="#f0f5f2", fg="#14201b", mut="#6b7872",
                    chip="#f1f5f3", chip_on="#0f9d58", off="#cdd6d1", danger="#d93025")

    def open(self, x, y):
        self.close()
        self.anchor = (x, y)
        a, c = self.app, self.colors()
        self.c = c
        t = self.top = tk.Toplevel(self.bar.top)
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        t.configure(bg=c["bg"])
        body = tk.Frame(t, bg=c["bg"], padx=self.PAD, pady=self.PAD)
        body.pack(fill="both", expand=True)
        self.body = body
        BN, UI, SM = ("Nirmala UI", 10), ("Segoe UI Variable Text", 10), ("Segoe UI Variable Text", 9)

        # header: logo + name + version
        h = tk.Frame(body, bg=c["bg"]); h.pack(fill="x", padx=8, pady=(4, 6))
        from PIL import ImageTk
        self._logo = ImageTk.PhotoImage(make_icon("idle", 128).resize((22, 22)))
        tk.Label(h, image=self._logo, bg=c["bg"]).pack(side="left")
        tk.Label(h, text="কথক", font=("Nirmala UI", 11, "bold"), bg=c["bg"], fg=c["fg"]).pack(side="left", padx=(8, 4))
        tk.Label(h, text="v" + VERSION, font=SM, bg=c["bg"], fg=c["mut"]).pack(side="left")
        self.sep()

        key = a.cfg.get("phonetic_key", "F12")
        self.switch("বাংলা টাইপিং", PHONETIC_KEYS.get(key, "") if key else "", a.typer.enabled,
                    a.toggle_phonetic, font=BN)
        self.switch("Typing suggestions", "↑ ↓", a.cfg.get("typing_suggestions", True), a.toggle_suggestions)
        self.action("\uE720", "Stop dictation" if a.recording else "Voice dictation", a.cfg["hotkey"], a.bar_mic)
        self.sep()
        self.chips("Bangla key", [(k, v) for k, v in PHONETIC_KEYS.items()], key, a.set_phonetic_key)
        pos = a.cfg.get("bar_position", "top-right")
        self.chips("Bar position", [(k, v) for k, v in BAR_POSITIONS.items() if k != "hidden"],
                   None if a.cfg.get("bar_pos") else pos, a.set_bar_position)
        self.sep()
        # Windows' own icon font (Fluent on Win11, MDL2 on Win10): mic, gear, minimise, power
        self.action("\uE713", "Kothok settings", "", a.show_window)
        self.action("\uE921", "Minimize to tray", "", a.hide_bar_to_tray)
        self.action("\uE7E8", "Exit Kothok", "", a.quit, danger=True)

        t.update_idletasks()
        w, hh = t.winfo_reqwidth(), t.winfo_reqheight()
        hwnd = user32.GetParent(t.winfo_id()) or t.winfo_id()
        ex = user32.GetWindowLongPtrW(hwnd, -20)
        user32.SetWindowLongPtrW(hwnd, -20, ex | 0x08000000 | 0x80 | 0x8)
        try:
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(ctypes.c_int(2)), 4)
        except Exception:
            pass
        r = wintypes.RECT()
        user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)
        x = min(max(x - w, r.left + 4), r.right - w - 4)   # x = right edge to line up with
        y = y if y + hh < r.bottom - 4 else self.bar.y - hh - 6
        user32.SetWindowPos(hwnd, wintypes.HWND(-1), int(x), int(max(y, r.top + 4)), 0, 0, 0x1 | 0x10 | 0x40)
        self.rect = (x, y, x + w, y + hh)
        self._was_down = True   # the press that opened it is still down
        t.after(30, self._watch)

    # ---- close on outside click / Esc
    def _watch(self):
        if self.top is None:
            return
        try:
            l, tp = self.top.winfo_rootx(), self.top.winfo_rooty()
            r, b = l + self.top.winfo_width(), tp + self.top.winfo_height()
        except tk.TclError:
            self.top = None; return
        down = any(user32.GetAsyncKeyState(k) & 0x8000 for k in (0x01, 0x02, 0x04))
        if user32.GetAsyncKeyState(0x1B) & 0x8000:
            self.close(); return
        if down and not self._was_down:
            pt = wintypes.POINT(); user32.GetCursorPos(ctypes.byref(pt))
            if not (l <= pt.x < r and tp <= pt.y < b):
                self.close(); return
        self._was_down = down
        self.top.after(30, self._watch)

    # ---- building blocks
    def sep(self):
        tk.Frame(self.body, bg=self.c["line"], height=1).pack(fill="x", padx=6, pady=4)

    def _row(self, cmd, keep_open=False):
        c = self.c
        f = tk.Frame(self.body, bg=c["bg"], height=self.ROW, cursor="hand2")
        f.pack(fill="x"); f.pack_propagate(False)

        def paint(col):
            f.configure(bg=col)
            for w in f.winfo_children():
                if not getattr(w, "_keep_bg", False):
                    w.configure(bg=col)

        def click(_e):
            if not keep_open:
                self.close()
            self.app.root.after(10, cmd)
            if keep_open:
                self.app.root.after(60, self.reopen)

        f.bind("<Enter>", lambda e: paint(c["hov"]))
        f.bind("<Leave>", lambda e: paint(c["bg"]))
        f.bind("<Button-1>", click)
        f._click = click
        return f

    def _bind_children(self, f):
        for w in f.winfo_children():
            w.bind("<Button-1>", f._click)
            w.bind("<Enter>", lambda e, f=f: f.event_generate("<Enter>"))

    def reopen(self):
        if self.top is not None:
            self.open(*self.anchor)

    def action(self, icon, text, hint, cmd, danger=False):
        c = self.c
        f = self._row(cmd)
        tk.Label(f, text=icon, width=2, font=(_icon_font(), 11), bg=c["bg"],
                 fg=c["danger"] if danger else c["mut"]).pack(side="left", padx=(8, 6))
        tk.Label(f, text=text, font=("Segoe UI Variable Text", 10), bg=c["bg"],
                 fg=c["danger"] if danger else c["fg"]).pack(side="left")
        if hint:
            tk.Label(f, text=hint, font=("Segoe UI Variable Text", 9), bg=c["bg"], fg=c["mut"]).pack(side="right", padx=10)
        self._bind_children(f)

    def switch(self, text, hint, on, cmd, font=("Segoe UI Variable Text", 10)):
        c = self.c
        f = self._row(cmd, keep_open=True)
        tk.Label(f, text=text, font=font, bg=c["bg"], fg=c["fg"]).pack(side="left", padx=(12, 6))
        if hint:
            tk.Label(f, text=hint, font=("Segoe UI Variable Text", 9), bg=c["bg"], fg=c["mut"]).pack(side="left")
        cv = tk.Canvas(f, width=34, height=18, highlightthickness=0, bg=c["bg"])
        cv.pack(side="right", padx=10)
        col = c["chip_on"] if on else c["off"]
        cv.create_oval(1, 1, 17, 17, fill=col, outline=col)
        cv.create_oval(17, 1, 33, 17, fill=col, outline=col)
        cv.create_rectangle(9, 1, 25, 17, fill=col, outline=col)
        kx = 25 if on else 9
        cv.create_oval(kx - 6, 3, kx + 6, 15, fill="#ffffff", outline="#ffffff")
        self._bind_children(f)

    def chips(self, title, items, current, cmd):
        c = self.c
        tk.Label(self.body, text=title, font=("Segoe UI Variable Text", 9), bg=c["bg"], fg=c["mut"],
                 anchor="w").pack(fill="x", padx=12, pady=(4, 2))
        wrap = tk.Frame(self.body, bg=c["bg"]); wrap.pack(fill="x", padx=10, pady=(0, 4))
        row = None
        for i, (k, label) in enumerate(items):
            if i % 3 == 0:
                row = tk.Frame(wrap, bg=c["bg"]); row.pack(fill="x", pady=2)
            on = k == current
            b = tk.Label(row, text=label, font=("Segoe UI Variable Text", 9), cursor="hand2", padx=10, pady=3,
                         bg=c["chip_on"] if on else c["chip"], fg="#ffffff" if on else c["fg"])
            b.pack(side="left", padx=2)
            if not on:
                b.bind("<Enter>", lambda e, b=b: b.configure(bg=c["hov"] if c["hov"] != c["chip"] else c["line"]))
                b.bind("<Leave>", lambda e, b=b: b.configure(bg=c["chip"]))

            def pick(_e, k=k):
                self.app.root.after(10, lambda: cmd(k))
                self.app.root.after(60, self.reopen)
            b.bind("<Button-1>", pick)


class TypingBar(TypingBarV3):
    """Floating bar v2.10: just logo | বাংলা / EN | mic, follows the light/dark theme.
    Everything else (minimize to tray, keys, position, settings, exit) is in the right-click menu (BarMenu),
    like Avro. The whole bar can be dragged; dropping it on the taskbar still sends it to the tray."""
    W, H, S = 176, 40, 3

    def __init__(self, root, app):
        self.menu = BarMenu(self)
        super().__init__(root, app)

    def _zone(self, x):
        if x < 38:
            return "drag"
        if x < 94:
            return "bn"
        if x < 134:
            return "en"
        return "mic"

    def open_menu(self):
        if self.menu.is_open():
            self.menu.close(); return
        self.menu.open(self.x + self.W, self.y + self.H + 6)

    def _release(self, cx, cy):
        if self.menu.is_open():
            self.menu.close()
        super()._release(cx, cy)

    def refresh(self):
        a = self.app
        mic = "rec" if a.recording else "busy" if a.busy else "idle"
        key = (a.typer.enabled, mic, self.hover, _dark_ui())
        if key == self._key:
            return
        self._key = key
        img = self._cache.get(key)
        if img is None:
            img = self._cache[key] = self._render(*key)
        self.lbl.configure(image=img, bg="#171f1b" if key[3] else "#ffffff",
                           cursor="fleur" if self.hover == "drag" else "hand2" if self.hover else "")

    def _render(self, on, mic, hover, dark=False):
        from PIL import Image, ImageDraw, ImageTk
        s = self.S
        p = (dict(bg="#171f1b", edge="#2a3631", track="#222c27", off="#8b978f", offh="#d6e2dc",
                  idle="#222c27", idleh="#2c3a33", micfg="#ffffff") if dark else
             dict(bg="#ffffff", edge="#dfe7e2", track="#eef3f0", off="#7a8882", offh="#14201b",
                  idle="#eef3f0", idleh="#e1eae5", micfg="#14201b"))
        im = Image.new("RGB", (self.W * s, self.H * s), p["bg"])
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, self.W * s - 1, self.H * s - 1), outline=p["edge"], width=s)
        im.paste(self.logo, (7 * s, 7 * s), self.logo)
        # language segmented switch
        d.rounded_rectangle((38 * s, 7 * s, 134 * s, 33 * s), radius=13 * s, fill=p["track"])
        if on:
            d.rounded_rectangle((40 * s, 9 * s, 94 * s, 31 * s), radius=11 * s, fill=C_ACCENT)
        else:
            d.rounded_rectangle((94 * s, 9 * s, 132 * s, 31 * s), radius=11 * s, fill="#3a4a42" if dark else "#14201b")
        d.text((67 * s, 20 * s), "বাংলা", font=self.f_bn, anchor="mm",
               fill="#ffffff" if on else (p["offh"] if hover == "bn" else p["off"]))
        d.text((113 * s, 20 * s), "EN", font=self.f_en, anchor="mm",
               fill="#ffffff" if not on else (p["offh"] if hover == "en" else p["off"]))
        # mic button
        ring = {"rec": "#e53935", "busy": "#f59e0b"}.get(mic, p["idleh"] if hover == "mic" else p["idle"])
        fg = "#ffffff" if mic in ("rec", "busy") else p["micfg"]
        d.ellipse((141 * s, 6 * s, 169 * s, 34 * s), fill=ring)
        cx = 155 * s
        d.rounded_rectangle((cx - 3 * s, 11 * s, cx + 3 * s, 22 * s), radius=3 * s, fill=fg)
        d.arc((cx - 6 * s, 14 * s, cx + 6 * s, 26 * s), 0, 180, fill=fg, width=int(1.6 * s))
        d.line((cx, 26 * s, cx, 29 * s), fill=fg, width=int(1.6 * s))
        return ImageTk.PhotoImage(im.resize((self.W, self.H), Image.LANCZOS))


# --------------------------------------------------------------------------- app
class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.cfg = load_config()
        LIVE_CFG.clear(); LIVE_CFG.update(self.cfg)
        self.ui = queue.Queue()
        self.engine = None
        self.engine_name = None
        self.engine_error = None
        self.loading = False
        self.recording = False
        self.busy = False
        self.busy_since = 0.0
        self.stream = None
        self.audio_q = None
        self.started_at = 0.0
        self.target = None
        self.tray = None
        self.history = []
        self.paused = False
        self.cancelled = False
        self.last_used = time.time()
        self.updater = Updater(self)

        self.overlay = Overlay(root)
        self.overlay.place(self.cfg.get("popup_position", "bottom-center"))
        self.hook = KeyboardHook(lambda ev: self.ui.put(("hook", ev)))
        try:
            self.hook.set_hotkey(self.cfg["hotkey"])
        except ValueError:
            self.cfg["hotkey"] = DEFAULTS["hotkey"]; self.hook.set_hotkey(self.cfg["hotkey"])
        self.typer = PhoneticTyper()
        self.typer.suggestions = self.cfg.get("typing_suggestions", True)
        self.typer.on_candidates = lambda cands, sel: self.ui.put(("cands", (cands, sel)))
        self.hook.typer = self.typer
        self.hook.expander = TextExpander()
        self.sync_snippets()
        try:
            self.hook.set_typer_key(self.cfg.get("phonetic_key", "F12"))
        except ValueError:
            self.cfg["phonetic_key"] = "F12"; self.hook.set_typer_key("F12")
        self.hook.start()

        self.build_window()
        self.bar = TypingBar(root, self)
        self.candwin = CandidateWindow(root)
        self.bar.show(self.cfg.get("typing_bar", True) and self.cfg.get("bar_position") != "hidden")
        self._bar_tick()
        self.hook.external_ime = False
        self.root.after(1500, self._watch_external_ime)
        self.create_tray()
        self.load_engine_async()
        root.protocol("WM_DELETE_WINDOW", self.hide_window)
        root.after(20, self.pump)
        self.updater.start()
        # Opened by the user -> show the window. Started with Windows (--tray) -> stay in the tray, but say so.
        # (was: window only on first run, otherwise straight to the tray with no message)
        self.tray_hint_shown = False
        if self.cfg.get("first_run") or "--tray" not in sys.argv:
            self.cfg["first_run"] = False; self.persist()
            self.show_window()
        else:
            root.withdraw()
            root.after(2500, lambda: self.notify(f"কথক চালু আছে। {self.talk_hint_bn()}। "
                                                  "সেটিংস খুলতে ঘড়ির পাশের icon-এ ক্লিক করুন।"))
        if not self.cfg.get("autostart") and autostart_registered():
            self.cfg["autostart"] = True; self.persist()  # e.g. ticked in the installer (v2.9)
            if hasattr(self, "autostart_var"):
                self.autostart_var.set(True)
        if self.cfg.get("autostart"):
            try:
                set_autostart(True)  # refresh the startup entry (older versions had no --tray)
            except OSError:
                pass

    # ---------------------------------------------------------------- engine
    def load_engine_async(self):
        name = self.cfg["engine"]
        if not engine_available(name):
            other = "bangla" if name == "mixed" else "mixed"
            if engine_available(other):
                name = other
            else:
                self.engine, self.engine_error = None, "No speech model found in the 'models' folder."
                self.set_status(self.engine_error, "error")
                return
        self.loading = True
        self.engine = None
        self.set_status(f"Loading {ENGINE_LABELS[name]} ...", "busy")

        def work():
            try:
                t = time.time()
                eng = ENGINES[name](dict(self.cfg))
                log.info("loaded %s in %.1fs", name, time.time() - t)
                self.ui.put(("engine", (name, eng, None)))
            except Exception as exc:
                log.exception("engine load failed")
                self.ui.put(("engine", (name, None, str(exc))))

        threading.Thread(target=work, name="EngineLoad", daemon=True).start()

    # ---------------------------------------------------------------- event pump (Tk thread)
    def pump(self):
        try:
            while True:
                kind, payload = self.ui.get_nowait()
                self.handle(kind, payload)
        except queue.Empty:
            pass
        except Exception:
            log.exception("ui handler")
        self.root.after(20, self.pump)

    def handle(self, kind, payload):
        if kind == "call":  # run on the Tk thread (from worker threads)
            payload()
        elif kind == "hook" and payload == "phonetic":
            self.toggle_phonetic()
        elif kind == "hook":
            if self.paused and not isinstance(payload, tuple):
                return
            if isinstance(payload, tuple):
                self.on_captured(payload[1])
            elif payload == "press":
                if self.cfg["mode"] == "toggle":
                    self.stop_recording() if self.recording else self.start_recording()
                else:
                    self.start_recording()
            elif payload == "release" and self.cfg["mode"] == "hold":
                self.stop_recording()
            elif payload == "cancel":
                self.cancel_recording()
        elif kind == "engine":
            name, eng, err = payload
            self.loading = False
            self.engine, self.engine_name, self.engine_error = eng, name, err
            if err:
                self.set_status(f"Model failed to load: {err}", "error")
            else:
                self.set_status(f"Ready — {self.hotkey_hint()}  •  {ENGINE_LABELS[name]}", "idle")
        elif kind == "partial":
            if self.recording:
                self.overlay.text(payload)
        elif kind == "result":
            self.busy = False
            text, err = payload
            self.overlay.hide()
            if err:
                self.set_status(f"Error: {err}", "idle"); self.notify(err)
                if self.cfg["sounds"]: play("error")
            elif text:
                self.add_history(text)
                self.set_status(f"Inserted {len(text)} characters - {self.hotkey_hint()}", "idle")
            else:
                self.set_status(f"Nothing heard - {self.hotkey_hint()}", "idle")
        elif kind == "cands":
            cands, sel = payload
            self.candwin.show(cands, sel) if cands and self.typer.enabled else self.candwin.hide()
        elif kind == "update":
            # tell the user (installer users expect to see it) - tray "Update now" or it installs when idle
            self.notify(f"নতুন ভার্সন {payload} এসেছে। Tray মেনু থেকে 'Update now' চাপুন, "
                        "নাহলে আপনি ফাঁকা থাকলে নিজে থেকেই আপডেট হয়ে যাবে।")
            try:
                self.tray.update_menu()
            except Exception:
                pass
            self.install_update_when_idle()
        elif kind == "tray":
            payload()

    # ---------------------------------------------------------------- recording
    def talk_hint_bn(self):
        key = self.cfg["hotkey"].replace("+", " + ")
        return f"কথা বলতে {key} চেপে ধরুন" if self.cfg["mode"] == "hold" else f"কথা বলতে {key} একবার চাপুন"

    def hotkey_hint(self):
        return ("hold " if self.cfg["mode"] == "hold" else "press ") + self.cfg["hotkey"]

    def start_recording(self):
        if self.busy and time.time() - self.busy_since > 60:
            log.warning("previous dictation stuck for >60 s - resetting")  # never lock the hotkey forever
            self.busy = False
        if self.recording or self.busy:
            return
        self.last_used = time.time()
        if not self.engine:
            msg = "Model is still loading, please wait..." if self.loading else (self.engine_error or "No model")
            self.overlay.show(msg, "#f59e0b"); self.root.after(1800, self.overlay.hide)
            return
        import sounddevice as sd
        self.target = user32.GetForegroundWindow()
        self.audio_q = queue.Queue()
        device = self.cfg["device"] or None
        q = self.audio_q

        def open_stream(dev):
            info = sd.query_devices(dev, "input")
            sr = int(info["default_samplerate"]) or 16000
            st = sd.InputStream(device=dev, samplerate=sr, channels=1, dtype="float32", blocksize=int(sr * 0.1),
                                callback=lambda data, frames, t, status: self.on_audio(q, sr, data))
            st.start()
            return st

        try:
            try:
                self.stream = open_stream(device)
            except Exception:
                # PortAudio keeps the device list from when it started; after sleep/reboot, a mic
                # (re)plugged or a USB/Bluetooth headset reconnecting it is stale. Re-scan and retry,
                # falling back to the system default if the chosen mic is gone.
                log.warning("microphone open failed, re-scanning audio devices", exc_info=True)
                sd._terminate(); sd._initialize()
                try:
                    self.stream = open_stream(device)
                except Exception:
                    if device is None:
                        raise
                    self.stream = open_stream(None)
        except Exception as exc:
            log.exception("microphone")
            self.stream = None
            self.overlay.show(f"Microphone error: {exc}", "#6b7280"); self.root.after(3000, self.overlay.hide)
            if self.cfg["sounds"]: play("error")
            return
        self.recording = True
        self.cancelled = False
        self.hook.esc_cancels = True
        self.started_at = time.time()
        if self.cfg["sounds"]: play("start")
        self.overlay.show("শুনছি…")
        self.set_tray_state("rec")
        threading.Thread(target=self.session_worker, args=(self.engine, self.audio_q, self.target,
                                                           dict(self.cfg)), name="Session", daemon=True).start()

    def on_audio(self, q, sr, data):
        x = data[:, 0].copy()
        q.put((sr, x))
        self.overlay.level = float(np.sqrt(np.mean(x * x)))  # drives the live sound bars

    def cancel_recording(self):
        """Esc while dictating: throw the audio away, insert nothing."""
        if not self.recording:
            return
        self.cancelled = True
        self.stop_recording()
        self.overlay.show("বাতিল", "#6b7280")
        self.root.after(700, self.overlay.hide)

    def stop_recording(self):
        self.hook.esc_cancels = False
        if not self.recording:
            return
        self.recording = False
        self.busy = True
        self.busy_since = time.time()
        if self.stream:
            try:
                time.sleep(0.12)  # catch the last syllable
                self.stream.stop(); self.stream.close()
            except Exception:
                log.exception("stream close")
            self.stream = None
        if time.time() - self.started_at < 0.3:
            self.audio_q.put("cancel")
        else:
            self.audio_q.put(None)
            if self.cfg["sounds"]: play("stop")
        self.overlay.show("লিখছি…", "#f59e0b")
        self.set_tray_state("busy")

    def session_worker(self, engine, q, target, cfg):
        """Owns the recognizer stream for one dictation, so nothing races with the UI thread."""
        try:
            session = engine.session()
            last_partial = 0.0
            while True:
                item = q.get()
                if item is None:
                    break
                if item == "cancel":
                    self.ui.put(("result", ("", None))); return
                session.feed(*item)
                if time.time() - last_partial > 0.25:
                    p = session.partial()
                    if p:
                        self.ui.put(("partial", p))
                    last_partial = time.time()
            text = clean_text(session.finish())
            if self.cancelled:  # Esc pressed while speaking (v2.8)
                self.ui.put(("result", ("", None))); return
            text = post_process(text, cfg)  # word fixes + voice commands + digits (was word fixes only)
            log.info("transcribed %d chars", len(text))
            if text:
                ends_line = text.endswith("\n")
                insert_text(text + (" " if cfg["trailing_space"] and not ends_line else ""), target, cfg["output"],
                            cfg["restore_clipboard"])
            self.ui.put(("result", (text, None)))
        except Exception as exc:
            log.exception("session")
            self.ui.put(("result", ("", str(exc))))

    # ---------------------------------------------------------------- tray
    def create_tray(self):
        import pystray
        from pystray import MenuItem as Item, Menu

        def on(fn):
            return lambda icon, item: self.ui.put(("tray", fn))

        def set_engine(name):
            return on(lambda: self.change_engine(name))

        menu = Menu(
            Item("Open Kothok", on(self.show_window), default=True),
            Item("Audio file → text…", on(self.transcribe_file)),
            Item("My words (hotwords, shortcuts)…", on(self.edit_my_words)),
            Item("Show typing bar", on(self.toggle_bar),
                 checked=lambda i: self.cfg.get("typing_bar", True) and self.cfg.get("bar_position") != "hidden"),
            Item(lambda i: "■  Stop dictation" if self.recording else "●  Start dictation",
                 on(lambda: self.stop_recording() if self.recording else self.start_recording())),
            Item("Copy last dictation", on(self.copy_last), enabled=lambda i: bool(self.history)),
            Item(lambda i: "বাংলা টাইপিং (Avro phonetic)" + (f"   {self.cfg.get('phonetic_key')}" if self.cfg.get("phonetic_key") else ""),
                 on(self.toggle_phonetic), checked=lambda i: self.typer.enabled),
            Menu.SEPARATOR,
            Item("Engine", Menu(
                Item("Bangla + English", set_engine("mixed"),
                     checked=lambda i: self.cfg["engine"] == "mixed", radio=True),
                Item("Bangla only (fast)", set_engine("bangla"),
                     checked=lambda i: self.cfg["engine"] == "bangla", radio=True),
            )),
            Item("Mode", Menu(
                Item("Hold to talk", on(lambda: self.set_mode("hold")),
                     checked=lambda i: self.cfg["mode"] == "hold", radio=True),
                Item("Press to start / stop", on(lambda: self.set_mode("toggle")),
                     checked=lambda i: self.cfg["mode"] == "toggle", radio=True),
            )),
            Item("Typing suggestions (dictionary)", on(self.toggle_suggestions),
                 checked=lambda i: self.cfg.get("typing_suggestions", True)),
            Item("Floating bar", Menu(*[
                Item(label, on(lambda p=p: self.set_bar_position(p)),
                     checked=lambda i, p=p: (self.cfg.get("bar_position", "top-right") if self.cfg.get("typing_bar", True) else "hidden") == p,
                     radio=True)
                for p, label in BAR_POSITIONS.items()])),
            Item("Pause shortcut", on(self.toggle_pause), checked=lambda i: self.paused),
            Item("Sound feedback", on(self.toggle_sounds), checked=lambda i: self.cfg["sounds"]),
            Item("Start with Windows", on(self.toggle_autostart), checked=lambda i: self.cfg["autostart"]),
            Item("Popup position", Menu(*[
                Item(label, on(lambda p=p: self.set_position(p)),
                     checked=lambda i, p=p: self.cfg.get("popup_position", "bottom-center") == p, radio=True)
                for p, label in POSITIONS.items()])),
            Item("Theme", Menu(*[
                Item(label, on(lambda t=t: self.set_theme(t)),
                     checked=lambda i, t=t: self.cfg.get("theme", "light") == t, radio=True)
                for t, label in THEMES.items()])),
            Item(lambda i: f"Update now ({self.updater.ready[0]})" if self.updater.ready else "Update now",
                 on(self.update_now), visible=lambda i: bool(self.updater.ready)),
            Item("Auto update", on(self.toggle_auto_update), checked=lambda i: self.cfg.get("auto_update", True),
                 enabled=lambda i: Updater.supported()),
            Menu.SEPARATOR,
            Item("Open log file", on(lambda: os.startfile(str(LOG_FILE)) if LOG_FILE.exists() else None)),
            Item("About / rotexit.com", on(lambda: os.startfile(WEBSITE))),
            Item("Exit", on(self.quit)),
        )
        self.icons = {s: make_icon(s) for s in ("idle", "rec", "busy", "error")}
        self.tray = pystray.Icon(APP_ID, self.icons["busy"], f"{APP_NAME} - loading", menu)
        self.tray.run_detached()

    def set_tray_state(self, state, tip=None):
        if self.tray:
            try:
                self.tray.icon = self.icons[state]
                if tip:
                    self.tray.title = (APP_NAME + " - " + tip)[:127]
            except Exception:
                log.exception("tray update")

    def notify(self, msg):
        try:
            self.tray.notify(msg, APP_NAME)
        except Exception:
            pass

    def set_mode(self, mode):
        self.cfg["mode"] = mode; self.persist()
        self.mode_var.set({v: k for k, v in self.mode_map.items()}[mode]); self.refresh_ready()

    def _watch_external_ime(self):
        """Avro Keyboard / OpenBangla running -> Kothok's own Bangla typing steps aside (v2.11.1)."""
        try:
            name = external_bangla_keyboard()
        except Exception:
            log.exception("ime watch"); name = ""
        if bool(name) != self.hook.external_ime:
            self.hook.external_ime = bool(name)
            log.info("external Bangla keyboard: %s", name or "none")
            if name:
                if self.typer.enabled:
                    self.typer.reset(); self.typer.enabled = False
                    self.set_tray_state("idle", "Ready")
                self.candwin.hide()
                if not self.cfg.get("avro_hint_shown"):
                    self.cfg["avro_hint_shown"] = True; self.persist()
                    self.notify(f"{name.rsplit('.', 1)[0]} চলছে — বাংলা টাইপিং ও F12 ওটাই সামলাবে। "
                                "Kothok-এর ভয়েস টাইপিং আগের মতোই চলবে।")
        self.root.after(4000, self._watch_external_ime)

    def toggle_phonetic(self):
        """Avro-style typing on/off (F12 by default, like Avro)."""
        if self.hook.external_ime:  # menu/bar click while Avro runs
            self.notify("Avro / OpenBangla চলছে — বাংলা টাইপিং ওটা দিয়েই করুন, অথবা ওটা বন্ধ করে Kothok-এরটা চালু করুন।")
            return
        self.typer.reset()
        self.typer.enabled = not self.typer.enabled
        log.info("phonetic typing %s", "ON" if self.typer.enabled else "OFF")
        if hasattr(self, "typing_btn"):
            self.typing_btn.configure(text="Turn Bangla typing off" if self.typer.enabled else "Turn Bangla typing on",
                                      fg_color=C_RED if self.typer.enabled else C_ACCENT)
        # v2.11.1: the big popup near the text on every F12 annoyed the user. The floating bar already shows
        # বাংলা / EN; the popup now only appears when the bar is hidden, and only the first two times.
        bar_visible = self.cfg.get("typing_bar", True) and self.cfg.get("bar_position") != "hidden"
        shown = self.cfg.get("typing_popup_count", 0)
        # (2026-12-04) user still found it annoying -> popup switched off completely; bar/tray show the state.
        if False and not bar_visible and shown < 2 and not self.recording and not self.busy:
            self.cfg["typing_popup_count"] = shown + 1; self.persist()
            if self.typer.enabled:
                self.overlay.show("বাংলা টাইপিং চালু  —  ami → আমি", C_ACCENT)
            else:
                self.overlay.show("English টাইপিং", C_GREY)
            self.root.after(900, lambda: None if (self.recording or self.busy) else self.overlay.hide())
        self.set_tray_state("idle", "বাংলা টাইপিং চালু" if self.typer.enabled else "Ready")
        if hasattr(self, "chip"):
            self.refresh_ready()

    def _bar_tick(self):
        try:
            self.bar.refresh()
        except Exception:
            log.exception("typing bar")
        self.root.after(200, self._bar_tick)

    def bar_mic(self):
        """Mic on the floating bar = press-to-start / press-to-stop, whatever the shortcut mode is."""
        self.stop_recording() if self.recording else self.start_recording()

    def toggle_bar(self):
        # (was: set_bar_position("hidden" / "top-right") - showing it again lost the dragged position)
        visible = self.cfg.get("typing_bar", True) and self.cfg.get("bar_position") != "hidden"
        self.hide_bar_to_tray() if visible else self.show_bar()

    def hide_bar_to_tray(self):
        """Like Avro: the bar goes away, Kothok keeps running in the tray (tray menu brings it back)."""
        self.cfg["typing_bar"] = False; self.persist()
        self.bar.show(False)
        if hasattr(self, "barpos_var"):
            self.barpos_var.set(BAR_POSITIONS["hidden"])
        if not self.cfg.get("bar_tray_hint_shown"):
            self.cfg["bar_tray_hint_shown"] = True; self.persist()
            self.notify("বারটা tray-তে রাখা হলো। আবার দেখাতে tray icon-এ right-click → Show typing bar।")

    def show_bar(self):
        if self.cfg.get("bar_position") == "hidden":
            self.cfg["bar_position"] = "top-right"
        self.cfg["typing_bar"] = True; self.persist()
        if not self.cfg.get("bar_pos"):
            self.bar.move(*self.bar.default_pos(self.cfg["bar_position"]))
        self.bar.show(True)
        if hasattr(self, "barpos_var"):
            self.barpos_var.set(BAR_POSITIONS[self.cfg["bar_position"]])

    def set_bar_position(self, where):
        """Preset spot for the floating bar (or hidden). Dragging it later still works."""
        self.cfg["bar_position"], self.cfg["bar_pos"] = where, None
        self.cfg["typing_bar"] = where != "hidden"; self.persist()
        if where != "hidden":
            self.bar.move(*self.bar.default_pos(where))
        self.bar.show(where != "hidden")
        if hasattr(self, "barpos_var"):
            self.barpos_var.set(BAR_POSITIONS[where])

    def toggle_suggestions(self):
        self.cfg["typing_suggestions"] = not self.cfg.get("typing_suggestions", True); self.persist()
        self.typer.suggestions = self.cfg["typing_suggestions"]
        if hasattr(self, "sugg_var"):
            self.sugg_var.set(self.cfg["typing_suggestions"])

    def set_phonetic_key(self, key):
        try:
            self.hook.set_typer_key(key)
        except ValueError as exc:
            messagebox.showerror(APP_NAME, str(exc)); return
        self.cfg["phonetic_key"] = key; self.persist()
        if not key and self.typer.enabled:
            self.toggle_phonetic()

    def toggle_pause(self):
        self.paused = not self.paused
        if self.paused and self.recording:
            self.stop_recording()
        self.refresh_ready()
        self.notify("Shortcut paused" if self.paused else f"Shortcut active - {self.hotkey_hint()}")

    def install_update_when_idle(self):
        """Restart into the new version only when nobody is dictating (idle for 2+ minutes)."""
        if not self.updater.ready or not self.cfg.get("auto_update", True):
            return
        if self.recording or self.busy or time.time() - self.last_used < 120:
            self.root.after(60_000, self.install_update_when_idle)
            return
        try:
            self.updater.apply()
        except Exception:
            log.exception("update apply failed")
            return
        self.quit()

    def set_position(self, pos):
        self.cfg["popup_position"] = pos; self.persist()
        self.overlay.place(pos)
        if hasattr(self, "pos_var"):
            self.pos_var.set(POSITIONS[pos])
        if not self.recording and not self.busy:  # quick preview of the new spot
            self.overlay.show("এখানে দেখাবে", "#22c55e"); self.root.after(1500, self.overlay.hide)

    def set_theme(self, theme):
        import customtkinter as ctk
        self.cfg["theme"] = theme; self.persist()
        ctk.set_appearance_mode(theme)
        if hasattr(self, "theme_var"):
            self.theme_var.set(THEMES[theme])

    def update_now(self):
        """Tray 'Update now': install the downloaded version right away (no idle wait)."""
        if not self.updater.ready or self.recording or self.busy:
            return
        try:
            self.updater.apply()
        except Exception:
            log.exception("update apply failed")
            return
        self.quit()

    def toggle_auto_update(self):
        self.cfg["auto_update"] = not self.cfg.get("auto_update", True); self.persist()

    def toggle_sounds(self):
        self.cfg["sounds"] = not self.cfg["sounds"]; self.persist(); self.sounds_var.set(self.cfg["sounds"])

    def toggle_autostart(self):
        self.cfg["autostart"] = not self.cfg["autostart"]
        try:
            set_autostart(self.cfg["autostart"])
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"Could not change startup setting:\n{exc}")
        self.persist(); self.autostart_var.set(self.cfg["autostart"])

    def change_engine(self, name):
        if name == self.cfg["engine"] and self.engine:
            return
        if not engine_available(name):
            messagebox.showwarning(APP_NAME, f"Model for '{ENGINE_LABELS[name]}' is not installed.\n"
                                             f"Put it in: {MODELS}")
            return
        self.cfg["engine"] = name; self.persist()
        self.engine_var.set({v: k for k, v in self.engine_map.items()}[name])
        self.load_engine_async()

    # ---------------------------------------------------------------- window
    def build_window(self):
        import customtkinter as ctk
        r = self.root
        r.title(f"{APP_NAME}")
        r.geometry("900x900"); r.minsize(860, 820)  # v2.8: 860x700; was 860x660 before v2.8 (more settings), 700x930 single column
        # customtkinter replaces the window icon ~200ms after start, so set ours after that
        # (frozen builds keep bundled data in sys._MEIPASS = the _internal folder)
        ico = Path(getattr(sys, "_MEIPASS", ROOT)) / "app.ico"

        def apply_icon():
            try:
                if ico.exists():
                    r.iconbitmap(default=str(ico))
                    r.iconbitmap(str(ico))
            except Exception:
                log.exception("icon")
        apply_icon(); r.after(300, apply_icon)
        r.configure(fg_color=C_BG)
        F = lambda size, weight="normal": ctk.CTkFont(family="Segoe UI", size=size, weight=weight)
        BN = lambda size, weight="normal": ctk.CTkFont(family="Nirmala UI", size=size, weight=weight)
        self.F, self.BN = F, BN  # used by the Word fixes / History dialogs

        # Compact two-column layout (v2.6). The previous single-column layout (one card per row,
        # 700x930) is kept below in _build_window_v1_reference for reference.
        outer = ctk.CTkFrame(r, fg_color=C_BG, corner_radius=0)
        outer.pack(fill="both", expand=True)
        outer.grid_columnconfigure((0, 1), weight=1, uniform="col")

        # ---- header
        head = ctk.CTkFrame(outer, fg_color="transparent")
        head.grid(row=0, column=0, columnspan=2, sticky="ew", padx=20, pady=(16, 6))
        head.grid_columnconfigure(1, weight=1)
        try:
            self._logo = ctk.CTkImage(make_icon("idle", 128), size=(44, 44))
            ctk.CTkLabel(head, image=self._logo, text="").grid(row=0, column=0, rowspan=2, padx=(0, 12))
        except Exception:
            pass
        ctk.CTkLabel(head, text=f"{APP_BN}  Kothok", font=BN(22, "bold"), text_color=C_TEXT).grid(row=0, column=1, sticky="sw")
        ctk.CTkLabel(head, text="Offline dictation • Bangla + English • anywhere on Windows",
                     font=F(12), text_color=C_MUTED).grid(row=1, column=1, sticky="nw")
        self.chip = ctk.CTkLabel(head, text="  Loading…  ", font=F(12, "bold"), corner_radius=12,
                                 fg_color=C_AMBER, text_color="#1a1a1a", height=26)
        self.chip.grid(row=0, column=2, rowspan=2, sticky="e")

        def card(row, col, title, subtitle=None, span=1):
            c = ctk.CTkFrame(outer, fg_color=C_CARD, corner_radius=12, border_width=1, border_color=C_BORDER)
            c.grid(row=row, column=col, columnspan=span, sticky="nsew",
                   padx=(20 if col == 0 else 6, 20 if col + span == 2 else 6), pady=6)
            c.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(c, text=title, font=F(13, "bold"), text_color=C_TEXT).grid(
                row=0, column=0, columnspan=3, sticky="w", padx=16, pady=(12, 0 if subtitle else 6))
            if subtitle:
                ctk.CTkLabel(c, text=subtitle, font=F(11), text_color=C_MUTED, justify="left").grid(
                    row=1, column=0, columnspan=3, sticky="w", padx=16, pady=(0, 6))
            return c

        def label(c, row, text, pady=5):
            ctk.CTkLabel(c, text=text, font=F(12), text_color=C_MUTED, width=82, anchor="w").grid(
                row=row, column=0, sticky="w", padx=(16, 6), pady=pady)

        def segmented(c, row, values, var, command, last=False):
            ctk.CTkSegmentedButton(c, values=values, variable=var, font=F(12),
                                   selected_color=C_SEL, selected_hover_color=C_SEL_H, text_color=C_TEXT,
                                   unselected_color=C_KEY, fg_color=C_KEY, command=command).grid(
                row=row, column=1, columnspan=2, sticky="w", padx=(0, 16), pady=(5, 14 if last else 5))

        save = lambda _v=None: self.save_settings(quiet=True)

        # ---- shortcut (left)
        c = card(1, 0, "Shortcut", "Cursor রেখে shortcut চেপে কথা বলুন।")
        self.hotkey_var = tk.StringVar(value=self.cfg["hotkey"])
        self.hotkey_lbl = ctk.CTkLabel(c, textvariable=self.hotkey_var, font=ctk.CTkFont("Consolas", 18, "bold"),
                                       fg_color=C_KEY, corner_radius=10, text_color=C_TEXT, height=38, width=150)
        self.hotkey_lbl.grid(row=2, column=0, columnspan=2, sticky="w", padx=16, pady=(2, 4))
        self.capture_btn = ctk.CTkButton(c, text="Change shortcut", command=self.begin_capture, width=140,
                                         height=34, fg_color=C_ACCENT, hover_color=C_ACCENT_H, font=F(12, "bold"))
        self.capture_btn.grid(row=2, column=2, sticky="e", padx=16)
        label(c, 3, "Mode")
        self.mode_map = {"Hold to talk": "hold", "Press to start / stop": "toggle"}
        self.mode_var = tk.StringVar(value={v: k for k, v in self.mode_map.items()}[self.cfg["mode"]])
        segmented(c, 3, list(self.mode_map), self.mode_var, save, last=True)

        # ---- recognition (right)
        c = card(1, 1, "Recognition", "সব কিছু আপনার PC-তেই চলে — internet লাগে না।")
        label(c, 2, "Engine")
        self.engine_map = {"Bangla + English": "mixed", "Bangla only (fast)": "bangla"}
        self.engine_var = tk.StringVar(value={v: k for k, v in self.engine_map.items()}[self.cfg["engine"]])
        segmented(c, 2, list(self.engine_map), self.engine_var, save)
        self.lang_var = tk.StringVar(value=LANG_LABELS.get(self.cfg["language"], LANG_LABELS["auto"]))
        # (Language picker stays disabled - see _build_window_v1_reference)
        label(c, 3, "Microphone")
        self.mics = self.list_mics()
        self.mic_var = tk.StringVar(value=self.cfg["device"] or "System default")
        ctk.CTkOptionMenu(c, values=["System default"] + self.mics, variable=self.mic_var, font=F(12),
                          fg_color=C_KEY, button_color=C_KEY, button_hover_color=C_BORDER, width=250, text_color=C_TEXT,
                          dropdown_fg_color=C_CARD, dropdown_text_color=C_TEXT, dropdown_hover_color=C_KEY,
                          dynamic_resizing=False, command=save).grid(
            row=3, column=1, columnspan=2, sticky="w", padx=(0, 16), pady=(5, 14))

        # ---- settings (full width: choices left, switches right)
        c = card(2, 0, "Settings", span=2)
        c.grid_columnconfigure(1, weight=0)
        c.grid_columnconfigure(3, weight=1)
        label(c, 1, "Insert by")
        self.output_map = {"Paste (recommended)": "paste", "Type characters": "type"}
        self.output_var = tk.StringVar(value={v: k for k, v in self.output_map.items()}[self.cfg["output"]])
        segmented(c, 1, list(self.output_map), self.output_var, save)
        label(c, 2, "Theme")
        self.theme_var = tk.StringVar(value=THEMES[self.cfg.get("theme", "light")])
        segmented(c, 2, list(THEMES.values()), self.theme_var,
                  lambda v: self.set_theme({b: a for a, b in THEMES.items()}[v]))
        label(c, 3, "Popup")
        self.pos_var = tk.StringVar(value=POSITIONS[self.cfg.get("popup_position", "bottom-center")])
        segmented(c, 3, list(POSITIONS.values()), self.pos_var,
                  lambda v: self.set_position({b: a for a, b in POSITIONS.items()}[v]))
        label(c, 4, "Digits")
        self.digits_map = {"As spoken": "keep", "বাংলা ০-৯": "bangla", "English 0-9": "english"}
        self.digits_var = tk.StringVar(value={v: k for k, v in self.digits_map.items()}[self.cfg.get("digits", "keep")])
        segmented(c, 4, list(self.digits_map), self.digits_var, save, last=True)
        # (Bangla key / Floating bar rows moved to their own "Bangla typing" card below - was rows 5 and 6 here:
        #  label(c, 5, "Bangla key"); segmented(c, 5, PHONETIC_KEYS...); label(c, 6, "Floating bar"); segmented(c, 6, BAR_POSITIONS...))
        sw = ctk.CTkFrame(c, fg_color="transparent")
        sw.grid(row=1, column=3, rowspan=4, sticky="ne", padx=(10, 16), pady=(4, 12))
        self.restore_var = tk.BooleanVar(value=self.cfg["restore_clipboard"])
        self.space_var = tk.BooleanVar(value=self.cfg["trailing_space"])
        self.sounds_var = tk.BooleanVar(value=self.cfg["sounds"])
        self.autostart_var = tk.BooleanVar(value=self.cfg["autostart"])
        self.voicecmd_var = tk.BooleanVar(value=self.cfg.get("voice_commands", True))
        self.keephist_var = tk.BooleanVar(value=self.cfg.get("keep_history", True))
        for i, (text, var) in enumerate((("Restore clipboard after paste", self.restore_var),
                                         ("Add a space after text", self.space_var),
                                         ("Sound feedback", self.sounds_var),
                                         ("Start with Windows", self.autostart_var),
                                         ("Voice punctuation (দাঁড়ি, কমা…)", self.voicecmd_var),
                                         ("Save dictation history", self.keephist_var))):
            ctk.CTkSwitch(sw, text=text, variable=var, font=F(12), progress_color=C_ACCENT, text_color=C_TEXT,
                          command=save).grid(row=i, column=0, sticky="w", pady=3)

        # ---- recent dictations (full width, compact)
        # ---- Bangla typing (Avro phonetic) - v2.9
        c = card(3, 0, "বাংলা টাইপিং  (Avro phonetic)", "চালু করে ইংরেজি অক্ষরে লিখুন:  ami → আমি,  somossa → সমস্যা.  "
                 "↑ ↓ দিয়ে অন্য শব্দ বাছাই করুন।", span=2)
        c.grid_columnconfigure(1, weight=0); c.grid_columnconfigure(3, weight=1)
        label(c, 2, "On/off key")
        self.phon_var = tk.StringVar(value=PHONETIC_KEYS.get(self.cfg.get("phonetic_key", "F12"), "F12"))
        segmented(c, 2, list(PHONETIC_KEYS.values()), self.phon_var,
                  lambda v: self.set_phonetic_key({b: a for a, b in PHONETIC_KEYS.items()}[v]))
        label(c, 3, "Floating bar")
        self.barpos_var = tk.StringVar(value=BAR_POSITIONS[self.cfg.get("bar_position", "top-right")
                                                         if self.cfg.get("typing_bar", True) else "hidden"])
        ctk.CTkOptionMenu(c, values=list(BAR_POSITIONS.values()), variable=self.barpos_var, font=F(12), width=170,
                          fg_color=C_KEY, button_color=C_KEY, button_hover_color=C_BORDER, text_color=C_TEXT,
                          dropdown_fg_color=C_CARD, dropdown_text_color=C_TEXT, dropdown_hover_color=C_KEY,
                          command=lambda v: self.set_bar_position({b: a for a, b in BAR_POSITIONS.items()}[v])).grid(
            row=3, column=1, sticky="w", pady=(5, 14))
        ctk.CTkLabel(c, text="(drag the bar anywhere)", font=F(11), text_color=C_MUTED).grid(
            row=3, column=2, sticky="w", padx=10, pady=(5, 14))
        tw = ctk.CTkFrame(c, fg_color="transparent")
        tw.grid(row=2, column=3, rowspan=2, sticky="ne", padx=(10, 16), pady=(4, 12))
        self.sugg_var = tk.BooleanVar(value=self.cfg.get("typing_suggestions", True))
        ctk.CTkSwitch(tw, text="Word suggestions (dictionary)", variable=self.sugg_var, font=F(12),
                      progress_color=C_ACCENT, text_color=C_TEXT,
                      command=lambda: self.sugg_var.get() != self.cfg.get("typing_suggestions", True)
                      and self.toggle_suggestions()).pack(anchor="w", pady=3)
        self.typing_btn = ctk.CTkButton(tw, text="Turn Bangla typing on", width=200, height=32,
                                        command=self.toggle_phonetic, fg_color=C_ACCENT, hover_color=C_ACCENT_H,
                                        font=F(12, "bold"))
        self.typing_btn.pack(anchor="w", pady=(6, 0))

        c = card(4, 0, "Recent dictations", span=2)  # was row 3 before v2.9
        c.grid_rowconfigure(1, weight=1)
        outer.grid_rowconfigure(4, weight=1)
        bf = ctk.CTkFrame(c, fg_color="transparent")
        bf.grid(row=0, column=2, sticky="e", padx=16, pady=(10, 4))
        # (was: "Word fixes" -> edit_word_fixes; now one "My words" dialog with hotwords and shortcuts too)
        ctk.CTkButton(bf, text="My words", width=90, height=28, command=self.edit_my_words, fg_color=C_ACCENT,
                      hover_color=C_ACCENT_H, font=F(12, "bold")).pack(side="left", padx=(0, 8))
        ctk.CTkButton(bf, text="File → text", width=90, height=28, command=self.transcribe_file, fg_color=C_KEY,
                      text_color=C_TEXT, hover_color=C_BORDER, font=F(12)).pack(side="left", padx=(0, 8))
        ctk.CTkButton(bf, text="History", width=80, height=28, command=self.open_history, fg_color=C_KEY,
                      text_color=C_TEXT, hover_color=C_BORDER, font=F(12)).pack(side="left", padx=(0, 8))
        ctk.CTkButton(bf, text="Copy last", width=90, height=28, command=self.copy_last, fg_color=C_KEY,
                      text_color=C_TEXT, hover_color=C_BORDER, font=F(12)).pack(side="left")
        ctk.CTkButton(bf, text="Clear", width=70, height=28, command=lambda: self.text.delete("1.0", "end"),
                      fg_color=C_KEY, hover_color=C_BORDER, text_color=C_TEXT, font=F(12)).pack(side="left", padx=(8, 0))
        self.text = ctk.CTkTextbox(c, height=56, font=BN(14), fg_color=C_KEY, text_color=C_TEXT,
                                   border_width=0, corner_radius=10, wrap="word")
        self.text.grid(row=1, column=0, columnspan=3, sticky="nsew", padx=16, pady=(0, 14))

        # ---- footer
        foot = ctk.CTkFrame(outer, fg_color="transparent")
        foot.grid(row=5, column=0, columnspan=2, sticky="ew", padx=20, pady=(2, 14))
        self.status_var = tk.StringVar(value="Starting…")
        ctk.CTkLabel(foot, textvariable=self.status_var, font=F(11), text_color=C_MUTED).pack(side="left")
        self.stats_var = tk.StringVar(value=self.stats_text())
        ctk.CTkLabel(foot, textvariable=self.stats_var, font=BN(11), text_color=C_MUTED).pack(side="left", padx=(14, 0))
        for item in self.load_history()[-5:]:  # show the last few saved dictations
            self.history.append(item["text"]); self.text.insert("end", item["text"] + "\n")
        self.text.see("end")
        link = ctk.CTkLabel(foot, text=f"v{VERSION}  •  Developed by rotexit.com", font=F(11, "bold"),
                            text_color=C_ACCENT, cursor="hand2")
        ctk.CTkButton(foot, text="Minimise to tray", width=140, height=30, command=self.hide_window,
                      fg_color=C_ACCENT, hover_color=C_ACCENT_H, font=F(12, "bold")).pack(side="right", padx=(12, 0))
        link.pack(side="right")
        link.bind("<Button-1>", lambda e: os.startfile(WEBSITE))

    def _build_window_v1_reference(self):  # pragma: no cover - old layout, not called
        """Previous single-column settings layout, kept for reference."""
        return
        # outer = ctk.CTkFrame(r, fg_color=C_BG, corner_radius=0)
        # outer.pack(fill="both", expand=True)
        # outer.grid_columnconfigure(0, weight=1)

        # # ---- header
        # head = ctk.CTkFrame(outer, fg_color="transparent"); head.grid(row=0, column=0, sticky="ew", padx=24, pady=(22, 6))
        # head.grid_columnconfigure(1, weight=1)
        # try:
        #     self._logo = ctk.CTkImage(make_icon("idle", 128), size=(52, 52))
        #     ctk.CTkLabel(head, image=self._logo, text="").grid(row=0, column=0, rowspan=2, padx=(0, 14))
        # except Exception:
        #     pass
        # ctk.CTkLabel(head, text=f"{APP_BN}  Kothok", font=BN(26, "bold"), text_color=C_TEXT).grid(row=0, column=1, sticky="sw")
        # ctk.CTkLabel(head, text="Offline dictation • Bangla + English • anywhere on Windows",
        #              font=F(12), text_color=C_MUTED).grid(row=1, column=1, sticky="nw")
        # self.chip = ctk.CTkLabel(head, text="  Loading…  ", font=F(12, "bold"), corner_radius=12,
        #                          fg_color=C_AMBER, text_color="#1a1a1a", height=26)
        # self.chip.grid(row=0, column=2, rowspan=2, sticky="e")

        # def card(row, title, subtitle=None):
        #     c = ctk.CTkFrame(outer, fg_color=C_CARD, corner_radius=14, border_width=1, border_color=C_BORDER)
        #     c.grid(row=row, column=0, sticky="ew", padx=24, pady=6)
        #     c.grid_columnconfigure(1, weight=1)
        #     ctk.CTkLabel(c, text=title, font=F(14, "bold"), text_color=C_TEXT).grid(
        #         row=0, column=0, columnspan=3, sticky="w", padx=18, pady=(14, 0 if subtitle else 8))
        #     if subtitle:
        #         ctk.CTkLabel(c, text=subtitle, font=F(11), text_color=C_MUTED, justify="left").grid(
        #             row=1, column=0, columnspan=3, sticky="w", padx=18, pady=(0, 8))
        #     return c

        # def label(c, row, text):
        #     ctk.CTkLabel(c, text=text, font=F(12), text_color=C_MUTED, width=110, anchor="w").grid(
        #         row=row, column=0, sticky="w", padx=(18, 8), pady=6)

        # # ---- shortcut card
        # c = card(1, "Shortcut", "কার্সর যেখানে রাখবেন, shortcut চেপে কথা বলুন — লেখা সেখানেই বসে যাবে।")
        # self.hotkey_var = tk.StringVar(value=self.cfg["hotkey"])
        # self.hotkey_lbl = ctk.CTkLabel(c, textvariable=self.hotkey_var, font=ctk.CTkFont("Consolas", 20, "bold"),
        #                                fg_color=C_KEY, corner_radius=10, text_color=C_TEXT, height=44, width=220)
        # self.hotkey_lbl.grid(row=2, column=0, columnspan=2, sticky="w", padx=18, pady=(2, 8))
        # self.capture_btn = ctk.CTkButton(c, text="Change shortcut", command=self.begin_capture, width=150,
        #                                  height=36, fg_color=C_ACCENT, hover_color=C_ACCENT_H, font=F(12, "bold"))
        # self.capture_btn.grid(row=2, column=2, sticky="e", padx=18)
        # label(c, 3, "Mode")
        # self.mode_map = {"Hold to talk": "hold", "Press to start / stop": "toggle"}
        # self.mode_var = tk.StringVar(value={v: k for k, v in self.mode_map.items()}[self.cfg["mode"]])
        # ctk.CTkSegmentedButton(c, values=list(self.mode_map), variable=self.mode_var, font=F(12),
        #                        selected_color=C_SEL, selected_hover_color=C_SEL_H, text_color=C_TEXT, unselected_color=C_KEY, fg_color=C_KEY,
        #                        command=lambda _v: self.save_settings(quiet=True)).grid(
        #     row=3, column=1, columnspan=2, sticky="w", padx=(0, 18), pady=(6, 16))

        # # ---- recognition card
        # c = card(2, "Recognition", "সব কিছু আপনার PC-তেই চলে — internet বা cloud লাগে না।")
        # label(c, 2, "Engine")
        # self.engine_map = {"Bangla + English": "mixed", "Bangla only (fast)": "bangla"}
        # self.engine_var = tk.StringVar(value={v: k for k, v in self.engine_map.items()}[self.cfg["engine"]])
        # ctk.CTkSegmentedButton(c, values=list(self.engine_map), variable=self.engine_var, font=F(12),
        #                        selected_color=C_SEL, selected_hover_color=C_SEL_H, text_color=C_TEXT, unselected_color=C_KEY, fg_color=C_KEY,
        #                        command=lambda _v: self.save_settings(quiet=True)).grid(
        #     row=2, column=1, columnspan=2, sticky="w", padx=(0, 18), pady=6)
        # self.lang_var = tk.StringVar(value=LANG_LABELS.get(self.cfg["language"], LANG_LABELS["auto"]))
        # # Language picker disabled: it only applied to the old turbo engine; "Bangla + English" now
        # # detects English phrases automatically.
        # # label(c, 3, "Language")
        # # ctk.CTkOptionMenu(c, values=list(LANG_LABELS.values()), variable=self.lang_var, font=F(12),
        # #                   fg_color=C_KEY, button_color=C_KEY, button_hover_color=C_BORDER, width=260,
        # #                   command=lambda _v: self.save_settings(quiet=True)).grid(
        # #     row=3, column=1, columnspan=2, sticky="w", pady=6)
        # label(c, 4, "Microphone")
        # self.mics = self.list_mics()
        # self.mic_var = tk.StringVar(value=self.cfg["device"] or "System default")
        # ctk.CTkOptionMenu(c, values=["System default"] + self.mics, variable=self.mic_var, font=F(12),
        #                   fg_color=C_KEY, button_color=C_KEY, button_hover_color=C_BORDER, width=380, text_color=C_TEXT,
        #                   dropdown_fg_color=C_CARD, dropdown_text_color=C_TEXT, dropdown_hover_color=C_KEY,
        #                   dynamic_resizing=False, command=lambda _v: self.save_settings(quiet=True)).grid(
        #     row=4, column=1, columnspan=2, sticky="w", pady=(6, 16))

        # # ---- behaviour card
        # c = card(3, "Behaviour")
        # label(c, 1, "Insert by")
        # self.output_map = {"Paste (recommended)": "paste", "Type characters": "type"}
        # self.output_var = tk.StringVar(value={v: k for k, v in self.output_map.items()}[self.cfg["output"]])
        # ctk.CTkSegmentedButton(c, values=list(self.output_map), variable=self.output_var, font=F(12),
        #                        selected_color=C_SEL, selected_hover_color=C_SEL_H, text_color=C_TEXT, unselected_color=C_KEY, fg_color=C_KEY,
        #                        command=lambda _v: self.save_settings(quiet=True)).grid(
        #     row=1, column=1, columnspan=2, sticky="w", pady=6)
        # sw = ctk.CTkFrame(c, fg_color="transparent"); sw.grid(row=2, column=0, columnspan=3, sticky="ew", padx=18, pady=(4, 14))
        # sw.grid_columnconfigure((0, 1), weight=1)
        # self.restore_var = tk.BooleanVar(value=self.cfg["restore_clipboard"])
        # self.space_var = tk.BooleanVar(value=self.cfg["trailing_space"])
        # self.sounds_var = tk.BooleanVar(value=self.cfg["sounds"])
        # self.autostart_var = tk.BooleanVar(value=self.cfg["autostart"])
        # for i, (text, var) in enumerate((("Restore clipboard after paste", self.restore_var),
        #                                  ("Add a space after text", self.space_var),
        #                                  ("Sound feedback", self.sounds_var),
        #                                  ("Start with Windows", self.autostart_var))):
        #     ctk.CTkSwitch(sw, text=text, variable=var, font=F(12), progress_color=C_ACCENT, text_color=C_TEXT,
        #                   command=lambda: self.save_settings(quiet=True)).grid(
        #         row=i // 2, column=i % 2, sticky="w", pady=5)
        # label(c, 3, "Theme")
        # self.theme_var = tk.StringVar(value=THEMES[self.cfg.get("theme", "light")])
        # ctk.CTkSegmentedButton(c, values=list(THEMES.values()), variable=self.theme_var, font=F(12),
        #                        selected_color=C_SEL, selected_hover_color=C_SEL_H, text_color=C_TEXT, unselected_color=C_KEY, fg_color=C_KEY,
        #                        command=lambda v: self.set_theme({b: a for a, b in THEMES.items()}[v])).grid(
        #     row=3, column=1, columnspan=2, sticky="w", pady=(0, 8))
        # label(c, 4, "Popup")
        # self.pos_var = tk.StringVar(value=POSITIONS[self.cfg.get("popup_position", "bottom-center")])
        # ctk.CTkSegmentedButton(c, values=list(POSITIONS.values()), variable=self.pos_var, font=F(12),
        #                        selected_color=C_SEL, selected_hover_color=C_SEL_H, text_color=C_TEXT, unselected_color=C_KEY, fg_color=C_KEY,
        #                        command=lambda v: self.set_position({b: a for a, b in POSITIONS.items()}[v])).grid(
        #     row=4, column=1, columnspan=2, sticky="w", pady=(0, 14))

        # # ---- history card
        # c = card(4, "Recent dictations", "এখানে click করে shortcut চেপে test করতে পারেন।")
        # c.grid_rowconfigure(2, weight=1)
        # c.grid_configure(sticky="nsew"); outer.grid_rowconfigure(4, weight=1)
        # self.text = ctk.CTkTextbox(c, height=70, font=BN(15), fg_color=C_KEY, text_color=C_TEXT,
        #                            border_width=0, corner_radius=10, wrap="word")
        # self.text.grid(row=2, column=0, columnspan=3, sticky="nsew", padx=18, pady=(0, 10))
        # bf = ctk.CTkFrame(c, fg_color="transparent"); bf.grid(row=3, column=0, columnspan=3, sticky="ew", padx=18, pady=(0, 14))
        # ctk.CTkButton(bf, text="Copy last", width=110, command=self.copy_last, fg_color=C_KEY, text_color=C_TEXT,
        #               hover_color=C_BORDER, font=F(12)).pack(side="left")
        # ctk.CTkButton(bf, text="Clear", width=80, command=lambda: self.text.delete("1.0", "end"),
        #               fg_color=C_KEY, hover_color=C_BORDER, text_color=C_TEXT, font=F(12)).pack(side="left", padx=8)
        # ctk.CTkButton(bf, text="Minimise to tray", width=150, command=self.hide_window, fg_color=C_ACCENT,
        #               hover_color=C_ACCENT_H, font=F(12, "bold")).pack(side="right")


    def list_mics(self):
        try:
            import sounddevice as sd
            default_api = sd.default.hostapi if isinstance(sd.default.hostapi, int) else 0
            names = []
            for d in sd.query_devices():
                if d["max_input_channels"] > 0 and d["hostapi"] == default_api and d["name"] not in names:
                    names.append(d["name"])
            return names
        except Exception:
            log.exception("list mics")
            return []

    def begin_capture(self):
        self.hotkey_var.set("Press keys…")
        self.capture_btn.configure(state="disabled", text="Esc = cancel")
        self.hook.capture = True

    def on_captured(self, combo):
        self.capture_btn.configure(state="normal", text="Change shortcut")
        if combo:
            try:
                self.hook.set_hotkey(combo)
                self.cfg["hotkey"] = combo; self.persist()
            except ValueError as exc:
                messagebox.showerror(APP_NAME, str(exc))
        self.hotkey_var.set(self.cfg["hotkey"])
        self.refresh_ready()

    def save_settings(self, quiet=False):
        engine = self.engine_map[self.engine_var.get()]
        language = {v: k for k, v in LANG_LABELS.items()}[self.lang_var.get()]
        mic = self.mic_var.get()
        if not engine_available(engine):
            messagebox.showwarning(APP_NAME, f"That model is not installed.\nPut it in: {MODELS}")
            self.engine_var.set({v: k for k, v in self.engine_map.items()}[self.cfg["engine"]])
            return
        reload_needed = engine != self.cfg["engine"]
        if self.autostart_var.get() != self.cfg["autostart"]:
            try:
                set_autostart(self.autostart_var.get())
            except OSError as exc:
                messagebox.showerror(APP_NAME, f"Could not change startup setting:\n{exc}")
        self.cfg.update(engine=engine, language=language, device="" if mic == "System default" else mic,
                        mode=self.mode_map[self.mode_var.get()], output=self.output_map[self.output_var.get()],
                        restore_clipboard=self.restore_var.get(), trailing_space=self.space_var.get(),
                        sounds=self.sounds_var.get(), autostart=self.autostart_var.get(),
                        voice_commands=self.voicecmd_var.get(), keep_history=self.keephist_var.get(),
                        digits=self.digits_map[self.digits_var.get()])
        self.persist()
        if reload_needed or not self.engine:
            self.load_engine_async()
        else:
            self.refresh_ready()

    def edit_word_fixes(self):
        """Small editor for the user's own corrections (names, brands, words the model keeps mishearing)."""
        import customtkinter as ctk  # (missing before v2.8 - the dialog failed with NameError)
        F, BN = self.F, self.BN
        w = ctk.CTkToplevel(self.root)
        w.title("Word fixes"); w.geometry("460x420"); w.transient(self.root); w.grab_set()
        ctk.CTkLabel(w, text="ভুল শব্দ = সঠিক শব্দ   (প্রতি লাইনে একটা)", font=BN(14, "bold"),
                     text_color=C_TEXT).pack(anchor="w", padx=16, pady=(14, 2))
        ctk.CTkLabel(w, text="Example:  কতক = কথক     rotex it = rotexit\nEvery dictation is corrected with this list.",
                     font=F(11), text_color=C_MUTED, justify="left").pack(anchor="w", padx=16)
        box = ctk.CTkTextbox(w, font=BN(14), fg_color=C_KEY, text_color=C_TEXT, corner_radius=10)
        box.pack(fill="both", expand=True, padx=16, pady=10)
        box.insert("1.0", self.cfg.get("word_fixes", ""))

        def done():
            self.cfg["word_fixes"] = box.get("1.0", "end").strip()
            self.persist(); w.destroy()
        ctk.CTkButton(w, text="Save", command=done, fg_color=C_ACCENT, hover_color=C_ACCENT_H,
                      font=F(12, "bold")).pack(anchor="e", padx=16, pady=(0, 14))

    def refresh_ready(self):
        if self.engine:
            typing = "  •  বাংলা টাইপিং চালু" if self.typer.enabled else ""
            self.set_status(f"Ready — {self.hotkey_hint()}{typing}", "idle")

    def persist(self):
        LIVE_CFG.clear(); LIVE_CFG.update(self.cfg)
        try:
            save_config(self.cfg)
        except OSError:
            log.exception("save config")

    def sync_snippets(self):
        snips = snippet_map(self.cfg)
        self.hook.expander.snippets = snips
        self.typer.snippets = snips

    # ---- "My words": word fixes + hotwords + text shortcuts in one dialog (v2.10)
    def edit_my_words(self, tab="Hotwords"):
        import customtkinter as ctk
        F, BN = self.F, self.BN
        w = ctk.CTkToplevel(self.root)
        w.title("My words"); w.geometry("560x520"); w.transient(self.root); w.grab_set()
        w.configure(fg_color=C_BG)
        tv = ctk.CTkTabview(w, fg_color=C_CARD, segmented_button_selected_color=C_ACCENT,
                            segmented_button_selected_hover_color=C_ACCENT_H, segmented_button_fg_color=C_KEY,
                            segmented_button_unselected_color=C_KEY, segmented_button_unselected_hover_color=C_BORDER,
                            text_color=C_TEXT, corner_radius=12)
        tv.pack(fill="both", expand=True, padx=12, pady=(6, 0))
        pages = [
            ("Hotwords", "hotwords", "আপনার নাম, কোম্পানি, বিশেষ শব্দ — প্রতি লাইনে একটা",
             "কথা বলার সময় এগুলোকে বেশি গুরুত্ব দেওয়া হয়, আর কাছাকাছি শোনালে ঠিক বানানে বসে।\n"
             "Example:  কথক     রোটেক্সিট     Rotexit     Dhaka Bank"),
            ("Text shortcuts", "snippets", "ছোট শব্দ = পুরো লেখা   (প্রতি লাইনে একটা)",
             "টাইপ করে Space / Enter চাপলে পুরো লেখা বসে যায়; বললেও কাজ করে।  \\n = নতুন লাইন\n"
             "Example:  ;addr = বাড়ি ১২, রোড ৫, ধানমন্ডি, ঢাকা     ;mail = hello@example.com"),
            ("Word fixes", "word_fixes", "ভুল শব্দ = সঠিক শব্দ   (প্রতি লাইনে একটা)",
             "Example:  কতক = কথক     rotex it = rotexit\nEvery dictation is corrected with this list."),
        ]
        boxes = {}
        for title, key, head, hint in pages:
            t = tv.add(title)
            ctk.CTkLabel(t, text=head, font=BN(14, "bold"), text_color=C_TEXT).pack(anchor="w", padx=6, pady=(4, 2))
            ctk.CTkLabel(t, text=hint, font=BN(11), text_color=C_MUTED, justify="left").pack(anchor="w", padx=6)
            box = ctk.CTkTextbox(t, font=BN(14), fg_color=C_KEY, text_color=C_TEXT, corner_radius=10)
            box.pack(fill="both", expand=True, padx=6, pady=8)
            box.insert("1.0", self.cfg.get(key, ""))
            boxes[key] = box
        tv.set(tab)
        self.centre_dialog(w)

        def done():
            for key, box in boxes.items():
                self.cfg[key] = box.get("1.0", "end").strip()
            self.persist(); self.sync_snippets(); w.destroy()
        ctk.CTkButton(w, text="Save", command=done, fg_color=C_ACCENT, hover_color=C_ACCENT_H,
                      font=F(12, "bold")).pack(anchor="e", padx=16, pady=12)

    # ---- audio file -> text (v2.10)
    def transcribe_file(self):
        from tkinter import filedialog
        import customtkinter as ctk
        if not self.engine:
            messagebox.showinfo(APP_NAME, "ভয়েস মডেল এখনো লোড হচ্ছে, একটু পরে আবার চেষ্টা করুন।"); return
        path = filedialog.askopenfilename(
            parent=self.root, title="Audio file → text",
            filetypes=[("Audio", "*.wav *.mp3 *.ogg *.opus *.oga *.flac *.m4a *.mp4 *.aac *.amr *.webm"), ("All files", "*.*")])
        if not path:
            return
        F, BN = self.F, self.BN
        w = ctk.CTkToplevel(self.root)
        w.title("Audio file → text"); w.geometry("640x500"); w.transient(self.root)
        w.configure(fg_color=C_BG)
        self.centre_dialog(w)
        ctk.CTkLabel(w, text=Path(path).name, font=F(13, "bold"), text_color=C_TEXT).pack(anchor="w", padx=16, pady=(14, 0))
        status = ctk.CTkLabel(w, text="ফাইল পড়ছি…", font=BN(12), text_color=C_MUTED)
        status.pack(anchor="w", padx=16)
        bar = ctk.CTkProgressBar(w, progress_color=C_ACCENT); bar.set(0)
        bar.pack(fill="x", padx=16, pady=(6, 0))
        box = ctk.CTkTextbox(w, font=BN(14), fg_color=C_KEY, text_color=C_TEXT, corner_radius=10, wrap="word")
        box.pack(fill="both", expand=True, padx=16, pady=10)
        row = ctk.CTkFrame(w, fg_color="transparent"); row.pack(fill="x", padx=16, pady=(0, 14))
        state = {"stop": False}

        def copy():
            clipboard_set(box.get("1.0", "end").strip()); status.configure(text="কপি হয়েছে ✓")

        def save():
            out = filedialog.asksaveasfilename(parent=w, defaultextension=".txt", initialfile=Path(path).stem + ".txt",
                                               filetypes=[("Text", "*.txt")])
            if out:
                Path(out).write_text(box.get("1.0", "end").strip() + "\n", encoding="utf-8")
                status.configure(text="সেভ হয়েছে: " + Path(out).name)
        ctk.CTkButton(row, text="Copy", width=90, command=copy, fg_color=C_ACCENT, hover_color=C_ACCENT_H,
                      font=F(12, "bold")).pack(side="left")
        ctk.CTkButton(row, text="Save .txt", width=90, command=save, fg_color=C_KEY, text_color=C_TEXT,
                      hover_color=C_BORDER, font=F(12)).pack(side="left", padx=8)
        ctk.CTkButton(row, text="Close", width=80, command=lambda: (state.update(stop=True), w.destroy()),
                      fg_color=C_KEY, text_color=C_TEXT, hover_color=C_BORDER, font=F(12)).pack(side="right")
        w.protocol("WM_DELETE_WINDOW", lambda: (state.update(stop=True), w.destroy()))

        def ui(fn):
            self.ui.put(("call", lambda: w.winfo_exists() and fn()))

        def work():
            try:
                audio = load_audio_file(path)
            except Exception as exc:
                ui(lambda: status.configure(text=str(exc), text_color=C_RED)); return
            total = max(1, len(audio))
            mins = total / 16000 / 60
            ui(lambda: status.configure(text=f"লিখছি… ({mins:.1f} মিনিট অডিও)"))
            cfg = dict(self.cfg, voice_commands=False)
            done = 0
            for block in audio_blocks(audio):
                if state["stop"]:
                    return
                s = self.engine.session()
                s.feed(16000, block)
                text = post_process(s.finish().strip(), cfg)
                done += len(block)
                frac = done / total
                if text:
                    ui(lambda t=text: (box.insert("end", t + " "), box.see("end")))
                ui(lambda f=frac: (bar.set(f), status.configure(text=f"লিখছি… {int(f * 100)}%")))
            ui(lambda: status.configure(text="শেষ ✓  — Copy বা Save .txt চাপুন", text_color=C_ACCENT))
            log.info("transcribed file %.1f min", mins)
        threading.Thread(target=work, name="FileTranscribe", daemon=True).start()

    def add_history(self, text):
        self.history.append(text)
        try:
            self.typer.usage.add_text(text)  # dictated words count for typing suggestions too (v2.11.1)
        except Exception:
            log.exception("word usage")
        self.text.insert("end", text + "\n")
        self.text.see("end")
        words = len(text.split())
        st = self.cfg.setdefault("stats", {"total_words": 0, "day": "", "today_words": 0})
        today = time.strftime("%Y-%m-%d")
        if st.get("day") != today:
            st["day"], st["today_words"] = today, 0
        st["today_words"] = st.get("today_words", 0) + words
        st["total_words"] = st.get("total_words", 0) + words
        self.persist()
        if hasattr(self, "stats_var"):
            self.stats_var.set(self.stats_text())
        if self.cfg.get("keep_history", True):
            items = self.load_history()
            items.append({"time": time.strftime("%Y-%m-%d %H:%M"), "text": text})
            try:
                HISTORY_FILE.write_text(json.dumps(items[-500:], ensure_ascii=False, indent=0), encoding="utf-8")
            except OSError:
                log.exception("save history")

    def stats_text(self):
        st = self.cfg.get("stats") or {}
        today = st.get("today_words", 0) if st.get("day") == time.strftime("%Y-%m-%d") else 0
        return f"আজ {today} শব্দ  •  মোট {st.get('total_words', 0)} শব্দ"

    @staticmethod
    def load_history():
        try:
            items = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            return [i for i in items if isinstance(i, dict) and "text" in i]
        except FileNotFoundError:
            return []
        except Exception:
            log.exception("bad history file")
            return []

    def open_history(self):
        """Searchable list of saved dictations (history.json). Click an entry to copy it."""
        import customtkinter as ctk
        F, BN = self.F, self.BN
        w = ctk.CTkToplevel(self.root)
        w.title("Dictation history"); w.geometry("620x520"); w.transient(self.root)
        top = ctk.CTkFrame(w, fg_color="transparent"); top.pack(fill="x", padx=16, pady=(14, 6))
        q = ctk.CTkEntry(top, placeholder_text="Search / খুঁজুন…", font=BN(13), height=34)  # (no textvariable:
        q.pack(side="left", fill="x", expand=True)                                         #  it hides the placeholder)
        info = ctk.CTkLabel(w, text="", font=F(11), text_color=C_MUTED); info.pack(anchor="w", padx=16)
        lst = ctk.CTkScrollableFrame(w, fg_color=C_KEY, corner_radius=10)
        lst.pack(fill="both", expand=True, padx=16, pady=(4, 10))

        def copy(t):
            clipboard_set(t); info.configure(text="Copied ✓  " + t[:60])

        def render(*_):
            for child in lst.winfo_children():
                child.destroy()
            needle = q.get().strip().lower()
            items = [i for i in reversed(self.load_history()) if needle in i["text"].lower()][:200]
            info.configure(text=f"{len(items)} item(s) — click one to copy" if items else "Nothing saved yet")
            for it in items:
                ctk.CTkButton(lst, text=f"{it.get('time', '')}   {it['text'][:90]}", anchor="w", font=BN(13),
                              fg_color=C_CARD, hover_color=C_BORDER, text_color=C_TEXT, height=34,
                              command=lambda t=it["text"]: copy(t)).pack(fill="x", pady=2, padx=2)
        q.bind("<KeyRelease>", render)

        def clear_all():
            if messagebox.askyesno(APP_NAME, "Delete all saved dictations?", parent=w):
                try:
                    HISTORY_FILE.unlink()
                except FileNotFoundError:
                    pass
                render()
        ctk.CTkButton(top, text="Delete all", width=90, height=34, command=clear_all, fg_color=C_KEY,
                      text_color=C_TEXT, hover_color=C_BORDER, font=F(12)).pack(side="left", padx=(8, 0))
        render()

    def copy_last(self):
        if self.history:
            clipboard_set(self.history[-1])

    def set_status(self, msg, state=None):
        if hasattr(self, "status_var"):
            self.status_var.set(msg)
        if state and hasattr(self, "chip"):
            text, colour = {"idle": ("Ready", C_GREEN), "rec": ("Listening", C_RED),
                            "busy": ("Working", C_AMBER), "error": ("Problem", C_GREY)}[state]
            if state == "idle" and self.paused:
                text, colour = "Paused", C_GREY
            self.chip.configure(text=f"  ●  {text}  ", fg_color=colour)
        if state:
            self.set_tray_state(state, msg)

    def show_window(self):
        self.root.deiconify(); self.root.lift(); self.root.focus_force()
        if not getattr(self, "_centred", False):
            self._centred = True
            self.root.after(60, self.centre_window)

    def centre_dialog(self, w):
        """Put a dialog in the middle of the settings window (real pixels; Tk geometry is DPI-scaled)."""
        def place():
            try:
                hwnd = user32.GetParent(w.winfo_id()) or w.winfo_id()
                main = user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
                a, b, wa = wintypes.RECT(), wintypes.RECT(), wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(a))
                user32.SystemParametersInfoW(0x30, 0, ctypes.byref(wa), 0)
                if user32.IsWindowVisible(main):
                    user32.GetWindowRect(main, ctypes.byref(b))
                else:
                    b = wa
                dw, dh = a.right - a.left, a.bottom - a.top
                x = min(max(b.left + (b.right - b.left - dw) // 2, wa.left), wa.right - dw)
                y = min(max(b.top + (b.bottom - b.top - dh) // 2, wa.top), wa.bottom - dh)
                user32.SetWindowPos(hwnd, None, x, y, 0, 0, 0x1 | 0x4)
            except Exception:
                log.exception("centre dialog")
        w.after(60, place)

    def centre_window(self):
        """Centre the window in the work area (screen minus taskbar), using real pixel sizes."""
        try:
            self.root.update_idletasks()
            hwnd = user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            win, wa = wintypes.RECT(), wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(win))
            user32.SystemParametersInfoW(0x30, 0, ctypes.byref(wa), 0)  # SPI_GETWORKAREA
            w, h = win.right - win.left, win.bottom - win.top
            x = wa.left + max(0, (wa.right - wa.left - w) // 2)
            y = wa.top + max(0, (wa.bottom - wa.top - h) // 2)
            user32.SetWindowPos(hwnd, None, x, y, 0, 0, 0x1 | 0x4 | 0x10)  # NOSIZE | NOZORDER | NOACTIVATE
        except Exception:
            log.exception("centre window")

    def hide_window(self):
        self.root.withdraw()
        if not self.tray_hint_shown:
            self.tray_hint_shown = True
            self.notify(f"কথক background-এ চালু আছে। {self.talk_hint_bn()}। "
                        "আবার খুলতে ঘড়ির পাশের icon-এ ক্লিক করুন।")

    def quit(self):
        if self.recording:
            self.stop_recording()
        self.hook.stop()
        try:
            self.typer.usage.save(force=True)
        except Exception:
            log.exception("save word usage")
        if self.tray:
            self.tray.stop()
        self.root.after(50, self.root.destroy)


def splash_text(text):
    """Status line on the startup banner (frozen build only - see Kothok.spec)."""
    try:
        import pyi_splash
        pyi_splash.update_text(text)
    except Exception:
        pass


def close_splash():
    try:
        import pyi_splash
        pyi_splash.close()
    except Exception:
        pass


kernel32.CreateEventW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
kernel32.CreateEventW.restype = wintypes.HANDLE
kernel32.SetEvent.argtypes = (wintypes.HANDLE,)
kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
SHOW_EVENT = f"Local\\{APP_ID}_ShowWindow"


def single_instance():
    handle = kernel32.CreateMutexW(None, False, f"Local\\{APP_ID}_SingleInstance")
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        # Already running: ask that copy to bring its window to the front (was only an "already running" box)
        close_splash()
        if "--tray" not in sys.argv:
            ev = kernel32.CreateEventW(None, False, False, SHOW_EVENT)
            if not (ev and kernel32.SetEvent(ev)):
                user32.MessageBoxW(None, f"{APP_NAME} is already running.\nLook for the microphone icon in the system tray.",
                                   APP_NAME, 0x40)
        sys.exit(0)
    return handle


def watch_show_requests(app):
    """A second launch of Kothok.exe signals SHOW_EVENT -> open this (running) copy's window."""
    ev = kernel32.CreateEventW(None, False, False, SHOW_EVENT)
    while ev:
        if kernel32.WaitForSingleObject(ev, 0xFFFFFFFF) == 0:
            app.ui.put(("tray", app.show_window))


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    try:  # own taskbar identity, so Windows shows the Kothok icon instead of python/tk
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)  # was "rotexit.Kothok" - shown as the toast heading
    except Exception:
        pass
    try:  # name + icon for notifications (otherwise Windows shows "rotexit.Kothok" with no icon)
        ico = Path(getattr(sys, "_MEIPASS", ROOT)) / "app.ico"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Software\\Classes\\AppUserModelId\\" + APP_ID) as k:
            winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
            if ico.exists():
                winreg.SetValueEx(k, "IconUri", 0, winreg.REG_SZ, str(ico))
    except OSError:
        pass
    globals()["_MUTEX"] = single_instance()  # must stay alive for the process lifetime
    disable_old_autostarts()  # old v1 / install-startup.ps1 shortcuts started a second app at login
    log.info("starting %s %s from %s", APP_NAME, VERSION, ROOT)
    splash_text("Starting…")
    import customtkinter as ctk
    # ctk.set_appearance_mode("dark")  # was dark only; now Light (default) / Dark / System
    theme = load_config().get("theme", "light")
    ctk.set_appearance_mode(theme if theme in THEMES else "light")
    root = ctk.CTk()
    root.report_callback_exception = lambda *a: log.error("tk error:\n%s", "".join(traceback.format_exception(*a)))
    splash_text("Opening window…")
    app = App(root)
    threading.Thread(target=watch_show_requests, args=(app,), name="ShowRequests", daemon=True).start()
    root.after(400, close_splash)  # window is drawn by now; models keep loading ("Loading…" chip)
    root.mainloop()
    log.info("exit")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log.exception("fatal")
        close_splash()
        user32.MessageBoxW(None, f"Unexpected error - see log:\n{LOG_FILE}\n\n{traceback.format_exc()[-600:]}",
                           APP_NAME, 0x10)
        raise
