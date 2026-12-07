"""Unit tests for SEC EDGAR Form D + 8-K parsing, zero-PII enrichment, scoring, and engine."""

from __future__ import annotations

import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from src.engine import RadarEngine
from src.models import RadarConfig
from src.sources import enrich_form_d_xml, parse_display_name, parse_efts_hit

FIXED_NOW = datetime(2026, 12, 7, 12, 0, 0, tzinfo=timezone.utc)

SAMPLE_FORM_D_XML = """<?xml version="1.0"?>
<edgarSubmission>
    <schemaVersion>X0708</schemaVersion>
    <submissionType>D</submissionType>
    <primaryIssuer>
        <cik>0002168683</cik>
        <entityName>NovaCloud Robotics, Inc.</entityName>
        <issuerAddress>
            <street1>123 SECRET RESIDENTIAL ST</street1>
            <city>SAN FRANCISCO</city>
            <stateOrCountry>CA</stateOrCountry>
            <zipCode>94107</zipCode>
        </issuerAddress>
        <issuerPhoneNumber>415-555-0199</issuerPhoneNumber>
        <jurisdictionOfInc>DELAWARE</jurisdictionOfInc>
        <entityType>Corporation</entityType>
        <yearOfInc><withinFiveYears>true</withinFiveYears><value>2025</value></yearOfInc>
    </primaryIssuer>
    <relatedPersonsList>
        <relatedPersonInfo>
            <relatedPersonName>
                <firstName>Jane</firstName>
                <lastName>FounderPrivate</lastName>
            </relatedPersonName>
            <relatedPersonAddress>
                <street1>999 Home Lane</street1>
                <city>Palo Alto</city>
                <stateOrCountry>CA</stateOrCountry>
                <zipCode>94301</zipCode>
            </relatedPersonAddress>
        </relatedPersonInfo>
    </relatedPersonsList>
    <offeringData>
        <industryGroup><industryGroupType>Other Technology</industryGroupType></industryGroup>
        <issuerSize><revenueRange>$1 - $1,000,000</revenueRange></issuerSize>
        <federalExemptionsExclusions><item>06b</item></federalExemptionsExclusions>
        <typeOfFiling>
            <newOrAmendment><isAmendment>false</isAmendment></newOrAmendment>
            <dateOfFirstSale><value>2026-12-01</value></dateOfFirstSale>
        </typeOfFiling>
        <typesOfSecuritiesOffered>
            <isOtherType>true</isOtherType>
            <descriptionOfOtherType>Simple Agreement for Future Equity (SAFE)</descriptionOfOtherType>
        </typesOfSecuritiesOffered>
        <minimumInvestmentAccepted>25000</minimumInvestmentAccepted>
        <offeringSalesAmounts>
            <totalOfferingAmount>8000000</totalOfferingAmount>
            <totalAmountSold>3500000</totalAmountSold>
            <totalRemaining>4500000</totalRemaining>
            <clarificationOfResponse>SAFE round led by institutional seed investors. Contact ops@novacloud.example or +1 415 555 8899.</clarificationOfResponse>
        </offeringSalesAmounts>
        <investors>
            <hasNonAccreditedInvestors>false</hasNonAccreditedInvestors>
            <totalNumberAlreadyInvested>4</totalNumberAlreadyInvested>
        </investors>
        <signatureBlock>
            <signature>
                <signatureName>Jane FounderPrivate</signatureName>
                <nameOfSigner>Jane FounderPrivate</nameOfSigner>
            </signature>
        </signatureBlock>
    </offeringData>
</edgarSubmission>
"""

SAMPLE_POOLED_FUND_XML = """<?xml version="1.0"?>
<edgarSubmission>
    <primaryIssuer>
        <cik>0002154011</cik>
        <entityName>Alpha Ventures AI Fund IV, L.P.</entityName>
        <issuerAddress><city>MENLO PARK</city><stateOrCountry>CA</stateOrCountry></issuerAddress>
        <entityType>Limited Partnership</entityType>
    </primaryIssuer>
    <offeringData>
        <industryGroup><industryGroupType>Pooled Investment Fund</industryGroupType></industryGroup>
        <federalExemptionsExclusions><item>06b</item><item>3C.7</item></federalExemptionsExclusions>
        <typesOfSecuritiesOffered><isPooledInvestmentFundType>true</isPooledInvestmentFundType></typesOfSecuritiesOffered>
        <offeringSalesAmounts>
            <totalOfferingAmount>Indefinite</totalOfferingAmount>
            <totalAmountSold>15000000</totalAmountSold>
            <totalRemaining>Indefinite</totalRemaining>
        </offeringSalesAmounts>
    </offeringData>
</edgarSubmission>
"""


class _MockSecFetcher:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def get_json(self, url: str) -> Dict[str, Any]:
        self.calls.append(url)
        if "efts.sec.gov" in url and "forms=D" in url:
            return {
                "hits": {
                    "total": {"value": 3},
                    "hits": [
                        {
                            "_id": "0002168683-26-000001:primary_doc.xml",
                            "_source": {
                                "ciks": ["0002168683"],
                                "display_names": ["NovaCloud Robotics, Inc.  (CIK 0002168683)"],
                                "form": "D",
                                "file_date": "2026-12-06",
                                "biz_states": ["CA"],
                                "biz_locations": ["San Francisco, CA"],
                                "inc_states": ["DE"],
                                "adsh": "0002168683-26-000001",
                                "items": ["06B"],
                            },
                        },
                        # Duplicate same-day filing to verify deduplication
                        {
                            "_id": "0002168683-26-000001:primary_doc.xml",
                            "_source": {
                                "ciks": ["0002168683"],
                                "display_names": ["NovaCloud Robotics, Inc.  (CIK 0002168683)"],
                                "form": "D",
                                "file_date": "2026-12-06",
                                "biz_states": ["CA"],
                                "adsh": "0002168683-26-000001",
                                "items": ["06B"],
                            },
                        },
                        {
                            "_id": "0002154011-26-000003:primary_doc.xml",
                            "_source": {
                                "ciks": ["0002154011"],
                                "display_names": ["Alpha Ventures AI Fund IV, L.P.  (CIK 0002154011)"],
                                "form": "D",
                                "file_date": "2026-12-05",
                                "biz_states": ["CA"],
                                "adsh": "0002154011-26-000003",
                                "items": ["06B", "3C.7"],
                            },
                        },
                    ],
                }
            }
        if "efts.sec.gov" in url and "forms=8-K" in url:
            return {
                "hits": {
                    "total": {"value": 1},
                    "hits": [
                        {
                            "_id": "0001193125-26-483675:d194454d8k.htm",
                            "_source": {
                                "ciks": ["0001057060"],
                                "display_names": ["DATASPHERE CORP  (DSPH)  (CIK 0001057060)"],
                                "form": "8-K",
                                "file_date": "2026-12-06",
                                "period_ending": "2026-12-05",
                                "biz_states": ["NY"],
                                "biz_locations": ["New York, NY"],
                                "inc_states": ["DE"],
                                "sics": ["7372"],
                                "adsh": "0001193125-26-483675",
                                "items": ["2.01", "5.02", "9.01"],
                            },
                        }
                    ],
                }
            }
        if "data.sec.gov/submissions/CIK0001057060.json" in url:
            return {
                "cik": "0001057060",
                "name": "DATASPHERE CORP",
                "sic": "7372",
                "sicDescription": "Services-Prepackaged Software",
                "tickers": ["DSPH"],
                "exchanges": ["Nasdaq"],
                "ein": "99-9999999",
                "phone": "212-555-0100",
                "stateOfIncorporation": "DE",
                "website": "https://datasphere.example",
                "addresses": {
                    "business": {
                        "street1": "100 Wall St",
                        "city": "NEW YORK",
                        "stateOrCountry": "NY",
                        "zipCode": "10005",
                    }
                },
                "filings": {
                    "recent": {
                        "accessionNumber": ["0001193125-26-483675"],
                        "primaryDocument": ["d194454d8k.htm"],
                        "primaryDocDescription": ["FORM 8-K ACQUISITION AND CTO APPOINTMENT"],
                        "reportDate": ["2026-12-05"],
                    }
                },
            }
        return {}

    def get_text(self, url: str) -> str:
        self.calls.append(url)
        if "000216868326000001" in url:
            return SAMPLE_FORM_D_XML
        if "000215401126000003" in url:
            return SAMPLE_POOLED_FUND_XML
        return ""


class TestSourcesAndEngine(unittest.TestCase):
    def test_parse_display_name_and_zero_pii_form_d_xml(self) -> None:
        name, tickers = parse_display_name("MARINEMAX INC  (HZO)  (CIK 0001057060)")
        self.assertEqual(name, "MARINEMAX INC")
        self.assertEqual(tickers, ["HZO"])

        sig = parse_efts_hit(
            {
                "_id": "0002168683-26-000001:primary_doc.xml",
                "_source": {
                    "ciks": ["0002168683"],
                    "display_names": ["NovaCloud Robotics, Inc.  (CIK 0002168683)"],
                    "form": "D",
                    "file_date": "2026-12-06",
                    "biz_states": ["CA"],
                    "adsh": "0002168683-26-000001",
                    "items": ["06B"],
                },
            },
            source_id="sec_form_d",
        )
        self.assertIsNotNone(sig)
        assert sig is not None
        enrich_form_d_xml(sig, SAMPLE_FORM_D_XML)

        self.assertEqual(sig.company_name, "NovaCloud Robotics, Inc.")
        self.assertEqual(sig.entity_category, "operating_startup")
        self.assertFalse(sig.is_pooled_fund)
        self.assertEqual(sig.industry, "Other Technology")
        self.assertEqual(sig.total_offering_usd, 8_000_000.0)
        self.assertEqual(sig.amount_sold_usd, 3_500_000.0)
        self.assertEqual(sig.investor_count, 4)
        self.assertIn("SAFE", sig.round_stage_hint)

        serialized = json.dumps(sig.to_dict())
        # Strict Zero-PII verification: none of the personal or private fields leak
        for forbidden in (
            "FounderPrivate",
            "Jane",
            "SECRET RESIDENTIAL",
            "999 Home Lane",
            "415-555-0199",
            "ops@novacloud.example",
            "415 555 8899",
        ):
            self.assertNotIn(forbidden, serialized)
        self.assertIn("[REDACTED_EMAIL]", sig.summary)
        self.assertIn("[REDACTED_PHONE]", sig.summary)

    def test_xml_dtd_entity_rejected(self) -> None:
        sig = parse_efts_hit(
            {
                "_id": "0002168683-26-000001:primary_doc.xml",
                "_source": {
                    "ciks": ["0002168683"],
                    "display_names": ["Test Co  (CIK 0002168683)"],
                    "adsh": "0002168683-26-000001",
                },
            },
            source_id="sec_form_d",
        )
        assert sig is not None
        unsafe_xml = '<!DOCTYPE foo [<!ENTITY xxe "bad">]><edgarSubmission/>'
        enrich_form_d_xml(sig, unsafe_xml)
        self.assertFalse(sig.enriched)

    def test_engine_end_to_end_dedup_filtering_and_budget_cap(self) -> None:
        fetcher = _MockSecFetcher()
        engine = RadarEngine(fetcher=fetcher, now_provider=lambda: FIXED_NOW)  # type: ignore[arg-type]

        # 1) Exclude pooled funds -> retains NovaCloud (Form D) + DATASPHERE (8-K), removes dup
        cfg = RadarConfig.from_input(
            {
                "excludePooledFunds": True,
                "maxOutputItems": 10,
            }
        )
        res = engine.run(cfg)
        self.assertEqual(res.total_scanned, 4)
        self.assertEqual(res.duplicates_removed, 1)
        self.assertEqual(res.total_returned, 2)
        names = [s.company_name for s in res.signals]
        self.assertIn("NovaCloud Robotics, Inc.", names)
        self.assertIn("DATASPHERE CORP", names)
        self.assertNotIn("Alpha Ventures AI Fund IV, L.P.", names)

        # Ensure 8-K Submissions enrichment didn't leak EIN, phone, or street1
        dsph = [s for s in res.signals if s.cik == "0001057060"][0]
        self.assertIn("Prepackaged Software", dsph.industry)
        self.assertIn("ma_acquisition", dsph.trigger_categories)
        self.assertIn("leadership_change", dsph.trigger_categories)
        dsph_json = json.dumps(dsph.to_dict())
        self.assertNotIn("99-9999999", dsph_json)
        self.assertNotIn("100 Wall St", dsph_json)
        self.assertNotIn("212-555-0100", dsph_json)

        # 2) Finite budget soft-stop: $0.030 allows start ($0.005) + 2 queries ($0.020) + 1 signal ($0.004) = $0.029
        cfg_capped = RadarConfig.from_input(
            {
                "excludePooledFunds": True,
                "maxBudgetCents": 3,
            }
        )
        res_capped = engine.run(cfg_capped)
        self.assertTrue(res_capped.budget_stopped)
        self.assertEqual(res_capped.total_returned, 1)
        self.assertEqual(res_capped.billing["total_usd"], 0.029)

    def test_indefinite_pooled_fund_and_state_industry_filters(self) -> None:
        fetcher = _MockSecFetcher()
        engine = RadarEngine(fetcher=fetcher, now_provider=lambda: FIXED_NOW)  # type: ignore[arg-type]

        cfg = RadarConfig.from_input(
            {
                "sources": ["sec_form_d"],
                "states": ["California"],
                "industries": ["Pooled Investment Fund"],
                "minFundingUsd": 10_000_000,
            }
        )
        res = engine.run(cfg)
        self.assertEqual(res.total_returned, 1)
        fund = res.signals[0]
        self.assertTrue(fund.is_pooled_fund)
        self.assertIsNone(fund.total_offering_usd)
        self.assertEqual(fund.amount_sold_usd, 15_000_000.0)


if __name__ == "__main__":
    unittest.main()
