from typing import Any, Dict, List

from fpdf import FPDF


def _sanitize_text(text: Any) -> str:
    cleaned = str(text)
    replacements = {
        "₹": "Rs. ",
        "–": "-",
        "—": "-",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "•": "*",
        "≥": ">=",
        "≤": "<=",
    }
    for src, dst in replacements.items():
        cleaned = cleaned.replace(src, dst)
    return cleaned.encode("latin-1", "replace").decode("latin-1")


class _AuditPDF(FPDF):
    def header(self) -> None:
        self.set_font("Helvetica", "B", 11)
        self.set_text_color(30, 58, 138)
        self.cell(0, 8, "ClauseRadar - Offline Insurance Policy Risk Audit Report", ln=True, align="L")
        self.set_draw_color(203, 213, 225)
        self.line(10, 18, 200, 18)
        self.ln(4)

    def footer(self) -> None:
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(0, 10, f"Generated 100% Offline by ClauseRadar | Page {self.page_no()}/2", align="C")


def generate_audit_pdf(
    extracted_data: Dict[str, Any],
    health_score: Dict[str, Any],
    flagged_risks: List[Dict[str, Any]],
) -> bytes:
    """Generate a clean 2-page PDF Audit Report using fpdf2 and return bytes."""
    pdf = _AuditPDF()
    pdf.set_auto_page_break(auto=True, margin=18)

    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(0, 10, "Executive Risk Summary", ln=True)

    score = health_score.get("score", 0)
    grade = health_score.get("grade", "N/A")
    insurer = _sanitize_text(extracted_data.get("insurer_name", "Unknown Insurer"))
    sum_insured = _sanitize_text(extracted_data.get("sum_insured_formatted", "Not Detected"))
    profile = extracted_data.get("insurer_profile", {})

    pdf.set_fill_color(241, 245, 249)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(95, 10, f"Policy Health Score: {score}/100 (Grade {grade})", border=1, fill=True)
    pdf.cell(95, 10, f"Sum Insured: {sum_insured}", border=1, fill=True, ln=True)

    pdf.set_font("Helvetica", "", 10)
    pdf.cell(95, 8, f"Detected Insurer: {insurer}", border=1)
    pdf.cell(95, 8, f"IRDAI Category: {_sanitize_text(profile.get('irdai_risk_category', 'N/A'))}", border=1, ln=True)
    pdf.cell(63, 8, f"Claim Settlement Ratio: {profile.get('claim_settlement_ratio', 0)}%", border=1)
    pdf.cell(63, 8, f"Overall Rejection: {profile.get('overall_rejection_rate', 0)}%", border=1)
    pdf.cell(64, 8, f"Incurred Claim Ratio: {profile.get('incurred_claim_ratio_icr', 0)}%", border=1, ln=True)
    pdf.ln(5)

    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(0, 8, "IRDAI Claim Rejection Slabs by Claim Amount", ln=True)
    slabs = profile.get("rejection_rate_by_claim_amount", {})
    active_bucket = extracted_data.get("sum_insured_bucket", "")

    slab_labels = [
        ("below_1_lakh", "Below Rs. 1 Lakh"),
        ("1_lakh_to_10_lakhs", "Rs. 1 Lakh - Rs. 10 Lakhs"),
        ("10_lakhs_to_1_crore", "Rs. 10 Lakhs - Rs. 1 Crore"),
        ("above_1_crore", "Above Rs. 1 Crore"),
    ]
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(226, 232, 240)
    pdf.cell(95, 7, "Claim Amount Slab", border=1, fill=True)
    pdf.cell(45, 7, "Rejection Rate", border=1, fill=True)
    pdf.cell(50, 7, "Policy Status", border=1, fill=True, ln=True)

    pdf.set_font("Helvetica", "", 9)
    for key, label in slab_labels:
        is_active = key == active_bucket
        pdf.set_fill_color(254, 243, 199) if is_active else pdf.set_fill_color(255, 255, 255)
        pdf.cell(95, 7, label, border=1, fill=is_active)
        pdf.cell(45, 7, f"{slabs.get(key, 'N/A')}%", border=1, fill=is_active)
        pdf.cell(50, 7, "ACTIVE POLICY SLAB" if is_active else "-", border=1, fill=is_active, ln=True)

    pdf.ln(3)
    pdf.set_font("Helvetica", "I", 9)
    pdf.set_text_color(180, 83, 9)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, 5, f"Scrutiny Alert: {_sanitize_text(profile.get('high_value_scrutiny_alert', ''))}")
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(0, 8, "Geographic & Zonal Coverage Alert", ln=True)
    zone = _sanitize_text(extracted_data.get("detected_zone", "N/A"))
    city = _sanitize_text(extracted_data.get("detected_city", "Not Specified"))
    zonal_copay = float(extracted_data.get("out_of_zone_copay_pct", 0.0))
    pdf.set_font("Helvetica", "", 10)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(
        pdf.epw,
        6,
        f"Detected Zone: {zone} | City: {city} | Out-of-Zone Co-Pay Penalty: {zonal_copay:.0f}%\n"
        + (
            "Warning: Treating in a higher metro zone triggers mandatory out-of-pocket deductions."
            if zonal_copay > 0
            else "No explicit out-of-zone co-pay penalty detected in extracted text."
        ),
    )

    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(0, 8, "Financial Extraction Matrix", ln=True)

    matrix_rows = [
        ("Daily Room Rent Cap", _sanitize_text(extracted_data.get("room_rent_cap", "No Cap")), "No Cap / Single Private AC"),
        ("ICU Limit", _sanitize_text(extracted_data.get("icu_limit", "At Actuals")), "At Actuals (100% SI)"),
        ("Mandatory Co-Payment", f"{float(extracted_data.get('co_pay_pct', 0.0)):.0f}%", "0% Co-Pay"),
        ("PED Waiting Period", f"{int(extracted_data.get('ped_waiting_months', 24))} months", "24 Months Max"),
        (
            "Pre / Post Hospitalization",
            f"{int(extracted_data.get('pre_hospitalization_days', 60))}d / {int(extracted_data.get('post_hospitalization_days', 90))}d",
            "60d Pre / 90d+ Post",
        ),
    ]
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(226, 232, 240)
    pdf.cell(60, 7, "Parameter", border=1, fill=True)
    pdf.cell(65, 7, "Extracted Policy Value", border=1, fill=True)
    pdf.cell(65, 7, "Industry Standard", border=1, fill=True, ln=True)

    pdf.set_font("Helvetica", "", 9)
    for param, val, std in matrix_rows:
        pdf.cell(60, 7, param, border=1)
        pdf.cell(65, 7, val, border=1)
        pdf.cell(65, 7, std, border=1, ln=True)

    pdf.ln(5)
    pdf.set_font("Helvetica", "B", 14)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(0, 8, f"Top Flagged Clause Risks ({len(flagged_risks)} Detected)", ln=True)

    if not flagged_risks:
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 8, "No high-risk clauses exceeded the configured similarity threshold.", ln=True)
    else:
        for idx, risk in enumerate(flagged_risks[:6], start=1):
            pdf.set_font("Helvetica", "B", 10)
            pdf.set_text_color(185, 28, 28) if risk["risk_weight"] >= 8 else pdf.set_text_color(180, 83, 9)
            pdf.cell(
                0,
                6,
                _sanitize_text(
                    f"{idx}. {risk['risk_name']} (Weight: {risk['risk_weight']}/10 | Page {risk['page_number']} | Est. Cases: {risk['est_past_cases']:,})"
                ),
                ln=True,
            )
            pdf.set_font("Helvetica", "", 8.5)
            pdf.set_text_color(51, 65, 85)
            snippet = _sanitize_text(risk["extracted_line"][:220])
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 4.5, f"Clause: \"{snippet}\"")
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 4.5, f"Citation: {_sanitize_text(risk['landmark_citation'])}")
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 4.5, f"Action: {_sanitize_text(risk['recommendation'])}")
            pdf.ln(2)

    raw_output = pdf.output(dest="S")
    if isinstance(raw_output, str):
        return raw_output.encode("latin-1")
    return bytes(raw_output)
