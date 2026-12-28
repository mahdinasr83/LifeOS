"""Native Windows Toast Notifications using WinRT via PowerShell -EncodedCommand (zero extra deps)."""

from __future__ import annotations

import base64
import logging
import subprocess
import sys
from typing import Callable
from xml.sax.saxutils import escape

logger = logging.getLogger("lifeos.companion.notifications")

APP_USER_MODEL_ID = "LifeOS.Desktop.Companion"


def build_toast_powershell_script(title: str, body: str, sound_enabled: bool = True) -> str:
    """Construct an XML-safe PowerShell WinRT toast notification script."""
    safe_title = escape(title[:160])
    safe_body = escape(body[:400])
    audio_node = "" if sound_enabled else '<audio silent="true"/>'

    return (
        "$ErrorActionPreference = 'Stop';\n"
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null;\n"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null;\n"
        "$xml = @\"\n"
        "<toast>\n"
        "  <visual>\n"
        "    <binding template=\"ToastGeneric\">\n"
        f"      <text>{safe_title}</text>\n"
        f"      <text>{safe_body}</text>\n"
        "    </binding>\n"
        "  </visual>\n"
        f"  {audio_node}\n"
        "</toast>\n"
        "\"@;\n"
        "$doc = New-Object Windows.Data.Xml.Dom.XmlDocument;\n"
        "$doc.LoadXml($xml);\n"
        "$toast = [Windows.UI.Notifications.ToastNotification]::new($doc);\n"
        f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{APP_USER_MODEL_ID}').Show($toast);\n"
    )


def _default_ps_runner(encoded_command: str) -> int:
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    res = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-EncodedCommand",
            encoded_command,
        ],
        capture_output=True,
        timeout=10,
        creationflags=creation_flags,
        check=False,
    )
    return res.returncode


def send_windows_toast(
    title: str,
    body: str,
    *,
    sound_enabled: bool = True,
    runner: Callable[[str], int] | None = None,
) -> bool:
    """Display a native Windows 10/11 toast notification safely."""
    if runner is None and sys.platform != "win32":
        logger.info("Toast (non-win32 simulation): %s - %s", title, body)
        return False

    script = build_toast_powershell_script(title, body, sound_enabled=sound_enabled)
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    exec_fn = runner or _default_ps_runner

    try:
        code = exec_fn(encoded)
        if code == 0:
            return True
        logger.warning("PowerShell toast command exited with code %s", code)
        return False
    except Exception as exc:
        logger.warning("Failed to dispatch Windows toast: %s", exc)
        return False
