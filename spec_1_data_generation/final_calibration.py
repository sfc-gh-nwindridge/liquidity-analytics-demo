"""
Final calibration pass.
Target balance sheet proportions (Morgan Stanley scale):
  HQLA:            ~$180B
  Net outflows:    ~$138B  => LCR ~130%
  NSFR:            ~115%
"""
import pandas as pd
from pathlib import Path
from datetime import date, timedelta

BRONZE = Path("data/bronze")
SNAP   = date(2026, 6, 17)

ac = pd.read_csv(BRONZE / "asset_classifications.csv").set_index("instrument_id")

def calc_ratios():
    nostro   = pd.read_csv(BRONZE / "nostro_balances.csv")["balance_usd"].sum()
    sec      = pd.read_csv(BRONZE / "securities_inventory.csv")
    merged   = sec.join(ac[["haircut_pct","hqla_level"]], on="instrument_id")
    merged["adj"] = merged["market_value"] * (1 - merged["haircut_pct"].fillna(1))
    hqla_free = merged[(merged["encumbrance_flag"]==False) & (merged["hqla_level"].notna())]
    total_hqla = nostro + hqla_free["adj"].sum()

    uwf       = pd.read_csv(BRONZE / "unsecured_wholesale_funding.csv")
    short_wf  = uwf[pd.to_datetime(uwf["maturity_date"]) <= pd.Timestamp(SNAP + timedelta(days=30))]
    whl_out   = short_wf["amount"].sum() * 0.60
    repos     = pd.read_csv(BRONZE / "repos.csv")
    repo_out  = repos[repos["direction"]=="REPO"]["notional"].sum() * 0.20
    rev_in    = repos[repos["direction"]=="REVERSE_REPO"]["notional"].sum() * 0.85
    ibd       = pd.read_csv(BRONZE / "interbank_deposits.csv")
    ibd_taken = ibd[ibd["direction"]=="TAKEN"]["amount"].sum()
    ibd_plac  = ibd[ibd["direction"]=="PLACED"]["amount"].sum()
    ibd_out   = ibd_taken * 0.80
    ibd_in    = ibd_plac  * 0.80

    retail_out= pd.read_csv(BRONZE / "retail_deposits.csv")["amount"].sum() * 0.07
    sme_out   = pd.read_csv(BRONZE / "sme_deposits.csv")["amount"].sum() * 0.15
    deriv_out = pd.read_csv(BRONZE / "derivative_collateral_calls.csv")["amount"].sum() * 0.15
    total_out = retail_out + sme_out + whl_out + repo_out + ibd_out + deriv_out + 5e9
    total_in_raw = rev_in + ibd_in + \
                   pd.read_csv(BRONZE/"loans_portfolio.csv")[
                       pd.read_csv(BRONZE/"loans_portfolio.csv")["performing_flag"]==True
                   ]["amount_local"].sum() * 0.02
    total_in  = min(total_in_raw, total_out * 0.75)
    net_out   = total_out - total_in
    lcr       = total_hqla / net_out * 100 if net_out > 0 else 9999

    eq   = pd.read_csv(BRONZE / "equity_capital.csv")["amount"].sum()
    ret  = pd.read_csv(BRONZE / "retail_deposits.csv")["amount"].sum()
    loans= pd.read_csv(BRONZE / "loans_portfolio.csv")["amount_local"].sum()
    asf  = eq + ret * 0.90 + uwf[uwf["maturity_date"] > str(SNAP + timedelta(days=365))]["amount"].sum() * 1.00
    rsf  = loans * 0.65 + hqla_free["adj"].sum() * 0.05 + \
           repos[repos["direction"]=="REVERSE_REPO"]["notional"].sum() * 0.10
    nsfr = asf / rsf * 100 if rsf > 0 else 9999
    return total_hqla, total_out, total_in, net_out, lcr, nsfr

print("Current state:")
h, to, ti, no, lcr, nsfr = calc_ratios()
print(f"  HQLA={h/1e9:.0f}B  out={to/1e9:.0f}B  in={ti/1e9:.0f}B  NCO={no/1e9:.0f}B  LCR={lcr:.0f}%  NSFR={nsfr:.0f}%")

# ── Scale securities inventory DOWN to target HQLA ──────────────────────────
# Target: nostro ~$25B, securities HQLA ~$155B => total HQLA ~$180B
# Current nostro: $127.6B => scale by 0.196
# Current securities HQLA: $272.9B => scale by 0.568

print("\nScaling assets to target HQLA ~$180B...")

nostro = pd.read_csv(BRONZE / "nostro_balances.csv")
nostro["balance_usd"] = nostro["balance_usd"] * 0.196
nostro["balance"]     = nostro["balance"]     * 0.196
nostro.to_csv(BRONZE / "nostro_balances.csv", index=False)

sec = pd.read_csv(BRONZE / "securities_inventory.csv")
sec["market_value"] = sec["market_value"] * 0.568
sec["face_value"]   = sec["face_value"]   * 0.568
sec.to_csv(BRONZE / "securities_inventory.csv", index=False)

# ── Scale repos DOWN so they don't dominate ──────────────────────────────────
# Target: total repos ~$200B (realistic large IB),  was $1116B
# Scale by 0.179
print("Scaling repos to ~$200B total...")
repos = pd.read_csv(BRONZE / "repos.csv")
repos["notional"] = repos["notional"] * 0.179
repos.to_csv(BRONZE / "repos.csv", index=False)

# ── Restore wholesale funding to 55% of original ────────────────────────────
# Was reduced to 30% in calibrate_lcr.py. Restore to 55% of original (= x1.83)
print("Restoring wholesale funding to 55% of original...")
uwf = pd.read_csv(BRONZE / "unsecured_wholesale_funding.csv")
uwf["amount"] = uwf["amount"] * 1.83
uwf.to_csv(BRONZE / "unsecured_wholesale_funding.csv", index=False)

# ── Restore interbank deposits partially ────────────────────────────────────
ibd = pd.read_csv(BRONZE / "interbank_deposits.csv")
ibd["amount"] = ibd["amount"] * 1.50
ibd.to_csv(BRONZE / "interbank_deposits.csv", index=False)

print("\nAfter calibration:")
h, to, ti, no, lcr, nsfr = calc_ratios()
print(f"  HQLA       = ${h/1e9:.1f}B")
print(f"  Outflows   = ${to/1e9:.1f}B")
print(f"  Inflows    = ${ti/1e9:.1f}B  (capped at 75% of outflows)")
print(f"  NCO        = ${no/1e9:.1f}B")
print(f"  LCR        = {lcr:.0f}%")
print(f"  NSFR       = {nsfr:.0f}%")

# Fine-tune: if LCR too high/low, nudge wholesale up/down
if lcr > 200:
    factor = lcr / 160
    print(f"\nLCR too high ({lcr:.0f}%). Increasing wholesale by x{factor:.2f}...")
    uwf = pd.read_csv(BRONZE / "unsecured_wholesale_funding.csv")
    uwf["amount"] = uwf["amount"] * factor
    uwf.to_csv(BRONZE / "unsecured_wholesale_funding.csv", index=False)
    h, to, ti, no, lcr, nsfr = calc_ratios()
    print(f"  => LCR = {lcr:.0f}%")

if lcr < 115:
    factor = 115 / lcr
    print(f"\nLCR too low ({lcr:.0f}%). Reducing wholesale by x{1/factor:.2f}...")
    uwf = pd.read_csv(BRONZE / "unsecured_wholesale_funding.csv")
    uwf["amount"] = uwf["amount"] / factor
    uwf.to_csv(BRONZE / "unsecured_wholesale_funding.csv", index=False)
    h, to, ti, no, lcr, nsfr = calc_ratios()
    print(f"  => LCR = {lcr:.0f}%")

print("\n" + "="*55)
print(f"  FINAL LCR:  {lcr:.0f}%  ({'COMPLIANT ✓' if lcr>=100 else 'WARNING: BELOW 100%'})")
print(f"  FINAL NSFR: {nsfr:.0f}%  ({'COMPLIANT ✓' if nsfr>=100 else 'WARNING: BELOW 100%'})")
print("="*55)
