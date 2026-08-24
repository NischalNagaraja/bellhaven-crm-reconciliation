from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any


@dataclass(frozen=True)
class WebLocation:
    source_url: str
    name: str
    street: str
    city: str
    state: str
    zip_code: str
    care_offerings: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["care_offerings"] = list(self.care_offerings)
        return d


@dataclass
class CRMAccount:
    id: str
    name: str
    parent_id: str | None
    status: str | None
    care_type: str | None
    billing_street: str | None
    billing_city: str | None
    billing_state: str | None
    billing_zip: str | None
    lifetime_revenue: float
    outstanding_ar: float
    duplicate_of_account: str | None = None
    chow_current_account: str | None = None
    note: str | None = None
    raw: dict[str, Any] | None = None

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d
