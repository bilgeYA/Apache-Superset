-- Reconciliation checks: compare KPIs from the legacy MicroStrategy export
-- with the same KPIs computed on the Superset semantic layer.
--
-- Assumption: the MSTR report results were exported (e.g. via the MSTR REST API
-- or a scheduled CSV export) into the table  legacy_mstr_kpi(month, region_code,
-- segment_code, kpi_name, kpi_value).  Runs on PostgreSQL.

-- 1) Superset-side KPIs, using exactly the same definitions as the dataset metrics
WITH superset_kpi AS (
    SELECT month, region_code, segment_code, 'subscribers' AS kpi_name,
           SUM(subscribers)::numeric AS kpi_value
    FROM fact_customer_kpi GROUP BY 1, 2, 3
    UNION ALL
    SELECT month, region_code, segment_code, 'revenue_eur',
           SUM(revenue_eur)::numeric
    FROM fact_customer_kpi GROUP BY 1, 2, 3
    UNION ALL
    SELECT month, region_code, segment_code, 'churn_rate_pct',
           (100.0 * SUM(churned_subscribers) / NULLIF(SUM(subscribers), 0))::numeric
    FROM fact_customer_kpi GROUP BY 1, 2, 3
),

-- 2) Join with the legacy figures and compute the deviation
compared AS (
    SELECT COALESCE(s.month, l.month)               AS month,
           COALESCE(s.region_code, l.region_code)   AS region_code,
           COALESCE(s.segment_code, l.segment_code) AS segment_code,
           COALESCE(s.kpi_name, l.kpi_name)         AS kpi_name,
           s.kpi_value                              AS superset_value,
           l.kpi_value                              AS mstr_value,
           CASE WHEN l.kpi_value = 0 THEN NULL
                ELSE 100.0 * (s.kpi_value - l.kpi_value) / l.kpi_value END AS deviation_pct
    FROM superset_kpi s
    FULL OUTER JOIN legacy_mstr_kpi l
      ON  l.month = s.month AND l.region_code = s.region_code
      AND l.segment_code = s.segment_code AND l.kpi_name = s.kpi_name
)

-- 3) Report everything outside the tolerance (0.01 %) or missing on one side
SELECT *,
       CASE WHEN superset_value IS NULL THEN 'missing in Superset'
            WHEN mstr_value IS NULL THEN 'missing in MicroStrategy'
            ELSE 'value deviation' END AS issue
FROM compared
WHERE superset_value IS NULL
   OR mstr_value IS NULL
   OR ABS(deviation_pct) > 0.01
ORDER BY kpi_name, month, region_code, segment_code;
