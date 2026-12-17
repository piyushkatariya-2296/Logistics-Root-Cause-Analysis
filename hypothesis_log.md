# Pre-Registered Hypothesis Log

**Status Legend**: `Pending` | `Supported` | `Rejected` | `Inconclusive`  
**Multiple Testing Correction**: Holm-Bonferroni across the 6 primary hypotheses ($\alpha = 0.05$).  
**Practical Significance Rule**: With 500,000 shipments (~1.5M total rows), p-values alone are insufficient. A hypothesis requires both statistical significance (hub-clustered SEs, Holm-Bonferroni adjusted $p < 0.05$) **and** a meaningful practical effect size ($|\Delta \text{OTD}| \ge 1.0\text{ pp}$ or $|\text{Cohen's } d| \ge 0.10$) to be marked `Supported`.

---

## H1: Network Change Disruption
- **Statement**: The network change added transfers or disruption at affected hubs, lowering OTD.
- **Primary Test**: Difference-in-differences / hub-clustered linear probability regression & two-sample comparison (`network_changed = 1` vs `0`).
- **Comparison Group**: Affected hubs (`HUB_03`, `HUB_06`, `HUB_09`) post-change vs. unaffected hubs.
- **Rejection Criterion**: Reject if adjusted $p \ge 0.05$ OR affected-hub effect $< 1.0\text{ pp}$.
- **Evidence**: Cohen's $d = -0.526$ (95% CI $[-0.537, -0.515]$), hub-clustered $\beta = -16.99\text{ pp}$, $p_{\text{adj}} < 10^{-4}$. Hub breakdown confirms `HUB_03` ($-23.69\text{ pp}$), `HUB_06` ($-23.43\text{ pp}$), `HUB_09` ($-23.48\text{ pp}$).
- **Status**: `Supported`

## H2: Warehouse Dwell Time Increase
- **Statement**: Warehouse dwell time rose at specific hubs, directly causing late dispatches and lower OTD.
- **Primary Test**: Two-sample t-test (Cohen's *d* + 95% CI) on dwell hours + hub-clustered regression of OTD on excess dwell hours.
- **Comparison Group**: Last 6 months vs. baseline 18 months across all 12 hubs.
- **Rejection Criterion**: Reject if dwell time did not increase practically ($\text{Cohen's } d < 0.10$) OR marginal effect on OTD is $< 1.0\text{ pp}$.
- **Evidence**: Dwell time surged with Cohen's $d = 1.139$ (95% CI $[1.132, 1.146]$), hub-clustered marginal effect $\beta = -3.36\text{ pp/hour}$, $p_{\text{adj}} < 10^{-4}$. Four hubs (`HUB_02`, `HUB_05`, `HUB_07`, `HUB_11`) jumped by $+13.3\text{–}13.4\text{ hours}$ and fell by $-48.0\text{ to }-49.1\text{ pp}$ in OTD.
- **Status**: `Supported`

## H3: Vehicle Breakdowns & Fleet Age
- **Statement**: Increased vehicle breakdowns or aging fleet drove higher transit delays and lower OTD.
- **Primary Test**: Two-sample t-test on breakdown rate (last 6 months vs. baseline) + hub-clustered regression controlling for vehicle age.
- **Comparison Group**: Last 6 months vs. baseline 18 months.
- **Rejection Criterion**: Reject if breakdown rate change has $|\text{Cohen's } d| < 0.10$ or $p_{\text{adj}} \ge 0.05$.
- **Evidence**: Breakdown rate was virtually unchanged: $2.22\%$ baseline vs. $2.25\%$ decline period (Cohen's $d = 0.002$, 95% CI $[-0.004, 0.009]$, $p_{\text{adj}} = 0.893$).
- **Status**: `Rejected`

## H4: Route Changes & Longer Distances
- **Statement**: Route changes or longer distances increased transit times and reduced OTD.
- **Primary Test**: Two-sample t-test on route distance (last 6 months vs. baseline) + hub-clustered regression.
- **Comparison Group**: Last 6 months vs. baseline 18 months.
- **Rejection Criterion**: Reject if $|\text{Cohen's } d| < 0.10$ or $p_{\text{adj}} \ge 0.05$.
- **Evidence**: Route distance did not change between baseline and decline period (Cohen's $d = -0.001$, 95% CI $[-0.008, 0.005]$, $p_{\text{adj}} = 0.893$).
- **Status**: `Rejected`

## H5: Customer or Service Mix Shift
- **Statement**: Customer segment or service/product mix shifted toward harder-to-deliver shipments, lowering aggregate OTD.
- **Primary Test**: Kitagawa mix-vs-rate decomposition + two-sample comparison on `Express` share.
- **Comparison Group**: Last 6 months shipment mix vs. baseline 18-month mix.
- **Rejection Criterion**: Reject if pure mix-effect contribution is $< 1.0\text{ pp}$ or $|\text{Cohen's } d| < 0.10$.
- **Evidence**: `Express` share rose from $19.94\%$ to $33.84\%$ (Cohen's $d = 0.332$, 95% CI $[0.325, 0.338]$, $p_{\text{adj}} < 10^{-4}$). Kitagawa mix effect = $-5.10\text{ pp}$ (out of $-24.34\text{ pp}$ total drop).
- **Status**: `Supported`

## H6: Festive Volume Exceeding Hub Capacity
- **Statement**: Festive-season volume peaks exceeded hub capacity, causing the observed OTD drop.
- **Primary Test**: Year-on-year comparison (Jun–Nov 2026 vs. Jun–Nov 2025) separating festive (`Oct 10–Nov 15`) and non-festive weeks.
- **Comparison Group**: Non-festive Jun–Nov 2026 vs. non-festive Jun–Nov 2025.
- **Rejection Criterion**: Reject if OTD decline persists in non-festive months YoY ($|\Delta \text{OTD}_{\text{non-festive YoY}}| \ge 1.0\text{ pp}$).
- **Evidence**: Non-festive OTD fell $-23.81\text{ pp}$ YoY ($92.79\%$ in Jun–Nov 2025 vs. $68.98\%$ in Jun–Nov 2026; Cohen's $d = -0.635$, 95% CI $[-0.644, -0.626]$), nearly identical to the festive YoY drop ($-25.17\text{ pp}$, $90.16\% \to 64.99\%$). Festive season is a recurring seasonal dip/confounder, not the cause of the structural 2-quarter decline.
- **Status**: `Rejected`
