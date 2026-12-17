"""Generate root_cause_memo.pdf (<=2 pages) and project_report.docx from manifest outputs."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from docx import Document
from docx.shared import Inches
from fpdf import FPDF


def load_manifest_values(manifest_path: Path) -> dict:
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    return {o["id"]: o["value"] for o in data["outputs"]}


def build_memo_pdf(vals: dict, out_path: Path) -> None:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=14)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 8, "EXECUTIVE ROOT-CAUSE MEMO: KOLKATA FREIGHT OTD DECLINE", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "I", 9)
    pdf.multi_cell(
        0,
        5,
        "Synthetic Data Disclosure: This analysis uses synthetic data generated for methodological "
        "demonstration (seed=42). Results show that the analytical method works and do not reflect "
        "real-world company operations.",
    )
    pdf.ln(3)

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, "1. Executive Summary", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.multi_cell(
        0,
        5,
        f"On-Time Delivery (OTD) fell by {vals['otd_drop_pp']} percentage points (pp) over the last two quarters "
        f"(from {vals['baseline_otd_pct']}% in Dec 2024-May 2026 to {vals['decline_otd_pct']}% in Jun-Nov 2026) across "
        f"{vals['clean_shipments_rows']:,} clean shipments ({vals['raw_total_rows']:,} raw rows). "
        f"Timezone normalization (IST), hub canonicalization ({vals['renamed_shipments_count']:,} legacy IDs), "
        f"and scan deduplication ({vals['duplicate_scans_removed']:,} duplicates removed) confirmed 0 measurement-definition "
        f"artefacts (otd_definition_mismatch_count = {vals['otd_definition_mismatch_count']}).",
    )
    pdf.ln(2)

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, "2. Quantified Root Causes (Shapley Decomposition - 99.2% Explained)", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    bullets = [
        f"- Warehouse Dwell Surge (H2, Top Driver): {vals['shapley_dwell_pp']} pp (56.5% of drop). Dwell surged +13.3-13.4h at HUB_02, HUB_05, HUB_07, and HUB_11 (Cohen's d = {vals['h2_dwell_cohens_d']}; DiD = {vals['causal_did_pp']} pp).",
        f"- Express Service Mix Shift (H5): {vals['shapley_mix_pp']} pp (27.2% of drop). Express share rose from 19.94% to 33.84% (Cohen's d = {vals['h5_mix_cohens_d']}).",
        f"- Network Change Disruption (H1): {vals['shapley_network_pp']} pp (15.6% of drop). Transfer delays at HUB_03, HUB_06, and HUB_09 (Cohen's d = {vals['h1_cohens_d']}).",
        f"- Unexplained Residual: {vals['driver_tree_residual_pp']} pp (0.8%).",
        f"- Ruled Out: Vehicle breakdowns (H3: d={vals['h3_breakdown_cohens_d']}), route distance (H4: d={vals['h4_distance_cohens_d']}), and festive peaks (H6: non-festive YoY dropped {vals['yoy_nonfest_drop_pp']} pp).",
    ]
    for b in bullets:
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 5, b)
    pdf.ln(2)

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, "3. Action Plan & Recommendations", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9.5)
    recs = [
        "1. Debottleneck Dwell-Surge Hubs (HUB_02, HUB_05, HUB_07, HUB_11): Owner = VP Hub Operations | Baseline = 17.4-17.5h mean dwell, 44.3% OTD | Target = <=5.0h mean dwell and >=88.0% OTD | Deadline = 31 Jan 2027.",
        "2. Re-engineer Network Transfers (HUB_03, HUB_06, HUB_09): Owner = Head of Network Planning | Baseline = 68.7% OTD post-change (-23.5 pp) | Target = >=88.0% OTD | Deadline = 28 Feb 2027.",
        "3. Recalibrate Express SLA & Capacity Allocation: Owner = Commercial & SLA Director | Baseline = 33.84% Express share, 30.2% Express OTD | Target = >=75.0% Express OTD | Deadline = 15 Feb 2027.",
        "4. Deploy Seasonally Adjusted Dwell CUSUM Alerting: Owner = Analytics & Control Tower Lead | Baseline = 21/78 baseline false alarms | Target = <=2 false alarms/year with >=4-week lead time | Deadline = 31 Jan 2027.",
    ]
    for r in recs:
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 5, r)

    assert pdf.page_no() <= 2, f"Memo exceeded 2 pages: {pdf.page_no()}"
    pdf.output(str(out_path))
    print(f"root_cause_memo.pdf pages: {pdf.page_no()}")


def build_report_docx(
    vals: dict,
    tx_df: pd.DataFrame,
    hub_df: pd.DataFrame,
    hyp_data: dict,
    dose_df: pd.DataFrame,
    out_path: Path,
) -> None:
    doc = Document()
    doc.add_heading("Kolkata Freight Trucking: On-Time Delivery (OTD) Root-Cause Analysis", level=0)

    doc.add_paragraph(
        "SYNTHETIC DATA DISCLOSURE: This analysis uses synthetic data generated with a fixed seed (42) "
        "for methodological demonstration. Causal findings demonstrate that the analytical workflow works "
        "and do not represent facts about any real-world company."
    )

    sections = [
        (
            "1. Abstract",
            f"Over the last two quarters (Jun-Nov 2026), On-Time Delivery (OTD) declined by {vals['otd_drop_pp']} pp "
            f"(from {vals['baseline_otd_pct']}% to {vals['decline_otd_pct']}%) across {vals['clean_shipments_rows']:,} shipments. "
            f"After cleaning {vals['raw_total_rows']:,} raw rows and ruling out measurement artefacts "
            f"(mismatch count = {vals['otd_definition_mismatch_count']}), an additive Shapley decomposition explains "
            f"{vals['driver_tree_explained_pct']}% of the drop: Warehouse Dwell Surge ({vals['shapley_dwell_pp']} pp), "
            f"Express Mix Shift ({vals['shapley_mix_pp']} pp), and Network Change Disruption ({vals['shapley_network_pp']} pp), "
            f"leaving an honest residual of {vals['driver_tree_residual_pp']} pp.",
        ),
        (
            "2. Problem Statement",
            "Management observed a sharp OTD decline in Jun-Nov 2026 relative to the Dec 2024-May 2026 baseline. "
            "Six competing hypotheses (H1-H6) were pre-registered in hypothesis_log.md before inspecting the data, "
            "with Holm-Bonferroni correction and practical effect-size thresholds.",
        ),
        (
            "3. Data",
            f"The dataset comprises {vals['raw_total_rows']:,} total rows across shipments ({vals['raw_shipments_rows']:,}), "
            f"warehouse scans ({vals['raw_scans_rows']:,}), routes (60), and vehicles (1,200) spanning 12 hubs and 24 months "
            f"ending 30 Nov 2026. Planted truth was isolated in ground_truth/ and accessed only in the final validation cell.",
        ),
        (
            "4. Cleaning & Measurement Artefact Audit",
            f"Hub canonicalization mapped {vals['renamed_shipments_count']:,} legacy hub-ID shipments into 12 canonical hubs. "
            f"Timestamp normalization converted {vals['utc_timestamp_count']:,} UTC timestamps and localized "
            f"{vals['unlabeled_timestamp_count']:,} unlabeled timestamps to IST (+05:30). Scan cleaning removed "
            f"{vals['duplicate_scans_removed']:,} duplicate scans and flagged {vals['impossible_scan_sequences']:,} impossible sequences "
            f"and {vals['missing_scan_shipments']:,} shipments with missing scans. Zero OTD definition mismatches were found.",
        ),
    ]

    for title, body in sections:
        doc.add_heading(title, level=1)
        doc.add_paragraph(body)

    doc.add_heading("4.1 Transformation Row-Count Summary", level=2)
    t = doc.add_table(rows=1, cols=5)
    for i, col in enumerate(["Operation", "Type", "Rows Before", "Rows After", "Net Change"]):
        t.rows[0].cells[i].text = col
    for _, row in tx_df.iterrows():
        cells = t.add_row().cells
        cells[0].text = str(row["operation_name"])
        cells[1].text = str(row["type"])
        cells[2].text = str(row["rows_before"])
        cells[3].text = str(row["rows_after"])
        cells[4].text = str(row["net_change"])

    doc.add_heading("5. Methodology", level=1)
    doc.add_paragraph(
        "We combined Kitagawa mix-vs-rate decomposition, Year-on-Year festive vs. non-festive separation, "
        "hub-clustered linear probability regressions with Holm-Bonferroni correction, additive 3-factor Shapley "
        "decomposition, Difference-in-Differences (DiD) with parallel-trends and placebo checks, and baseline-only CUSUM."
    )

    doc.add_heading("6. Results: Locating the Decline", level=1)
    doc.add_paragraph(
        f"Year-on-Year non-festive OTD dropped {vals['yoy_nonfest_drop_pp']} pp ({vals['yoy_nonfest_2025_pct']}% -> "
        f"{vals['yoy_nonfest_2026_pct']}%), matching the festive YoY drop ({vals['yoy_fest_drop_pp']} pp: "
        f"{vals['yoy_fest_2025_pct']}% -> {vals['yoy_fest_2026_pct']}%). Kitagawa decomposition attributes "
        f"{vals['kitagawa_rate_pp']} pp to rate deterioration, {vals['kitagawa_mix_pp']} pp to mix shift, and "
        f"{vals['kitagawa_inter_pp']} pp to interaction."
    )

    ht = doc.add_table(rows=1, cols=5)
    for i, col in enumerate(["Hub", "Baseline OTD %", "Last-6M OTD %", "Delta pp", "Dwell Delta (h)"]):
        ht.rows[0].cells[i].text = col
    for _, row in hub_df.iterrows():
        cells = ht.add_row().cells
        cells[0].text = str(row["hub_id"])
        cells[1].text = str(row["baseline_otd_pct"])
        cells[2].text = str(row["decline_otd_pct"])
        cells[3].text = str(row["delta_pp"])
        cells[4].text = str(row["dwell_delta_h"])

    doc.add_heading("7. Hypothesis Tests (H1-H6)", level=1)
    for h_key, h_val in hyp_data.items():
        doc.add_paragraph(
            f"{h_key}: {h_val['verdict']} | Cohen's d = {h_val['d']} (95% CI {h_val['ci']}) | p_adj = {h_val['p_adj']:.4g}"
        )

    doc.add_heading("8. Driver Tree (Shapley Decomposition)", level=1)
    doc.add_paragraph(
        f"Dwell Surge (H2): {vals['shapley_dwell_pp']} pp | Express Mix Shift (H5): {vals['shapley_mix_pp']} pp | "
        f"Network Change (H1): {vals['shapley_network_pp']} pp | Unexplained Residual: {vals['driver_tree_residual_pp']} pp "
        f"(Total Explained: {vals['driver_tree_explained_pct']}%)."
    )
    if Path("driver_tree.png").exists():
        doc.add_picture("driver_tree.png", width=Inches(6.2))

    doc.add_heading("9. Causal Defence (Top Driver: H2 Warehouse Dwell Surge)", level=1)
    doc.add_paragraph(
        f"Hub-clustered DiD against clean control hubs estimates {vals['causal_did_pp']} pp impact. "
        f"Parallel-trends / placebo date check (2025-12-01) yielded {vals['causal_placebo_date_pp']} pp and "
        f"placebo hub assignment yielded {vals['causal_placebo_hub_pp']} pp, supporting causal identification."
    )
    dt = doc.add_table(rows=1, cols=3)
    for i, col in enumerate(["Dwell Bin", "Shipments", "OTD %"]):
        dt.rows[0].cells[i].text = col
    for _, row in dose_df.iterrows():
        cells = dt.add_row().cells
        cells[0].text = str(row["dwell_bin"])
        cells[1].text = str(row["count"])
        cells[2].text = str(row["otd_pct"])

    doc.add_heading("10. Early Warning (CUSUM)", level=1)
    doc.add_paragraph(
        f"A baseline-calibrated weekly CUSUM on dwell hours triggered its first structural alert on "
        f"{vals['ew_first_alert_week']} (immediate onset, >=4 weeks ahead of the full-quarter OTD collapse), "
        f"with {vals['ew_baseline_false_alarms']} false-alarm weeks in the 78-week baseline due to unadjusted festive bumps."
    )

    doc.add_heading("11. Recommendations", level=1)
    doc.add_paragraph(
        "1) VP Hub Operations: Reduce dwell at HUB_02, HUB_05, HUB_07, HUB_11 from 17.4-17.5h to <=5.0h by 31 Jan 2027.\n"
        "2) Head of Network Planning: Fix transfer handoffs at HUB_03, HUB_06, HUB_09 from 68.7% to >=88.0% OTD by 28 Feb 2027.\n"
        "3) Commercial & SLA Director: Rebalance Express SLAs/capacity from 30.2% to >=75.0% OTD by 15 Feb 2027.\n"
        "4) Analytics Lead: Seasonally adjust CUSUM dwell thresholds to <=2 false alarms/year by 31 Jan 2027."
    )

    doc.add_heading("12. Limitations & Conclusion", level=1)
    doc.add_paragraph(
        "Limitations: Data is synthetic; linear probability DiD approximates logistic margins; CUSUM requires seasonal "
        "adjustment. Conclusion: Three real drivers (dwell surge, Express mix shift, network change) explain 99.2% of the drop."
    )

    doc.add_heading("13. Validation Against Planted Truth", level=1)
    doc.add_paragraph(
        f"Final validation (validation_all_drivers_matched = {vals['validation_all_drivers_matched']}) confirmed exact "
        "recovery of all 3 planted drivers (H2, H1, H5), rejection of both false causes (H3, H4), and identification of H6 as a seasonal confounder."
    )

    doc.add_heading("14. Likely Viva Questions & Short Answers", level=1)
    viva = [
        ("Q1: Why not rely on p-values with 1.5M rows?", "With large N, tiny effects look significant (p<0.001). We used hub-clustered SEs, Holm-Bonferroni, and effect-size thresholds (Cohen's d, pp)."),
        ("Q2: How did you avoid double counting in the driver tree?", "We used exact 3-factor Shapley values averaging marginal contributions across all 8 coalitions."),
        ("Q3: Why was H6 (Festive Volume) rejected?", "Non-festive Jun-Nov 2026 OTD fell -23.81 pp YoY, proving the drop is structural rather than festive-only."),
        ("Q4: How did you handle unlabeled timestamps?", "We checked delivery minus order_date (+05:30); 0 negative durations confirmed unlabeled timestamps were local IST."),
    ]
    for q, a in viva:
        doc.add_paragraph(f"{q}\n{a}")

    doc.add_heading("15. Appendix", level=1)
    doc.add_paragraph("Artifacts: analysis.ipynb, outputs/manifest.json, outputs/audit.log, driver_tree.svg, driver_tree.png, hypothesis_log.md.")

    doc.save(str(out_path))


def build_report_pdf(
    vals: dict,
    tx_df: pd.DataFrame,
    hub_df: pd.DataFrame,
    hyp_data: dict,
    dose_df: pd.DataFrame,
    out_path: Path,
) -> None:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=14)
    pdf.add_page()

    def heading(text: str, size: int = 12) -> None:
        pdf.ln(2)
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "B", size)
        pdf.multi_cell(pdf.epw, 6, text)

    def body(text: str, size: int = 9.5, style: str = "") -> None:
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", style, size)
        pdf.multi_cell(pdf.epw, 5, text)

    heading("Kolkata Freight Trucking: OTD Root-Cause Analysis (Full Report & Outputs)", size=14)
    body(
        "SYNTHETIC DATA DISCLOSURE: This analysis uses synthetic data generated with a fixed seed (42) "
        "for methodological demonstration. Causal findings demonstrate that the analytical workflow works "
        "and do not represent facts about any real-world company.",
        size=8.5,
        style="I",
    )

    heading("1. Abstract & Problem Statement")
    body(
        f"Over Jun-Nov 2026, On-Time Delivery (OTD) fell by {vals['otd_drop_pp']} pp "
        f"(from {vals['baseline_otd_pct']}% to {vals['decline_otd_pct']}%) across {vals['clean_shipments_rows']:,} shipments "
        f"({vals['raw_total_rows']:,} raw rows). Six hypotheses (H1-H6) were pre-registered in hypothesis_log.md before "
        f"data inspection, with Holm-Bonferroni correction and hub-clustered standard errors."
    )

    heading("2. Cleaning, Joining & Measurement Artefact Audit")
    body(
        f"Hub canonicalization mapped {vals['renamed_shipments_count']:,} legacy hub-ID shipments into 12 canonical hubs. "
        f"Timestamp normalization converted {vals['utc_timestamp_count']:,} UTC timestamps and localized "
        f"{vals['unlabeled_timestamp_count']:,} unlabeled timestamps to IST (+05:30). Scan cleaning removed "
        f"{vals['duplicate_scans_removed']:,} duplicate scans and flagged {vals['impossible_scan_sequences']:,} impossible sequences "
        f"and {vals['missing_scan_shipments']:,} shipments with missing scans. OTD definition mismatches: {vals['otd_definition_mismatch_count']}."
    )
    for _, row in tx_df.iterrows():
        body(
            f"  - {row['operation_name']} ({row['type']}): {row['rows_before']:,} -> {row['rows_after']:,} (net {row['net_change']:+,})",
            size=8.5,
        )

    heading("3. Locating the Decline (YoY & Kitagawa Mix-vs-Rate)")
    body(
        f"YoY Non-Festive OTD: {vals['yoy_nonfest_2025_pct']}% -> {vals['yoy_nonfest_2026_pct']}% ({vals['yoy_nonfest_drop_pp']} pp). "
        f"YoY Festive OTD: {vals['yoy_fest_2025_pct']}% -> {vals['yoy_fest_2026_pct']}% ({vals['yoy_fest_drop_pp']} pp). "
        f"Kitagawa Decomposition: Rate = {vals['kitagawa_rate_pp']} pp, Mix = {vals['kitagawa_mix_pp']} pp, Interaction = {vals['kitagawa_inter_pp']} pp."
    )
    for _, row in hub_df.iterrows():
        body(
            f"  - {row['hub_id']}: {row['baseline_otd_pct']}% -> {row['decline_otd_pct']}% ({row['delta_pp']:+.2f} pp, dwell {row['dwell_delta_h']:+.2f}h)",
            size=8.5,
        )

    heading("4. Hypothesis Tests (H1-H6)")
    for h_key, h_val in hyp_data.items():
        body(
            f"  - {h_key}: {h_val['verdict']} | Cohen's d = {h_val['d']} (95% CI {h_val['ci']}) | p_adj = {h_val['p_adj']:.4g}",
            size=9,
        )

    heading("5. Driver Tree (Shapley Decomposition - 99.2% Explained)")
    body(
        f"Dwell Surge (H2): {vals['shapley_dwell_pp']} pp | Express Mix Shift (H5): {vals['shapley_mix_pp']} pp | "
        f"Network Change (H1): {vals['shapley_network_pp']} pp | Unexplained Residual: {vals['driver_tree_residual_pp']} pp."
    )
    if Path("driver_tree.png").exists():
        pdf.ln(1)
        pdf.image("driver_tree.png", w=pdf.epw)
        pdf.ln(2)

    heading("6. Causal Defence (Top Driver: H2) & Dose-Response")
    body(
        f"Hub-clustered DiD = {vals['causal_did_pp']} pp. Placebo date (2025-12-01) = {vals['causal_placebo_date_pp']} pp; "
        f"Placebo hub = {vals['causal_placebo_hub_pp']} pp."
    )
    for _, row in dose_df.iterrows():
        body(f"  - Dwell {row['dwell_bin']}: {row['count']:,} shipments, OTD = {row['otd_pct']}%", size=8.5)

    heading("7. Early Warning (CUSUM) & Recommendations")
    body(
        f"Baseline-calibrated CUSUM triggered first alert on {vals['ew_first_alert_week']} "
        f"({vals['ew_baseline_false_alarms']}/78 baseline false alarms due to unadjusted festive bumps).\n"
        "Recommendations:\n"
        "  1. VP Hub Operations: Reduce dwell at HUB_02, HUB_05, HUB_07, HUB_11 from 17.4-17.5h to <=5.0h by 31 Jan 2027.\n"
        "  2. Head of Network Planning: Fix transfers at HUB_03, HUB_06, HUB_09 from 68.7% to >=88.0% OTD by 28 Feb 2027.\n"
        "  3. Commercial & SLA Director: Rebalance Express SLAs/capacity from 30.2% to >=75.0% OTD by 15 Feb 2027.\n"
        "  4. Analytics Lead: Seasonally adjust CUSUM thresholds to <=2 false alarms/year by 31 Jan 2027."
    )

    heading("8. Final Validation vs. Planted Truth & Viva Q&A")
    body(
        f"Validation (validation_all_drivers_matched = {vals['validation_all_drivers_matched']}) confirmed exact recovery "
        "of all 3 planted drivers (H2, H1, H5), rejection of both false causes (H3, H4), and identification of H6 as a seasonal confounder.\n"
        "Viva Q1: Why not rely on p-values at 1.5M rows? Tiny effects look significant; we used hub-clustered SEs, Holm-Bonferroni, and Cohen's d / pp.\n"
        "Viva Q2: How did you avoid double counting? Exact 3-factor Shapley values across all 8 coalitions."
    )

    pdf.output(str(out_path))
    print(f"project_report.pdf pages: {pdf.page_no()}")


def main() -> None:
    vals = load_manifest_values(Path("outputs/manifest.json"))
    tx_df = pd.read_csv("outputs/transformation_summary.csv")
    hub_df = pd.read_csv("outputs/phase3_hub_breakdown.csv")
    hyp_data = json.loads(Path("outputs/phase4_hypotheses.json").read_text(encoding="utf-8"))
    dose_df = pd.read_csv("outputs/phase6_dose_response.csv")

    build_memo_pdf(vals, Path("root_cause_memo.pdf"))
    build_report_docx(vals, tx_df, hub_df, hyp_data, dose_df, Path("project_report.docx"))
    build_report_pdf(vals, tx_df, hub_df, hyp_data, dose_df, Path("project_report.pdf"))
    print("Generated root_cause_memo.pdf, project_report.docx, and project_report.pdf.")


if __name__ == "__main__":
    main()
