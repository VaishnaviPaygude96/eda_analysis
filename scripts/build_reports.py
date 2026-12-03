#!/usr/bin/env python3
"""Build the three capstone PDF deliverables from the validated analysis outputs."""
from __future__ import annotations
import json, math
from pathlib import Path
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
                                PageBreak, Image, KeepTogether, HRFlowable)

ROOT=Path(__file__).resolve().parents[1]
REPORTS=ROOT/'reports'; REPORTS.mkdir(exist_ok=True)
FONT_CANDIDATES=[
    ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf','/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'),
    ('/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf','/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf'),
    ('C:/Windows/Fonts/arial.ttf','C:/Windows/Fonts/arialbd.ttf'),
]
font_pair=next(((a,b) for a,b in FONT_CANDIDATES if Path(a).exists() and Path(b).exists()),None)
if font_pair:
    pdfmetrics.registerFont(TTFont('DV',font_pair[0])); pdfmetrics.registerFont(TTFont('DVB',font_pair[1]))
else:
    # Built-in fallback; the reports remain portable, though some glyphs may be limited.
    pdfmetrics.registerFontFamily('Helvetica',normal='Helvetica',bold='Helvetica-Bold',italic='Helvetica-Oblique',boldItalic='Helvetica-BoldOblique')
    DV_FONT='Helvetica'; DVB_FONT='Helvetica-Bold'
if font_pair: DV_FONT='DV'; DVB_FONT='DVB'

styles=getSampleStyleSheet()
styles.add(ParagraphStyle(name='CoverTitle2',fontName=DVB_FONT,fontSize=21,leading=27,textColor=colors.HexColor('#1F2937'),spaceAfter=6))
styles.add(ParagraphStyle(name='SubTitle2',fontName=DV_FONT,fontSize=9,leading=13,textColor=colors.HexColor('#4B5563'),spaceAfter=8))
styles.add(ParagraphStyle(name='H1x',fontName=DVB_FONT,fontSize=15,leading=19,textColor=colors.HexColor('#1F2937'),spaceBefore=2,spaceAfter=7))
styles.add(ParagraphStyle(name='H2x',fontName=DVB_FONT,fontSize=10.5,leading=14,textColor=colors.HexColor('#263445'),spaceBefore=6,spaceAfter=4))
styles.add(ParagraphStyle(name='Bodyx',fontName=DV_FONT,fontSize=8.2,leading=12,textColor=colors.HexColor('#202833'),spaceAfter=5))
styles.add(ParagraphStyle(name='Smallx',fontName=DV_FONT,fontSize=7,leading=9.5,textColor=colors.HexColor('#4B5563'),spaceAfter=3))
styles.add(ParagraphStyle(name='TableHeadx',fontName=DVB_FONT,fontSize=7.2,leading=9,textColor=colors.white))
styles.add(ParagraphStyle(name='TableCellx',fontName=DV_FONT,fontSize=7,leading=9,textColor=colors.HexColor('#202833')))
styles.add(ParagraphStyle(name='DecisionCellx',fontName=DV_FONT,fontSize=5.6,leading=6.5,textColor=colors.HexColor('#202833')))
styles.add(ParagraphStyle(name='Calloutx',fontName=DVB_FONT,fontSize=9,leading=13,textColor=colors.HexColor('#1F2937'),backColor=colors.HexColor('#F3F4F6'),borderColor=colors.HexColor('#D1D5DB'),borderWidth=.5,borderPadding=7,spaceBefore=5,spaceAfter=7))
styles.add(ParagraphStyle(name='CenterSmall',fontName=DV_FONT,fontSize=7,leading=9,textColor=colors.HexColor('#4B5563'),alignment=TA_CENTER))


def p(txt, style='Bodyx'):
    return Paragraph(str(txt), styles[style])

def money(x, decimals=0):
    if x is None or (isinstance(x,float) and math.isnan(x)): return 'N/A'
    return ('₹{:,.%df}' % decimals).format(float(x))

def pct(x, decimals=1):
    return f'{100*float(x):.{decimals}f}%'

def page_decor(canvas, doc):
    canvas.saveState(); w,h=A4
    canvas.setStrokeColor(colors.HexColor('#D1D5DB')); canvas.setLineWidth(.4)
    canvas.line(18*mm, 14*mm, w-18*mm, 14*mm)
    canvas.setFont(DV_FONT,7); canvas.setFillColor(colors.HexColor('#6B7280'))
    canvas.drawString(18*mm, 9*mm, 'Indian E-Commerce Transaction Analysis | PG-DBDA Capstone')
    canvas.drawRightString(w-18*mm, 9*mm, f'Page {doc.page}')
    canvas.restoreState()

def build_doc(path, story, pagesize=A4):
    doc=SimpleDocTemplate(str(path), pagesize=pagesize, rightMargin=18*mm,leftMargin=18*mm,topMargin=15*mm,bottomMargin=20*mm,
                          title=path.stem.replace('-',' ').title(),author='PG-DBDA EDA Capstone')
    doc.build(story,onFirstPage=page_decor,onLaterPages=page_decor)

def make_table(rows, widths=None, header=True, font=7, cell_style='TableCellx', compact=False):
    converted=[]
    for ri,row in enumerate(rows):
        converted.append([Paragraph(str(x), styles['TableHeadx' if header and ri==0 else cell_style]) for x in row])
    t=Table(converted,colWidths=widths,repeatRows=1 if header else 0,hAlign='LEFT')
    side_pad=3 if compact else 5
    cell_pad=2 if compact else 4
    cmds=[('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),side_pad),('RIGHTPADDING',(0,0),(-1,-1),side_pad),('TOPPADDING',(0,0),(-1,-1),cell_pad),('BOTTOMPADDING',(0,0),(-1,-1),cell_pad),('GRID',(0,0),(-1,-1),.35,colors.HexColor('#D1D5DB'))]
    if header: cmds += [('BACKGROUND',(0,0),(-1,0),colors.HexColor('#334155')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F8FAFC')])]
    t.setStyle(TableStyle(cmds)); return t

def image(path, width=170*mm, height=71*mm):
    im=Image(str(path),width=width,height=height,kind='proportional')
    im.hAlign='CENTER'; return im

with open(ROOT/'metrics.json',encoding='utf-8') as f: m=json.load(f)
with open(ROOT/'data/processed/cleaning_profile.json',encoding='utf-8') as f: prof=json.load(f)
recs=json.load(open(ROOT/'recommendations.json',encoding='utf-8'))
rawn=prof['row_count_raw']; dupe=prof['duplicate_transaction_ids_removed']; clean_n=prof['rows_written_cleaned']
rawnull=prof['raw_null_counts']; rawanom=prof['raw_anomalies']; actions=prof['cleaning_actions']
ret_cat=pd.read_csv(ROOT/'data/analysis/return_by_category.csv').sort_values('return_rate',ascending=False)
ret_state=pd.read_csv(ROOT/'data/analysis/return_by_state.csv').sort_values('return_rate',ascending=False)
ret_reason=pd.read_csv(ROOT/'data/analysis/return_reasons_by_category.csv').sort_values('returns',ascending=False)
del_state=pd.read_csv(ROOT/'data/analysis/delivery_by_state.csv').sort_values('avg_delivery_days',ascending=False)
del_cat=pd.read_csv(ROOT/'data/analysis/delivery_by_category.csv').sort_values('avg_delivery_days',ascending=False)
region=pd.read_csv(ROOT/'data/analysis/regional_performance.csv').sort_values('revenue',ascending=False)
cat=pd.read_csv(ROOT/'data/analysis/category_performance.csv').sort_values('revenue',ascending=False)
clv=pd.read_csv(ROOT/'data/analysis/customer_clv_by_segment.csv')
yearly=pd.read_csv(ROOT/'data/analysis/yearly_performance.csv')
yearly_return=pd.read_csv(ROOT/'data/analysis/yearly_return_rate.csv')
pay=pd.read_csv(ROOT/'data/analysis/payment_distribution.csv')
dq=pd.read_csv(ROOT/'data/processed/data_quality_before_after.csv')
decision_log=pd.read_csv(ROOT/'data/processed/cleaning_decision_log.csv')
outlier_dq=pd.read_csv(ROOT/'data/processed/data_quality_outliers_before_after.csv')
category_quality=pd.read_csv(ROOT/'data/processed/raw_category_quality.csv')
validation=json.load(open(ROOT/'data/processed/validation_report.json',encoding='utf-8'))
price_over_50k_total=int(category_quality['product_price_over_50k_rows'].sum()) if 'product_price_over_50k_rows' in category_quality else 0
price_over_500k_total=int(category_quality['product_price_over_500k_rows'].sum())
coverage=pd.read_csv(ROOT/'data/analysis/business_question_coverage.csv')
loyalty_user=pd.read_csv(ROOT/'data/analysis/loyalty_user_repeat_metrics.csv')
shipping_quality=pd.read_csv(ROOT/'data/analysis/shipping_cost_quality_by_category.csv')
negative_shipping_comparison=pd.read_csv(ROOT/'data/analysis/negative_shipping_return_comparison.csv')
negative_shipping_overlap_text = '; '.join(
    f"return_flag={int(r.return_flag)}: {int(r.negative_shipping_rows):,} rows, "
    f"mean source shipping {money(r.mean_negative_shipping_amount,2)}, "
    f"mean source refund {money(r.mean_recorded_refund_amount,2)}"
    for r in negative_shipping_comparison.itertuples(index=False)
) or 'No negative source shipping rows in the cleaned transaction set.'

# 1) DATA CLEANING / DATA QUALITY REPORT: three-page audit.
st = [
    p("Data Cleaning and Data Quality Report", "CoverTitle2"),
    p("Indian E-Commerce Transaction Analysis | Phase 1–5 audit | Source: ecommerce-transactions-raw.csv", "SubTitle2"),
    p("1. Source profile and missingness", "H1x"),
    p(
        f"The source contains <b>{rawn:,} rows</b> and 30 original fields. "
        f"The pipeline removed <b>{dupe:,} duplicate transaction IDs</b> and "
        f"{int(prof.get('rows_dropped_negative_price', 0)):,} rows with negative recalculated prices or negative product_price, "
        f"then wrote <b>{clean_n:,} cleaned transactions</b>. "
        "Missing delivery timestamps are retained and flagged; they are not automatically classified as undelivered.",
        "Bodyx"
    ),
]
miss_rows = [["Source field", "Missing source rows", "Missing %"]]
for col, count in sorted(rawnull.items(), key=lambda kv: kv[1], reverse=True):
    if count:
        miss_rows.append([col, f"{count:,}", pct(count / rawn, 2)])
st += [
    make_table(miss_rows, widths=[65*mm, 42*mm, 32*mm]),
    Spacer(1, 5),
    p("Interpretation", "H2x"),
    p(
        "The before/after comparison is exported to data_quality_before_after.csv. "
        "Missing payment_mode is retained as Unknown rather than mode-imputed. "
        "Rating values are imputed with category + relevant state medians where at least "
        "30 valid records exist, then category median, then global median. "
        "Missing delivery_date is not evidence that an order was never delivered.",
        "Bodyx"
    ),
    PageBreak(),
]

st += [
    p("2. Cleaning decision register", "H1x"),
    p(
        "Every phase decision is recorded in cleaning_decision_log.csv with the original row count, "
        "affected-row count, applied action, rationale, and final cleaned row count.",
        "Bodyx"
    ),
]
decision_rows = [["Phase / field", "Affected rows", "Applied action and rationale"]]
for _, r in decision_log.iterrows():
    issue_text = str(r["issue"])
    action_text = str(r["action"])
    rationale_text = str(r["rationale"])
    field = f"<b>{r['stage']} — {r['field']}</b><br/>{issue_text}"
    action = f"{action_text}<br/><i>Why:</i> {rationale_text}"
    decision_rows.append([field, f"{int(r['affected_rows']):,}", action])
st += [
    make_table(decision_rows, widths=[40*mm, 18*mm, 114*mm],
               cell_style='DecisionCellx', compact=True),
    PageBreak(),
]

st += [
    p("3. Outlier audit and validation", "H1x"),
    p(
        "Source anomalies are retained as flags where useful, repaired where required for valid analysis, "
        "or removed only where the transaction price is negative. The complete source-versus-cleaned "
        "comparison is exported to data_quality_outliers_before_after.csv.",
        "Bodyx"
    ),
]
outlier_rows = [["Quality issue", "Raw rows", "Clean flags", "Affected by action", "Post-clean violations"]]
for _, r in outlier_dq.iterrows():
    post = r["post_cleaning_violation_count"]
    outlier_rows.append([
        r["quality_issue"],
        f"{int(r['raw_source_count']):,}",
        f"{int(r['cleaned_source_flag_count']):,}",
        f"{int(r['rows_removed_or_repaired_or_flagged']):,}",
        "0" if pd.isna(post) else f"{int(post):,}",
    ])
st += [
    make_table(outlier_rows, widths=[48*mm, 23*mm, 23*mm, 29*mm, 30*mm]),
    Spacer(1, 5),
    p("Category-level GST and price review", "H2x"),
]
category_rows = [["Category", "Source rows", "Zero GST", "Inferred GST", ">₹50K price rows", ">₹500K price rows", "Review disposition"]]
for _, r in category_quality.iterrows():
    category_rows.append([
        r["product_category"],
        f"{int(r['raw_rows']):,}",
        f"{int(r['zero_gst_rows']):,}",
        pct(r["inferred_gst_rate"], 0),
        f"{int(r.get('product_price_over_50k_rows', 0)):,}",
        f"{int(r['product_price_over_500k_rows']):,}",
        r["high_price_review"],
    ])
st += [
    make_table(category_rows, widths=[22*mm, 18*mm, 16*mm, 17*mm, 20*mm, 21*mm, 34*mm]),
    Spacer(1, 5),
    p(
        f"Automated validation: {'PASS' if validation['all_checks_passed'] else 'REVIEW REQUIRED'}. "
        f"{sum(validation['checks_passed'].values())} checks passed out of {len(validation['checks_passed'])}. "
        f"There are {price_over_500k_total:,} source products above ₹500,000; all remain flagged for SKU-level review, "
        "with Furniture treated as category-plausible rather than automatically deleted.",
        "Bodyx"
    ),
    p(
        "GST rates are inferred from source-data ratios and are not independently validated against statutory tax rules. "
        "Negative shipping amounts are flagged and repaired because the dataset has no linked refund/adjustment identifier. "
        "Prices above ₹50,000 and ₹500,000 are separately flagged for review. Sessions above 300 and 600 minutes are retained with distinct review flags; neither duration proves bot activity. "
        "The source contains no promised delivery date/SLA, so contractual on-time delivery cannot be measured.",
        "Smallx"
    ),
]
build_doc(REPORTS/'data-cleaning-report.pdf', st)

# 2) EDA REPORT: 6 main analytical pages.
st=[]
st += [p('Exploratory Data Analysis Report','CoverTitle2'),p(f'Indian E-Commerce Transaction Analysis | {clean_n:,} cleaned transactions | {m["date_min"]} to {m["date_max"]}','SubTitle2'),
        p('Executive findings','H1x'),
        p(f'The cleaned dataset contains <b>{clean_n:,} transactions</b> from {m["date_min"]} to {m["date_max"]}, generated by {m["unique_customers"]:,} distinct customer IDs. Revenue including GST totals <b>{money(m["revenue_incl_gst_total"])}</b>, and average order value is <b>{money(m["average_order_value_incl_gst"])}</b>. The observed return rate is <b>{pct(m["return_rate"],2)}</b>. The following sections report the measured differences and the exact coverage boundaries rather than assuming the illustrative rankings or percentages in the brief.','Bodyx')]
kpi=[['Transactions','Revenue incl. GST','AOV incl. GST','Return rate'],[f'{clean_n:,}',money(m['revenue_incl_gst_total']),money(m['average_order_value_incl_gst']),pct(m['return_rate'],2)]]
st += [make_table(kpi,widths=[38*mm,48*mm,42*mm,35*mm]),Spacer(1,7),p('Methodology and interpretation','H2x'),
       p(f'The raw input has {rawn:,} rows; {dupe:,} duplicate transaction IDs are removed. Revenue is defined as product final price × quantity + GST; shipping cost is analyzed separately. Return analyses use return_flag. Missing payment and loyalty values are shown as Unknown. Group differences are tested using chi-square, point-biserial correlation, Pearson correlation, and Mann-Whitney U tests. A p-value should be interpreted alongside effect size.','Bodyx'),
       p(f'Data caveats: no cost_of_goods field; no promised delivery date/SLA; order_status/return_flag conflicts={int(rawanom.get("return_status_flag_conflicts",0)):,}; raw payment_mode missing={pct(rawnull.get("payment_mode",0)/rawn,2)}; raw loyalty_member missing={pct(rawnull.get("loyalty_member",0)/rawn,2)}.','Calloutx'),PageBreak()]

# returns page
cat_ret_p = m['category_return_p_value']
annual_return_text = '; '.join(
    f"{int(row.year)}: {pct(row.return_rate,2)}"
    for row in yearly_return.sort_values('year').itertuples(index=False)
)
st += [p('1. Return analysis','H1x'),p(f'The overall return rate is {pct(m["return_rate"],2)} ({m["return_count"]:,} returned transactions). {ret_cat.iloc[0].product_category} has the highest category rate ({pct(ret_cat.iloc[0].return_rate,2)}), but category rates range only from {pct(ret_cat.return_rate.min(),2)} to {pct(ret_cat.return_rate.max(),2)}. The category-return chi-square test is not significant (p={cat_ret_p:.3f}), indicating no detectable category association in this dataset. Annual return rates are {annual_return_text}; the observed series is stable rather than following the illustrative 12%-to-18% increase in the challenge narrative.','Bodyx'),
       image(ROOT/'visualizations/return_analysis/01_return_rate_by_category.png',width=160*mm,height=60*mm),
       p('Return reasons','H2x'),image(ROOT/'visualizations/return_analysis/02_return_reasons.png',width=160*mm,height=56*mm),
       p(f'Among {m["return_day_stats"]["n_with_return_date"]:,} returned transactions with a valid return date, P80 is {m["return_day_stats"]["p80_days"]:.1f} days and {pct(m["return_day_stats"]["share_within_30d"],1)} occur within 30 days ({pct(m["return_day_stats"]["share_after_30d"],1)} after 30 days). This is timing evidence, not proof that a 30-day policy is economically optimal. State return differences: chi-square p={m["state_return_p_value"]:.3f}, Cramer\'s V={m["state_return_cramers_v"]:.4f}; urban/rural classification is absent. Seller-rating point-biserial r={m["seller_rating_return_point_biserial_r"]:.4f}, p={m["seller_rating_return_p_value"]:.3f}; rating imputation may attenuate this association.','Bodyx'),PageBreak()]

# delivery and payment
st += [p('2. Delivery and payment performance','H1x'),
       p(f'There are {m["delivery_days_available"]:,} transactions with valid delivery duration. Average delivery duration is approximately {float(pd.read_csv(ROOT/"data/analysis/delivery_by_state.csv").avg_delivery_days.mean()):.2f} days across states. Monsoon-month average is {m["monsoon_avg_delivery_days"]:.2f} days versus {m["non_monsoon_avg_delivery_days"]:.2f} outside the monsoon; the Mann-Whitney comparison is not significant (p={m["monsoon_vs_non_monsoon_mannwhitney_p"]:.3f}).','Bodyx'),
       image(ROOT/'visualizations/delivery_analysis/04_delivery_days_by_state.png',width=160*mm,height=58*mm),
       p(f'The dataset has no promised delivery date or SLA; the &lt;=7-day proxy is {pct(m["delivery_7d_proxy_rate"],1)} but must not be reported as contractual on-time delivery. Delivery duration and customer rating are not significantly correlated (r={m["delivery_days_customer_rating_r"]:.4f}, p={m["delivery_days_customer_rating_p_value"]:.3f}).','Smallx'),
       p('Payment distribution','H2x'),image(ROOT/'visualizations/payment_analysis/05_payment_mode_mix.png',width=160*mm,height=56*mm),
       p(f'Payment modes are close to evenly distributed, and {pct(m["payment_mode_unknown_rate"],2)} of all transactions have an Unknown payment mode. COD contributes {m["annual_cod_transactions"]:,.0f} transactions per year on average. Shifting 20% at ₹50-₹100 avoided cost per order implies annual savings of {money(m["estimated_annual_cod_cost_savings_low_inr"])}-{money(m["estimated_annual_cod_cost_savings_high_inr"])}. Payment mode and return flag are not associated at conventional significance (chi-square p={m["payment_return_p_value"]:.3f}).','Bodyx'),PageBreak()]

# regional and category
st += [p('3. Regional and category performance','H1x'),
       p(f'Regional revenue and AOV follow the assignment formula final_price × quantity × 1.18. Maharashtra is the largest market by this measure ({money(region.iloc[0].revenue)}), followed by Delhi ({money(region.iloc[1].revenue)}). Together, these states contribute {pct(region.head(2).revenue.sum()/region.revenue.sum(),1)} of flat-18% revenue, below the concentration described illustratively in the brief. The bottom five states generate {money(region.tail(5).revenue.sum())}; an illustrative 5% uplift would represent {money(m["illustrative_5pct_uplift_bottom_5_state_revenue_inr"])} in additional revenue, not profit. Category-specific inferred-GST values are retained separately for comparison.','Bodyx'),
       image(ROOT/'visualizations/regional_analysis/06_revenue_by_state.png',width=160*mm,height=59*mm),
       p('Category performance','H2x'),image(ROOT/'visualizations/category_analysis/07_revenue_by_category.png',width=160*mm,height=55*mm),
       p(f'Category shipping-cost averages in the cleaned data range from ₹{cat.avg_shipping_cost.min():,.2f} to ₹{cat.avg_shipping_cost.max():,.2f}. Original nonnegative source values are audited separately from cleaned/imputed values: the table below reports source negatives, zeros, >₹500 records, and valid-source averages. Cost of goods sold is absent, so true gross profit or profit margin cannot be calculated.','Bodyx'),
       make_table([['Category','Source &lt;0','Source ₹0','Source &gt;₹500','Valid source avg','Cleaned avg'],
                    *[[str(r.product_category),f'{int(r.source_negative_rows):,}',f'{int(r.source_zero_rows):,}',
                       f'{int(r.source_over_500_rows):,}',money(r.source_valid_nonnegative_mean,2),money(r.cleaned_shipping_mean,2)]
                      for r in shipping_quality.itertuples(index=False)]],
                  widths=[30*mm,21*mm,21*mm,23*mm,34*mm,32*mm]),
       PageBreak()]

# customer and seasonality
st += [p('4. Customer value and time series','H1x'),
       p(f'The dataset contains {m["unique_customers"]:,} distinct customers. Historical 3-year revenue per customer (CLV proxy) averages approximately {money(clv.avg_clv.mean())} across segments. The most frequently recorded customer segment per user is used for segment-level CLV. Loyalty repeat-rate comparison by resolved user-level status is shown below; Mixed indicates that a user was labelled both Yes and No in different transaction rows.','Bodyx'),
       make_table([['User loyalty status','Customers','Repeat customer rate','Average orders'],
                    *[[str(r.loyalty_status),f'{int(r.customers):,}',pct(r.repeat_customer_rate,1),f'{r.avg_orders:.2f}']
                      for r in loyalty_user.itertuples(index=False)]],widths=[39*mm,35*mm,43*mm,35*mm]),
       Spacer(1,5),
       image(ROOT/'visualizations/customer_analysis/08_clv_by_segment.png',width=160*mm,height=56*mm),
       p('Revenue trend','H2x'),image(ROOT/'visualizations/time_series/09_monthly_revenue.png',width=160*mm,height=55*mm),
       p(f'Annual revenue is stable: 2023 changed {pct(yearly.loc[yearly.year.eq(2023),"yoy_growth"].iloc[0],2)} year over year, and 2024 changed {pct(yearly.loc[yearly.year.eq(2024),"yoy_growth"].iloc[0],2)}. Weekend average order value is slightly higher than weekday AOV, but the difference is small. No causal explanation (promotion, festival, or inventory effect) can be identified from these columns alone.','Bodyx'),PageBreak()]

# actions and anomalies
st += [p('5. Anomalies, recommendations, and limitations','H1x'),
       p(f'After cleaning, negative final prices, negative GST, and negative shipping values are absent. Zero GST is checked against a positive taxable base; zero GST on a zero-priced discounted order is mathematically valid. The raw source audit identified {price_over_50k_total:,} transaction rows above ₹50,000 and {price_over_500k_total:,} above ₹500,000. The EDA separately counts {m["anomalies_after_cleaning"]["unique_product_ids_over_50000"]:,} distinct product IDs above ₹50,000; see product_price_outliers_by_sku.csv for the SKU-level review. Threshold flags preserve them for investigation rather than automatic deletion. Sessions above 300 minutes and 600 minutes are separately retained with review flags; duration alone does not establish bot traffic. There are {m["anomalies_after_cleaning"]["negative_shipping_unique_transactions"]:,} transactions with negative source shipping; {m["anomalies_after_cleaning"]["negative_shipping_rows_also_returned"]:,} are also marked as returns. That overlap is descriptive, not proof that the shipping amounts are refunds; see negative_shipping_source_records.csv. By return flag: {negative_shipping_overlap_text}.','Bodyx')]
rec_rows=[['Priority / recommendation','Evidence and action','Illustrative financial impact']]
for r in recs:
    rec_rows.append([f"{r['priority']}. {r['recommendation']}",
                     f"{r['evidence']} {r['action']}",
                     r['impact_label']])
st += [make_table(rec_rows,widths=[38*mm,91*mm,31*mm],
                  cell_style='DecisionCellx',compact=True),Spacer(1,5),
       p('All figures are scenarios, not forecasts. The reason-level estimate uses the category-average cleaned refund amount because refund totals are not available by reason; invalid or missing returned-order amounts use the documented full-refund fallback assumption. The platform-wide one-percentage-point return scenario overlaps the category scenarios; do not add them. COD savings assume ₹50-₹100 avoided per shifted order. The regional estimate assumes a 5% revenue uplift under the assignment flat-18% formula. None represents realized savings or profit.','Smallx'),
       p('Conclusion','H2x'),p('The strongest conclusion is that the actual dataset is more balanced than the challenge narrative suggests. Return rates, seller ratings, delivery durations, payment modes, and revenue shares exhibit little differentiation. The immediate priority is to validate source-system semantics (especially order status versus return flag), establish measurable delivery SLAs, improve completeness of payment/loyalty capture, and obtain cost data before claiming margin improvements.','Bodyx')]
coverage_by_section = coverage.assign(section=coverage.question_id.str[0]).groupby('section').agg(
    questions=('question_id','count'),
    answered=('status',lambda s:s.str.startswith('Answered').sum()),
    partially_measurable=('status',lambda s:s.str.contains('Partially|Scenario|Exploratory',regex=True).sum()),
    not_measurable=('status',lambda s:s.eq('Not measurable').sum())
).reset_index()
coverage_rows = [['Section','Questions','Answered','Partial / scenario','Not measurable']]
for _, r in coverage_by_section.iterrows():
    coverage_rows.append([r['section'],int(r['questions']),int(r['answered']),
                          int(r['partially_measurable']),int(r['not_measurable'])])
st += [PageBreak(),p('6. Business-question coverage and measurement gaps','H1x'),
       p('Every question in the project brief is represented in the analysis pipeline. Some are answered directly, some are partially measurable, and some are explicitly reported as unavailable because the source does not contain the necessary fields. The full register is exported as data/analysis/business_question_coverage.csv.','Bodyx'),
       make_table(coverage_rows,widths=[30*mm,30*mm,35*mm,40*mm,35*mm]),
       Spacer(1,7),
       p('Key unavailable measures','H2x'),
       p('Contractual on-time delivery requires a promised delivery date or SLA. Market penetration requires a population or addressable-market denominator. Gross profit requires cost of goods sold. Actual distance requires route or kilometre data. Festival attribution requires a festival/promotion calendar. Delay-root-cause and negative-shipping refund classification require carrier/adjustment linkage. The pipeline reports proxies where defensible and does not substitute those proxies for unavailable measures.','Smallx'),
       p('Revenue conventions','H2x'),
       p('Regional revenue and AOV use the assignment formula final_price × quantity × 1.18 as the primary measure. Other overall and category analyses retain final_price × quantity plus dataset-inferred category GST; regional outputs preserve that measure as a separate comparison. These formulas are not silently mixed.','Smallx')]
build_doc(REPORTS/'eda-report.pdf',st)

# 3) ONE-PAGE EXECUTIVE SUMMARY.
st=[]
st += [p('Executive Summary','CoverTitle2'),p(f'Indian E-Commerce Transaction Analysis | {m["date_min"]} to {m["date_max"]} | PG-DBDA Capstone','SubTitle2'),
        p(f'<b>{clean_n:,}</b> cleaned transactions | <b>{m["unique_customers"]:,}</b> customers | <b>{money(m["revenue_incl_gst_total"])}</b> revenue incl. GST | <b>{pct(m["return_rate"],2)}</b> return rate','Calloutx'),
        p('What the data says','H1x'),
        p(f'The actual source profile is compared with the brief in dataset_description_claim_audit.csv. Using the flat-18% regional revenue formula specified in the assignment, the top two states contribute {pct(region.head(2).revenue.sum()/region.revenue.sum(),1)}. Current row counts and source anomalies are read from the regenerated cleaning profile, not hardcoded challenge assumptions. Order_status/return_flag disagreements total {int(rawanom.get("return_status_flag_conflicts",0)):,} raw rows.','Bodyx')]
rows=[['Priority action','Business case','Scenario impact']]
for r in recs[:3]:
    if r['priority']==1: impact=money(r['illustrative_inr_impact'])+' avoided cleaned refund value (scenario)'
    elif r['priority']==2: impact=f"₹{r['illustrative_inr_impact_low']/100000:.2f}-{r['illustrative_inr_impact_high']/100000:.2f} lakh/year"
    else: impact=money(r['illustrative_inr_impact'])+' revenue opportunity (scenario)'
    rows.append([r['recommendation'],r['evidence']+' '+r['action'],impact])
st += [p('Three recommended actions','H1x'),make_table(rows,widths=[44*mm,79*mm,45*mm]),Spacer(1,7),
       p('Critical measurement gaps','H2x'),
       p('No promised delivery date/SLA: true on-time delivery cannot be measured. No cost_of_goods: true gross profit/margin cannot be calculated. GST rates used in cleaning are inferred from the dataset, not validated against external tax law. Financial impacts above are scenario estimates, not realized results or forecasts.','Bodyx'),
       p('Decision requested','H2x'),
       p('Approve an instrumented return-prevention pilot, a measured COD-to-UPI conversion pilot, and lane-level delivery SLA instrumentation. In parallel, fix the status/return data contract and capture cost-of-goods and payment/loyalty data consistently before using the analysis for profitability or SLA commitments.','Bodyx')]
build_doc(REPORTS/'executive-summary.pdf',st)
print('Generated:',*[str(x) for x in sorted(REPORTS.glob('*.pdf'))],sep='\n')
