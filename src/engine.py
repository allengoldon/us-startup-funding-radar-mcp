"""Core orchestration, entity enrichment, deduplication, B2B lead scoring, and Markdown brief."""

from __future__ import annotations

import math
import re
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from src.billing import (
    BillingLedger,
    EVENT_ACTOR_START,
    EVENT_FILING_ENRICHED,
    EVENT_INDEX_QUERY,
)
from src.fetcher import FetchError, SafeHttpFetcher
from src.models import (
    CorporateSignal,
    RadarConfig,
    RadarRunResult,
    SOURCE_LABELS,
    SourceExecutionStat,
)
from src.sources import (
    SEC_ARCHIVE_URL_TMPL,
    build_submissions_url,
    enrich_form_d_xml,
    enrich_submissions_json,
    fetch_sec_edgar_pages,
    match_and_filter_signal,
    matches_pre_enrichment_filters,
)

_NORM_RE = re.compile(r"[^a-z0-9]+")
_HIGH_INTENT_8K_CATS = frozenset(
    {
        "ma_acquisition",
        "leadership_change",
        "material_agreement",
        "debt_financing",
        "equity_issuance",
    }
)
_FUND_NAME_HINT_RE = re.compile(
    r"\b(?:fund|l\.?p\.?|partners|ventures|capital|holdings\s+lp)\b",
    re.IGNORECASE,
)


def _enrichment_priority_key(signal: CorporateSignal, exclude_pooled_funds: bool) -> Tuple[int, int, str]:
    date_num = (
        int(signal.filing_date.replace("-", ""))
        if signal.filing_date and signal.filing_date.replace("-", "").isdigit()
        else 0
    )
    if signal.source == "sec_form_8k":
        intent_hits = len(set(signal.trigger_categories) & _HIGH_INTENT_8K_CATS)
        return (-date_num, -intent_hits, signal.accession_number)
    fund_penalty = 1 if (exclude_pooled_funds and _FUND_NAME_HINT_RE.search(signal.company_name)) else 0
    return (fund_penalty, -date_num, signal.accession_number)


def _normalize_fingerprint(text: str) -> str:
    return _NORM_RE.sub(" ", text.lower()).strip()


def compute_dedup_key(signal: CorporateSignal) -> str:
    """Compute a deterministic fingerprint to collapse duplicate filings or same-day amendments."""
    company_norm = _normalize_fingerprint(signal.company_name)[:80]
    day = signal.filing_date[:10] if signal.filing_date else ""
    return f"{signal.source}|{signal.cik}|{company_norm}|{day}"


def score_and_classify_signal(
    signal: CorporateSignal,
    search_terms: Sequence[str],
    now: datetime,
) -> CorporateSignal:
    """Compute B2B lead priority score (0-100) and signal tier (non-trading)."""
    # 1. Recency score (up to 25 pts)
    recency_pts = 10.0
    if signal.filing_date:
        try:
            f_dt = datetime.strptime(signal.filing_date[:10], "%Y-%m-%d").replace(
                tzinfo=timezone.utc
            )
            age_days = max(0, (now.date() - f_dt.date()).days)
            if age_days <= 2:
                recency_pts = 25.0
            elif age_days <= 7:
                recency_pts = 20.0
            elif age_days <= 14:
                recency_pts = 15.0
            else:
                recency_pts = 10.0
        except ValueError:
            recency_pts = 10.0

    # 2. Signal strength / funding or high-value 8-K trigger (up to 35 pts)
    if signal.source == "sec_form_d":
        best_amt = max(signal.amount_sold_usd or 0.0, signal.total_offering_usd or 0.0)
        if best_amt >= 25_000_000:
            strength_pts = 32.0
        elif best_amt >= 5_000_000:
            strength_pts = 35.0 if not signal.is_pooled_fund else 24.0
        elif best_amt >= 1_000_000:
            strength_pts = 28.0 if not signal.is_pooled_fund else 20.0
        elif best_amt > 0:
            strength_pts = 20.0
        else:
            strength_pts = 12.0
        # Operating startups rank higher than pooled funds for B2B SaaS/recruiting buyers
        if not signal.is_pooled_fund:
            strength_pts = min(35.0, strength_pts + 3.0)
    else:
        high_intent_cats = {
            "ma_acquisition",
            "leadership_change",
            "material_agreement",
            "debt_financing",
            "equity_issuance",
        }
        hits = len(set(signal.trigger_categories) & high_intent_cats)
        if hits >= 2:
            strength_pts = 34.0
        elif hits == 1:
            strength_pts = 27.0
        else:
            strength_pts = 16.0

    # 3. Keyword relevance (up to 25 pts)
    if search_terms:
        name_ind = f"{signal.company_name} {signal.industry}".lower()
        matched_cnt = len(signal.matched_keywords)
        coverage = min(1.0, matched_cnt / max(1, min(len(search_terms), 3)))
        primary_hits = sum(1 for kw in signal.matched_keywords if kw.lower() in name_ind)
        keyword_pts = min(25.0, 15.0 * coverage + min(10.0, 6.0 * primary_hits))
    else:
        keyword_pts = 15.0

    # 4. Metadata completeness & enrichment quality (up to 15 pts)
    completeness = 0.0
    if signal.enriched:
        completeness += 4.0
    if signal.industry:
        completeness += 3.0
    if signal.state:
        completeness += 2.0
    if signal.filing_url:
        completeness += 2.0
    if signal.source == "sec_form_d" and (
        signal.total_offering_usd is not None or signal.amount_sold_usd is not None
    ):
        completeness += 4.0
    elif signal.source == "sec_form_8k" and signal.item_codes:
        completeness += 4.0

    total = min(
        100.0,
        round(recency_pts + strength_pts + keyword_pts + completeness, 1),
    )
    signal.priority_score = total

    if total >= 80.0:
        signal.signal_tier = "high_intent"
    elif total >= 62.0:
        signal.signal_tier = "strong"
    elif total >= 45.0:
        signal.signal_tier = "standard"
    else:
        signal.signal_tier = "watch"

    signal.dedup_key = compute_dedup_key(signal)
    return signal


def deduplicate_signals(signals: Sequence[CorporateSignal]) -> Tuple[List[CorporateSignal], int]:
    """Deduplicate by exact (source, accession_number) and same-day entity fingerprint."""
    by_exact: Dict[Tuple[str, str], CorporateSignal] = {}
    removed = 0

    for sig in signals:
        exact_key = (sig.source, sig.accession_number)
        existing = by_exact.get(exact_key)
        if existing is None:
            by_exact[exact_key] = sig
        else:
            removed += 1
            if (sig.enriched, sig.priority_score) > (
                existing.enriched,
                existing.priority_score,
            ):
                by_exact[exact_key] = sig

    by_fp: Dict[str, CorporateSignal] = {}
    for sig in by_exact.values():
        fp = sig.dedup_key or compute_dedup_key(sig)
        existing = by_fp.get(fp)
        if existing is None:
            by_fp[fp] = sig
        else:
            removed += 1
            if (sig.priority_score, len(sig.summary)) > (
                existing.priority_score,
                len(existing.summary),
            ):
                by_fp[fp] = sig

    return list(by_fp.values()), removed


def _format_usd(amount: Optional[float]) -> str:
    if amount is None:
        return "Undisclosed"
    if amount >= 1_000_000_000:
        return f"${amount / 1_000_000_000:.2f}B"
    if amount >= 1_000_000:
        return f"${amount / 1_000_000:.2f}M"
    if amount >= 1_000:
        return f"${amount / 1_000:.1f}K"
    return f"${amount:,.0f}"


def build_markdown_brief(
    run_timestamp: str,
    config: RadarConfig,
    source_stats: Sequence[SourceExecutionStat],
    signals: Sequence[CorporateSignal],
    billing: Dict[str, Any],
    duplicates_removed: int,
) -> str:
    """Render an executive Markdown B2B sales & corporate intelligence brief."""
    lines: List[str] = [
        "# US Startup Funding (Form D) & Corporate Triggers (8-K) Radar Brief",
        "",
        f"- **Generated (UTC):** `{run_timestamp}`",
        f"- **Search Terms:** `{', '.join(config.search_terms) or 'ALL_RECENT'}`",
        f"- **Sources:** `{', '.join(config.sources)}` | **Lookback:** `{config.lookback_days}d` | **Exclude Pooled Funds:** `{config.exclude_pooled_funds}`",
        f"- **Signals Returned:** `{len(signals)}` (duplicates removed: `{duplicates_removed}`)",
        f"- **PPE Billing Summary:** `${billing.get('total_usd', 0.0):.6f} USD` (budget stopped: `{billing.get('budget_stopped', False)}`)",
        "",
        "## Source Coverage",
        "",
        "| Source | Status | Pages | Raw Scanned | Enriched | Matched | Duration (ms) |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]

    for stat in source_stats:
        err_suffix = f" ({stat.error[:60]})" if stat.error else ""
        lines.append(
            f"| {stat.source_name} | {stat.status}{err_suffix} | {stat.pages_fetched} | "
            f"{stat.raw_filings_scanned} | {stat.details_enriched} | {stat.matched_signals} | {stat.duration_ms} |"
        )

    lines.extend(["", "## Top Ranked Corporate Signals", ""])
    if not signals:
        lines.append(
            "_No matching SEC EDGAR Form D or 8-K corporate signals found for the selected filters. "
            "Try broadening keywords, increasing lookbackDays, or clearing state/industry filters._"
        )
        return "\n".join(lines) + "\n"

    lines.extend(
        [
            "| # | Score | Tier | Form | Entity | State | Industry | Amount / Trigger | Filing Date |",
            "| ---: | ---: | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for idx, sig in enumerate(signals, start=1):
        safe_name = sig.company_name.replace("|", "/").strip()
        ind = (sig.industry or "Unspecified").replace("|", "/")[:36]
        if sig.source == "sec_form_d":
            metric = (
                f"{_format_usd(sig.amount_sold_usd)} sold / {_format_usd(sig.total_offering_usd)}"
                if sig.amount_sold_usd is not None or sig.total_offering_usd is not None
                else sig.round_stage_hint
            )
        else:
            metric = sig.round_stage_hint or (", ".join(sig.item_codes[:3]) or "8-K")
        lines.append(
            f"| {idx} | {sig.priority_score:.1f} | {sig.signal_tier} | `{sig.form_type}` | "
            f"[{safe_name}]({sig.filing_url}) | {sig.state or '-'} | {ind} | {metric} | {sig.filing_date or '-'} |"
        )

    lines.extend(["", "## Lead Intelligence Cards (Top 10)", ""])
    for idx, sig in enumerate(signals[:10], start=1):
        kw_str = ", ".join(sig.matched_keywords) if sig.matched_keywords else "n/a"
        lines.extend(
            [
                f"### {idx}. {sig.company_name} (`Form {sig.form_type}`)",
                f"- **CIK / Accession:** `{sig.cik}` / `{sig.accession_number}` | **Tier:** `{sig.signal_tier}` (`{sig.priority_score:.1f}/100`)",
                f"- **Category & Location:** `{sig.entity_category}` | {sig.city + ', ' if sig.city else ''}{sig.state or 'US'} | **Industry:** {sig.industry or 'Not disclosed'}",
                f"- **Stage / Trigger Hint:** {sig.round_stage_hint}",
            ]
        )
        if sig.source == "sec_form_d":
            lines.append(
                f"- **Funding Details:** Total Offering `{_format_usd(sig.total_offering_usd)}` | "
                f"Amount Sold `{_format_usd(sig.amount_sold_usd)}` | Securities `{', '.join(sig.securities_offered) or 'Unspecified'}`"
            )
        else:
            lines.append(
                f"- **8-K Items:** `{', '.join(sig.item_codes) or 'Unspecified'}` | Tickers: `{', '.join(sig.tickers) or 'n/a'}`"
            )
        lines.extend(
            [
                f"- **Matched Keywords:** `{kw_str}`",
                f"- **SEC Filing Link:** {sig.filing_url}",
                f"- **Summary:** {sig.summary}",
                "",
            ]
        )

    return "\n".join(lines).rstrip() + "\n"


class RadarEngine:
    """Coordinates SEC EDGAR EFTS polling, entity-level enrichment, PPE budgeting, and reporting."""

    def __init__(
        self,
        fetcher: Optional[SafeHttpFetcher] = None,
        now_provider: Optional[Callable[[], datetime]] = None,
        charge_callback: Optional[Callable[[str, int], None]] = None,
    ) -> None:
        self._fetcher = fetcher
        self._now_provider = now_provider or (lambda: datetime.now(timezone.utc))
        self._charge_callback = charge_callback

    def _enrich_signal(
        self,
        signal: CorporateSignal,
        fetcher: Any,
        submissions_cache: Dict[str, Any],
    ) -> bool:
        """Fetch official Form D XML and/or SEC Submissions JSON for a candidate signal."""
        enriched_any = False
        if signal.source == "sec_form_d":
            doc_name = signal._primary_doc_name or "primary_doc.xml"
            cik_int = signal.cik.lstrip("0") or "0"
            adsh_nodash = signal.accession_number.replace("-", "")
            xml_url = SEC_ARCHIVE_URL_TMPL.format(
                cik_int=cik_int,
                adsh_nodash=adsh_nodash,
                doc=doc_name,
            )
            get_text = getattr(fetcher, "get_text", None)
            if callable(get_text):
                try:
                    xml_text = get_text(xml_url)
                    if isinstance(xml_text, str) and "<edgarSubmission" in xml_text:
                        enrich_form_d_xml(signal, xml_text)
                        enriched_any = True
                except FetchError:
                    pass

        # Enrich public companies (8-K) or unenriched Form D entities with Submissions JSON.
        if signal.source == "sec_form_8k" or not enriched_any:
            sub_url = build_submissions_url(signal.cik)
            if sub_url:
                payload = submissions_cache.get(signal.cik)
                if payload is None:
                    try:
                        payload = fetcher.get_json(sub_url)
                        submissions_cache[signal.cik] = payload
                    except FetchError:
                        payload = None
                if isinstance(payload, dict):
                    enrich_submissions_json(signal, payload)
                    enriched_any = True

        return enriched_any

    def run(self, config: RadarConfig) -> RadarRunResult:
        now = self._now_provider().astimezone(timezone.utc)
        run_timestamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        fetcher = self._fetcher or SafeHttpFetcher(
            timeout_seconds=config.timeout_seconds,
            user_agent=config.user_agent or "USStartupFundingRadarMCP/0.1 (ops@startupfundingradar.org)",
        )
        ledger = BillingLedger(
            max_budget_usd=config.max_budget_usd,
            charge_callback=self._charge_callback,
        )

        source_stats: List[SourceExecutionStat] = []
        matched_signals: List[CorporateSignal] = []
        submissions_cache: Dict[str, Any] = {}
        total_scanned = 0
        total_enriched = 0
        remaining_enrichments = config.max_enrichments

        if not ledger.charge(EVENT_ACTOR_START, 1):
            for src in config.sources:
                source_stats.append(
                    SourceExecutionStat(
                        source=src,
                        source_name=SOURCE_LABELS.get(src, src),
                        status="budget_stopped",
                        error="Budget exhausted before actor start.",
                    )
                )
            billing_dict = ledger.to_dict()
            brief = build_markdown_brief(
                run_timestamp, config, source_stats, [], billing_dict, 0
            )
            return RadarRunResult(
                run_timestamp=run_timestamp,
                query_summary=self._query_summary(config),
                total_scanned=0,
                total_enriched=0,
                total_matched_before_dedup=0,
                duplicates_removed=0,
                total_returned=0,
                budget_stopped=True,
                source_stats=source_stats,
                billing=billing_dict,
                signals=[],
                markdown_brief=brief,
            )

        for idx_src, source_id in enumerate(config.sources):
            t0 = time.monotonic()
            stat = SourceExecutionStat(
                source=source_id,
                source_name=SOURCE_LABELS.get(source_id, source_id),
                status="ok",
            )

            def _can_afford_page() -> bool:
                if ledger.can_afford(EVENT_INDEX_QUERY, 1):
                    return True
                ledger.charge(EVENT_INDEX_QUERY, 1)
                return False

            def _record_page_charge() -> None:
                ledger.charge(EVENT_INDEX_QUERY, 1)

            try:
                if source_id not in ("sec_form_d", "sec_form_8k"):
                    stat.status = "error"
                    stat.error = f"Unsupported source: {source_id}"
                    source_stats.append(stat)
                    continue

                raw_signals, pages, scanned, b_stopped = fetch_sec_edgar_pages(
                    source_id=source_id,
                    config=config,
                    now=now,
                    fetch_json=fetcher.get_json,
                    can_afford_page=_can_afford_page,
                    on_page_fetched=_record_page_charge,
                )
                stat.pages_fetched = pages
                stat.raw_filings_scanned = scanned
                total_scanned += scanned

                # Pre-filter by EFTS state & 8-K item codes, then prioritize high-intent candidates for enrichment.
                candidates = [
                    s for s in raw_signals if matches_pre_enrichment_filters(s, config)
                ]
                candidates.sort(
                    key=lambda s: _enrichment_priority_key(s, config.exclude_pooled_funds)
                )
                sources_left = max(1, len(config.sources) - idx_src)
                source_enrich_cap = (
                    max(1, math.ceil(remaining_enrichments / sources_left))
                    if remaining_enrichments > 0
                    else 0
                )

                for sig in candidates:
                    if config.enrich_details and stat.details_enriched < source_enrich_cap:
                        if self._enrich_signal(sig, fetcher, submissions_cache):
                            stat.details_enriched += 1
                            total_enriched += 1
                            remaining_enrichments = max(0, remaining_enrichments - 1)

                    ok, kws = match_and_filter_signal(sig, config)
                    if ok:
                        sig.matched_keywords = kws
                        score_and_classify_signal(sig, config.search_terms, now)
                        matched_signals.append(sig)
                        stat.matched_signals += 1

                if b_stopped:
                    stat.status = "budget_stopped"
            except FetchError as exc:
                stat.status = "error"
                stat.error = str(exc)
            except Exception as exc:  # pragma: no cover - defensive degradation
                stat.status = "error"
                stat.error = f"Unexpected parser error: {exc}"

            stat.duration_ms = int((time.monotonic() - t0) * 1000)
            source_stats.append(stat)

        total_matched_before_dedup = len(matched_signals)
        deduped, duplicates_removed = deduplicate_signals(matched_signals)

        deduped.sort(
            key=lambda s: (
                -s.priority_score,
                -(int(s.filing_date.replace("-", "")) if s.filing_date and s.filing_date.replace("-", "").isdigit() else 0),
                s.accession_number,
            )
        )

        emitted: List[CorporateSignal] = []
        for sig in deduped[: config.max_output_items]:
            if not ledger.charge(EVENT_FILING_ENRICHED, 1):
                break
            emitted.append(sig)

        billing_dict = ledger.to_dict()
        brief = build_markdown_brief(
            run_timestamp=run_timestamp,
            config=config,
            source_stats=source_stats,
            signals=emitted,
            billing=billing_dict,
            duplicates_removed=duplicates_removed,
        )

        return RadarRunResult(
            run_timestamp=run_timestamp,
            query_summary=self._query_summary(config),
            total_scanned=total_scanned,
            total_enriched=total_enriched,
            total_matched_before_dedup=total_matched_before_dedup,
            duplicates_removed=duplicates_removed,
            total_returned=len(emitted),
            budget_stopped=ledger.budget_stopped,
            source_stats=source_stats,
            billing=billing_dict,
            signals=emitted,
            markdown_brief=brief,
        )

    @staticmethod
    def _query_summary(config: RadarConfig) -> Dict[str, Any]:
        return {
            "query": config.query,
            "keywords": list(config.keywords),
            "search_terms": list(config.search_terms),
            "sources": list(config.sources),
            "states": list(config.states),
            "industries": list(config.industries),
            "item_codes_8k": list(config.item_codes_8k),
            "min_funding_usd": config.min_funding_usd,
            "exclude_pooled_funds": config.exclude_pooled_funds,
            "include_amendments": config.include_amendments,
            "enrich_details": config.enrich_details,
            "lookback_days": config.lookback_days,
            "max_pages_per_source": config.max_pages_per_source,
            "max_enrichments": config.max_enrichments,
            "max_output_items": config.max_output_items,
            "max_budget_usd": config.max_budget_usd,
        }
