"""Windows System Tray controller and lightweight Win32 Shell_NotifyIconW integration."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import logging
import sys
import webbrowser
from dataclasses import dataclass, field
from typing import Callable

from companion.startup import get_startup_status, set_startup_enabled

logger = logging.getLogger("lifeos.companion.tray")

WM_USER = 0x0400
WM_TRAYICON = WM_USER + 20
WM_DESTROY = 0x0002
WM_COMMAND = 0x0111
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205

NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004

TPM_RETURNCMD = 0x0100
TPM_RIGHTBUTTON = 0x0002
MF_STRING = 0x0000
MF_CHECKED = 0x0008
MF_SEPARATOR = 0x0800
IDI_APPLICATION = 32512

CMD_OPEN = 1001
CMD_CHECK_NOW = 1002
CMD_TOGGLE_PAUSE = 1003
CMD_TOGGLE_AUTOSTART = 1004
CMD_EXIT = 1005


@dataclass
class TrayController:
    """Testable controller handling System Tray actions independently from Win32 HWND loop."""

    base_url: str
    on_check_now: Callable[[], None] = field(default=lambda: None)
    on_quit: Callable[[], None] = field(default=lambda: None)
    open_url_fn: Callable[[str], bool] = field(default=webbrowser.open)
    paused: bool = False
    backend_healthy: bool = False

    def open_lifeos(self) -> None:
        self.open_url_fn(self.base_url)

    def toggle_pause(self) -> bool:
        self.paused = not self.paused
        return self.paused

    def check_notifications_now(self) -> None:
        self.on_check_now()

    def is_autostart_enabled(self) -> bool:
        return bool(get_startup_status()["enabled"])

    def toggle_autostart(self) -> bool:
        currently = self.is_autostart_enabled()
        res = set_startup_enabled(not currently)
        return bool(res["enabled"])

    def quit(self) -> None:
        self.on_quit()


def run_win32_tray(controller: TrayController, stop_event) -> None:
    """Run native Win32 System Tray message loop (blocks until quit or stop_event)."""
    if sys.platform != "win32":
        stop_event.wait()
        return

    user32 = ctypes.windll.user32
    shell32 = ctypes.windll.shell32
    kernel32 = ctypes.windll.kernel32

    WNDPROC = ctypes.WINFUNCTYPE(
        ctypes.c_ssize_t,
        ctypes.wintypes.HWND,
        ctypes.c_uint,
        ctypes.wintypes.WPARAM,
        ctypes.wintypes.LPARAM,
    )

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [
            ("style", ctypes.c_uint),
            ("lpfnWndProc", WNDPROC),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", ctypes.wintypes.HINSTANCE),
            ("hIcon", ctypes.wintypes.HICON),
            ("hCursor", ctypes.wintypes.HANDLE),
            ("hbrBackground", ctypes.wintypes.HBRUSH),
            ("lpszMenuName", ctypes.wintypes.LPCWSTR),
            ("lpszClassName", ctypes.wintypes.LPCWSTR),
        ]

    class NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [
            ("cbSize", ctypes.wintypes.DWORD),
            ("hWnd", ctypes.wintypes.HWND),
            ("uID", ctypes.c_uint),
            ("uFlags", ctypes.c_uint),
            ("uCallbackMessage", ctypes.c_uint),
            ("hIcon", ctypes.wintypes.HICON),
            ("szTip", ctypes.c_wchar * 128),
        ]

    def show_context_menu(hwnd) -> None:
        menu = user32.CreatePopupMenu()
        status_label = "LifeOS (Active)" if controller.backend_healthy else "LifeOS (Starting...)"
        user32.AppendMenuW(menu, MF_STRING, CMD_OPEN, f"Open {status_label}")
        user32.AppendMenuW(menu, MF_STRING, CMD_CHECK_NOW, "Check Reminders Now")
        pause_flags = MF_STRING | (MF_CHECKED if controller.paused else 0)
        user32.AppendMenuW(menu, pause_flags, CMD_TOGGLE_PAUSE, "Pause Reminders")
        auto_flags = MF_STRING | (MF_CHECKED if controller.is_autostart_enabled() else 0)
        user32.AppendMenuW(menu, auto_flags, CMD_TOGGLE_AUTOSTART, "Start with Windows")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, CMD_EXIT, "Exit Companion")

        pt = ctypes.wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        user32.SetForegroundWindow(hwnd)
        cmd = user32.TrackPopupMenu(
            menu, TPM_RETURNCMD | TPM_RIGHTBUTTON, pt.x, pt.y, 0, hwnd, None
        )
        user32.DestroyMenu(menu)

        if cmd == CMD_OPEN:
            controller.open_lifeos()
        elif cmd == CMD_CHECK_NOW:
            controller.check_notifications_now()
        elif cmd == CMD_TOGGLE_PAUSE:
            controller.toggle_pause()
        elif cmd == CMD_TOGGLE_AUTOSTART:
            controller.toggle_autostart()
        elif cmd == CMD_EXIT:
            controller.quit()
            user32.PostMessageW(hwnd, WM_DESTROY, 0, 0)

    def wnd_proc(hwnd, msg, wparam, lparam):
        if msg == WM_TRAYICON:
            if lparam == WM_LBUTTONDBLCLK:
                controller.open_lifeos()
            elif lparam == WM_RBUTTONUP:
                show_context_menu(hwnd)
            return 0
        if msg == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    hinstance = kernel32.GetModuleHandleW(None)
    class_name = "LifeOSCompanionTrayWindow"
    proc_cb = WNDPROC(wnd_proc)

    wc = WNDCLASSW()
    wc.lpfnWndProc = proc_cb
    wc.hInstance = hinstance
    wc.lpszClassName = class_name
    user32.RegisterClassW(ctypes.byref(wc))

    hwnd = user32.CreateWindowExW(
        0, class_name, "LifeOS Companion", 0, 0, 0, 0, 0, None, None, hinstance, None
    )
    hicon = user32.LoadIconW(None, IDI_APPLICATION)

    nid = NOTIFYICONDATAW()
    nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
    nid.hWnd = hwnd
    nid.uID = 1
    nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
    nid.uCallbackMessage = WM_TRAYICON
    nid.hIcon = hicon
    nid.szTip = "LifeOS Personal Assistant"
    shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))

    msg = ctypes.wintypes.MSG()
    try:
        while not stop_event.is_set():
            has_msg = user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1)
            if has_msg:
                if msg.message == 0x0012:  # WM_QUIT
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            else:
                stop_event.wait(0.2)
    finally:
        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
        user32.DestroyWindow(hwnd)
