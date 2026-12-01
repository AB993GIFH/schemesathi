"""Eligibility evaluation for SchemeSathi.

Pure functions only: no Flask, no file or network access, nothing stored.

Key rule: information the user did not give is UNKNOWN. It is never treated
as a match, and never treated as the number 0.

Results are preliminary. Only the responsible government authority can
decide whether someone is actually eligible.

Department, links and verification status are NOT produced here. They come
from scheme_catalog.verification_info(), so a record cannot claim to be
verified without passing the catalog's checks.
"""

import math

STATUS_ELIGIBLE = "potentially_eligible"
STATUS_NEEDS_INFO = "possibly_eligible_more_info"
STATUS_INELIGIBLE = "potentially_ineligible"
STATUS_UNDETERMINED = "cannot_be_determined"

STATUS_LABELS = {
    STATUS_ELIGIBLE: "Potentially eligible",
    STATUS_NEEDS_INFO: "Possibly eligible \u2014 additional information needed",
    STATUS_INELIGIBLE: "Potentially ineligible",
    STATUS_UNDETERMINED: "Eligibility cannot be determined",
}

# Display order: best news first.
STATUS_ORDER = [
    STATUS_ELIGIBLE,
    STATUS_NEEDS_INFO,
    STATUS_UNDETERMINED,
    STATUS_INELIGIBLE,
]

DISCLAIMER = (
    "These are preliminary matches, not an official decision. Eligibility "
    "depends on each scheme's official rules and on verification by the "
    "responsible authority. Please confirm on the official website before "
    "applying."
)

MAX_AGE = 120
MAX_INCOME = 10 ** 10
MAX_TEXT = 40
KNOWN_GENDERS = ("male", "female")

MATCH = "match"
MISMATCH = "mismatch"
UNKNOWN = "unknown"


class ProfileError(ValueError):
    """Raised when user input is invalid. `errors` maps field -> message."""

    def __init__(self, errors):
        super().__init__("; ".join(errors.values()))
        self.errors = errors


def _blank(value):
    return value is None or (isinstance(value, str) and not value.strip())


def parse_profile(raw):
    """Validate raw input (a dict or request.args) into a clean profile.

    Only fields that were actually provided appear in the result, so a
    missing field stays missing. Raises ProfileError for invalid values.
    """
    raw = raw if hasattr(raw, "get") else {}
    profile = {}
    errors = {}

    age = raw.get("age")
    if not _blank(age):
        try:
            if isinstance(age, bool) or isinstance(age, float):
                raise ValueError
            value = int(str(age).strip())
            if not 0 <= value <= MAX_AGE:
                raise ValueError
            profile["age"] = value
        except (TypeError, ValueError):
            errors["age"] = "Age must be a whole number from 0 to %d." % MAX_AGE

    income = raw.get("income")
    if not _blank(income):
        try:
            if isinstance(income, bool):
                raise ValueError
            value = float(str(income).strip())
            if not math.isfinite(value) or not 0 <= value <= MAX_INCOME:
                raise ValueError
            profile["income"] = value
        except (TypeError, ValueError):
            errors["income"] = "Income must be a number that is not negative."

    occupation = raw.get("occupation")
    if not _blank(occupation):
        if isinstance(occupation, str) and len(occupation.strip()) <= MAX_TEXT:
            profile["occupation"] = occupation.strip().lower()
        else:
            errors["occupation"] = "Occupation is not valid."

    gender = raw.get("gender")
    if not _blank(gender):
        if isinstance(gender, str) and len(gender.strip()) <= MAX_TEXT:
            # Only male/female can be matched. "other", "prefer not to say"
            # and anything else stay unknown instead of excluding the person.
            value = gender.strip().lower()
            if value in KNOWN_GENDERS:
                profile["gender"] = value
        else:
            errors["gender"] = "Gender is not valid."

    if errors:
        raise ProfileError(errors)
    return profile


def _num(value):
    """Return value as a number, or None if it is missing or malformed."""
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _fmt(number):
    return str(int(number)) if float(number).is_integer() else str(number)


def _age_criterion(scheme, profile, issues):
    low_raw, high_raw = scheme.get("min_age"), scheme.get("max_age")
    low, high = _num(low_raw), _num(high_raw)
    if (low_raw is not None and low is None) or (high_raw is not None and high is None):
        issues.append("age range in the scheme data is not valid")
        return {"criterion": "age", "outcome": UNKNOWN,
                "requirement": "Age rule could not be read from the scheme data"}
    if low is None and high is None:
        return None
    if low is not None and high is not None:
        requirement = "Age %s to %s" % (_fmt(low), _fmt(high))
    elif low is not None:
        requirement = "Age %s or above" % _fmt(low)
    else:
        requirement = "Age %s or below" % _fmt(high)
    result = {"criterion": "age", "requirement": requirement}
    age = profile.get("age")
    if age is None:
        result["outcome"] = UNKNOWN
    elif low is not None and age < low:
        result["outcome"] = MISMATCH
        result["reason"] = "Entered age %d is below the minimum of %s" % (age, _fmt(low))
    elif high is not None and age > high:
        result["outcome"] = MISMATCH
        result["reason"] = "Entered age %d is above the maximum of %s" % (age, _fmt(high))
    else:
        result["outcome"] = MATCH
    return result


def _income_criterion(scheme, profile, issues):
    cap_raw = scheme.get("max_income")
    if cap_raw is None:
        return None
    cap = _num(cap_raw)
    if cap is None:
        issues.append("income limit in the scheme data is not valid")
        return {"criterion": "income", "outcome": UNKNOWN,
                "requirement": "Income rule could not be read from the scheme data"}
    result = {"criterion": "income",
              "requirement": "Annual income up to \u20b9%s" % _fmt(cap)}
    income = profile.get("income")
    if income is None:
        result["outcome"] = UNKNOWN
    elif income > cap:
        result["outcome"] = MISMATCH
        result["reason"] = "Entered income is above the limit of \u20b9%s" % _fmt(cap)
    else:
        result["outcome"] = MATCH
    return result


def _occupation_criterion(scheme, profile, issues):
    allowed = scheme.get("occupations")
    if allowed is None:
        return None
    if not isinstance(allowed, list) or not all(isinstance(x, str) for x in allowed):
        issues.append("occupation list in the scheme data is not valid")
        return {"criterion": "occupation", "outcome": UNKNOWN,
                "requirement": "Occupation rule could not be read from the scheme data"}
    allowed = [x.strip().lower() for x in allowed]
    if not allowed or "any" in allowed:
        return None
    result = {"criterion": "occupation",
              "requirement": "Occupation: " + ", ".join(allowed)}
    occupation = profile.get("occupation")
    if occupation is None:
        result["outcome"] = UNKNOWN
    elif occupation in allowed:
        result["outcome"] = MATCH
    else:
        result["outcome"] = MISMATCH
        result["reason"] = "Entered occupation is not one of: " + ", ".join(allowed)
    return result


def _gender_criterion(scheme, profile, issues):
    required = scheme.get("gender")
    if required is None:
        return None
    if not isinstance(required, str):
        issues.append("gender rule in the scheme data is not valid")
        return {"criterion": "gender", "outcome": UNKNOWN,
                "requirement": "Gender rule could not be read from the scheme data"}
    required = required.strip().lower()
    if required in ("", "any"):
        return None
    result = {"criterion": "gender", "requirement": "Gender: " + required}
    gender = profile.get("gender")
    if gender is None:
        result["outcome"] = UNKNOWN
    elif gender == required:
        result["outcome"] = MATCH
    else:
        result["outcome"] = MISMATCH
        result["reason"] = "This scheme is for: " + required
    return result


def evaluate_scheme(scheme, profile):
    """Evaluate one scheme against a profile from parse_profile()."""
    issues = []
    criteria = [
        c for c in (
            _age_criterion(scheme, profile, issues),
            _income_criterion(scheme, profile, issues),
            _occupation_criterion(scheme, profile, issues),
            _gender_criterion(scheme, profile, issues),
        ) if c
    ]
    satisfied = [c for c in criteria if c["outcome"] == MATCH]
    unknown = [c for c in criteria if c["outcome"] == UNKNOWN]
    mismatches = [c for c in criteria if c["outcome"] == MISMATCH]

    if mismatches:
        status = STATUS_INELIGIBLE
    elif not criteria or not satisfied:
        # Nothing recorded to check, or nothing we could actually confirm.
        status = STATUS_UNDETERMINED
    elif unknown:
        status = STATUS_NEEDS_INFO
    else:
        status = STATUS_ELIGIBLE

    return {
        "id": scheme.get("id"),
        "name": scheme.get("name"),
        "summary": scheme.get("summary"),
        "status": status,
        "status_label": STATUS_LABELS[status],
        "satisfied": satisfied,
        "unknown": unknown,
        "mismatches": mismatches,
        "data_issues": issues,
    }


def evaluate_all(schemes, profile):
    """Evaluate every scheme; results are ordered best status first."""
    results = [evaluate_scheme(s, profile) for s in schemes if isinstance(s, dict)]
    results.sort(key=lambda r: (STATUS_ORDER.index(r["status"]), str(r["name"] or "")))
    return results
