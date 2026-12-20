import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import fitz

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _load_json(filename: str) -> Any:
    with open(DATA_DIR / filename, "r", encoding="utf-8") as handle:
        return json.load(handle)


def extract_pdf_text(source: Union[bytes, bytearray, str, Path]) -> Tuple[str, List[Tuple[int, str]]]:
    """Extract full text and (page_number, page_text) tuples from PDF bytes or path."""
    if isinstance(source, (bytes, bytearray)):
        doc = fitz.open(stream=bytes(source), filetype="pdf")
    else:
        doc = fitz.open(str(source))
    pages: List[Tuple[int, str]] = []
    try:
        for index, page in enumerate(doc, start=1):
            text = page.get_text("text") or ""
            pages.append((index, text))
    finally:
        doc.close()
    full_text = "\n".join(page_text for _, page_text in pages)
    return full_text, pages


def detect_insurer(first_page_text: str) -> str:
    """Match insurer name from first page text to canonical key in irdai_stats.json."""
    irdai_stats: Dict[str, Any] = _load_json("irdai_stats.json")
    normalized = re.sub(r"\s+", " ", first_page_text.lower())
    for canonical_name, details in irdai_stats.items():
        if canonical_name.lower() in normalized:
            return canonical_name
        for alias in details.get("aliases", []):
            if alias.lower() in normalized:
                return canonical_name
    return "Unknown Insurer"


def _bucket_for_sum_insured(amount: Optional[int]) -> str:
    if amount is None:
        return "1_lakh_to_10_lakhs"
    if amount < 100_000:
        return "below_1_lakh"
    if amount <= 1_000_000:
        return "1_lakh_to_10_lakhs"
    if amount <= 10_000_000:
        return "10_lakhs_to_1_crore"
    return "above_1_crore"


def extract_sum_insured(text: str) -> Dict[str, Any]:
    """Parse total sum insured into integer rupees and IRDAI slab bucket."""
    patterns = [
        (r"(?:sum\s+insured|total\s+cover|coverage\s+amount)[^\n\r\d]{0,30}(?:rs\.?|inr|₹)?\s*([\d,.]+)\s*(crore|cr|lakh|lakhs|lac|lacs)\b", True),
        (r"(?:rs\.?|inr|₹)\s*([\d,.]+)\s*(crore|cr|lakh|lakhs|lac|lacs)\b", True),
        (r"(?:sum\s+insured|total\s+cover|base\s+sum\s+insured)[^\n\r\d]{0,30}(?:rs\.?|inr|₹)?\s*([\d,]{5,12})\b", False),
    ]
    best_amount: Optional[int] = None
    for pattern, has_unit in patterns:
        for match in re.finditer(pattern, text, flags=re.IGNORECASE):
            raw_num = match.group(1).replace(",", "").strip()
            try:
                value = float(raw_num)
            except ValueError:
                continue
            if has_unit:
                unit = match.group(2).lower()
                multiplier = 10_000_000 if unit in {"crore", "cr"} else 100_000
                amount = int(round(value * multiplier))
            else:
                amount = int(round(value))
            if amount >= 50_000 and (best_amount is None or amount > best_amount):
                best_amount = amount
        if best_amount is not None:
            break
    bucket = _bucket_for_sum_insured(best_amount)
    formatted = f"Rs. {best_amount:,}" if best_amount is not None else "Not Detected"
    return {
        "sum_insured_amount": best_amount,
        "sum_insured_formatted": formatted,
        "sum_insured_bucket": bucket,
    }


def _extract_room_rent_cap(text: str) -> Dict[str, Any]:
    if re.search(r"\b(?:no\s+room\s+rent\s+cap|any\s+room\s+category|no\s+capping\s+on\s+room|room\s+rent\s*:\s*no\s+cap)\b", text, re.IGNORECASE):
        return {"room_rent_cap": "No Cap", "room_rent_capped": False}
    pct_match = re.search(
        r"(?:room\s+rent|boarding\s+and\s+nursing)[^\n.]{0,60}?(\d+(?:\.\d+)?)\s*%\s*(?:of\s+(?:the\s+)?sum\s+insured)?",
        text,
        re.IGNORECASE,
    )
    if pct_match:
        return {"room_rent_cap": f"{pct_match.group(1)}% of SI/day", "room_rent_capped": True}
    rupee_match = re.search(
        r"(?:room\s+rent|daily\s+room)[^\n.]{0,60}?(?:rs\.?|inr|₹)\s*([\d,]+)\s*(?:per\s+day|/day)?",
        text,
        re.IGNORECASE,
    )
    if rupee_match:
        return {"room_rent_cap": f"Rs. {rupee_match.group(1)}/day", "room_rent_capped": True}
    if re.search(r"\b(?:single\s+private\s+(?:ac\s+)?room|twin\s+sharing\s+room)\b", text, re.IGNORECASE):
        return {"room_rent_cap": "Single Private / Shared Room Limit", "room_rent_capped": True}
    return {"room_rent_cap": "No Cap", "room_rent_capped": False}


def _extract_icu_limit(text: str) -> str:
    if re.search(r"\bicu[^\n.]{0,40}(?:no\s+cap|at\s+actuals|up\s+to\s+sum\s+insured)\b", text, re.IGNORECASE):
        return "At Actuals (No Cap)"
    pct_match = re.search(r"\bicu[^\n.]{0,50}?(\d+(?:\.\d+)?)\s*%\s*(?:of\s+sum\s+insured)?", text, re.IGNORECASE)
    if pct_match:
        return f"{pct_match.group(1)}% of SI/day"
    rupee_match = re.search(r"\bicu[^\n.]{0,50}?(?:rs\.?|inr|₹)\s*([\d,]+)\s*(?:per\s+day|/day)?", text, re.IGNORECASE)
    if rupee_match:
        return f"Rs. {rupee_match.group(1)}/day"
    return "At Actuals / Not Specified"


def _extract_co_pay(text: str) -> float:
    if re.search(r"\b(?:zero\s+co-?pay|0%\s*co-?pay|no\s+co-?payment)\b", text, re.IGNORECASE):
        return 0.0
    matches = re.findall(
        r"(?:mandatory\s+)?co-?pay(?:ment)?[^\n.]{0,40}?(\d+(?:\.\d+)?)\s*%",
        text,
        flags=re.IGNORECASE,
    )
    if not matches:
        matches = re.findall(r"(\d+(?:\.\d+)?)\s*%\s*co-?pay(?:ment)?", text, flags=re.IGNORECASE)
    if matches:
        return max(float(val) for val in matches)
    return 0.0


def _extract_ped_months(text: str) -> int:
    patterns = [
        (r"(?:pre-?existing\s+disease|ped)[^\n.]{0,60}?(\d+)\s*(years?|yrs?)", "years"),
        (r"(?:pre-?existing\s+disease|ped)[^\n.]{0,60}?(\d+)\s*(months?|mos?)", "months"),
        (r"(?:pre-?existing\s+disease|ped)[^\n.]{0,60}?(\d+)\s*(days?)", "days"),
        (r"(\d+)\s*(years?|yrs?|months?|days?)\s*(?:waiting\s+period\s+for\s+)?(?:pre-?existing|ped)", "mixed"),
    ]
    for pattern, kind in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if not match:
            continue
        num = int(match.group(1))
        unit = match.group(2).lower() if kind == "mixed" else kind
        if unit.startswith("year") or unit.startswith("yr"):
            return num * 12
        if unit.startswith("day"):
            return max(1, round(num / 30))
        return num
    return 24


def _extract_hospitalization_days(text: str) -> Tuple[int, int]:
    pre_days = 60
    post_days = 90
    pre_match = re.search(r"pre-?hospitali[sz]ation[^\n.]{0,40}?(\d+)\s*days?", text, re.IGNORECASE)
    if not pre_match:
        pre_match = re.search(r"(\d+)\s*days?\s*pre-?hospitali[sz]ation", text, re.IGNORECASE)
    if pre_match:
        pre_days = int(pre_match.group(1))
    post_match = re.search(r"post-?hospitali[sz]ation[^\n.]{0,40}?(\d+)\s*days?", text, re.IGNORECASE)
    if not post_match:
        post_match = re.search(r"(\d+)\s*days?\s*post-?hospitali[sz]ation", text, re.IGNORECASE)
    if post_match:
        post_days = int(post_match.group(1))
    return pre_days, post_days


def extract_financial_caps(text: str) -> Dict[str, Any]:
    """Extract room rent cap, ICU limit, co-pay %, PED waiting months, and pre/post days."""
    room_info = _extract_room_rent_cap(text)
    icu_limit = _extract_icu_limit(text)
    co_pay_pct = _extract_co_pay(text)
    ped_months = _extract_ped_months(text)
    pre_days, post_days = _extract_hospitalization_days(text)
    return {
        "room_rent_cap": room_info["room_rent_cap"],
        "room_rent_capped": room_info["room_rent_capped"],
        "icu_limit": icu_limit,
        "co_pay_pct": co_pay_pct,
        "ped_waiting_months": ped_months,
        "pre_hospitalization_days": pre_days,
        "post_hospitalization_days": post_days,
    }


def extract_zonal_info(schedule_text: str, full_text: str) -> Dict[str, Any]:
    """Detect policy zone, policyholder city fallback, and out-of-zone co-pay penalty."""
    city_zones: Dict[str, List[str]] = _load_json("city_zones.json")
    combined_search = f"{schedule_text}\n{full_text}"

    zone_match = re.search(r"\b(Zone\s*[ABC]|Tier\s*[123])\b", schedule_text, re.IGNORECASE)
    if not zone_match:
        zone_match = re.search(r"\b(Zone\s*[ABC]|Tier\s*[123])\b", full_text, re.IGNORECASE)

    detected_zone: Optional[str] = None
    if zone_match:
        raw_zone = re.sub(r"\s+", " ", zone_match.group(1).strip().title())
        tier_map = {"Tier 1": "Zone A", "Tier 2": "Zone B", "Tier 3": "Zone C"}
        detected_zone = tier_map.get(raw_zone, raw_zone)

    detected_city = "Not Specified"
    for zone_name, cities in city_zones.items():
        for city in cities:
            if city == "rest_of_india":
                continue
            if re.search(rf"\b{re.escape(city)}\b", schedule_text, re.IGNORECASE):
                detected_city = city
                if detected_zone is None:
                    detected_zone = zone_name
                break
        if detected_city != "Not Specified":
            break

    if detected_city == "Not Specified":
        for zone_name, cities in city_zones.items():
            for city in cities:
                if city == "rest_of_india":
                    continue
                if re.search(rf"\b{re.escape(city)}\b", full_text, re.IGNORECASE):
                    detected_city = city
                    if detected_zone is None:
                        detected_zone = zone_name
                    break
            if detected_city != "Not Specified":
                break

    if detected_zone is None:
        detected_zone = "Zone C" if detected_city == "Not Specified" else "Zone C"

    zonal_copay_match = re.search(
        r"(?:zonal|out[- ]of[- ]zone|higher\s+zone)[^\n.]{0,60}?(\d+(?:\.\d+)?)\s*%",
        combined_search,
        re.IGNORECASE,
    )
    out_of_zone_copay = float(zonal_copay_match.group(1)) if zonal_copay_match else 0.0

    return {
        "detected_zone": detected_zone,
        "detected_city": detected_city,
        "out_of_zone_copay_pct": out_of_zone_copay,
    }


def get_insurer_profile(insurer_name: str, sum_insured_bucket: str) -> Dict[str, Any]:
    """Lookup CSR, rejection rates, ICR, and scrutiny alert from irdai_stats.json."""
    irdai_stats: Dict[str, Any] = _load_json("irdai_stats.json")
    profile = irdai_stats.get(insurer_name)
    if not profile:
        return {
            "insurer_name": insurer_name,
            "claim_settlement_ratio": 90.0,
            "overall_rejection_rate": 10.0,
            "incurred_claim_ratio_icr": 70.0,
            "irdai_risk_category": "Unverified Insurer",
            "rejection_rate_by_claim_amount": {
                "below_1_lakh": 8.0,
                "1_lakh_to_10_lakhs": 10.0,
                "10_lakhs_to_1_crore": 15.0,
                "above_1_crore": 20.0,
            },
            "tier_rejection_rate": 10.0,
            "high_value_scrutiny_alert": "Insurer not found in local IRDAI benchmark; review policy schedule manually.",
        }
    slabs = profile["rejection_rate_by_claim_amount"]
    return {
        "insurer_name": insurer_name,
        "claim_settlement_ratio": float(profile["claim_settlement_ratio"]),
        "overall_rejection_rate": float(profile["overall_rejection_rate"]),
        "incurred_claim_ratio_icr": float(profile["incurred_claim_ratio_icr"]),
        "irdai_risk_category": profile["irdai_risk_category"],
        "rejection_rate_by_claim_amount": slabs,
        "tier_rejection_rate": float(slabs.get(sum_insured_bucket, profile["overall_rejection_rate"])),
        "high_value_scrutiny_alert": profile["high_value_scrutiny_alert"],
    }


def analyze_document(source: Union[bytes, bytearray, str, Path]) -> Dict[str, Any]:
    """Run complete structural, financial, geographic, and IRDAI extraction on a PDF."""
    full_text, pages = extract_pdf_text(source)
    first_page_text = pages[0][1] if pages else full_text[:3000]
    insurer_name = detect_insurer(first_page_text)
    if insurer_name == "Unknown Insurer":
        insurer_name = detect_insurer(full_text[:6000])
    sum_insured = extract_sum_insured(full_text)
    financial_caps = extract_financial_caps(full_text)
    zonal_info = extract_zonal_info(first_page_text, full_text)
    insurer_profile = get_insurer_profile(insurer_name, sum_insured["sum_insured_bucket"])

    return {
        "full_text": full_text,
        "pages": pages,
        "page_count": len(pages),
        "insurer_name": insurer_name,
        **sum_insured,
        **financial_caps,
        **zonal_info,
        "insurer_profile": insurer_profile,
    }
