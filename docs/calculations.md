# Basel III Regulatory Calculations Reference

This document defines the exact regulatory formulas implemented across all 5
compute frameworks. All frameworks must produce results identical to 1 decimal place.

---

## 1. Liquidity Coverage Ratio (LCR)

**Regulatory basis**: Basel III — BCBS 238 (2013), updated BCBS 271 (2014)
**Horizon**: 30 calendar days
**Minimum**: 100%

### Formula

```
LCR = Total HQLA / Net Cash Outflows (30-day)   ≥ 100%

where:

  Total HQLA = L1 + L2A_adjusted + L2B_adjusted

  L1_HQLA       = Market Value × 1.00   (no haircut)
  L2A_HQLA      = Market Value × 0.85   (15% haircut)
  L2B_HQLA      = Market Value × 0.50   (50% haircut)

  L2 Concentration Caps:
    (L2A + L2B) ≤ 40% of Total HQLA
    L2B         ≤ 15% of Total HQLA

  Net Cash Outflows = Total Outflows − min(Total Inflows, 75% × Total Outflows)

  Total Outflows = Σ (Gross Liability × Run-off Rate)
  Total Inflows  = Σ (Gross Receivable × Inflow Rate)   [capped at 75% of outflows]
```

### Run-off Rates (Outflows)

| Category | Run-off Rate |
|----------|-------------|
| Retail stable deposits (insured) | 3% |
| Retail unstable deposits (uninsured) | 10% |
| SME operational deposits | 5% |
| SME non-operational deposits | 25% |
| Wholesale operational deposits | 25% |
| Wholesale non-operational (bank) | 100% |
| Wholesale non-operational (corporate) | 100% |
| Repos secured by L1 HQLA | 0% |
| Repos secured by L2A HQLA | 15% |
| Repos secured by L2B HQLA | 25% |
| Repos secured by non-HQLA | 100% |
| Committed credit facilities (bank) | 40% |
| Committed credit facilities (corporate) | 10% |
| Derivative cash outflows | 100% |

### Inflow Rates

| Category | Inflow Rate |
|----------|------------|
| Reverse repos (L1 HQLA collateral) | 0% |
| Reverse repos (other collateral) | 100% |
| Performing retail loans | 50% |
| Performing corporate loans | 50% |
| Performing interbank loans | 100% |
| Derivative cash inflows | 100% |

---

## 2. Net Stable Funding Ratio (NSFR)

**Regulatory basis**: Basel III — BCBS 295 (2014)
**Horizon**: 1 year
**Minimum**: 100%

### Formula

```
NSFR = Available Stable Funding (ASF) / Required Stable Funding (RSF)   ≥ 100%
```

### ASF Factors (Funding Stability)

| Funding Category | ASF Factor |
|-----------------|-----------|
| Tier 1 / AT1 Capital | 100% |
| Tier 2 Capital (> 1yr remaining) | 100% |
| Stable retail deposits (> 1yr) | 95% |
| Stable retail deposits (< 1yr) | 90% |
| Unstable retail deposits | 80% |
| Wholesale operational deposits | 50% |
| Wholesale funding (> 1yr) | 100% |
| Wholesale funding (< 6 months) | 0% |
| Wholesale funding (6m–1yr) | 50% |

### RSF Factors (Funding Requirement)

| Asset Category | RSF Factor |
|---------------|-----------|
| L1 HQLA (cash, central bank reserves) | 0% |
| L1 HQLA (sovereign bonds) | 5% |
| L2A HQLA | 15% |
| L2B HQLA | 50% |
| Performing retail mortgages (< 1yr) | 50% |
| Performing retail mortgages (> 1yr) | 65% |
| Corporate loans (< 1yr) | 50% |
| Corporate loans (> 1yr) | 65% |
| Non-performing loans | 100% |
| Other assets | 100% |

---

## 3. Traditional Ratios

### Current Ratio

```
Current Ratio = Current Assets / Current Liabilities

Current Assets     = Cash + Short-term Securities + Receivables < 1yr + Prepaid
Current Liabilities = Deposits < 1yr + Short-term Borrowings + Payables < 1yr
```

### Quick Ratio (Acid-Test)

```
Quick Ratio = (Cash + Marketable Securities + Receivables) / Current Liabilities
```

Excludes inventory and prepaid expenses — more conservative than Current Ratio.

### Cash Ratio

```
Cash Ratio = (Cash + Cash Equivalents) / Current Liabilities
```

Most conservative — only immediately available cash.

---

## 4. Weighted Average Maturity (WAM) and Weighted Average Life (WAL)

### WAM

```
WAM = Σ(Market Value_i × Years_to_Maturity_i) / Σ(Market Value_i)
```

Measures average time until the interest rate resets (or bond matures for fixed-rate).
Lower WAM = lower interest rate duration risk.

### WAL

```
WAL = Σ(Market Value_i × Years_to_Principal_Return_i) / Σ(Market Value_i)

  For bullet bonds:    Years_to_Principal_Return = Years_to_Maturity
  For callable bonds:  Years_to_Principal_Return = Expected call date
  For RMBS:            Years_to_Principal_Return = Adjusted for CPR prepayment speed
```

Measures average time until principal is returned. For amortising securities
(mortgages, ABS), WAL < WAM because principal is returned gradually.

---

## 5. Verification: Framework Parity Check

All 5 frameworks must agree to 1 decimal place. The integration tests
(`tests/integration/test_pipeline.py::TestFrameworkParity`) enforce this.

Current results (BAU):

| Framework | Group LCR % | Group NSFR % |
|-----------|------------|-------------|
| PYSPARK | 189.4 | 160.4 |
| SCALA_SPARK | 189.4 | 160.4 |
| POLARS | 189.4 | 160.4 |
| MODIN | 189.4 | 160.4 |
| SNOWPARK | 189.4 | 160.4 |
