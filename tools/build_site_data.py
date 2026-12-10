"""
Pack the CSV files into docs/data.js for the static (GitHub Pages) dashboard.
Run after data/generate_data.py:   python tools/build_site_data.py
"""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA, OUT = ROOT / "data", ROOT / "docs" / "data.js"


def read(name):
    with open(DATA / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


regions = read("dim_region.csv")
segments = read("dim_segment.csv")
months = sorted({r["month"][:7] for r in read("fact_customer_kpi.csv")})
m_idx = {m: i for i, m in enumerate(months)}
r_idx = {r["region_code"]: i for i, r in enumerate(regions)}
s_idx = {s["segment_code"]: i for i, s in enumerate(segments)}

# compact arrays: [month_i, region_i, segment_i, subs, adds, churned, revenue, traffic_tb, nps]
cust = [[m_idx[r["month"][:7]], r_idx[r["region_code"]], s_idx[r["segment_code"]],
         int(r["subscribers"]), int(r["gross_adds"]), int(r["churned_subscribers"]),
         round(float(r["revenue_eur"])), float(r["data_traffic_tb"]), float(r["nps"])]
        for r in read("fact_customer_kpi.csv")]
# [month_i, region_i, sites, sites_5g, availability, dl_mbps, energy_mwh, renewable_pct, co2_t]
net = [[m_idx[r["month"][:7]], r_idx[r["region_code"]], int(r["sites_total"]), int(r["sites_5g"]),
        float(r["network_availability_pct"]), float(r["avg_download_mbps"]), float(r["energy_mwh"]),
        float(r["renewable_share_pct"]), float(r["co2_tonnes"])]
       for r in read("fact_network_kpi.csv")]

payload = {
    "months": months,
    "regions": [{"code": r["region_code"], "de": r["region_name_de"], "en": r["region_name_en"]} for r in regions],
    "segments": [{"code": s["segment_code"], "de": s["segment_name_de"], "en": s["segment_name_en"]} for s in segments],
    "customer": cust,
    "network": net,
}
OUT.parent.mkdir(exist_ok=True)
OUT.write_text("window.DEMO_DATA = " + json.dumps(payload, separators=(",", ":"), ensure_ascii=False) + ";\n",
               encoding="utf-8")
print(f"wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB)")
