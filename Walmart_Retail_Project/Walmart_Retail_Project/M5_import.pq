// Power Query M: rebuild the same frozen sample of real daily sales without Python.
// First unzip original M5 CSVs into RawFolder. Set ProjectFolder to extracted project root.
// Power BI / Excel > Get Data > Blank Query > Advanced Editor. Change the two paths.
let
    RawFolder = "C:\M5\",
    ProjectFolder = "C:\Walmart_Retail_Project\data\",
    ReadCsv = (p as text) => Table.PromoteHeaders(Csv.Document(File.Contents(p),[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),[PromoteAllScalars=true]),
    ProductList = List.Buffer(ReadCsv(ProjectFolder & "dim_product.csv")[item_id]),
    Stores = {"CA_1","TX_1","WI_1"},
    Days = List.Transform({1214..1941}, each "d_" & Text.From(_)),
    Meta = {"id","item_id","dept_id","cat_id","store_id","state_id"},
    SalesRaw = ReadCsv(RawFolder & "sales_train_evaluation.csv"),
    SalesCols = Table.SelectColumns(SalesRaw, List.Combine({Meta, Days})),
    Sample = Table.SelectRows(SalesCols, each List.Contains(Stores,[store_id]) and List.Contains(ProductList,[item_id])),
    Long = Table.Unpivot(Sample, Days, "d", "units"),
    SalesTypes = Table.TransformColumnTypes(Long,{{"units", Int64.Type}},"en-US"),
    Cal0 = ReadCsv(RawFolder & "calendar.csv"),
    Cal = Table.TransformColumnTypes(Table.SelectColumns(Cal0,{"d","date","wm_yr_wk","weekday","event_name_1","event_name_2"}),{{"date",type date},{"wm_yr_wk",Int64.Type}},"en-US"),
    JoinCal = Table.NestedJoin(SalesTypes,{"d"},Cal,{"d"},"Calendar",JoinKind.LeftOuter),
    ExpandCal = Table.ExpandTableColumn(JoinCal,"Calendar",{"date","wm_yr_wk","weekday","event_name_1","event_name_2"}),
    Price0 = ReadCsv(RawFolder & "sell_prices.csv"),
    PriceSample = Table.SelectRows(Price0, each List.Contains(Stores,[store_id]) and List.Contains(ProductList,[item_id])),
    Price = Table.TransformColumnTypes(PriceSample,{{"wm_yr_wk",Int64.Type},{"sell_price",type number}},"en-US"),
    JoinPrice = Table.NestedJoin(ExpandCal,{"store_id","item_id","wm_yr_wk"},Price,{"store_id","item_id","wm_yr_wk"},"Prices",JoinKind.LeftOuter),
    ExpandPrice = Table.ExpandTableColumn(JoinPrice,"Prices",{"sell_price"}),
    Revenue = Table.AddColumn(ExpandPrice,"revenue",each if [sell_price] = null then (if [units]=0 then 0 else error "Missing positive-sales price") else Number.Round([units]*[sell_price],2),type number),
    Series = Table.AddColumn(Revenue,"series_id", each [store_id]&"|"&[item_id], type text),
    Month = Table.AddColumn(Series,"month",each Date.ToText([date],"yyyy-MM"),type text),
    Event = Table.AddColumn(Month,"event", each if ([event_name_1]<>null and [event_name_1]<>"") or ([event_name_2]<>null and [event_name_2]<>"") then "Event" else "Non-event",type text),
    Period = Table.AddColumn(Event,"period", each if [date]>=#date(2016,2,29) then "Test" else if [date]>=#date(2016,1,4) then "Validation" else "Train",type text)
in
    Period
