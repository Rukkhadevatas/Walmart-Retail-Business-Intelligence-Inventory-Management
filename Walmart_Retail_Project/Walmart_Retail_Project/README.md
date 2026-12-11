# Walmart Retail Analytics & Inventory Management

A portfolio project for business intelligence, retail analysis and supply-chain planning. **Actual M5 sales and prices; hypothetical inventory system.** The project does not claim to represent Walmart's actual inventory policy or profit.

## Deliverables / 使用方法

1. `Walmart_Dashboard.html`: open locally in any modern browser; no login or Python needed. Store and category filters update commercial, forecast and inventory sections together. Reset returns to full sample. This is a working offline dashboard, not a Power BI file.
2. `Walmart_Retail_Analytics.xlsx`: ready-to-open workbook. Start with `Start` / `Dashboard`; `Monthly`, `Store`, `Category`, `ABC_XYZ`, `Forecast`, `Inventory` show full-sample outputs. `Settings`, `History`, `Forecast_Demo`, and three `Inv_*` sheets are live formula models for one real SKU-store series (`TX_1|FOODS_3_586`, validation selected MA28). Change blue/amber inputs to explore scenarios. Full-sample summary tables are frozen outputs of the batch pipeline, not linked to the example inputs.
3. `data/`: cleaned real daily facts, dimensions and model outputs for Power BI and future manufacturing planning. `future_forecast.csv` is the 28-day demand input for the next project; `forecast_results.csv` preserves test forecast origins, `inventory_results.csv` preserves daily simulated stock/order states.
4. `PowerBI_DAX.txt`: import and relationship instructions, DAX measures and four-page layout. **No native PBIX** is supplied. Open Power BI Desktop, Get Data > Text/CSV, import the fact and dimension tables, create the specified relationships and measures, then build visuals. The supplied HTML is an independent finished dashboard. DAX/M scripts are provided but not executed in the native Microsoft apps here.
5. `business_analysis.sql`: eight SQL queries tested against SQLite; import `fact_sales`, `forecast_by_series`, `inventory_results`, `product_classification` in DB Browser for SQLite or similar. SQL uses date text in ISO format.
6. `M5_import.pq`: optional Power Query script for reconstructing the sample fact table from raw CSVs. Unzip the original M5 CSVs, edit `RawFolder` and `ProjectFolder` at the top. The script reuses the frozen SKU list in `data/dim_product.csv`; no need to reselect. In Excel/Power BI, paste into a Blank Query's Advanced Editor. Check 109,200 rows. This step recreates the cleaned source, not a batch refresh of all inventory and forecast results.
7. `analysis.py` / `build_dashboard.py`: optional reproducibility scripts using pandas and NumPy. Run `python analysis.py <raw_folder> data`, then `python build_dashboard.py` from project folder. Use the separate Kaggle notebook for an independent runnable implementation. Raw Kaggle files are not duplicated in this ZIP.

## Source and sample

Source: https://www.kaggle.com/competitions/m5-forecasting-accuracy/data — user-uploaded `sales_train_evaluation.csv.zip`, `sell_prices.csv.zip`, `calendar.csv`. Original evaluation data has 1,941 observed days. We select CA_1, TX_1, WI_1 and 50 shared items (20 FOODS, 15 HOUSEHOLD, 15 HOBBIES) ranked by total unit sales in the training interval within category. Selection excludes validation/test. This high-volume, stratified convenience sample does not estimate overall Walmart performance.

- 728 days, May 26 2014 – May 22 2016; 150 SKU-store series; 109,200 unique rows.
- Train: through Jan 3 2016 (588 days); validation: Jan 4 – Feb 28 (56 days); test: Feb 29 – May 22 (84 days).
- Joined calendar by `d`; prices by `(store_id,item_id,wm_yr_wk)`. Zero duplicate series-date keys, zero missing positive-sales prices, zero missing prices in this sample.
- Sales value = units × listed weekly price, not audited net revenue. Total 1,193,044 units; $1,980,101.47 sales value. Recent 364 days vs prior 364 days +2.46%; both intervals contain 52 weeks (not literal calendar-year YoY). Monthly edge periods are partial.
- ABC by pre-test sales value within store (80%/95% cumulative thresholds, boundary item assigned using preceding share); XYZ by pre-test daily coefficient of variation (<=0.5, <=1.0, >1.0). Category/location filters preserve original classification. Event analysis is descriptive, not causal.

## Demand forecasting

Four interpretable fixed-origin models: last observed day, seasonal naive (last seven days repeated), 28-day moving average, simple exponential smoothing alpha 0.2. Per-series model chosen by validation absolute error over two 28-day blocks, then frozen. Test comprises three 28-day blocks; all models update their historical input only at the start of each block, never use actual sales inside that block. Future dates May 23 – June 19, 2016 predicted using the validation-selected model and all available history. Not the M5 competition's official WRMSSE score; WAPE = sum absolute bottom-level error / sum units, MAE = average absolute error.

| Model | Test WAPE | MAE |
|---|---:|---:|
| Naive | 68.97% | 7.44 |
| Seasonal naive | 52.32% | 5.64 |
| MA28 | 45.52% | 4.91 |
| SES | 47.43% | 5.12 |
| Validation-selected | 48.15% | 5.19 |

Validation selection improves over naive by 30.19% relative WAPE; single MA28 has lower ex-post test WAPE. Do not select based on the test score and then claim independent validation. No need for heavy ML to demonstrate decision support.

## Inventory simulation

Observed historical units act as a proxy for demand, which may be censored by real stockouts. All policies start from the same inventory and no initial pipeline. Receipts arrive at start of day, sales fulfilled up to available stock, lost sales not backlogged; orders placed after sales, arrive seven days later. Parameters: order cost $5; assumed purchase price 60% of median pre-test listed price, holding cost 25% of assumed purchase price annually (divided by 365), lost sale penalty 50% of retail price; z=1.644854; review interval seven days. These are illustrative, not Walmart costs or supplier parameters.

- Fixed weekly: order ceil(pre-test daily mean × 7), every 7 days.
- ROP + EOQ: daily review of inventory position (on-hand + pipeline); order in EOQ multiples when position <= reorder point. ROP = ceil(mean × lead + z × SD × sqrt(lead)), EOQ = ceil(sqrt(2 × annual demand × order cost / annual holding cost)). Normal/independence approximation, not guaranteed service target.
- Adaptive weekly: every 7 days order up to forecast over lead + review plus normal safety stock from trailing 56-day demand SD. Uses validation-selected model and only prior days. Forecast refreshed at review dates; not the fixed-origin test forecast. 
- Initial stock = ceil(mean × (lead + review) + z × SD × sqrt(lead + review)), estimated from pre-test only.

| Policy | Total simulated cost | Fill rate | Average on-hand per series/day | Terminal on-hand | Terminal pipeline |
|---|---:|---:|---:|---:|---:|
| Fixed weekly | $15,688.84 | 95.21% | 185.12 | 27,669 | 11,562 |
| ROP + EOQ | $4,061.12 | 99.48% | 267.90 | 39,404 | 8,339 |
| Adaptive weekly | $9,929.15 | 98.21% | 108.73 | 9,859 | 11,057 |

ROP + EOQ reduces modeled cost by 74.11% and raises fill rate by 4.27 percentage points relative to fixed weekly. It does so largely by ordering less frequently: order fees fall from $9,000 to $1,640. It holds more inventory. Adaptive weekly has the least average stock. Costs include ordering, holding and shortage penalties only; exclude purchase cash flows, capacity and terminal valuation. Different terminal on-hand/in-transit balances and short 84-day test horizon limit interpretation. These results are not actual corporate savings; varying cost assumptions and longer evaluation may alter the ranking. No actual cost optimization claim beyond modeled policy comparison.

## Quality checks

- Exact data joins, 109,200 rows; no duplicate key or missing price.
- Same test demand across policies, balance opening + receipts - fulfilled = ending; demand = fulfilled + lost; all ending inventory nonnegative.
- Excel formula sample reconciled to independent batch costs ($102.00598, $55.31042, $72.47430); dashboard totals match CSV; no Excel formula error found in scan.
- SQL query outputs executed on real sample. Native Power BI/Power Query not run here. The standalone notebook is written for Kaggle standard CPU environment; the main pipeline was executed locally on the provided files.

## Resume wording / 简历参考

**零售经营分析与库存管理 | Excel、SQL、Power BI（数据模型及 DAX 配置）**
- 基于 Walmart M5 真实销量及价格数据，构建覆盖 3 家门店、50 种商品和 10.92 万条日销售记录的分析数据集，实现经营指标、门店绩效与 ABC-XYZ 商品分类分析；制作交互式经营看板。
- 采用严格时间划分对比季节性朴素预测、移动平均与指数平滑，验证集选模策略在测试期相较朴素预测的 WAPE 降低约 30.2%。
- 基于实际历史销量与模拟成本参数，构建安全库存、EOQ 及动态补货策略，比较库存成本和服务水平；在设定模拟情景下，ROP+EOQ 较固定周期补货成本降低 74.1%，需求满足率提升 4.27 个百分点。

**Retail Business Intelligence & Inventory Management | Excel, SQL, BI**
- Integrated 109,200 actual Walmart M5 daily sales records across 3 stores and 50 products; developed an interactive dashboard, sales KPIs and ABC–XYZ segmentation.
- Benchmarked seasonal naive, moving-average and exponential-smoothing models with chronological validation; validation-selected forecasts reduced test WAPE by 30.2% versus naive.
- Simulated reorder-point/EOQ and adaptive replenishment policies using observed sales and explicitly hypothetical inventory parameters; ROP/EOQ cut modeled cost by 74.1% and raised fill rate by 4.27 percentage points versus fixed weekly replenishment.

Only claim hands-on Power BI implementation after building it in Power BI Desktop. Do not claim real Walmart inventory savings or official competition results.
