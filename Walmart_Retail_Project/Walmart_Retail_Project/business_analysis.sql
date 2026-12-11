-- SQLite: import data/fact_sales.csv into fact_sales, data/product_classification.csv into product_classification.
-- CSV headers included. In sqlite3 shell: .mode csv and .import --skip 1 ... (create tables first or use GUI automatic headers).
-- Cast fields explicitly because CSV import may type them as text.
-- 1. Quality checks (all must be zero except row count)
SELECT COUNT(*) AS rows,
 SUM(CASE WHEN CAST(units AS REAL)>0 AND (sell_price IS NULL OR sell_price='') THEN 1 ELSE 0 END) AS missing_positive_price,
 COUNT(*)-COUNT(DISTINCT series_id||'|'||date) AS duplicate_keys FROM fact_sales;
-- 2. Store performance
SELECT store_id, SUM(CAST(units AS REAL)) AS units, ROUND(SUM(CAST(revenue AS REAL)),2) AS sales_value
FROM fact_sales GROUP BY store_id ORDER BY sales_value DESC;
-- 3. Monthly business growth (months at edges are partial)
WITH monthly AS (SELECT month,SUM(CAST(revenue AS REAL)) AS revenue FROM fact_sales GROUP BY month),
prior AS (SELECT *,LAG(revenue) OVER(ORDER BY month) AS last_month FROM monthly)
SELECT month, revenue, ROUND(100*(revenue/NULLIF(last_month,0)-1),2) AS mom_pct FROM prior;
-- 4. Equal-length sales comparison (last 364 vs prior 364 days)
WITH a AS (SELECT store_id,cat_id,SUM(CASE WHEN date>='2015-05-25' THEN CAST(revenue AS REAL) ELSE 0 END) AS recent,
SUM(CASE WHEN date<'2015-05-25' THEN CAST(revenue AS REAL) ELSE 0 END) AS prior FROM fact_sales GROUP BY store_id,cat_id)
SELECT *, ROUND(100*(recent/NULLIF(prior,0)-1),2) AS growth_pct FROM a;
-- 5. Ranking and ABC analysis, pre-test only
WITH items AS (SELECT store_id,item_id,SUM(CAST(revenue AS REAL)) AS value FROM fact_sales WHERE date<'2016-02-29' GROUP BY store_id,item_id),
r AS (SELECT *,ROW_NUMBER() OVER(PARTITION BY store_id ORDER BY value DESC,item_id) AS rank,
SUM(value) OVER(PARTITION BY store_id ORDER BY value DESC,item_id ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS cumulative,
SUM(value) OVER(PARTITION BY store_id) AS total FROM items)
SELECT *, CASE WHEN (cumulative-value)/NULLIF(total,0)<.8 THEN 'A' WHEN (cumulative-value)/NULLIF(total,0)<.95 THEN 'B' ELSE 'C' END AS abc FROM r;
-- 6. Event and non-event descriptive comparison (NOT causal)
SELECT cat_id,event,ROUND(AVG(CAST(units AS REAL)),3) AS average_units_per_series_day,COUNT(*) AS observations
FROM fact_sales GROUP BY cat_id,event;
-- 7. Forecast score with correct bottom-level absolute-error aggregation
SELECT method,SUM(CAST(abs_error AS REAL))/NULLIF(SUM(CAST(actual AS REAL)),0) AS wape FROM forecast_by_series GROUP BY method ORDER BY wape;
-- 8. Inventory performance from simulated results
SELECT strategy,ROUND(SUM(CAST(total_cost AS REAL)),2) AS cost,
 SUM(CAST(fulfilled AS REAL))/NULLIF(SUM(CAST(demand AS REAL)),0) AS fill_rate,AVG(CAST(ending AS REAL)) AS avg_ending_per_series
FROM inventory_results GROUP BY strategy ORDER BY cost;
