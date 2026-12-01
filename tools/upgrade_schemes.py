"""Add the catalog fields to schemes.json WITHOUT changing existing values.

Run from the project folder:   python tools/upgrade_schemes.py

* Existing keys and values are never overwritten.
* Safe to run again: a second run changes nothing.
* Every record ends up "unverified" with last_verified null. Only a person
  who has checked the official pages should change that.

Where the facts below came from (found by web search on 2026-11-29):
  department / official_url / source_url were each seen on the official
  page named in source_url or on the portal itself. They have NOT been
  opened in a browser by the project owner yet.
Benefits, documents and application steps are left empty on purpose: they
must be copied from the official site, not written from memory.
"""
import copy
import json
import sys
from pathlib import Path

METADATA = {
    "pm-kisan": {
        "category": "Agriculture and Farmers",
        "state": "All India",
        "level": "central",
        "entry_type": "scheme",
        "scheme_status": "current",
        "department": "Department of Agriculture & Farmers Welfare, Ministry of Agriculture & Farmers Welfare",
        "beneficiary_groups": ["farmers"],
        "official_url": "https://pmkisan.gov.in/",
        "source_url": "https://www.nic.in/?p=4887",
        "eligibility_notes": [
            "e-KYC is mandatory for PM-KISAN registered farmers (stated on pmkisan.gov.in).",
        ],
    },
    "sukanya": {
        "category": "Women and Family Welfare",
        "state": "All India",
        "level": "central",
        "entry_type": "scheme",
        "scheme_status": "current",
        "department": None,
        "beneficiary_groups": ["girl child", "parents and guardians"],
        "official_url": None,
        "source_url": "https://static.pib.gov.in/WriteReadData/specificdocs/documents/2022/jan/doc20221207101.pdf",
        "eligibility_notes": [
            "The account is opened in the name of a girl child, by her guardian, until she attains the age of 10 years; one account per girl child (PIB).",
        ],
        "data_notes": [
            "The age range 0-10 is the girl child's age, not the applicant's. The eligibility engine currently compares it with the age the user enters.",
            "No official India Post page was found yet: department and official_url are empty on purpose.",
        ],
    },
    "apy": {
        "category": "Pension and Social Security",
        "state": "All India",
        "level": "central",
        "entry_type": "scheme",
        "scheme_status": "current",
        "department": "Pension Fund Regulatory and Development Authority (PFRDA)",
        "beneficiary_groups": ["unorganised sector workers"],
        "official_url": "https://www.pfrda.org.in/web/pfrda/schemes/atal-pension-yojana-apy",
        "source_url": "https://www.pfrda.org.in/web/pfrda/schemes/atal-pension-yojana-apy",
        "eligibility_notes": [
            "Open to Indian citizens aged 18 to 40 with a savings bank account (PFRDA).",
            "From 1 October 2022, anyone who is or has been an income-tax payer is not eligible (PFRDA).",
        ],
        "data_notes": [
            "Existing summary says 'for people who work without a pension'. Official pages describe a scheme open to eligible citizens with a savings bank account, aimed at unorganised-sector workers. Review the summary and its translations.",
            "The income-tax-payer rule is not encoded in the eligibility engine yet.",
        ],
    },
    "mudra": {
        "category": "Business and Entrepreneurship",
        "state": "All India",
        "level": "central",
        "entry_type": "scheme",
        "scheme_status": "current",
        "department": "Ministry of Finance",
        "beneficiary_groups": ["small business owners", "entrepreneurs"],
        "official_url": "https://www.mudra.org.in/",
        "source_url": "https://www.myscheme.gov.in/schemes/pmmy",
        "eligibility_notes": [
            "myScheme lists eligible borrowers as individuals, proprietary concerns, partnership firms, private and public companies and other legal forms; the lender assesses each application.",
        ],
    },
    "scholarship": {
        "category": "Education and Scholarships",
        "state": "All India",
        "level": "central",
        "entry_type": "portal",
        "scheme_status": "current",
        "department": "Portal hosted by the National Informatics Centre; scholarships are offered by different ministries",
        "beneficiary_groups": ["students"],
        "official_url": "https://scholarships.gov.in/",
        "source_url": "https://scholarships.gov.in/termsAndConditions",
        "eligibility_notes": [
            "Each scholarship on the portal has its own rules. Check the specific scholarship before applying.",
        ],
        "data_notes": [
            "The National Scholarship Portal hosts many scholarships. The age 14-40 and income 250000 rules here do not come from one official scheme. Replace this record with specific scholarships taken from official pages.",
        ],
    },
    "jandhan": {
        "category": "Financial Inclusion",
        "state": "All India",
        "level": "central",
        "entry_type": "scheme",
        "scheme_status": "current",
        "department": "Department of Financial Services, Ministry of Finance",
        "beneficiary_groups": ["people without a bank account"],
        "official_url": "https://pmjdy.gov.in/",
        "source_url": "https://static.pib.gov.in/WriteReadData/specificdocs/documents/2026/aug/doc_9716_20260827_14055201.pdf",
    },
}

SW_PDF = "https://tnsocialwelfare.tn.gov.in/sites/default/files/2025-05/SW_PERFORMANCE_BUDGET_2025_26_ENGLISH.pdf"
SW_DEPT = "Social Welfare and Women Empowerment Department, Government of Tamil Nadu"
ELECTION_NOTE = ("Tamil Nadu's government changed after the April 2026 election. "
                 "No current official page confirming this scheme's present name and rules was found.")

# Tamil Nadu records, found by web search on 2026-12-01. All are unverified and
# their status is "unconfirmed". They carry no eligibility numbers on purpose,
# so the eligibility checker reports "cannot be determined" for them.
NEW_SCHEMES = [
    {
        "id": "tn-pudhumai-penn", "name": "Pudhumai Penn Scheme",
        "summary": "Monthly financial help for girl students from government schools who go on to higher education.",
        "category": "Education and Scholarships", "state": "Tamil Nadu", "level": "state",
        "entry_type": "scheme", "scheme_status": "unconfirmed", "department": SW_DEPT,
        "beneficiary_groups": ["students", "girl students"],
        "official_url": None, "source_url": SW_PDF,
        "eligibility_notes": [
            "Officially the Moovalur Ramamirtham Ammaiyar Higher Education Assurance Scheme.",
            "Reported rule: students from Tamil Nadu who studied Std VI to XII in government or government-aided schools and are in a degree course. Confirm the exact rules on the department site.",
        ],
        "data_notes": [ELECTION_NOTE,
                       "News reports say the new government confirmed the scheme would continue.",
                       "official_url is empty: no confirmed department page for this scheme was found."],
    },
    {
        "id": "tn-tamil-pudhalvan", "name": "Tamil Pudhalvan Scheme",
        "summary": "Monthly financial help for boy students from government schools who go on to higher education.",
        "category": "Education and Scholarships", "state": "Tamil Nadu", "level": "state",
        "entry_type": "scheme", "scheme_status": "unconfirmed", "department": SW_DEPT,
        "beneficiary_groups": ["students", "boy students"],
        "official_url": "https://www.tnsocialwelfare.tn.gov.in/website-345/en/node/6710",
        "source_url": SW_PDF,
        "eligibility_notes": [
            "Reported rule: male students from Tamil Nadu who studied Std VI to XII in government or government-aided schools and are in higher education. Confirm the exact rules on the department site.",
        ],
        "data_notes": [ELECTION_NOTE,
                       "News reports say the new government confirmed the scheme would continue.",
                       "News from June 2025 says the scheme was extended to transgender persons; this is not in our records yet."],
    },
    {
        "id": "tn-magalir-urimai", "name": "Magalir Urimai Thogai",
        "summary": "Monthly financial assistance for eligible women who head their households.",
        "category": "Women and Family Welfare", "state": "Tamil Nadu", "level": "state",
        "entry_type": "scheme", "scheme_status": "unconfirmed", "department": None,
        "beneficiary_groups": ["women", "women heading households"],
        "official_url": None, "source_url": None,
        "eligibility_notes": [
            "Meant for women who head households. The scheme is being restructured, so confirm the current rules on official sources.",
        ],
        "data_notes": [
            "Earlier called Kalaignar Magalir Urimai Thogai. News reports from May 2026 say the new government is restructuring it and may change its name and amount.",
            "No official page confirming the current rules was found; no amount is recorded on purpose.",
        ],
    },
]

LIST_DEFAULTS = ("benefits", "documents", "application_steps")


def merge(schemes, metadata=METADATA):
    """Return (new_schemes, changed_ids, unknown_ids). Never overwrites."""
    result, changed, unknown = [], [], []
    for scheme in schemes:
        if not isinstance(scheme, dict):
            result.append(scheme)
            continue
        new = dict(scheme)
        meta = metadata.get(new.get("id"))
        if meta is None and new.get("id") not in {x["id"] for x in NEW_SCHEMES}:
            unknown.append(new.get("id"))
        for key, value in (meta or {}).items():
            new.setdefault(key, value)
        for key in LIST_DEFAULTS:
            new.setdefault(key, [])
        new.setdefault("last_verified", None)
        new.setdefault("verification_status", "unverified")
        if new != scheme:
            changed.append(new.get("id"))
        result.append(new)
    present = {x.get("id") for x in result if isinstance(x, dict)}
    for extra in NEW_SCHEMES:
        if extra["id"] not in present:
            record = copy.deepcopy(extra)
            for key in LIST_DEFAULTS:
                record.setdefault(key, [])
            record.setdefault("last_verified", None)
            record.setdefault("verification_status", "unverified")
            result.append(record)
            changed.append(record["id"])
    return result, changed, unknown


def main(path="schemes.json"):
    file = Path(path)
    if not file.exists():
        sys.exit("Cannot find %s. Run this from the project folder." % path)
    schemes = json.loads(file.read_text(encoding="utf-8"))
    if not isinstance(schemes, list):
        sys.exit("%s must contain a list of schemes." % path)
    result, changed, unknown = merge(schemes)
    if changed:
        file.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
    print("Updated %d record(s): %s" % (len(changed), ", ".join(map(str, changed)) or "none"))
    if unknown:
        print("No catalog data for: %s (marked unverified only)" % ", ".join(map(str, unknown)))


if __name__ == "__main__":
    main(*sys.argv[1:2])
