"""Generate ~1.5M synthetic rows for the Kolkata freight OTD root-cause analysis.

Outputs:
  - data/routes.csv (60 rows)
  - data/vehicles.csv (1,200 rows)
  - data/shipments.csv (500,000 rows)
  - data/warehouse_scans.csv (~1,000,000 rows)
  - ground_truth/planted_truth.json (isolated planted drivers)
"""

from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import pandas as pd

SEED = 42


def main() -> None:
    rng = np.random.default_rng(SEED)
    root = Path(__file__).resolve().parent.parent
    data_dir = root / "data"
    gt_dir = root / "ground_truth"
    data_dir.mkdir(parents=True, exist_ok=True)
    gt_dir.mkdir(parents=True, exist_ok=True)

    # 1. Hubs (12 hubs) with old names before/during rename
    canonical_hubs = [f"HUB_{i:02d}" for i in range(1, 13)]
    old_to_new_hub = {
        "KOL_NORTH": "HUB_01",
        "KOL_SOUTH": "HUB_02",
        "HOW_MAIN": "HUB_03",
        "DGP_WEST": "HUB_04",
        "SLG_GATE": "HUB_05",
        "ASN_YARD": "HUB_06",
        "KGP_LINK": "HUB_07",
        "HLD_PORT": "HUB_08",
        "BRM_EAST": "HUB_09",
        "MLD_HUB": "HUB_10",
        "BWN_CEN": "HUB_11",
        "RNG_DEP": "HUB_12",
    }
    new_to_old_hub = {v: k for k, v in old_to_new_hub.items()}

    # 2. Routes (60 routes)
    n_routes = 60
    routes_df = pd.DataFrame(
        {
            "route_id": [f"RT_{i:03d}" for i in range(1, n_routes + 1)],
            "origin_hub": [canonical_hubs[i % 12] for i in range(n_routes)],
            "dest_hub": [canonical_hubs[(i + 3) % 12] for i in range(n_routes)],
            "distance_km": rng.integers(80, 950, size=n_routes),
            "route_changed": np.zeros(n_routes, dtype=int),
        }
    )
    routes_df.to_csv(data_dir / "routes.csv", index=False)

    # 3. Vehicles (1,200 vehicles)
    n_vehicles = 1200
    vehicles_df = pd.DataFrame(
        {
            "vehicle_id": [f"VEH_{i:04d}" for i in range(1, n_vehicles + 1)],
            "vehicle_age_years": np.round(rng.uniform(0.5, 12.0, size=n_vehicles), 1),
            "vehicle_type": rng.choice(["LCV", "HCV", "Container"], size=n_vehicles, p=[0.35, 0.45, 0.20]),
            "maintenance_tier": rng.choice(["A", "B", "C"], size=n_vehicles, p=[0.5, 0.35, 0.15]),
        }
    )
    vehicles_df.to_csv(data_dir / "vehicles.csv", index=False)

    # 4. Shipments (500,000 rows over 24 months: 2024-12-01 to 2026-11-30)
    n_shipments = 500_000
    start_ts = pd.Timestamp("2024-12-01 00:00:00")
    end_ts = pd.Timestamp("2026-11-30 23:59:59")
    total_seconds = int((end_ts - start_ts).total_seconds())

    # Last 6 months starts 2026-06-01
    decline_start = pd.Timestamp("2026-06-01 00:00:00")

    # Generate timestamps with slight festive volume peaks in Oct-Nov of both years
    raw_offsets = rng.integers(0, total_seconds, size=n_shipments)
    order_ist = start_ts + pd.to_timedelta(raw_offsets, unit="s")
    is_decline = order_ist >= decline_start

    # Festive season: Oct 10 - Nov 15 in 2025 and 2026
    month = order_ist.month
    day = order_ist.day
    is_festive = ((month == 10) & (day >= 10)) | ((month == 11) & (day <= 15))

    hub_idx = rng.integers(0, 12, size=n_shipments)
    canon_hubs_arr = np.array(canonical_hubs)[hub_idx]

    # Use old hub names for ~30% of pre-2026-04 records and ~8% of post-rename records
    use_old_name = np.where(
        order_ist < pd.Timestamp("2026-04-01"),
        rng.random(n_shipments) < 0.35,
        rng.random(n_shipments) < 0.08,
    )
    old_hubs_arr = np.array([new_to_old_hub[h] for h in canonical_hubs])[hub_idx]
    recorded_hub_id = np.where(use_old_name, old_hubs_arr, canon_hubs_arr)

    route_idx = rng.integers(0, n_routes, size=n_shipments)
    route_id_arr = routes_df["route_id"].to_numpy()[route_idx]
    distance_arr = routes_df["distance_km"].to_numpy()[route_idx]

    vehicle_idx = rng.integers(0, n_vehicles, size=n_shipments)
    vehicle_id_arr = vehicles_df["vehicle_id"].to_numpy()[vehicle_idx]
    veh_age_arr = vehicles_df["vehicle_age_years"].to_numpy()[vehicle_idx]

    # H5 (Small driver): Express share shifts from 20% in baseline to 34% in decline period
    rand_svc = rng.random(n_shipments)
    service_type = np.where(
        is_decline,
        np.where(rand_svc < 0.34, "Express", np.where(rand_svc < 0.78, "Standard", "Bulk")),
        np.where(rand_svc < 0.20, "Express", np.where(rand_svc < 0.72, "Standard", "Bulk")),
    )
    customer_segment = rng.choice(["Retail", "Enterprise", "SME"], size=n_shipments, p=[0.40, 0.35, 0.25])

    # H3 (False cause): breakdown rate is flat across baseline and decline (~2.5%)
    breakdown_prob = 0.020 + 0.001 * np.clip(veh_age_arr - 5.0, 0, 7)
    breakdown_flag = (rng.random(n_shipments) < breakdown_prob).astype(int)

    # H2 (Top driver): Dwell time surges at HUB_02, HUB_05, HUB_07, HUB_11 starting 2026-06-01
    dwell_affected_hubs = {"HUB_02", "HUB_05", "HUB_07", "HUB_11"}
    is_dwell_hub = np.isin(canon_hubs_arr, list(dwell_affected_hubs))
    base_dwell = rng.gamma(shape=4.0, scale=1.0, size=n_shipments)  # ~4h baseline
    dwell_surge = np.where(
        is_decline & is_dwell_hub,
        rng.gamma(shape=6.0, scale=2.2, size=n_shipments),  # +13.2h surge
        0.0,
    )
    festive_dwell = np.where(is_festive, rng.uniform(0.5, 2.0, size=n_shipments), 0.0)
    dwell_hours = np.round(base_dwell + dwell_surge + festive_dwell, 2)

    # H1 (Medium driver): Network change adds transfer delay at HUB_03, HUB_06, HUB_09 from 2026-05-15
    net_affected_hubs = {"HUB_03", "HUB_06", "HUB_09"}
    network_change_date = pd.Timestamp("2026-05-15 00:00:00")
    network_changed = ((order_ist >= network_change_date) & np.isin(canon_hubs_arr, list(net_affected_hubs))).astype(int)
    transfer_delay_hours = np.where(network_changed == 1, rng.gamma(shape=3.0, scale=1.8, size=n_shipments), 0.0)

    # Promised transit window (hours) based on distance and service_type
    sla_hours = np.where(
        service_type == "Express",
        16.0 + distance_arr / 48.0,
        np.where(service_type == "Standard", 24.0 + distance_arr / 40.0, 32.0 + distance_arr / 35.0),
    )
    promised_ist = order_ist + pd.to_timedelta(np.round(sla_hours, 2), unit="h")

    # Actual transit hours
    base_transit = 8.0 + distance_arr / 45.0 + rng.normal(0.0, 2.2, size=n_shipments)
    breakdown_delay = np.where(breakdown_flag == 1, rng.uniform(5.0, 12.0, size=n_shipments), 0.0)
    express_tightness = np.where(service_type == "Express", rng.normal(2.0, 1.5, size=n_shipments), 0.0)
    actual_hours = np.maximum(
        2.0,
        base_transit + dwell_hours + transfer_delay_hours + breakdown_delay + express_tightness,
    )
    delivered_ist = order_ist + pd.to_timedelta(np.round(actual_hours, 2), unit="h")
    on_time = (delivered_ist <= promised_ist).astype(int)

    # Mix UTC (+00:00), IST (+05:30), and unlabeled timestamps in shipments.csv
    fmt_choice = rng.random(n_shipments)
    promised_utc = promised_ist - pd.Timedelta(hours=5, minutes=30)
    delivered_utc = delivered_ist - pd.Timedelta(hours=5, minutes=30)

    # Format as strings: 60% IST with +05:30, 25% UTC with Z, 15% naive (IST if even index else UTC)
    promised_str = np.where(
        fmt_choice < 0.60,
        promised_ist.strftime("%Y-%m-%d %H:%M:%S+05:30"),
        np.where(
            fmt_choice < 0.85,
            promised_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            promised_ist.strftime("%Y-%m-%d %H:%M:%S"),
        ),
    )
    delivered_str = np.where(
        fmt_choice < 0.60,
        delivered_ist.strftime("%Y-%m-%d %H:%M:%S+05:30"),
        np.where(
            fmt_choice < 0.85,
            delivered_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            delivered_ist.strftime("%Y-%m-%d %H:%M:%S"),
        ),
    )

    shipments_df = pd.DataFrame(
        {
            "shipment_id": [f"SHP_{i:07d}" for i in range(1, n_shipments + 1)],
            "order_date": order_ist.strftime("%Y-%m-%d %H:%M:%S+05:30"),
            "promised_at": promised_str,
            "delivered_at": delivered_str,
            "hub_id": recorded_hub_id,
            "route_id": route_id_arr,
            "vehicle_id": vehicle_id_arr,
            "service_type": service_type,
            "customer_segment": customer_segment,
            "dwell_hours": dwell_hours,
            "breakdown_flag": breakdown_flag,
            "network_changed": network_changed,
            "on_time": on_time,
        }
    )
    shipments_df.to_csv(data_dir / "shipments.csv", index=False)

    # 5. Warehouse scans (~1,000,000 rows: 2 scans per shipment + duplicates - missing, shuffled)
    shp_ids = shipments_df["shipment_id"].to_numpy()
    arr_times = order_ist + pd.to_timedelta(rng.uniform(0.5, 2.0, size=n_shipments), unit="h")
    dep_times = arr_times + pd.to_timedelta(dwell_hours, unit="h")

    # Introduce ~1% impossible sequences (departure slightly before arrival) for cleaning to flag
    imp_mask = rng.random(n_shipments) < 0.01
    dep_times_dirty = np.where(imp_mask, arr_times - pd.Timedelta(minutes=30), dep_times)

    scans_arr = pd.DataFrame(
        {
            "scan_id": [f"SCN_A_{i:07d}" for i in range(1, n_shipments + 1)],
            "shipment_id": shp_ids,
            "hub_id": recorded_hub_id,
            "scan_type": "ARRIVAL_HUB",
            "scan_time": pd.DatetimeIndex(arr_times).strftime("%Y-%m-%d %H:%M:%S+05:30"),
        }
    )
    scans_dep = pd.DataFrame(
        {
            "scan_id": [f"SCN_D_{i:07d}" for i in range(1, n_shipments + 1)],
            "shipment_id": shp_ids,
            "hub_id": recorded_hub_id,
            "scan_type": "DISPATCH_HUB",
            "scan_time": pd.DatetimeIndex(dep_times_dirty).strftime("%Y-%m-%d %H:%M:%S+05:30"),
        }
    )

    # Drop ~1.5% missing scans, add ~2% duplicates, and shuffle out of order
    scans_all = pd.concat([scans_arr, scans_dep], ignore_index=True)
    keep_mask = rng.random(len(scans_all)) >= 0.015
    scans_all = scans_all.loc[keep_mask].reset_index(drop=True)

    dup_idx = rng.choice(len(scans_all), size=int(0.02 * len(scans_all)), replace=False)
    scans_all = pd.concat([scans_all, scans_all.iloc[dup_idx]], ignore_index=True)
    scans_all = scans_all.sample(frac=1.0, random_state=SEED).reset_index(drop=True)
    scans_all.to_csv(data_dir / "warehouse_scans.csv", index=False)

    # 6. Save planted truth ONLY in ground_truth/
    baseline_otd = float(on_time[~is_decline].mean())
    decline_otd = float(on_time[is_decline].mean())
    planted_truth = {
        "seed": SEED,
        "total_rows": int(len(routes_df) + len(vehicles_df) + len(shipments_df) + len(scans_all)),
        "baseline_otd": round(baseline_otd, 4),
        "decline_otd": round(decline_otd, 4),
        "otd_drop_pp": round((decline_otd - baseline_otd) * 100.0, 2),
        "causal_drivers": [
            {
                "hypothesis": "H2",
                "name": "Warehouse dwell time surge at HUB_02, HUB_05, HUB_07, HUB_11",
                "size": "Large (top driver)",
                "affected_hubs": sorted(dwell_affected_hubs),
                "start_date": "2026-06-01",
            },
            {
                "hypothesis": "H1",
                "name": "Network change transfer disruption at HUB_03, HUB_06, HUB_09",
                "size": "Medium",
                "affected_hubs": sorted(net_affected_hubs),
                "start_date": "2026-05-15",
            },
            {
                "hypothesis": "H5",
                "name": "Service mix shift toward Express shipments (20% -> 34%)",
                "size": "Small",
            },
        ],
        "false_causes": [
            {"hypothesis": "H3", "name": "Vehicle breakdowns / fleet age (flat trend, not a driver of decline)"},
            {"hypothesis": "H4", "name": "Route changes / longer distances (no distance increase)"},
        ],
        "confounder": {
            "hypothesis": "H6",
            "name": "Festive-season volume peaks (Oct-Nov in both 2025 and 2026; seasonal dip, not structural decline)",
        },
        "hub_rename_mapping": old_to_new_hub,
    }
    (gt_dir / "planted_truth.json").write_text(json.dumps(planted_truth, indent=2), encoding="utf-8")
    print(f"Generated {planted_truth['total_rows']:,} total rows.")


if __name__ == "__main__":
    main()
