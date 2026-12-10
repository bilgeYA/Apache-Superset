"""
Create the "NordNetz Telekom" demo dashboard in a running Superset instance
through the Superset REST API (database connection, semantic-layer datasets,
metrics, charts, native filters and dashboard layout).

This is the "target state" of the MicroStrategy -> Superset migration demo:
MicroStrategy attributes/metrics become Superset dataset columns/metrics,
reports become charts and documents/dossiers become dashboards.

Usage:
    python superset/bootstrap_dashboard.py \
        --superset http://localhost:8088 --user admin --password admin \
        --db-uri postgresql://superset:superset@db:5432/telecom
"""
import argparse
import json
import sys
import uuid

import requests

# ---------------------------------------------------------------------------
# Semantic layer (equivalent of MicroStrategy schema objects)
# ---------------------------------------------------------------------------
CUSTOMER_SQL = """
SELECT f.month,
       f.region_code,
       'DE-' || f.region_code      AS iso_code,
       r.region_name_de,
       r.region_name_en,
       s.segment_name_de,
       s.segment_name_en,
       f.subscribers,
       f.gross_adds,
       f.churned_subscribers,
       f.revenue_eur,
       f.data_traffic_tb,
       f.nps
FROM fact_customer_kpi f
JOIN dim_region  r ON r.region_code  = f.region_code
JOIN dim_segment s ON s.segment_code = f.segment_code
"""

NETWORK_SQL = """
SELECT f.month,
       f.region_code,
       'DE-' || f.region_code AS iso_code,
       r.region_name_de,
       r.region_name_en,
       f.sites_total,
       f.sites_5g,
       f.network_availability_pct,
       f.avg_download_mbps,
       f.energy_mwh,
       f.renewable_share_pct,
       f.co2_tonnes
FROM fact_network_kpi f
JOIN dim_region r ON r.region_code = f.region_code
"""

CUSTOMER_METRICS = [
    ("subscribers", "Kunden (Subscribers)", "SUM(subscribers)", ",d"),
    ("revenue_m_eur", "Umsatz Mio. € (Revenue)", "SUM(revenue_eur) / 1000000.0", ",.1f"),
    ("arpu_eur", "ARPU €", "SUM(revenue_eur) / NULLIF(SUM(subscribers), 0)", ".2f"),
    ("churn_rate_pct", "Churn-Rate % (monthly)", "100.0 * SUM(churned_subscribers) / NULLIF(SUM(subscribers), 0)", ".2f"),
    ("gross_adds", "Neukunden (Gross adds)", "SUM(gross_adds)", ",d"),
    ("churned", "Kündigungen (Churned)", "SUM(churned_subscribers)", ",d"),
    ("traffic_pb", "Datenvolumen PB", "SUM(data_traffic_tb) / 1000.0", ",.1f"),
    ("nps", "NPS (gewichtet)", "SUM(nps * subscribers) / NULLIF(SUM(subscribers), 0)", ".1f"),
]
NETWORK_METRICS = [
    ("share_5g_pct", "5G-Anteil Standorte %", "100.0 * SUM(sites_5g) / NULLIF(SUM(sites_total), 0)", ".1f"),
    ("availability_pct", "Netzverfügbarkeit %", "AVG(network_availability_pct)", ".3f"),
    ("download_mbps", "Ø Download Mbit/s", "AVG(avg_download_mbps)", ".0f"),
    ("energy_gwh", "Energieverbrauch GWh", "SUM(energy_mwh) / 1000.0", ",.1f"),
    ("co2_t", "CO₂-Emissionen t", "SUM(co2_tonnes)", ",.0f"),
    ("renewable_pct", "Ökostrom-Anteil %", "SUM(energy_mwh * renewable_share_pct) / NULLIF(SUM(energy_mwh), 0)", ".1f"),
]


# The demo data ends in November 2026; snapshot charts show that month.
LATEST = "2026-11-01 : 2026-12-01"


COLUMN_LABELS = {
    "month": "Monat", "region_code": "Bundesland-Kürzel", "iso_code": "ISO-Code",
    "region_name_de": "Bundesland", "region_name_en": "Region (EN)",
    "segment_name_de": "Segment", "segment_name_en": "Segment (EN)",
}


class Superset:
    def __init__(self, base, user, password):
        self.base = base.rstrip("/")
        self.s = requests.Session()
        r = self.s.post(f"{self.base}/api/v1/security/login",
                        json={"username": user, "password": password, "provider": "db", "refresh": True})
        r.raise_for_status()
        self.s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
        csrf = self.s.get(f"{self.base}/api/v1/security/csrf_token/")
        if csrf.ok:
            self.s.headers["X-CSRFToken"] = csrf.json()["result"]
            self.s.headers["Referer"] = self.base

    def call(self, method, path, **kw):
        r = self.s.request(method, f"{self.base}/api/v1/{path}", **kw)
        if not r.ok:
            sys.exit(f"{method} {path} -> {r.status_code}: {r.text[:500]}")
        return r.json()

    def find(self, resource, col, value):
        q = json.dumps({"filters": [{"col": col, "opr": "eq", "value": value}]})
        res = self.call("GET", f"{resource}/?q={requests.utils.quote(q)}")["result"]
        return res[0]["id"] if res else None


def ensure_database(api, uri):
    db_id = api.find("database", "database_name", "NordNetz DWH")
    if db_id:
        api.call("PUT", f"database/{db_id}", json={"sqlalchemy_uri": uri})
        return db_id
    return api.call("POST", "database/", json={
        "database_name": "NordNetz DWH", "sqlalchemy_uri": uri, "expose_in_sqllab": True})["id"]


def ensure_dataset(api, db_id, name, sql, metrics):
    ds_id = api.find("dataset", "table_name", name)
    if not ds_id:
        ds_id = api.call("POST", "dataset/", json={
            "database": db_id, "table_name": name, "sql": sql, "schema": None})["id"]
    api.call("PUT", f"dataset/{ds_id}/refresh")
    ds = api.call("GET", f"dataset/{ds_id}")["result"]
    existing = {m["metric_name"]: m["id"] for m in ds["metrics"]}
    columns = []
    for c in ds["columns"]:
        columns.append({
            "id": c["id"], "column_name": c["column_name"],
            "is_dttm": c["column_name"] == "month",
            "type": "DATETIME" if c["column_name"] == "month" else c.get("type"),
            "groupby": True, "filterable": True,
            "verbose_name": COLUMN_LABELS.get(c["column_name"]),
        })
    api.call("PUT", f"dataset/{ds_id}?override_columns=true", json={
        "sql": sql,
        "main_dttm_col": "month",
        "columns": columns,
        "metrics": [{**({"id": existing[m]} if m in existing else {}),
                     "metric_name": m, "verbose_name": v, "expression": e, "d3format": f}
                    for m, v, e, f in metrics],
    })
    return ds_id


def base_params(ds_id):
    return {"datasource": f"{ds_id}__table", "granularity_sqla": "month",
            "time_range": "No filter", "adhoc_filters": [], "row_limit": 10000}


def charts_spec(cust, net):
    """Each entry: key, title, viz_type, dataset, params, width, height."""
    ts = {"x_axis": "month", "time_grain_sqla": "P1M", "rich_tooltip": True,
          "show_legend": True, "legendType": "scroll", "legendOrientation": "top"}
    big = {"time_grain_sqla": "P1M", "x_axis": "month", "compare_lag": 12,
           "compare_suffix": "ggü. Vorjahr", "show_trend_line": True, "start_y_axis_at_zero": False}
    return [
        ("kpi_subs", "Kunden gesamt", "big_number", cust,
         {**big, "metric": "subscribers", "y_axis_format": ",d"}, 3, 50),
        ("kpi_rev", "Monatsumsatz (Mio. €)", "big_number", cust,
         {**big, "metric": "revenue_m_eur", "y_axis_format": ",.1f"}, 3, 50),
        ("kpi_arpu", "ARPU (€)", "big_number", cust,
         {**big, "metric": "arpu_eur", "y_axis_format": ".2f"}, 3, 50),
        ("kpi_churn", "Churn-Rate (%/Monat)", "big_number", cust,
         {**big, "metric": "churn_rate_pct", "y_axis_format": ".2f"}, 3, 50),
        ("rev_seg", "Umsatz nach Segment (Mio. €)", "echarts_area", cust,
         {**ts, "metrics": ["revenue_m_eur"], "groupby": ["segment_name_de"], "stack": "Stack",
          "y_axis_format": ",.1f", "opacity": 0.6}, 8, 60),
        ("seg_mix", "Kundenmix (Nov 2026)", "pie", cust,
         {"metric": "subscribers", "groupby": ["segment_name_de"], "time_range": LATEST,
          "show_labels": True, "label_type": "percent", "labels_outside": False, "donut": True,
          "innerRadius": 40, "outerRadius": 75, "number_format": ",d", "show_legend": True, "legendType": "plain",
          "legendOrientation": "bottom"}, 4, 60),
        ("churn_seg", "Churn-Rate nach Segment (%)", "echarts_timeseries_line", cust,
         {**ts, "metrics": ["churn_rate_pct"], "groupby": ["segment_name_de"], "y_axis_format": ".2f",
          "markerEnabled": True, "markerSize": 4}, 6, 55),
        ("adds_churn", "Neukunden vs. Kündigungen", "echarts_timeseries_bar", cust,
         {**ts, "metrics": ["gross_adds", "churned"], "groupby": [], "y_axis_format": ",d"}, 6, 55),
        ("map_subs", "Kunden nach Bundesland", "country_map", cust,
         {"select_country": "germany", "entity": "iso_code", "metric": "subscribers",
          "number_format": ",d", "linear_color_scheme": "blue_white_yellow", "time_range": LATEST}, 4, 80),
        ("region_table", "Bundesländer-Ranking (Nov 2026)", "table", cust,
         {"query_mode": "aggregate", "groupby": ["region_name_de"],
          "metrics": ["subscribers", "revenue_m_eur", "arpu_eur", "churn_rate_pct", "nps"],
          "order_desc": True, "timeseries_limit_metric": "subscribers", "time_range": LATEST,
          "show_cell_bars": True, "table_timestamp_format": "smart_date", "server_page_length": 16},
         8, 80),
        ("kpi_5g", "5G-Anteil Standorte (%)", "big_number", net,
         {**big, "metric": "share_5g_pct", "y_axis_format": ".1f"}, 3, 50),
        ("kpi_avail", "Netzverfügbarkeit (%)", "big_number", net,
         {**big, "metric": "availability_pct", "y_axis_format": ".3f"}, 3, 50),
        ("kpi_co2", "CO₂ pro Monat (t)", "big_number", net,
         {**big, "metric": "co2_t", "y_axis_format": ",.0f"}, 3, 50),
        ("kpi_green", "Ökostrom-Anteil (%)", "big_number", net,
         {**big, "metric": "renewable_pct", "y_axis_format": ".1f"}, 3, 50),
        ("energy_co2", "Energieverbrauch (GWh) und CO₂ (t)", "mixed_timeseries", net,
         {"x_axis": "month", "time_grain_sqla": "P1M", "metrics": ["energy_gwh"], "metrics_b": ["co2_t"],
          "groupby": [], "groupby_b": [], "seriesType": "bar", "seriesTypeB": "line", "yAxisIndexB": 1,
          "y_axis_format": ",.1f", "y_axis_format_secondary": ",.0f", "show_legend": True,
          "adhoc_filters": [], "adhoc_filters_b": [], "time_range": "No filter"}, 6, 55),
        ("traffic", "Datenvolumen (PB) nach Segment", "echarts_timeseries_bar", cust,
         {**ts, "metrics": ["traffic_pb"], "groupby": ["segment_name_de"], "stack": "Stack",
          "y_axis_format": ",.1f"}, 6, 55),
    ]


def ensure_chart(api, title, viz, ds_id, params, dash_id=None):
    full = {**base_params(ds_id), **params, "viz_type": viz}
    payload = {"slice_name": title, "viz_type": viz, "datasource_id": ds_id,
               "datasource_type": "table", "params": json.dumps(full)}
    chart_id = api.find("chart", "slice_name", title)
    if chart_id:
        api.call("PUT", f"chart/{chart_id}", json=payload)
        return chart_id
    return api.call("POST", "chart/", json=payload)["id"]


def build_layout(rows):
    """rows: list of (header or None, [(chart_id, title, width, height), ...])"""
    pos = {"DASHBOARD_VERSION_KEY": "v2",
           "ROOT_ID": {"type": "ROOT", "id": "ROOT_ID", "children": ["GRID_ID"]},
           "GRID_ID": {"type": "GRID", "id": "GRID_ID", "children": [], "parents": ["ROOT_ID"]},
           "HEADER_ID": {"id": "HEADER_ID", "type": "HEADER",
                         "meta": {"text": "NordNetz Telekom – Management-Cockpit"}}}
    for i, (header, items) in enumerate(rows):
        if header:
            hid = f"HEADER-{i}"
            pos[hid] = {"type": "HEADER", "id": hid, "children": [], "parents": ["ROOT_ID", "GRID_ID"],
                        "meta": {"text": header, "headerSize": "MEDIUM_HEADER", "background": "BACKGROUND_TRANSPARENT"}}
            pos["GRID_ID"]["children"].append(hid)
        rid = f"ROW-{i}"
        pos[rid] = {"type": "ROW", "id": rid, "children": [], "parents": ["ROOT_ID", "GRID_ID"],
                    "meta": {"background": "BACKGROUND_TRANSPARENT"}}
        pos["GRID_ID"]["children"].append(rid)
        for cid, title, w, h in items:
            key = f"CHART-{cid}"
            pos[key] = {"type": "CHART", "id": key, "children": [], "parents": ["ROOT_ID", "GRID_ID", rid],
                        "meta": {"chartId": cid, "width": w, "height": h, "sliceName": title}}
            pos[rid]["children"].append(key)
    return pos


def native_filter(name, ds_id, column, excluded, all_ids):
    return {
        "id": f"NATIVE_FILTER-{uuid.uuid4().hex[:10]}", "name": name, "filterType": "filter_select",
        "type": "NATIVE_FILTER", "targets": [{"datasetId": ds_id, "column": {"name": column}}],
        "controlValues": {"multiSelect": True, "enableEmptyFilter": False, "defaultToFirstItem": False,
                          "inverseSelection": False, "searchAllOptions": False},
        "defaultDataMask": {"extraFormData": {}, "filterState": {}, "ownState": {}},
        "cascadeParentIds": [], "scope": {"rootPath": ["ROOT_ID"], "excluded": excluded},
        "chartsInScope": [c for c in all_ids if c not in excluded], "description": "",
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--superset", default="http://localhost:8088")
    p.add_argument("--user", default="admin")
    p.add_argument("--password", default="admin")
    p.add_argument("--db-uri", required=True)
    a = p.parse_args()

    api = Superset(a.superset, a.user, a.password)
    db_id = ensure_database(api, a.db_uri)
    cust = ensure_dataset(api, db_id, "vw_customer_kpi", CUSTOMER_SQL, CUSTOMER_METRICS)
    net = ensure_dataset(api, db_id, "vw_network_kpi", NETWORK_SQL, NETWORK_METRICS)

    ids = {}
    for key, title, viz, ds, params, w, h in charts_spec(cust, net):
        ids[key] = (ensure_chart(api, title, viz, ds, params), title, w, h)
        print(f"chart {ids[key][0]:>3}  {title}")

    def row(*keys):
        return [ids[k] for k in keys]

    rows = [
        ("Kunden & Umsatz", row("kpi_subs", "kpi_rev", "kpi_arpu", "kpi_churn")),
        (None, row("rev_seg", "seg_mix")),
        (None, row("churn_seg", "adds_churn")),
        ("Regionen", row("map_subs", "region_table")),
        ("Netz & Nachhaltigkeit", row("kpi_5g", "kpi_avail", "kpi_co2", "kpi_green")),
        (None, row("energy_co2", "traffic")),
    ]
    all_ids = [v[0] for v in ids.values()]
    network_ids = [ids[k][0] for k in ("kpi_5g", "kpi_avail", "kpi_co2", "kpi_green", "energy_co2")]
    metadata = {
        "color_scheme": "supersetColors",
        "native_filter_configuration": [
            native_filter("Bundesland", cust, "region_name_de", [], all_ids),
            native_filter("Kundensegment", cust, "segment_name_de", network_ids, all_ids),
        ],
        "refresh_frequency": 0, "timed_refresh_immune_slices": [], "expanded_slices": {},
        "cross_filters_enabled": True,
    }
    dash = {"dashboard_title": "NordNetz Telekom – Management-Cockpit", "slug": "nordnetz-cockpit",
            "published": True, "position_json": json.dumps(build_layout(rows)),
            "json_metadata": json.dumps(metadata)}
    dash_id = api.find("dashboard", "slug", "nordnetz-cockpit")
    if dash_id:
        api.call("PUT", f"dashboard/{dash_id}", json=dash)
    else:
        dash_id = api.call("POST", "dashboard/", json=dash)["id"]
    for cid in all_ids:
        api.call("PUT", f"chart/{cid}", json={"dashboards": [dash_id]})
    print(f"dashboard ready: {a.superset}/superset/dashboard/nordnetz-cockpit/")


if __name__ == "__main__":
    main()
