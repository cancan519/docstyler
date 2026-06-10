from __future__ import annotations

import base64
import datetime as dt
import os
from importlib import resources
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from docstyler.licensing.model import CURRENT_SCHEMA_VERSION, LicensePayload, canonical_payload_json

PRODUCT_ID = "docstyler"


def default_license_path() -> Path:
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        local = str(Path.home() / ".local" / "share")
    return Path(local) / "DocStyler" / "license.json"


def _load_embedded_public_key() -> bytes:
    try:
        return resources.files("docstyler.licensing").joinpath("vendor_public.pem").read_bytes()
    except (FileNotFoundError, OSError, ModuleNotFoundError):
        here = Path(__file__).resolve().parent / "vendor_public.pem"
        return here.read_bytes()


def _public_key() -> Ed25519PublicKey:
    pem = _load_embedded_public_key()
    key = load_pem_public_key(pem)
    if not isinstance(key, Ed25519PublicKey):
        raise TypeError("vendor_public.pem must be an Ed25519 public key")
    return key


def _parse_expires(expires_at: str | None) -> dt.datetime | None:
    if expires_at is None:
        return None
    s = expires_at.strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    parsed = dt.datetime.fromisoformat(s)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def verify_license_dict(data: dict[str, Any], *, machine_id: str) -> tuple[bool, str]:
    """
    Returns (ok, message). Does not raise on invalid user input.
    """
    if os.environ.get("DOCSTYLER_SKIP_LICENSE", "").strip() == "1":
        return True, "skip"

    try:
        payload_raw = data.get("payload")
        if not isinstance(payload_raw, dict):
            return False, "许可证缺少 payload 对象"
        sig_b64 = data.get("signature_b64")
        if not isinstance(sig_b64, str) or not sig_b64.strip():
            return False, "许可证缺少 signature_b64"

        payload = LicensePayload.from_dict(payload_raw)
        if payload.schema_version != CURRENT_SCHEMA_VERSION:
            return False, f"不支持的 schema_version: {payload.schema_version}"

        if payload.product != PRODUCT_ID:
            return False, "产品 ID 不匹配"

        if payload.machine_id != machine_id:
            return False, "机器码与许可证不匹配"

        exp = _parse_expires(payload.expires_at)
        if exp is not None and dt.datetime.now(dt.timezone.utc) > exp:
            return False, "许可证已过期"

        message = canonical_payload_json(payload.to_signable_dict()).encode("utf-8")
        signature = base64.b64decode(sig_b64.strip(), validate=True)
        pub = _public_key()
        pub.verify(signature, message)
    except Exception as e:  # noqa: BLE001
        return False, f"许可证无效: {e}"

    return True, "ok"


def verify_license_file(path: Path, *, machine_id: str) -> tuple[bool, str]:
    if os.environ.get("DOCSTYLER_SKIP_LICENSE", "").strip() == "1":
        return True, "skip"
    if not path.is_file():
        return False, "未找到许可证文件"
    try:
        import json

        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return False, "许可证格式错误"
        return verify_license_dict(data, machine_id=machine_id)
    except Exception as e:  # noqa: BLE001
        return False, f"无法读取许可证: {e}"
