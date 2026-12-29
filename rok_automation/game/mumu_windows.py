"""Identify and close the Windows MuMu device manager window."""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from pathlib import PureWindowsPath

_MANAGER_TITLE = "MuMuPlayer"
_MANAGER_EXE = "mumunxmain.exe"
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_WM_CLOSE = 0x0010


def manager_windows() -> set[tuple[int, int]]:
    """Return visible device manager windows as (window handle, process ID)."""
    windows: set[tuple[int, int]] = set()
    if sys.platform != "win32":
        return windows

    user32 = ctypes.WinDLL("user32")
    kernel32 = ctypes.WinDLL("kernel32")
    enum_callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = (enum_callback, wintypes.LPARAM)
    user32.IsWindowVisible.argtypes = (wintypes.HWND,)
    user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    user32.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = (
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
    )
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)

    title = ctypes.create_unicode_buffer(256)
    window_class = ctypes.create_unicode_buffer(256)
    image_path = ctypes.create_unicode_buffer(32768)

    @enum_callback
    def collect(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        if not user32.GetWindowTextW(hwnd, title, len(title)) or title.value != _MANAGER_TITLE:
            return True
        # MuMu also gives the manager's floating panels the same caption.
        if not user32.GetClassNameW(hwnd, window_class, len(window_class)):
            return True
        if not (window_class.value.startswith("Qt") and window_class.value.endswith("QWindowIcon")):
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        process = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if process:
            size = wintypes.DWORD(len(image_path))
            try:
                if kernel32.QueryFullProcessImageNameW(process, 0, image_path, ctypes.byref(size)):
                    if PureWindowsPath(image_path.value).name.casefold() == _MANAGER_EXE:
                        windows.add((hwnd, pid.value))
            finally:
                kernel32.CloseHandle(process)
        return True

    user32.EnumWindows(collect, 0)
    return windows


def close_new_manager_windows(existing: set[tuple[int, int]]) -> None:
    """Send the normal window-close message to newly opened managers."""
    new_windows = manager_windows() - existing
    if new_windows:
        post_message = ctypes.WinDLL("user32").PostMessageW
        post_message.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        for hwnd, _ in new_windows:
            post_message(hwnd, _WM_CLOSE, 0, 0)
