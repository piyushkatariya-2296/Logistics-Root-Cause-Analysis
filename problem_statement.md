# Problem Statement: On-Time Delivery (OTD) Decline Analysis

## Business Context
A fictional Kolkata-based freight trucking firm operates across **12 regional hubs** over a **24-month window ending 30 November 2026**. Management tracks **On-Time Delivery (OTD)** rate, defined as:

$$\text{OTD} = \frac{\text{Shipments Delivered by Promised Time}}{\text{Shipments Due}}$$

Over the **last two quarters (June–November 2026)**, overall OTD has fallen noticeably compared to the preceding 18-month baseline (December 2024 – May 2026). Different operations managers attribute the drop to competing causes (network restructuring, warehouse bottlenecks, aging fleet/breakdowns, longer routes, harder shipment mix, or festive volume surges).

## Objective
1. **Verify Measurement Integrity**: Rule out or quantify any measurement artefacts (hub renames, mixed UTC/IST/unlabeled timestamps, duplicate/out-of-order/missing scans, or promise-time/definition shifts).
2. **Locate the Decline**: Decompose OTD across time (week/month), hub, route, service type, and customer segment, separating **mix effects** from **rate effects** and **seasonal festive peaks** from **structural trend**.
3. **Test Pre-Registered Hypotheses (H1–H6)**: Evaluate practical significance using effect sizes, 95% confidence intervals, clustered standard errors (hub/route), and multiple-testing correction.
4. **Quantify Drivers**: Build an additive driver tree (mix/rate + Shapley decomposition) targeting ≥80% explained decline while reporting any unexplained residual honestly.
5. **Defend Causality & Build Early Warning**: Establish causal evidence for the top driver (timing, dose-response, DiD with parallel trends, placebos, confounder controls, reverse-causation checks) and design a baseline-calibrated early-warning monitor.

## Scope & Integrity Rules
- **Synthetic Data Disclosure**: If no external dataset is present in `./data`, synthetic data (~1.5M rows) is generated with a fixed random seed. All causal findings demonstrate methodological validity on simulated data and **do not** represent facts about any real-world company.
- **Ground Truth Isolation**: Planted causal truth is stored in `ground_truth/` and strictly isolated from all analysis and modeling phases, to be opened only in the final validation step.
- **Traceability**: Every numerical finding in memos and reports is sourced directly from `analysis.ipynb` execution outputs.
