from __future__ import annotations

import argparse
import os

from dotenv import load_dotenv

from .crm import CRMClient
from .planner import plan
from .scraper import BellhavenScraper
from .state import StateStore


def run_plan():
    load_dotenv()
    website = os.getenv("WEBSITE_BASE_URL", "https://analyst-assessment-production.up.railway.app")
    db_path = os.getenv("STATE_DB", "data/review.db")

    scraper = BellhavenScraper(website)
    crm = CRMClient.from_env()
    store = StateStore(db_path)

    locations = scraper.scrape_all()
    accounts = crm.list_accounts()
    generated = plan(locations, accounts, store)
    store.record_run(len(locations), len(accounts), generated)

    print(f"Website locations discovered: {len(locations)}")
    print(f"CRM accounts retrieved:       {len(accounts)}")
    print(f"New proposals generated:      {generated}")
    print(f"Pending proposals total:      {len(store.list_proposals('pending'))}")

    if len(locations) < 35:
        print("WARNING: Expected at least 35 website locations based on homepage + directory evidence.")
    if len(accounts) < 121:
        print("WARNING: Expected roughly 121 CRM accounts; check API pagination.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["plan"])
    args = parser.parse_args()
    if args.command == "plan":
        run_plan()


if __name__ == "__main__":
    main()
