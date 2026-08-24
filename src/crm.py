from __future__ import annotations

import os
from typing import Any

import requests

from .models import CRMAccount


def _num(value: Any) -> float:
    if value is None or value == "":
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    return float(str(value).replace("$", "").replace(",", "").strip())


def _first(d: dict[str, Any], *keys: str, default=None):
    for key in keys:
        if key in d:
            return d[key]
    return default


class CRMClient:
    def __init__(self, base_url: str, token: str, update_method: str = "PATCH", timeout: int = 20):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.update_method = update_method.upper()
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        })

    @classmethod
    def from_env(cls) -> "CRMClient":
        base = os.environ["CRM_BASE_URL"]
        token = os.environ["CRM_API_TOKEN"]
        method = os.getenv("CRM_UPDATE_METHOD", "PATCH")
        return cls(base, token, method)

    def _request(self, method: str, path: str, **kwargs):
        r = self.session.request(method, self.base_url + path, timeout=self.timeout, **kwargs)
        if not r.ok:
            raise RuntimeError(f"CRM {method} {path} failed ({r.status_code}): {r.text[:1000]}")
        if not r.content:
            return None
        return r.json()

    @staticmethod
    def _items(payload: Any) -> list[dict[str, Any]]:
        if isinstance(payload, list):
            return payload
        if not isinstance(payload, dict):
            raise TypeError(f"Unexpected accounts payload: {type(payload)}")
        for key in ("accounts", "items", "data", "results"):
            if isinstance(payload.get(key), list):
                return payload[key]
        # Some APIs may wrap data once more.
        data = payload.get("data")
        if isinstance(data, dict):
            for key in ("accounts", "items", "results"):
                if isinstance(data.get(key), list):
                    return data[key]
        raise KeyError(f"Could not find account list in keys: {list(payload)}")

    @staticmethod
    def _total(payload: Any) -> int | None:
        if not isinstance(payload, dict):
            return None
        for key in ("total", "count", "total_count"):
            if isinstance(payload.get(key), int):
                return payload[key]
        meta = payload.get("meta")
        if isinstance(meta, dict):
            for key in ("total", "count", "total_count"):
                if isinstance(meta.get(key), int):
                    return meta[key]
        return None

    def list_accounts(self) -> list[CRMAccount]:
        """
        Page defensively with ?page=N. If the API ignores page and reports a larger
        total than we obtained, fail loudly instead of silently reconciling partial CRM data.
        """
        all_raw: list[dict[str, Any]] = []
        seen: set[str] = set()
        reported_total = None

        for page in range(1, 50):
            payload = self._request("GET", "/accounts", params={"page": page})
            items = self._items(payload)
            reported_total = reported_total or self._total(payload)

            new_count = 0
            for raw in items:
                account_id = str(_first(raw, "id", "account_id", default=""))
                if not account_id:
                    continue
                if account_id not in seen:
                    all_raw.append(raw)
                    seen.add(account_id)
                    new_count += 1

            if not items or new_count == 0:
                break
            if reported_total is not None and len(all_raw) >= reported_total:
                break
            # If a plain list returns many records in one shot, don't keep requesting.
            if isinstance(payload, list) and page == 1 and len(items) > 100:
                break

        if reported_total is not None and len(all_raw) < reported_total:
            raise RuntimeError(
                f"CRM reported {reported_total} accounts but pagination retrieved only {len(all_raw)}. "
                "Check Swagger pagination parameters before continuing."
            )

        return [self._to_account(x) for x in all_raw]

    def search_accounts(self, q: str) -> list[CRMAccount]:
        payload = self._request("GET", "/accounts", params={"q": q})
        return [self._to_account(x) for x in self._items(payload)]

    def get_account(self, account_id: str) -> CRMAccount:
        payload = self._request("GET", f"/accounts/{account_id}")
        return self._to_account(payload)

    def create_account(self, payload: dict[str, Any]) -> CRMAccount:
        raw = self._request("POST", "/accounts", json=payload)
        return self._to_account(raw)

    def update_account(self, account_id: str, payload: dict[str, Any]) -> CRMAccount:
        raw = self._request(self.update_method, f"/accounts/{account_id}", json=payload)
        return self._to_account(raw)

    @staticmethod
    def _to_account(raw: dict[str, Any]) -> CRMAccount:
        return CRMAccount(
            id=str(_first(raw, "id", "account_id")),
            name=str(_first(raw, "name", "account_name", default="")),
            parent_id=_first(raw, "parent_id"),
            status=_first(raw, "status"),
            care_type=_first(raw, "care_type"),
            billing_street=_first(raw, "billing_street", "street"),
            billing_city=_first(raw, "billing_city", "city"),
            billing_state=_first(raw, "billing_state", "state"),
            billing_zip=str(_first(raw, "billing_zip", "zip", "zip_code", default="") or ""),
            lifetime_revenue=_num(_first(raw, "lifetime_revenue", default=0)),
            outstanding_ar=_num(_first(raw, "outstanding_ar", default=0)),
            duplicate_of_account=_first(raw, "duplicate_of_account"),
            chow_current_account=_first(raw, "chow_current_account"),
            note=_first(raw, "note"),
            raw=raw,
        )
