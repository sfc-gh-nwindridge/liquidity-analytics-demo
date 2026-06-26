"""
Liquidity Analytics Demo — Snowflake Platform
Morgan Stanley ISG Proof of Concept

Multi-page Streamlit in Snowflake (SiS) application demonstrating:
  • 5 compute frameworks producing identical regulatory calculations
  • Zero-Copy Clone scenario analysis
  • 150-day cash flow forecasting
  • Snowflake Intelligence integration
"""
import streamlit as st

st.set_page_config(
    page_title="Liquidity Analytics | Snowflake",
    page_icon="❄️",
    layout="wide",
    initial_sidebar_state="expanded",
)

from snowflake.snowpark.context import get_active_session

@st.cache_resource
def get_session():
    return get_active_session()

session = get_session()

# ── Sidebar navigation ──────────────────────────────────────
st.sidebar.image(
    "https://upload.wikimedia.org/wikipedia/commons/thumb/f/ff/Snowflake_Logo.svg/2560px-Snowflake_Logo.svg.png",
    width=180,
)
st.sidebar.title("Liquidity Analytics")
st.sidebar.caption("Powered by Snowflake")
st.sidebar.divider()

page = st.sidebar.radio(
    "Navigate",
    ["🏠 Overview", "📊 Framework Comparison", "⚠️ Scenario Analysis",
     "⏱️ Performance Benchmarks", "📋 Regulatory Dashboard",
     "🤖 Ask Liquidity"],
    label_visibility="collapsed",
)

st.sidebar.divider()
st.sidebar.caption("**Demo context**")
st.sidebar.caption("Account: GF50857 (EU-Central)")
st.sidebar.caption("Database: LIQUIDITY_DEMO")
st.sidebar.caption("Balance sheet: ~$500B (representative)")

# ── Helper: run SQL and return pandas ──────────────────────
def sql(query: str):
    return session.sql(query).to_pandas()

# ── Colour palette ──────────────────────────────────────────
COLORS = {
    "PYSPARK":     "#E37400",   # Spark orange
    "SCALA_SPARK": "#B91C1C",   # Scala red
    "POLARS":      "#2563EB",   # Polars blue
    "MODIN":       "#16A34A",   # Modin green
    "SNOWPARK":    "#29B5E8",   # Snowflake blue
}

FW_ORDER = ["PYSPARK", "SCALA_SPARK", "POLARS", "MODIN", "SNOWPARK"]

# ══════════════════════════════════════════════════════════
# PAGE 1 — OVERVIEW
# ══════════════════════════════════════════════════════════
if page == "🏠 Overview":
    st.title("Investment Bank Liquidity Analytics")
    st.caption("Snowflake Platform — Proof of Concept for ISG")

    # ── Headline metrics ───────────────────────────────────
    lcr_row = sql(
        "SELECT ROUND(SUM(total_hqla_usd)/NULLIF(SUM(net_cash_outflows_usd),0)*100,1) AS lcr_pct,"
        " ROUND(SUM(total_hqla_usd)/1e9,1) AS hqla_bn,"
        " ROUND(SUM(net_cash_outflows_usd)/1e9,1) AS nco_bn"
        " FROM LIQUIDITY_DEMO.GOLD.LCR_INPUTS WHERE net_cash_outflows_usd > 0"
    )
    nsfr_row = sql(
        "SELECT ROUND(SUM(total_asf_usd)/NULLIF(SUM(total_rsf_usd),0)*100,1) AS nsfr_pct,"
        " ROUND(SUM(total_asf_usd)/1e9,1) AS asf_bn,"
        " ROUND(SUM(total_rsf_usd)/1e9,1) AS rsf_bn"
        " FROM LIQUIDITY_DEMO.RESULTS.NSFR_FRAMEWORK_RESULTS WHERE framework='SNOWPARK'"
    )
    ratios = sql(
        "SELECT ROUND(AVG(current_ratio),2) AS cr, ROUND(AVG(quick_ratio),2) AS qr,"
        " ROUND(AVG(cash_ratio),3) AS cashr"
        " FROM LIQUIDITY_DEMO.RESULTS.TRADITIONAL_RATIOS_FRAMEWORK_RESULTS WHERE framework='SNOWPARK'"
    )
    wam = sql(
        "SELECT ROUND(AVG(wam_years),1) AS wam, ROUND(AVG(wal_years),1) AS wal"
        " FROM LIQUIDITY_DEMO.RESULTS.WAM_WAL_FRAMEWORK_RESULTS WHERE framework='SNOWPARK'"
    )

    lcr_val  = float(lcr_row["LCR_PCT"].iloc[0])
    nsfr_val = float(nsfr_row["NSFR_PCT"].iloc[0])

    col1, col2, col3, col4, col5, col6 = st.columns(6)
    col1.metric("LCR",       f"{lcr_val:.1f}%",  "Min: 100%",  delta_color="normal")
    col2.metric("NSFR",      f"{nsfr_val:.1f}%", "Min: 100%",  delta_color="normal")
    col3.metric("HQLA",      f"${float(lcr_row['HQLA_BN'].iloc[0]):.1f}B")
    col4.metric("Current Ratio", f"{float(ratios['CR'].iloc[0]):.2f}", "Target: >1.0")
    col5.metric("WAM",       f"{float(wam['WAM'].iloc[0]):.1f} yrs")
    col6.metric("WAL",       f"{float(wam['WAL'].iloc[0]):.1f} yrs")

    st.divider()

    # ── Two-column layout ──────────────────────────────────
    col_left, col_right = st.columns([1, 1])

    with col_left:
        st.subheader("HQLA Composition")
        hqla_df = sql(
            "SELECT hqla_level, ROUND(SUM(hqla_usd_capped)/1e9, 1) AS value_bn,"
            " COUNT(*) AS positions"
            " FROM LIQUIDITY_DEMO.GOLD.HQLA_BY_LEVEL GROUP BY 1 ORDER BY 1"
        )
        import plotly.express as px
        fig = px.pie(hqla_df, values="VALUE_BN", names="HQLA_LEVEL",
                     color="HQLA_LEVEL",
                     color_discrete_map={"L1": "#29B5E8", "L2A": "#2563EB", "L2B": "#7C3AED"},
                     hole=0.4)
        fig.update_layout(height=280, margin=dict(t=20, b=20, l=20, r=20),
                          legend=dict(orientation="h", y=-0.1))
        fig.update_traces(textinfo="percent+label")
        st.plotly_chart(fig, use_container_width=True)

    with col_right:
        st.subheader("Scenario Impact on LCR")
        scen_df = sql(
            "SELECT scenario_id,"
            " ROUND(SUM(total_hqla_usd)/NULLIF(SUM(net_cash_outflows_usd),0)*100,1) AS lcr_pct"
            " FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIO_LCR_RESULTS"
            " GROUP BY 1 ORDER BY lcr_pct DESC"
        )
        if not scen_df.empty:
            fig2 = px.bar(
                scen_df, x="SCENARIO_ID", y="LCR_PCT",
                color="LCR_PCT",
                color_continuous_scale=["#DC2626", "#F59E0B", "#22C55E"],
                range_color=[50, 200],
                text="LCR_PCT",
            )
            fig2.add_hline(y=100, line_dash="dash", line_color="#DC2626",
                           annotation_text="Regulatory minimum (100%)",
                           annotation_position="top right")
            fig2.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
            fig2.update_layout(height=280, margin=dict(t=20, b=20, l=20, r=20),
                               showlegend=False,
                               xaxis_title="", yaxis_title="LCR %")
            st.plotly_chart(fig2, use_container_width=True)

    st.divider()
    st.subheader("Framework Proof: All 5 Produce Identical LCR")
    fw_df = sql(
        "SELECT framework, COUNT(*) AS row_count,"
        " ROUND(SUM(total_hqla_usd)/1e9,1) AS hqla_bn,"
        " ROUND(SUM(net_cash_outflows_usd)/1e9,1) AS nco_bn,"
        " ROUND(SUM(total_hqla_usd)/NULLIF(SUM(net_cash_outflows_usd),0)*100,1) AS group_lcr,"
        " ROUND(MAX(execution_seconds),1) AS secs"
        " FROM LIQUIDITY_DEMO.RESULTS.LCR_FRAMEWORK_RESULTS GROUP BY 1 ORDER BY secs"
    )
    for _, row in fw_df.iterrows():
        fw = row["FRAMEWORK"]
        col = COLORS.get(fw, "#666")
        compliant = float(row["GROUP_LCR"]) >= 100
        icon = "✅" if compliant else "❌"
        st.markdown(
            f'<span style="display:inline-block;width:12px;height:12px;'
            f'background:{col};border-radius:50%;margin-right:8px"></span>'
            f'**{fw}** — LCR: **{row["GROUP_LCR"]}%** {icon} '
            f'| HQLA: ${row["HQLA_BN"]}B | NCO: ${row["NCO_BN"]}B '
            f'| {row["SECS"]}s',
            unsafe_allow_html=True,
        )


# ══════════════════════════════════════════════════════════
# PAGE 2 — FRAMEWORK COMPARISON
# ══════════════════════════════════════════════════════════
elif page == "📊 Framework Comparison":
    st.title("Multi-Framework Comparison")
    st.caption("All 5 frameworks execute identical calculation logic — results must match")

    calc = st.selectbox(
        "Select calculation",
        ["LCR", "NSFR", "Current Ratio", "Quick Ratio", "Cash Ratio", "WAM", "WAL"],
    )

    if calc == "LCR":
        df = sql(
            "SELECT framework,"
            " ROUND(SUM(total_hqla_usd)/1e9,1) AS hqla_bn,"
            " ROUND(SUM(total_outflows_usd)/1e9,1) AS outflows_bn,"
            " ROUND(SUM(total_inflows_capped_usd)/1e9,1) AS inflows_cap_bn,"
            " ROUND(SUM(net_cash_outflows_usd)/1e9,1) AS nco_bn,"
            " ROUND(SUM(total_hqla_usd)/NULLIF(SUM(net_cash_outflows_usd),0)*100,1) AS group_lcr_pct,"
            " ROUND(MAX(execution_seconds),1) AS secs"
            " FROM LIQUIDITY_DEMO.RESULTS.LCR_FRAMEWORK_RESULTS GROUP BY 1 ORDER BY secs"
        )
        metric_col = "GROUP_LCR_PCT"
        metric_label = "LCR %"
        threshold = 100

    elif calc == "NSFR":
        df = sql(
            "SELECT framework,"
            " ROUND(SUM(total_asf_usd)/1e9,1) AS asf_bn,"
            " ROUND(SUM(total_rsf_usd)/1e9,1) AS rsf_bn,"
            " ROUND(SUM(total_asf_usd)/NULLIF(SUM(total_rsf_usd),0)*100,1) AS group_nsfr_pct,"
            " ROUND(MAX(execution_seconds),1) AS secs"
            " FROM LIQUIDITY_DEMO.RESULTS.NSFR_FRAMEWORK_RESULTS GROUP BY 1 ORDER BY secs"
        )
        metric_col = "GROUP_NSFR_PCT"
        metric_label = "NSFR %"
        threshold = 100

    elif calc in ("Current Ratio", "Quick Ratio", "Cash Ratio"):
        col_map = {"Current Ratio": "current_ratio", "Quick Ratio": "quick_ratio", "Cash Ratio": "cash_ratio"}
        c = col_map[calc].upper()
        df = sql(
            f"SELECT framework, ROUND(AVG({c}),3) AS ratio_value,"
            f" ROUND(MAX(execution_seconds),1) AS secs"
            f" FROM LIQUIDITY_DEMO.RESULTS.TRADITIONAL_RATIOS_FRAMEWORK_RESULTS GROUP BY 1 ORDER BY secs"
        )
        metric_col = "RATIO_VALUE"
        metric_label = calc
        threshold = 1.0

    else:  # WAM or WAL
        c = "WAM_YEARS" if calc == "WAM" else "WAL_YEARS"
        df = sql(
            f"SELECT framework, ROUND(AVG({c}),2) AS metric_value,"
            f" ROUND(MAX(execution_seconds),1) AS secs"
            f" FROM LIQUIDITY_DEMO.RESULTS.WAM_WAL_FRAMEWORK_RESULTS GROUP BY 1 ORDER BY secs"
        )
        metric_col = "METRIC_VALUE"
        metric_label = f"{calc} (years)"
        threshold = None

    # Validation check
    if not df.empty:
        values = df[metric_col].tolist()
        all_match = all(abs(v - values[0]) < 0.01 for v in values if v is not None)
        if all_match:
            st.success(f"✅ All {len(df)} frameworks produce identical {metric_label}: **{values[0]}**")
        else:
            st.error(f"⚠️ Results mismatch across frameworks — investigation needed")

        # Bar chart comparison
        import plotly.graph_objects as go
        fig = go.Figure()
        for _, row in df.iterrows():
            fw = row["FRAMEWORK"]
            fig.add_trace(go.Bar(
                x=[fw], y=[row[metric_col]],
                name=fw,
                marker_color=COLORS.get(fw, "#888"),
                text=[f"{row[metric_col]:.1f}"],
                textposition="outside",
            ))
        if threshold:
            fig.add_hline(y=threshold, line_dash="dash", line_color="#DC2626",
                          annotation_text=f"Min: {threshold}",
                          annotation_position="top right")
        fig.update_layout(
            title=f"{metric_label} by Framework",
            showlegend=False, height=350,
            xaxis_title="Framework", yaxis_title=metric_label,
            margin=dict(t=40, b=20),
        )
        st.plotly_chart(fig, use_container_width=True)

        # Detailed table
        st.subheader("Detailed Results")
        st.dataframe(df, use_container_width=True, hide_index=True)

    st.divider()
    st.subheader("Why This Matters for Morgan Stanley")
    st.info(
        "**Code Portability Proof**: If your quants have existing PySpark code, "
        "it runs unchanged on Snowflake via Spark Connect — no rewrite, no data movement. "
        "If they prefer Polars or native Snowpark, they get the same result with different performance characteristics. "
        "The choice of compute framework no longer dictates where the data must live."
    )


# ══════════════════════════════════════════════════════════
# PAGE 3 — SCENARIO ANALYSIS
# ══════════════════════════════════════════════════════════
elif page == "⚠️ Scenario Analysis":
    st.title("What-If Scenario Analysis")
    st.caption("Zero-Copy Clone architecture — instant scenario isolation, zero storage duplication")

    # ── Scenario selector ──────────────────────────────────
    col_sel, col_info = st.columns([1, 2])
    with col_sel:
        scenario_map = {
            "BAU — Production Baseline": "BAU",
            "Rate Shock +300bp":         "RATE_SHOCK_300BP",
            "Basel III Stress":          "BASEL_STRESS",
            "Combined Stress":           "COMBINED_STRESS",
        }
        selected_label = st.selectbox("Select scenario", list(scenario_map.keys()))
        selected_id = scenario_map[selected_label]

    with col_info:
        scen_meta = sql(
            f"SELECT description FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIOS "
            f"WHERE scenario_id = '{selected_id}'"
        )
        if not scen_meta.empty:
            st.info(f"**{selected_label}**\n\n{scen_meta['DESCRIPTION'].iloc[0]}")

    # ── BAU vs Selected comparison ─────────────────────────
    if selected_id != "BAU":
        comp_df = sql(
            f"SELECT b.entity_id, b.currency,"
            f" ROUND(b.total_hqla_usd/1e9,2) AS bau_hqla_bn,"
            f" ROUND(b.lcr_ratio*100,1) AS bau_lcr,"
            f" ROUND(s.total_hqla_usd/1e9,2) AS stress_hqla_bn,"
            f" ROUND(s.lcr_pct,1) AS stress_lcr,"
            f" ROUND(s.lcr_pct - b.lcr_ratio*100, 1) AS change,"
            f" s.lcr_compliant AS still_compliant"
            f" FROM LIQUIDITY_DEMO.GOLD.LCR_INPUTS b"
            f" JOIN LIQUIDITY_DEMO.SCENARIOS.SCENARIO_LCR_RESULTS s"
            f"   ON b.entity_id=s.entity_id AND b.currency=s.currency"
            f" WHERE s.scenario_id='{selected_id}' AND b.net_cash_outflows_usd>0"
            f" ORDER BY change ASC"
        )

        if not comp_df.empty:
            # Summary metrics
            bau_group  = sql("SELECT ROUND(SUM(total_hqla_usd)/NULLIF(SUM(net_cash_outflows_usd),0)*100,1) AS lcr FROM LIQUIDITY_DEMO.GOLD.LCR_INPUTS WHERE net_cash_outflows_usd>0")
            scen_group = sql(f"SELECT ROUND(SUM(total_hqla_usd)/NULLIF(SUM(net_cash_outflows_usd),0)*100,1) AS lcr FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIO_LCR_RESULTS WHERE scenario_id='{selected_id}'")
            bau_lcr  = float(bau_group["LCR"].iloc[0])
            scen_lcr = float(scen_group["LCR"].iloc[0])
            delta    = scen_lcr - bau_lcr

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("BAU LCR",      f"{bau_lcr:.1f}%", "Group consolidated")
            c2.metric("Stress LCR",   f"{scen_lcr:.1f}%", f"{delta:+.1f}pp",
                       delta_color="inverse")
            c3.metric("Entities Non-Compliant",
                       str(comp_df[comp_df["STILL_COMPLIANT"] == False].shape[0]),
                       f"of {comp_df.shape[0]} entity+currency combinations",
                       delta_color="inverse")
            c4.metric("Largest Drop",
                       f"{float(comp_df['CHANGE'].min()):.1f}pp",
                       f"{comp_df.loc[comp_df['CHANGE'].idxmin(), 'ENTITY_ID']}"
                       f" {comp_df.loc[comp_df['CHANGE'].idxmin(), 'CURRENCY']}")

            st.divider()

            # Waterfall-style bar chart
            import plotly.graph_objects as go
            fig = go.Figure()
            labels = comp_df["ENTITY_ID"].astype(str) + " " + comp_df["CURRENCY"].astype(str)
            fig.add_trace(go.Bar(x=labels, y=comp_df["BAU_LCR"], name="BAU LCR",
                                 marker_color="#29B5E8", opacity=0.7))
            fig.add_trace(go.Bar(x=labels, y=comp_df["STRESS_LCR"], name="Stress LCR",
                                 marker_color=comp_df["CHANGE"].apply(
                                     lambda c: "#DC2626" if c < -50 else "#F59E0B" if c < 0 else "#22C55E"
                                 ).tolist()))
            fig.add_hline(y=100, line_dash="dash", line_color="#DC2626",
                          annotation_text="Regulatory minimum",
                          annotation_position="top right")
            fig.update_layout(barmode="group", title="BAU vs Stress LCR by Entity",
                              height=380, xaxis_tickangle=-45,
                              legend=dict(orientation="h", y=1.1))
            st.plotly_chart(fig, use_container_width=True)

            # Detail table
            st.subheader("Entity-level Detail")
            st.dataframe(
                comp_df[["ENTITY_ID","CURRENCY","BAU_LCR","STRESS_LCR","CHANGE","STILL_COMPLIANT"]],
                use_container_width=True, hide_index=True
            )
    else:
        st.info("Select a stress scenario to see the BAU vs stressed comparison.")

    st.divider()
    st.subheader("All Scenario Results")
    all_scen = sql(
        "SELECT scenario_id,"
        " ROUND(SUM(total_hqla_usd)/1e9,1) AS hqla_bn,"
        " ROUND(SUM(net_cash_outflows_usd)/1e9,1) AS nco_bn,"
        " ROUND(SUM(total_hqla_usd)/NULLIF(SUM(net_cash_outflows_usd),0)*100,1) AS lcr_pct"
        " FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIO_LCR_RESULTS GROUP BY 1 ORDER BY lcr_pct DESC"
    )
    st.dataframe(all_scen, use_container_width=True, hide_index=True)

    st.divider()
    with st.expander("🔧 How the Scenario Engine Works"):
        st.markdown("""
**Zero-Copy Clone Architecture**

1. `CALL SCENARIOS.CREATE_SCENARIO('SCENARIO_ID', ...)` — one SQL call
2. Snowflake instantly creates a `SCN_SCENARIO_ID` transient schema
3. All 10 Gold tables are cloned — **zero storage cost** (copy-on-write)
4. Parameter overrides applied via `UPDATE` — only modified rows consume storage
5. LCR recalculated from the cloned tables
6. Compared against BAU (production GOLD schema — never touched)

**vs Databricks**: would need to copy data to Delta Lake, apply overrides, rerun pipeline. 
Minutes of processing, storage duplication, risk of BAU contamination.
        """)


# ══════════════════════════════════════════════════════════
# PAGE 4 — PERFORMANCE BENCHMARKS
# ══════════════════════════════════════════════════════════
elif page == "⏱️ Performance Benchmarks":
    st.title("Framework Performance Benchmarks")
    st.caption("Same calculation. Same data. Different frameworks. Total execution time per run.")

    bench_df = sql(
        "SELECT framework,"
        " ROUND(MAX(CASE WHEN r.src='LCR'    THEN secs END),1) AS lcr_secs,"
        " ROUND(MAX(CASE WHEN r.src='NSFR'   THEN secs END),1) AS nsfr_secs,"
        " ROUND(MAX(CASE WHEN r.src='RATIOS' THEN secs END),1) AS ratios_secs,"
        " ROUND(MAX(CASE WHEN r.src='WAMWAL' THEN secs END),1) AS wamwal_secs"
        " FROM ("
        "   SELECT framework, MAX(execution_seconds) AS secs, 'LCR'    AS src FROM LIQUIDITY_DEMO.RESULTS.LCR_FRAMEWORK_RESULTS GROUP BY 1"
        "   UNION ALL"
        "   SELECT framework, MAX(execution_seconds), 'NSFR'   FROM LIQUIDITY_DEMO.RESULTS.NSFR_FRAMEWORK_RESULTS GROUP BY 1"
        "   UNION ALL"
        "   SELECT framework, MAX(execution_seconds), 'RATIOS' FROM LIQUIDITY_DEMO.RESULTS.TRADITIONAL_RATIOS_FRAMEWORK_RESULTS GROUP BY 1"
        "   UNION ALL"
        "   SELECT framework, MAX(execution_seconds), 'WAMWAL' FROM LIQUIDITY_DEMO.RESULTS.WAM_WAL_FRAMEWORK_RESULTS GROUP BY 1"
        " ) r GROUP BY 1 ORDER BY lcr_secs"
    )

    if not bench_df.empty:
        import plotly.graph_objects as go

        calcs = ["LCR_SECS","NSFR_SECS","RATIOS_SECS","WAMWAL_SECS"]
        labels = ["LCR (30-day)","NSFR (1-year)","Traditional Ratios","WAM / WAL"]

        fig = go.Figure()
        for calc_col, calc_label in zip(calcs, labels):
            fig.add_trace(go.Bar(
                x=bench_df["FRAMEWORK"],
                y=bench_df[calc_col],
                name=calc_label,
                text=bench_df[calc_col],
                texttemplate="%{text:.1f}s",
                textposition="outside",
            ))
        fig.update_layout(
            barmode="group",
            title="Execution Time by Framework and Calculation (seconds)",
            height=420,
            legend=dict(orientation="h", y=1.05),
            xaxis_title="",
            yaxis_title="Seconds",
        )
        st.plotly_chart(fig, use_container_width=True)

        st.subheader("Summary Table")
        st.dataframe(bench_df, use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("Hero Moments by Framework")
        cols = st.columns(5)
        heroes = [
            ("SNOWPARK",    "⚡ Fastest overall", "Native SQL pushdown — no network round trips. Uniquely promotes calcs to scheduled Tasks."),
            ("SCALA_SPARK", "☕ JVM parity",       "Existing Scala Spark code runs unchanged via Snowpark Submit."),
            ("PYSPARK",     "🐍 Spark Connect",    "Existing PySpark code runs via Spark Connect. Zero data movement."),
            ("POLARS",      "🦀 Lazy evaluation",  "Entire transformation graph compiled in 0.01s. Fastest for smaller calcs."),
            ("MODIN",       "🐼 One import line",  "Change `import pandas` to `import modin.pandas`. Existing code runs at scale."),
        ]
        for col, (fw, headline, detail) in zip(cols, heroes):
            with col:
                st.markdown(f"**{headline}**")
                st.caption(f"**{fw}**")
                st.caption(detail)


# ══════════════════════════════════════════════════════════
# PAGE 5 — REGULATORY DASHBOARD
# ══════════════════════════════════════════════════════════
elif page == "📋 Regulatory Dashboard":
    st.title("Regulatory Compliance Dashboard")
    st.caption("LCR · NSFR · Current Ratio · Quick Ratio · Cash Ratio · WAM · WAL")

    # ── Top-line gauges ────────────────────────────────────
    lcr_row = sql(
        "SELECT ROUND(SUM(total_hqla_usd)/NULLIF(SUM(net_cash_outflows_usd),0)*100,1) AS lcr_pct,"
        " ROUND(SUM(total_hqla_usd)/1e9,1) AS hqla_bn,"
        " ROUND(SUM(total_outflows_usd)/1e9,1) AS outflows_bn,"
        " ROUND(SUM(total_inflows_capped_usd)/1e9,1) AS inflows_bn,"
        " ROUND(SUM(net_cash_outflows_usd)/1e9,1) AS nco_bn"
        " FROM LIQUIDITY_DEMO.GOLD.LCR_INPUTS WHERE net_cash_outflows_usd > 0"
    )
    nsfr_row = sql(
        "SELECT ROUND(SUM(total_asf_usd)/NULLIF(SUM(total_rsf_usd),0)*100,1) AS nsfr_pct,"
        " ROUND(SUM(total_asf_usd)/1e9,1) AS asf_bn,"
        " ROUND(SUM(total_rsf_usd)/1e9,1) AS rsf_bn"
        " FROM LIQUIDITY_DEMO.RESULTS.NSFR_FRAMEWORK_RESULTS WHERE framework='SNOWPARK'"
    )

    lcr_pct  = float(lcr_row["LCR_PCT"].iloc[0])
    nsfr_pct = float(nsfr_row["NSFR_PCT"].iloc[0])

    import plotly.graph_objects as go

    def gauge(val, title, min_=0, max_=300, threshold=100, green_from=120):
        color = "#22C55E" if val >= green_from else "#F59E0B" if val >= threshold else "#DC2626"
        fig = go.Figure(go.Indicator(
            mode="gauge+number",
            value=val,
            title={"text": title, "font": {"size": 14}},
            number={"suffix": "%", "font": {"size": 28}},
            gauge={
                "axis":  {"range": [min_, max_], "tickwidth": 1},
                "bar":   {"color": color},
                "steps": [
                    {"range": [0, threshold],    "color": "#FEE2E2"},
                    {"range": [threshold, max_], "color": "#F0FDF4"},
                ],
                "threshold": {
                    "line": {"color": "#DC2626", "width": 3},
                    "thickness": 0.8,
                    "value": threshold,
                },
            },
        ))
        fig.update_layout(height=220, margin=dict(t=30, b=10, l=20, r=20))
        return fig

    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(gauge(lcr_pct, "Liquidity Coverage Ratio (LCR)"), use_container_width=True)
    with c2:
        st.plotly_chart(gauge(nsfr_pct, "Net Stable Funding Ratio (NSFR)"), use_container_width=True)

    st.divider()

    # ── Detailed breakdown ─────────────────────────────────
    col_a, col_b = st.columns(2)

    with col_a:
        st.subheader("LCR Components ($B)")
        lcr_comp = {
            "Total HQLA":          float(lcr_row["HQLA_BN"].iloc[0]),
            "Gross Outflows":      float(lcr_row["OUTFLOWS_BN"].iloc[0]),
            "Inflows (capped)":   -float(lcr_row["INFLOWS_BN"].iloc[0]),
            "Net Cash Outflows":   float(lcr_row["NCO_BN"].iloc[0]),
        }
        import pandas as pd
        comp_df = pd.DataFrame(list(lcr_comp.items()), columns=["Component", "Value ($B)"])
        comp_df["Color"] = ["#29B5E8","#DC2626","#22C55E","#F59E0B"]
        fig3 = go.Figure(go.Bar(
            x=comp_df["Component"], y=comp_df["Value ($B)"],
            marker_color=comp_df["Color"],
            text=comp_df["Value ($B)"].map("{:+.1f}B".format),
            textposition="outside",
        ))
        fig3.add_hline(y=0, line_color="#374151", line_width=1)
        fig3.update_layout(height=300, showlegend=False,
                           margin=dict(t=20,b=20), yaxis_title="$B")
        st.plotly_chart(fig3, use_container_width=True)

    with col_b:
        st.subheader("HQLA by Level (Adjusted)")
        hqla = sql(
            "SELECT hqla_level, hqla_source,"
            " ROUND(SUM(hqla_usd_capped)/1e9,1) AS adj_value_bn,"
            " ROUND(SUM(market_value_usd)/1e9,1) AS face_bn"
            " FROM LIQUIDITY_DEMO.GOLD.HQLA_BY_LEVEL GROUP BY 1,2 ORDER BY 1"
        )
        fig4 = go.Figure()
        for _, row in hqla.iterrows():
            color = {"L1":"#29B5E8","L2A":"#2563EB","L2B":"#7C3AED"}.get(row["HQLA_LEVEL"],"#888")
            fig4.add_trace(go.Bar(
                x=[f"{row['HQLA_LEVEL']}"],
                y=[row["ADJ_VALUE_BN"]],
                name=f"{row['HQLA_LEVEL']} ({row['HQLA_SOURCE']})",
                marker_color=color,
                text=f"${row['ADJ_VALUE_BN']:.1f}B",
                textposition="outside",
            ))
        fig4.update_layout(height=300, barmode="group",
                           showlegend=False, yaxis_title="$B after haircut",
                           margin=dict(t=20,b=20))
        st.plotly_chart(fig4, use_container_width=True)

    st.divider()
    st.subheader("All Regulatory Metrics")
    ratios = sql(
        "SELECT entity_id, currency, current_ratio, quick_ratio, cash_ratio"
        " FROM LIQUIDITY_DEMO.RESULTS.TRADITIONAL_RATIOS_FRAMEWORK_RESULTS"
        " WHERE framework='SNOWPARK' ORDER BY entity_id, currency"
    )
    st.dataframe(ratios, use_container_width=True, hide_index=True)

# ══════════════════════════════════════════════════════════
# PAGE 6 — SNOWFLAKE INTELLIGENCE (CORTEX ANALYST)
# ══════════════════════════════════════════════════════════
elif page == "🤖 Ask Liquidity":
    import json

    SEMANTIC_VIEW = "LIQUIDITY_DEMO.RESULTS.LIQUIDITY_ANALYTICS"

    st.title("🤖 Ask Liquidity")
    st.caption("Natural language analytics powered by Cortex Analyst")

    SUGGESTED_QUESTIONS = [
        "Are we compliant with both LCR and NSFR?",
        "What is the current group LCR?",
        "What is the current NSFR?",
        "Which entity has the lowest LCR?",
        "Compare LCR across all scenarios",
        "Show me the impact of the Basel Stress scenario on LCR",
        "How do all 5 frameworks compare on LCR results?",
        "What is our HQLA composition by level?",
        "What are the top 5 outflow categories?",
        "What is the WAM and WAL of the securities portfolio?",
    ]

    col_left, col_right = st.columns([3, 1])
    with col_right:
        st.markdown("**💡 Suggested questions**")
        clicked = None
        for i, q in enumerate(SUGGESTED_QUESTIONS):
            if st.button(q, use_container_width=True, key=f"sq_{i}"):
                clicked = q

    with col_left:
        if "intelligence_history" not in st.session_state:
            st.session_state.intelligence_history = []

        user_input = st.chat_input("Ask a question about liquidity metrics…")
        if clicked:
            user_input = clicked

        for msg in st.session_state.intelligence_history:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])
                if msg.get("sql"):
                    with st.expander("View generated SQL"):
                        st.code(msg["sql"], language="sql")
                if msg.get("dataframe") is not None:
                    st.dataframe(msg["dataframe"], use_container_width=True, hide_index=True)

        if user_input:
            st.session_state.intelligence_history.append({"role": "user", "content": user_input})
            with st.chat_message("user"):
                st.markdown(user_input)

            with st.chat_message("assistant"):
                with st.spinner("Thinking…"):
                    try:
                        import _snowflake
                        history_msgs = [
                            {
                                "role": "analyst" if m["role"] == "assistant" else m["role"],
                                "content": [{"type": "text", "text": m["content"]}]
                            }
                            for m in st.session_state.intelligence_history
                        ]
                        payload = {"messages": history_msgs, "semantic_view": SEMANTIC_VIEW}
                        resp = _snowflake.send_snow_api_request(
                            "POST",
                            "/api/v2/cortex/analyst/message",
                            {},
                            {},
                            payload,
                            {},
                            30000,
                        )
                        if resp.get("status") != 200:
                            raise RuntimeError(resp.get("content", "Unknown error"))
                        data = json.loads(resp["content"])

                        generated_sql = None
                        reply_text = ""
                        for item in data.get("message", {}).get("content", []):
                            if item.get("type") == "text":
                                reply_text += item.get("text", "")
                            elif item.get("type") == "sql":
                                generated_sql = item.get("statement", "")

                        st.markdown(reply_text or "_No text response_")

                        result_df = None
                        if generated_sql:
                            with st.expander("View generated SQL"):
                                st.code(generated_sql, language="sql")
                            try:
                                result_df = session.sql(generated_sql).to_pandas()
                                st.dataframe(result_df, use_container_width=True, hide_index=True)
                            except Exception as exec_err:
                                st.warning(f"Could not execute SQL: {exec_err}")

                        st.session_state.intelligence_history.append({
                            "role": "assistant",
                            "content": reply_text,
                            "sql": generated_sql,
                            "dataframe": result_df,
                        })
                    except Exception as e:
                        err_msg = f"⚠️ Error: {e}"
                        st.error(err_msg)
                        st.session_state.intelligence_history.append({
                            "role": "assistant", "content": err_msg
                        })

        if st.session_state.intelligence_history:
            if st.button("🗑️ Clear conversation", key="clear_chat"):
                st.session_state.intelligence_history = []
                st.rerun()
