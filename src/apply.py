from __future__ import annotations

import json
from typing import Any

from .crm import CRMClient
from .normalize import address_key
from .state import StateStore


def _find_existing_for_create(crm: CRMClient, payload: dict[str, Any], parent_id: str):
    # Search broadly by facility name, then require exact normalized physical address + parent.
    candidates = crm.search_accounts(payload["name"])
    desired_key = address_key(
        payload.get("billing_street"),
        payload.get("billing_city"),
        payload.get("billing_state"),
        payload.get("billing_zip"),
    )
    for a in candidates:
        key = address_key(a.billing_street, a.billing_city, a.billing_state, a.billing_zip)
        if key == desired_key and a.parent_id == parent_id and a.status != "Inactive":
            return a
    return None


def apply_proposal(store: StateStore, crm: CRMClient, fingerprint: str) -> dict[str, Any]:
    proposal = store.get(fingerprint)
    if not proposal:
        raise KeyError(fingerprint)
    if proposal["status"] == "applied":
        return json.loads(proposal["result_json"] or "{}")
    if proposal["status"] == "rejected":
        raise RuntimeError("Rejected proposals cannot be applied.")

    operations = json.loads(proposal["operations_json"])
    result = json.loads(proposal["result_json"] or "{}")

    try:
        for idx, op in enumerate(operations):
            done_key = f"op_{idx}_done"
            if result.get(done_key):
                continue

            kind = op["op"]

            if kind == "update":
                crm.update_account(op["account_id"], op["payload"])

            elif kind == "create":
                payload = op["payload"]
                parent_id = payload.get("parent_id")
                existing = _find_existing_for_create(crm, payload, parent_id)
                account = existing or crm.create_account(payload)
                result[f"op_{idx}_created_account_id"] = account.id

            elif kind == "ensure_create":
                result_key = op["result_key"]
                if result.get(result_key):
                    pass
                else:
                    payload = op["payload"]
                    existing = _find_existing_for_create(crm, payload, op["parent_id"])
                    account = existing or crm.create_account(payload)
                    result[result_key] = account.id
                    # Persist immediately so a later failure cannot cause a second create.
                    store.save_progress(fingerprint, result)

            elif kind == "update_from_result":
                payload = {}
                for key, value in op["payload"].items():
                    if isinstance(value, str) and value.startswith("$"):
                        ref = value[1:]
                        if ref not in result:
                            raise RuntimeError(f"Missing prior operation result: {ref}")
                        payload[key] = result[ref]
                    else:
                        payload[key] = value
                crm.update_account(op["account_id"], payload)

            else:
                raise ValueError(f"Unknown operation: {kind}")

            result[done_key] = True
            store.save_progress(fingerprint, result)

        store.mark_applied(fingerprint, result)
        return result
    except Exception as exc:
        store.save_error(fingerprint, str(exc))
        raise
