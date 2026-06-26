"""Calibrate Bronze data to target LCR ~130%, NSFR ~115%."""
import pandas as pd
from pathlib import Path
from datetime import date, timedelta

BRONZE = Path("data/bronze")
SNAP   = date(2026, 6, 17)

print("Calibrating Bronze data...")

# 1. Wholesale funding: reduce by 70%
uwf = pd.read_csv(BRONZE / "unsecured_wholesale_funding.csv")
uwf["amount"] = uwf["amount"] * 0.30
uwf.to_csv(BRONZE / "unsecured_wholesale_funding.csv", index=False)
print(f"  Wholesale funding scaled. Total: ${uwf['amount'].sum()/1e9:.1f}B")

# 2. Repos: reduce notionals by 60%
repos = pd.read_csv(BRONZE / "repos.csv")
repos["notional"] = repos["notional"] * 0.40
repos.to_csv(BRONZE / "repos.csv", index=False)
print(f"  Repo notionals scaled.   Total: ${repos['notional'].sum()/1e9:.1f}B")

# 3. Interbank deposits: reduce by 50%
ibd = pd.read_csv(BRONZE / "interbank_deposits.csv")
ibd["amount"] = ibd["amount"] * 0.50
ibd.to_csv(BRONZE / "interbank_deposits.csv", index=False)
print(f"  Interbank deps scaled.   Total: ${ibd['amount'].sum()/1e9:.1f}B")

# 4. Nostro balances: scale up 3x
nostro = pd.read_csv(BRONZE / "nostro_balances.csv")
nostro["balance_usd"] = nostro["balance_usd"] * 3.0
nostro["balance"]     = nostro["balance"]     * 3.0
nostro.to_csv(BRONZE / "nostro_balances.csv", index=False)
print(f"  Nostro balances scaled.  Total: ${nostro['balance_usd'].sum()/1e9:.1f}B")

# 5. L1 securities: scale up market values 2x
sec = pd.read_csv(BRONZE / "securities_inventory.csv")
ac  = pd.read_csv(BRONZE / "asset_classifications.csv").set_index("instrument_id")
merged = sec.join(ac[["hqla_level"]], on="instrument_id")
l1_mask = merged["hqla_level"] == "L1"
sec.loc[l1_mask, "market_value"] = sec.loc[l1_mask, "market_value"] * 2.0
sec.loc[l1_mask, "face_value"]   = sec.loc[l1_mask, "face_value"]   * 2.0
sec.to_csv(BRONZE / "securities_inventory.csv", index=False)
print(f"  L1 securities scaled.    L1 MV: ${sec.loc[l1_mask,'market_value'].sum()/1e9:.1f}B")

# Recheck
nostro_total = nostro["balance_usd"].sum()
sec2    = pd.read_csv(BRONZE / "securities_inventory.csv")
merged2 = sec2.join(ac[["haircut_pct","hqla_level"]], on="instrument_id")
merged2["adj"] = merged2["market_value"] * (1 - merged2["haircut_pct"].fillna(1))
hqla_free = merged2[(merged2["encumbrance_flag"]==False) & (merged2["hqla_level"].notna())]
total_hqla = nostro_total + hqla_free["adj"].sum()

uwf2      = pd.read_csv(BRONZE / "unsecured_wholesale_funding.csv")
short_wf  = uwf2[pd.to_datetime(uwf2["maturity_date"]) <= pd.Timestamp(SNAP + timedelta(days=30))]
whl_out   = short_wf["amount"].sum() * 0.60
repos2    = pd.read_csv(BRONZE / "repos.csv")
repo_out  = repos2[repos2["direction"]=="REPO"]["notional"].sum() * 0.20
retail_out= pd.read_csv(BRONZE / "retail_deposits.csv")["amount"].sum() * 0.07
sme_out   = pd.read_csv(BRONZE / "sme_deposits.csv")["amount"].sum() * 0.15
total_out = retail_out + sme_out + whl_out + repo_out + 8e9

rev_in   = repos2[repos2["direction"]=="REVERSE_REPO"]["notional"].sum() * 0.90
loans    = pd.read_csv(BRONZE / "loans_portfolio.csv")
loan_in  = loans[loans["performing_flag"]==True]["amount_local"].sum() * 0.02
total_in = min(rev_in + loan_in, total_out * 0.75)
net_out  = total_out - total_in
lcr      = total_hqla / net_out * 100

eq   = pd.read_csv(BRONZE / "equity_capital.csv")["amount"].sum()
asf  = eq + pd.read_csv(BRONZE / "retail_deposits.csv")["amount"].sum() * 0.90
rsf  = loans["amount_local"].sum() * 0.65 + hqla_free["adj"].sum() * 0.05
nsfr = asf / rsf * 100

print()
print("=" * 40)
print(f"  HQLA:         ${total_hqla/1e9:.1f}B")
print(f"  Net outflows: ${net_out/1e9:.1f}B")
print(f"  LCR:          {lcr:.0f}%")
print(f"  NSFR:         {nsfr:.0f}%")
print("=" * 40)
if lcr >= 100:
    print("  LCR COMPLIANT ✓")
else:
    print("  WARNING: LCR below 100%")
