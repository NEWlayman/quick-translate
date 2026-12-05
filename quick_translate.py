#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
划词即译 —— 在任意软件里选中一段文字，自动翻译，无需先输入。

    pythonw quick_translate.py            常驻后台（推荐，无控制台窗口）
    python  quick_translate.py --demo     预览弹窗样式
    python  quick_translate.py --selftest 命令行自检

仅使用 Python 标准库（tkinter + ctypes），无需安装任何依赖。
"""

import ctypes
import ctypes.wintypes as wt
import json
import os
import queue
import re
import socket
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request

import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox

APP_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(APP_DIR, "config.json")
HISTORY_PATH = os.path.join(APP_DIR, "history.json")
HISTORY_MAX = 100


def load_history():
    try:
        with open(HISTORY_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, list):
            return [e for e in data if isinstance(e, dict)][-HISTORY_MAX:]
    except Exception:
        pass
    return []


def save_history(entries):
    try:
        with open(HISTORY_PATH, "w", encoding="utf-8") as fh:
            json.dump(entries[-HISTORY_MAX:], fh, ensure_ascii=False, indent=1)
    except Exception:
        pass
MUTEX_NAME = "Local\\QuickTranslate_9F3A1C"
DEBUG = bool(os.environ.get("QT_DEBUG"))


def log(*args):
    if DEBUG:
        print("[qt]", *args, flush=True)

DEFAULT_CONFIG = {
    "enabled": True,
    "auto_drag": True,
    "auto_double_click": True,
    "min_chars": 2,
    "max_chars": 6000,
    "drag_threshold_px": 10,
    "target_lang": "auto",
    "engine": "auto",
    "proxy": "auto",
    "proxy_url": "http://127.0.0.1:7897",
    "popup_width": 440,
    "popup_timeout_ms": 0,
    "show_original": True,
    "restore_clipboard": True,
    "transparent_corners": False,
    "skip_classes": [
        "Progman",
        "WorkerW",
        "Shell_TrayWnd",
        "Shell_SecondaryTrayWnd",
        "CabinetWClass",
        "ExploreWClass",
    ],
}

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)

user32.OpenClipboard.argtypes = [wt.HWND]
user32.OpenClipboard.restype = wt.BOOL
user32.CloseClipboard.restype = wt.BOOL
user32.EmptyClipboard.restype = wt.BOOL
user32.EnumClipboardFormats.argtypes = [wt.UINT]
user32.EnumClipboardFormats.restype = wt.UINT
user32.GetClipboardData.argtypes = [wt.UINT]
user32.GetClipboardData.restype = wt.HANDLE
user32.SetClipboardData.argtypes = [wt.UINT, wt.HANDLE]
user32.SetClipboardData.restype = wt.HANDLE
user32.GetClipboardSequenceNumber.restype = wt.DWORD
user32.IsClipboardFormatAvailable.argtypes = [wt.UINT]
user32.IsClipboardFormatAvailable.restype = wt.BOOL

kernel32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wt.HGLOBAL
kernel32.GlobalLock.argtypes = [wt.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wt.HGLOBAL]
kernel32.GlobalUnlock.restype = wt.BOOL
kernel32.GlobalSize.argtypes = [wt.HGLOBAL]
kernel32.GlobalSize.restype = ctypes.c_size_t
kernel32.GetCurrentThreadId.restype = wt.DWORD

user32.GetForegroundWindow.restype = wt.HWND
user32.WindowFromPoint.argtypes = [wt.POINT]
user32.WindowFromPoint.restype = wt.HWND
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, ctypes.c_void_p, wt.HINSTANCE, wt.DWORD]
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.UnhookWindowsHookEx.argtypes = [wt.HHOOK]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.keybd_event.argtypes = [wt.BYTE, wt.BYTE, wt.DWORD, ctypes.c_size_t]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
user32.GetCursorPos.restype = wt.BOOL
user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_void_p]
user32.SetWindowLongPtrW.restype = ctypes.c_void_p
user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.CallWindowProcW.restype = ctypes.c_ssize_t

gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.CreateDIBSection.restype = wt.HBITMAP
gdi32.CreateSolidBrush.argtypes = [wt.DWORD]
gdi32.CreateSolidBrush.restype = wt.HBRUSH
gdi32.CreateFontW.restype = wt.HFONT
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.SelectObject.restype = wt.HGDIOBJ
gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wt.HDC]
gdi32.TextOutW.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, wt.LPCWSTR, ctypes.c_int]
gdi32.SetBkMode.argtypes = [wt.HDC, ctypes.c_int]
gdi32.SetTextColor.argtypes = [wt.HDC, wt.DWORD]
gdi32.GetStockObject.argtypes = [ctypes.c_int]
gdi32.GetStockObject.restype = wt.HGDIOBJ
gdi32.CreateBitmap.restype = wt.HBITMAP
gdi32.RoundRect.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
user32.FillRect.argtypes = [wt.HDC, ctypes.POINTER(wt.RECT), wt.HBRUSH]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.SetWindowPos.argtypes = [
    wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT
]
user32.SetWindowPos.restype = wt.BOOL
user32.GetParent.argtypes = [wt.HWND]
user32.GetParent.restype = wt.HWND
kernel32.GetModuleHandleW.restype = wt.HMODULE
user32.GetDC.argtypes = [wt.HWND]
user32.GetDC.restype = wt.HDC
user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
user32.CreateIconIndirect.argtypes = [ctypes.c_void_p]
user32.CreateIconIndirect.restype = wt.HICON
user32.DestroyIcon.argtypes = [wt.HICON]

CF_UNICODETEXT = 13
CF_BITMAP = 2
GMEM_MOVEABLE = 0x0002
WM_QUIT = 0x0012
WM_KEYDOWN = 0x0100
WM_SYSKEYDOWN = 0x0104
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_MOUSEMOVE = 0x0200
WH_KEYBOARD_LL = 13
WH_MOUSE_LL = 14
VK_ESCAPE = 0x1B
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_LWIN = 0x5B
VK_C = 0x43
VK_V = 0x56
VK_S = 0x53
VK_T = 0x54


# --------------------------------------------------------------------------- #
# 配置
# --------------------------------------------------------------------------- #
def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
            loaded = json.load(fh)
        if isinstance(loaded, dict):
            cfg.update(loaded)
    except FileNotFoundError:
        save_config(DEFAULT_CONFIG)
    except Exception:
        traceback.print_exc()
    return cfg


def save_config(cfg):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, ensure_ascii=False, indent=2)
    except OSError:
        traceback.print_exc()


# --------------------------------------------------------------------------- #
# 剪贴板：按原始格式快照 / 还原，尽量不破坏用户原有内容
# --------------------------------------------------------------------------- #
class ClipSnap(object):
    __slots__ = ("seq", "items")

    def __init__(self, seq, items):
        self.seq = seq
        self.items = items


def _open_clipboard(retries=15, delay=0.02):
    for _ in range(retries):
        if user32.OpenClipboard(None):
            return True
        time.sleep(delay)
    return False


def snapshot_clipboard(max_bytes=24 * 1024 * 1024):
    if not _open_clipboard():
        return None
    try:
        seq = int(user32.GetClipboardSequenceNumber())
        items = []
        total = 0
        fmt = 0
        while True:
            fmt = int(user32.EnumClipboardFormats(fmt))
            if not fmt:
                break
            if fmt == CF_BITMAP:
                continue
            handle = user32.GetClipboardData(fmt)
            if not handle:
                continue
            size = int(kernel32.GlobalSize(handle))
            if size <= 0:
                continue
            total += size
            if total > max_bytes:
                return None
            ptr = kernel32.GlobalLock(handle)
            if not ptr:
                continue
            try:
                items.append((fmt, ctypes.string_at(ptr, size)))
            finally:
                kernel32.GlobalUnlock(handle)
        return ClipSnap(seq, items)
    finally:
        user32.CloseClipboard()


def restore_clipboard(snap):
    if snap is None:
        return False
    if not _open_clipboard():
        return False
    try:
        user32.EmptyClipboard()
        for fmt, data in snap.items:
            handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
            if not handle:
                continue
            ptr = kernel32.GlobalLock(handle)
            if not ptr:
                continue
            ctypes.memmove(ptr, data, len(data))
            kernel32.GlobalUnlock(handle)
            user32.SetClipboardData(fmt, handle)
        return True
    finally:
        user32.CloseClipboard()


def read_clipboard_text():
    if not _open_clipboard():
        return None
    try:
        if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            return None
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return None
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def set_clipboard_text(text):
    if not _open_clipboard():
        return False
    try:
        user32.EmptyClipboard()
        data = text.encode("utf-16-le") + b"\x00\x00"
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not handle:
            return False
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return False
        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(handle)
        user32.SetClipboardData(CF_UNICODETEXT, handle)
        return True
    finally:
        user32.CloseClipboard()


def send_key_combo(modifier, vk):
    user32.keybd_event(modifier, 0, 0, 0)
    user32.keybd_event(vk, 0, 0, 0)
    user32.keybd_event(vk, 0, 2, 0)
    user32.keybd_event(modifier, 0, 2, 0)


def is_own_window_at(x, y):
    hwnd = user32.WindowFromPoint(wt.POINT(int(x), int(y)))
    if not hwnd:
        return False
    pid = wt.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value) == os.getpid()


def window_class(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def cursor_pos():
    pt = wt.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return int(pt.x), int(pt.y)


# --------------------------------------------------------------------------- #
# 全局鼠标 / 键盘钩子
# --------------------------------------------------------------------------- #
class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", wt.POINT),
        ("mouseData", wt.DWORD),
        ("flags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wt.DWORD),
        ("scanCode", wt.DWORD),
        ("flags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, wt.LPARAM)


class DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", wt.WCHAR * 32),
        ("dmSpecVersion", wt.WORD),
        ("dmDriverVersion", wt.WORD),
        ("dmSize", wt.WORD),
        ("dmDriverExtra", wt.WORD),
        ("dmFields", wt.DWORD),
        ("dmPosition", wt.POINT),
        ("dmDisplayOrientation", wt.DWORD),
        ("dmDisplayFixedOutput", wt.DWORD),
        ("dmColor", ctypes.c_short),
        ("dmDuplex", ctypes.c_short),
        ("dmYResolution", ctypes.c_short),
        ("dmTTOption", ctypes.c_short),
        ("dmCollate", ctypes.c_short),
        ("dmFormName", wt.WCHAR * 32),
        ("dmLogPixels", wt.WORD),
        ("dmBitsPerPel", wt.DWORD),
        ("dmPelsWidth", wt.DWORD),
        ("dmPelsHeight", wt.DWORD),
        ("dmDisplayFlags", wt.DWORD),
        ("dmDisplayFrequency", wt.DWORD),
    ]


def hook_coord_scale():
    # 底层鼠标钩子给的是物理像素坐标，而本进程 DPI 不感知：Tk 几何、
    # GetCursorPos、WindowFromPoint 等用的都是被系统虚拟化的逻辑坐标。
    # 显示器开了缩放时（物理/逻辑 = 缩放倍率，如 150% → 1.5），不换算
    # 钩子坐标就会整体错位：点弹窗被判成点在外面、划词落点也偏。
    # GetSystemMetrics 给逻辑尺寸，EnumDisplaySettings 给真实物理尺寸。
    try:
        logical_w = int(user32.GetSystemMetrics(0))
        logical_h = int(user32.GetSystemMetrics(1))
        dm = DEVMODEW()
        dm.dmSize = ctypes.sizeof(DEVMODEW)
        user32.EnumDisplaySettingsW.argtypes = [
            wt.LPCWSTR, wt.DWORD, ctypes.POINTER(DEVMODEW),
        ]
        user32.EnumDisplaySettingsW.restype = wt.BOOL
        if logical_w > 0 and logical_h > 0 and user32.EnumDisplaySettingsW(
            None, 0xFFFFFFFF, ctypes.byref(dm)
        ):
            fx = int(dm.dmPelsWidth) / float(logical_w)
            fy = int(dm.dmPelsHeight) / float(logical_h)
            if 0.5 < fx < 5.0 and 0.5 < fy < 5.0:
                return fx, fy
    except Exception:
        pass
    return 1.0, 1.0


class InputWatcher(threading.Thread):
    def __init__(self, events, state):
        super().__init__(daemon=True, name="input-watcher")
        self.events = events
        self.state = state
        self.thread_id = 0
        self._mouse_proc = None
        self._key_proc = None
        self._fx = 1.0
        self._fy = 1.0

    def run(self):
        self._fx, self._fy = hook_coord_scale()
        self.thread_id = int(kernel32.GetCurrentThreadId())
        self._mouse_proc = HOOKPROC(self._on_mouse)
        self._key_proc = HOOKPROC(self._on_key)
        h_mouse = user32.SetWindowsHookExW(
            WH_MOUSE_LL, ctypes.cast(self._mouse_proc, ctypes.c_void_p), None, 0
        )
        h_key = user32.SetWindowsHookExW(
            WH_KEYBOARD_LL, ctypes.cast(self._key_proc, ctypes.c_void_p), None, 0
        )
        if not h_mouse or not h_key:
            self.events.put(("hook_error", ctypes.get_last_error()))
            return
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        user32.UnhookWindowsHookEx(h_mouse)
        user32.UnhookWindowsHookEx(h_key)

    def stop(self):
        if self.thread_id:
            user32.PostThreadMessageW(self.thread_id, WM_QUIT, 0, 0)

    def _on_mouse(self, ncode, wparam, lparam):
        try:
            if ncode >= 0:
                info = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                # 钩子坐标是物理像素，换算回程序通用的逻辑坐标再分发
                x = int(round(int(info.pt.x) / self._fx))
                y = int(round(int(info.pt.y) / self._fy))
                msg = int(wparam)
                if msg == WM_LBUTTONDOWN:
                    self._on_down(x, y)
                elif msg == WM_MOUSEMOVE:
                    self._on_move(x, y)
                elif msg == WM_LBUTTONUP:
                    self._on_up(x, y)
        except Exception:
            traceback.print_exc()
        return user32.CallNextHookEx(None, ncode, wparam, lparam)

    def _on_down(self, x, y):
        st = self.state
        now = time.time()
        st["down"] = (x, y, now)
        st["max_dist"] = 0.0
        st["dragged"] = False
        # “是否点在自己窗口上”必须在按下这一瞬间判定：事件进队列后主线程
        # 最迟 30ms 才处理，那时弹窗可能已被拖走，按旧坐标再查就会误判。
        self.events.put(("down", x, y, is_own_window_at(x, y)))
        last_up = st.get("last_up")
        if last_up and now - last_up[2] < 0.45 and abs(x - last_up[0]) <= 6 and abs(y - last_up[1]) <= 6:
            st["click_count"] = st.get("click_count", 1) + 1
        else:
            st["click_count"] = 1

    def _on_move(self, x, y):
        st = self.state
        down = st.get("down")
        if not down:
            return
        dx, dy = x - down[0], y - down[1]
        dist = (dx * dx + dy * dy) ** 0.5
        if dist > st["max_dist"]:
            st["max_dist"] = dist
        if dist >= 8:
            st["dragged"] = True
        # 弹窗拖动中：每次鼠标移动都直接挪窗（钩子是实时事件，比主线程
        # 30ms 轮询跟手得多）；SWP_NOACTIVATE 避免拖动时抢焦点
        drag = st.get("popup_drag")
        if drag:
            hwnd, off_x, off_y = drag
            user32.SetWindowPos(
                hwnd, 0, x - off_x, y - off_y, 0, 0,
                0x0001 | 0x0004 | 0x0010,
            )

    def _on_up(self, x, y):
        st = self.state
        down = st.get("down")
        st["down"] = None
        st.pop("popup_drag", None)
        st["last_up"] = (x, y, time.time())
        if not down:
            return
        hwnd = int(user32.GetForegroundWindow())
        drag_px = st.get("max_dist", 0)
        threshold = float(st.get("cfg", {}).get("drag_threshold_px", 10))
        own = is_own_window_at(x, y)
        if st.get("dragged") and drag_px >= threshold:
            log("drag up", x, y, "dist", round(drag_px, 1), "hwnd", hwnd)
            self.events.put(("select", x, y, hwnd, own))
        elif st.get("click_count", 1) == 2 and st.get("cfg", {}).get("auto_double_click", True):
            self.events.put(("dblclick", x, y, hwnd, own))

    def _on_key(self, ncode, wparam, lparam):
        try:
            if ncode >= 0 and int(wparam) in (WM_KEYDOWN, WM_SYSKEYDOWN):
                info = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                vk = int(info.vkCode)
                ctrl = bool(user32.GetAsyncKeyState(VK_CONTROL) & 0x8000)
                alt = bool(user32.GetAsyncKeyState(VK_MENU) & 0x8000)
                if vk == VK_ESCAPE:
                    self.events.put(("escape",))
                elif ctrl and alt and vk == VK_T:
                    self.events.put(("hotkey", "clipboard"))
                elif ctrl and alt and vk == VK_S:
                    self.events.put(("hotkey", "selection"))
        except Exception:
            traceback.print_exc()
        return user32.CallNextHookEx(None, ncode, wparam, lparam)


# --------------------------------------------------------------------------- #
# 翻译
# --------------------------------------------------------------------------- #
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

LANG_NAME = {
    "zh-CN": "中文",
    "zh-TW": "繁體",
    "en": "English",
    "ja": "日本語",
    "ko": "한국어",
    "ru": "Русский",
    "fr": "Français",
    "de": "Deutsch",
    "es": "Español",
    "und": "未知",
}

GOOGLE_TL = {
    "zh-CN": "zh-CN",
    "zh-TW": "zh-TW",
    "en": "en",
    "ja": "ja",
    "ko": "ko",
    "ru": "ru",
    "fr": "fr",
    "de": "de",
    "es": "es",
}


def detect_lang(text):
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    kana = sum(1 for ch in text if "\u3040" <= ch <= "\u30ff")
    hangul = sum(1 for ch in text if "\uac00" <= ch <= "\ud7af")
    cyr = sum(1 for ch in text if "\u0400" <= ch <= "\u04ff")
    letters = sum(1 for ch in text if ch.isalpha())
    if letters == 0:
        return "und"
    if kana and kana / letters > 0.15:
        return "ja"
    if hangul and hangul / letters > 0.15:
        return "ko"
    if cjk and cjk / letters > 0.15:
        return "zh-CN"
    if cyr and cyr / letters > 0.3:
        return "ru"
    return "en"


def clean_text(text):
    if not text:
        return ""
    text = text.replace("\u200b", "").replace("\ufeff", "").replace("\x00", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t\u3000]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_chunks(text, limit):
    if len(text) <= limit:
        return [text]
    chunks, buf = [], ""
    for part in re.split(r"(?<=[。！？；.!?;])\s*|\n+", text):
        if not part:
            continue
        if len(buf) + len(part) <= limit:
            buf += part
        else:
            if buf:
                chunks.append(buf)
            while len(part) > limit:
                chunks.append(part[:limit])
                part = part[limit:]
            buf = part
    if buf:
        chunks.append(buf)
    return chunks or [text[:limit]]


def target_for(src, cfg):
    want = str(cfg.get("target_lang", "auto"))
    if want and want != "auto":
        return want
    return "en" if src.startswith("zh") else "zh-CN"


class Translator(object):
    def __init__(self, cfg):
        self.cfg = cfg
        self._proxy_opener = None
        self._direct_opener = urllib.request.build_opener()
        self._proxy_checked = None
        self._proxy_alive = None

    def _proxy_url(self):
        mode = str(self.cfg.get("proxy", "auto")).strip()
        if mode.lower() in ("", "none", "off", "direct"):
            return None
        if mode.lower() != "auto":
            return mode
        url = str(self.cfg.get("proxy_url") or "http://127.0.0.1:7897")
        now = time.time()
        if self._proxy_alive is None or now - (self._proxy_checked or 0) > 60:
            self._proxy_alive = self._port_open(url)
            self._proxy_checked = now
        return url if self._proxy_alive else None

    @staticmethod
    def _port_open(url):
        try:
            parsed = urllib.parse.urlparse(url)
            host = parsed.hostname or "127.0.0.1"
            port = parsed.port or 7897
            with socket.create_connection((host, port), timeout=0.4):
                return True
        except OSError:
            return False

    def _openers(self):
        proxy = self._proxy_url()
        order = []
        if proxy:
            if self._proxy_opener is None:
                handler = urllib.request.ProxyHandler({"http": proxy, "https": proxy})
                self._proxy_opener = urllib.request.build_opener(handler)
            order.append(self._proxy_opener)
        order.append(self._direct_opener)
        return order

    def _fetch(self, url, timeout=8):
        last = None
        for opener in self._openers():
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            try:
                with opener.open(req, timeout=timeout) as resp:
                    return resp.read()
            except Exception as exc:  # noqa: BLE001 - 逐个降级
                last = exc
        raise last if last else RuntimeError("no transport")

    def _cloud_key(self):
        cached = getattr(self, "_cloud_key_cache", None)
        if cached is None:
            try:
                path = os.path.join(
                    os.path.dirname(os.path.abspath(__file__)), "cloud_key.txt"
                )
                with open(path, "r", encoding="utf-8") as fh:
                    cached = fh.read().strip()
            except OSError:
                cached = ""
            self._cloud_key_cache = cached
        return cached

    def translate(self, text, src, tgt):
        engine = str(self.cfg.get("engine", "auto")).lower()
        chain = []
        if engine in ("auto", "cloud") and self._cloud_key():
            chain.append((self._cloud, "Cloud"))
        if engine in ("auto", "google"):
            chain.append((self._google, "Google"))
        if engine in ("auto", "mymemory"):
            chain.append((self._mymemory, "MyMemory"))
        if not chain:
            chain = [(self._google, "Google"), (self._mymemory, "MyMemory")]
        errors = []
        for func, name in chain:
            try:
                result = func(text, src, tgt)
                if result and result.strip():
                    return result.strip(), name
            except Exception as exc:  # noqa: BLE001
                errors.append(str(exc))
        raise RuntimeError("网络不可用：" + "；".join(errors[:2]))

    def _google(self, text, src, tgt):
        out = []
        sl = "auto" if src in ("und", "") else GOOGLE_TL.get(src, "auto")
        tl = GOOGLE_TL.get(tgt, "zh-CN")
        for chunk in split_chunks(text, 1600):
            query = urllib.parse.urlencode(
                {"client": "gtx", "sl": sl, "tl": tl, "dt": "t", "q": chunk}
            )
            raw = self._fetch("https://translate.googleapis.com/translate_a/single?" + query, 9)
            data = json.loads(raw.decode("utf-8", "ignore"))
            out.append("".join(part[0] for part in data[0] if part and part[0]))
        return "\n".join(out) if "\n" in text else "".join(out)

    def _mymemory(self, text, src, tgt):
        out = []
        src_code = "en" if src in ("und", "") else src
        for chunk in split_chunks(text, 450):
            query = urllib.parse.urlencode(
                {"q": chunk, "langpair": "%s|%s" % (src_code, tgt)}
            )
            raw = self._fetch("https://api.mymemory.translated.net/get?" + query, 10)
            data = json.loads(raw.decode("utf-8", "ignore"))
            seg = (data.get("responseData") or {}).get("translatedText") or ""
            if not seg:
                raise RuntimeError(data.get("responseDetails") or "empty")
            out.append(seg)
        return "\n".join(out) if "\n" in text else "".join(out)

    def _cloud(self, text, src, tgt):
        key = self._cloud_key()
        if not key:
            raise RuntimeError("no cloud key")
        out = []
        tl = GOOGLE_TL.get(tgt, "zh-CN")
        for chunk in split_chunks(text, 1600):
            params = {"key": key, "q": chunk, "target": tl, "format": "text"}
            if src not in ("und", ""):
                params["source"] = GOOGLE_TL.get(src, src)
            query = urllib.parse.urlencode(params)
            raw = self._fetch(
                "https://translation.googleapis.com/language/translate/v2?" + query, 9
            )
            data = json.loads(raw.decode("utf-8", "ignore"))
            seg = data["data"]["translations"][0]["translatedText"]
            out.append(seg)
        return "\n".join(out) if "\n" in text else "".join(out)


# --------------------------------------------------------------------------- #
# 弹窗（tkinter，无边框圆角卡片）
# --------------------------------------------------------------------------- #
class Popup(object):
    PAD = 10
    RADIUS = 12
    MAGIC = "#ff00fe"

    def __init__(self, root, cfg, on_copy=None, on_replace=None):
        self.root = root
        self.cfg = cfg
        self.on_copy = on_copy
        self.on_replace = on_replace
        self.win = None
        self.source_text = ""
        self.result_text = ""
        self.origin_hwnd = 0
        self._pos = (0, 0)
        self._hide_job = None
        self._copy_job = None

    # -- 构建 ---------------------------------------------------------------
    def _ensure(self):
        if self.win is not None:
            return
        win = tk.Toplevel(self.root)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        self._transparent = bool(self.cfg.get("transparent_corners", False))
        if self._transparent:
            win.configure(bg=self.MAGIC)
            try:
                win.attributes("-transparentcolor", self.MAGIC)
            except tk.TclError:
                self._transparent = False
        if not self._transparent:
            win.configure(bg="#dfe3ea")
        win.bind("<Escape>", lambda _e: self.hide())
        win.bind("<MouseWheel>", self._on_wheel)

        self.canvas = tk.Canvas(
            win,
            bg=self.MAGIC if self._transparent else "#dfe3ea",
            bd=0,
            highlightthickness=0,
            takefocus=0,
        )
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", self._drag_start)
        self.canvas.bind("<B1-Motion>", self._drag_move)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<Configure>", self._on_configure)

        body = tk.Frame(self.canvas, bg="#ffffff")
        self._body_item = self.canvas.create_window(
            self.PAD, self.PAD, anchor="nw", window=body
        )
        body.bind("<Button-1>", self._drag_start)
        body.bind("<B1-Motion>", self._drag_move)

        head = tk.Frame(body, bg="#ffffff")
        head.pack(fill="x", padx=14, pady=(10, 0))
        head.bind("<Button-1>", self._drag_start)
        head.bind("<B1-Motion>", self._drag_move)
        self.meta = tk.Label(
            head, text="", bg="#ffffff", fg="#8b93a1", font=("Microsoft YaHei UI", 9)
        )
        self.meta.pack(side="left")
        close = tk.Label(
            head, text="✕", bg="#ffffff", fg="#a6adb9",
            font=("Microsoft YaHei UI", 11), cursor="hand2",
        )
        close.pack(side="right")
        self._close_lbl = close
        close.bind("<Button-1>", lambda _e: self.hide())
        close.bind("<Enter>", lambda _e: close.config(fg="#5c6472"))
        close.bind("<Leave>", lambda _e: close.config(fg="#a6adb9"))

        self.orig = tk.Label(
            body, text="", bg="#ffffff", fg="#9aa1ad",
            font=("Microsoft YaHei UI", 9), justify="left", anchor="w",
            wraplength=int(self.cfg.get("popup_width", 440)) - 28,
        )
        self.orig.pack(fill="x", padx=14, pady=(4, 0))
        self.orig.bind("<Button-1>", self._drag_start)
        self.orig.bind("<B1-Motion>", self._drag_move)

        self.rule = tk.Frame(body, bg="#eef0f4", height=1)
        self.rule.pack(fill="x", padx=14, pady=(8, 0))

        wrap = tk.Frame(body, bg="#ffffff")
        wrap.pack(fill="both", expand=True, padx=14, pady=(8, 0))
        self.text = tk.Text(
            wrap, bg="#ffffff", fg="#1d2129", bd=0, highlightthickness=0,
            font=("Microsoft YaHei UI", 11), wrap="word", cursor="arrow",
            padx=0, pady=0, spacing1=2, spacing3=2,
            selectbackground="#cfe3ff", selectforeground="#1d2129",
            height=2, width=10,
        )
        self.text.pack(fill="both", expand=True)
        self.text.bind("<Key>", self._text_key)
        self.text.bind("<Button-1>", self._text_click)
        self.text.bind("<B1-Motion>", self._text_click)
        self.text.bind("<MouseWheel>", self._on_wheel)

        foot = tk.Frame(body, bg="#ffffff")
        foot.pack(fill="x", padx=14, pady=(10, 12))
        self.hint = tk.Label(
            foot, text="", bg="#ffffff", fg="#8b93a1",
            font=("Microsoft YaHei UI", 9), anchor="w",
        )
        self.hint.pack(side="left", fill="x", expand=True)
        self.btn_replace = tk.Label(
            foot, text="替换原文", bg="#2b7cff", fg="#ffffff",
            font=("Microsoft YaHei UI", 9), padx=12, pady=4, cursor="hand2",
        )
        self.btn_replace.pack(side="right", padx=(6, 0))
        self.btn_replace.bind("<Button-1>", lambda _e: self._replace())
        self.btn_replace.bind("<Enter>", lambda _e: self.btn_replace.config(bg="#1f6ae6"))
        self.btn_replace.bind("<Leave>", lambda _e: self.btn_replace.config(bg="#2b7cff"))
        self.btn_copy = tk.Label(
            foot, text="复制译文", bg="#f2f4f8", fg="#3a4150",
            font=("Microsoft YaHei UI", 9), padx=10, pady=4, cursor="hand2",
        )
        self.btn_copy.pack(side="right")
        self.btn_copy.bind("<Button-1>", lambda _e: self._copy())
        self.btn_copy.bind("<Enter>", lambda _e: self.btn_copy.config(bg="#e6eaf2"))
        self.btn_copy.bind("<Leave>", lambda _e: self.btn_copy.config(bg="#f2f4f8"))
        foot.bind("<Button-1>", self._drag_start)
        foot.bind("<B1-Motion>", self._drag_move)
        self.hint.bind("<Button-1>", self._drag_start)
        self.hint.bind("<B1-Motion>", self._drag_move)

        self._fonts = {
            "meta": tkfont.Font(font=self.meta.cget("font")),
            "orig": tkfont.Font(font=self.orig.cget("font")),
            "body": tkfont.Font(font=self.text.cget("font")),
        }
        self._head = head
        self._foot = foot
        self._body = body
        self.win = win

    # -- 拖动 / 滚动 --------------------------------------------------------
    # 拖动已统一由输入钩子驱动（App 在 state["popup_drag"] 里登记，钩子逐次
    # 移动事件 SetWindowPos）。这里旧的 Tk 绑定拖动必须停用：两套拖动同时
    # 挪窗会重复计算位移，窗口会冲过头、松手还乱跑。各控件上的
    # <Button-1>/<B1-Motion> 绑定保留但只落到这两个空实现上。
    def _drag_start(self, event):
        self._drag_from = None

    def _drag_move(self, event):
        return None

    def _text_click(self, _event):
        return None

    def _text_key(self, event):
        if event.state & 0x4 and event.keysym.lower() in ("c", "a"):
            return None
        if event.keysym in ("Up", "Down", "Prior", "Next", "Home", "End"):
            return None
        return "break"

    def _on_wheel(self, event):
        try:
            self.text.yview_scroll(int(-1 * (event.delta / 120)), "units")
        except tk.TclError:
            pass
        return "break"

    # -- 展示 ---------------------------------------------------------------
    def _measure(self, text, font, width):
        lines = 0
        for para in (text or " ").split("\n"):
            if not para:
                lines += 1
                continue
            cur = ""
            count = 1
            for ch in para:
                if font.measure(cur + ch) > width:
                    count += 1
                    cur = ch
                else:
                    cur += ch
            lines += count
        return lines

    def _set_text(self, text):
        self.text.config(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)
        self.text.config(state="normal")
        self.text.tag_add("all", "1.0", "end")
        self.text.tag_config("all", justify="left")

    def _layout(self, x, y):
        self._ensure()
        width = int(self.cfg.get("popup_width", 440))
        inner = width - 2 * self.PAD - 28
        self.orig.config(wraplength=inner)

        orig_visible = bool(self.cfg.get("show_original", True)) and bool(self.source_text)
        orig_lines = self._measure(self.source_text[:150], self._fonts["orig"], inner) if orig_visible else 0

        line_h = max(18, int(self._fonts["body"].metrics("linespace")) + 4)
        body_lines = self._measure(self.text.get("1.0", "end-1c"), self._fonts["body"], inner - 4)
        visible_lines = max(1, min(body_lines, max(1, 300 // line_h)))
        self.text.config(height=visible_lines, width=1)

        self.win.geometry("%dx%d" % (width, 400))
        self.canvas.config(width=width, height=400)
        self.canvas.itemconfig(self._body_item, width=width - 2 * self.PAD)
        self._body.update_idletasks()
        body_h = max(60, self._body.winfo_reqheight())
        total_h = body_h + 2 * self.PAD

        self.win.geometry("%dx%d" % (width, total_h))
        self.canvas.config(width=width, height=total_h)
        self._draw_card(width, total_h)

        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        px = min(max(4, x), max(4, sw - width - 4))
        py = y
        if py + total_h > sh - 8:
            py = max(4, y - total_h - 40)
        self.win.geometry("+%d+%d" % (px, py))

    def _draw_card(self, width, height):
        c = self.canvas
        c.delete("card")
        r = self.RADIUS
        self._round_rect(1, 2, width - 1, height - 1, r, fill="#d8dde6", tags="card")
        self._round_rect(2, 2, width - 2, height - 3, r - 1, fill="#ffffff", tags="card")
        c.tag_lower("card")

    def _on_configure(self, event):
        if event.width > 4 and event.height > 4:
            self._draw_card(event.width, event.height)

    def _round_rect(self, x1, y1, x2, y2, r, **kw):
        pts = [
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
        ]
        return self.canvas.create_polygon(pts, smooth=True, **kw)

    def _reveal(self):
        self.win.deiconify()
        self.win.lift()
        self.win.attributes("-topmost", True)
        try:
            hwnd = int(self.win.winfo_id())
            parent = int(user32.GetParent(hwnd) or 0)
            if parent:
                hwnd = parent
            self._frame_hwnd = hwnd
            user32.SetWindowPos(
                hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010
            )
        except Exception:
            pass
        if self._hide_job:
            self.root.after_cancel(self._hide_job)
            self._hide_job = None
        self.win.update_idletasks()
        self.win.update()
        timeout = int(self.cfg.get("popup_timeout_ms", 0) or 0)
        if timeout > 0:
            self._hide_job = self.root.after(timeout, self.hide)

    def show_loading(self, source, src, tgt, pos, hwnd):
        self._ensure()
        self.source_text = source
        self.result_text = ""
        self.origin_hwnd = hwnd
        self.meta.config(text="%s → %s" % (LANG_NAME.get(src, src), LANG_NAME.get(tgt, tgt)))
        self.orig.config(text=source[:150].replace("\n", " "))
        if bool(self.cfg.get("show_original", True)):
            self.orig.pack(fill="x", padx=14, pady=(4, 0), before=self.rule)
        else:
            self.orig.pack_forget()
        self._set_text("翻译中…")
        self.text.config(fg="#8b93a1")
        self.hint.config(text="")
        self._layout(pos[0] + 12, pos[1] + 18)
        self._reveal()

    def show_result(self, source, translation, src, tgt, engine, pos, hwnd):
        self._ensure()
        self.source_text = source
        self.result_text = translation
        self.origin_hwnd = hwnd
        self.meta.config(
            text="%s → %s · %s" % (LANG_NAME.get(src, src), LANG_NAME.get(tgt, tgt), engine)
        )
        self.orig.config(text=source[:150].replace("\n", " "))
        if bool(self.cfg.get("show_original", True)):
            self.orig.pack(fill="x", padx=14, pady=(4, 0), before=self.rule)
        else:
            self.orig.pack_forget()
        self.text.config(fg="#1d2129")
        self._set_text(translation)
        self.hint.config(text="")
        self._layout(pos[0] + 12, pos[1] + 18)
        self._reveal()

    def show_error(self, source, message, pos):
        self._ensure()
        self.source_text = source
        self.result_text = ""
        self.meta.config(text="翻译失败")
        self.orig.config(text=source[:150].replace("\n", " "))
        self.orig.pack(fill="x", padx=14, pady=(4, 0), before=self.rule)
        self.text.config(fg="#c0392b")
        self._set_text(message)
        self.hint.config(text="")
        self._layout(pos[0] + 12, pos[1] + 18)
        self._reveal()

    def hide(self):
        if self.win is not None:
            self.win.withdraw()
        if self._hide_job:
            try:
                self.root.after_cancel(self._hide_job)
            except Exception:
                pass
            self._hide_job = None

    def is_visible(self):
        return bool(self.win is not None and self.win.winfo_ismapped())

    def frame_hwnd(self):
        hwnd = getattr(self, "_frame_hwnd", 0)
        if hwnd:
            return int(hwnd)
        if self.win is None:
            return 0
        try:
            hwnd = int(self.win.winfo_id())
            parent = int(user32.GetParent(hwnd) or 0)
            if parent:
                hwnd = parent
            self._frame_hwnd = hwnd
            return int(hwnd)
        except Exception:
            return 0

    def frame_rect(self):
        hwnd = self.frame_hwnd()
        if not hwnd:
            return None
        user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
        user32.GetWindowRect.restype = wt.BOOL
        rect = wt.RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
        return None

    def point_on_controls(self, x, y):
        # 点是否落在译文区/按钮/关闭键上：这些区域归控件自己处理，
        # 不作为窗口拖动的抓取点
        if self.win is None:
            return False
        for w in (
            getattr(self, "text", None),
            getattr(self, "btn_copy", None),
            getattr(self, "btn_replace", None),
            getattr(self, "_close_lbl", None),
        ):
            if w is None:
                continue
            try:
                wx, wy = w.winfo_rootx(), w.winfo_rooty()
                if wx <= x < wx + w.winfo_width() and wy <= y < wy + w.winfo_height():
                    return True
            except tk.TclError:
                pass
        return False

    # -- 动作 ---------------------------------------------------------------
    def _copy(self):
        if not self.result_text:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(self.result_text)
        self.btn_copy.config(text="已复制")
        if self._copy_job:
            self.root.after_cancel(self._copy_job)
        self._copy_job = self.root.after(1200, lambda: self.btn_copy.config(text="复制译文"))

    def _replace(self):
        if not self.result_text or not self.origin_hwnd:
            return
        if int(user32.GetForegroundWindow()) != int(self.origin_hwnd):
            self.hint.config(text="原窗口已切换，请手动复制")
            return
        snap = snapshot_clipboard()
        if not set_clipboard_text(self.result_text):
            self.hint.config(text="无法写入剪贴板")
            return
        time.sleep(0.03)
        send_key_combo(VK_CONTROL, VK_V)
        if snap is not None:
            self.root.after(300, lambda: restore_clipboard(snap))
        self.hide()


# --------------------------------------------------------------------------- #
# 托盘图标（独立线程 + Shell_NotifyIcon，无第三方库）
# --------------------------------------------------------------------------- #
class NOTIFYICONDATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("hWnd", wt.HWND),
        ("uID", wt.UINT),
        ("uFlags", wt.UINT),
        ("uCallbackMessage", wt.UINT),
        ("hIcon", wt.HICON),
        ("szTip", wt.WCHAR * 128),
        ("dwState", wt.DWORD),
        ("dwStateMask", wt.DWORD),
        ("szInfo", wt.WCHAR * 256),
        ("uVersion", wt.UINT),
        ("szInfoTitle", wt.WCHAR * 64),
        ("dwInfoFlags", wt.DWORD),
        ("guidItem", ctypes.c_byte * 16),
        ("hBalloonIcon", wt.HICON),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", wt.WORD),
        ("biBitCount", wt.WORD),
        ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", wt.DWORD),
        ("biClrImportant", wt.DWORD),
    ]


class ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wt.BOOL),
        ("xHotspot", wt.DWORD),
        ("yHotspot", wt.DWORD),
        ("hbmMask", wt.HBITMAP),
        ("hbmColor", wt.HBITMAP),
    ]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wt.UINT),
        ("lpfnWndProc", ctypes.c_void_p),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wt.HINSTANCE),
        ("hIcon", wt.HICON),
        ("hCursor", wt.HANDLE),
        ("hbrBackground", wt.HBRUSH),
        ("lpszMenuName", wt.LPCWSTR),
        ("lpszClassName", wt.LPCWSTR),
    ]


NIM_ADD = 0
NIM_MODIFY = 1
NIM_DELETE = 2
NIF_MESSAGE = 0x01
NIF_ICON = 0x02
NIF_TIP = 0x04
NIF_INFO = 0x10
WM_APP = 0x8000
WM_TRAY = WM_APP + 20
WM_RBUTTONUP = 0x0205
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203

WNDPROCTYPE = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM
)
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.CreateWindowExW.argtypes = [
    wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID,
]
user32.CreateWindowExW.restype = wt.HWND
user32.DestroyWindow.argtypes = [wt.HWND]


def make_app_icon(enabled=True):
    size = 32
    hdc_screen = user32.GetDC(None)
    hdc = gdi32.CreateCompatibleDC(hdc_screen)
    bmi = BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.biWidth = size
    bmi.biHeight = -size
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    bmi.biCompression = 0
    bits = ctypes.c_void_p()
    gdi32.CreateDIBSection.argtypes = [
        wt.HDC, ctypes.POINTER(BITMAPINFOHEADER), wt.UINT,
        ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD,
    ]
    hbmp = gdi32.CreateDIBSection(
        hdc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0
    )
    old = gdi32.SelectObject(hdc, hbmp)

    magic = gdi32.CreateSolidBrush(0x00FF00FF)
    rect = wt.RECT(0, 0, size, size)
    user32.FillRect(hdc, ctypes.byref(rect), magic)
    gdi32.DeleteObject(magic)

    # COLORREF 为 0x00BBGGRR：启用=天蓝 rgb(43,124,255)，暂停=灰 rgb(140,140,140)
    fill = gdi32.CreateSolidBrush(0x00FF7C2B if enabled else 0x008C8C8C)
    gdi32.SelectObject(hdc, fill)  # 必须先选中画刷，RoundRect 才会填充该颜色
    gdi32.SelectObject(hdc, gdi32.GetStockObject(8))  # NULL_PEN
    gdi32.RoundRect(hdc, 1, 1, size - 1, size - 1, 9, 9)
    gdi32.DeleteObject(fill)

    gdi32.SetBkMode(hdc, 1)
    gdi32.SetTextColor(hdc, 0x00FFFFFF)
    font = gdi32.CreateFontW(
        -21, 0, 0, 0, 700, 0, 0, 0, 134, 0, 0, 0, 0, "Microsoft YaHei UI"
    )
    gdi32.SelectObject(hdc, font)
    gdi32.TextOutW(hdc, 8, 4, "译", 1)
    gdi32.DeleteObject(font)

    buf = (ctypes.c_ubyte * (size * size * 4)).from_address(bits.value)
    for i in range(0, size * size * 4, 4):
        b, g, r = buf[i], buf[i + 1], buf[i + 2]
        buf[i + 3] = 0 if (r > 240 and g < 20 and b > 240) else 255

    gdi32.SelectObject(hdc, old)
    gdi32.DeleteDC(hdc)
    user32.ReleaseDC(None, hdc_screen)

    mask = gdi32.CreateBitmap(size, size, 1, 1, None)
    info = ICONINFO(True, 0, 0, mask, hbmp)
    hicon = user32.CreateIconIndirect(ctypes.byref(info))
    gdi32.DeleteObject(mask)
    gdi32.DeleteObject(hbmp)
    return hicon


class Tray(threading.Thread):
    def __init__(self, events, tooltip):
        super().__init__(daemon=True, name="tray")
        self.events = events
        self.tooltip = tooltip
        self.hwnd = None
        self.hicon = None
        self.hicon_off = None
        self.enabled = True
        self.data = NOTIFYICONDATA()
        self._proc = None
        self._ready = threading.Event()
        self._taskbar_created = None
        self.menu_handler = None  # 由 App 注入：在本线程弹原生菜单，返回命令 id
        self._menu_open = False

    def run(self):
        hinst = kernel32.GetModuleHandleW(None)
        class_name = "QuickTranslateTrayWnd"
        self._proc = WNDPROCTYPE(self._wndproc)
        wc = WNDCLASSW()
        wc.lpfnWndProc = ctypes.cast(self._proc, ctypes.c_void_p)
        wc.hInstance = hinst
        wc.lpszClassName = class_name
        user32.RegisterClassW(ctypes.byref(wc))
        self.hwnd = user32.CreateWindowExW(
            0, class_name, "QuickTranslateTray", 0,
            0, 0, 0, 0, None, None, hinst, None,
        )
        self.hicon = make_app_icon(True)
        self.hicon_off = make_app_icon(False)
        self._taskbar_created = user32.RegisterWindowMessageW("TaskbarCreated")
        self._add_icon()
        self._ready.set()
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self.data))
        for icon in (self.hicon, self.hicon_off):
            if icon:
                user32.DestroyIcon(icon)
        user32.DestroyWindow(self.hwnd)

    def _add_icon(self):
        d = self.data
        d.cbSize = ctypes.sizeof(NOTIFYICONDATA)
        d.hWnd = self.hwnd
        d.uID = 1
        d.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        d.uCallbackMessage = WM_TRAY
        d.hIcon = self.hicon if self.enabled else self.hicon_off
        d.szTip = self.tooltip[:127]
        shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(d))

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        self._ready.wait(1.5)
        if not self.hwnd:
            return
        d = self.data
        d.hIcon = self.hicon if self.enabled else self.hicon_off
        d.szTip = ("划词即译 · 已启用" if self.enabled else "划词即译 · 已暂停（点开菜单可恢复）")[:127]
        d.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(d))

    def _wndproc(self, hwnd, msg, wparam, lparam):
        if self._taskbar_created and msg == self._taskbar_created:
            # Explorer 重启后托盘图标会消失，收到广播重新添加
            self._add_icon()
            return 0
        if msg == WM_TRAY:
            low = int(lparam) & 0xFFFF
            if low in (WM_RBUTTONUP, WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                self._open_menu()
                return 0
        if msg == 0x0010:  # WM_CLOSE
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _open_menu(self):
        # 必须在本线程（托盘窗口所属线程）弹 TrackPopupMenu：跨线程调用会
        # 直接失败（GetLastError 87），菜单根本打不开。菜单的模态循环会
        # 重入本 wndproc，用 _menu_open 挡住；关菜单的那下图标点击若还
        # 留在队列里，菜单关闭后一并吞掉，避免刚关又重开。
        if self._menu_open:
            return
        if self.menu_handler is None:
            self.events.put(("tray", "click"))
            return
        self._menu_open = True
        try:
            cmd = self.menu_handler()
            if cmd:
                self.events.put(("menu_cmd", cmd))
        except Exception:
            traceback.print_exc()
        finally:
            self._menu_open = False
            user32.PeekMessageW.argtypes = [
                ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT, wt.UINT,
            ]
            user32.PeekMessageW.restype = wt.BOOL
            pending = wt.MSG()
            while user32.PeekMessageW(
                ctypes.byref(pending), self.hwnd, WM_TRAY, WM_TRAY, 0x0001
            ):
                pass

    def notify(self, title, text):
        self._ready.wait(1.5)
        if not self.hwnd:
            return
        d = self.data
        d.uFlags = NIF_INFO | NIF_MESSAGE | NIF_ICON | NIF_TIP
        d.szInfoTitle = title[:63]
        d.szInfo = text[:255]
        d.dwInfoFlags = 0x01
        shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(d))
        d.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP

    def destroy(self):
        if self.hwnd:
            user32.PostMessageW(self.hwnd, WM_QUIT, 0, 0)


# --------------------------------------------------------------------------- #
# 主程序
# --------------------------------------------------------------------------- #
class App(object):
    def __init__(self, root):
        self.root = root
        self.cfg = load_config()
        self.queue = queue.Queue()
        self.state = {"cfg": self.cfg}
        self.translator = Translator(self.cfg)
        self.popup = Popup(root, self.cfg)
        self.req_id = 0
        self.busy = False
        self.last_trigger = 0.0
        self.pending_pos = (0, 0)
        self._vars = {}
        self._popup_drag = None
        self.history = load_history()
        self._history_win = None
        self._history_list = None
        self._history_entries = []
        self.watcher = InputWatcher(self.queue, self.state)
        self.watcher.start()
        self.menu = tk.Menu(root, tearoff=0, font=("Microsoft YaHei UI", 9))
        self._build_menu()
        self.tray = Tray(self.queue, "划词即译 · 选中文字自动翻译")
        self.tray.menu_handler = self._native_menu_pick
        self.tray.start()
        self.tray.set_enabled(bool(self.cfg.get("enabled", True)))
        self.root.after(30, self._drain)

    # -- 菜单 ---------------------------------------------------------------
    def _var(self, name, value):
        var = self._vars.get(name)
        if var is None:
            var = tk.BooleanVar(value=value)
            self._vars[name] = var
        var.set(value)
        return var

    def _build_menu(self):
        m = self.menu
        m.delete(0, "end")
        m.add_checkbutton(
            label="划词即译（总开关）", command=self._toggle,
            variable=self._var("enabled", bool(self.cfg.get("enabled", True))),
        )
        m.add_checkbutton(
            label="拖选取词", command=self._toggle_drag,
            variable=self._var("drag", bool(self.cfg.get("auto_drag", True))),
        )
        m.add_checkbutton(
            label="双击取词", command=self._toggle_dbl,
            variable=self._var("dbl", bool(self.cfg.get("auto_double_click", True))),
        )
        m.add_separator()
        lang = tk.Menu(m, tearoff=0, font=("Microsoft YaHei UI", 9))
        self._lang_menu = lang
        self._lang_var = tk.StringVar(value=str(self.cfg.get("target_lang", "auto")))
        for code, label in (
            ("auto", "自动（中↔英）"),
            ("zh-CN", "中文"),
            ("en", "English"),
            ("ja", "日本語"),
            ("ko", "한국어"),
        ):
            lang.add_radiobutton(
                label=label, value=code, variable=self._lang_var,
                command=lambda c=code: self._set_lang(c),
            )
        m.add_cascade(label="目标语言", menu=lang)
        m.add_separator()
        m.add_command(label="翻译剪贴板        Ctrl+Alt+T", command=self.translate_clipboard)
        m.add_command(label="翻译当前选中    Ctrl+Alt+S", command=self.translate_selection)
        m.add_separator()
        m.add_checkbutton(
            label="开机自动启动", command=self._toggle_startup,
            variable=self._var("startup", os.path.exists(self._startup_link())),
        )
        m.add_command(label="打开配置文件", command=self._open_config)
        m.add_separator()
        m.add_command(label="退出", command=self._quit)

    # -- 原生托盘菜单 ---------------------------------------------------------
    # Tk 的 tk_popup 从托盘溢出区（隐藏图标面板）弹出时，点面板“收起”或点
    # 别处都关不掉（菜单僵在屏幕上），且 tk_popup 立即返回、状态守不住。
    # 改用 Win32 原生菜单 TrackPopupMenu：由系统负责点外部关闭、Esc 关闭，
    # 与任务栏/溢出区的行为和系统自带托盘菜单一致。
    _MF_STRING = 0x0000
    _MF_SEPARATOR = 0x0800
    _MF_CHECKED = 0x0008
    _MF_POPUP = 0x0010
    _TPM_BOTTOMALIGN = 0x0020
    _TPM_RIGHTBUTTON = 0x0002
    _TPM_RETURNCMD = 0x0100
    _TPM_NONOTIFY = 0x0040

    def _native_menu_pick(self):
        # 只负责弹菜单并返回命令 id（在托盘线程执行，不碰任何 Tk 对象）；
        # 命令的实际动作由 _dispatch_menu_cmd 在主线程执行。
        u = user32
        u.CreatePopupMenu.restype = wt.HMENU
        u.CreatePopupMenu.argtypes = []
        u.AppendMenuW.restype = wt.BOOL
        u.AppendMenuW.argtypes = [wt.HMENU, wt.UINT, ctypes.c_size_t, wt.LPCWSTR]
        u.DestroyMenu.argtypes = [wt.HMENU]
        u.SetForegroundWindow.argtypes = [wt.HWND]
        u.TrackPopupMenu.restype = wt.UINT
        u.TrackPopupMenu.argtypes = [
            wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wt.HWND, ctypes.c_void_p,
        ]
        cfg = self.cfg
        langs = (
            (10, "auto", "自动（中↔英）"),
            (11, "zh-CN", "中文"),
            (12, "en", "English"),
            (13, "ja", "日本語"),
            (14, "ko", "한국어"),
        )
        cur_lang = str(cfg.get("target_lang", "auto"))
        lang_menu = u.CreatePopupMenu()
        for cid, code, label in langs:
            flags = self._MF_STRING | (
                self._MF_CHECKED if code == cur_lang else 0
            )
            u.AppendMenuW(lang_menu, flags, cid, label)
        menu = u.CreatePopupMenu()
        chk = self._MF_CHECKED
        u.AppendMenuW(menu, self._MF_STRING | (chk if cfg.get("enabled", True) else 0),
                      1, "划词即译（总开关）")
        u.AppendMenuW(menu, self._MF_STRING | (chk if cfg.get("auto_drag", True) else 0),
                      2, "拖选取词")
        u.AppendMenuW(menu, self._MF_STRING | (chk if cfg.get("auto_double_click", True) else 0),
                      3, "双击取词")
        u.AppendMenuW(menu, self._MF_SEPARATOR, 0, None)
        u.AppendMenuW(menu, self._MF_POPUP, lang_menu, "目标语言")
        u.AppendMenuW(menu, self._MF_SEPARATOR, 0, None)
        u.AppendMenuW(menu, self._MF_STRING, 20, "翻译剪贴板        Ctrl+Alt+T")
        u.AppendMenuW(menu, self._MF_STRING, 21, "翻译当前选中    Ctrl+Alt+S")
        u.AppendMenuW(menu, self._MF_SEPARATOR, 0, None)
        u.AppendMenuW(menu, self._MF_STRING | (chk if os.path.exists(self._startup_link()) else 0),
                      30, "开机自动启动")
        u.AppendMenuW(menu, self._MF_STRING, 31, "打开配置文件")
        u.AppendMenuW(menu, self._MF_STRING, 32, "历史记录")
        u.AppendMenuW(menu, self._MF_SEPARATOR, 0, None)
        u.AppendMenuW(menu, self._MF_STRING, 40, "退出")
        owner = self.tray.hwnd
        x, y = cursor_pos()
        try:
            u.SetForegroundWindow(owner)
            cmd = u.TrackPopupMenu(
                menu,
                self._TPM_BOTTOMALIGN | self._TPM_RIGHTBUTTON
                | self._TPM_RETURNCMD | self._TPM_NONOTIFY,
                x, y, 0, owner, None,
            )
            u.PostMessageW(owner, 0, 0, 0)  # WM_NULL，原生托盘菜单的标准收尾
        finally:
            u.DestroyMenu(menu)
            u.DestroyMenu(lang_menu)
        return cmd

    def _dispatch_menu_cmd(self, cmd):
        if cmd == 1:
            self._toggle()
        elif cmd == 2:
            self._toggle_drag()
        elif cmd == 3:
            self._toggle_dbl()
        elif cmd in (10, 11, 12, 13, 14):
            codes = {10: "auto", 11: "zh-CN", 12: "en", 13: "ja", 14: "ko"}
            self._set_lang(codes[cmd])
        elif cmd == 20:
            self.translate_clipboard()
        elif cmd == 21:
            self.translate_selection()
        elif cmd == 30:
            self._toggle_startup()
        elif cmd == 31:
            self._open_config()
        elif cmd == 32:
            self._show_history()
        elif cmd == 40:
            self._quit()

    def _toggle(self):
        self.cfg["enabled"] = not bool(self.cfg.get("enabled", True))
        save_config(self.cfg)
        self.tray.set_enabled(self.cfg["enabled"])
        self.tray.notify("划词即译", "划词翻译已" + ("启用" if self.cfg["enabled"] else "暂停"))
        if not self.cfg["enabled"]:
            self.popup.hide()

    def _toggle_drag(self):
        self.cfg["auto_drag"] = not bool(self.cfg.get("auto_drag", True))
        save_config(self.cfg)

    def _toggle_dbl(self):
        self.cfg["auto_double_click"] = not bool(self.cfg.get("auto_double_click", True))
        save_config(self.cfg)

    def _set_lang(self, code):
        self.cfg["target_lang"] = code
        save_config(self.cfg)

    def _open_config(self):
        os.startfile(CONFIG_PATH)  # noqa: S606

    def _startup_link(self):
        base = os.path.join(
            os.environ.get("APPDATA", ""),
            r"Microsoft\Windows\Start Menu\Programs\Startup",
        )
        return os.path.join(base, "划词即译.lnk")

    def _toggle_startup(self):
        link = self._startup_link()
        try:
            if os.path.exists(link):
                os.remove(link)
            else:
                exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
                if not os.path.exists(exe):
                    exe = sys.executable
                ps = (
                    "$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s');"
                    "$s.TargetPath='%s';$s.Arguments='\"%s\"';"
                    "$s.WorkingDirectory='%s';$s.Save()"
                    % (link, exe, os.path.join(APP_DIR, "quick_translate.py"), APP_DIR)
                )
                import subprocess

                subprocess.run(
                    ["powershell", "-NoProfile", "-Command", ps],
                    creationflags=0x08000000,
                    check=True,
                )
        except Exception as exc:  # noqa: BLE001
            self.tray.notify("划词即译", "设置开机启动失败：%s" % exc)

    def _quit(self):
        try:
            self.watcher.stop()
        except Exception:
            pass
        try:
            self.tray.destroy()
        except Exception:
            pass
        self.root.quit()
        self.root.destroy()

    # -- 事件 ---------------------------------------------------------------
    def _drain(self):
        # 弹窗拖动的实际挪窗由输入钩子逐次移动事件完成（跟手）；这里只做
        # 状态清理：按钮已松开或钩子侧标记已清除时，结束本地拖动态
        if getattr(self, "_popup_drag", None):
            if not (user32.GetAsyncKeyState(0x01) & 0x8000) or not self.state.get(
                "popup_drag"
            ):
                self._popup_drag = None
                self.state.pop("popup_drag", None)
        try:
            for _ in range(20):
                event = self.queue.get_nowait()
                self._handle(event)
        except queue.Empty:
            pass
        except Exception:
            traceback.print_exc()
        self.root.after(30, self._drain)

    def _handle(self, event):
        kind = event[0]
        if kind == "select":
            _, x, y, hwnd = event[:4]
            own = event[4] if len(event) > 4 else False
            self._on_select(x, y, hwnd, 90, own)
        elif kind == "dblclick":
            _, x, y, hwnd = event[:4]
            own = event[4] if len(event) > 4 else False
            self._on_select(x, y, hwnd, 170, own)
        elif kind == "down":
            on_own = event[3] if len(event) > 3 else False
            if self.popup.is_visible():
                if on_own:
                    if not self.popup.point_on_controls(event[1], event[2]):
                        rect = self.popup.frame_rect()
                        hwnd = self.popup.frame_hwnd()
                        if rect and hwnd:
                            # 把拖动交给输入钩子：记录窗口句柄和抓取偏移
                            self.state["popup_drag"] = (
                                hwnd,
                                event[1] - rect[0],
                                event[2] - rect[1],
                            )
                            self._popup_drag = True
                elif not is_own_window_at(event[1], event[2]):
                    self.popup.hide()
        elif kind == "escape":
            if self.popup.is_visible():
                self.popup.hide()
        elif kind == "hotkey":
            if event[1] == "clipboard":
                self.translate_clipboard()
            else:
                self.translate_selection()
        elif kind == "result":
            _, req_id, ok, payload = event
            self._on_result(req_id, ok, payload)
        elif kind == "grab":
            self._grab_async(event[1], event[2], event[3], event[4])
        elif kind == "start":
            _, text, x, y, hwnd = event
            self._start(text, x, y, hwnd)
        elif kind == "menu_cmd":
            # 菜单已由托盘线程弹出并选好命令，这里只执行动作
            self._dispatch_menu_cmd(event[1])
        elif kind == "tray":
            pass  # 兜底事件：菜单未注入时才到这，忽略
        elif kind == "hook_error":
            self.tray.notify("划词即译", "全局钩子安装失败，错误码 %s" % event[1])

    # -- 取词 ---------------------------------------------------------------
    def _on_select(self, x, y, hwnd, delay, on_own=False):
        if not self.cfg.get("enabled", True):
            return
        if on_own or is_own_window_at(x, y):
            return
        now = time.time()
        if now - self.last_trigger < 0.25 or self.busy:
            log("skip select busy/throttle")
            return
        self.last_trigger = now
        self.busy = True
        threading.Thread(
            target=self._grab_worker,
            args=(x, y, hwnd, delay, False),
            daemon=True,
        ).start()

    def _grab_async(self, x, y, hwnd, wait_modifiers):
        if self.busy:
            return
        self.busy = True
        threading.Thread(
            target=self._grab_worker,
            args=(x, y, hwnd, 0, wait_modifiers),
            daemon=True,
        ).start()

    def _grab_worker(self, x, y, hwnd, delay, wait_modifiers):
        time.sleep(delay / 1000.0)
        if wait_modifiers:
            deadline = time.time() + 1.2
            while time.time() < deadline:
                if not (user32.GetAsyncKeyState(VK_CONTROL) & 0x8000) and not (
                    user32.GetAsyncKeyState(VK_MENU) & 0x8000
                ):
                    break
                time.sleep(0.02)
        if not self.cfg.get("enabled", True):
            self.busy = False
            return
        if int(user32.GetForegroundWindow()) != int(hwnd):
            log("fg changed", int(user32.GetForegroundWindow()), hwnd)
            self.busy = False
            return
        if window_class(hwnd) in set(self.cfg.get("skip_classes") or []):
            self.busy = False
            return
        if user32.GetAsyncKeyState(VK_CONTROL) & 0x8000:
            self.busy = False
            return
        if user32.GetAsyncKeyState(VK_MENU) & 0x8000:
            self.busy = False
            return
        snap = snapshot_clipboard()
        if snap is None:
            log("snapshot failed")
            self.busy = False
            return
        before = snap.seq
        send_key_combo(VK_CONTROL, VK_C)
        text = None
        deadline = time.time() + 0.7
        while time.time() < deadline:
            time.sleep(0.03)
            if int(user32.GetClipboardSequenceNumber()) == before:
                continue
            text = read_clipboard_text()
            if text:
                break
        if self.cfg.get("restore_clipboard", True):
            restore_clipboard(snap)
        if not text:
            log("no text captured")
            self.busy = False
            return
        log("captured", repr(text[:40]))
        self.queue.put(("start", clean_text(text), x, y, hwnd))

    def translate_clipboard(self):
        text = clean_text(read_clipboard_text() or "")
        if not text:
            self.tray.notify("划词即译", "剪贴板里没有文字")
            return
        self._start(text, *cursor_pos(), hwnd=0)

    def translate_selection(self):
        hwnd = int(user32.GetForegroundWindow())
        x, y = cursor_pos()
        self.queue.put(("grab", x, y, hwnd, True))

    # -- 翻译流程 -----------------------------------------------------------
    def _start(self, text, x, y, hwnd):
        log("start", repr(text[:30]), x, y, hwnd)
        if len(text) < int(self.cfg.get("min_chars", 2)):
            self.busy = False
            return
        if len(text) > int(self.cfg.get("max_chars", 6000)):
            text = text[: int(self.cfg.get("max_chars", 6000))]
        if not re.search(
            r"[A-Za-z\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af\u0400-\u04ff]", text
        ):
            self.busy = False
            return
        src = detect_lang(text)
        tgt = target_for(src, self.cfg)
        if src == tgt:
            tgt = "en" if src.startswith("zh") else "zh-CN"
        self.req_id += 1
        req_id = self.req_id
        self.busy = True
        self.pending_pos = (x, y)
        self.popup.show_loading(text, src, tgt, (x, y), hwnd)
        log("popup shown at", self.popup.win.geometry() if self.popup.win else None)
        threading.Thread(
            target=self._work, args=(req_id, text, src, tgt), daemon=True
        ).start()

    def _work(self, req_id, text, src, tgt):
        try:
            result, engine = self.translator.translate(text, src, tgt)
            self.queue.put(("result", req_id, True, (text, result, src, tgt, engine)))
        except Exception as exc:  # noqa: BLE001
            self.queue.put(("result", req_id, False, (text, str(exc))))

    def _on_result(self, req_id, ok, payload):
        log("result", req_id, ok)
        self.busy = False
        if req_id != self.req_id:
            return
        pos = self.pending_pos
        if ok:
            text, result, src, tgt, engine = payload
            self.popup.show_result(
                text, result, src, tgt, engine, pos, self.popup.origin_hwnd
            )
            self._record_history(text, result, src, tgt, engine)
        else:
            text, message = payload
            self.popup.show_error(text, message, pos)

    # -- 历史记录 -----------------------------------------------------------
    def _record_history(self, text, result, src, tgt, engine):
        self.history.append(
            {
                "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "text": text,
                "result": result,
                "src": src,
                "tgt": tgt,
                "engine": engine,
            }
        )
        if len(self.history) > HISTORY_MAX:
            del self.history[: len(self.history) - HISTORY_MAX]
        save_history(self.history)
        if self._history_win is not None:
            self._refresh_history_list()

    def _refresh_history_list(self):
        if self._history_list is None:
            return
        lb = self._history_list
        lb.delete(0, "end")
        self._history_entries = list(reversed(self.history))
        for e in self._history_entries:
            stamp = str(e.get("time", ""))[5:16]
            src = str(e.get("text", "")).replace("\n", " ")[:26]
            dst = str(e.get("result", "")).replace("\n", " ")[:26]
            lb.insert("end", "%s  %s → %s" % (stamp, src, dst))

    def _history_selected(self):
        if self._history_list is None:
            return None
        sel = self._history_list.curselection()
        if not sel:
            return None
        idx = int(sel[0])
        if 0 <= idx < len(self._history_entries):
            return self._history_entries[idx]
        return None

    def _show_history(self):
        if self._history_win is not None:
            try:
                self._history_win.deiconify()
                self._history_win.lift()
                self._refresh_history_list()
                return
            except tk.TclError:
                self._history_win = None
                self._history_list = None
        win = tk.Toplevel(self.root)
        win.title("划词即译 · 历史记录（最多 %d 条）" % HISTORY_MAX)
        win.geometry("640x420")
        win.minsize(420, 260)
        frame = tk.Frame(win)
        frame.pack(fill="both", expand=True, padx=10, pady=(10, 6))
        lb = tk.Listbox(
            frame, font=("Microsoft YaHei UI", 10), activestyle="dotbox"
        )
        sb = tk.Scrollbar(frame, orient="vertical", command=lb.yview)
        lb.config(yscrollcommand=sb.set)
        lb.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self._history_win = win
        self._history_list = lb
        self._refresh_history_list()

        detail = tk.Text(
            win, height=5, font=("Microsoft YaHei UI", 10), wrap="word",
            bg="#f7f8fa", bd=1, relief="solid",
        )
        detail.pack(fill="x", padx=10, pady=(0, 6))

        def show_detail(_event=None):
            e = self._history_selected()
            detail.delete("1.0", "end")
            if e:
                detail.insert(
                    "1.0",
                    "原文：%s\n译文：%s" % (e.get("text", ""), e.get("result", "")),
                )

        def copy_result():
            e = self._history_selected()
            if e and e.get("result"):
                self.root.clipboard_clear()
                self.root.clipboard_append(e["result"])

        lb.bind("<<ListboxSelect>>", show_detail)
        lb.bind("<Double-Button-1>", lambda _e: copy_result())
        bar = tk.Frame(win)
        bar.pack(fill="x", padx=10, pady=(0, 10))
        tk.Button(bar, text="复制译文", command=copy_result).pack(side="left")
        tk.Button(
            bar, text="清空历史", command=self._clear_history
        ).pack(side="left", padx=(8, 0))
        tk.Label(
            bar, text="双击条目也可复制译文", fg="#8b93a1",
            font=("Microsoft YaHei UI", 9),
        ).pack(side="left", padx=(10, 0))
        tk.Button(bar, text="关闭", command=win.destroy).pack(side="right")
        win.protocol(
            "WM_DELETE_WINDOW",
            lambda: (setattr(self, "_history_win", None),
                     setattr(self, "_history_list", None), win.destroy()),
        )

    def _clear_history(self):
        if not self.history:
            return
        if not messagebox.askyesno("历史记录", "确定要清空全部历史记录吗？"):
            return
        self.history = []
        save_history(self.history)
        self._refresh_history_list()


# --------------------------------------------------------------------------- #
# 入口
# --------------------------------------------------------------------------- #
def single_instance():
    kernel32.CreateMutexW.restype = wt.HANDLE
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if not handle:
        return None
    if ctypes.get_last_error() == 183:
        return None
    return handle


def run_demo():
    root = tk.Tk()
    root.withdraw()
    cfg = load_config()
    popup = Popup(root, cfg)
    popup.show_result(
        "Good design is as little design as possible. Less, but better.",
        "好的设计是尽可能少的设计。更少，但更好。",
        "en",
        "zh-CN",
        "Google",
        (420, 320),
        0,
    )
    root.after(20000, root.destroy)
    root.mainloop()


def run_selftest():
    cfg = load_config()
    tr = Translator(cfg)
    sample = "The quick brown fox jumps over the lazy dog."
    src = detect_lang(sample)
    print("detect:", src, "->", target_for(src, cfg))
    print("translate:", tr.translate(sample, src, target_for(src, cfg)))
    cn = "今天天气不错，我们出去走走吧。"
    print("detect:", detect_lang(cn), "->", target_for(detect_lang(cn), cfg))
    print("translate:", tr.translate(cn, "zh-CN", "en"))
    snap = snapshot_clipboard()
    print("snapshot formats:", len(snap.items) if snap else None)
    set_clipboard_text("clipboard roundtrip 测试")
    print("read back:", read_clipboard_text())
    print("restore:", restore_clipboard(snap))
    root = tk.Tk()
    root.withdraw()
    popup = Popup(root, cfg)
    popup.show_result(sample, "测试", "en", "zh-CN", "Google", (300, 200), 0)
    root.update()
    print("popup:", popup.win.winfo_width(), "x", popup.win.winfo_height())
    root.destroy()


def main():
    if "--selftest" in sys.argv:
        run_selftest()
        return
    if "--demo" in sys.argv:
        run_demo()
        return
    if single_instance() is None:
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo("划词即译", "程序已经在运行了。")
        return
    root = tk.Tk()
    root.withdraw()
    root.title("划词即译")
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
