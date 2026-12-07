"""Detect a running RoadCraft process (Windows only, no subprocess).

While the game runs it keeps its PAK files open, so rewriting or restoring a PAK
fails or is undone. ``is_game_running()`` lets the editors warn before they start a
slow backup and rebuild.
"""
from __future__ import annotations

import sys

GAME_EXE_NAMES = frozenset(("roadcraft.exe", "roadcraft - retail.exe"))

_TH32CS_SNAPPROCESS = 0x00000002
_MAX_PATH = 260


def _running_process_names() -> list[str]:
    """Executable names of all running processes (Toolhelp32 snapshot)."""
    import ctypes
    from ctypes import wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),  # ULONG_PTR
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * _MAX_PATH),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel32.CreateToolhelp32Snapshot
    create.argtypes = (wintypes.DWORD, wintypes.DWORD)
    create.restype = wintypes.HANDLE
    first = kernel32.Process32FirstW
    first.argtypes = (wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W))
    first.restype = wintypes.BOOL
    nxt = kernel32.Process32NextW
    nxt.argtypes = (wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W))
    nxt.restype = wintypes.BOOL
    close = kernel32.CloseHandle
    close.argtypes = (wintypes.HANDLE,)
    close.restype = wintypes.BOOL

    snap = create(_TH32CS_SNAPPROCESS, 0)
    if not snap or snap == wintypes.HANDLE(-1).value:
        raise OSError(ctypes.get_last_error(), "CreateToolhelp32Snapshot failed")
    names: list[str] = []
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = first(snap, ctypes.byref(entry))
        while ok:
            names.append(entry.szExeFile)
            ok = nxt(snap, ctypes.byref(entry))
    finally:
        close(snap)
    return names


def is_game_running() -> bool:
    """True if ``Roadcraft.exe`` or ``Roadcraft - Retail.exe`` is running.

    Returns False on non-Windows systems or if the process list cannot be read.
    """
    if sys.platform != "win32":
        return False
    try:
        return any(n.lower() in GAME_EXE_NAMES for n in _running_process_names())
    except Exception:
        return False
