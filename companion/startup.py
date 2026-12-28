"""Windows per-user auto-start registry management (HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Protocol

RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = "LifeOSCompanion"
PROJECT_ROOT = Path(__file__).resolve().parent.parent


class StartupStore(Protocol):
    def get_value(self, name: str) -> str | None: ...
    def set_value(self, name: str, command: str) -> None: ...
    def delete_value(self, name: str) -> bool: ...


class WindowsRegistryStartupStore:
    """Per-user HKCU Run registry store (no administrator elevation required)."""

    def get_value(self, name: str) -> str | None:
        if sys.platform != "win32":
            return None
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_READ) as key:
                value, _ = winreg.QueryValueEx(key, name)
                return str(value)
        except FileNotFoundError:
            return None

    def set_value(self, name: str, command: str) -> None:
        if sys.platform != "win32":
            raise RuntimeError("Windows startup registry is only available on win32.")
        import winreg

        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, command)

    def delete_value(self, name: str) -> bool:
        if sys.platform != "win32":
            return False
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, name)
                return True
        except FileNotFoundError:
            return False


def resolve_silent_python_executable(python_exe: Path | None = None) -> Path:
    """Prefer pythonw.exe alongside python.exe on Windows so tray starts without a console window."""
    exe = Path(python_exe or sys.executable)
    if exe.name.lower() == "python.exe":
        pythonw = exe.with_name("pythonw.exe")
        if pythonw.exists():
            return pythonw
    return exe


def build_startup_command(
    *,
    python_exe: Path | None = None,
    project_root: Path | None = None,
) -> str:
    """Build the command string registered in Windows Startup."""
    exe = resolve_silent_python_executable(python_exe)
    root = Path(project_root or PROJECT_ROOT).resolve()
    app_script = root / "companion" / "app.py"
    return f'"{exe}" "{app_script}"'


def get_startup_status(store: StartupStore | None = None) -> dict:
    active_store = store or WindowsRegistryStartupStore()
    current_cmd = active_store.get_value(RUN_VALUE_NAME)
    return {
        "supported": sys.platform == "win32",
        "enabled": bool(current_cmd),
        "command": current_cmd,
        "registry_path": f"HKCU\\{RUN_REG_PATH}\\{RUN_VALUE_NAME}",
    }


def set_startup_enabled(
    enabled: bool,
    *,
    store: StartupStore | None = None,
    python_exe: Path | None = None,
    project_root: Path | None = None,
) -> dict:
    active_store = store or WindowsRegistryStartupStore()
    if enabled:
        cmd = build_startup_command(python_exe=python_exe, project_root=project_root)
        active_store.set_value(RUN_VALUE_NAME, cmd)
    else:
        active_store.delete_value(RUN_VALUE_NAME)
    return get_startup_status(active_store)
