"""Wealdmere Group People Analytics: Year-End Review (Streamlit).

Run locally:  python -m streamlit run app.py
Data: DataDNA December 2026 challenge (synthetic, CC BY 4.0), CSV files in ./data
"""
from pathlib import Path
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import hr_metrics as M

st.set_page_config(page_title="Wealdmere People Analytics", page_icon="👥", layout="wide")

NAVY, TEAL, CORAL, SAND, GREY = "#1f3a5f", "#2a9d8f", "#e76f51", "#e9c46a", "#8d99ae"
GROUP_COL = {"Store": TEAL, "DC & Contact Centre": NAVY, "Head Office": GREY}
DATA = Path(__file__).parent / "data"


@st.cache_data(show_spinner="Loading data…")
def get_tables():
    return M.load(DATA)


t = get_tables()


def pct(x, d=1):
    return f"{x * 100:.{d}f}%"


def footer():
    st.caption(f"_{M.FOOTER}_")


def style(fig, h=380):
    fig.update_layout(height=h, margin=dict(l=10, r=10, t=50, b=10), plot_bgcolor="white",
                      legend=dict(orientation="h", y=-0.18, title=None), font=dict(size=13))
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor="#eceff4")
    return fig


# ---------------------------------------------------------------- sidebar
st.sidebar.title("👥 Wealdmere People Analytics")
st.sidebar.caption("Year-end review, Jan 2024 – Sep 2026")
page = st.sidebar.radio("Section", [
    "Summary", "1 · Did the reset work?", "2 · Where we lose people", "3 · Recruitment",
    "4 · Sickness absence", "5 · Gender pay gap", "Method notes"])
st.sidebar.markdown("---")
st.sidebar.markdown("**Author:** Mykhailo Revunov  \n[revunov-data.github.io](https://revunov-data.github.io)")
st.sidebar.caption(M.FOOTER)

# shared numbers
did_tbl, did = M.reset_did(t)
store = did_tbl.set_index("group").loc["Store"]
ctrl = did_tbl.set_index("group").loc["DC & Contact Centre"]
by_store = M.turnover_by_store(t)
tenure_tbl, first_year = M.tenure_at_exit(t)
fy_src = M.first_year_by_source(t)
age = M.turnover_by_age(t)
ttf = M.time_to_fill(t)
acc = M.offer_acceptance(t)
abs_company = M.absence_company(t)
gap = M.pay_gap(t)
gap_grade = M.pay_gap_by_grade(t)
waves = M.enps_waves(t)
st_w = waves[waves["survey_group"].eq("Store")].set_index("survey_wave")["enps"]

# ================================================================ SUMMARY
if page == "Summary":
    st.title("Year-end people review: what worked and what to fix in 2027")
    st.markdown("For the **People Director**. Every number states how it was measured (see *Method notes*).")
    c = st.columns(5)
    c[0].metric("Store vol. turnover, post-reset", pct(store["Post-Reset"]), f"{store['change_pp']:+.1f} pp vs pre-reset", delta_color="inverse")
    c[1].metric("Reset effect (diff-in-diff)", f"{did:+.1f} pp")
    c[1].caption("vs DC & Contact Centre")
    c[2].metric("Voluntary leavers in year 1", pct(first_year, 0))
    c[3].metric("Sickness absence rate", pct(abs_company, 2))
    c[4].metric("Median gender pay gap", pct(gap["gap"]))
    c[4].caption("Apr 2026, base hourly pay")

    best, worst = fy_src.iloc[0], fy_src.iloc[-1]
    top_age = age.sort_values("turnover").iloc[-1]
    ref_acc = acc.set_index("recruitment_source").loc["Employee Referral", "acceptance"]
    night = M.absence_rate(t, ["shift"]).set_index("shift").loc["Night", "rate"]
    st.subheader("Key findings")
    st.markdown(f"""
1. **The Store Rota and Pay Reset worked.** Annualised voluntary turnover in stores fell from **{pct(store['Pre-Reset'])}** to **{pct(store['Post-Reset'])}**
   ({store['change_pp']:+.1f} pp), while distribution centres and the contact centre, which did not get the reset, moved only {ctrl['change_pp']:+.1f} pp.
   The difference-in-differences is **{did:+.1f} pp**. {int((by_store['change_pp'] < 0).sum())} of {len(by_store)} stores improved. Store eNPS rose from
   **{st_w.get('October 2024', np.nan):+.0f}** (Oct 2024) to **{st_w.get('June 2026', np.nan):+.0f}** (Jun 2026).
2. **We lose people early.** **{pct(first_year, 0)}** of voluntary leavers resign within their first year. First-year resignation ranges from
   **{pct(best['rate'], 0)}** for {best['recruitment_source']} hires to **{pct(worst['rate'], 0)}** for {worst['recruitment_source']} hires.
   Colleagues aged {top_age['age_band']} leave at **{pct(top_age['turnover'], 0)}** a year.
3. **Referrals are the best channel**: the lowest early attrition and the highest offer acceptance (**{pct(ref_acc, 0)}**).
4. **Absence is a night-shift and warehouse problem.** Night shift loses **{pct(night, 1)}** of working days, more than twice the company rate of {pct(abs_company, 1)}.
5. **The gender pay gap is a structure issue, not a fairness issue.** The company median gap is **{pct(gap['gap'])}**, but within the same grade
   men and women are paid almost the same. The gap comes from who works where: women are concentrated in entry grade G1 and in stores.
""")
    st.subheader("Recommendations for the 2027 people plan")
    st.markdown("""
- **Keep the reset in stores** and pilot its rota principles (four-week rotas, guaranteed hours) in the **contact centre**, which has the lowest eNPS.
- **Fix the first 90 days**: onboarding, buddy and manager check-ins at weeks 4 and 12, focused on young colleagues.
- **Shift recruitment budget** from job boards and agencies toward **employee referrals** (bonus scheme) and the careers website.
- **Night-shift wellbeing plan** at distribution centres, and a review of Q1 absence (winter illness).
- **Pay gap**: publish the within-grade result; the lever is **progression of women from G1 into G2–G5**, not pay rates.
""")
    footer()

# ================================================================ 1. RESET
elif page == "1 · Did the reset work?":
    st.title("1 · Did the Store Rota and Pay Reset work?")
    st.markdown("Stores got the reset in April–June 2025; distribution centres and the contact centre did not, so they are the comparison group.")
    m = M.turnover_monthly(t)
    m["roll"] = m.groupby("group")["turnover"].transform(lambda s: s.rolling(3, min_periods=1).mean())
    fig = px.line(m, x="month_end_date", y="roll", color="group", color_discrete_map=GROUP_COL,
                  labels={"roll": "Annualised voluntary turnover (3-month avg)", "month_end_date": ""},
                  title="Voluntary turnover: stores vs sites without the reset")
    fig.add_vrect(x0="2025-04-01", x1="2025-06-30", fillcolor=SAND, opacity=0.25, line_width=0,
                  annotation_text="Transition", annotation_position="top left")
    fig.update_yaxes(tickformat=".0%")
    st.plotly_chart(style(fig), width="stretch")

    c1, c2 = st.columns(2)
    d = did_tbl.melt(id_vars="group", value_vars=["Pre-Reset", "Post-Reset"], var_name="period", value_name="turnover")
    fig = px.bar(d, x="group", y="turnover", color="period", barmode="group", text_auto=".1%",
                 color_discrete_sequence=[GREY, TEAL], title=f"Before vs after · diff-in-diff {did:+.1f} pp", labels={"group": "", "turnover": ""})
    fig.update_yaxes(tickformat=".0%")
    c1.plotly_chart(style(fig), width="stretch")

    s = by_store.copy()
    s["colour"] = np.where(s["change_pp"] < 0, "Improved", "Worse")
    fig = px.bar(s, x="change_pp", y="site_name", orientation="h", color="colour",
                 color_discrete_map={"Improved": TEAL, "Worse": CORAL},
                 title=f"Change by store, pp ({int((s['change_pp'] < 0).sum())} of {len(s)} improved)",
                 labels={"change_pp": "Post minus pre, percentage points", "site_name": ""})
    fig.update_yaxes(tickfont=dict(size=9))
    c2.plotly_chart(style(fig, 760), width="stretch")

    r = M.leaver_reasons_store(t)
    fig = px.bar(r, x="share", y="leaver_reason", color="reset_period", barmode="group", orientation="h",
                 category_orders={"reset_period": ["Pre-Reset", "Post-Reset"]}, color_discrete_sequence=[GREY, TEAL],
                 title="Why store colleagues resign: before vs after", labels={"share": "Share of voluntary store leavers", "leaver_reason": ""})
    fig.update_xaxes(tickformat=".0%")
    st.plotly_chart(style(fig, 420), width="stretch")

    c1, c2 = st.columns(2)
    w = waves.copy()
    fig = px.line(w, x="wave_close_date", y="enps", color="survey_group", markers=True,
                  title="eNPS by group and survey wave", labels={"wave_close_date": "", "enps": "eNPS"})
    fig.add_hline(y=0, line_color=GREY)
    c1.plotly_chart(style(fig), width="stretch")
    ev = M.enps_vs_turnover(t)
    if len(ev) > 2:
        b = np.polyfit(ev["enps"], ev["turnover_next6m"], 1)
        r_ = ev[["enps", "turnover_next6m"]].corr().iloc[0, 1]
        fig = px.scatter(ev, x="enps", y="turnover_next6m", color="survey_wave", hover_name="site_name",
                         title=f"Store eNPS vs turnover in the next 6 months (r = {r_:.2f}, n = {len(ev)})",
                         labels={"enps": "Store eNPS (≥10 responses)", "turnover_next6m": "Annualised vol. turnover, next 6 m"})
        xs = np.linspace(ev["enps"].min(), ev["enps"].max(), 2)
        fig.add_trace(go.Scatter(x=xs, y=b[0] * xs + b[1], mode="lines", line=dict(color=NAVY, dash="dash"), name="Trend"))
        fig.update_yaxes(tickformat=".0%")
        c2.plotly_chart(style(fig), width="stretch")
    footer()

# ================================================================ 2. LOSING PEOPLE
elif page == "2 · Where we lose people":
    st.title("2 · Where are we losing people?")
    c1, c2 = st.columns(2)
    fig = px.bar(tenure_tbl, x="band", y="share", text_auto=".0%", color_discrete_sequence=[TEAL],
                 title=f"Length of service of voluntary leavers · {pct(first_year, 0)} leave in year 1",
                 labels={"band": "Service at exit", "share": ""})
    fig.update_yaxes(tickformat=".0%")
    c1.plotly_chart(style(fig), width="stretch")
    fig = px.bar(fy_src, x="rate", y="recruitment_source", orientation="h", text_auto=".0%", color_discrete_sequence=[NAVY],
                 title="First-year resignation rate by hiring source (hired Jan 2024 – Sep 2025)",
                 labels={"rate": "", "recruitment_source": ""})
    fig.update_xaxes(tickformat=".0%")
    c2.plotly_chart(style(fig), width="stretch")

    by = st.selectbox("Survival curve by", ["recruitment_source", "age_band_at_hire", "contract_type", "work_pattern", "shift"])
    sv = M.survival_by(t, by)
    fig = px.line(sv, x="days", y="survival", color=by, line_shape="hv",
                  title="Share of new hires still with us (Kaplan–Meier, voluntary exits only)",
                  labels={"days": "Days since hire", "survival": "Still employed"})
    fig.update_yaxes(tickformat=".0%", range=[0, 1.02])
    for dline in (90, 365):
        fig.add_vline(x=dline, line_dash="dot", line_color=GREY)
    st.plotly_chart(style(fig, 420), width="stretch")

    fig = px.bar(age, x="age_band", y="turnover", text_auto=".0%", color_discrete_sequence=[CORAL],
                 title="Annualised voluntary turnover by age band", labels={"age_band": "", "turnover": ""})
    fig.update_yaxes(tickformat=".0%")
    st.plotly_chart(style(fig), width="stretch")
    footer()

# ================================================================ 3. RECRUITMENT
elif page == "3 · Recruitment":
    st.title("3 · Which recruitment channels deserve investment?")
    c1, c2 = st.columns(2)
    fig = px.bar(ttf, x="median", y="job_family", orientation="h", text="median", color_discrete_sequence=[NAVY],
                 title="Median days to fill by job family", labels={"median": "Days", "job_family": ""})
    c1.plotly_chart(style(fig), width="stretch")
    fig = px.bar(acc, x="acceptance", y="recruitment_source", orientation="h", text_auto=".0%", color_discrete_sequence=[TEAL],
                 title="Offer acceptance by external source", labels={"acceptance": "", "recruitment_source": ""})
    fig.update_xaxes(tickformat=".0%", range=[0.6, 1])
    c2.plotly_chart(style(fig), width="stretch")

    src = st.selectbox("Hiring funnel for", acc["recruitment_source"].tolist(), index=len(acc) - 1)
    f = acc.set_index("recruitment_source").loc[src, ["applications", "screened", "interviewed", "offers", "offers_accepted"]]
    fig = go.Figure(go.Funnel(y=[s.replace("_", " ").capitalize() for s in f.index], x=f.values,
                              textinfo="value+percent initial", marker_color=TEAL))
    fig.update_layout(title=f"Funnel: {src}")
    st.plotly_chart(style(fig), width="stretch")
    st.dataframe(acc.rename(columns=lambda c: c.replace("_", " ")).style.format({"acceptance": "{:.1%}"}), hide_index=True)
    footer()

# ================================================================ 4. ABSENCE
elif page == "4 · Sickness absence":
    st.title("4 · Sickness absence")
    st.markdown(f"Company rate: **{pct(abs_company, 2)}** of available working days lost to sickness.")
    c1, c2, c3 = st.columns(3)
    for col, by, title in [(c1, "site_type", "By site type"), (c2, "shift", "By shift"), (c3, "quarter_of_year", "By quarter of year")]:
        a = M.absence_rate(t, [by])
        a[by] = a[by].astype(str) if by != "quarter_of_year" else "Q" + a[by].astype(str)
        fig = px.bar(a, x=by, y="rate", text_auto=".1%", color_discrete_sequence=[CORAL], title=title, labels={by: "", "rate": ""})
        fig.add_hline(y=abs_company, line_dash="dash", line_color=NAVY, annotation_text="Company")
        fig.update_yaxes(tickformat=".1%")
        col.plotly_chart(style(fig, 360), width="stretch")
    a = t["abs"].groupby("absence_reason")["working_days_lost"].sum().sort_values().reset_index()
    fig = px.bar(a, x="working_days_lost", y="absence_reason", orientation="h", color_discrete_sequence=[GREY],
                 title="Working days lost by reason", labels={"working_days_lost": "Days lost", "absence_reason": ""})
    st.plotly_chart(style(fig), width="stretch")
    footer()

# ================================================================ 5. PAY GAP
elif page == "5 · Gender pay gap":
    st.title("5 · Is the gender pay gap a fairness issue or a structure issue?")
    dates = sorted(t["hcx"].loc[t["hcx"]["headcount_flag"], "month_end_date"].unique())
    snap = st.select_slider("Snapshot (month end)", options=[pd.Timestamp(d).strftime("%Y-%m-%d") for d in dates], value="2026-04-30")
    g = M.pay_gap(t, snap)
    gg = M.pay_gap_by_grade(t, snap)
    c = st.columns(3)
    c[0].metric("Median hourly pay, men", f"£{g['median_male']:.2f}")
    c[1].metric("Median hourly pay, women", f"£{g['median_female']:.2f}")
    c[2].metric("Median gender pay gap", pct(g["gap"]))
    c1, c2 = st.columns(2)
    gv = gg.dropna(subset=["gap"])
    fig = px.bar(gv, x="grade_code", y="gap", text_auto=".1%", color_discrete_sequence=[NAVY],
                 title="Gap within the same grade (median, men vs women)", labels={"grade_code": "", "gap": ""})
    fig.add_hline(y=g["gap"], line_dash="dash", line_color=CORAL, annotation_text="Company gap")
    fig.update_yaxes(tickformat=".0%")
    c1.plotly_chart(style(fig), width="stretch")
    mix = M.gender_mix(t, "grade_code", snap)
    fig = px.bar(mix, x="grade_code", y=["Female", "Male"], barmode="stack", color_discrete_sequence=[TEAL, GREY],
                 title="Who works in each grade", labels={"grade_code": "", "value": "Colleagues", "variable": ""})
    c2.plotly_chart(style(fig), width="stretch")
    mix2 = M.gender_mix(t, "site_type", snap)
    fig = px.bar(mix2, x="female_share", y="site_type", orientation="h", text_auto=".0%", color_discrete_sequence=[TEAL],
                 title="Share of women by site type", labels={"female_share": "", "site_type": ""})
    fig.update_xaxes(tickformat=".0%", range=[0, 1])
    st.plotly_chart(style(fig, 320), width="stretch")
    st.info("Within each grade men and women earn almost the same. The company gap comes from structure: "
            "women are over-represented in entry grade G1 and in stores, men in distribution centres and higher grades. "
            "Closing it needs progression, not pay-rate changes.")
    footer()

# ================================================================ METHOD
else:
    st.title("Method notes")
    st.markdown(f"""
**Voluntary turnover (annualised).** There is no leaver flag. A leaving row is the `fact_headcount_monthly` row whose `month_end_date`
equals the month end of `termination_date`. Voluntary leavers = leaving rows with `leaver_type = Voluntary`.
Turnover = voluntary leavers ÷ month-end headcount rows (`headcount_flag = TRUE`) × 12. Site, shift and age band come from the monthly row.

**Reset evaluation.** Pre-Reset (Jan 2024 – Mar 2025) vs Post-Reset (Jul 2025 – Sep 2026); the Transition quarter is excluded.
Comparison group: Distribution Centres and Contact Centre. Difference-in-differences = store change − comparison change = **{did:+.1f} pp**.
This is a before/after comparison with a control group, not a randomised test: other changes in the period could contribute.

**eNPS** = % scoring 9–10 minus % scoring 0–6. Store-level eNPS is reported only where a store has ≥ 10 responses in the wave;
it is compared with that store's annualised voluntary turnover in the six full months after the wave closed.

**First-year resignations** use the hire cohort Jan 2024 – Sep 2025, so every hire had a full year to leave.
**Survival curves** are Kaplan–Meier estimates for hires from Jan 2024; other exits and still-employed colleagues are censored.

**Time to fill** = median `days_to_fill` for requisitions with status Filled or Offer Accepted. **Offer acceptance** = Σ offers accepted ÷ Σ offers, Internal excluded.

**Absence rate** = Σ `working_days_lost` ÷ Σ `available_working_days`; by shift, each table is filtered by its own `shift` column.

**Gender pay gap** = (median male − median female) ÷ median male, base `hourly_rate`, month-end snapshot with `headcount_flag = TRUE`
(default 30 Apr 2026). Base pay only, no shift premiums or bonus, so this is **not** the statutory UK calculation.
""")
    footer()
