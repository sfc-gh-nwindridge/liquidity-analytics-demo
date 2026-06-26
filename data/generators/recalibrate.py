"""Recalibrate: revert HQLA over-scaling, find the right balance."""
import pandas as pd
from pathlib import Path
from datetime import date, timedelta

BRONZE = Path("data/bronze")
SNAP   = date(2026, 6, 17)

# Revert the HQLA scalings applied in calibrate_lcr.py
print("Reverting HQLA over-scaling...")

# Revert nostro (was multiplied x3 — divide back)
nostro = pd.read_csv(BRONZE / "nostro_balances.csv")
nostro["balance_usd"] = nostro["balance_usd"] / 3.0
nostro["balance"]     = nostro["balance"]     / 3.0
nostro.to_csv(BRONZE / "nostro_balances.csv", index=False)
print(f"  Nostro reverted.   Total: ${nostro['balance_usd'].sum()/1e9:.1f}B")

# Revert L1 securities (was multiplied x2 — divide back)
sec = pd.read_csv(BRONZE / "securities_inventory.csv")
ac  = pd.read_csv(BRONZE / "asset_classifications.csv").set_index("instrument_id")
merged = sec.join(ac[["hqla_level"]], on="instrument_id")
l1_mask = merged["hqla_level"] == "L1"
sec.loc[l1_mask, "market_value"] = sec.loc[l1_mask, "market_value"] / 2.0
sec.loc[l1_mask, "face_value"]   = sec.loc[l1_mask, "face_value"]   / 2.0
sec.to_csv(BRONZE / "securities_inventory.csv", index=False)
print(f"  L1 securities reverted. L1 MV: ${sec.loc[l1_mask,'market_value'].sum()/1e9:.1f}B")

# Now recalculate LCR/NSFR with only the outflow reductions in place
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
print("=" * 50)
print(f"  Nostro cash (L1):        ${nostro_total/1e9:.1f}B")
print(f"  Securities HQLA:         ${hqla_free['adj'].sum()/1e9:.1f}B")
print(f"  Total HQLA:              ${total_hqla/1e9:.1f}B")
print(f"  Retail outflows:         ${retail_out/1e9:.1f}B")
print(f"  SME outflows:            ${sme_out/1e9:.1f}B")
print(f"  Wholesale outflows:      ${whl_out/1e9:.1f}B")
print(f"  Repo outflows:           ${repo_out/1e9:.1f}B")
print(f"  Total outflows:          ${total_out/1e9:.1f}B")
print(f"  Total inflows (capped):  ${total_in/1e9:.1f}B")
print(f"  Net outflows:            ${net_out/1e9:.1f}B")
print(f"  LCR:                     {lcr:.0f}%")
print(f"  NSFR:                    {nsfr:.0f}%")
print("=" * 50)

# Compute the exact HQLA multiplier needed to hit 130%
target_lcr = 130.0
needed_hqla = net_out * (target_lcr / 100)
print(f"\n  To hit LCR={target_lcr:.0f}%, need HQLA = ${needed_hqla/1e9:.1f}B")
print(f"  Current HQLA = ${total_hqla/1e9:.1f}B")
print(f"  Gap = ${(needed_hqla - total_hqla)/1e9:.1f}B")
print(f"  => Scale nostro by x{(needed_hqla / total_hqla):.2f} to close gap")
