"""Official SEC EDGAR API adapters (EFTS + Submissions + Form D XML) and zero-PII filtering."""

from __future__ import annotations

import html
import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from src.models import CorporateSignal, RadarConfig, SOURCE_LABELS

SEC_EFTS_API_BASE: str = "https://efts.sec.gov/LATEST/search-index"
SEC_SUBMISSIONS_URL_TMPL: str = "https://data.sec.gov/submissions/CIK{cik10}.json"
SEC_ARCHIVE_URL_TMPL: str = "https://www.sec.gov/Archives/edgar/data/{cik_int}/{adsh_nodash}/{doc}"

_SCRIPT_STYLE_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?)\d{3,4}[\s.-]?\d{3,5}(?!\w)"
)
_CIK_SUFFIX_RE = re.compile(r"\s*\(CIK\s+\d+\)\s*$", re.IGNORECASE)
_TICKER_SUFFIX_RE = re.compile(r"\s*\(([A-Z0-9.,\s-]{1,24})\)\s*$")
_XML_UNSAFE_DECL_RE = re.compile(r"<!(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)

SEC_8K_ITEM_LABELS: Dict[str, Tuple[str, str]] = {
    "1.01": ("Entry into a Material Definitive Agreement", "material_agreement"),
    "1.02": ("Termination of a Material Definitive Agreement", "contract_termination"),
    "1.03": ("Bankruptcy or Receivership", "restructuring"),
    "1.05": ("Material Cybersecurity Incidents", "cybersecurity_incident"),
    "2.01": ("Completion of Acquisition or Disposition of Assets", "ma_acquisition"),
    "2.02": ("Results of Operations and Financial Condition", "earnings_update"),
    "2.03": ("Creation of a Direct Financial Obligation", "debt_financing"),
    "2.04": ("Triggering Events Accelerating Financial Obligation", "debt_financing"),
    "2.05": ("Costs Associated with Exit or Disposal Activities", "restructuring"),
    "2.06": ("Material Impairments", "financial_impairment"),
    "3.01": ("Notice of Delisting or Listing Rule Failure", "listing_governance"),
    "3.02": ("Unregistered Sales of Equity Securities", "equity_issuance"),
    "3.03": ("Material Modification to Rights of Security Holders", "governance_change"),
    "4.01": ("Changes in Registrant's Certifying Accountant", "audit_change"),
    "4.02": ("Non-Reliance on Previously Issued Financial Statements", "audit_restatement"),
    "5.01": ("Changes in Control of Registrant", "control_change"),
    "5.02": ("Departure/Election of Directors or Principal Officers", "leadership_change"),
    "5.03": ("Amendments to Articles of Incorporation or Bylaws", "governance_change"),
    "5.07": ("Submission of Matters to a Vote of Security Holders", "shareholder_vote"),
    "7.01": ("Regulation FD Disclosure", "corporate_disclosure"),
    "8.01": ("Other Events", "corporate_update"),
    "9.01": ("Financial Statements and Exhibits", "exhibits"),
}

FORM_D_EXEMPTION_LABELS: Dict[str, str] = {
    "04": "Rule 504",
    "05": "Rule 505",
    "06B": "Rule 506(b)",
    "06C": "Rule 506(c)",
    "3C": "Section 3(c)",
    "3C.1": "Section 3(c)(1)",
    "3C.7": "Section 3(c)(7)",
}

US_STATE_NAMES: Dict[str, str] = {
    "AL": "alabama", "AK": "alaska", "AZ": "arizona", "AR": "arkansas",
    "CA": "california", "CO": "colorado", "CT": "connecticut", "DE": "delaware",
    "FL": "florida", "GA": "georgia", "HI": "hawaii", "ID": "idaho",
    "IL": "illinois", "IN": "indiana", "IA": "iowa", "KS": "kansas",
    "KY": "kentucky", "LA": "louisiana", "ME": "maine", "MD": "maryland",
    "MA": "massachusetts", "MI": "michigan", "MN": "minnesota", "MS": "mississippi",
    "MO": "missouri", "MT": "montana", "NE": "nebraska", "NV": "nevada",
    "NH": "new hampshire", "NJ": "new jersey", "NM": "new mexico", "NY": "new york",
    "NC": "north carolina", "ND": "north dakota", "OH": "ohio", "OK": "oklahoma",
    "OR": "oregon", "PA": "pennsylvania", "RI": "rhode island", "SC": "south carolina",
    "SD": "south dakota", "TN": "tennessee", "TX": "texas", "UT": "utah",
    "VT": "vermont", "VA": "virginia", "WA": "washington", "WV": "west virginia",
    "WI": "wisconsin", "WY": "wyoming", "DC": "district of columbia",
}
_STATE_NAME_TO_CODE: Dict[str, str] = {v: k for k, v in US_STATE_NAMES.items()}


def strip_html(raw: Optional[str]) -> str:
    """Convert raw HTML text into clean normalized plain text."""
    if not raw:
        return ""
    text = _SCRIPT_STYLE_RE.sub(" ", str(raw))
    text = _HTML_TAG_RE.sub(" ", text)
    text = html.unescape(text)
    return _WHITESPACE_RE.sub(" ", text).strip()


def scrub_pii(text: str) -> str:
    """Redact personal email addresses and telephone numbers from free text."""
    if not text:
        return ""
    cleaned = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    cleaned = _PHONE_RE.sub("[REDACTED_PHONE]", cleaned)
    return _WHITESPACE_RE.sub(" ", cleaned).strip()


def truncate_text(text: str, max_len: int = 480) -> str:
    if len(text) <= max_len:
        return text
    return text[: max_len - 3].rstrip() + "..."


def _safe_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in ("indefinite", "none", "n/a", "null"):
        return None
    try:
        num = float(text.replace(",", ""))
    except ValueError:
        return None
    if num < 0:
        return None
    return num


def _safe_int(value: Any) -> Optional[int]:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(float(text.replace(",", "")))
    except ValueError:
        return None


def _normalize_cik10(raw_cik: Any) -> str:
    digits = re.sub(r"\D", "", str(raw_cik or ""))
    if not digits:
        return ""
    return digits.zfill(10)


def _cik_int_str(cik10: str) -> str:
    stripped = cik10.lstrip("0")
    return stripped or "0"


def build_edgar_filing_url(cik10: str, adsh: str, doc_name: str = "") -> str:
    """Build canonical HTTPS SEC EDGAR archive URL for a filing or index page."""
    if not cik10 or not adsh:
        return "https://www.sec.gov/edgar/searchedgar/companysearch"
    cik_int = _cik_int_str(cik10)
    adsh_nodash = adsh.replace("-", "")
    target_doc = doc_name.strip() if doc_name and doc_name.strip() else f"{adsh}-index.htm"
    return SEC_ARCHIVE_URL_TMPL.format(
        cik_int=cik_int,
        adsh_nodash=adsh_nodash,
        doc=urllib.parse.quote(target_doc, safe=""),
    )


def build_submissions_url(cik10: str) -> str:
    if not cik10:
        return ""
    return SEC_SUBMISSIONS_URL_TMPL.format(cik10=cik10)


def parse_display_name(raw_display: str) -> Tuple[str, List[str]]:
    """Extract clean corporate name and optional ticker symbols from EFTS display_names."""
    text = _WHITESPACE_RE.sub(" ", str(raw_display or "")).strip()
    if not text:
        return "", []
    text = _CIK_SUFFIX_RE.sub("", text).strip()
    tickers: List[str] = []
    match = _TICKER_SUFFIX_RE.search(text)
    if match:
        candidate_block = match.group(1).strip()
        # Only treat parenthetical block as ticker list if uppercase symbols (not LLC/INC/etc.).
        parts = [p.strip() for p in candidate_block.split(",") if p.strip()]
        if parts and all(re.fullmatch(r"[A-Z0-9.-]{1,6}", p) for p in parts):
            tickers = parts
            text = text[: match.start()].strip()
    return text, tickers


def normalize_state_filter(token: str) -> str:
    cleaned = token.strip().upper()
    if len(cleaned) == 2 and cleaned in US_STATE_NAMES:
        return cleaned
    lower = token.strip().lower()
    return _STATE_NAME_TO_CODE.get(lower, cleaned)


def decode_8k_items(items: Sequence[str]) -> Tuple[List[str], List[str]]:
    """Map Form 8-K item codes into human-readable descriptions and trigger categories."""
    descriptions: List[str] = []
    categories: List[str] = []
    seen_cat = set()
    for raw in items:
        code = str(raw).strip()
        if not code:
            continue
        desc, cat = SEC_8K_ITEM_LABELS.get(code, (f"Item {code}", "corporate_update"))
        descriptions.append(f"{code}: {desc}")
        if cat not in seen_cat:
            seen_cat.add(cat)
            categories.append(cat)
    return descriptions, categories


def decode_form_d_exemptions(items: Sequence[str]) -> List[str]:
    decoded: List[str] = []
    seen = set()
    for raw in items:
        code = str(raw).strip()
        if not code:
            continue
        label = FORM_D_EXEMPTION_LABELS.get(code.upper(), code)
        if label.lower() not in seen:
            seen.add(label.lower())
            decoded.append(label)
    return decoded


def derive_round_stage_hint(signal: CorporateSignal) -> str:
    """Derive a concise B2B lead/event stage hint (non-financial-trading)."""
    if signal.source == "sec_form_8k":
        cat_labels = {
            "ma_acquisition": "M&A / Asset Transaction",
            "leadership_change": "Executive Leadership Change",
            "material_agreement": "Material Partnership / Contract",
            "debt_financing": "Debt / Credit Facility",
            "equity_issuance": "Private Equity Placement",
            "restructuring": "Restructuring / Exit",
            "audit_change": "Auditor Transition",
            "earnings_update": "Financial Results Update",
        }
        for cat in signal.trigger_categories:
            if cat in cat_labels:
                return cat_labels[cat]
        return "Corporate Event Update"

    # Form D classification
    if signal.is_pooled_fund:
        base = "Pooled Investment Fund"
    else:
        amount = signal.amount_sold_usd if signal.amount_sold_usd and signal.amount_sold_usd > 0 else signal.total_offering_usd
        if amount is None:
            base = "Private Placement (Undisclosed)"
        elif amount >= 25_000_000:
            base = "Growth / Institutional ($25M+)"
        elif amount >= 5_000_000:
            base = "Series A / Expansion ($5M-$25M)"
        elif amount >= 1_000_000:
            base = "Seed ($1M-$5M)"
        else:
            base = "Pre-Seed / Angel (<$1M)"

    if any("safe" in sec.lower() for sec in signal.securities_offered):
        return f"{base} [SAFE]"
    return base


def _compose_signal_summary(signal: CorporateSignal) -> str:
    """Build a clean entity-level B2B intelligence summary."""
    parts: List[str] = []
    loc = ", ".join(p for p in (signal.city, signal.state) if p)
    loc_suffix = f" ({loc})" if loc else ""

    if signal.source == "sec_form_d":
        entity_tag = "Pooled fund" if signal.is_pooled_fund else (signal.entity_type or "Private company")
        ind_text = f" in {signal.industry}" if signal.industry else ""
        parts.append(f"{entity_tag}{loc_suffix}{ind_text} filed SEC Form {signal.form_type} on {signal.filing_date or 'recent date'}.")
        if signal.total_offering_usd is not None:
            sold_txt = (
                f", ${signal.amount_sold_usd:,.0f} sold"
                if signal.amount_sold_usd is not None
                else ""
            )
            parts.append(f"Offering target: ${signal.total_offering_usd:,.0f}{sold_txt}.")
        elif signal.amount_sold_usd is not None:
            parts.append(f"Amount sold reported: ${signal.amount_sold_usd:,.0f}.")
        if signal.securities_offered:
            parts.append(f"Securities: {', '.join(signal.securities_offered)}.")
        if signal.exemptions:
            parts.append(f"Exemption: {', '.join(signal.exemptions)}.")
        if signal.year_of_inc:
            parts.append(f"Incorporated: {signal.year_of_inc}.")
    else:
        ticker_txt = f" ({', '.join(signal.tickers)})" if signal.tickers else ""
        ind_txt = f" [{signal.industry}]" if signal.industry else ""
        parts.append(
            f"{signal.company_name}{ticker_txt}{loc_suffix}{ind_txt} filed SEC Form {signal.form_type} on {signal.filing_date or 'recent date'}."
        )
        if signal.item_descriptions:
            parts.append(f"Triggers: {'; '.join(signal.item_descriptions[:4])}.")

    return truncate_text(scrub_pii(" ".join(parts)), max_len=480)


def parse_efts_hit(hit: Mapping[str, Any], source_id: str) -> Optional[CorporateSignal]:
    """Parse a single SEC EDGAR EFTS search-index hit into a base CorporateSignal."""
    if not isinstance(hit, Mapping):
        return None
    src = hit.get("_source")
    if not isinstance(src, Mapping):
        return None

    adsh = str(src.get("adsh") or "").strip()
    raw_id = str(hit.get("_id") or "").strip()
    if not adsh and ":" in raw_id:
        adsh = raw_id.split(":", 1)[0].strip()
    if not adsh:
        return None

    primary_doc_name = raw_id.split(":", 1)[1].strip() if ":" in raw_id else ""
    ciks = src.get("ciks") or []
    cik10 = _normalize_cik10(ciks[0] if isinstance(ciks, list) and ciks else "")
    if not cik10:
        return None

    display_names = src.get("display_names") or []
    raw_name = str(display_names[0] if isinstance(display_names, list) and display_names else "").strip()
    company_name, tickers = parse_display_name(raw_name)
    if not company_name:
        company_name = f"SEC Entity CIK {cik10}"

    form_type = str(src.get("form") or ("D" if source_id == "sec_form_d" else "8-K")).strip()
    is_amendment = form_type.endswith("/A")
    file_date = str(src.get("file_date") or "").strip() or None
    period_ending = str(src.get("period_ending") or "").strip() or None

    biz_states = src.get("biz_states") or []
    state = str(biz_states[0] if isinstance(biz_states, list) and biz_states else "").strip().upper()
    biz_locations = src.get("biz_locations") or []
    city = ""
    if isinstance(biz_locations, list) and biz_locations:
        loc_str = str(biz_locations[0]).strip()
        if "," in loc_str:
            city = loc_str.split(",", 1)[0].strip()

    inc_states = src.get("inc_states") or []
    jurisdiction = str(inc_states[0] if isinstance(inc_states, list) and inc_states else "").strip().upper()

    sics = src.get("sics") or []
    sic_code = str(sics[0] if isinstance(sics, list) and sics else "").strip()

    raw_items = src.get("items") or []
    item_codes = [str(i).strip() for i in raw_items if str(i).strip()] if isinstance(raw_items, list) else []

    if source_id == "sec_form_d":
        exemptions = decode_form_d_exemptions(item_codes)
        item_descriptions: List[str] = []
        trigger_categories = ["private_placement"]
        entity_category = "corporate_issuer"
    else:
        exemptions = []
        item_descriptions, trigger_categories = decode_8k_items(item_codes)
        entity_category = "public_company"

    signal = CorporateSignal(
        source=source_id,
        source_name=SOURCE_LABELS.get(source_id, source_id),
        signal_id=adsh,
        accession_number=adsh,
        cik=cik10,
        form_type=form_type,
        company_name=scrub_pii(company_name),
        tickers=tickers,
        entity_category=entity_category,
        state=state,
        city=city,
        jurisdiction_of_inc=jurisdiction,
        sic_code=sic_code,
        filing_date=file_date,
        report_date=period_ending,
        is_amendment=is_amendment,
        exemptions=exemptions,
        item_codes=item_codes,
        item_descriptions=item_descriptions,
        trigger_categories=trigger_categories,
        filing_url=build_edgar_filing_url(cik10, adsh, primary_doc_name),
        submissions_url=build_submissions_url(cik10),
        _primary_doc_name=primary_doc_name,
    )
    signal.round_stage_hint = derive_round_stage_hint(signal)
    signal.summary = _compose_signal_summary(signal)
    signal._search_corpus = " ".join(
        p
        for p in (
            signal.company_name,
            " ".join(signal.tickers),
            signal.state,
            signal.city,
            signal.sic_code,
            " ".join(signal.item_codes),
            " ".join(signal.item_descriptions),
            " ".join(signal.exemptions),
        )
        if p
    )
    return signal


def _xml_text(parent: Optional[ET.Element], path: str) -> str:
    if parent is None:
        return ""
    elem = parent.find(path)
    if elem is None or elem.text is None:
        return ""
    return _WHITESPACE_RE.sub(" ", elem.text).strip()


def _xml_bool(parent: Optional[ET.Element], path: str) -> bool:
    return _xml_text(parent, path).lower() in ("true", "1", "yes")


def enrich_form_d_xml(signal: CorporateSignal, xml_text: str) -> CorporateSignal:
    """Enrich a Form D signal from official SEC primary_doc.xml (entity-level only, zero PII).

    Explicitly ignores ``relatedPersonsList``, ``salesCompensationList``,
    ``signatureBlock``, street addresses, ZIP codes, and telephone numbers.
    """
    if not xml_text or _XML_UNSAFE_DECL_RE.search(xml_text):
        return signal
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return signal

    issuer = root.find("primaryIssuer")
    if issuer is not None:
        entity_name = scrub_pii(_xml_text(issuer, "entityName"))
        if entity_name:
            signal.company_name = entity_name
        ent_type = _xml_text(issuer, "entityType")
        if ent_type:
            signal.entity_type = ent_type
        city = _xml_text(issuer, "issuerAddress/city")
        if city:
            signal.city = city.title()
        state = _xml_text(issuer, "issuerAddress/stateOrCountry").upper()
        if state:
            signal.state = state
        juris = _xml_text(issuer, "jurisdictionOfInc")
        if juris:
            signal.jurisdiction_of_inc = juris
        y_inc = _safe_int(_xml_text(issuer, "yearOfInc/value"))
        if y_inc is not None and 1700 <= y_inc <= 2100:
            signal.year_of_inc = y_inc

    offering = root.find("offeringData")
    clarification = ""
    if offering is not None:
        ind_group = _xml_text(offering, "industryGroup/industryGroupType")
        if ind_group:
            signal.industry = ind_group
        rev_range = _xml_text(offering, "issuerSize/revenueRange")
        if rev_range:
            signal.revenue_range = rev_range

        ex_elems = offering.findall("federalExemptionsExclusions/item")
        raw_ex = [
            _WHITESPACE_RE.sub(" ", el.text).strip()
            for el in ex_elems
            if el.text and el.text.strip()
        ]
        if raw_ex:
            signal.item_codes = raw_ex
            signal.exemptions = decode_form_d_exemptions(raw_ex)

        if _xml_bool(offering, "typeOfFiling/newOrAmendment/isAmendment"):
            signal.is_amendment = True
        first_sale = _xml_text(offering, "typeOfFiling/dateOfFirstSale/value")
        if first_sale:
            signal.first_sale_date = first_sale

        sec_el = offering.find("typesOfSecuritiesOffered")
        sec_types: List[str] = []
        is_pooled = False
        if sec_el is not None:
            if _xml_bool(sec_el, "isEquityType"):
                sec_types.append("Equity")
            if _xml_bool(sec_el, "isDebtType"):
                sec_types.append("Debt")
            if _xml_bool(sec_el, "isOptionToAcquireType"):
                sec_types.append("Option/Warrant")
            if _xml_bool(sec_el, "isSecurityToBeAcquiredType"):
                sec_types.append("Security To Be Acquired")
            if _xml_bool(sec_el, "isPooledInvestmentFundType"):
                sec_types.append("Pooled Investment Fund")
                is_pooled = True
            if _xml_bool(sec_el, "isTenantInCommonType"):
                sec_types.append("Tenant in Common")
            if _xml_bool(sec_el, "isMineralPropertyType"):
                sec_types.append("Mineral Property")
            other_desc = scrub_pii(_xml_text(sec_el, "descriptionOfOtherType"))
            if _xml_bool(sec_el, "isOtherType"):
                if other_desc:
                    sec_types.append(other_desc)
                else:
                    sec_types.append("Other")

        if "pooled investment fund" in signal.industry.lower():
            is_pooled = True

        signal.is_pooled_fund = is_pooled
        signal.entity_category = "investment_fund" if is_pooled else "operating_startup"
        signal.securities_offered = sec_types

        signal.min_investment_usd = _safe_float(
            _xml_text(offering, "minimumInvestmentAccepted")
        )
        signal.total_offering_usd = _safe_float(
            _xml_text(offering, "offeringSalesAmounts/totalOfferingAmount")
        )
        signal.amount_sold_usd = _safe_float(
            _xml_text(offering, "offeringSalesAmounts/totalAmountSold")
        )
        signal.amount_remaining_usd = _safe_float(
            _xml_text(offering, "offeringSalesAmounts/totalRemaining")
        )
        signal.investor_count = _safe_int(
            _xml_text(offering, "investors/totalNumberAlreadyInvested")
        )
        clarification = scrub_pii(
            _xml_text(offering, "offeringSalesAmounts/clarificationOfResponse")
        )

    signal.enriched = True
    signal.round_stage_hint = derive_round_stage_hint(signal)
    base_summary = _compose_signal_summary(signal)
    if clarification and clarification.lower() not in ("none", "n/a"):
        signal.summary = truncate_text(f"{base_summary} Note: {clarification}", max_len=480)
    else:
        signal.summary = base_summary

    signal._search_corpus = " ".join(
        p
        for p in (
            signal._search_corpus,
            signal.company_name,
            signal.industry,
            signal.entity_type,
            signal.entity_category,
            signal.revenue_range,
            " ".join(signal.securities_offered),
            " ".join(signal.exemptions),
            clarification,
        )
        if p
    )
    return signal


def enrich_submissions_json(
    signal: CorporateSignal,
    payload: Mapping[str, Any],
) -> CorporateSignal:
    """Enrich a signal from official data.sec.gov/submissions/CIK*.json (entity-level only)."""
    if not isinstance(payload, Mapping):
        return signal

    name = scrub_pii(str(payload.get("name") or "").strip())
    if name:
        signal.company_name = name

    sic = str(payload.get("sic") or "").strip()
    sic_desc = str(payload.get("sicDescription") or "").strip()
    if sic and not signal.sic_code:
        signal.sic_code = sic
    if sic_desc and not signal.industry:
        signal.industry = f"{sic_desc} (SIC {sic})" if sic else sic_desc

    tickers = payload.get("tickers")
    if isinstance(tickers, list) and tickers:
        cleaned_t = [str(t).strip().upper() for t in tickers if str(t).strip()]
        if cleaned_t:
            signal.tickers = cleaned_t

    exchanges = payload.get("exchanges")
    if isinstance(exchanges, list) and exchanges:
        cleaned_ex = [str(e).strip() for e in exchanges if str(e).strip()]
        if cleaned_ex:
            signal.exchanges = cleaned_ex

    state_inc = str(payload.get("stateOfIncorporation") or "").strip().upper()
    if state_inc and not signal.jurisdiction_of_inc:
        signal.jurisdiction_of_inc = state_inc

    website = str(payload.get("website") or payload.get("investorWebsite") or "").strip()
    if website:
        signal.website = scrub_pii(website)

    # Business city/state only; never extract street1/street2/zipCode/phone/ein.
    addresses = payload.get("addresses")
    if isinstance(addresses, Mapping):
        biz = addresses.get("business")
        if isinstance(biz, Mapping):
            city = str(biz.get("city") or "").strip()
            state = str(biz.get("stateOrCountry") or "").strip().upper()
            if city and not signal.city:
                signal.city = city.title()
            if state and not signal.state:
                signal.state = state

    # Refine 8-K primary document description and filing URL from filings.recent.
    filings = payload.get("filings")
    doc_desc = ""
    if isinstance(filings, Mapping):
        recent = filings.get("recent")
        if isinstance(recent, Mapping):
            acc_list = recent.get("accessionNumber") or []
            if isinstance(acc_list, list) and signal.accession_number in acc_list:
                idx = acc_list.index(signal.accession_number)
                primary_docs = recent.get("primaryDocument") or []
                primary_descs = recent.get("primaryDocDescription") or []
                report_dates = recent.get("reportDate") or []
                if idx < len(primary_docs) and str(primary_docs[idx] or "").strip():
                    doc_name = str(primary_docs[idx]).strip()
                    signal._primary_doc_name = doc_name
                    signal.filing_url = build_edgar_filing_url(
                        signal.cik, signal.accession_number, doc_name
                    )
                if idx < len(primary_descs) and str(primary_descs[idx] or "").strip():
                    doc_desc = scrub_pii(str(primary_descs[idx]).strip())
                if idx < len(report_dates) and str(report_dates[idx] or "").strip() and not signal.report_date:
                    signal.report_date = str(report_dates[idx]).strip()

    signal.enriched = True
    signal.round_stage_hint = derive_round_stage_hint(signal)
    base_summary = _compose_signal_summary(signal)
    if doc_desc and doc_desc.upper() not in ("8-K", "8-K/A", "FORM 8-K"):
        signal.summary = truncate_text(f"{base_summary} Filing doc: {doc_desc}.", max_len=480)
    else:
        signal.summary = base_summary

    signal._search_corpus = " ".join(
        p
        for p in (
            signal._search_corpus,
            signal.company_name,
            signal.industry,
            " ".join(signal.tickers),
            " ".join(signal.exchanges),
            doc_desc,
        )
        if p
    )
    return signal


def build_efts_search_url(
    source_id: str,
    config: RadarConfig,
    now: datetime,
    page_index: int = 0,
    form_override: Optional[str] = None,
) -> str:
    """Build an official SEC EDGAR EFTS search-index URL."""
    end_dt = now.astimezone(timezone.utc).strftime("%Y-%m-%d")
    start_dt = (now - timedelta(days=config.lookback_days)).astimezone(
        timezone.utc
    ).strftime("%Y-%m-%d")

    default_form = "D" if source_id == "sec_form_d" else "8-K"
    form_val = form_override or default_form

    params: Dict[str, str] = {
        "forms": form_val,
        "startdt": start_dt,
        "enddt": end_dt,
        "from": str(max(0, page_index * 100)),
    }
    # Pass server-side full-text query on 8-K where narrative keywords appear in filing text.
    if source_id == "sec_form_8k" and config.query.strip():
        params["q"] = config.query.strip()

    return f"{SEC_EFTS_API_BASE}?{urllib.parse.urlencode(params)}"


def matches_pre_enrichment_filters(
    signal: CorporateSignal,
    config: RadarConfig,
) -> bool:
    """Apply fast EFTS-level filters (state and 8-K item codes) before detail enrichment."""
    if config.states:
        allowed_states = {normalize_state_filter(s) for s in config.states if s.strip()}
        sig_state = signal.state.strip().upper()
        if sig_state not in allowed_states:
            return False

    if signal.source == "sec_form_8k" and config.item_codes_8k:
        wanted_items = {c.strip() for c in config.item_codes_8k if c.strip()}
        if not (set(signal.item_codes) & wanted_items):
            return False

    return True


def match_and_filter_signal(
    signal: CorporateSignal,
    config: RadarConfig,
) -> Tuple[bool, List[str]]:
    """Evaluate post-enrichment state, fund exclusion, industry, funding floor, and keyword filters."""
    if not matches_pre_enrichment_filters(signal, config):
        return False, []

    if config.exclude_pooled_funds and signal.is_pooled_fund:
        return False, []

    if config.industries:
        ind_haystack = f"{signal.industry} {signal.sic_code} {signal.entity_category}".lower()
        if not any(ind.strip().lower() in ind_haystack for ind in config.industries if ind.strip()):
            return False, []

    if config.min_funding_usd > 0.0:
        best_amt = max(
            signal.amount_sold_usd or 0.0,
            signal.total_offering_usd or 0.0,
        )
        if best_amt < config.min_funding_usd:
            return False, []

    terms = config.search_terms
    if not terms:
        return True, []

    searchable = " ".join(
        [
            signal._search_corpus,
            signal.company_name,
            signal.summary,
            signal.industry,
            signal.sic_code,
            signal.round_stage_hint,
            " ".join(signal.tickers),
            " ".join(signal.securities_offered),
            " ".join(signal.item_descriptions),
            " ".join(signal.exemptions),
        ]
    ).lower()

    matched = [term for term in terms if term.lower() in searchable]
    if not matched:
        return False, []
    return True, matched


def fetch_sec_edgar_pages(
    source_id: str,
    config: RadarConfig,
    now: datetime,
    fetch_json: Callable[[str], Any],
    can_afford_page: Optional[Callable[[], bool]] = None,
    on_page_fetched: Optional[Callable[[], None]] = None,
) -> Tuple[List[CorporateSignal], int, int, bool]:
    """Fetch and parse up to max_pages_per_source from SEC EDGAR EFTS index."""
    signals: List[CorporateSignal] = []
    pages_fetched = 0
    raw_scanned = 0
    budget_stopped = False

    form_queue: List[str] = ["D"] if source_id == "sec_form_d" else ["8-K"]
    if config.include_amendments:
        form_queue.append("D/A" if source_id == "sec_form_d" else "8-K/A")

    for form_code in form_queue:
        for page_idx in range(config.max_pages_per_source):
            if pages_fetched >= config.max_pages_per_source and not config.include_amendments:
                break
            if can_afford_page is not None and not can_afford_page():
                budget_stopped = True
                return signals, pages_fetched, raw_scanned, budget_stopped

            url = build_efts_search_url(
                source_id=source_id,
                config=config,
                now=now,
                page_index=page_idx,
                form_override=form_code,
            )
            payload = fetch_json(url)
            pages_fetched += 1
            if on_page_fetched is not None:
                on_page_fetched()

            if not isinstance(payload, Mapping):
                break
            hits_wrapper = payload.get("hits")
            if not isinstance(hits_wrapper, Mapping):
                break
            hits = hits_wrapper.get("hits")
            if not isinstance(hits, list) or not hits:
                break

            raw_scanned += len(hits)
            for hit in hits:
                parsed = parse_efts_hit(hit, source_id=source_id)
                if parsed is not None:
                    signals.append(parsed)

            if len(hits) < 100:
                break

    return signals, pages_fetched, raw_scanned, budget_stopped


def get_supported_sources_catalog() -> List[Dict[str, Any]]:
    """Return static metadata about supported official SEC EDGAR APIs and compliance."""
    return [
        {
            "source_id": "sec_form_d",
            "name": SOURCE_LABELS["sec_form_d"],
            "endpoints": [
                SEC_EFTS_API_BASE,
                "https://data.sec.gov/submissions/CIK{cik10}.json",
                "https://www.sec.gov/Archives/edgar/data/{cik}/{adsh}/primary_doc.xml",
            ],
            "auth_required": False,
            "user_agent_policy": "Requires descriptive SEC EDGAR User-Agent header and <= 10 req/s fair access rate.",
            "coverage": "US Regulation D private startup fundings, SAFEs, equity/debt rounds, and pooled funds",
            "pii_policy": (
                "Entity-level corporate fields only. relatedPersonsList, executive/director names, "
                "signatureBlock, street addresses, ZIP codes, EINs, and phone numbers are strictly excluded."
            ),
        },
        {
            "source_id": "sec_form_8k",
            "name": SOURCE_LABELS["sec_form_8k"],
            "endpoints": [
                SEC_EFTS_API_BASE,
                "https://data.sec.gov/submissions/CIK{cik10}.json",
            ],
            "auth_required": False,
            "user_agent_policy": "Requires descriptive SEC EDGAR User-Agent header and <= 10 req/s fair access rate.",
            "coverage": "US public corporate material events: M&A (2.01), partnerships (1.01), credit facilities (2.03), C-suite changes (5.02)",
            "pii_policy": (
                "Corporate entity and SEC Item classification metadata only; zero personal PII extraction "
                "and automatic free-text email/phone redaction."
            ),
            "item_codes_reference": {
                k: {"description": v[0], "category": v[1]}
                for k, v in SEC_8K_ITEM_LABELS.items()
            },
        },
    ]
