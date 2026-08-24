from src.normalize import address_key, canonical_web_care, norm_name


def test_address_variants_match():
    assert address_key("805 Colegate Drive", "Marietta", "OH", "45750") == \
           address_key("805 Colegate Dr", "Marietta", "OH", "45750")


def test_directional_and_street_variants():
    assert address_key("1250 Northwest Franklin Street", "Chesterton", "IN", "46304") == \
           address_key("1250 NW Franklin St", "Chesterton", "IN", "46304")


def test_name_cosmetics():
    assert norm_name("Bellhaven Health Care Center") == norm_name("Bellhaven Healthcare Centre")


def test_care_mapping():
    assert canonical_web_care(("Short-Term Rehabilitation & Nursing",)) == {"Skilled Nursing"}
    assert canonical_web_care(("Memory Support",)) == {"Memory Care"}
