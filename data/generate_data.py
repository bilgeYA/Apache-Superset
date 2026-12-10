"""
Synthetic data generator for the fictional telecom operator "NordNetz Telekom".

All figures are randomly generated and do NOT represent any real company.
Run:  python data/generate_data.py   (writes CSV files next to this script)
"""
import csv
import math
import random
from pathlib import Path

random.seed(42)
OUT = Path(__file__).parent

REGIONS = [
    # code, name_de, name_en, lat, lon, population_m (rough, used only as a weight)
    ("BW", "Baden-Württemberg", "Baden-Wuerttemberg", 48.66, 9.35, 11.1),
    ("BY", "Bayern", "Bavaria", 48.79, 11.50, 13.2),
    ("BE", "Berlin", "Berlin", 52.52, 13.40, 3.7),
    ("BB", "Brandenburg", "Brandenburg", 52.41, 12.53, 2.5),
    ("HB", "Bremen", "Bremen", 53.08, 8.80, 0.7),
    ("HH", "Hamburg", "Hamburg", 53.55, 9.99, 1.9),
    ("HE", "Hessen", "Hesse", 50.65, 9.16, 6.3),
    ("MV", "Mecklenburg-Vorpommern", "Mecklenburg-Western Pomerania", 53.61, 12.43, 1.6),
    ("NI", "Niedersachsen", "Lower Saxony", 52.64, 9.85, 8.0),
    ("NW", "Nordrhein-Westfalen", "North Rhine-Westphalia", 51.43, 7.66, 18.1),
    ("RP", "Rheinland-Pfalz", "Rhineland-Palatinate", 50.12, 7.31, 4.1),
    ("SL", "Saarland", "Saarland", 49.40, 7.02, 1.0),
    ("SN", "Sachsen", "Saxony", 51.10, 13.20, 4.1),
    ("ST", "Sachsen-Anhalt", "Saxony-Anhalt", 51.95, 11.69, 2.2),
    ("SH", "Schleswig-Holstein", "Schleswig-Holstein", 54.22, 9.70, 2.9),
    ("TH", "Thüringen", "Thuringia", 50.98, 11.03, 2.1),
]
URBAN = {"BE", "HH", "HB"}

SEGMENTS = [
    # code, name_de, name_en, share, arpu_eur, monthly_churn, gb_per_sub
    ("PRE", "Prepaid", "Prepaid", 0.38, 9.5, 0.031, 6.0),
    ("POST", "Postpaid Privat", "Postpaid Consumer", 0.47, 27.0, 0.011, 18.0),
    ("BIZ", "Geschäftskunden", "Business", 0.15, 41.0, 0.007, 14.0),
]

MONTHS = [f"{y}-{m:02d}-01" for y in (2024, 2025, 2026) for m in range(1, 13)][:35]  # Jan 2024 - Nov 2026
MARKET_SHARE = 0.105  # operator penetration of population


def write(name, header, rows):
    with open(OUT / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print(f"{name}: {len(rows)} rows")


def main():
    write("dim_region.csv",
          ["region_code", "region_name_de", "region_name_en", "latitude", "longitude", "is_city_state"],
          [(c, de, en, lat, lon, c in URBAN) for c, de, en, lat, lon, _ in REGIONS])

    write("dim_segment.csv",
          ["segment_code", "segment_name_de", "segment_name_en"],
          [(c, de, en) for c, de, en, *_ in SEGMENTS])

    kpi_rows, net_rows = [], []
    for code, _, _, _, _, pop in REGIONS:
        region_factor = random.uniform(0.9, 1.1)
        urban = code in URBAN
        for seg, _, _, share, arpu, churn, gb in SEGMENTS:
            subs = pop * 1e6 * MARKET_SHARE * share * region_factor
            for i, month in enumerate(MONTHS):
                season = 1 + 0.04 * math.sin((i % 12) / 12 * 2 * math.pi)
                # churn improves over time after a retention programme starts in 2025-07
                ramp = min(1.0, max(0.0, (i - 17) / 6))  # programme phases in over ~6 months
                churn_m = churn * (1.15 - 0.23 * ramp) * random.uniform(0.9, 1.1)
                if seg == "PRE":
                    growth = -0.002  # prepaid slowly shrinking
                elif seg == "POST":
                    growth = 0.0045
                else:
                    growth = 0.006
                churned = subs * churn_m
                gross_adds = subs * (churn_m + growth) * season * random.uniform(0.95, 1.05)
                subs = subs + gross_adds - churned
                arpu_m = arpu * (1 + 0.0025 * i) * random.uniform(0.98, 1.02)
                revenue = subs * arpu_m
                traffic_tb = subs * gb * (1.018 ** i) * (1.15 if urban else 1.0) / 1000
                nps = (12 if seg == "PRE" else 24 if seg == "POST" else 31) \
                    + 4 * min(1.0, max(0.0, (i - 17) / 6)) + random.uniform(-3, 3)
                kpi_rows.append((month, code, seg, round(subs), round(gross_adds), round(churned),
                                 round(revenue, 2), round(arpu_m, 2), round(traffic_tb, 1), round(nps, 1)))

        # network / sustainability KPIs per region & month
        sites = int(pop * 140 * random.uniform(0.9, 1.1))
        for i, month in enumerate(MONTHS):
            sites_now = int(sites * (1 + 0.003 * i))
            share_5g = min(0.92, (0.38 if urban else 0.22) + i * (0.016 if urban else 0.019))
            availability = 99.92 - (0.0 if urban else 0.05) + random.uniform(-0.04, 0.03)
            if month == "2025-07-01" and code in ("BY", "BW"):
                availability -= 0.35  # storm incident
            dl = (95 if urban else 62) * (1 + 0.025 * i) * random.uniform(0.95, 1.05)
            kwh_per_site = 3150 * (1 - 0.006 * i) * random.uniform(0.97, 1.03)  # efficiency programme
            energy_mwh = sites_now * kwh_per_site / 1000
            renewable = min(0.95, 0.41 + 0.009 * i)
            co2_t = energy_mwh * (1 - renewable) * 0.38
            net_rows.append((month, code, sites_now, round(sites_now * share_5g), round(availability, 3),
                             round(dl, 1), round(energy_mwh, 1), round(renewable * 100, 1), round(co2_t, 1)))

    write("fact_customer_kpi.csv",
          ["month", "region_code", "segment_code", "subscribers", "gross_adds", "churned_subscribers",
           "revenue_eur", "arpu_eur", "data_traffic_tb", "nps"], kpi_rows)
    write("fact_network_kpi.csv",
          ["month", "region_code", "sites_total", "sites_5g", "network_availability_pct",
           "avg_download_mbps", "energy_mwh", "renewable_share_pct", "co2_tonnes"], net_rows)


if __name__ == "__main__":
    main()
