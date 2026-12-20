from typing import Any, Dict, List

import pandas as pd
import streamlit as st
from fpdf import FPDF

from modules.comparator import (
    calculate_health_score,
    compare_against_benchmark,
    compare_two_policies,
)
from modules.extractor import analyze_document
from modules.report_generator import generate_audit_pdf
from modules.risk_classifier import classify_risks

st.set_page_config(
    page_title="ClauseRadar — Offline Insurance Policy Risk Auditor",
    page_icon=":material/shield:",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _build_demo_pdf_bytes(variant: str = "A") -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 13)
    if variant == "A":
        lines = [
            "STAR HEALTH AND ALLIED INSURANCE CO. LTD.",
            "Policy Schedule: Family Health Optima Insurance Plan",
            "Policyholder City: Dehradun | Zone B | Sum Insured: Rs. 15 Lakhs",
            "",
            "1. Room Rent & ICU: Daily room rent boarding and nursing expenses capped at 1% of sum insured per day.",
            "2. Proportionate Deduction: If insured opts for higher room category all linked charges reduced proportionately.",
            "3. Pre-Existing Diseases: Pre-existing diseases shall be covered after 36 months of continuous coverage.",
            "4. Zonal Co-Payment: Zonal co-payment of 20% applicable if treatment is taken in Zone A metro cities.",
            "5. Mandatory Co-Payment: Co-payment of 10% applicable on admissible claims.",
            "6. Consumables: Non-medical expenses and consumables listed in annexure are excluded from admissible claim.",
            "7. Specific Illnesses: 24 months waiting period for specific illnesses like cataract hernia piles and joint replacement.",
            "8. Pre-hospitalization 30 days and post-hospitalization 60 days covered.",
        ]
    else:
        lines = [
            "HDFC ERGO GENERAL INSURANCE COMPANY LIMITED",
            "Policy Schedule: Optima Secure Comprehensive Health Plan",
            "Policyholder City: Mumbai | Zone A | Sum Insured: Rs. 20 Lakhs",
            "",
            "1. Room Rent & ICU: No room rent capping; any room category and ICU covered at actuals up to sum insured.",
            "2. Co-Payment: Zero co-pay across all age groups and network hospitals.",
            "3. Pre-Existing Diseases: Pre-existing disease waiting period of 24 months from policy inception.",
            "4. Zonal Coverage: Pan-India single zone coverage with 0% out-of-zone co-payment penalty.",
            "5. Consumables: All surgical consumables and non-medical expenses covered under base plan.",
            "6. Restoration: Unlimited restoration of 100% sum insured for same and unrelated illness.",
            "7. Hospitalization Window: Pre-hospitalization 60 days and post-hospitalization 180 days covered.",
            "8. Intimation: Planned hospitalization requires 48 hours prior intimation to TPA.",
        ]
    pdf.cell(0, 10, lines[0], new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    for line in lines[1:]:
        if not line:
            pdf.ln(4)
            continue
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 7, line, new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


@st.cache_data(show_spinner=False)
def _run_pipeline(pdf_bytes: bytes, threshold: float) -> Dict[str, Any]:
    extracted = analyze_document(pdf_bytes)
    risks = classify_risks(extracted["pages"], threshold=threshold)
    health = calculate_health_score(extracted, risks)
    benchmark = compare_against_benchmark(extracted)
    return {
        "extracted": extracted,
        "risks": risks,
        "health": health,
        "benchmark": benchmark,
    }


def _render_landing_page(mode: str) -> bool:
    with st.container(border=True):
        hero_left, hero_right = st.columns([2.2, 1], vertical_alignment="center")
        with hero_left:
            st.markdown("## :material/radar: Detect Hidden Insurance Traps Before You Claim")
            st.markdown(
                "Upload any Indian health or life insurance policy PDF to uncover **room rent caps**, "
                "**proportionate deductions**, **zonal co-pay penalties**, **PED waiting traps**, and "
                "**IRDAI claim rejection risks** — running **100% offline** on your machine."
            )
            st.caption("Zero cloud APIs · Local PyMuPDF + TF-IDF + MiniLM · Instant 2-page PDF Audit Export")
        with hero_right:
            with st.container(border=True):
                st.metric("Local Risk Categories", "18 Clauses", "NCDRC & Ombudsman Cited")
                st.metric("IRDAI Insurer Benchmarks", "10 Insurers", "4 Claim-Amount Slabs")

    st.subheader("What ClauseRadar Audits")
    c1, c2, c3 = st.columns(3)
    with c1:
        with st.container(border=True, height="stretch"):
            st.markdown("#### :material/analytics: IRDAI Rejection Intelligence")
            st.write(
                "Identifies your insurer from page 1 and maps your Sum Insured to real-world "
                "claim settlement ratios, ICR, and slab-wise rejection rates."
            )
    with c2:
        with st.container(border=True, height="stretch"):
            st.markdown("#### :material/gavel: Fine-Print Risk Radar")
            st.write(
                "Scans every sentence for 18 high-risk traps—like proportionate deduction, "
                "consumables exclusions, and sub-limits—with landmark legal citations."
            )
    with c3:
        with st.container(border=True, height="stretch"):
            st.markdown("#### :material/compare_arrows: Semantic Policy Comparator")
            st.write(
                "Compares your policy against consumer-friendly benchmarks or pits two policies "
                "head-to-head with a clear Health Score delta and winner matrix."
            )

    st.subheader("Get Started in 3 Steps")
    s1, s2, s3 = st.columns(3)
    s1.info("**1. Upload PDF** — Drop your policy wording or schedule above.", icon=":material/upload_file:")
    s2.info("**2. Run Offline Audit** — Click Analyze or try our instant sample.", icon=":material/play_circle:")
    s3.info("**3. Export Report** — Download a 2-page executive PDF summary.", icon=":material/download:")

    demo_label = (
        "Try Instant Demo Audit (Star Health Sample)"
        if mode == "Single Policy Audit"
        else "Try Instant Demo Comparison (Star Health vs HDFC ERGO)"
    )
    return st.button(demo_label, type="primary", icon=":material/bolt:")


def _render_single_audit(result: Dict[str, Any]) -> None:
    ext = result["extracted"]
    health = result["health"]
    risks = result["risks"]
    benchmark = result["benchmark"]
    profile = ext["insurer_profile"]

    st.subheader("1. Executive Summary & Insurer Reliability")
    score = health["score"]
    grade = health["grade"]

    with st.container(border=True):
        col_score, col_m1, col_m2, col_m3, col_m4 = st.columns([1.6, 1.1, 1, 1, 1])
        with col_score:
            st.metric("Policy Health Score", f"{score} / 100", f"Grade {grade}")
            st.progress(score / 100.0)
            if health["penalties"]:
                penalty_text = ", ".join(f"{k}: -{v}" for k, v in health["penalties"].items())
                st.caption(f"Penalties: {penalty_text}")
            else:
                st.caption("Zero major structural penalties detected.")

        col_m1.metric("Detected Insurer", ext["insurer_name"], profile["irdai_risk_category"])
        col_m2.metric("Claim Settlement Ratio", f"{profile['claim_settlement_ratio']:.1f}%")
        col_m3.metric("Overall Rejection Rate", f"{profile['overall_rejection_rate']:.1f}%")
        col_m4.metric("Incurred Claim Ratio", f"{profile['incurred_claim_ratio_icr']:.1f}%")

    st.subheader("2. Claim Rejection Slabs by Claim Amount")
    slabs = profile["rejection_rate_by_claim_amount"]
    active_bucket = ext["sum_insured_bucket"]
    slab_meta = [
        ("below_1_lakh", "< ₹1 Lakh"),
        ("1_lakh_to_10_lakhs", "₹1L – ₹10L"),
        ("10_lakhs_to_1_crore", "₹10L – ₹1Cr"),
        ("above_1_crore", "> ₹1 Crore"),
    ]
    slab_rows = [
        {
            "Claim Amount Slab": label,
            "Rejection Rate (%)": f"{slabs.get(key, 0.0)}%",
            "Policy Match": "ACTIVE POLICY BUCKET" if key == active_bucket else "—",
        }
        for key, label in slab_meta
    ]
    slab_df = pd.DataFrame(slab_rows)

    def _highlight_active(row: pd.Series) -> List[str]:
        if row["Policy Match"] == "ACTIVE POLICY BUCKET":
            return ["background-color: #FEF3C7; font-weight: bold; color: #92400E"] * len(row)
        return [""] * len(row)

    st.dataframe(slab_df.style.apply(_highlight_active, axis=1), width="stretch", hide_index=True)
    st.warning(
        f"Active Sum Insured ({ext['sum_insured_formatted']}) has a tier rejection rate of "
        f"**{profile['tier_rejection_rate']:.1f}%**. {profile['high_value_scrutiny_alert']}",
        title="High-Value Scrutiny Alert",
        icon=":material/warning:",
    )

    st.subheader("3. Geographic & Zonal Coverage Alert")
    zone = ext["detected_zone"]
    city = ext["detected_city"]
    zonal_copay = float(ext["out_of_zone_copay_pct"])
    if zonal_copay > 0:
        st.error(
            f"Out-of-zone hospitalization carries a mandatory **{zonal_copay:.0f}% co-payment penalty**. "
            f"Treating in a higher-tier metro city (e.g., Delhi or Mumbai) triggers {zonal_copay:.0f}% out-of-pocket deductions.",
            title=f"Zonal Co-Pay Trap Detected ({zone} | City: {city})",
            icon=":material/location_off:",
        )
    else:
        st.success(
            "No explicit out-of-zone co-payment penalty was detected in the extracted policy wording.",
            title=f"Zone Status: {zone} (Detected City: {city})",
            icon=":material/location_on:",
        )

    st.subheader(f"4. Flagged Risk Cards ({len(risks)} Clauses Identified)")
    if not risks:
        st.info("No clauses exceeded the current risk similarity threshold. Try lowering the threshold in the sidebar.")
    else:
        for risk in risks:
            weight = risk["risk_weight"]
            if weight >= 8:
                severity_label = "HIGH RISK"
                badge = "🔴"
            elif weight >= 6:
                severity_label = "MEDIUM RISK"
                badge = "🟠"
            else:
                severity_label = "LOW RISK"
                badge = "🟡"

            header = (
                f"{badge} [{severity_label}] {risk['risk_name']} — "
                f"Weight {weight}/10 | Page {risk['page_number']} | "
                f"Similarity {risk['similarity_score']:.2f}"
            )
            with st.expander(header, expanded=(weight >= 8)):
                st.markdown(f"**Extracted Clause (Page {risk['page_number']}):**")
                st.code(risk["extracted_line"], language=None)
                c1, c2 = st.columns(2)
                c1.markdown(f"**Est. Past Dispute Cases:** `{risk['est_past_cases']:,}`")
                c2.markdown(f"**Landmark Citation:** {risk['landmark_citation']}")
                st.markdown(f"**Typical Outcome:** {risk['common_outcome']}")
                st.success(f"**Recommendation:** {risk['recommendation']}")

    st.subheader("5. Key Policy Extraction Matrix & Benchmark Alignment")
    matrix_df = pd.DataFrame(
        [
            {"Parameter": "Sum Insured", "Extracted Value": ext["sum_insured_formatted"], "Industry Standard": "Rs. 10 Lakhs+"},
            {"Parameter": "Daily Room Rent Cap", "Extracted Value": ext["room_rent_cap"], "Industry Standard": "No Cap / Single Private AC"},
            {"Parameter": "ICU Limit", "Extracted Value": ext["icu_limit"], "Industry Standard": "At Actuals (100% SI)"},
            {"Parameter": "Mandatory Co-Payment", "Extracted Value": f"{ext['co_pay_pct']:.0f}%", "Industry Standard": "0% Co-Pay"},
            {"Parameter": "PED Waiting Period", "Extracted Value": f"{ext['ped_waiting_months']} months", "Industry Standard": "24 Months Max"},
            {
                "Parameter": "Pre / Post Hospitalization",
                "Extracted Value": f"{ext['pre_hospitalization_days']}d / {ext['post_hospitalization_days']}d",
                "Industry Standard": "60d Pre / 90d+ Post",
            },
        ]
    )
    st.dataframe(matrix_df, width="stretch", hide_index=True)

    with st.expander(f"Semantic Benchmark Comparison (Engine: {benchmark['engine']})"):
        bench_df = pd.DataFrame(benchmark["comparisons"])
        st.dataframe(bench_df, width="stretch", hide_index=True)

    st.subheader("6. Export 2-Page Risk Audit Report")
    pdf_bytes = generate_audit_pdf(ext, health, risks)
    st.download_button(
        label="Download 2-Page PDF Audit Report",
        data=pdf_bytes,
        file_name=f"ClauseRadar_Audit_{ext['insurer_name'].replace(' ', '_')}.pdf",
        mime="application/pdf",
        type="primary",
        icon=":material/download:",
    )


def _render_dual_comparison(res_a: Dict[str, Any], res_b: Dict[str, Any]) -> None:
    comp = compare_two_policies(res_a, res_b)

    st.subheader("Dual Policy Verdict & Health Score Delta")
    delta = comp["score_delta"]
    with st.container(border=True):
        c1, c2, c3 = st.columns(3)
        c1.metric("Policy A Health Score", f"{res_a['health']['score']}/100", f"Grade {res_a['health']['grade']}")
        c2.metric("Policy B Health Score", f"{res_b['health']['score']}/100", f"Grade {res_b['health']['grade']}")
        c3.metric("Score Delta (A - B)", f"{delta:+d} pts", f"Winner: {comp['overall_winner']}")

    st.info(f"{comp['verdict']} (Semantic Engine: `{comp['engine']}`)", title="Comparison Verdict", icon=":material/balance:")

    st.subheader("Side-by-Side Winner Matrix")
    st.dataframe(pd.DataFrame(comp["comparison_matrix"]), width="stretch", hide_index=True)

    st.subheader("Semantic Clause Alignment")
    st.dataframe(pd.DataFrame(comp["aligned_clauses"]), width="stretch", hide_index=True)

    st.subheader("Key Risk Differences")
    r1, r2, r3 = st.columns(3)
    with r1:
        with st.container(border=True, height="stretch"):
            st.markdown("**Risks Only in Policy A**")
            if comp["only_in_a"]:
                for item in comp["only_in_a"]:
                    st.write(f"- {item}")
            else:
                st.caption("None")
    with r2:
        with st.container(border=True, height="stretch"):
            st.markdown("**Risks Only in Policy B**")
            if comp["only_in_b"]:
                for item in comp["only_in_b"]:
                    st.write(f"- {item}")
            else:
                st.caption("None")
    with r3:
        with st.container(border=True, height="stretch"):
            st.markdown("**Shared Risks**")
            if comp["shared_risks"]:
                for item in comp["shared_risks"]:
                    st.write(f"- {item}")
            else:
                st.caption("None")


def main() -> None:
    st.title(":material/shield: ClauseRadar")
    st.caption("100% Offline, Privacy-First Indian Insurance Policy Risk Auditor & Clause Comparator")

    with st.sidebar:
        st.header("Audit Configuration")
        mode = st.segmented_control(
            "Audit Mode",
            ["Single Policy Audit", "Compare Two Policies"],
            default="Single Policy Audit",
        )
        if mode is None:
            mode = "Single Policy Audit"

        threshold = st.slider(
            "Risk Sensitivity Threshold (TF-IDF)",
            min_value=0.15,
            max_value=0.50,
            value=0.28,
            step=0.01,
        )
        use_demo = st.toggle("Use Sample Demo Policies", value=False)
        st.divider()
        st.caption("Zero cloud APIs. All PDF parsing, TF-IDF matching, MiniLM embeddings, and IRDAI lookups run locally.")

    if mode == "Single Policy Audit":
        uploaded = st.file_uploader("Upload Health/Life Insurance Policy PDF", type=["pdf"])
        analyze_clicked = st.button("Analyze Document", type="primary", icon=":material/search_check:", disabled=(uploaded is None and not use_demo))

        if uploaded is None and not use_demo:
            if _render_landing_page(mode):
                st.session_state["demo_active_single"] = True
        if analyze_clicked or use_demo or st.session_state.get("demo_active_single", False):
            if uploaded is not None:
                st.session_state["demo_active_single"] = False
                pdf_bytes = uploaded.read()
            elif use_demo or st.session_state.get("demo_active_single", False):
                pdf_bytes = _build_demo_pdf_bytes("A")
            else:
                return
            with st.spinner("Running offline structural extraction, TF-IDF risk audit, and IRDAI scoring..."):
                result = _run_pipeline(pdf_bytes, threshold)
            _render_single_audit(result)
    else:
        col_a, col_b = st.columns(2)
        with col_a:
            file_a = st.file_uploader("Upload Policy A (PDF)", type=["pdf"], key="policy_a")
        with col_b:
            file_b = st.file_uploader("Upload Policy B (PDF)", type=["pdf"], key="policy_b")

        both_uploaded = file_a is not None and file_b is not None
        if not both_uploaded and not use_demo:
            if _render_landing_page(mode):
                st.session_state["demo_active_dual"] = True

        if both_uploaded:
            st.session_state["demo_active_dual"] = False
            with st.spinner("Auditing and aligning both policies offline..."):
                res_a = _run_pipeline(file_a.read(), threshold)
                res_b = _run_pipeline(file_b.read(), threshold)
            _render_dual_comparison(res_a, res_b)
        elif use_demo or st.session_state.get("demo_active_dual", False):
            with st.spinner("Auditing and aligning demo policies offline..."):
                res_a = _run_pipeline(_build_demo_pdf_bytes("A"), threshold)
                res_b = _run_pipeline(_build_demo_pdf_bytes("B"), threshold)
            _render_dual_comparison(res_a, res_b)


if __name__ == "__main__":
    main()
