import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

_EMBEDDING_MODEL: Optional[Any] = None
_MODEL_CHECKED: bool = False


def _load_ideal_benchmark() -> Dict[str, Any]:
    with open(DATA_DIR / "ideal_benchmark.json", "r", encoding="utf-8") as handle:
        return json.load(handle)


def _get_embedding_model() -> Optional[Any]:
    global _EMBEDDING_MODEL, _MODEL_CHECKED
    if _MODEL_CHECKED:
        return _EMBEDDING_MODEL
    _MODEL_CHECKED = True
    try:
        from sentence_transformers import SentenceTransformer

        _EMBEDDING_MODEL = SentenceTransformer("all-MiniLM-L6-v2", local_files_only=True)
    except Exception:
        _EMBEDDING_MODEL = None
    return _EMBEDDING_MODEL


def _compute_similarity_matrix(texts_a: List[str], texts_b: List[str]) -> Tuple[np.ndarray, str]:
    if not texts_a or not texts_b:
        return np.zeros((len(texts_a), len(texts_b))), "none"
    model = _get_embedding_model()
    if model is not None:
        emb_a = model.encode(texts_a, normalize_embeddings=True)
        emb_b = model.encode(texts_b, normalize_embeddings=True)
        return np.matmul(emb_a, emb_b.T), "all-MiniLM-L6-v2"
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), lowercase=True)
    combined = texts_a + texts_b
    matrix = vectorizer.fit_transform(combined)
    mat_a = matrix[: len(texts_a)]
    mat_b = matrix[len(texts_a) :]
    return cosine_similarity(mat_a, mat_b), "TF-IDF Fallback"


def calculate_health_score(
    extracted_data: Dict[str, Any],
    flagged_risks: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute deterministic 0-100 Policy Health Score and letter grade."""
    score = 100.0
    penalties: Dict[str, float] = {}

    co_pay_pct = float(extracted_data.get("co_pay_pct", 0.0))
    co_pay_penalty = co_pay_pct * 1.5
    if co_pay_penalty > 0:
        penalties["Mandatory Co-Payment"] = round(co_pay_penalty, 1)
    score -= co_pay_penalty

    ped_months = int(extracted_data.get("ped_waiting_months", 24))
    ped_penalty = max(0, ped_months - 12) * 0.5
    if ped_penalty > 0:
        penalties["PED Waiting Period"] = round(ped_penalty, 1)
    score -= ped_penalty

    room_rent_capped = bool(extracted_data.get("room_rent_capped", False))
    room_penalty = 12.0 if room_rent_capped else 0.0
    if room_penalty > 0:
        penalties["Room Rent Capping"] = room_penalty
    score -= room_penalty

    zonal_copay = float(extracted_data.get("out_of_zone_copay_pct", 0.0))
    zonal_penalty = zonal_copay * 0.8 if zonal_copay > 0 else 0.0
    if zonal_penalty > 0:
        penalties["Zonal Co-Pay Trap"] = round(zonal_penalty, 1)
    score -= zonal_penalty

    high_risk_count = sum(1 for item in flagged_risks if int(item.get("risk_weight", 0)) >= 7)
    exclusion_penalty = float(high_risk_count * 4)
    if exclusion_penalty > 0:
        penalties["High-Risk Flagged Clauses"] = exclusion_penalty
    score -= exclusion_penalty

    insurer_profile = extracted_data.get("insurer_profile", {})
    rejection_rate = float(insurer_profile.get("overall_rejection_rate", 5.0))
    rejection_penalty = max(0.0, rejection_rate - 3.0) * 1.2
    if rejection_penalty > 0:
        penalties["Elevated Insurer Rejection"] = round(rejection_penalty, 1)
    score -= rejection_penalty

    clamped_score = int(round(max(0.0, min(100.0, score))))
    if clamped_score >= 85:
        grade = "A"
    elif clamped_score >= 70:
        grade = "B"
    elif clamped_score >= 50:
        grade = "C"
    else:
        grade = "F"

    return {
        "score": clamped_score,
        "grade": grade,
        "penalties": penalties,
    }


def _build_policy_clause_summaries(extracted_data: Dict[str, Any]) -> Dict[str, str]:
    room_cap = extracted_data.get("room_rent_cap", "No Cap")
    icu_limit = extracted_data.get("icu_limit", "At Actuals")
    co_pay = float(extracted_data.get("co_pay_pct", 0.0))
    ped = int(extracted_data.get("ped_waiting_months", 24))
    zonal_copay = float(extracted_data.get("out_of_zone_copay_pct", 0.0))
    zone = extracted_data.get("detected_zone", "Zone C")
    pre_days = int(extracted_data.get("pre_hospitalization_days", 60))
    post_days = int(extracted_data.get("post_hospitalization_days", 90))
    full_text = str(extracted_data.get("full_text", "")).lower()

    consumables_text = (
        "Consumables and non-medical items covered under rider or base plan."
        if "consumables covered" in full_text or "non-medical expenses covered" in full_text
        else "Consumables and non-medical disposables excluded as per standard list."
    )
    restoration_text = (
        "Unlimited 100% sum insured restoration for same and unrelated illness."
        if "unlimited restoration" in full_text
        else "Restoration benefit subject to exhaustion and unrelated illness condition."
    )

    return {
        "room_rent": f"Room rent limit is {room_cap} and ICU limit is {icu_limit}.",
        "co_payment": f"Mandatory co-payment is {co_pay:.0f}% on admissible claims.",
        "ped_waiting": f"Pre-existing disease waiting period is {ped} months.",
        "zonal_penalty": f"Detected {zone} with {zonal_copay:.0f}% out-of-zone co-payment penalty.",
        "pre_post_hospitalization": f"Pre-hospitalization {pre_days} days and post-hospitalization {post_days} days covered.",
        "consumables": consumables_text,
        "restoration": restoration_text,
    }


def compare_against_benchmark(extracted_clauses: Dict[str, Any]) -> Dict[str, Any]:
    """Compare extracted policy clauses against ideal_benchmark.json using cosine distance."""
    benchmark = _load_ideal_benchmark()
    if "room_rent_cap" in extracted_clauses or "full_text" in extracted_clauses:
        policy_clauses = _build_policy_clause_summaries(extracted_clauses)
    else:
        policy_clauses = {k: str(v) for k, v in extracted_clauses.items()}

    keys = [k for k in benchmark.keys() if k in policy_clauses]
    policy_texts = [policy_clauses[k] for k in keys]
    ideal_texts = [benchmark[k]["ideal_clause"] for k in keys]

    sim_matrix, engine_used = _compute_similarity_matrix(policy_texts, ideal_texts)
    rows: List[Dict[str, Any]] = []
    for idx, key in enumerate(keys):
        sim = float(sim_matrix[idx, idx])
        dist = max(0.0, round(1.0 - sim, 4))
        status = "Aligned" if sim >= 0.55 else ("Partial Match" if sim >= 0.30 else "Divergent")
        rows.append(
            {
                "feature": benchmark[key]["label"],
                "policy_clause": policy_clauses[key],
                "industry_standard": benchmark[key]["industry_standard"],
                "similarity": round(sim, 4),
                "cosine_distance": dist,
                "status": status,
            }
        )

    return {
        "engine": engine_used,
        "comparisons": rows,
    }


def _declare_winner(val_a: float, val_b: float, higher_is_better: bool) -> str:
    if abs(val_a - val_b) < 1e-6:
        return "Tie"
    if higher_is_better:
        return "Policy A" if val_a > val_b else "Policy B"
    return "Policy A" if val_a < val_b else "Policy B"


def compare_two_policies(
    policy_a_result: Dict[str, Any],
    policy_b_result: Dict[str, Any],
) -> Dict[str, Any]:
    """Compare two analyzed policies side-by-side and align clauses semantically."""
    ext_a = policy_a_result["extracted"]
    ext_b = policy_b_result["extracted"]
    health_a = policy_a_result["health"]
    health_b = policy_b_result["health"]
    risks_a = policy_a_result["risks"]
    risks_b = policy_b_result["risks"]

    room_score_a = 0 if ext_a.get("room_rent_capped") else 1
    room_score_b = 0 if ext_b.get("room_rent_capped") else 1

    rej_a = float(ext_a.get("insurer_profile", {}).get("overall_rejection_rate", 10.0))
    rej_b = float(ext_b.get("insurer_profile", {}).get("overall_rejection_rate", 10.0))

    matrix = [
        {
            "Feature": "Health Score",
            "Policy A": f"{health_a['score']}/100 (Grade {health_a['grade']})",
            "Policy B": f"{health_b['score']}/100 (Grade {health_b['grade']})",
            "Winner": _declare_winner(health_a["score"], health_b["score"], True),
        },
        {
            "Feature": "Room Rent Cap",
            "Policy A": str(ext_a.get("room_rent_cap", "No Cap")),
            "Policy B": str(ext_b.get("room_rent_cap", "No Cap")),
            "Winner": _declare_winner(room_score_a, room_score_b, True),
        },
        {
            "Feature": "Mandatory Co-Pay",
            "Policy A": f"{float(ext_a.get('co_pay_pct', 0.0)):.0f}%",
            "Policy B": f"{float(ext_b.get('co_pay_pct', 0.0)):.0f}%",
            "Winner": _declare_winner(
                float(ext_a.get("co_pay_pct", 0.0)),
                float(ext_b.get("co_pay_pct", 0.0)),
                False,
            ),
        },
        {
            "Feature": "PED Waiting Period",
            "Policy A": f"{int(ext_a.get('ped_waiting_months', 24))} months",
            "Policy B": f"{int(ext_b.get('ped_waiting_months', 24))} months",
            "Winner": _declare_winner(
                int(ext_a.get("ped_waiting_months", 24)),
                int(ext_b.get("ped_waiting_months", 24)),
                False,
            ),
        },
        {
            "Feature": "Zonal Penalty",
            "Policy A": f"{float(ext_a.get('out_of_zone_copay_pct', 0.0)):.0f}% ({ext_a.get('detected_zone', 'N/A')})",
            "Policy B": f"{float(ext_b.get('out_of_zone_copay_pct', 0.0)):.0f}% ({ext_b.get('detected_zone', 'N/A')})",
            "Winner": _declare_winner(
                float(ext_a.get("out_of_zone_copay_pct", 0.0)),
                float(ext_b.get("out_of_zone_copay_pct", 0.0)),
                False,
            ),
        },
        {
            "Feature": "IRDAI Rejection Rate",
            "Policy A": f"{rej_a:.1f}% ({ext_a.get('insurer_name', 'Unknown')})",
            "Policy B": f"{rej_b:.1f}% ({ext_b.get('insurer_name', 'Unknown')})",
            "Winner": _declare_winner(rej_a, rej_b, False),
        },
    ]

    clauses_a = _build_policy_clause_summaries(ext_a)
    clauses_b = _build_policy_clause_summaries(ext_b)
    keys = list(clauses_a.keys())
    sim_matrix, engine_used = _compute_similarity_matrix(
        [clauses_a[k] for k in keys],
        [clauses_b[k] for k in keys],
    )
    aligned_clauses: List[Dict[str, Any]] = []
    for idx, key in enumerate(keys):
        aligned_clauses.append(
            {
                "dimension": key.replace("_", " ").title(),
                "policy_a_clause": clauses_a[key],
                "policy_b_clause": clauses_b[key],
                "semantic_similarity": round(float(sim_matrix[idx, idx]), 4),
            }
        )

    risk_names_a = {r["risk_name"] for r in risks_a}
    risk_names_b = {r["risk_name"] for r in risks_b}
    only_in_a = sorted(risk_names_a - risk_names_b)
    only_in_b = sorted(risk_names_b - risk_names_a)
    shared_risks = sorted(risk_names_a & risk_names_b)

    score_delta = int(health_a["score"]) - int(health_b["score"])
    if score_delta > 0:
        overall_winner = "Policy A"
        verdict = f"Policy A leads by {score_delta} points ({health_a['score']} vs {health_b['score']}) with stronger consumer protection."
    elif score_delta < 0:
        overall_winner = "Policy B"
        verdict = f"Policy B leads by {abs(score_delta)} points ({health_b['score']} vs {health_a['score']}) with fewer financial traps."
    else:
        overall_winner = "Tie"
        verdict = f"Both policies are tied at {health_a['score']}/100; compare insurer claim settlement ratios and zonal terms."

    return {
        "engine": engine_used,
        "score_delta": score_delta,
        "overall_winner": overall_winner,
        "verdict": verdict,
        "comparison_matrix": matrix,
        "aligned_clauses": aligned_clauses,
        "only_in_a": only_in_a,
        "only_in_b": only_in_b,
        "shared_risks": shared_risks,
    }
