from src.models import CRMAccount


def account(revenue, ar):
    return CRMAccount(
        id="1", name="X", parent_id="old", status="Active", care_type=None,
        billing_street="1 Main St", billing_city="X", billing_state="OH", billing_zip="00000",
        lifetime_revenue=revenue, outstanding_ar=ar
    )


def requires_chow(a):
    return a.lifetime_revenue > 0 and a.outstanding_ar > 0


def test_sop_requires_both_revenue_and_open_ar():
    assert requires_chow(account(100, 5))
    assert not requires_chow(account(100, 0))
    assert not requires_chow(account(0, 5))
