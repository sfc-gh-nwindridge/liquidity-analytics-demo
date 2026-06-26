"""
Integration tests for end-to-end pipeline correctness.
Requires a live Snowflake connection: SNOWFLAKE_CONNECTION_NAME=demo_nwindridge
Run with: pytest tests/integration/ -v
"""
import os
import pytest
import snowflake.connector


@pytest.fixture(scope="module")
def conn():
    c = snowflake.connector.connect(
        connection_name=os.getenv("SNOWFLAKE_CONNECTION_NAME", "demo_nwindridge")
    )
    yield c
    c.close()


@pytest.fixture(scope="module")
def cur(conn):
    c = conn.cursor()
    yield c
    c.close()


class TestFrameworkParity:
    """All 5 frameworks must produce identical LCR results."""

    def test_all_frameworks_present(self, cur):
        cur.execute(
            "SELECT DISTINCT framework FROM LIQUIDITY_DEMO.RESULTS.LCR_FRAMEWORK_RESULTS"
        )
        frameworks = {row[0] for row in cur.fetchall()}
        assert frameworks == {"PYSPARK", "SCALA_SPARK", "POLARS", "MODIN", "SNOWPARK"}

    def test_all_frameworks_identical_group_lcr(self, cur):
        cur.execute("""
            SELECT framework,
                   ROUND(SUM(total_hqla_usd) / NULLIF(SUM(net_cash_outflows_usd), 0) * 100, 1) AS lcr_pct
            FROM LIQUIDITY_DEMO.RESULTS.LCR_FRAMEWORK_RESULTS
            GROUP BY 1
        """)
        results = {row[0]: row[1] for row in cur.fetchall()}
        values = list(results.values())
        assert len(set(values)) == 1, f"Framework LCR mismatch: {results}"

    def test_group_lcr_is_compliant(self, cur):
        cur.execute("""
            SELECT ROUND(SUM(total_hqla_usd) / NULLIF(SUM(net_cash_outflows_usd), 0) * 100, 1)
            FROM LIQUIDITY_DEMO.RESULTS.LCR_FRAMEWORK_RESULTS
            WHERE framework = 'SNOWPARK'
        """)
        lcr_pct = cur.fetchone()[0]
        assert lcr_pct >= 100.0, f"Group LCR {lcr_pct}% is below 100% minimum"

    def test_all_frameworks_identical_group_nsfr(self, cur):
        cur.execute("""
            SELECT framework,
                   ROUND(SUM(total_asf_usd) / NULLIF(SUM(total_rsf_usd), 0) * 100, 1) AS nsfr_pct
            FROM LIQUIDITY_DEMO.RESULTS.NSFR_FRAMEWORK_RESULTS
            GROUP BY 1
        """)
        results = {row[0]: row[1] for row in cur.fetchall()}
        values = list(results.values())
        assert len(set(values)) == 1, f"Framework NSFR mismatch: {results}"

    def test_group_nsfr_is_compliant(self, cur):
        cur.execute("""
            SELECT ROUND(SUM(total_asf_usd) / NULLIF(SUM(total_rsf_usd), 0) * 100, 1)
            FROM LIQUIDITY_DEMO.RESULTS.NSFR_FRAMEWORK_RESULTS
            WHERE framework = 'SNOWPARK'
        """)
        nsfr_pct = cur.fetchone()[0]
        assert nsfr_pct >= 100.0, f"Group NSFR {nsfr_pct}% is below 100% minimum"


class TestScenarioEngine:
    """Scenario engine creates isolated schemas and produces plausible results."""

    def test_all_scenarios_present(self, cur):
        cur.execute(
            "SELECT DISTINCT scenario_id FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIO_LCR_RESULTS"
        )
        scenarios = {row[0] for row in cur.fetchall()}
        assert {"BAU", "BASEL_STRESS", "RATE_SHOCK_300BP", "COMBINED_STRESS"} <= scenarios

    def test_bau_matches_results_table(self, cur):
        cur.execute("""
            SELECT ROUND(SUM(total_hqla_usd) / NULLIF(SUM(net_cash_outflows_usd), 0) * 100, 1)
            FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIO_LCR_RESULTS
            WHERE scenario_id = 'BAU'
        """)
        bau_lcr = cur.fetchone()[0]
        cur.execute("""
            SELECT ROUND(SUM(total_hqla_usd) / NULLIF(SUM(net_cash_outflows_usd), 0) * 100, 1)
            FROM LIQUIDITY_DEMO.RESULTS.LCR_FRAMEWORK_RESULTS
            WHERE framework = 'SNOWPARK'
        """)
        results_lcr = cur.fetchone()[0]
        assert bau_lcr == results_lcr, f"BAU scenario {bau_lcr}% != RESULTS {results_lcr}%"

    def test_stress_scenarios_lower_than_bau(self, cur):
        cur.execute("""
            SELECT scenario_id,
                   SUM(total_hqla_usd) / NULLIF(SUM(net_cash_outflows_usd), 0) AS lcr
            FROM LIQUIDITY_DEMO.SCENARIOS.SCENARIO_LCR_RESULTS
            GROUP BY 1
        """)
        results = {row[0]: row[1] for row in cur.fetchall()}
        bau_lcr = results["BAU"]
        for scenario in ["BASEL_STRESS", "RATE_SHOCK_300BP", "COMBINED_STRESS"]:
            assert results[scenario] < bau_lcr, (
                f"{scenario} LCR {results[scenario]:.2f} should be < BAU {bau_lcr:.2f}"
            )


class TestMedallionArchitecture:
    """Verify Bronze → Silver → Gold pipeline has data at each layer."""

    def test_bronze_tables_populated(self, cur):
        cur.execute(
            "SELECT COUNT(*) FROM LIQUIDITY_DEMO.BRONZE.SECURITIES_INVENTORY"
        )
        count = cur.fetchone()[0]
        assert count > 0, "BRONZE.SECURITIES_INVENTORY is empty"

    def test_silver_dynamic_tables_populated(self, cur):
        cur.execute("SELECT COUNT(*) FROM LIQUIDITY_DEMO.SILVER.ENRICHED_SECURITIES")
        count = cur.fetchone()[0]
        assert count > 0, "SILVER.ENRICHED_SECURITIES is empty"

    def test_gold_hqla_by_level_has_three_tiers(self, cur):
        cur.execute(
            "SELECT DISTINCT hqla_level FROM LIQUIDITY_DEMO.GOLD.HQLA_BY_LEVEL ORDER BY 1"
        )
        levels = [row[0] for row in cur.fetchall()]
        assert levels == ["L1", "L2A", "L2B"]

    def test_results_tables_have_five_frameworks(self, cur):
        for table in [
            "LCR_FRAMEWORK_RESULTS",
            "NSFR_FRAMEWORK_RESULTS",
            "TRADITIONAL_RATIOS_FRAMEWORK_RESULTS",
            "WAM_WAL_FRAMEWORK_RESULTS",
        ]:
            cur.execute(
                f"SELECT COUNT(DISTINCT framework) FROM LIQUIDITY_DEMO.RESULTS.{table}"
            )
            count = cur.fetchone()[0]
            assert count == 5, f"{table} has {count} frameworks, expected 5"


class TestSemanticView:
    """Cortex Analyst semantic view exists and covers expected tables."""

    def test_semantic_view_exists(self, cur):
        cur.execute(
            "SHOW SEMANTIC VIEWS LIKE 'LIQUIDITY_ANALYTICS' IN SCHEMA LIQUIDITY_DEMO.RESULTS"
        )
        rows = cur.fetchall()
        assert len(rows) == 1, "LIQUIDITY_ANALYTICS semantic view not found"
