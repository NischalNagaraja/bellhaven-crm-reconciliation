from src.state import StateStore


def test_decided_proposal_is_not_recreated(tmp_path):
    db = tmp_path / "state.db"
    store = StateStore(str(db))
    ops = [{"op": "update", "account_id": "1", "payload": {"name": "X"}}]

    assert store.add_proposal("UPDATE", "abc", "1", "test", {}, ops) is True
    fp = store.list_proposals()[0]["fingerprint"]
    store.reject(fp)

    assert store.add_proposal("UPDATE", "abc", "1", "test", {"new": "evidence"}, ops) is False
    assert store.get(fp)["status"] == "rejected"
