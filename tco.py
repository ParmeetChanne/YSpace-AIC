# streamlit_tco_app.py
import streamlit as st
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from io import BytesIO

st.set_page_config(page_title="Go Boundless — VF-8 TCO Calculator", layout="wide")

st.title("Go Boundless: VF-8 Total Cost of Ownership (TCO) Calculator")
st.markdown(
    "Interactive TCO comparison between the VinFast VF-8 (EV) and a comparable ICE vehicle. "
    "Adjust assumptions in the sidebar. Charts use annualized and cumulative views and a simple NPV for comparison."
)

# -------------------------
# Sidebar inputs
# -------------------------
st.sidebar.header("Ownership & Drive Profile")
years = st.sidebar.slider("Ownership period (years)", 1, 10, 5)
annual_km = st.sidebar.number_input("Annual driving (km)", value=20000, min_value=0)
discount_rate = st.sidebar.number_input("Discount rate (annual %)", value=3.0, min_value=0.0, max_value=20.0)/100.0

st.sidebar.header("VinFast VF-8 (EV) assumptions")
ev_price = st.sidebar.number_input("VF-8 Purchase Price (CAD)", value=55000, min_value=0)
ev_incentive = st.sidebar.number_input("Upfront Incentives / Rebates (CAD)", value=0, min_value=0)
ev_eff_kwh_per_100 = st.sidebar.number_input("EV efficiency (kWh / 100 km)", value=18.0, min_value=0.0)
ev_annual_maintenance = st.sidebar.number_input("EV annual maintenance & tires (CAD)", value=600.0, min_value=0.0)
ev_resale_pct = st.sidebar.number_input("Estimated EV resale after ownership (%)", value=40.0, min_value=0.0)/100.0

st.sidebar.header("Electricity & Charging")
elec_cost_home = st.sidebar.number_input("Home electricity cost (CAD/kWh)", value=0.17, min_value=0.0)
public_charging_premium = st.sidebar.number_input("Public fast-charge premium (CAD/kWh)", value=0.10, min_value=0.0)
pct_public_charging = st.sidebar.slider("Percent of charging done on public fast chargers (%)", 0, 100, 10)/100.0

st.sidebar.header("Comparable ICE assumptions")
ice_price = st.sidebar.number_input("ICE purchase price (CAD)", value=45000, min_value=0)
ice_l_per_100 = st.sidebar.number_input("ICE fuel consumption (L / 100 km)", value=8.5, min_value=0.0)
fuel_price = st.sidebar.number_input("Fuel price (CAD / L)", value=1.60, min_value=0.0)
ice_annual_maintenance = st.sidebar.number_input("ICE annual maintenance & tires (CAD)", value=1200.0, min_value=0.0)
ice_resale_pct = st.sidebar.number_input("Estimated ICE resale after ownership (%)", value=35.0, min_value=0.0)/100.0

st.sidebar.header("Financing (optional)")
ev_financed_pct = st.sidebar.number_input("EV financed (%)", value=0.0, min_value=0.0, max_value=100.0)/100.0
ev_fin_rate = st.sidebar.number_input("EV loan rate (annual %)", value=5.0, min_value=0.0)/100.0
ev_loan_term = st.sidebar.number_input("EV loan term (years)", value=5, min_value=1)
ice_financed_pct = st.sidebar.number_input("ICE financed (%)", value=0.0, min_value=0.0, max_value=100.0)/100.0
ice_fin_rate = st.sidebar.number_input("ICE loan rate (annual %)", value=5.0, min_value=0.0)/100.0
ice_loan_term = st.sidebar.number_input("ICE loan term (years)", value=5, min_value=1)

# -------------------------
# Utility functions
# -------------------------
def annuity_payment(principal, rate, n):
    """Return annual payment for annuity loan (principal, annual rate decimal, n years)."""
    if principal <= 0 or n <= 0:
        return 0.0
    if rate == 0:
        return principal / n
    r = rate
    return principal * (r * (1 + r) ** n) / ((1 + r) ** n - 1)

def build_energy_series_ev(annual_km, eff_kwh_per_100, elec_home, public_premium, pct_public, years, infl=0.02):
    series = []
    base_kwh = annual_km / 100.0 * eff_kwh_per_100
    for y in range(years):
        cost_per_kwh = elec_home*(1-pct_public) + (elec_home + public_premium)*pct_public
        cost = base_kwh * cost_per_kwh * ((1+infl)**y)
        series.append(cost)
    return series

def build_energy_series_ice(annual_km, l_per_100, fuel_price, years, infl=0.03):
    series = []
    base_l = annual_km / 100.0 * l_per_100
    for y in range(years):
        cost = base_l * fuel_price * ((1+infl)**y)
        series.append(cost)
    return series

def compute_tco_series(price, incentive, maintenance, energy_series, resale_pct, financed_pct, fin_rate, fin_years, years, discount_rate):
    # purchase net
    purchase_net = price - incentive
    financed_amount = purchase_net * financed_pct
    annual_loan_payment = annuity_payment(financed_amount, fin_rate, fin_years) if financed_pct>0 else 0.0
    annual_costs = []
    for y in range(years):
        annual_cost = maintenance + energy_series[y] + annual_loan_payment
        annual_costs.append(annual_cost)
    resale_value = price * resale_pct
    # NPV of annual operating costs:
    npv_operating = sum([annual_costs[i] / ((1+discount_rate)**(i+1)) for i in range(len(annual_costs))])
    npv_resale = resale_value / ((1+discount_rate)**years)
    npv_total = purchase_net + npv_operating - npv_resale
    # cumulative raw (not discounted) TCO progression (purchase + accumulated annuals - undiscounted resale at end)
    cumulative = []
    running = purchase_net
    for i in range(years):
        running += annual_costs[i]
        cumulative.append(running - resale_value)  # end resale subtracted as a simple convention (shows net cash outflow)
    return {
        "annual_costs": annual_costs,
        "npv_operating": npv_operating,
        "npv_total": npv_total,
        "cumulative": cumulative
    }

# -------------------------
# Build series & compute
# -------------------------
ev_energy_series = build_energy_series_ev(annual_km, ev_eff_kwh_per_100, elec_cost_home, public_charging_premium, pct_public_charging, years)
ice_energy_series = build_energy_series_ice(annual_km, ice_l_per_100, fuel_price, years)

ev = compute_tco_series(ev_price, ev_incentive, ev_annual_maintenance, ev_energy_series, ev_resale_pct,
                        ev_financed_pct, ev_fin_rate, ev_loan_term, years, discount_rate)

ice = compute_tco_series(ice_price, 0, ice_annual_maintenance, ice_energy_series, ice_resale_pct,
                         ice_financed_pct, ice_fin_rate, ice_loan_term, years, discount_rate)

# -------------------------
# Top-level summary
# -------------------------
col1, col2, col3 = st.columns(3)
col1.metric("EV NPV Total Cost (CAD)", f"{ev['npv_total']:,.0f}")
col2.metric("ICE NPV Total Cost (CAD)", f"{ice['npv_total']:,.0f}")
col3.metric("EV vs ICE NPV Savings (CAD)", f"{(ice['npv_total'] - ev['npv_total']):,.0f}")

st.markdown("---")

# -------------------------
# Charts (matplotlib as requested)
# -------------------------

years_idx = list(range(1, years+1))
ev_annual = ev['annual_costs']
ice_annual = ice['annual_costs']

fig1, ax1 = plt.subplots(figsize=(9,4))
ax1.plot(years_idx, ev_annual, marker='o', label='VF-8 (EV)')
ax1.plot(years_idx, ice_annual, marker='o', label='Comparable ICE')
ax1.set_xlabel("Year")
ax1.set_ylabel("Annual Cost (CAD)")
ax1.set_title("Annual Operating Cost Over Time")
ax1.legend()

st.subheader("Cumulative TCO (Purchase + Operating - Resale) — Undiscounted view")
fig2, ax2 = plt.subplots(figsize=(9,4))
ax2.plot(years_idx, ev['cumulative'], marker='o', label='VF-8 (EV)')
ax2.plot(years_idx, ice['cumulative'], marker='o', label='Comparable ICE')
ax2.set_xlabel("Year")
ax2.set_ylabel("Cumulative Cost (CAD)")
ax2.set_title("Cumulative Total Cost of Ownership Over Time")
ax2.legend()
st.pyplot(fig2)


# -------------------------
# Data table & CSV export
# -------------------------
st.subheader("Year-by-Year Breakdown (CAD)")
df = pd.DataFrame({
    "Year": years_idx,
    "EV Energy Cost": [round(x,0) for x in ev_energy_series],
    "EV Maintenance+Finance": [round(ev_annual[i] - ev_energy_series[i],0) for i in range(years)],
    "EV Annual Total": [round(x,0) for x in ev_annual],
    "EV Cumulative (net)": [round(x,0) for x in ev['cumulative']],
    "ICE Fuel Cost": [round(x,0) for x in ice_energy_series],
    "ICE Maintenance+Finance": [round(ice_annual[i] - ice_energy_series[i],0) for i in range(years)],
    "ICE Annual Total": [round(x,0) for x in ice_annual],
    "ICE Cumulative (net)": [round(x,0) for x in ice['cumulative']],
})
st.dataframe(df.style.format("{:,}"))

def to_csv_bytes(df_in):
    b = BytesIO()
    df_in.to_csv(b, index=False)
    b.seek(0)
    return b

st.download_button(label="Download TCO breakdown CSV", data=to_csv_bytes(df), file_name="tco_breakdown.csv", mime="text/csv")

st.markdown("---")

# -------------------------
# Interpretive summary & export note
# -------------------------
st.subheader("Interpretation & On-site usage")
st.write(
    "This prototype turns abstract claims (e.g., lower fueling costs) into concrete, personalized numbers. "
    "On the on-site booths we can prefill local utility rates and live charging telemetry to show *real-time* daily cost readouts."
)
