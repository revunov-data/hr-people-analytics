"""Wealdmere People Analytics: all measures in one place (pandas only).

Every function returns a tidy DataFrame, so the Streamlit app and the checks use the same numbers.
Definitions follow the DataDNA December 2026 brief.
"""
from pathlib import Path
import numpy as np
import pandas as pd

FOOTER = "Synthetic data, DataDNA December 2026 challenge."
NON_RESET = ["Distribution Centre", "Contact Centre"]


def load(data_dir):
    d = Path(data_dir)
    rd = lambda n, **k: pd.read_csv(d / f"{n}.csv", encoding="utf-8-sig", **k)
    t = {
        "date": rd("dim_date", parse_dates=["date", "month_end_date"], dtype={"year_month": str}),
        "loc": rd("dim_location"),
        "grade": rd("dim_grade"),
        "job": rd("dim_job"),
        "emp": rd("dim_employee", parse_dates=["hire_date", "termination_date"]),
        "hc": rd("fact_headcount_monthly", parse_dates=["month_end_date"]),
        "rec": rd("fact_recruitment", parse_dates=["opened_date", "filled_date"]),
        "abs": rd("fact_absence", parse_dates=["start_date", "end_date"]),
        "eng": rd("fact_engagement_survey", parse_dates=["wave_close_date"], dtype={"survey_wave": str}),
    }
    for c in ["headcount_flag"]:
        t["hc"][c] = t["hc"][c].astype(str).str.upper().eq("TRUE")
    # enrich the monthly snapshot
    period = t["date"][["date", "reset_period", "year_month", "quarter_of_year"]].rename(columns={"date": "month_end_date"})
    hc = (t["hc"].merge(period, on="month_end_date", how="left")
          .merge(t["loc"][["location_id", "site_name", "site_type", "region"]], on="location_id", how="left")
          .merge(t["job"][["job_id", "job_family", "grade_id"]], on="job_id", how="left")
          .merge(t["grade"][["grade_id", "grade_code"]], on="grade_id", how="left")
          .merge(t["emp"][["employee_id", "gender", "termination_date", "leaver_type", "leaver_reason",
                           "recruitment_source", "hire_date"]], on="employee_id", how="left"))
    term_me = hc["termination_date"] + pd.offsets.MonthEnd(0)
    hc["is_leaving_row"] = hc["termination_date"].notna() & (hc["month_end_date"] == term_me)
    hc["is_vol_leaver"] = hc["is_leaving_row"] & hc["leaver_type"].eq("Voluntary")
    hc["group"] = np.where(hc["site_type"].eq("Store"), "Store",
                           np.where(hc["site_type"].isin(NON_RESET), "DC & Contact Centre", "Head Office"))
    t["hcx"] = hc
    return t


def vol_turnover(hc, by):
    """Annualised voluntary turnover = vol leaving rows / month-end headcount rows * 12."""
    g = hc.groupby(by, dropna=False).agg(vol_leavers=("is_vol_leaver", "sum"), hc_rows=("headcount_flag", "sum"))
    g["turnover"] = g["vol_leavers"] / g["hc_rows"] * 12
    return g.reset_index()


# ---------- 1. The reset -------------------------------------------------------------
def reset_did(t):
    hc = t["hcx"]
    hc = hc[hc["group"].isin(["Store", "DC & Contact Centre"]) & hc["reset_period"].isin(["Pre-Reset", "Post-Reset"])]
    g = vol_turnover(hc, ["group", "reset_period"])
    p = g.pivot(index="group", columns="reset_period", values="turnover")[["Pre-Reset", "Post-Reset"]]
    p["change_pp"] = (p["Post-Reset"] - p["Pre-Reset"]) * 100
    did = p.loc["Store", "change_pp"] - p.loc["DC & Contact Centre", "change_pp"]
    return p.reset_index(), did


def turnover_monthly(t):
    hc = t["hcx"][t["hcx"]["group"] != "Head Office"]
    g = vol_turnover(hc, ["month_end_date", "group"])
    return g


def turnover_by_store(t):
    hc = t["hcx"][t["hcx"]["site_type"].eq("Store") & t["hcx"]["reset_period"].isin(["Pre-Reset", "Post-Reset"])]
    g = vol_turnover(hc, ["site_name", "reset_period"])
    p = g.pivot(index="site_name", columns="reset_period", values="turnover")[["Pre-Reset", "Post-Reset"]]
    p["change_pp"] = (p["Post-Reset"] - p["Pre-Reset"]) * 100
    return p.reset_index().sort_values("change_pp")


def leaver_reasons_store(t):
    hc = t["hcx"]
    lv = hc[hc["is_vol_leaver"] & hc["site_type"].eq("Store") & hc["reset_period"].isin(["Pre-Reset", "Post-Reset"])]
    g = lv.groupby(["reset_period", "leaver_reason"]).size().rename("leavers").reset_index()
    g["share"] = g["leavers"] / g.groupby("reset_period")["leavers"].transform("sum")
    return g


def enps(scores):
    s = pd.Series(scores)
    return (s.ge(9).mean() - s.le(6).mean()) * 100


def enps_waves(t):
    e = t["eng"]
    g = e.groupby(["survey_wave", "wave_close_date", "survey_group"])["enps_score"].agg(enps=enps, responses="size").reset_index()
    return g.sort_values("wave_close_date")


def enps_vs_turnover(t, min_n=10):
    """Store eNPS per wave vs that store's voluntary turnover in the 6 months after the wave closed."""
    e = t["eng"].merge(t["loc"][["location_id", "site_name", "site_type"]], on="location_id")
    e = e[e["site_type"].eq("Store")]
    s = e.groupby(["survey_wave", "wave_close_date", "location_id", "site_name"])["enps_score"].agg(enps=enps, n="size").reset_index()
    s = s[s["n"] >= min_n]
    hc = t["hcx"]
    rows = []
    for _, r in s.iterrows():
        start, end = r["wave_close_date"] + pd.offsets.MonthEnd(1), r["wave_close_date"] + pd.offsets.MonthEnd(6)
        w = hc[(hc["location_id"] == r["location_id"]) & hc["month_end_date"].between(start, end)]
        if w["headcount_flag"].sum() == 0 or w["month_end_date"].max() < end:
            continue  # need a full 6-month window
        rows.append({**r.to_dict(), "turnover_next6m": w["is_vol_leaver"].sum() / w["headcount_flag"].sum() * 12})
    return pd.DataFrame(rows)


# ---------- 2. Losing people ----------------------------------------------------------
def tenure_at_exit(t):
    e = t["emp"][t["emp"]["leaver_type"].eq("Voluntary")].copy()
    e["service_days"] = (e["termination_date"] - e["hire_date"]).dt.days
    bins = [-1, 90, 182, 365, 730, 1825, 1e9]
    labels = ["0–3 m", "3–6 m", "6–12 m", "1–2 y", "2–5 y", "5+ y"]
    e["band"] = pd.cut(e["service_days"], bins, labels=labels)
    g = e.groupby("band", observed=False).size().rename("leavers").reset_index()
    g["share"] = g["leavers"] / g["leavers"].sum()
    first_year = (e["service_days"] <= 365).mean()
    return g, first_year


def first_year_by_source(t, cohort_end="2025-09-30"):
    e = t["emp"]
    c = e[(e["hire_date"] >= "2024-01-01") & (e["hire_date"] <= cohort_end)].copy()
    c["fy_resign"] = c["leaver_type"].eq("Voluntary") & ((c["termination_date"] - c["hire_date"]).dt.days <= 365)
    g = c.groupby("recruitment_source").agg(hires=("employee_id", "size"), fy_resignations=("fy_resign", "sum")).reset_index()
    g["rate"] = g["fy_resignations"] / g["hires"]
    return g.sort_values("rate")


def turnover_by_age(t):
    return vol_turnover(t["hcx"], ["age_band"]).sort_values("age_band")


def km_curve(durations, events, horizon=730):
    """Kaplan-Meier survival S(t) for voluntary exit; censored = still employed or left for another reason."""
    d = pd.DataFrame({"t": durations, "e": events}).sort_values("t")
    times = np.sort(d.loc[d["e"], "t"].unique())
    times = times[times <= horizon]
    s, out, n_at_risk = 1.0, [(0, 1.0)], len(d)
    for tt in times:
        at_risk = (d["t"] >= tt).sum()
        deaths = ((d["t"] == tt) & d["e"]).sum()
        s *= 1 - deaths / at_risk
        out.append((tt, s))
    out.append((horizon, s))
    return pd.DataFrame(out, columns=["days", "survival"])


def survival_by(t, col):
    e = t["emp"][t["emp"]["hire_date"] >= "2024-01-01"].copy()
    end = pd.Timestamp("2026-09-30")
    e["dur"] = ((e["termination_date"].fillna(end)) - e["hire_date"]).dt.days.clip(lower=0)
    e["evt"] = e["leaver_type"].eq("Voluntary")
    frames = []
    for k, g in e.groupby(col):
        if len(g) < 50:
            continue
        c = km_curve(g["dur"].values, g["evt"].values)
        c[col] = k
        frames.append(c)
    return pd.concat(frames)


# ---------- 3. Recruitment ------------------------------------------------------------
def time_to_fill(t):
    r = t["rec"][t["rec"]["status"].isin(["Filled", "Offer Accepted"])].merge(t["job"][["job_id", "job_family"]], on="job_id")
    g = r.groupby("job_family")["days_to_fill"].agg(median="median", reqs="size").reset_index()
    return g.sort_values("median")


def offer_acceptance(t):
    r = t["rec"][t["rec"]["recruitment_source"] != "Internal"]
    g = r.groupby("recruitment_source")[["applications", "screened", "interviewed", "offers", "offers_accepted"]].sum().reset_index()
    g["acceptance"] = g["offers_accepted"] / g["offers"]
    return g.sort_values("acceptance")


# ---------- 4. Absence ----------------------------------------------------------------
def absence_rate(t, by):
    a = t["abs"].merge(t["loc"][["location_id", "site_type"]], on="location_id")
    a = a.merge(t["date"][["date", "quarter_of_year"]].rename(columns={"date": "start_date"}), on="start_date", how="left")
    h = t["hcx"]
    lost = a.groupby(by)["working_days_lost"].sum()
    avail = h.groupby(by)["available_working_days"].sum()
    out = pd.concat([lost, avail], axis=1).fillna(0)
    out["rate"] = out["working_days_lost"] / out["available_working_days"]
    return out.reset_index()


def absence_company(t):
    return t["abs"]["working_days_lost"].sum() / t["hcx"]["available_working_days"].sum()


# ---------- 5. Pay gap ----------------------------------------------------------------
def snapshot(t, date="2026-04-30"):
    h = t["hcx"]
    return h[(h["month_end_date"] == pd.Timestamp(date)) & h["headcount_flag"]]


def pay_gap(t, date="2026-04-30"):
    s = snapshot(t, date)
    m, f = s.loc[s["gender"].eq("Male"), "hourly_rate"].median(), s.loc[s["gender"].eq("Female"), "hourly_rate"].median()
    return {"median_male": m, "median_female": f, "gap": (m - f) / m}


def pay_gap_by_grade(t, date="2026-04-30"):
    s = snapshot(t, date)
    g = s.groupby(["grade_code", "gender"])["hourly_rate"].median().unstack()
    n = s.groupby(["grade_code", "gender"]).size().unstack().add_prefix("n_")
    g = g.join(n)
    g["gap"] = (g["Male"] - g["Female"]) / g["Male"]
    g["female_share"] = g["n_Female"] / (g["n_Female"] + g["n_Male"])
    return g.reset_index()


def gender_mix(t, by, date="2026-04-30"):
    s = snapshot(t, date)
    g = s.groupby([by, "gender"]).size().unstack(fill_value=0)
    g["female_share"] = g.get("Female", 0) / g.sum(axis=1)
    return g.reset_index()
