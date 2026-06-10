from __future__ import annotations

import hashlib
import os
import platform
import sys
import uuid


def _sha256_hex(parts: list[str]) -> str:
    raw = "|".join(parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _win_machine_guid() -> str:
    import winreg

    with winreg.OpenKey(
        winreg.HKEY_LOCAL_MACHINE,
        r"SOFTWARE\Microsoft\Cryptography",
    ) as key:
        guid, _ = winreg.QueryValueEx(key, "MachineGuid")
        return str(guid)


def _win_system_volume_serial() -> str:
    try:
        import ctypes

        root = os.environ.get("SystemDrive", "C:") + "\\"
        buf = ctypes.create_unicode_buffer(256)
        serial = ctypes.c_ulong(0)
        max_comp = ctypes.c_ulong(0)
        flags = ctypes.c_ulong(0)
        ok = ctypes.windll.kernel32.GetVolumeInformationW(  # type: ignore[attr-defined]
            ctypes.c_wchar_p(root),
            buf,
            ctypes.sizeof(buf) // 2,
            ctypes.byref(serial),
            ctypes.byref(max_comp),
            ctypes.byref(flags),
            None,
            0,
        )
        if not ok:
            return "0"
        return f"{serial.value:08X}"
    except Exception:  # noqa: BLE001
        return "0"


def get_machine_id() -> str:
    """
    Stable machine-bound id (hex SHA256). Windows: MachineGuid + system volume serial.
    Other OS: fallback for development only.
    """
    parts: list[str] = []
    if sys.platform == "win32":
        try:
            parts.append(_win_machine_guid())
        except OSError:
            parts.append("no-guid")
        parts.append(_win_system_volume_serial())
    else:
        parts.append(platform.node() or "host")
        parts.append(str(uuid.getnode()))
    return _sha256_hex(parts)
