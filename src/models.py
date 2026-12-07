"""Data models and input normalization for US Startup Funding & Corporate Triggers Radar."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

SUPPORTED_SOURCES: Tuple[str, ...] = ("sec_form_d", "sec_form_8k")

SOURCE_LABELS: Dict[str, str] = {
    "sec_form_d": "SEC EDGAR Form D (Private Placements & Startup Funding)",
    "sec_form_8k": "SEC EDGAR Form 8-K (Corporate Events & Triggers)",
}


def _clean_string_list(value: Any) -> Tuple[str, ...]:
    """Normalize a list or comma-separated string into unique stripped strings."""
    if value is None:
        return ()
    items: Iterable[Any]
    if isinstance(value, str):
        items = value.split(",")
    elif isinstance(value, (list, tuple, set)):
        items = value
    else:
        return ()
    seen = set()
    cleaned: List[str] = []
    for raw in items:
        text = str(raw).strip()
        if not text:
            continue
        key = text.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(text)
    return tuple(cleaned)


def _clamp_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def _parse_bool(value: Any, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "y", "on"):
        return True
    if text in ("0", "false", "no", "n", "off"):
        return False
    return default


def parse_optional_budget_usd(value: Any) -> Optional[float]:
    """Parse an optional budget limit in USD safely.

    Returns ``None`` when unlimited, empty, non-finite (e.g., ``float('inf')``
    from Apify Unlimited budget runs), or non-positive.
    """
    if value is None or value == "":
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(parsed) or parsed <= 0.0:
        return None
    return parsed


@dataclass(frozen=True)
class RadarConfig:
    """Normalized execution configuration for SEC EDGAR Form D & 8-K radar scans."""

    query: str = ""
    keywords: Tuple[str, ...] = ()
    sources: Tuple[str, ...] = SUPPORTED_SOURCES
    states: Tuple[str, ...] = ()
    industries: Tuple[str, ...] = ()
    item_codes_8k: Tuple[str, ...] = ()
    min_funding_usd: float = 0.0
    exclude_pooled_funds: bool = False
    include_amendments: bool = False
    enrich_details: bool = True
    lookback_days: int = 7
    max_pages_per_source: int = 1
    max_enrichments: int = 25
    max_output_items: int = 20
    user_agent: Optional[str] = None
    max_budget_usd: Optional[float] = None
    timeout_seconds: float = 20.0

    @property
    def search_terms(self) -> Tuple[str, ...]:
        """Deduplicated search terms combining query and keywords."""
        terms: List[str] = []
        seen = set()
        if self.query.strip():
            q = self.query.strip()
            seen.add(q.lower())
            terms.append(q)
        for kw in self.keywords:
            k = kw.strip()
            if k and k.lower() not in seen:
                seen.add(k.lower())
                terms.append(k)
        return tuple(terms)

    @classmethod
    def from_input(
        cls,
        raw: Optional[Mapping[str, Any]] = None,
        env_max_charge_usd: Optional[str] = None,
        env_user_agent: Optional[str] = None,
    ) -> "RadarConfig":
        """Build a validated RadarConfig from Apify camelCase or CLI snake_case dict."""
        data: Mapping[str, Any] = raw or {}

        query = str(data.get("query") or "").strip()
        keywords = _clean_string_list(data.get("keywords"))

        raw_sources = _clean_string_list(data.get("sources"))
        if raw_sources:
            sources = tuple(
                s.lower() for s in raw_sources if s.lower() in SUPPORTED_SOURCES
            )
            if not sources:
                sources = SUPPORTED_SOURCES
        else:
            sources = SUPPORTED_SOURCES

        states = _clean_string_list(data.get("states"))
        industries = _clean_string_list(data.get("industries"))
        item_codes_8k = _clean_string_list(
            data.get("itemCodes8k", data.get("item_codes_8k"))
        )

        raw_min_funding = data.get(
            "minFundingUsd",
            data.get("min_funding_usd", data.get("minOfferingUsd", 0)),
        )
        try:
            min_funding_usd = float(raw_min_funding)
            if not math.isfinite(min_funding_usd) or min_funding_usd < 0.0:
                min_funding_usd = 0.0
        except (TypeError, ValueError):
            min_funding_usd = 0.0

        exclude_pooled_funds = _parse_bool(
            data.get("excludePooledFunds", data.get("exclude_pooled_funds")),
            default=False,
        )
        include_amendments = _parse_bool(
            data.get("includeAmendments", data.get("include_amendments")),
            default=False,
        )
        enrich_details = _parse_bool(
            data.get("enrichDetails", data.get("enrich_details")),
            default=True,
        )

        lookback_days = _clamp_int(
            data.get("lookbackDays", data.get("lookback_days", 7)),
            default=7,
            minimum=1,
            maximum=90,
        )
        max_pages_per_source = _clamp_int(
            data.get("maxPagesPerSource", data.get("max_pages_per_source", 1)),
            default=1,
            minimum=1,
            maximum=5,
        )
        max_enrichments = _clamp_int(
            data.get("maxEnrichments", data.get("max_enrichments", 25)),
            default=25,
            minimum=1,
            maximum=100,
        )
        max_output_items = _clamp_int(
            data.get("maxOutputItems", data.get("max_output_items", 20)),
            default=20,
            minimum=1,
            maximum=200,
        )

        raw_ua = data.get("userAgent", data.get("user_agent")) or env_user_agent or ""
        user_agent = str(raw_ua).replace("\r", " ").replace("\n", " ").strip() or None

        explicit_usd = parse_optional_budget_usd(
            data.get("maxBudgetUsd", data.get("max_budget_usd"))
        )
        if explicit_usd is None:
            raw_cents = data.get("maxBudgetCents", data.get("max_budget_cents"))
            try:
                cents_val = int(raw_cents) if raw_cents is not None else 0
            except (TypeError, ValueError):
                cents_val = 0
            if cents_val > 0:
                explicit_usd = cents_val / 100.0

        env_usd = parse_optional_budget_usd(env_max_charge_usd)
        if explicit_usd is not None and env_usd is not None:
            max_budget_usd: Optional[float] = min(explicit_usd, env_usd)
        elif explicit_usd is not None:
            max_budget_usd = explicit_usd
        else:
            max_budget_usd = env_usd

        raw_timeout = data.get("timeoutSeconds", data.get("timeout_seconds", 20.0))
        try:
            timeout_seconds = float(raw_timeout)
            if not math.isfinite(timeout_seconds):
                timeout_seconds = 20.0
        except (TypeError, ValueError):
            timeout_seconds = 20.0
        timeout_seconds = max(3.0, min(60.0, timeout_seconds))

        return cls(
            query=query,
            keywords=keywords,
            sources=sources,
            states=states,
            industries=industries,
            item_codes_8k=item_codes_8k,
            min_funding_usd=min_funding_usd,
            exclude_pooled_funds=exclude_pooled_funds,
            include_amendments=include_amendments,
            enrich_details=enrich_details,
            lookback_days=lookback_days,
            max_pages_per_source=max_pages_per_source,
            max_enrichments=max_enrichments,
            max_output_items=max_output_items,
            user_agent=user_agent,
            max_budget_usd=max_budget_usd,
            timeout_seconds=timeout_seconds,
        )


@dataclass
class CorporateSignal:
    """Normalized, zero-PII entity-level Form D funding or Form 8-K corporate trigger."""

    source: str
    source_name: str
    signal_id: str
    accession_number: str
    cik: str
    form_type: str
    company_name: str
    tickers: List[str] = field(default_factory=list)
    exchanges: List[str] = field(default_factory=list)
    entity_type: str = ""
    entity_category: str = "corporate_issuer"
    is_pooled_fund: bool = False
    state: str = ""
    city: str = ""
    jurisdiction_of_inc: str = ""
    industry: str = ""
    sic_code: str = ""
    revenue_range: str = ""
    year_of_inc: Optional[int] = None
    filing_date: Optional[str] = None
    report_date: Optional[str] = None
    first_sale_date: Optional[str] = None
    is_amendment: bool = False
    total_offering_usd: Optional[float] = None
    amount_sold_usd: Optional[float] = None
    amount_remaining_usd: Optional[float] = None
    min_investment_usd: Optional[float] = None
    investor_count: Optional[int] = None
    securities_offered: List[str] = field(default_factory=list)
    exemptions: List[str] = field(default_factory=list)
    round_stage_hint: str = ""
    item_codes: List[str] = field(default_factory=list)
    item_descriptions: List[str] = field(default_factory=list)
    trigger_categories: List[str] = field(default_factory=list)
    website: str = ""
    summary: str = ""
    matched_keywords: List[str] = field(default_factory=list)
    signal_tier: str = "standard"
    priority_score: float = 0.0
    filing_url: str = ""
    submissions_url: str = ""
    enriched: bool = False
    dedup_key: str = ""
    _primary_doc_name: str = field(default="", repr=False, compare=False)
    _search_corpus: str = field(default="", repr=False, compare=False)

    def to_dict(self) -> Dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if not k.startswith("_")}


@dataclass
class SourceExecutionStat:
    """Per-source execution telemetry."""

    source: str
    source_name: str
    status: str
    pages_fetched: int = 0
    raw_filings_scanned: int = 0
    details_enriched: int = 0
    matched_signals: int = 0
    error: Optional[str] = None
    duration_ms: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RadarRunResult:
    """Complete output of a US Startup Funding & Corporate Triggers Radar run."""

    run_timestamp: str
    query_summary: Dict[str, Any]
    total_scanned: int
    total_enriched: int
    total_matched_before_dedup: int
    duplicates_removed: int
    total_returned: int
    budget_stopped: bool
    source_stats: List[SourceExecutionStat]
    billing: Dict[str, Any]
    signals: List[CorporateSignal]
    markdown_brief: str

    def to_summary_dict(self) -> Dict[str, Any]:
        return {
            "run_timestamp": self.run_timestamp,
            "query_summary": self.query_summary,
            "total_scanned": self.total_scanned,
            "total_enriched": self.total_enriched,
            "total_matched_before_dedup": self.total_matched_before_dedup,
            "duplicates_removed": self.duplicates_removed,
            "total_returned": self.total_returned,
            "budget_stopped": self.budget_stopped,
            "source_stats": [s.to_dict() for s in self.source_stats],
            "billing": self.billing,
            "signals": [s.to_dict() for s in self.signals],
        }
