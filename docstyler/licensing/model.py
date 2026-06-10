from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, List, Mapping

# Must match issuer and client.
CURRENT_SCHEMA_VERSION = 1


def canonical_payload_json(payload: Mapping[str, Any]) -> str:
    """Deterministic JSON for signing (UTF-8). Excludes signature fields."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


@dataclass(frozen=True)
class LicensePayload:
    schema_version: int
    product: str
    machine_id: str
    expires_at: str | None  # ISO8601 Zulu, e.g. 2027-01-01T00:00:00Z; None = perpetual
    plan: str
    nonce: str
    features: List[str] = field(default_factory=list)

    def to_signable_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "schema_version": self.schema_version,
            "product": self.product,
            "machine_id": self.machine_id,
            "expires_at": self.expires_at,
            "plan": self.plan,
            "nonce": self.nonce,
        }
        if self.features:
            d["features"] = sorted(self.features)
        return d

    @staticmethod
    def from_dict(d: Mapping[str, Any]) -> LicensePayload:
        feats = d.get("features")
        feat_list: List[str] = []
        if isinstance(feats, list):
            feat_list = [str(x) for x in feats if isinstance(x, str) and x.strip()]
        return LicensePayload(
            schema_version=int(d["schema_version"]),
            product=str(d["product"]),
            machine_id=str(d["machine_id"]),
            expires_at=None if d.get("expires_at") in (None, "") else str(d["expires_at"]),
            plan=str(d.get("plan") or "standard"),
            nonce=str(d["nonce"]),
            features=feat_list,
        )
