"""Offline license verification (Ed25519) for DocStyler desktop."""

from docstyler.licensing.machine_id import get_machine_id
from docstyler.licensing.verify import (
    PRODUCT_ID,
    default_license_path,
    verify_license_file,
    verify_license_dict,
)

__all__ = [
    "PRODUCT_ID",
    "default_license_path",
    "get_machine_id",
    "verify_license_dict",
    "verify_license_file",
]
