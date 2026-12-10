# MicroStrategy → Apache Superset: BI Migration Demo

**Live dashboard:** https://bilgeya.github.io/Apache-Superset/

A small, complete example of the work involved in moving a business-intelligence platform from **MicroStrategy** to **Apache Superset**. It covers assessment, a target architecture, a semantic layer, migrated dashboards, data reconciliation and a roadmap. The case is a fictional German telecom operator, *NordNetz Telekom*.

> All figures are synthetically generated. NordNetz Telekom is a fictional company.
>
> **Built with AI-assisted development.** This project was created with the help of Claude (Anthropic), an AI assistant, as part of my work on AI-assisted software and data development. See [About this project](#about-this-project).

![Apache Superset dashboard](docs/img/superset-dashboard-top.png)

## What's inside

| Part | Description |
|---|---|
| **Apache Superset dashboard** | `docker compose up` starts Superset and PostgreSQL. The dashboard is then built automatically via the Superset REST API: database connection, virtual datasets as the semantic layer, 14 metrics, 16 charts, native filters and a map of subscribers by German federal state. |
| **Live page (GitHub Pages)** | `docs/index.html` mirrors the Superset dashboard with the same metric definitions. It uses Apache ECharts, the charting library Superset itself uses, so it runs without a server. Interactive filters. |
| **Migration plan** | [Migration plan](docs/migration/migration-plan.md): assessment method, MicroStrategy → Superset object mapping, target architecture, risks, 36-week roadmap |
| **Reconciliation** | [`superset/reconciliation_checks.sql`](superset/reconciliation_checks.sql): KPI-by-KPI comparison of legacy MicroStrategy results against the new semantic layer |
| **Synthetic data** | [`data/generate_data.py`](data/generate_data.py): 35 months (Jan 2024 – Nov 2026) of customer, revenue, churn, network and sustainability KPIs for 16 German federal states and 3 customer segments |

## Run Apache Superset locally

Requirements: Docker Desktop (or Docker Engine with Compose).

```bash
git clone https://github.com/bilgeYA/Apache-Superset.git
cd Apache-Superset
docker compose up --build
```

After a few minutes, open http://localhost:8088 and log in with `admin` / `admin`. Then open **Dashboards → "NordNetz Telekom – Management Cockpit"**.

What happens on start-up:
1. PostgreSQL starts with two databases: `superset` (metadata) and `telecom` (analytics data).
2. Superset (4.1.1) starts and creates the admin user.
3. The `superset-init` service loads the CSV files (`superset/load_data.py`) and builds the dashboard (`superset/bootstrap_dashboard.py`).

The bootstrap script works against any Superset instance:

```bash
python superset/load_data.py postgresql://user:pass@host:5432/telecom
python superset/bootstrap_dashboard.py --superset http://localhost:8088 \
       --user admin --password admin --db-uri postgresql://user:pass@host:5432/telecom
```

## How MicroStrategy concepts map to Superset (excerpt)

| MicroStrategy | Apache Superset |
|---|---|
| Attributes / facts | Dataset columns (dimensions / measures) |
| Metrics | Dataset metrics (SQL expressions with d3 formats) |
| Level metrics, transformations | dbt models / virtual datasets; time comparison in charts |
| Prompts / filters | Native filters, cross-filters, Jinja templating |
| Reports / dossiers | Charts / dashboards |
| Security filters | Row Level Security |
| Intelligent Cubes | Aggregate tables in the DWH + Redis cache |
| Subscriptions | Alerts & Reports |

The full table is in the [migration plan](docs/migration/migration-plan.md#3-object-mapping).

## Repository structure

```
├── data/                    synthetic CSV data + generator
├── superset/
│   ├── load_data.py         load CSVs into the analytics DB
│   ├── bootstrap_dashboard.py   semantic layer, charts, dashboard via REST API
│   ├── reconciliation_checks.sql
│   └── docker/              Dockerfile, Superset config, DB init
├── docs/                    GitHub Pages site (live dashboard) + migration docs
│   ├── index.html
│   ├── migration/
│   └── img/
├── tools/build_site_data.py packs the CSVs for the live page
└── docker-compose.yml
```

## Rebuild the data

```bash
python data/generate_data.py        # regenerate CSVs
python tools/build_site_data.py     # refresh docs/data.js for the live page
```

## About this project

This is a portfolio project built with AI-assisted development using Claude (Anthropic). The scope and direction were mine: the migration case (MicroStrategy → Apache Superset), the telecom theme and what the deliverables should cover. The AI assistant generated most of the code, data and documentation drafts, which I reviewed, published and am continuing to work through and extend.
