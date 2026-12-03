"""Dashboard Streamlit : résultats déjà calculés (data/processed/*.csv) + triangle recalculé.

Lancement depuis la racine du projet :  streamlit run dashboard/app.py
"""
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yaml

from ifrs17_platform.extraction.loader import infer_valuation_year, load_schedule_p
from ifrs17_platform.reserving.chain_ladder import chain_ladder
from ifrs17_platform.reserving.triangle import to_triangle

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
FILES = {
    "lic": ("group_lic.csv", "run_group.py"),
    "mvg": ("movement_group.csv", "run_movement.py"),
    "mvl": ("movement_local.csv", "run_movement.py"),
    "bt": ("reserving_summary.csv", "main.py"),
    "ctl": ("controls_report.csv", "main.py"),
}
LINES = ["opening", "expected_release", "experience", "assumptions", "new_year", "fx_effect"]
LABELS = {
    "opening": "Opening", "expected_release": "Expected payments", "experience": "Experience",
    "assumptions": "Assumptions", "new_year": "New accident year", "fx_effect": "FX effect",
    "closing": "Closing",
}

st.set_page_config(page_title="IFRS 17 reserving platform", layout="wide")


@st.cache_data
def load() -> dict[str, pd.DataFrame]:
    data = {}
    for key, (filename, script) in FILES.items():
        path = PROCESSED / filename
        if not path.exists():
            st.error(f"Missing file {path.name}. Run `python {script}` first.")
            st.stop()
        df = pd.read_csv(path, index_col=None if key == "ctl" else 0)
        if key != "ctl":
            df.index.name = "entity_code"
        data[key] = df
    return data


@st.cache_data
def load_settings() -> dict:
    return yaml.safe_load((ROOT / "config" / "settings.yaml").read_text(encoding="utf-8"))


@st.cache_data
def load_claims() -> tuple[pd.DataFrame, int]:
    """Données brutes (même chargement que main.py) et année d'arrêté."""
    cfg = load_settings()["data"]
    df = load_schedule_p(str(ROOT / cfg["raw_file"]))
    year = cfg.get("valuation_year") or infer_valuation_year(df)
    return df, int(year)


def fmt(x: float) -> str:
    return f"{x:,.0f}".replace(",", " ")


d = load()
lic, mvg, mvl, bt, ctl = d["lic"], d["mvg"], d["mvl"], d["bt"], d["ctl"]

st.title("Non-life reserving and IFRS 17 — dashboard")
st.warning(
    "Claims data are real (CAS Schedule P). Entity currencies, FX rates and yield curves are "
    "SIMULATED for illustration. Amounts are in thousands of the stated currency."
)

tab_group, tab_entity, tab_tri, tab_bt, tab_ctl = st.tabs(
    ["Group overview", "Entity detail", "Triangle", "Backtest", "Controls"])

# ---------------------------------------------------------------- Group overview
with tab_group:
    tot = lic[["reserve_undiscounted_rep", "bel_rep", "ra_rep", "lic_rep"]].sum()
    c = st.columns(4)
    c[0].metric("Undiscounted reserve (EUR k)", fmt(tot["reserve_undiscounted_rep"]))
    c[1].metric("BEL (EUR k)", fmt(tot["bel_rep"]))
    c[2].metric("Risk adjustment (EUR k)", fmt(tot["ra_rep"]),
                f"{100 * tot['ra_rep'] / tot['bel_rep']:.1f}% of BEL", delta_color="off")
    c[3].metric("LIC (EUR k)", fmt(tot["lic_rep"]))

    left, right = st.columns(2)
    with left:
        st.subheader("LIC by entity (EUR k)")
        order = lic["lic_rep"].sort_values(ascending=False)
        fig = go.Figure(go.Bar(x=order.index.astype(str), y=order.values))
        fig.update_layout(xaxis_title="Entity", yaxis_title="LIC, EUR k", height=400)
        fig.update_xaxes(type="category")  # codes d'entité = catégories, pas des nombres
        st.plotly_chart(fig, use_container_width=True)
        st.caption(f"Largest entity: {order.index[0]} = {100 * order.iloc[0] / order.sum():.1f}% "
                   "of group LIC (concentration risk).")
    with right:
        st.subheader("Group reserve movement (EUR k)")
        s = mvg[LINES + ["closing"]].sum()
        fig = go.Figure(go.Waterfall(
            x=[LABELS[k] for k in LINES] + [LABELS["closing"]],
            y=[s[k] for k in LINES] + [0],
            measure=["absolute"] + ["relative"] * (len(LINES) - 1) + ["total"],
        ))
        fig.update_layout(height=400, yaxis_title="EUR k")
        st.plotly_chart(fig, use_container_width=True)
        gap = s[LINES].sum() - s["closing"]
        st.caption(f"Roll-forward check (sum of lines - closing): {gap:,.2f}")

    st.subheader("LIC table")
    st.dataframe(lic.style.format({c: "{:,.0f}" for c in lic.columns if c != "currency"}),
                 use_container_width=True)

# ---------------------------------------------------------------- Entity detail
with tab_entity:
    entity = st.selectbox("Entity", list(bt.index), format_func=str, key="entity_detail")
    row = bt.loc[entity]
    st.subheader(f"Entity {entity} — reserve by method (local currency, thousands)")
    c = st.columns(4)
    c[0].metric("Chain-Ladder", fmt(row["reserve_cl"]), f"{row['err_cl_pct']:+.1f}% vs actual",
                delta_color="off")
    c[1].metric("Bornhuetter-Ferguson", fmt(row["reserve_bf"]),
                f"{row['err_bf_pct']:+.1f}% vs actual", delta_color="off")
    c[2].metric("Mack mean", fmt(row["reserve_mack"]), f"SE {fmt(row['mack_se'])}",
                delta_color="off")
    c[3].metric("Actual (observed later)", fmt(row["actual_reserve"]))

    names = ["Chain-Ladder", "Bornhuetter-Ferguson", "Mack", "Actual"]
    vals = [row["reserve_cl"], row["reserve_bf"], row["reserve_mack"], row["actual_reserve"]]
    fig = go.Figure(go.Bar(x=names, y=vals, name="Reserve"))
    fig.add_trace(go.Scatter(x=["Mack"], y=[row["reserve_mack"]], mode="markers",
                             error_y=dict(type="data", array=[row["mack_se"]]),
                             name="Mack ±1 SE", marker=dict(color="black")))
    fig.update_layout(height=380, yaxis_title="Reserve (thousands)")
    st.plotly_chart(fig, use_container_width=True)
    st.caption(f"Mack z-score: {row['z_mack']:+.2f} (|z| > 2 means the actual outcome fell "
               "outside the estimated uncertainty). "
               f"Warnings: {int(row['n_warnings'])}, link-ratio outliers: {int(row['n_outliers'])}.")

    left, right = st.columns(2)
    with left:
        st.subheader("IFRS 17 LIC")
        if entity in lic.index:
            r = lic.loc[entity]
            st.table(pd.DataFrame({
                f"Local ({r['currency']})": [r["reserve_undiscounted"], r["bel"], r["ra"], r["lic"]],
                "EUR (closing rate)": [r["reserve_undiscounted_rep"], r["bel_rep"],
                                       r["ra_rep"], r["lic_rep"]],
            }, index=["Undiscounted reserve", "BEL", "RA", "LIC"]).map(lambda v: f"{v:,.0f}"))
    with right:
        st.subheader("Reserve movement (local currency)")
        if entity in mvl.index:
            m = mvl.loc[entity]
            keys = LINES[:-1] + ["closing"]
            st.table(pd.DataFrame({"Amount": [m[k] for k in keys]},
                                  index=[LABELS[k] for k in keys]).map(lambda v: f"{v:,.0f}"))
        st.caption("The 'assumptions' line includes a known artifact: the reconstructed opening "
                   "triangle has one development lag fewer.")

# ---------------------------------------------------------------- Triangle
with tab_tri:
    try:
        cfg = load_settings()
        res_cfg = cfg["reserving"]
        method, tail, floor = res_cfg["method"], res_cfg["tail"], res_cfg["floor"]
        n_fac = res_cfg.get("factor_n_years")

        claims, year = load_claims()
        code = st.selectbox("Entity", list(bt.index), format_func=str, key="entity_triangle")
        paid = to_triangle(claims, code, "paid", year)
        cl = chain_ladder(paid, method, tail, floor, n_fac)

        st.subheader(f"Cumulative paid triangle — entity {code}, valuation {year} (USD thousands)")
        st.dataframe(paid.astype(float).style.format("{:,.0f}", na_rep=""),
                     use_container_width=True)

        left, right = st.columns(2)
        with left:
            st.subheader("Development factors")
            fac = np.asarray(cl.factors, dtype=float)
            labels = [f"{i + 1}→{i + 2}" for i in range(len(fac))]
            fig = go.Figure(go.Bar(x=labels, y=fac))
            fig.update_layout(height=340, xaxis_title="Development lag", yaxis_title="Factor")
            st.plotly_chart(fig, use_container_width=True)
            st.caption(f"Method: {method}-weighted, window = "
                       f"{n_fac or 'all years'}, floor = {floor}, tail = {tail}.")
        with right:
            st.subheader("Result by accident year")
            out = pd.DataFrame({
                "Paid to date": cl.latest, "Ultimate": cl.ultimate, "Reserve": cl.reserve,
            })
            st.dataframe(out.style.format("{:,.0f}"), use_container_width=True)
            st.caption(f"Total reserve: {cl.reserve.sum():,.0f} — "
                       f"same call as main.py (CL reserve in the summary: "
                       f"{bt.loc[code, 'reserve_cl']:,.0f}).")

        st.subheader("Completed triangle (observed + projected)")
        st.dataframe(pd.DataFrame(cl.projected).astype(float).style.format("{:,.0f}", na_rep=""),
                     use_container_width=True)
    except Exception as exc:  # l'onglet ne doit pas faire tomber le dashboard
        st.error(f"Triangle tab could not be built: {type(exc).__name__}: {exc}")

# ---------------------------------------------------------------- Backtest
with tab_bt:
    st.subheader("Estimated vs actual reserve — error by entity (%)")
    fig = go.Figure()
    fig.add_bar(x=bt.index.astype(str), y=bt["err_cl_pct"], name="Chain-Ladder")
    fig.add_bar(x=bt.index.astype(str), y=bt["err_bf_pct"], name="Bornhuetter-Ferguson")
    fig.update_layout(barmode="group", height=420, xaxis_title="Entity",
                      yaxis_title="Error vs actual reserve, %")
    fig.update_xaxes(type="category")  # codes d'entité = catégories, pas des nombres
    st.plotly_chart(fig, use_container_width=True)
    c = st.columns(3)
    c[0].metric("Chain-Ladder mean |error|", f"{bt['err_cl_pct'].abs().mean():.1f}%")
    c[1].metric("BF mean |error|", f"{bt['err_bf_pct'].abs().mean():.1f}%")
    inside = int((bt["z_mack"].abs() <= 1).sum())
    c[2].metric("Entities within 1 Mack SE", f"{inside} / {len(bt)}")
    st.caption("Fewer entities inside ±1 SE than expected (about 68%) shows that Mack's "
               "uncertainty is too narrow, so the risk adjustment is probably understated.")
    st.dataframe(bt, use_container_width=True)

# ---------------------------------------------------------------- Controls
with tab_ctl:
    failed = ctl[~ctl["passed"].astype(bool)]
    st.subheader(f"{len(ctl)} checks run, {len(failed)} flagged")
    if failed.empty:
        st.success("No check flagged.")
    else:
        sev = st.multiselect("Severity", sorted(failed["severity"].unique()),
                             default=sorted(failed["severity"].unique()))
        st.dataframe(failed[failed["severity"].isin(sev)], use_container_width=True)