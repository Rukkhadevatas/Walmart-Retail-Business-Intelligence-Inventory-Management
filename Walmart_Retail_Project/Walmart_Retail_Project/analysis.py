"""M5 analysis pipeline. Python reproduction; Excel/HTML outputs can be used without Python."""
from pathlib import Path
import numpy as np
import pandas as pd
import json

STORES=['CA_1','TX_1','WI_1']
CATEGORY_COUNTS={'FOODS':20,'HOUSEHOLD':15,'HOBBIES':15}
DAYS=728; VAL=56; TEST=84; H=28
METHODS=['Naive','Seasonal naive','MA28','SES','Selected']
PARAMS=dict(lead=7, review=7, order_cost=5.0, holding_annual_fraction=.25, shortage_price_fraction=.5, purchase_price_fraction=.6, service_z=1.644854)

def locate(root,stem):
    root=Path(root)
    for suffix in ['.csv','.csv.zip']:
        f=root/(stem+suffix)
        if f.exists(): return f
    for suffix in ['.csv','.csv.zip']:
        matches=sorted(root.rglob(stem+suffix))
        if matches:return matches[0]
    raise FileNotFoundError(stem)

def load_data(root):
    sp=locate(root,'sales_train_evaluation'); cp=locate(root,'calendar'); pp=locate(root,'sell_prices')
    meta=['id','item_id','dept_id','cat_id','store_id','state_id']; cols=[f'd_{i}' for i in range(1942-DAYS,1942)]
    # Read only requested stores from chunks. Selection uses training period only.
    sales=pd.concat([c[c.store_id.isin(STORES)] for c in pd.read_csv(sp,usecols=meta+cols,chunksize=2000,dtype={c:'int16' for c in cols})],ignore_index=True)
    train_n=DAYS-VAL-TEST
    sales['train_units']=sales[cols[:train_n]].sum(axis=1)
    scores=sales.groupby(['cat_id','item_id'],as_index=False).agg(units=('train_units','sum'),stores=('store_id','nunique'))
    selected=[]
    for cat,count in CATEGORY_COUNTS.items():
        selected+=scores[(scores.cat_id==cat)&(scores.stores==len(STORES))].sort_values(['units','item_id'],ascending=[False,True]).head(count).item_id.tolist()
    sales=sales[sales.item_id.isin(selected)].sort_values(['store_id','item_id']).reset_index(drop=True)
    cal=pd.read_csv(cp); cal=cal[cal.d.isin(cols)].copy(); cal['date']=pd.to_datetime(cal.date)
    long=sales[meta+cols].melt(id_vars=meta,var_name='d',value_name='units').merge(cal[['d','date','wm_yr_wk','weekday','event_name_1','event_name_2']],on='d',validate='many_to_one')
    weeks=set(cal.wm_yr_wk)
    prices=pd.concat([p[p.store_id.isin(STORES)&p.item_id.isin(selected)&p.wm_yr_wk.isin(weeks)] for p in pd.read_csv(pp,chunksize=250000)],ignore_index=True)
    assert not prices.duplicated(['store_id','item_id','wm_yr_wk']).any()
    long=long.merge(prices,on=['store_id','item_id','wm_yr_wk'],how='left',validate='many_to_one'); missing=int(long.sell_price.isna().sum()); bad=int((long.sell_price.isna()&(long.units>0)).sum()); assert bad==0
    long['revenue']=(long.units*long.sell_price.fillna(0)).round(2); long['event']=np.where(long.event_name_1.notna()|long.event_name_2.notna(),'Event','Non-event'); long['series_id']=long.store_id+'|'+long.item_id; long['month']=long.date.dt.strftime('%Y-%m'); long=long.sort_values(['series_id','date']).reset_index(drop=True)
    assert len(long)==len(sales)*DAYS and not long.duplicated(['series_id','date']).any()
    return long, dict(rows=len(long),series=len(sales),products=len(selected),stores=len(STORES),date_start=str(long.date.min().date()),date_end=str(long.date.max().date()),missing_price_zero_sales=missing,missing_price_positive_sales=bad)

def predictions(hist,h=H):
    level=float(hist[0]); alpha=.2
    for x in hist[1:]:level=alpha*x+(1-alpha)*level
    return np.array([np.repeat(hist[-1],h),np.resize(hist[-7:],h),np.repeat(hist[-28:].mean(),h),np.repeat(level,h)])

def run_models(sales):
    rows=[]; summary=[]; items=[]; inv=[]; plans=[]; forecast_future=[]
    p=PARAMS; n=DAYS; val_start=n-VAL-TEST; test_start=n-TEST
    for sid,g in sales.groupby('series_id',sort=True):
        g=g.sort_values('date'); y=g.units.to_numpy(float); dates=g.date.to_numpy(); cat=g.cat_id.iloc[0]; store=g.store_id.iloc[0]; item=g.item_id.iloc[0]; dept=g.dept_id.iloc[0]
        v=np.zeros(4)
        for t in range(val_start,test_start,H):v+=np.abs(predictions(y[:t])-y[t:t+H]).sum(axis=1)
        chosen=int(np.argmin(v)); preds=[]
        for t in range(test_start,n,H):
            mat=predictions(y[:t]); mat=np.vstack([mat,mat[chosen]]); preds.append(mat)
            for i,method in enumerate(METHODS):
                for j in range(H):rows.append((sid,store,item,cat,pd.Timestamp(dates[t+j]),pd.Timestamp(dates[t-1]),method,float(y[t+j]),float(mat[i,j]),float(abs(y[t+j]-mat[i,j]))))
        mat=np.hstack(preds); denom=y[test_start:].sum()
        for i,m in enumerate(METHODS):summary.append((sid,store,item,cat,m,METHODS[chosen],float(np.abs(mat[i]-y[test_start:]).sum()),float(denom),float(np.mean(np.abs(mat[i]-y[test_start:])))))
        future=predictions(y)[chosen]
        for j,f in enumerate(future):forecast_future.append((sid,store,item,cat,pd.Timestamp(dates[-1])+pd.Timedelta(days=j+1),float(f),METHODS[chosen]))
        train=g.iloc[:test_start]; mu=float(train.units.mean()); sd=float(train.units.std(ddof=1)); price=float(train.sell_price.dropna().median()); hold=price*p['purchase_price_fraction']*p['holding_annual_fraction']/365; short=price*p['shortage_price_fraction']; K=p['order_cost']; L=p['lead']; R=p['review']; z=p['service_z']; eoq=max(1,int(np.ceil(np.sqrt(2*365*mu*K/max(hold*365,1e-9))))); ss=z*sd*np.sqrt(L); rop=int(np.ceil(mu*L+ss)); init=int(np.ceil(mu*(L+R)+z*sd*np.sqrt(L+R))); fixed=max(1,int(np.ceil(mu*R))); items.append((sid,store,item,cat,dept,float(train.revenue.sum()),mu,sd,sd/mu if mu>0 else 0,price,hold,short,K,init,eoq,rop,fixed))
        for strategy in ['Fixed weekly','ROP + EOQ','Adaptive weekly']:
            stock=init; orders={}; totcost=0
            for t in range(test_start,n):
                beg=stock; receipt=orders.pop(t,0); available=beg+receipt; sold=min(available,y[t]); lost=y[t]-sold; stock=available-sold; pipeline=sum(orders.values()); pos=stock+pipeline; q=0
                if strategy=='Fixed weekly' and (t-test_start)%R==0:q=fixed
                elif strategy=='ROP + EOQ' and pos<=rop:q=eoq*max(1,int(np.ceil((rop-pos+1)/eoq)))
                elif strategy=='Adaptive weekly' and (t-test_start)%R==0:
                    hist=y[:t]; forecast=predictions(hist,L+R)[chosen]; target=int(np.ceil(forecast.sum()+z*np.std(hist[-56:],ddof=1)*np.sqrt(L+R))); q=max(0,target-pos)
                if q>0:orders[t+L]=orders.get(t+L,0)+q
                hc=stock*hold; sc=lost*short; oc=K*(q>0)
                inv.append((sid,store,item,cat,pd.Timestamp(dates[t]),strategy,y[t],beg,receipt,sold,lost,stock,pipeline,q,hc,sc,oc,hc+sc+oc))
            plans.append((sid,store,item,cat,strategy,stock,sum(orders.values())))
    forecast=pd.DataFrame(rows,columns='series_id store_id item_id cat_id date origin method actual forecast abs_error'.split())
    fs=pd.DataFrame(summary,columns='series_id store_id item_id cat_id method selected_model abs_error actual mae'.split()); fs['wape']=fs.abs_error/fs.actual.replace(0,np.nan)
    cls=pd.DataFrame(items,columns='series_id store_id item_id cat_id dept_id training_revenue mean_daily sd_daily cv median_price holding_daily shortage_unit order_cost initial_stock eoq rop fixed_order'.split())
    # ABC rank using pre-test revenue within each store, XYZ based on coefficient of variation.
    cls=cls.sort_values(['store_id','training_revenue','item_id'],ascending=[True,False,True]); cum=cls.groupby('store_id').training_revenue.cumsum(); total=cls.groupby('store_id').training_revenue.transform('sum'); previous=(cum-cls.training_revenue)/total
    cls['abc']=np.select([previous<.8,previous<.95],['A','B'],'C'); cls['xyz']=np.select([cls.cv<=.5,cls.cv<=1],['X','Y'],'Z'); cls['abc_xyz']=cls.abc+cls.xyz
    inv=pd.DataFrame(inv,columns='series_id store_id item_id cat_id date strategy demand opening receipts fulfilled lost ending pipeline_before order_qty holding_cost shortage_cost order_cost total_cost'.split()); end=pd.DataFrame(plans,columns='series_id store_id item_id cat_id strategy terminal_stock terminal_pipeline'.split())
    future=pd.DataFrame(forecast_future,columns='series_id store_id item_id cat_id date forecast selected_model'.split())
    return forecast,fs,cls,inv,end,future

def summaries(sales,forecast,fs,cls,inv,end):
    model=fs.groupby('method',sort=False).agg(abs_error=('abs_error','sum'),actual=('actual','sum'),mae=('mae','mean')).reset_index(); model['wape']=model.abs_error/model.actual
    inventory=inv.groupby('strategy',sort=False).agg(total_cost=('total_cost','sum'),holding_cost=('holding_cost','sum'),shortage_cost=('shortage_cost','sum'),order_cost=('order_cost','sum'),demand=('demand','sum'),fulfilled=('fulfilled','sum'),lost=('lost','sum'),average_stock=('ending','mean'),order_units=('order_qty','sum')).reset_index(); inventory['fill_rate']=inventory.fulfilled/inventory.demand; inventory=inventory.merge(end.groupby('strategy')[['terminal_stock','terminal_pipeline']].sum().reset_index(),on='strategy'); inventory['cost_reduction']=1-inventory.total_cost/inventory.loc[inventory.strategy=='Fixed weekly','total_cost'].iloc[0]
    monthly=sales.groupby(['month','store_id','cat_id'],as_index=False).agg(units=('units','sum'),revenue=('revenue','sum'))
    store=sales.groupby('store_id',as_index=False).agg(units=('units','sum'),revenue=('revenue','sum'))
    category=sales.groupby('cat_id',as_index=False).agg(units=('units','sum'),revenue=('revenue','sum'))
    return model,inventory,monthly,store,category

def main(root,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    sales,quality=load_data(root); forecast,fs,cls,inv,end,future=run_models(sales); model,inventory,monthly,store,category=summaries(sales,forecast,fs,cls,inv,end)
    # Integrity: conservation, no negative stock, actual fixed across strategies.
    assert np.allclose(inv.opening+inv.receipts-inv.fulfilled,inv.ending) and np.allclose(inv.fulfilled+inv.lost,inv.demand) and inv.ending.min()>=0
    sales['period']=np.where(sales.date>=sales.date.max()-pd.Timedelta(days=TEST-1),'Test',np.where(sales.date>=sales.date.max()-pd.Timedelta(days=TEST+VAL-1),'Validation','Train'))
    exports={'fact_sales':sales,'forecast_results':forecast,'forecast_by_series':fs,'product_classification':cls,'inventory_results':inv,'inventory_terminal':end,'future_forecast':future,'forecast_summary':model,'inventory_summary':inventory,'monthly_sales':monthly,'store_summary':store,'category_summary':category,'dim_product':sales[['item_id','dept_id','cat_id']].drop_duplicates(),'dim_store':sales[['store_id','state_id']].drop_duplicates(),'dim_date':sales[['date','month','weekday','event']].drop_duplicates()}
    for name,df in exports.items():df.to_csv(out/(name+'.csv'),index=False,float_format='%.8f')
    quality.update(validation_start=str(sales.date.max().date()-pd.Timedelta(days=VAL+TEST-1)),test_start=str(sales.date.max().date()-pd.Timedelta(days=TEST-1)),units=int(sales.units.sum()),revenue=float(sales.revenue.sum()))
    # Independent calendar completeness and exact totals.
    assert len(sales)==quality['series']*DAYS and forecast.groupby('method').size().nunique()==1
    report={'quality':quality,'parameters':PARAMS,'forecast':model.to_dict('records'),'inventory':inventory.to_dict('records')}; (out/'results.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2)); return exports,report

if __name__=='__main__':
    import sys
    main(sys.argv[1] if len(sys.argv)>1 else '/mnt/data',sys.argv[2] if len(sys.argv)>2 else 'data')
