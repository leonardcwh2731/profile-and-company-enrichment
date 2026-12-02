"""Company enrichment (domain, size, location) and two-axis classification, cached.

Classification gives each company TWO separate verdicts plus an audience:
  * industry        - the market it is in (Technology, Consumer goods, ...)
  * business model  - how it sells and gets paid (Agency, DTC brand, SaaS, ...)
  * audience        - B2B or B2C
An ad agency is industry "Advertising, marketing & PR" + model "Agency"; a skincare brand is
industry "Fashion, apparel & beauty" + model "Direct-to-consumer". Mixing the two axes into one
list makes filters useless ("Agency" is not a market, "Dental" is not a model).
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Tuple

from profile_enrichment.llm import LLM, extract_json_object
from profile_enrichment.text import clean_domain, is_free_mail, norm

# Production taxonomy, lightly trimmed. The two lists share no value on purpose.
INDUSTRIES: Dict[str, str] = {
    "advertising_marketing": "Advertising, marketing & PR",
    "media_entertainment": "Media, film & entertainment",
    "software_tech": "Technology",
    "financial_services": "Banking, finance & insurance",
    "retail_ecommerce": "Retail",
    "consumer_goods": "Consumer products & CPG",
    "food_beverage": "Food & beverage",
    "fashion_beauty": "Fashion, apparel & beauty",
    "health_medical": "Health & medical",
    "real_estate_construction": "Real estate & construction",
    "education": "Education",
    "nonprofit": "Non-profit & foundations",
    "professional_services": "Business & professional services",
    "legal": "Legal",
    "hospitality_travel": "Hospitality, travel & events",
    "manufacturing_industrial": "Manufacturing & industrial",
    "transport_automotive": "Automotive, transport & logistics",
    "energy_environment": "Energy, climate & environment",
    "other": "Other / unknown",
}
BUSINESS_MODELS: Dict[str, str] = {
    "agency": "Agency",
    "dtc": "Direct-to-consumer",
    "marketplace": "Marketplace / platform",
    "local_business": "Local business & practice",
    "government": "Government",
    "software": "Software business",
    "saas": "SaaS",
    "manufacturer": "Manufacturer / wholesale",
    "services_firm": "Services firm",
    "institution": "Large institution",
    "other": "Other / unknown",
}
AUDIENCES = ("B2B", "B2C")

# Example size bands for display and filtering (invented for this repo).
_STAFF_BANDS: Tuple[Tuple[int, str], ...] = (
    (10, "1-10"), (50, "11-50"), (200, "51-200"), (1000, "201-1,000"),
    (5000, "1,001-5,000"),
)
_SHORTENERS = frozenset({"bit.ly", "linktr.ee", "lnkd.in", "t.co", "goo.gl", "tinyurl.com"})

PROMPT_VERSION = "v1"
# example prompt, simplified
SYSTEM_PROMPT = (
    "Classify each company on two SEPARATE axes and one audience flag.\n"
    "INDUSTRY = the market it is in. One of: " + ", ".join(INDUSTRIES) + ".\n"
    "MODEL = how it sells and gets paid. One of: " + ", ".join(BUSINESS_MODELS) + ".\n"
    "AUDIENCE = B2B or B2C.\n"
    "Judge from the description first; the name and domain are weak hints. "
    "If the evidence is thin, answer 'other' and null rather than guess.\n"
    'Return only JSON: {"items":[{"i":int,"industry":slug,"model":slug,'
    '"audience":"B2B"|"B2C"|null}]}'
)


@dataclass
class CompanyProfile:
    """Clean company fields from a provider record."""

    name: Optional[str]
    domain: Optional[str]
    staff_count: Optional[int]
    staff_band: Optional[str]
    industry_string: Optional[str]
    description: Optional[str]
    country: Optional[str]
    city: Optional[str]
    slug: Optional[str]

    @property
    def key(self) -> str:
        """Cache key: the domain when known, else the normalised name."""
        return self.domain or norm(self.name)


@dataclass(frozen=True)
class CompanyVerdict:
    """The classification of one company."""

    industry: str
    business_model: str
    audience: Optional[str]
    source: str  # "llm", "cache" or "thin-evidence"

    @property
    def industry_label(self) -> str:
        return INDUSTRIES.get(self.industry, INDUSTRIES["other"])

    @property
    def model_label(self) -> str:
        return BUSINESS_MODELS.get(self.business_model, BUSINESS_MODELS["other"])


def staff_band(count: Optional[int]) -> Optional[str]:
    """Bucket a headcount into a display band."""
    if not count:
        return None
    for ceiling, label in _STAFF_BANDS:
        if count <= ceiling:
            return label
    return "5,000+"


def sanitize_domain(website: Optional[str]) -> Optional[str]:
    """A usable company domain from a website field, or None for shorteners/free mail."""
    d = clean_domain(website)
    if not d or d in _SHORTENERS or is_free_mail(d):
        return None
    return d


def map_company(raw: Optional[dict]) -> Optional[CompanyProfile]:
    """Map a provider company record to a CompanyProfile. None in, None out."""
    if not raw:
        return None
    hq = raw.get("headquarter") or raw.get("headquarters") or {}
    staff = raw.get("staffCount") or raw.get("employeeCount")
    try:
        staff_n = int(staff) if staff else None
    except (TypeError, ValueError):
        staff_n = None
    return CompanyProfile(
        name=raw.get("name") or None,
        domain=sanitize_domain(raw.get("website")),
        staff_count=staff_n,
        staff_band=staff_band(staff_n),
        industry_string=raw.get("industry") or None,
        description=(raw.get("description") or "").strip() or None,
        country=hq.get("country") or None,
        city=hq.get("city") or None,
        slug=raw.get("universalName") or raw.get("username") or None,
    )


class VerdictCache:
    """SQLite cache of company verdicts. Use ':memory:' for tests and the demo."""

    def __init__(self, path: str = ":memory:") -> None:
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS company_verdicts ("
            "key TEXT, prompt_version TEXT, industry TEXT, business_model TEXT, "
            "audience TEXT, classified_at TEXT, PRIMARY KEY (key, prompt_version))"
        )

    def get(self, key: str) -> Optional[CompanyVerdict]:
        row = self._db.execute(
            "SELECT industry, business_model, audience FROM company_verdicts "
            "WHERE key = ? AND prompt_version = ?", (key, PROMPT_VERSION),
        ).fetchone()
        return CompanyVerdict(row[0], row[1], row[2], "cache") if row else None

    def put(self, key: str, verdict: CompanyVerdict) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO company_verdicts VALUES (?, ?, ?, ?, ?, ?)",
            (key, PROMPT_VERSION, verdict.industry, verdict.business_model, verdict.audience,
             datetime.now(timezone.utc).isoformat()),
        )
        self._db.commit()


def _line(i: int, c: CompanyProfile) -> str:
    desc = (c.description or "").replace("\n", " ")[:260]
    hint = f" (listed industry: {c.industry_string})" if c.industry_string else ""
    return f"{i} | {(c.name or '')[:80]} | {c.domain or ''} | {desc}{hint}"


class CompanyClassifier:
    """Classify companies once each, in batches, and cache the verdicts.

    A company with neither a description nor a domain is not sent to the model: there is
    nothing to judge, and a confident guess is worse than an honest 'other'.
    """

    def __init__(self, llm: LLM, cache: Optional[VerdictCache] = None,
                 batch_size: int = 20) -> None:
        self.llm = llm
        self.cache = cache or VerdictCache()
        self.batch_size = batch_size
        self.llm_calls = 0
        self.cache_hits = 0

    def classify(self, companies: Iterable[CompanyProfile]) -> Dict[str, CompanyVerdict]:
        """Return {company key: verdict} for every company with a key."""
        results: Dict[str, CompanyVerdict] = {}
        todo: Dict[str, CompanyProfile] = {}
        for c in companies:
            key = c.key
            if not key or key in results or key in todo:
                continue
            cached = self.cache.get(key)
            if cached:
                self.cache_hits += 1
                results[key] = cached
            elif not c.description and not c.domain:
                results[key] = CompanyVerdict("other", "other", None, "thin-evidence")
            else:
                todo[key] = c
        keys: List[str] = list(todo)
        for start in range(0, len(keys), self.batch_size):
            batch = keys[start:start + self.batch_size]
            results.update(self._classify_batch([(k, todo[k]) for k in batch]))
        return results

    def _classify_batch(self, batch: List[Tuple[str, CompanyProfile]]) -> Dict[str, CompanyVerdict]:
        user = "\n".join(_line(i, c) for i, (_, c) in enumerate(batch))
        self.llm_calls += 1
        reply = extract_json_object(self.llm.complete(SYSTEM_PROMPT, user)) or {}
        out: Dict[str, CompanyVerdict] = {}
        for item in reply.get("items") or []:
            try:
                i = int(item.get("i"))
            except (TypeError, ValueError):
                continue
            if not 0 <= i < len(batch):
                continue
            industry = item.get("industry") if item.get("industry") in INDUSTRIES else "other"
            model = item.get("model") if item.get("model") in BUSINESS_MODELS else "other"
            audience = item.get("audience") if item.get("audience") in AUDIENCES else None
            verdict = CompanyVerdict(industry, model, audience, "llm")
            key = batch[i][0]
            self.cache.put(key, verdict)
            out[key] = verdict
        return out
