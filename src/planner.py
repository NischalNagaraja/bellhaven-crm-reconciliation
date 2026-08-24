from __future__ import annotations

from collections import defaultdict
from typing import Any

from .models import CRMAccount, WebLocation
from .normalize import address_key, canonical_web_care, name_similarity, norm_name
from .state import StateStore


BELLHAVEN_PARENT_NAME = "Bellhaven Senior Living (Parent Account)"


def _loc_key(loc: WebLocation) -> str:
    return address_key(loc.street, loc.city, loc.state, loc.zip_code)


def _acct_key(a: CRMAccount) -> str:
    return address_key(a.billing_street, a.billing_city, a.billing_state, a.billing_zip)


def _account_payload_from_web(loc: WebLocation, parent_id: str) -> dict[str, Any]:
    mapped = canonical_web_care(loc.care_offerings)
    payload: dict[str, Any] = {
        "name": loc.name,
        "parent_id": parent_id,
        "billing_street": loc.street,
        "billing_city": loc.city,
        "billing_state": loc.state,
        "billing_zip": loc.zip_code,
        "status": "Active",
    }
    # Only force care_type when the website maps unambiguously to one CRM category.
    if len(mapped) == 1:
        payload["care_type"] = next(iter(mapped))
    return payload


def _choose_survivor(candidates: list[CRMAccount], loc: WebLocation, parent_id: str) -> CRMAccount:
    """
    Prefer an already-correct Bellhaven account. Otherwise prefer:
    no parent (least destructive), then stronger name similarity, then stable id.
    """
    def score(a: CRMAccount):
        already_bellhaven = int(a.parent_id == parent_id)
        no_parent = int(a.parent_id is None)
        sim = name_similarity(a.name, loc.name)
        return (already_bellhaven, no_parent, sim, a.id)

    return max(candidates, key=score)


def plan(locations: list[WebLocation], accounts: list[CRMAccount], store: StateStore) -> int:
    parents = [a for a in accounts if norm_name(a.name).startswith("bellhaven senior living") and not a.parent_id]
    if len(parents) != 1:
        raise RuntimeError(f"Expected exactly one Bellhaven parent account, found {len(parents)}")
    parent = parents[0]

    by_addr: dict[str, list[CRMAccount]] = defaultdict(list)
    for a in accounts:
        key = _acct_key(a)
        if key.strip("|"):
            by_addr[key].append(a)

    matched_or_related_ids: set[str] = set()
    generated = 0

    for loc in locations:
        key = _loc_key(loc)
        candidates = list(by_addr.get(key, []))

        # Fallback for address formatting oddities: same city/state/zip + strong name.
        if not candidates:
            for a in accounts:
                same_geo = (
                    (a.billing_city or "").strip().lower() == loc.city.strip().lower()
                    and (a.billing_state or "").strip().upper() == loc.state.strip().upper()
                    and str(a.billing_zip or "")[:5] == loc.zip_code[:5]
                )
                if same_geo and name_similarity(a.name, loc.name) >= 0.86:
                    candidates.append(a)

        if not candidates:
            ops = [{"op": "create", "payload": _account_payload_from_web(loc, parent.id)}]
            generated += store.add_proposal(
                "CREATE_ACCOUNT", key, None,
                f"Create missing Bellhaven account: {loc.name}",
                {"website": loc.as_dict(), "reason": "No credible CRM account matched this physical location."},
                ops,
            )
            continue

        survivor = _choose_survivor(candidates, loc, parent.id)
        matched_or_related_ids.update(a.id for a in candidates)

        # Current website location is owned by Bellhaven, but CRM survivor is elsewhere.
        if survivor.parent_id != parent.id:
            if survivor.lifetime_revenue > 0 and survivor.outstanding_ar > 0:
                new_payload = _account_payload_from_web(loc, parent.id)
                ops = [
                    {
                        "op": "ensure_create",
                        "result_key": "new_account_id",
                        "payload": new_payload,
                        "natural_key": key,
                        "parent_id": parent.id,
                    },
                    {
                        "op": "update_from_result",
                        "account_id": survivor.id,
                        "payload": {"chow_current_account": "$new_account_id"},
                    },
                ]
                generated += store.add_proposal(
                    "CHOW_CREATE_AND_LINK", key, survivor.id,
                    f"CHOW required: preserve {survivor.name}; create current Bellhaven account",
                    {
                        "website": loc.as_dict(),
                        "crm_before": survivor.as_dict(),
                        "reason": "Wrong parent + revenue history + outstanding AR > 0. SOP forbids re-parenting old account.",
                    },
                    ops,
                )
            else:
                desired = _account_payload_from_web(loc, parent.id)
                update_payload = {"parent_id": parent.id, "name": loc.name}
                mapped = canonical_web_care(loc.care_offerings)
                if len(mapped) == 1 and survivor.care_type not in mapped:
                    update_payload["care_type"] = next(iter(mapped))
                ops = [{"op": "update", "account_id": survivor.id, "payload": update_payload}]
                generated += store.add_proposal(
                    "REPARENT_OR_REBRAND", key, survivor.id,
                    f"Move/rebrand CRM account to Bellhaven: {loc.name}",
                    {
                        "website": loc.as_dict(),
                        "crm_before": survivor.as_dict(),
                        "reason": "Same physical location; no SOP AR blocker.",
                    },
                    ops,
                )
        else:
            # Correct parent; make the website name canonical when materially different.
            if survivor.name != loc.name:
                ops = [{"op": "update", "account_id": survivor.id, "payload": {"name": loc.name}}]
                generated += store.add_proposal(
                    "RENAME_ACCOUNT", key, survivor.id,
                    f"Update stale CRM name: {survivor.name} → {loc.name}",
                    {
                        "website": loc.as_dict(),
                        "crm_before": survivor.as_dict(),
                        "name_similarity": round(name_similarity(survivor.name, loc.name), 3),
                    },
                    ops,
                )

        # Same physical facility represented multiple times: retain survivor.
        for loser in candidates:
            if loser.id == survivor.id:
                continue
            # Do not collapse an account carrying the special billing-history + AR case.
            if loser.lifetime_revenue > 0 and loser.outstanding_ar > 0:
                continue
            ops = [{
                "op": "update",
                "account_id": loser.id,
                "payload": {
                    "duplicate_of_account": survivor.id,
                    "status": "Inactive",
                    "note": f"Duplicate physical facility record; surviving account {survivor.id}.",
                },
            }]
            generated += store.add_proposal(
                "DUPLICATE_ACCOUNT", key, loser.id,
                f"Mark duplicate inactive: {loser.name}",
                {
                    "website": loc.as_dict(),
                    "losing_account": loser.as_dict(),
                    "surviving_account": survivor.as_dict(),
                    "reason": "Same normalized street/city/state/ZIP.",
                },
                ops,
            )

    # Bellhaven children that no longer correspond to any live Bellhaven website location.
    bellhaven_children = [a for a in accounts if a.parent_id == parent.id]
    for old in bellhaven_children:
        if old.id in matched_or_related_ids:
            continue

        old_key = _acct_key(old)
        same_address_other_owner = [
            a for a in by_addr.get(old_key, [])
            if a.id != old.id and a.parent_id and a.parent_id != parent.id and a.status != "Inactive"
        ]

        if same_address_other_owner:
            replacement = max(same_address_other_owner, key=lambda a: (a.status == "Active", a.id))
            if old.lifetime_revenue > 0 and old.outstanding_ar > 0:
                ops = [{
                    "op": "update",
                    "account_id": old.id,
                    "payload": {"chow_current_account": replacement.id},
                }]
                generated += store.add_proposal(
                    "CHOW_LINK_EXISTING", old_key, old.id,
                    f"Link historical Bellhaven account to current owner account: {old.name}",
                    {
                        "old_account": old.as_dict(),
                        "current_account": replacement.as_dict(),
                        "reason": "No longer on Bellhaven website; same physical address exists under another parent. Billing SOP preserves old record.",
                    },
                    ops,
                )
            else:
                ops = [{
                    "op": "update",
                    "account_id": old.id,
                    "payload": {
                        "duplicate_of_account": replacement.id,
                        "status": "Inactive",
                        "note": f"No longer listed by Bellhaven; same physical site exists as account {replacement.id}.",
                    },
                }]
                generated += store.add_proposal(
                    "FORMER_BELLHAVEN_DUPLICATE", old_key, old.id,
                    f"Deactivate former Bellhaven copy: {old.name}",
                    {"old_account": old.as_dict(), "current_account": replacement.as_dict()},
                    ops,
                )
        else:
            ops = [{
                "op": "update",
                "account_id": old.id,
                "payload": {
                    "status": "Needs Review",
                    "note": "Not present on current Bellhaven website; ownership/closure should be verified before deactivation.",
                },
            }]
            generated += store.add_proposal(
                "STALE_BELLHAVEN_NEEDS_REVIEW", old_key, old.id,
                f"Bellhaven child no longer on website: {old.name}",
                {
                    "crm_before": old.as_dict(),
                    "reason": "Website absence is evidence of staleness, but not enough by itself to prove closure or the new owner.",
                },
                ops,
            )

    return generated
