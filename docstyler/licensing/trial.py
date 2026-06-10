from __future__ import annotations

import base64
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from docstyler.licensing.model import CURRENT_SCHEMA_VERSION, LicensePayload, canonical_payload_json
from docstyler.licensing.verify import PRODUCT_ID, default_license_path


def _load_private_key(path: Path) -> Ed25519PrivateKey:
    pem = path.read_bytes()
    key = serialization.load_pem_private_key(pem, password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise TypeError("Private key must be Ed25519 PEM")
    return key


def try_install_signed_trial(*, machine_id: str, license_path: Path | None = None) -> bool:
    """
    If DOCSTYLER_VENDOR_PRIVATE_KEY points to an Ed25519 PEM, write a 14-day trial license.
    Returns False when the env var is unset (normal OSS / Student builds).
    """
    key_path_raw = os.environ.get("DOCSTYLER_VENDOR_PRIVATE_KEY", "").strip()
    if not key_path_raw:
        return False
    key_path = Path(key_path_raw)
    if not key_path.is_file():
        return False

    path = license_path or default_license_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    exp = (datetime.now(timezone.utc) + timedelta(days=14)).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = LicensePayload(
        schema_version=CURRENT_SCHEMA_VERSION,
        product=PRODUCT_ID,
        machine_id=machine_id,
        expires_at=exp,
        plan="trial",
        nonce=secrets.token_hex(16),
        features=["basic_format", "preview", "template_learn"],
    )
    priv = _load_private_key(key_path)
    msg = canonical_payload_json(payload.to_signable_dict()).encode("utf-8")
    sig = priv.sign(msg)
    doc = {
        "payload": payload.to_signable_dict(),
        "signature_b64": base64.b64encode(sig).decode("ascii"),
    }
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return True
