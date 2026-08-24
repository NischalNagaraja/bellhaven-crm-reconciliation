from __future__ import annotations

import re
import unicodedata
from rapidfuzz.fuzz import ratio


_SUFFIXES = {
    "street": "st", "st.": "st",
    "road": "rd", "rd.": "rd",
    "drive": "dr", "dr.": "dr",
    "lane": "ln", "ln.": "ln",
    "avenue": "ave", "ave.": "ave",
    "boulevard": "blvd", "blvd.": "blvd",
    "highway": "hwy", "hwy.": "hwy",
    "parkway": "pkwy", "pkwy.": "pkwy",
    "court": "ct", "ct.": "ct",
    "circle": "cir", "cir.": "cir",
    "place": "pl", "pl.": "pl",
    "northwest": "nw", "n.w.": "nw",
    "northeast": "ne", "n.e.": "ne",
    "southwest": "sw", "s.w.": "sw",
    "southeast": "se", "s.e.": "se",
    "north": "n", "south": "s", "east": "e", "west": "w",
    "pike": "pike", "pk": "pike",
}


def _ascii(value: str | None) -> str:
    if not value:
        return ""
    return unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()


def norm_text(value: str | None) -> str:
    s = _ascii(value).lower().strip()
    s = s.replace("&", " and ")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def norm_name(value: str | None) -> str:
    s = norm_text(value)
    # Normalize cosmetic variants while preserving real rebrands.
    s = re.sub(r"\bcentre\b", "center", s)
    s = re.sub(r"\bhealth care\b", "healthcare", s)
    s = re.sub(r"\brehab\b", "rehabilitation", s)
    return re.sub(r"\s+", " ", s).strip()


def norm_street(value: str | None) -> str:
    tokens = norm_text(value).split()
    out = [_SUFFIXES.get(t, t) for t in tokens]
    return " ".join(out)


def address_key(street: str | None, city: str | None, state: str | None, zip_code: str | None) -> str:
    return "|".join([
        norm_street(street),
        norm_text(city),
        norm_text(state),
        re.sub(r"\D", "", zip_code or "")[:5],
    ])


def name_similarity(a: str | None, b: str | None) -> float:
    return ratio(norm_name(a), norm_name(b)) / 100.0


def canonical_web_care(offerings: tuple[str, ...] | list[str]) -> set[str]:
    out: set[str] = set()
    for offering in offerings:
        s = norm_text(offering)
        if "short term rehabilitation" in s or "nursing" in s:
            out.add("Skilled Nursing")
        if "memory support" in s or "memory care" in s:
            out.add("Memory Care")
        if "assisted living" in s:
            out.add("Assisted Living")
        if "independent living" in s:
            out.add("Independent Living")
    return out
