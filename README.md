# Bellhaven CRM Reconciliation

A small human-in-the-loop reconciliation system for the Bellhaven Senior Living assessment.

## What it does

1. Scrapes Bellhaven community detail pages.
2. Pulls the full CRM account universe.
3. Matches physical facilities primarily by normalized address, then uses name/care/geography as supporting evidence.
4. Generates reviewable proposals:
   - rename/rebrand
   - direct re-parent
   - create missing account
   - duplicate cleanup
   - stale Bellhaven child → Needs Review
   - CHOW create/link workflow when billing history + outstanding AR blocks re-parenting
5. Stores proposal decisions in SQLite.
6. Applies CRM mutations only after a reviewer clicks **Approve & Apply** in Streamlit.
7. Safe daily reruns: identical approved/rejected proposals are fingerprinted and not re-created.

## Important scraper choice

Do **not** scrape only `/communities`.

The assessment currently has an intentional-looking inconsistency:
- the directory reports 34 communities,
- the homepage says Bellhaven serves 35 and links the newly added Findlay location.

The scraper crawls community-detail links from:
- `/`
- `/communities` and all `Next` pages

Then it deduplicates physical locations.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
```

Put the assessment token in `.env`:

```text
CRM_API_TOKEN=...
```

Never commit `.env` or the token to the public repo.

## First verify the API shape

Open the Swagger UI and confirm:
- list accounts: `GET /accounts`
- create account: `POST /accounts`
- get account: `GET /accounts/{id}`
- update account: normally `PATCH /accounts/{id}`

Also confirm the JSON field names. This code expects:
`id`, `name`, `parent_id`, `status`, `care_type`, `billing_street`,
`billing_city`, `billing_state`, `billing_zip`, `lifetime_revenue`,
`outstanding_ar`, `duplicate_of_account`, `chow_current_account`, `note`.

If the update verb differs, change `CRM_UPDATE_METHOD` in `.env`.
If field names differ, adjust only `src/crm.py::_to_account` and payload mapping.

## Run the planner

```bash
python -m src.pipeline plan
```

Expected sanity checks for this sandbox:
- at least **35 website facilities** when homepage + directory are combined
- roughly **121 CRM accounts**

The command only reads the website/CRM and writes proposals to local SQLite.
It does **not** mutate CRM data.

## Review app

```bash
streamlit run app.py
```

For every pending proposal the reviewer sees:
- website evidence
- CRM before-state
- reason/classification
- exact API operation payload(s)

**Approve & Apply** writes to the CRM.
**Reject** records the decision locally and prevents the same unchanged proposal from reappearing.

## Billing / CHOW SOP

If an account must move to another parent:

```text
lifetime_revenue > 0 AND outstanding_ar > 0
```

then do not re-parent the old account.

Instead:
1. preserve the old account and parent,
2. ensure a new/current account exists under the correct parent,
3. set `old.chow_current_account = new.id`.

The apply layer persists the created account ID before the second operation, making retries safer.

## Matching strategy

Evidence priority:

1. exact normalized street + city + state + ZIP
2. same city/state/ZIP + very high name similarity
3. care taxonomy as corroboration, not identity

Name alone is never enough. This protects against the assessment's same-name/different-city decoys.

Website-to-CRM care mapping:
- Short-Term Rehabilitation & Nursing → Skilled Nursing
- Memory Support → Memory Care
- Assisted Living → Assisted Living

A website location can have multiple offerings, while the CRM has one `care_type`, so multi-offering sites are not blindly overwritten.

## Daily schedule

`cron.example` runs **planning only** once per day. Approval remains human-in-the-loop.

Production architecture would use a persistent hosted DB and scheduler, but that is unnecessary for this assessment.

## Tests

```bash
pytest -q
```

Covers address normalization, website care mapping, proposal idempotency, and the CHOW condition.

## Demo flow

1. Show scraper discovery and explain why homepage discovery catches Findlay.
2. Run `python -m src.pipeline plan`.
3. Show proposal counts.
4. Open Streamlit and inspect one normal update, one duplicate, and one CHOW case.
5. Approve a safe example live.
6. Re-run planner and show that the decision does not return.
7. Make the requested small code change during the interview.
