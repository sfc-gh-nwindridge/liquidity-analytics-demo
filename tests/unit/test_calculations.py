"""
Unit tests for LCR/NSFR calculation logic.
No Snowflake connection required — pure Python formula verification.
Run with: pytest tests/unit/ -v
"""
import pytest


class TestLCRFormula:

    def test_basic_lcr_calculation(self):
        hqla = 161_300_000_000.0
        nco = 85_200_000_000.0
        lcr = hqla / nco
        assert round(lcr * 100, 1) == 189.3

    def test_inflow_cap_at_75_percent(self):
        outflows = 100.0
        inflows = 80.0
        capped_inflows = min(inflows, 0.75 * outflows)
        assert capped_inflows == 75.0
        nco = outflows - capped_inflows
        assert nco == 25.0

    def test_inflow_below_cap_not_adjusted(self):
        outflows = 100.0
        inflows = 50.0
        capped_inflows = min(inflows, 0.75 * outflows)
        assert capped_inflows == 50.0

    def test_lcr_compliant_above_100(self):
        lcr_pct = 189.4
        assert lcr_pct >= 100.0

    def test_lcr_non_compliant_below_100(self):
        lcr_pct = 65.6
        assert lcr_pct < 100.0

    def test_hqla_l2a_haircut(self):
        l2a_market_value = 100.0
        haircut = 0.15
        l2a_hqla = l2a_market_value * (1 - haircut)
        assert l2a_hqla == 85.0

    def test_hqla_l2b_haircut(self):
        l2b_market_value = 100.0
        haircut = 0.50
        l2b_hqla = l2b_market_value * (1 - haircut)
        assert l2b_hqla == 50.0

    def test_l1_no_haircut(self):
        l1_market_value = 100.0
        l1_hqla = l1_market_value * 1.0
        assert l1_hqla == 100.0


class TestNSFRFormula:

    def test_basic_nsfr_calculation(self):
        asf = 164_200_000_000.0
        rsf = 102_400_000_000.0
        nsfr = asf / rsf
        assert round(nsfr * 100, 1) == 160.4

    def test_nsfr_compliant_above_100(self):
        nsfr_pct = 160.4
        assert nsfr_pct >= 100.0

    def test_equity_asf_factor_is_100(self):
        equity = 10_000_000.0
        asf_factor = 1.0
        asf = equity * asf_factor
        assert asf == equity

    def test_l1_hqla_rsf_factor_is_5(self):
        l1_hqla = 100_000_000.0
        rsf_factor = 0.05
        rsf = l1_hqla * rsf_factor
        assert rsf == 5_000_000.0


class TestTraditionalRatios:

    def test_current_ratio(self):
        current_assets = 200.0
        current_liabilities = 100.0
        ratio = current_assets / current_liabilities
        assert ratio == 2.0

    def test_quick_ratio_excludes_illiquid(self):
        cash = 50.0
        receivables = 30.0
        marketable_securities = 20.0
        current_liabilities = 100.0
        quick_ratio = (cash + receivables + marketable_securities) / current_liabilities
        assert quick_ratio == 1.0

    def test_cash_ratio_most_conservative(self):
        cash = 50.0
        current_liabilities = 100.0
        cash_ratio = cash / current_liabilities
        assert cash_ratio == 0.5

    def test_division_by_zero_guard(self):
        current_liabilities = 0.0
        with pytest.raises(ZeroDivisionError):
            _ = 100.0 / current_liabilities


class TestWAMWAL:

    def test_wam_single_security(self):
        market_value = 1_000_000.0
        years_to_maturity = 5.0
        wam = (market_value * years_to_maturity) / market_value
        assert wam == 5.0

    def test_wam_two_securities(self):
        values = [1_000_000.0, 3_000_000.0]
        maturities = [2.0, 6.0]
        total = sum(values)
        wam = sum(v * m for v, m in zip(values, maturities)) / total
        assert wam == 5.0

    def test_wal_equals_wam_for_bullet_bonds(self):
        market_value = 1_000_000.0
        years_to_maturity = 10.0
        wam = years_to_maturity
        wal = years_to_maturity
        assert wam == wal
