from __future__ import annotations

from docstyler.edition import is_student_edition
from docstyler.licensing.machine_id import get_machine_id
from docstyler.licensing.model import LicensePayload
from docstyler.licensing.verify import default_license_path, verify_license_file


def get_enabled_features() -> set[str]:
    """Feature gates for Pro; Student edition returns a fixed superset for core UX."""
    if is_student_edition():
        return {
            "basic_format",
            "preview",
            "template_learn",
            "preview_panel",
            "batch",
            "ai_yaml",
        }

    path = default_license_path()
    if not path.is_file():
        return {"basic_format"}

    ok, _ = verify_license_file(path, machine_id=get_machine_id())
    if not ok:
        return {"basic_format"}

    import json

    data = json.loads(path.read_text(encoding="utf-8"))
    payload = LicensePayload.from_dict(data.get("payload") or {})

    if payload.plan == "trial":
        return {"basic_format", "preview", "template_learn"}
    if payload.plan == "pro":
        base = {"basic_format", "preview", "template_learn", "ai_yaml", "preview_panel"}
        return base.union(set(payload.features))
    if payload.plan == "institutional":
        return {
            "basic_format",
            "preview",
            "template_learn",
            "ai_yaml",
            "preview_panel",
            "batch",
        }
    return {"basic_format"}.union(set(payload.features))
