# Migration plan: MicroStrategy → Apache Superset

*Case study for the fictional company "NordNetz Telekom". All data is synthetic.*

## 1. Starting point

NordNetz Telekom uses MicroStrategy (MSTR) as its central BI platform for management, sales and network reporting. Reasons for replacing it with Apache Superset:

- high licence and operating costs of the proprietary platform
- the semantic layer is locked inside the MSTR metadata repository and is not version-controlled
- the wish for an open, containerised solution with dashboards-as-code

**Goal:** replace MicroStrategy without losing business logic, with verified figure parity and an orderly parallel run.

## 2. Assessment

| Step | Tool / source | Output |
|---|---|---|
| Object inventory | Command Manager, Object Manager, MSTR REST API | All reports, documents, dossiers, metrics, attributes, filters, prompts, cubes |
| Usage analysis | Platform Analytics / Enterprise Manager | Executions per object over the last 12 months, active users, subscriptions |
| Dependencies | Metadata dependency analysis | Which metrics/attributes are used by which reports |
| Complexity scoring | Scoring model (below) | Effort per object, basis for wave planning |
| Rationalisation | Agreement with business owners | Unused or duplicate reports are **not** migrated |

**Complexity scoring (example):**

| Characteristic | Points |
|---|---|
| Simple metrics only, standard grid/graph | 1 |
| Prompts, multiple datasets, conditional formatting | 2 |
| Level metrics, transformations, freeform SQL | 3 |
| Pixel-perfect documents, bursting subscriptions, security filters with special logic | 4 |

## 3. Object mapping

| MicroStrategy | Apache Superset (target) | Effort |
|---|---|---|
| Project / Warehouse Catalog | Database connection + physical datasets | low |
| Attributes (incl. attribute forms) | Dimension columns, calculated columns, verbose names | low |
| Facts | Numeric columns | low |
| Simple / compound metrics | Dataset metrics (SQL expressions, d3 formats) | low |
| Level metrics, transformations (prior year) | Virtual datasets / dbt models with window functions; time comparison in charts | high |
| Filters & prompts | Native filters, cross-filters, Jinja templating (`filter_values`) | medium |
| Reports (grid / graph) | Charts (Table, ECharts time series, Big Number …) | low |
| Documents / dossiers | Dashboards with tabs; pixel-perfect layouts need a redesign | medium |
| Security filters | Row Level Security (RLS) per role | medium |
| Users, groups, ACLs | Roles & permissions, SSO via OIDC/LDAP | medium |
| Intelligent Cubes | Aggregate tables / materialised views in the DWH + Redis cache | high |
| Distribution Services / subscriptions | Alerts & Reports (Celery workers + headless browser) | medium |
| Freeform SQL reports | Virtual datasets / SQL Lab | low |

**Implemented in this repository:** the metrics in `superset/bootstrap_dashboard.py` show the principle. For example, the MSTR metric "churn rate" becomes a Superset dataset metric:

```sql
100.0 * SUM(churned_subscribers) / NULLIF(SUM(subscribers), 0)
```

## 4. Target architecture

```mermaid
flowchart LR
  SRC[Source systems<br/>BSS/Billing · CRM · OSS] --> DWH[(Data warehouse<br/>staging → core)]
  DWH --> SEM[Semantic layer<br/>dbt models in Git<br/>aggregate tables]
  SEM --> SS[Apache Superset<br/>web · Celery · Redis<br/>metadata DB PostgreSQL]
  SS --> U[Users<br/>browser · e-mail reports]
  IDP[SSO / IdP<br/>OIDC] --> SS
  GIT[Git + CI/CD<br/>dashboards-as-code] --> SS
  DWH -. parallel run .-> MSTR[MicroStrategy<br/>until decommission]
```

**Guiding principles**

1. **Logic in the DWH, not the tool.** KPIs with level logic or time comparisons become dbt models or views. Superset holds only simple, traceable metrics.
2. **Everything versioned.** Datasets, charts and dashboards are exported as YAML and promoted Dev → Test → Prod through CI/CD.
3. **Central security.** SSO through the existing identity provider; row-level permissions via RLS rules derived from the existing security-filter logic.
4. **Scalable operations.** Superset on Kubernetes (official Helm chart), Redis as cache and message broker, Celery workers for reports and alerts.

## 5. Reconciliation

Every migrated KPI is reconciled against MicroStrategy before sign-off:

- the same filters (month, region, segment) in both systems
- automated comparison of results (tolerance e.g. 0.01 %)
- a deviation log with root cause (rounding, join logic, time zone, filter order)

Example checks: [`superset/reconciliation_checks.sql`](../../superset/reconciliation_checks.sql)

## 6. Risks and mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Complex metrics have no 1:1 equivalent | high | high | Move logic into dbt/DWH, reconciliation tests per KPI |
| Performance without Intelligent Cubes | medium | high | Aggregate tables, Redis cache, query-time monitoring |
| Pixel-perfect documents & bursting | medium | medium | Validate the need, redesign; a dedicated reporting tool if required |
| Security parity (security filters → RLS) | medium | high | Permission model early, automated permission tests |
| Business user adoption | medium | high | Early involvement, training, champions network |
| Extended parallel run (double costs) | medium | medium | Clear acceptance criteria per wave, licence notice periods in the plan |
| GDPR / data residency | low | high | Hosting in an EU data centre, role and logging concept |

## 7. Roadmap

```mermaid
gantt
  dateFormat  YYYY-MM-DD
  axisFormat  %d.%m.
  title MicroStrategy → Superset migration (example plan, 36 weeks)
  section Analysis
  Discovery & inventory              :a1, 2027-01-04, 6w
  section Design
  Target architecture & PoC          :a2, 2027-02-01, 6w
  section Platform
  Foundation (K8s, SSO, RLS, CI/CD)  :a3, 2027-03-01, 6w
  section Migration
  Wave 1 – management reporting      :a4, 2027-03-29, 6w
  Wave 2 – sales & customers         :a5, 2027-05-10, 6w
  Wave 3 – network & technology      :a6, 2027-06-21, 6w
  section Close-out
  Parallel run & sign-off            :a7, 2027-07-12, 6w
  Decommission MicroStrategy         :milestone, 2027-09-06, 0d
```

| Phase | Deliverables |
|---|---|
| 1 · Discovery | Object inventory, usage statistics, complexity scoring, rationalisation list |
| 2 · Target architecture & PoC | Architecture decisions, PoC with 2–3 critical dashboards, performance measurements |
| 3 · Platform foundation | Superset environments (Dev/Test/Prod), SSO, roles, RLS, CI/CD pipeline |
| 4 · Migration waves | Migration per business domain, reconciliation logs, training |
| 5 · Parallel run & decommission | Business sign-off, MSTR switch-off, handover to operations |
