"""Scheme catalog for SchemeSathi: validation, de-duplication, filtering.

Pure functions; no Flask, no network access.

Trust rules
-----------
* A scheme is shown as "verified" only if it claims to be verified AND passes
  every check in `verified_gaps()` (official https links, a real verification
  date, benefits, documents, steps, department).
* A link is shown as official only if it passes `is_official_url()`.
* Nothing here proves a link is *live*; someone must open it and check.
"""

import datetime
import re
from urllib.parse import urlsplit

CATEGORIES = (
    "Education and Scholarships",
    "Agriculture and Farmers",
    "Women and Family Welfare",
    "Employment and Skill Development",
    "Business and Entrepreneurship",
    "Pension and Social Security",
    "Financial Inclusion",
    "Health and Insurance",
    "Housing",
    "Disability and Inclusion",
)

ALL_INDIA = "All India"
STATES = (
    ALL_INDIA,
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh",
    "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka",
    "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya",
    "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim",
    "Tamil Nadu", "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand",
    "West Bengal",
    "Andaman and Nicobar Islands", "Chandigarh",
    "Dadra and Nagar Haveli and Daman and Diu", "Delhi", "Jammu and Kashmir",
    "Ladakh", "Lakshadweep", "Puducherry",
)

# Short codes used by the map. Internal keys, not official abbreviations.
STATE_CODES = {
    "Andaman and Nicobar Islands": "AN", "Andhra Pradesh": "AP", "Arunachal Pradesh": "AR",
    "Assam": "AS", "Bihar": "BR", "Chandigarh": "CH", "Chhattisgarh": "CG",
    "Dadra and Nagar Haveli and Daman and Diu": "DH", "Delhi": "DL", "Goa": "GA",
    "Gujarat": "GJ", "Haryana": "HR", "Himachal Pradesh": "HP", "Jammu and Kashmir": "JK",
    "Jharkhand": "JH", "Karnataka": "KA", "Kerala": "KL", "Ladakh": "LA",
    "Lakshadweep": "LD", "Madhya Pradesh": "MP", "Maharashtra": "MH", "Manipur": "MN",
    "Meghalaya": "ML", "Mizoram": "MZ", "Nagaland": "NL", "Odisha": "OD",
    "Puducherry": "PY", "Punjab": "PB", "Rajasthan": "RJ", "Sikkim": "SK",
    "Tamil Nadu": "TN", "Telangana": "TS", "Tripura": "TR", "Uttar Pradesh": "UP",
    "Uttarakhand": "UK", "West Bengal": "WB",
}

LEVELS = ("central", "state")
SCHEME_STATUSES = ("current", "discontinued", "unconfirmed")
VERIFICATION_STATUSES = ("unverified", "verified")
ENTRY_TYPES = ("scheme", "portal")

# Hosts treated as official. Domains ending in gov.in / nic.in are Indian
# government domains. The extra hosts are official sites that are not on
# those domains; each was cited by an official page when it was added.
# The owner may edit this list.
OFFICIAL_SUFFIXES = ("gov.in", "nic.in")
OFFICIAL_EXTRA_HOSTS = (
    "pfrda.org.in",   # Pension Fund Regulatory and Development Authority
    "mudra.org.in",   # MUDRA, cited in PIB material on PM Mudra Yojana
)

ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*$")
LIST_FIELDS = ("benefits", "documents", "application_steps",
               "eligibility_notes", "data_notes", "beneficiary_groups", "districts")
# Fields a scheme needs before it may be called verified.
VERIFIED_REQUIRED_LISTS = ("benefits", "documents", "application_steps")


def _host(url):
    """Return the lower-case host of a clean https URL, or None."""
    if not isinstance(url, str) or url != url.strip() or not url:
        return None
    if any(ch.isspace() for ch in url):
        return None
    try:
        parts = urlsplit(url)
        host = parts.hostname
        port = parts.port
    except ValueError:
        return None
    if parts.scheme != "https" or not host:
        return None
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return None
    if port not in (None, 443):
        return None
    return host.lower()


def is_https_url(url):
    return _host(url) is not None


def is_official_url(url):
    """True only for a clean https URL on an official government host."""
    host = _host(url)
    if host is None:
        return False
    for domain in OFFICIAL_SUFFIXES + OFFICIAL_EXTRA_HOSTS:
        if host == domain or host.endswith("." + domain):
            return True
    return False


def _clean_list(value):
    return isinstance(value, list) and all(isinstance(x, str) and x.strip() for x in value)


def _valid_date(value, today):
    if not isinstance(value, str):
        return False
    try:
        day = datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return day <= (today or datetime.date.today())


def check_scheme(scheme, today=None):
    """Return {"errors": [...], "warnings": [...]} for one record.

    errors   -> the record is unusable (no id, name or summary).
    warnings -> the record is incomplete or has a bad optional field.
    """
    errors, warnings = [], []
    if not isinstance(scheme, dict):
        return {"errors": ["record is not an object"], "warnings": []}

    sid = scheme.get("id")
    if not isinstance(sid, str) or not ID_PATTERN.match(sid):
        errors.append("id must be lower-case letters, digits and hyphens")
    for key in ("name", "summary"):
        if not isinstance(scheme.get(key), str) or not scheme[key].strip():
            errors.append("%s is missing" % key)

    def choice(key, allowed):
        value = scheme.get(key)
        if value is None:
            warnings.append("%s is missing" % key)
        elif value not in allowed:
            warnings.append("%s is not one of the allowed values" % key)

    choice("category", CATEGORIES)
    choice("state", STATES)
    choice("level", LEVELS)
    choice("scheme_status", SCHEME_STATUSES)
    if scheme.get("entry_type") is not None and scheme["entry_type"] not in ENTRY_TYPES:
        warnings.append("entry_type is not one of the allowed values")
    if scheme.get("verification_status") not in (None,) + VERIFICATION_STATUSES:
        warnings.append("verification_status is not one of the allowed values")

    state, level = scheme.get("state"), scheme.get("level")
    if state in STATES and level in LEVELS and (state == ALL_INDIA) != (level == "central"):
        warnings.append("level and state do not agree")

    if scheme.get("districts") and state == ALL_INDIA:
        warnings.append("districts are listed but the scheme is for All India")
    if not isinstance(scheme.get("department"), (str, type(None))):
        warnings.append("department must be text")
    for key in LIST_FIELDS:
        if key in scheme and not _clean_list(scheme[key]):
            warnings.append("%s must be a list of non-empty text" % key)

    if scheme.get("official_url") is not None and not is_official_url(scheme["official_url"]):
        warnings.append("official_url is not an https link on an official government site")
    if scheme.get("source_url") is not None and not is_https_url(scheme["source_url"]):
        warnings.append("source_url is not a valid https link")
    if scheme.get("last_verified") is not None and not _valid_date(scheme["last_verified"], today):
        warnings.append("last_verified is not a valid past date (YYYY-MM-DD)")
    return {"errors": errors, "warnings": warnings}


def verified_gaps(scheme, today=None):
    """What stops this record from being shown as verified (empty = nothing)."""
    gaps = []
    if not is_official_url(scheme.get("official_url")):
        gaps.append("official_url")
    if not is_official_url(scheme.get("source_url")):
        gaps.append("source_url")
    if not _valid_date(scheme.get("last_verified"), today):
        gaps.append("last_verified")
    if scheme.get("scheme_status") != "current":
        gaps.append("scheme_status")
    if not (isinstance(scheme.get("department"), str) and scheme["department"].strip()):
        gaps.append("department")
    for key in VERIFIED_REQUIRED_LISTS:
        if not _clean_list(scheme.get(key)) or not scheme.get(key):
            gaps.append(key)
    return gaps


def effective_verification(scheme, today=None):
    """Return ("verified" | "unverified", gaps). Claiming is not enough."""
    if scheme.get("verification_status") == "verified":
        gaps = verified_gaps(scheme, today)
        return ("unverified" if gaps else "verified"), gaps
    return "unverified", []


def _name_key(name):
    return re.sub(r"[\W_]+", "", name.casefold()) if isinstance(name, str) else ""


def dedupe(schemes):
    """Drop unusable and duplicate records. Returns (kept, problems)."""
    kept, problems = [], []
    seen_ids, seen_names = set(), set()
    for index, scheme in enumerate(schemes):
        report = check_scheme(scheme)
        if report["errors"]:
            problems.append("record %d skipped: %s" % (index, "; ".join(report["errors"])))
            continue
        sid, name = scheme["id"], _name_key(scheme["name"])
        if sid in seen_ids:
            problems.append("record %d skipped: duplicate id %r" % (index, sid))
            continue
        if name in seen_names:
            problems.append("record %d skipped: duplicate name %r" % (index, scheme["name"]))
            continue
        seen_ids.add(sid)
        seen_names.add(name)
        kept.append(scheme)
    return kept, problems


def verification_info(scheme, today=None):
    """Link and verification facts that are safe to show a visitor."""
    status, _ = effective_verification(scheme, today)
    missing = [key for key in VERIFIED_REQUIRED_LISTS if not scheme.get(key)]
    if not (isinstance(scheme.get("department"), str) and scheme["department"].strip()):
        missing.append("department")
    official = scheme.get("official_url")
    if not is_official_url(official):
        official = None
        missing.append("official_url")
    return {
        "department": scheme.get("department") if isinstance(scheme.get("department"), str) else None,
        "official_url": official,
        "verification_status": status,
        # A date next to an unverified scheme would suggest it was checked.
        "last_verified": scheme.get("last_verified") if status == "verified" else None,
        "missing_details": missing,
    }


def public_view(scheme, today=None):
    """The fields the website may show. Internal data_notes are left out."""
    def text_list(key):
        value = scheme.get(key)
        return value if _clean_list(value) else []

    view = {
        "id": scheme["id"],
        "name": scheme["name"],
        "summary": scheme["summary"],
        "category": scheme.get("category"),
        "state": scheme.get("state"),
        "level": scheme.get("level"),
        "entry_type": scheme.get("entry_type") or "scheme",
        "scheme_status": scheme.get("scheme_status") or "unconfirmed",
        "beneficiary_groups": text_list("beneficiary_groups"),
        "districts": text_list("districts"),
        "eligibility_notes": text_list("eligibility_notes"),
        "benefits": text_list("benefits"),
        "documents": text_list("documents"),
        "application_steps": text_list("application_steps"),
        "source_url": scheme.get("source_url") if is_https_url(scheme.get("source_url")) else None,
    }
    view.update(verification_info(scheme, today))
    return view


def _fold(value):
    return value.casefold().strip() if isinstance(value, str) else ""


def filter_schemes(schemes, category=None, state=None, occupation=None,
                   group=None, q=None, include_central=True, district=None):
    """Filter records. All given filters must match.

    state: matches that state; with include_central also All India schemes.
    occupation: schemes that list it, or accept any occupation. A scheme
    with no occupation information is left out, not assumed to match.
    """
    category, state = _fold(category), _fold(state)
    occupation, group = _fold(occupation), _fold(group)
    district = _fold(district)
    tokens = _fold(q).split()
    result = []
    for s in schemes:
        if category and _fold(s.get("category")) != category:
            continue
        if state:
            own = _fold(s.get("state"))
            central = own == _fold(ALL_INDIA) or s.get("level") == "central"
            if own != state and not (include_central and central):
                continue
        if occupation:
            allowed = s.get("occupations")
            if not isinstance(allowed, list):
                continue
            allowed = [_fold(x) for x in allowed]
            if occupation not in allowed and "any" not in allowed:
                continue
        if district:
            # A scheme with a district list only applies there; one without
            # a list applies to the whole state (or country).
            listed = s.get("districts")
            if isinstance(listed, list) and listed and \
                    district not in [_fold(x) for x in listed if isinstance(x, str)]:
                continue
        if group and group not in [_fold(g) for g in s.get("beneficiary_groups") or []
                                   if isinstance(g, str)]:
            continue
        if tokens:
            haystack = " ".join(_fold(s.get(k)) for k in ("name", "summary", "category"))
            if not all(token in haystack for token in tokens):
                continue
        result.append(s)
    return result


def map_summary(schemes):
    """Scheme counts per state or union territory, for the map.

    A national scheme counts for every state. A state scheme counts only
    for its own state. Records without a state or level are not counted.
    """
    national_ids = {x["id"] for x in schemes
                    if x.get("level") == "central" or x.get("state") == ALL_INDIA}
    rows = []
    for name, code in sorted(STATE_CODES.items()):
        own = [x for x in schemes if x.get("state") == name and x["id"] not in national_ids]
        districts = sorted({d for x in own for d in (x.get("districts") or [])
                            if isinstance(d, str) and d.strip()})
        rows.append({"code": code, "name": name, "state_count": len(own),
                     "national_count": len(national_ids),
                     "total": len(own) + len(national_ids), "districts": districts})
    return {"national_count": len(national_ids), "states": rows}
