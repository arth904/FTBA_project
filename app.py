import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="AUM Forecast Dashboard", layout="wide")
HERE = Path(__file__).parent

# ---------- 1. Load data ----------
st.sidebar.header("Data")
up = st.sidebar.file_uploader("Upload a new Webhook_Payload.json", type="json")
if up:
    P = json.load(up)
else:
    P = json.loads((HERE / "Webhook_Payload.json").read_text())

hist = pd.read_csv(HERE / "AUM_History.csv", parse_dates=["Month"])
hist["AUM_lakh_cr"] = hist["AUM Cr"] / 1e5
fc = pd.DataFrame(P["forecasts"])
fc["month"] = pd.to_datetime(fc["forecast_month"] + "-01")
ind, acc = P["indicators"], P["model_accuracy"]

st.sidebar.header("Alert rule (same as Make.com filters)")
ratio_limit = st.sidebar.slider("Slowdown if growth ratio is below", 0.3, 1.0, 0.75, 0.05)

# ---------- 2. Business rule ----------
change = ind["forecast_total_change_pct"]
ratio = ind["slowdown_ratio"]
if change < 0:
    level, box = "DECLINE", st.error
elif ratio is not None and ratio < ratio_limit:
    level, box = "SLOWDOWN", st.warning
else:
    level, box = "NORMAL", st.success

# ---------- 3. Page ----------
st.title("Mutual Fund AUM Forecast Dashboard")
st.caption(f"Run {P['run_id']} | type: {P['run_type']} | source: AMFI monthly reports")

box(f"**Alert level: {level}.** The forecast changes by {change:+.2f}% over 6 months. "
    f"Forecast growth is {ind['forecast_avg_monthly_growth_pct']:.2f}% a month, "
    f"against {ind['hist_avg_monthly_growth_12m_pct']:.2f}% in the last 12 months (ratio {ratio}).")

c = st.columns(4)
c[0].metric("Latest AUM (lakh crore)", ind["last_actual_aum_lakh_crore"])
c[1].metric(f"Forecast {ind['forecast_end_month']}", ind["forecast_end_aum_lakh_crore"],
            f"{change:+.2f}%")
c[2].metric("Selected model", P["selected_model"])
c[3].metric("Average error (MAPE)", f"{acc['rolling_mape_pct']:.2f}%")

# ---------- 4. Forecast chart ----------
st.subheader("History and 6-month forecast")
h = hist.tail(48)
fig = go.Figure()
fig.add_scatter(x=h["Month"], y=h["AUM_lakh_cr"], name="Actual AUM")
fig.add_scatter(x=fc["month"], y=fc["upper_95_lakh_crore"], line=dict(width=0), showlegend=False)
fig.add_scatter(x=fc["month"], y=fc["lower_95_lakh_crore"], fill="tonexty", line=dict(width=0),
                name="95% range", fillcolor="rgba(150,150,150,0.25)")
fig.add_scatter(x=fc["month"], y=fc["forecast_aum_lakh_crore"], name="Forecast",
                mode="lines+markers", line=dict(dash="dash"))
fig.update_layout(yaxis_title="AUM (lakh crore)", template="plotly_white", height=420)
st.plotly_chart(fig, width="stretch")
st.caption("The grey band shows how wrong the forecast could be. It is wide, so treat the alert as an early warning.")

left, right = st.columns(2)
with left:
    st.subheader("Model comparison")
    mc = pd.DataFrame(P["model_comparison"]).rename(columns={
        "Rolling_MAPE_Pct": "Rolling error %", "Holdout_MAPE_Pct": "12-month hold-out error %"})
    st.dataframe(mc[["Model", "Rolling error %", "12-month hold-out error %", "Failed_fits"]].round(2),
                 hide_index=True)
    st.caption(f"Ranked on {acc['evaluation']}. Beats Naive: {acc['beats_naive']} "
               f"({acc['skill_vs_naive_pct']:.0f}% better).")
with right:
    st.subheader("Where the money is moving (net flow, crore)")
    a = P["asset_class_context"]
    flows = pd.DataFrame({"Last month": a["net_flow_latest_month_cr"],
                          "Last 3 months": a["net_flow_last_3m_cr"]})
    st.bar_chart(flows)

st.subheader("Forecast table")
st.dataframe(fc[["forecast_month", "forecast_aum_lakh_crore", "lower_95_lakh_crore",
                 "upper_95_lakh_crore", "forecast_mom_pct"]].round(2), hide_index=True)

# ---------- 5. Make.com approval log (Google Sheet) ----------
st.subheader("Alert and approval log (from Make.com)")
try:
    default_url = st.secrets["SHEET_CSV_URL"]
except Exception:
    default_url = ""
url = st.text_input("Published Google Sheet CSV link", value=default_url)
if url:
    try:
        st.dataframe(pd.read_csv(url), hide_index=True)
    except Exception as e:
        st.error(f"Could not read the sheet: {e}")
else:
    st.info("Paste the CSV link of your AUM Alert Log sheet to see alerts and approvals here.")

with st.expander("Disclaimer"):
    st.write(P["disclaimer"])
