#!/usr/bin/env python3
"""End-to-end EDA, statistical tests, chart exports and quantified scenarios."""
from __future__ import annotations
import argparse, json, math, warnings
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy.stats import chi2_contingency, pointbiserialr, pearsonr, mannwhitneyu
warnings.filterwarnings('ignore', category=FutureWarning)

CURRENCY = lambda x: f"₹{x:,.0f}"


def load_clean(path: Path) -> pd.DataFrame:
    dtypes = {
        'transaction_id': 'string', 'product_id': 'string',
        'product_category': 'category', 'sub_category': 'category',
        'payment_mode': 'category', 'order_status': 'category',
        'return_reason': 'category', 'buyer_state': 'category', 'seller_state': 'category',
        'customer_segment': 'category', 'device_type': 'category', 'browser_type': 'category',
        'loyalty_member': 'category', 'user_id': 'Int32', 'quantity': 'Int16',
        'discount_percent': 'float32', 'return_flag': 'int8', 'has_reviews': 'int8',
        'cross_state_order': 'int8'
    }
    df = pd.read_csv(path, dtype=dtypes, parse_dates=['transaction_date', 'delivery_date', 'return_date'], low_memory=False)
    return df


def save_csv(df, path):
    path.parent.mkdir(parents=True, exist_ok=True); df.to_csv(path, index=False)


def cramers_v(contingency):
    """Bias-uncorrected Cramer's V for a contingency table."""
    if contingency.empty or contingency.to_numpy().sum() == 0:
        return None
    rows, cols = contingency.shape
    denominator = contingency.to_numpy().sum() * min(rows - 1, cols - 1)
    if denominator <= 0:
        return None
    chi2 = chi2_contingency(contingency, correction=False)[0]
    return float(math.sqrt(chi2 / denominator))


def chart_bar(series, title, ylabel, path, horizontal=False, rotate=0, fmt=None):
    fig, ax = plt.subplots(figsize=(9, 5.2))
    if horizontal:
        series.sort_values().plot(kind='barh', ax=ax)
    else:
        series.plot(kind='bar', ax=ax)
        if rotate: ax.tick_params(axis='x', rotation=rotate)
    ax.set_title(title, weight='bold', pad=12); ax.set_ylabel(ylabel); ax.set_xlabel('')
    ax.grid(axis='x' if horizontal else 'y', alpha=.25); ax.spines[['top','right']].set_visible(False)
    if fmt:
        for p in ax.patches:
            val=p.get_width() if horizontal else p.get_height()
            label=fmt(val)
            if horizontal: ax.text(val, p.get_y()+p.get_height()/2, ' '+label, va='center', fontsize=8)
            else: ax.text(p.get_x()+p.get_width()/2, val, label, ha='center', va='bottom', fontsize=8, rotation=0)
    fig.tight_layout(); fig.savefig(path, dpi=160, bbox_inches='tight'); plt.close(fig)


def run_eda(cleaned_path: str, profile_path: str, outdir: str):
    output = Path(outdir); charts = output / 'visualizations'; tables = output / 'data' / 'analysis'
    charts.mkdir(parents=True, exist_ok=True); tables.mkdir(parents=True, exist_ok=True)
    for subdir in ['return_analysis','delivery_analysis','payment_analysis','regional_analysis','category_analysis','customer_analysis','time_series']:
        (charts / subdir).mkdir(parents=True, exist_ok=True)
    df = load_clean(Path(cleaned_path))
    with open(profile_path, encoding='utf-8') as f: profile=json.load(f)
    n=len(df); returned=int(df.return_flag.sum()); total_revenue=float(df.revenue_incl_gst.sum())
    total_order_value=float(df.order_value.sum()); refunds=float(df.loc[df.return_flag.eq(1), 'refund_amount'].fillna(0).sum())
    metrics={
        'rows_cleaned':n, 'unique_transactions':int(df.transaction_id.nunique()),
        'unique_customers':int(df.user_id.nunique()), 'return_count':returned,
        'return_rate':returned/n, 'revenue_incl_gst_total':total_revenue,
        'merchandise_value_total':total_order_value, 'cleaned_refund_value_total':refunds,
        'average_order_value_incl_gst':total_revenue/n,
        'date_min':str(df.transaction_date.min().date()), 'date_max':str(df.transaction_date.max().date()),
        'payment_mode_unknown_rate':float(df.payment_mode.astype('string').eq('Unknown').mean()),
        'loyalty_unknown_rate':float(df.loyalty_member.astype('string').eq('Unknown').mean()),
        'delivery_date_missing_rate':float(df.delivery_date.isna().mean()),
        'delivery_days_available':int(df.delivery_days.notna().sum()),
        'delivery_7d_proxy_rate':float(df.delivery_within_7d_proxy.mean()),
        'on_time_sla_computable':False,
        'true_profit_margin_computable':False,
    }

    # Return analytics
    ret_cat=df.groupby('product_category', observed=True).agg(transactions=('transaction_id','nunique'),returns=('return_flag','sum'),revenue=('revenue_incl_gst','sum'),refund_value=('refund_amount','sum')).reset_index()
    ret_cat['return_rate']=ret_cat.returns/ret_cat.transactions
    ret_cat=ret_cat.sort_values('return_rate',ascending=False)
    ret_reason=(df[df.return_flag.eq(1)].groupby(['product_category','return_reason'], observed=True).size().rename('returns').reset_index().sort_values('returns',ascending=False))
    if not ret_reason.empty:
        ret_reason['category_return_total'] = ret_reason.groupby('product_category').returns.transform('sum')
        ret_reason['share_within_category'] = ret_reason.returns / ret_reason.category_return_total
        ret_reason['share_all_returns'] = ret_reason.returns / returned if returned else 0.0
    ret_state=df.groupby('buyer_state',observed=True).agg(transactions=('transaction_id','nunique'),returns=('return_flag','sum')).reset_index()
    ret_state['return_rate']=ret_state.returns/ret_state.transactions
    seller_corr=pointbiserialr(df.return_flag.astype(float), df.seller_rating.astype(float))
    ret_by_rating=(df.assign(rating_band=pd.cut(df.seller_rating,[0,2,3,4,5],labels=['1-2','2-3','3-4','4-5'],include_lowest=True))
                   .groupby('rating_band',observed=True).return_flag.agg(['count','mean']).reset_index())
    ret_days=df.loc[df.return_flag.eq(1),'return_lead_days'].dropna()
    return_day_stats={'n_with_return_date':int(len(ret_days)), 'median_days':float(ret_days.median()) if len(ret_days) else None,
                      'p80_days':float(ret_days.quantile(.8)) if len(ret_days) else None,
                      'p90_days':float(ret_days.quantile(.9)) if len(ret_days) else None,
                      'share_within_30d':float((ret_days<=30).mean()) if len(ret_days) else None,
                      'share_after_30d':float((ret_days>30).mean()) if len(ret_days) else None,
                      'optimal_return_window_computable':False}
    return_timing = (pd.cut(ret_days, bins=[-0.001,7,14,30,np.inf],
                            labels=['0-7 days','8-14 days','15-30 days','Over 30 days'])
                     .value_counts(sort=False).rename_axis('return_window').reset_index(name='returns'))
    return_timing['share_of_returns_with_valid_return_date'] = (
        return_timing.returns / len(ret_days) if len(ret_days) else 0.0
    )

    # Delivery analytics - use a transparent 7-day proxy, not a claimed SLA.
    delivered=df[df.delivery_days.notna()].copy()
    del_state=delivered.groupby('buyer_state',observed=True).agg(deliveries=('transaction_id','nunique'),avg_delivery_days=('delivery_days','mean'),median_delivery_days=('delivery_days','median'),within_7d_proxy=('delivery_within_7d_proxy','mean')).reset_index()
    del_state['within_7d_proxy_pct'] = del_state.within_7d_proxy * 100
    del_state['contractual_on_time_pct'] = np.nan
    del_state['sla_measurement_status'] = 'Not measurable: promised delivery date/SLA absent'
    del_cat=delivered.groupby('product_category',observed=True).delivery_days.agg(['count','mean','median']).reset_index().rename(columns={'count':'deliveries','mean':'avg_delivery_days','median':'median_delivery_days'})
    cross=delivered.groupby('cross_state_order').delivery_days.agg(['count','mean','median','std']).reset_index()
    cross['lane_type'] = cross.cross_state_order.map({0:'Same-state proxy',1:'Cross-state proxy'})
    delivery_delay_state = (delivered.assign(delivery_over_30=delivered.delivery_days.gt(30))
                            .groupby('buyer_state',observed=True)
                            .agg(deliveries=('transaction_id','nunique'),
                                 over_30d_deliveries=('delivery_over_30','sum'),
                                 pct_over_30d=('delivery_over_30','mean')).reset_index())
    delivery_delay_category = (delivered.assign(delivery_over_30=delivered.delivery_days.gt(30))
                               .groupby('product_category',observed=True)
                               .agg(deliveries=('transaction_id','nunique'),
                                    over_30d_deliveries=('delivery_over_30','sum'),
                                    pct_over_30d=('delivery_over_30','mean')).reset_index())
    monthly=delivered.assign(month=delivered.transaction_date.dt.to_period('M').astype(str),monsoon=delivered.transaction_date.dt.month.isin([6,7,8,9])).groupby('monsoon').delivery_days.agg(['count','mean','median']).reset_index()
    monsoon_on=delivered.loc[delivered.transaction_date.dt.month.isin([6,7,8,9]),'delivery_days']
    non_monsoon=delivered.loc[~delivered.transaction_date.dt.month.isin([6,7,8,9]),'delivery_days']
    monsoon_test=mannwhitneyu(monsoon_on,non_monsoon,alternative='two-sided') if len(monsoon_on) and len(non_monsoon) else None
    delivery_rating_corr=pearsonr(delivered.delivery_days,delivered.customer_rating) if len(delivered)>2 else None

    # Payment analytics
    payment_all=df.payment_mode.astype('string').value_counts(dropna=False).rename_axis('payment_mode').reset_index(name='transactions')
    payment_all['share_all_transactions']=payment_all.transactions/n
    known=df[df.payment_mode.astype('string').ne('Unknown')]
    payment_known=known.groupby('payment_mode',observed=True).agg(transactions=('transaction_id','nunique'),return_rate=('return_flag','mean'),aov=('revenue_incl_gst','mean')).reset_index()
    payment_state=pd.crosstab(df.buyer_state,df.payment_mode.astype('string'),normalize='index')
    payment_segment=pd.crosstab(df.customer_segment,df.payment_mode.astype('string'),normalize='index')
    payment_device=pd.crosstab(df.device_type,df.payment_mode.astype('string'),normalize='index')
    cod_n=int(df.payment_mode.astype('string').str.casefold().eq('cod').sum())
    calendar_years=max(1,int(df.transaction_date.dt.year.max()-df.transaction_date.dt.year.min()+1))
    annual_cod=cod_n/calendar_years
    cod_20pct=annual_cod*.20
    cod_savings_low=cod_20pct*50; cod_savings_high=cod_20pct*100

    # Regional revenue and AOV use the assignment's explicit flat-18% definition.
    # Category-specific inferred GST remains available as a supplementary comparison.
    df['revenue_flat_18pct'] = df['order_value'] * 1.18
    region=df.groupby('buyer_state',observed=True).agg(
        transactions=('transaction_id','nunique'),customers=('user_id','nunique'),
        revenue=('revenue_flat_18pct','sum'),avg_order_value=('revenue_flat_18pct','mean'),
        revenue_category_gst=('revenue_incl_gst','sum'),
        avg_order_value_category_gst=('revenue_incl_gst','mean'),
        revenue_flat_18pct=('revenue_flat_18pct','sum'),
        avg_order_value_flat_18pct=('revenue_flat_18pct','mean'),
        returns=('return_flag','sum'),return_rate=('return_flag','mean'),
        avg_customer_rating=('customer_rating','mean'),avg_delivery_days=('delivery_days','mean')
    ).reset_index().sort_values('revenue',ascending=False)
    region['revenue_share'] = region.revenue / region.revenue.sum()
    region['customer_count_interpretation'] = 'Distinct transacting user IDs in buyer_state; not market penetration'
    regional_category_mix=(df.groupby(['buyer_state','product_category'],observed=True)
                           .agg(transactions=('transaction_id','nunique'),
                                revenue=('revenue_flat_18pct','sum'),
                                revenue_category_gst=('revenue_incl_gst','sum'),
                                revenue_flat_18pct=('revenue_flat_18pct','sum'))
                           .reset_index())
    regional_category_mix['state_revenue_share'] = (
        regional_category_mix.revenue /
        regional_category_mix.groupby('buyer_state').revenue.transform('sum')
    )
    category=df.groupby('product_category',observed=True).agg(
        transactions=('transaction_id','nunique'),revenue=('revenue_incl_gst','sum'),
        revenue_flat_18pct=('revenue_flat_18pct','sum'),
        order_value=('order_value','sum'),returns=('return_flag','sum'),
        return_rate=('return_flag','mean'),avg_customer_rating=('customer_rating','mean'),
        avg_shipping_cost=('shipping_cost','mean'),gst=('gst_amount','sum')
    ).reset_index().sort_values('revenue',ascending=False)
    category['revenue_rank'] = np.arange(1, len(category)+1)
    category['revenue_share'] = category.revenue / category.revenue.sum()
    shipping_by_cat=df.groupby('product_category',observed=True).shipping_cost.sum()
    category['shipping_cost_total']=category.product_category.map(shipping_by_cat).astype(float)
    source_shipping = pd.to_numeric(df.shipping_cost_source_value, errors='coerce')
    shipping_quality = (df.assign(shipping_source=source_shipping)
                        .groupby('product_category',observed=True)
                        .agg(source_negative_rows=('shipping_source',lambda x:x.lt(0).sum()),
                             source_zero_rows=('shipping_source',lambda x:x.eq(0).sum()),
                             source_missing_rows=('shipping_source',lambda x:x.isna().sum()),
                             source_over_500_rows=('shipping_source',lambda x:x.gt(500).sum()),
                             source_valid_nonnegative_mean=('shipping_source',lambda x:x.where(x.between(0,500)).mean()),
                             source_valid_nonnegative_median=('shipping_source',lambda x:x.where(x.between(0,500)).median()),
                             cleaned_shipping_mean=('shipping_cost','mean'))
                        .reset_index())
    negative_shipping_source_records = df.loc[
        df.shipping_cost_negative_flag.eq(1),
        ['transaction_id','product_category','buyer_state','seller_state',
         'shipping_cost_source_value','refund_amount_source_value','return_flag','order_status']
    ].copy()
    negative_shipping_source_records['classification_status'] = (
        'Unresolved: no linked shipping adjustment/refund identifier'
    )
    negative_shipping_return_comparison = (
        negative_shipping_source_records.groupby('return_flag',observed=True)
        .agg(negative_shipping_rows=('transaction_id','nunique'),
             mean_negative_shipping_amount=('shipping_cost_source_value','mean'),
             mean_recorded_refund_amount=('refund_amount_source_value','mean'))
        .reset_index()
    )
    category['pre_cogs_fulfilment_contribution']=category.order_value-category.shipping_cost_total
    category['pre_cogs_contribution_margin_pct'] = np.where(
        category.order_value.gt(0),
        category.pre_cogs_fulfilment_contribution / category.order_value * 100,
        np.nan
    )
    category['gross_profit_or_margin_status'] = 'Not measurable: cost_of_goods field absent'
    high_price_rows = df.loc[df.product_price.gt(50_000)].copy()
    price_outliers_by_sku = (high_price_rows.groupby(
        ['product_category','product_id'], dropna=False, observed=True
    ).agg(transaction_rows=('transaction_id','nunique'),
          max_observed_price=('product_price','max'),
          has_over_500k=('product_price_over_500k_flag','max'))
     .reset_index().sort_values('max_observed_price',ascending=False))
    price_outliers_by_sku['product_name_available'] = False
    category_month = (df.assign(year=df.transaction_date.dt.year,
                                month_num=df.transaction_date.dt.month,
                                month=df.transaction_date.dt.to_period('M').astype(str))
                     .groupby(['product_category','year','month_num','month'],observed=True)
                     .agg(transactions=('transaction_id','nunique'),
                          revenue=('revenue_incl_gst','sum'),
                          return_rate=('return_flag','mean'),
                          avg_customer_rating=('customer_rating','mean'),
                          avg_shipping_cost=('shipping_cost','mean'))
                     .reset_index()
                     .sort_values(['product_category','year','month_num']))
    # No COGS exists; this contribution proxy is not gross profit.

    # Customer segmentation / CLV / repeat purchase behavior.
    user_agg=df.groupby('user_id',dropna=True).agg(orders=('transaction_id','nunique'),clv_revenue=('revenue_incl_gst','sum'),first_purchase=('transaction_date','min'),last_purchase=('transaction_date','max')).reset_index()
    user_segment=(df.groupby('user_id',dropna=True).customer_segment.agg(lambda s:s.value_counts().index[0]).rename('segment').reset_index())
    user_agg=user_agg.merge(user_segment,on='user_id',how='left')
    seg_clv=user_agg.groupby('segment').agg(customers=('user_id','nunique'),avg_clv=('clv_revenue','mean'),median_clv=('clv_revenue','median'),repeat_customer_rate=('orders',lambda s:(s>1).mean()),avg_orders=('orders','mean')).reset_index()
    seg_txn=df.groupby('customer_segment',observed=True).agg(transactions=('transaction_id','nunique'),aov=('revenue_incl_gst','mean'),return_rate=('return_flag','mean'),rating=('customer_rating','mean')).reset_index()
    loyalty=df[df.loyalty_member.astype('string').ne('Unknown')].groupby('loyalty_member',observed=True).agg(transactions=('transaction_id','nunique'),aov=('revenue_incl_gst','mean'),return_rate=('return_flag','mean'),unique_customers=('user_id','nunique')).reset_index()
    def resolve_user_loyalty(values):
        known_values=set(values.astype('string').dropna()) - {'Unknown'}
        if not known_values: return 'Unknown'
        if len(known_values)>1: return 'Mixed'
        return next(iter(known_values))
    user_loyalty=(df.groupby('user_id',dropna=True).loyalty_member
                  .agg(resolve_user_loyalty).rename('loyalty_status').reset_index())
    user_agg=user_agg.merge(user_loyalty,on='user_id',how='left')
    loyalty_user_metrics=(user_agg.groupby('loyalty_status')
                          .agg(customers=('user_id','nunique'),
                               repeat_customer_rate=('orders',lambda s:(s>1).mean()),
                               avg_orders=('orders','mean'),
                               avg_historical_clv=('clv_revenue','mean'),
                               median_historical_clv=('clv_revenue','median'))
                          .reset_index())
    user_agg['order_count_band']=pd.cut(user_agg.orders,
        bins=[0,1,2,5,10,np.inf],
        labels=['1 order','2 orders','3-5 orders','6-10 orders','>10 orders'])
    order_frequency=(user_agg.groupby('order_count_band',observed=True)
                     .agg(customers=('user_id','nunique')).reset_index())
    order_frequency['customer_share']=order_frequency.customers / order_frequency.customers.sum()
    device=df.groupby(['customer_segment','device_type'],observed=True).size().rename('transactions').reset_index()
    device['share_within_segment'] = device.transactions / device.groupby('customer_segment').transactions.transform('sum')

    # Time series and seasonality
    df['month']=df.transaction_date.dt.to_period('M').astype(str)
    monthly_rev=df.groupby('month',observed=True).agg(transactions=('transaction_id','nunique'),revenue=('revenue_incl_gst','sum'),return_rate=('return_flag','mean')).reset_index().sort_values('month')
    yearly=df.assign(year=df.transaction_date.dt.year).groupby('year').agg(revenue=('revenue_incl_gst','sum'),transactions=('transaction_id','nunique')).reset_index()
    yearly['yoy_growth']=yearly.revenue.pct_change()
    month_season=df.assign(month_num=df.transaction_date.dt.month).groupby('month_num').revenue_incl_gst.agg(['sum','mean','count']).reset_index()
    month_season['month_name']=pd.to_datetime(month_season.month_num.astype('string').str.zfill(2),format='%m').dt.strftime('%b')
    weekday=df.assign(day_type=np.where(df.transaction_date.dt.day_of_week>=5,'Weekend','Weekday')).groupby('day_type').agg(transactions=('transaction_id','nunique'),revenue=('revenue_incl_gst','sum'),aov=('revenue_incl_gst','mean')).reset_index()
    yearly_return=df.assign(year=df.transaction_date.dt.year).groupby('year').return_flag.mean().reset_index(name='return_rate')
    category_month_returns=(df.assign(year=df.transaction_date.dt.year,
                                       month_num=df.transaction_date.dt.month,
                                       month=df.transaction_date.dt.to_period('M').astype(str))
                            .groupby(['product_category','year','month_num','month'],observed=True)
                            .agg(transactions=('transaction_id','nunique'),
                                 returns=('return_flag','sum'),
                                 return_rate=('return_flag','mean'),
                                 revenue=('revenue_incl_gst','sum'))
                            .reset_index()
                            .sort_values(['product_category','year','month_num']))
    clothing_rows = df.loc[df.product_category.astype('string').str.casefold().eq('clothing')]
    clothing_subcategory_month_returns = (
        clothing_rows.assign(year=clothing_rows.transaction_date.dt.year,
                             month_num=clothing_rows.transaction_date.dt.month,
                             month=clothing_rows.transaction_date.dt.to_period('M').astype(str))
        .groupby(['sub_category','year','month_num','month'],observed=True)
        .agg(transactions=('transaction_id','nunique'),
             returns=('return_flag','sum'),
             return_rate=('return_flag','mean'),
             revenue=('revenue_incl_gst','sum'))
        .reset_index()
        .sort_values(['sub_category','year','month_num'])
    )

    # Outlier and data-quality checks on the cleaned data, preserving source flags.
    anomaly={
        'product_price_over_50000':int(df['product_price_over_50k_flag'].sum()),
        'product_price_over_500000':int(df['product_price_over_500k_flag'].sum()),
        'unique_product_ids_over_50000':int(high_price_rows.product_id.nunique()),
        'unique_product_ids_over_500000':int(df.loc[df.product_price_over_500k_flag.eq(1),'product_id'].nunique()),
        'delivery_days_over_30':int((df.delivery_days>30).sum()),
        'session_duration_over_300_min':int(df['session_over_300_flag'].sum()),
        'session_duration_over_600_min':int(df['session_over_600_flag'].sum()),
        'zero_gst_source_flagged':int(df['gst_zero_source_flag'].sum()),
        'negative_shipping_source_flagged':int(df['shipping_cost_negative_flag'].sum()),
        'zero_gst_rows_after_recalculation':int((df.gst_amount==0).sum()),
        'zero_gst_on_positive_taxable_base':int(((df.gst_amount==0) & ((df.final_price*df.quantity)>0)).sum()),
        'negative_shipping_cost_source_flagged':int(df['shipping_cost_negative_flag'].sum()),
        'negative_shipping_unique_transactions':int(df.loc[df.shipping_cost_negative_flag.eq(1),'transaction_id'].nunique()),
        'negative_shipping_rows_also_returned':int((df.shipping_cost_negative_flag.eq(1) & df.return_flag.eq(1)).sum()),
        'negative_shipping_return_overlap_rate':float(df.loc[df.shipping_cost_negative_flag.eq(1),'return_flag'].mean()) if df.shipping_cost_negative_flag.sum() else None,
        'negative_final_price_rows_after_cleaning':int((df.final_price<0).sum()),
        'discount_negative_source_flagged':int(df['discount_negative_flag'].sum()),
        'discount_over_100_source_flagged':int(df['discount_over_100_flag'].sum()),
        'delivery_date_missing_source_flagged':int(df['delivery_date_missing_flag'].sum()),
        'delivery_date_before_transaction_flagged':int(df['delivery_date_before_transaction_flag'].sum()),
        'return_reason_without_return_flagged':int(df['return_reason_without_return_flag'].sum()),
        'return_date_without_return_flagged':int(df['return_date_without_return_flag'].sum()),
        'unparsed_transaction_dates':int(df.transaction_date.isna().sum()),
        'missing_delivery_dates_after_cleaning':int(df.delivery_date.isna().sum()),
    }

    # Statistical tests. Interpret p-values with the very large sample size in mind.
    cont=pd.crosstab(df.buyer_state,df.return_flag)
    chi_state=chi2_contingency(cont)
    cont_category=pd.crosstab(df.product_category.astype('string'),df.return_flag)
    chi_category=chi2_contingency(cont_category)
    cont_pay=pd.crosstab(known.payment_mode.astype('string'),known.return_flag)
    chi_payment=chi2_contingency(cont_pay)
    metrics.update({
        'seller_rating_return_point_biserial_r':float(seller_corr.statistic),
        'seller_rating_return_p_value':float(seller_corr.pvalue),
        'state_return_chi2':float(chi_state.statistic),'state_return_p_value':float(chi_state.pvalue),
        'state_return_cramers_v':cramers_v(cont),
        'category_return_chi2':float(chi_category.statistic),'category_return_p_value':float(chi_category.pvalue),
        'category_return_cramers_v':cramers_v(cont_category),
        'payment_return_chi2':float(chi_payment.statistic),'payment_return_p_value':float(chi_payment.pvalue),
        'delivery_days_customer_rating_r':float(delivery_rating_corr.statistic) if delivery_rating_corr else None,
        'delivery_days_customer_rating_p_value':float(delivery_rating_corr.pvalue) if delivery_rating_corr else None,
        'monsoon_vs_non_monsoon_mannwhitney_p':float(monsoon_test.pvalue) if monsoon_test else None,
        'monsoon_avg_delivery_days':float(monsoon_on.mean()),'non_monsoon_avg_delivery_days':float(non_monsoon.mean()),
        'return_day_stats':return_day_stats,
        'annual_cod_transactions':annual_cod,
        '20pct_cod_shift_transactions_per_year':cod_20pct,
        'estimated_annual_cod_cost_savings_low_inr':cod_savings_low,
        'estimated_annual_cod_cost_savings_high_inr':cod_savings_high,
        'cleaned_refund_value_total_for_returned_rows':refunds,
        'illustrative_10pct_reduction_refund_savings_inr':refunds*.10,
        'calendar_years_covered':calendar_years,
        'revenue_flat_18pct_total':float(df.revenue_flat_18pct.sum()),
        'revenue_flat_18pct_note':'Assignment primary for regional revenue and AOV: order_value * 1.18; category-specific inferred GST remains a supplementary comparison for regional outputs',
        'market_penetration_computable':False,
        'urban_rural_return_comparison_computable':False,
        'delivery_distance_km_computable':False,
        'on_time_sla_by_state_computable':False,
        'gross_profit_margin_computable':False,
        'festival_attribution_computable':False,
        'winter_clothing_return_attribution_computable':False,
        'delivery_delay_root_cause_computable':False,
        'negative_shipping_refund_classification_computable':False,
        'top_return_category':str(ret_cat.iloc[0].product_category),
        'top_category_refund_value':float(ret_cat.iloc[0].refund_value),
        'illustrative_top_category_10pct_refund_savings_inr':float(ret_cat.iloc[0].refund_value)*.10,
        'bottom_5_state_revenue':float(region.tail(5).revenue.sum()),
        'illustrative_5pct_uplift_bottom_5_state_revenue_inr':float(region.tail(5).revenue.sum()*.05),
        'average_cleaned_refund_amount_per_return_inr':float(refunds/returned) if returned else 0.0,
        'illustrative_platform_1pp_return_reduction_refund_savings_inr':float(n*.01*(refunds/returned)) if returned else 0.0,
        'anomalies_after_cleaning':anomaly,
    })

    # Question coverage is explicit: unavailable questions remain visible with
    # their exact measurement limitation instead of being dropped or fabricated.
    coverage_rows = [
      ('A1','Category return-rate ranking','Answered','return_by_category.csv'),
      ('A2','Top return reasons by category and share','Answered','return_reasons_by_category.csv'),
      ('A3','Return-rate differences by state','Partially measurable','State test is available; urban/rural labels are absent'),
      ('A4','Seller rating vs return likelihood','Answered','Point-biserial correlation and rating-band table; ratings include imputed values'),
      ('A5','Return timing and 30-day window','Partially measurable','P80 and within/after-30-day shares are available; optimality requires policy, cost and customer-impact data'),
      ('B1','On-time delivery percentage by state','Not measurable','No promised delivery date or contractual SLA; 7-day proxy is reported separately'),
      ('B2','Average delivery days by category','Answered','delivery_by_category.csv'),
      ('B3','Distance impact on delivery time','Partially measurable','Same-state vs cross-state proxy only; no distance in kilometres or route data'),
      ('B4','Monsoon delivery pattern','Answered','Monsoon vs non-monsoon summary and Mann-Whitney test'),
      ('B5','Delivery time vs customer rating','Answered','Pearson correlation on delivered orders'),
      ('C1','Payment mode distribution','Answered','Includes Unknown share'),
      ('C2','Payment mode adoption by state','Answered','Row-normalized state × payment table'),
      ('C3','Payment mode by customer segment','Answered','Row-normalized segment × payment table'),
      ('C4','Payment mode by device type','Answered','Row-normalized device × payment table'),
      ('C5','Return rate by payment mode','Answered','Payment-specific return rates and chi-square test; Unknown excluded from inferential test'),
      ('C6','Annual savings from shifting 20% COD to UPI','Scenario only','Assumes ₹50-₹100 avoided handling cost per shifted order; not measured savings'),
      ('D1','Revenue by state','Answered','Primary measure uses the assignment formula final_price × quantity × 1.18; category-specific inferred GST is retained as a comparison'),
      ('D2','AOV by state','Answered','Primary AOV uses the flat-18% assignment convention; category-specific inferred GST AOV is retained as a comparison'),
      ('D3','Customer count / market penetration by state','Partially measurable','Distinct transacting user IDs are counted; population/addressable market denominator is absent'),
      ('D4','Return rate by state','Answered','return_by_state.csv and chi-square'),
      ('D5','Drivers of top-state performance','Partially measurable','State × category revenue mix, ratings and delivery averages are provided; not causal'),
      ('D6','Opportunity states','Exploratory only','Low-revenue states are surfaced as candidates; demand, population, competition and margin are absent'),
      ('E1','Revenue contribution by category','Answered','Revenue, rank and share exported'),
      ('E2','Profit margin by category','Not measurable','Cost of goods is absent; pre-COGS contribution proxy is not profit'),
      ('E3','Return rate by category','Answered','category_performance.csv and return_by_category.csv'),
      ('E4','Customer rating by category','Answered','category_performance.csv'),
      ('E5','Average shipping cost by category','Answered with caveat','Cleaned and original nonnegative shipping summaries are exported by category; imputed negative/missing values are separately flagged'),
      ('E6','Seasonal trends by category','Partially measurable','Category × calendar-month revenue and returns available; no festival or season-product tags'),
      ('F1','AOV by customer segment','Answered','customer_segment_metrics.csv'),
      ('F2','Return rate by customer segment','Answered','customer_segment_metrics.csv'),
      ('F3','Repeat purchase behavior','Answered','Per-user distinct transaction count and order-frequency distribution'),
      ('F4','Historical 3-year CLV by segment','Answered as historical CLV proxy','Observed revenue per user, not predictive lifetime value'),
      ('F5','Loyalty program and repeat purchase','Partially measurable','User-level repeat rates by observed loyalty label; conflicting Yes/No labels shown as Mixed'),
      ('F6','Device preference by segment','Answered','Within-segment transaction shares by device'),
      ('G1','Monthly revenue trend for 2022-2024','Answered','Monthly time series retains year and month'),
      ('G2','Seasonal peaks / named festivals','Partially measurable','Calendar-month seasonality available; no festival or promotion calendar'),
      ('G3','Weekend vs weekday effect','Answered','Transaction count, revenue and AOV'),
      ('G4','Year-over-year growth','Answered','yearly_performance.csv'),
      ('G5','Return seasonality / winter clothing returns','Partially measurable','Category and Clothing subcategory × month returns available; no explicit winter-product tag or season taxonomy'),
      ('H1','₹50K+ and ₹500K+ product prices','Partially measurable','Transaction-row thresholds and unique product_id breakdown; product names/catalog still needed to verify realism'),
      ('H2','Deliveries over 30 days and reasons','Partially measurable','Counts by state/category; no carrier, route exception or delay-reason field'),
      ('H3','Sessions over 5h and 10h','Partially measurable','Both thresholds counted; duration alone cannot prove bot traffic'),
      ('H4','Zero GST by category','Answered','Raw source zero-GST flags and recalculated positive-taxable-base anomalies'),
      ('H5','Negative shipping costs / refund classification','Partially measurable','Original negative amounts, refund amounts, return flags and states are exported for investigation; no adjustment linkage can confirm they are refunds'),
    ]
    coverage = pd.DataFrame(coverage_rows, columns=['question_id','business_question','status','implementation_or_limitation'])
    save_csv(coverage, tables/'business_question_coverage.csv')

    # Save key analytical tables.
    table_map={
        'return_timing_windows.csv':return_timing,
        'return_by_category.csv':ret_cat,'return_reasons_by_category.csv':ret_reason,
        'return_by_state.csv':ret_state,'return_by_seller_rating_band.csv':ret_by_rating,
        'delivery_by_state.csv':del_state,'delivery_by_category.csv':del_cat,'delivery_cross_state.csv':cross,
        'delivery_delay_over_30_by_state.csv':delivery_delay_state,
        'delivery_delay_over_30_by_category.csv':delivery_delay_category,
        'delivery_monsoon_comparison.csv':monthly,'payment_distribution.csv':payment_all,
        'payment_by_mode.csv':payment_known,'payment_by_state_share.csv':payment_state.reset_index(),
        'payment_by_segment_share.csv':payment_segment.reset_index(),'payment_by_device_share.csv':payment_device.reset_index(),
        'regional_performance.csv':region,'regional_category_mix.csv':regional_category_mix,
        'opportunity_state_candidates.csv':region.tail(5).assign(
            candidate_status='Exploratory low-revenue candidate; validate market demand before investment'),
        'category_performance.csv':category,'category_month_performance.csv':category_month,
        'product_price_outliers_by_sku.csv':price_outliers_by_sku,
        'shipping_cost_quality_by_category.csv':shipping_quality,
        'negative_shipping_source_records.csv':negative_shipping_source_records,
        'negative_shipping_return_comparison.csv':negative_shipping_return_comparison,
        'customer_clv_by_segment.csv':seg_clv,'customer_segment_metrics.csv':seg_txn,
        'loyalty_metrics.csv':loyalty,'loyalty_user_repeat_metrics.csv':loyalty_user_metrics,
        'device_by_segment.csv':device,'customer_order_frequency.csv':order_frequency,
        'monthly_revenue.csv':monthly_rev,'yearly_performance.csv':yearly,
        'seasonality_by_month.csv':month_season,'category_month_return_seasonality.csv':category_month_returns,
        'clothing_subcategory_month_returns.csv':clothing_subcategory_month_returns,
        'weekday_weekend.csv':weekday,'yearly_return_rate.csv':yearly_return,
    }
    for name,tab in table_map.items(): save_csv(tab, tables/name)
    with open(output/'metrics.json','w',encoding='utf-8') as f: json.dump(metrics,f,indent=2,default=lambda x: float(x) if isinstance(x,np.floating) else x)

    # Charts (13 focused exports, suitable for notebook and EDA PDF).
    chart_bar(ret_cat.set_index('product_category').return_rate*100,'Return rate by product category','Return rate (%)',charts/'return_analysis/01_return_rate_by_category.png',horizontal=True,fmt=lambda x:f'{x:.1f}%')
    top_reasons=ret_reason.groupby('return_reason').returns.sum().sort_values(ascending=False)
    chart_bar(top_reasons,'Return reasons across returned transactions','Return count',charts/'return_analysis/02_return_reasons.png',horizontal=True,fmt=lambda x:f'{x:,.0f}')
    chart_bar(ret_state.set_index('buyer_state').return_rate*100,'Return rate by buyer state','Return rate (%)',charts/'return_analysis/03_return_rate_by_state.png',horizontal=True,fmt=lambda x:f'{x:.1f}%')
    chart_bar(del_state.set_index('buyer_state').avg_delivery_days,'Average delivery days by buyer state','Average days',charts/'delivery_analysis/04_delivery_days_by_state.png',horizontal=True,fmt=lambda x:f'{x:.1f}')
    chart_bar(payment_all.set_index('payment_mode').transactions,'Payment mode mix (Unknown shown separately)','Transactions',charts/'payment_analysis/05_payment_mode_mix.png',horizontal=True,fmt=lambda x:f'{x:,.0f}')
    chart_bar(region.head(10).set_index('buyer_state').revenue/1e6,'Top states by revenue incl. GST','Revenue (₹ million)',charts/'regional_analysis/06_revenue_by_state.png',horizontal=True,fmt=lambda x:f'₹{x:.1f}M')
    chart_bar(category.set_index('product_category').revenue/1e6,'Revenue by product category','Revenue (₹ million)',charts/'category_analysis/07_revenue_by_category.png',horizontal=True,fmt=lambda x:f'₹{x:.1f}M')
    chart_bar(seg_clv.set_index('segment').avg_clv,'Average customer lifetime value by segment','Average 3-year revenue per customer (₹)',charts/'customer_analysis/08_clv_by_segment.png',horizontal=True,fmt=lambda x:f'₹{x:,.0f}')
    fig,ax=plt.subplots(figsize=(11,4.8)); ax.plot(pd.to_datetime(monthly_rev.month),monthly_rev.revenue/1e6,marker='o',linewidth=1.8)
    ax.set_title('Monthly revenue trend (2022-2024)',weight='bold'); ax.set_ylabel('Revenue (₹ million)'); ax.grid(alpha=.25); ax.spines[['top','right']].set_visible(False); fig.tight_layout(); fig.savefig(charts/'time_series/09_monthly_revenue.png',dpi=160); plt.close(fig)
    chart_bar(yearly.set_index('year').revenue/1e6,'Annual revenue incl. GST','Revenue (₹ million)',charts/'time_series/10_yearly_revenue.png',fmt=lambda x:f'₹{x:.1f}M')
    chart_bar(month_season.set_index('month_name')['mean'],'Average monthly revenue per transaction','Average revenue (₹)',charts/'time_series/11_average_revenue_by_month.png',fmt=lambda x:f'₹{x:,.0f}')
    chart_bar(weekday.set_index('day_type').aov,'Average order value: weekday vs weekend','Average revenue (₹)',charts/'time_series/12_weekday_weekend_aov.png',fmt=lambda x:f'₹{x:,.0f}')
    sample_idx=df.sample(min(100000,n),random_state=42).index
    fig,ax=plt.subplots(figsize=(9,5)); ax.scatter(df.loc[sample_idx,'seller_rating'],df.loc[sample_idx,'return_flag'],s=6,alpha=.12)
    ax.set_title('Seller rating vs return indicator (sampled points)',weight='bold'); ax.set_xlabel('Seller rating'); ax.set_ylabel('Return flag (0/1)'); ax.grid(alpha=.2); fig.tight_layout(); fig.savefig(charts/'return_analysis/13_seller_rating_return_scatter.png',dpi=160); plt.close(fig)

    # Five evidence-based, quantified recommendations. Scenario estimates overlap
    # where indicated and must not be summed into one portfolio benefit.
    top_cat=ret_cat.iloc[0].to_dict()
    top_state=region.iloc[0].to_dict()
    low_states=region.tail(5).buyer_state.tolist()
    top_cat_name=str(top_cat['product_category'])
    top_cat_reason_rows=ret_reason.loc[ret_reason.product_category.eq(top_cat_name)]
    top_cat_reasons=top_cat_reason_rows.sort_values('returns',ascending=False).return_reason.head(3).tolist()
    better_price_rows=top_cat_reason_rows.loc[top_cat_reason_rows.return_reason.eq('Better Price Found'),'returns']
    better_price_returns=int(better_price_rows.iloc[0]) if len(better_price_rows) else 0
    category_avg_refund=float(top_cat['refund_value'])/max(1,int(top_cat['returns']))
    better_price_proxy_exposure=better_price_returns*category_avg_refund
    better_price_proxy_savings=better_price_proxy_exposure*.10
    average_refund_per_return=refunds/returned if returned else 0.0
    platform_1pp_savings=float(n*.01*average_refund_per_return)
    recommendations=[
      {'priority':1,'recommendation':f"Prioritize return prevention in {top_cat_name}",
       'evidence':f"{top_cat_name} has the highest observed return rate ({top_cat['return_rate']:.2%}) and ₹{top_cat['refund_value']:,.0f} cleaned refund value (valid source amounts plus documented fallbacks for invalid/missing returned amounts). Category return differences are not statistically significant; treat this as a pilot candidate, not a proven cause.",
       'action':'Audit high-return SKUs and sellers, validate product specifications and packaging, and monitor category return rate and refund value weekly.',
       'illustrative_inr_impact':float(top_cat['refund_value'])*.10,
       'impact_label':f"₹{top_cat['refund_value']*.10:,.0f} potential avoided cleaned refund value under a 10% reduction scenario; not a forecast."},
      {'priority':2,'recommendation':'Shift a controlled share of COD orders to UPI',
       'evidence':f"COD accounts for {cod_n:,} transactions over the three-year dataset, or about {annual_cod:,.0f} per year.",
       'action':'Pilot targeted UPI incentives for repeat customers and higher-COD segments; monitor conversion, cancellations and return guardrails.',
       'illustrative_inr_impact_low':cod_savings_low,'illustrative_inr_impact_high':cod_savings_high,
       'impact_label':f"₹{cod_savings_low:,.0f}-₹{cod_savings_high:,.0f} annual avoided handling-cost scenario for shifting 20% of average annual COD volume at ₹50-₹100 per shifted order."},
      {'priority':3,'recommendation':'Run measured growth experiments in the five lowest-revenue states',
       'evidence':f"Lowest-five states by assignment-defined flat-18% revenue are {', '.join(low_states)}; {top_state['buyer_state']} is the largest state.",
       'action':'Test localized assortment, acquisition and fulfilment interventions in small cohorts; scale only after incremental demand and unit economics are measured.',
       'illustrative_inr_impact':float(region.tail(5).revenue.sum()*.05),
       'impact_label':f"₹{region.tail(5).revenue.sum()*.05:,.0f} illustrative incremental revenue at 5% uplift on bottom-five-state revenue; not profit."},
      {'priority':4,'recommendation':f"Address the Better Price Found cohort in {top_cat_name}",
       'evidence':f"{better_price_returns:,} {top_cat_name} returns cite Better Price Found. Reason-level refund totals are not exported, so the value estimate uses the category's average cleaned refund amount per return (including documented imputation for invalid/missing returned values).",
       'action':'Test price-parity checks, competitor monitoring and clearer product-value messaging on the affected SKUs; evaluate the cohort before/after.',
       'illustrative_inr_impact':better_price_proxy_savings,
       'impact_label':f"₹{better_price_proxy_savings:,.0f} estimated avoided refund value under a 10% cohort reduction; category-average refund proxy, not a reason-specific ledger total."},
      {'priority':5,'recommendation':'Set a one-percentage-point absolute return-rate reduction pilot target',
       'evidence':f"The observed return rate is {returned/n:.2%}; the scenario uses the portfolio average cleaned refund amount of ₹{average_refund_per_return:,.0f} per returned transaction, including documented fallback values.",
       'action':'Run controlled return-prevention pilots by category and reason, and track return rate and realized refunds against a holdout group.',
       'illustrative_inr_impact':platform_1pp_savings,
       'impact_label':f"₹{platform_1pp_savings:,.0f} estimated avoided refund value for a 1 percentage-point absolute reduction; this portfolio scenario overlaps category-level return scenarios and must not be added to them."},
    ]
    with open(output/'recommendations.json','w',encoding='utf-8') as f: json.dump(recommendations,f,indent=2,default=str)

    print(json.dumps({'rows':n,'charts':len(list(charts.rglob('*.png'))),'metrics':metrics},indent=2,default=str))
    return metrics


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--cleaned',default='data/processed/ecommerce-transactions-cleaned.csv'); ap.add_argument('--profile',default='data/processed/cleaning_profile.json'); ap.add_argument('--outdir',default='.'); args=ap.parse_args()
    run_eda(args.cleaned,args.profile,args.outdir)
if __name__=='__main__': main()
