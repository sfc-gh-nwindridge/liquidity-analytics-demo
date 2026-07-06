#!/usr/bin/env python3
"""
SPEC 1.1: Synthetic Bronze Layer Data Generator
Target: ~$500B balance sheet (representative large IB, Morgan Stanley scale)
Amounts in USD unless noted. All IDs are synthetic.

Usage:
    conda activate SFsql
    cd spec_1_data_generation
    python generate_bronze_data.py

Output: data/bronze/*.csv  (38 tables)
        data/gold/*.csv    (Gold-equivalent files for file-based workflows)
"""

import os, json, uuid, requests
import numpy as np
import pandas as pd
from datetime import date, timedelta
from pathlib import Path

SEED        = 42
rng         = np.random.default_rng(SEED)
np.random.seed(SEED)
SNAP        = date(2026, 6, 17)
BRONZE_DIR  = Path("data/bronze")
GOLD_DIR    = Path("data/gold")
BRONZE_DIR.mkdir(parents=True, exist_ok=True)
GOLD_DIR.mkdir(parents=True, exist_ok=True)

def snap_str():
    return SNAP.isoformat()

def rand_date(start_days_ago, end_days_ahead):
    delta = rng.integers(start_days_ago, end_days_ahead + 1)
    return (SNAP + timedelta(days=int(delta))).isoformat()

def write_csv(df, name, layer="bronze"):
    path = BRONZE_DIR / f"{name}.csv" if layer == "bronze" else GOLD_DIR / f"{name}.csv"
    df.to_csv(path, index=False)
    print(f"  [{layer.upper()}] {name}: {len(df):,} rows -> {path}")
    return df

# ============================================================
# SECTION 1: REFERENCE TABLES
# ============================================================

def gen_legal_entities():
    rows = [
        ("ENTITY_01", "Global_Bank_PLC",          "GB",   "PRA",  "GROUP"),
        ("ENTITY_02", "Global_Bank_NA_LLC",        "US",   "FED",  "GROUP"),
        ("ENTITY_03", "Global_Bank_EU_SA",         "FR",   "ECB",  "GROUP"),
        ("ENTITY_04", "Global_Bank_APAC_Ltd",      "HK",   "HKMA", "GROUP"),
        ("ENTITY_05", "Global_Securities_Ltd",     "GB",   "FCA",  "GROUP"),
    ]
    return write_csv(pd.DataFrame(rows, columns=[
        "entity_id","name","jurisdiction","regulator","consolidation_group"
    ]), "legal_entities")

def gen_currencies():
    rows = [
        ("USD", True,  1.00000),
        ("EUR", True,  1.08500),
        ("GBP", True,  1.26700),
        ("JPY", False, 0.00645),
        ("CHF", True,  1.12300),
        ("AUD", False, 0.66200),
        ("CAD", False, 0.74100),
        ("SGD", False, 0.74800),
    ]
    return write_csv(pd.DataFrame(rows, columns=[
        "currency_code","is_significant_currency","fx_rate_to_usd"
    ]), "currencies")

def gen_business_lines():
    rows = [
        ("FICC_RATES",     "FICC",          True),
        ("FICC_CREDIT",    "FICC",          True),
        ("FICC_COMMOD",    "FICC",          True),
        ("FICC_FX",        "FICC",          True),
        ("EQ_CASH",        "EQUITIES",      True),
        ("EQ_DERIV",       "EQUITIES",      True),
        ("EQ_PRIME",       "EQUITIES",      True),
        ("IBD_MA",         "BANKING",       False),
        ("IBD_ECM",        "BANKING",       False),
        ("IBD_DCM",        "BANKING",       False),
        ("TREASURY",       "TREASURY",      False),
        ("REPO_DESK",      "TREASURY",      True),
        ("LENDING",        "BANKING",       False),
        ("TRADE_FINANCE",  "BANKING",       False),
        ("RISK_MGMT",      "RISK",          False),
    ]
    return write_csv(pd.DataFrame(rows, columns=[
        "business_unit","desk","trading_book_flag"
    ]), "business_lines")

def gen_regulatory_runoff_factors():
    rows = []
    buckets = ["0-7d","8-14d","15-30d","31-60d","61-90d","91-150d","151-365d",">365d"]
    for bucket in buckets:
        rows += [
            ("RETAIL_DEPOSIT",   "RETAIL_STABLE",   bucket, 0.03, 0.00, 0.95, 0.00),
            ("RETAIL_DEPOSIT",   "RETAIL_UNSTABLE", bucket, 0.10, 0.00, 0.80, 0.00),
            ("SME_DEPOSIT",      "SME_OPERATIONAL", bucket, 0.10, 0.00, 0.90, 0.00),
            ("SME_DEPOSIT",      "SME_NON_OP",      bucket, 0.25, 0.00, 0.50, 0.00),
            ("WHOLESALE_OP",     "BANK",            bucket, 0.25, 0.00, 0.50, 0.00),
            ("WHOLESALE_NON_OP", "BANK",            bucket, 1.00, 0.00, 0.00, 0.00),
            ("WHOLESALE_NON_OP", "CORPORATE",       bucket, 0.40, 0.00, 0.50, 0.00),
            ("WHOLESALE_NON_OP", "SOVEREIGN",       bucket, 0.20, 0.00, 0.80, 0.00),
            ("SECURED_REPO",     "L1_HQLA",         bucket, 0.00, 1.00, 1.00, 0.05),
            ("SECURED_REPO",     "L2A_HQLA",        bucket, 0.15, 0.85, 1.00, 0.15),
            ("SECURED_REPO",     "L2B_HQLA",        bucket, 0.25, 0.75, 1.00, 0.50),
            ("SECURED_REPO",     "NON_HQLA",        bucket, 1.00, 0.00, 1.00, 1.00),
            ("DERIVATIVE",       "BANK",            bucket, 1.00, 1.00, 1.00, 0.85),
            ("COMMITTED_FAC",    "CORPORATE",       bucket, 0.10, 0.00, 0.00, 0.65),
            ("COMMITTED_FAC",    "BANK",            bucket, 0.40, 0.00, 0.00, 1.00),
            ("LOAN",             "CORPORATE",       bucket, 0.00, 0.50, 1.00, 0.50),
            ("LOAN",             "RETAIL",          bucket, 0.00, 0.50, 0.90, 0.65),
            ("LOAN",             "BANK",            bucket, 0.00, 1.00, 1.00, 0.10),
        ]
    return write_csv(pd.DataFrame(rows, columns=[
        "product_type","counterparty_type","maturity_bucket",
        "run_off_rate","inflow_rate","asf_factor","rsf_factor"
    ]), "regulatory_runoff_factors")

def gen_repo_rollover_assumptions():
    rows = [
        ("L1_HQLA",  "BANK",      0.85, 0.50),
        ("L1_HQLA",  "CORPORATE", 0.70, 0.40),
        ("L2A_HQLA", "BANK",      0.75, 0.35),
        ("L2A_HQLA", "CORPORATE", 0.60, 0.25),
        ("L2B_HQLA", "BANK",      0.60, 0.20),
        ("L2B_HQLA", "CORPORATE", 0.45, 0.10),
        ("NON_HQLA", "BANK",      0.50, 0.10),
        ("NON_HQLA", "CORPORATE", 0.30, 0.05),
    ]
    return write_csv(pd.DataFrame(rows, columns=[
        "collateral_type","counterparty_type",
        "historical_rollover_rate","stress_rollover_rate"
    ]), "repo_rollover_assumptions")

def gen_counterparties():
    cp_types  = (["BANK"]*150 + ["CORPORATE"]*180 + ["SOVEREIGN"]*30 +
                 ["RETAIL"]*80 + ["CCP"]*10 + ["HEDGE_FUND"]*50)
    ratings   = ["AAA","AA+","AA","AA-","A+","A","A-","BBB+","BBB","BBB-",
                 "BB+","BB","NR"]
    rating_w  = [3,5,8,8,10,12,10,10,8,7,5,4,10]
    rating_w  = np.array(rating_w)/sum(rating_w)
    jurisdictions = ["US","GB","DE","FR","JP","CH","SG","AU","CA","NL","SE","IT"]

    rows = []
    for i, t in enumerate(cp_types):
        cid  = f"CP_{i+1:05d}"
        name = f"{t.title()}_Entity_{i+1:04d}"
        cr   = rng.choice(ratings, p=rating_w)
        is_c = bool(rng.random() < 0.05)
        jur  = rng.choice(jurisdictions)
        rows.append((cid, name, t, cr, is_c, jur))

    return write_csv(pd.DataFrame(rows, columns=[
        "counterparty_id","name","type","credit_rating","is_connected","jurisdiction"
    ]), "counterparties")

# ============================================================
# SECTION 2: INSTRUMENTS — fetch real Treasuries + synthetic
# ============================================================

def fetch_treasury_instruments():
    """Attempt to fetch real US Treasury auction data from FiscalData API."""
    print("  Fetching real US Treasury CUSIPs from FiscalData API...")
    url = ("https://api.fiscaldata.treasury.gov/services/api/v1/debt/auctions/auction/"
           "?fields=security_desc,cusip,issue_date,maturity_date,int_rate,security_type"
           "&filter=security_type:in:(Note,Bond,Bill)"
           "&sort=-issue_date&page[size]=200")
    try:
        r = requests.get(url, timeout=10)
        if r.status_code == 200:
            data = r.json().get("data", [])
            rows = []
            for d in data:
                if d.get("cusip") and d.get("maturity_date"):
                    rows.append({
                        "cusip":        d["cusip"],
                        "description":  d.get("security_desc",""),
                        "issue_date":   d.get("issue_date",""),
                        "maturity_date":d["maturity_date"],
                        "coupon":       float(d["int_rate"] or 0) / 100,
                        "security_type":d.get("security_type","Note"),
                    })
            if rows:
                df = pd.DataFrame(rows).drop_duplicates("cusip")
                print(f"  Fetched {len(df)} real Treasury instruments from TreasuryDirect")
                return df
    except Exception as e:
        print(f"  TreasuryDirect API unavailable ({e}) — using synthetic Treasuries")
    return pd.DataFrame()

def _maturity_date(years_from_now):
    return (SNAP + timedelta(days=int(years_from_now * 365))).isoformat()

def gen_instruments(treasury_df):
    instruments = []

    # === L1: Real US Treasuries (or synthetic fallback) ===
    if not treasury_df.empty:
        for _, row in treasury_df.head(120).iterrows():
            instruments.append({
                "instrument_id": f"INSTR_{row['cusip']}",
                "type":          "GOVT_BOND",
                "isin":          f"US{row['cusip']}",
                "cusip":         row["cusip"],
                "currency":      "USD",
                "maturity_date": row["maturity_date"],
                "coupon":        row["coupon"],
                "issuer":        "US_TREASURY",
                "hqla_source":   "L1",
                "is_callable":   False,
                "call_date":     None,
            })
    else:
        tenors = [0.25, 0.5, 1, 2, 3, 5, 7, 10, 20, 30]
        for i, t in enumerate(tenors * 8):
            instruments.append({
                "instrument_id": f"INSTR_UST_{i+1:04d}",
                "type":          "GOVT_BOND",
                "isin":          f"US{uuid.uuid4().hex[:9].upper()}",
                "cusip":         uuid.uuid4().hex[:9].upper(),
                "currency":      "USD",
                "maturity_date": _maturity_date(t + rng.uniform(-0.2, 0.2)),
                "coupon":        float(rng.uniform(0.005, 0.055)),
                "issuer":        "US_TREASURY",
                "hqla_source":   "L1",
                "is_callable":   False,
                "call_date":     None,
            })

    # === L1: Other sovereign bonds (DE Bunds, UK Gilts, JP JGBs) ===
    sovereign_issuers = [
        ("DE","EUR","GERMAN_BUND"),("GB","GBP","UK_GILT"),
        ("JP","JPY","JAPAN_JGB"), ("FR","EUR","FRENCH_OAT"),
        ("NL","EUR","DUTCH_DSL"), ("AU","AUD","AUSSIE_BOND"),
    ]
    for country, ccy, issuer in sovereign_issuers:
        for t in [2, 5, 10, 30]:
            instruments.append({
                "instrument_id": f"INSTR_{country}_SOVT_{t}Y_{rng.integers(1000,9999)}",
                "type":          "GOVT_BOND",
                "isin":          f"{country}{uuid.uuid4().hex[:10].upper()}",
                "cusip":         None,
                "currency":      ccy,
                "maturity_date": _maturity_date(t + rng.uniform(-1, 1)),
                "coupon":        float(rng.uniform(0.001, 0.040)),
                "issuer":        issuer,
                "hqla_source":   "L1",
                "is_callable":   False,
                "call_date":     None,
            })

    # === L2A: IG Corporate Bonds + Supranationals ===
    issuers_l2a = (
        ["WORLD_BANK","IFC","IADB","EIB","KFW"] * 5 +
        [f"CORP_IG_{i}" for i in range(80)]
    )
    for i, issuer in enumerate(issuers_l2a):
        tenor = rng.choice([1, 2, 3, 5, 7, 10])
        is_callable = bool(rng.random() < 0.25)
        call_yr     = rng.uniform(0.5, tenor * 0.8) if is_callable else None
        instruments.append({
            "instrument_id": f"INSTR_L2A_{i+1:04d}",
            "type":          "CORP_BOND",
            "isin":          f"XS{uuid.uuid4().hex[:10].upper()}",
            "cusip":         None,
            "currency":      rng.choice(["USD","EUR","GBP"], p=[0.6, 0.3, 0.1]),
            "maturity_date": _maturity_date(tenor + rng.uniform(-0.5, 0.5)),
            "coupon":        float(rng.uniform(0.015, 0.065)),
            "issuer":        issuer,
            "hqla_source":   "L2A",
            "is_callable":   is_callable,
            "call_date":     _maturity_date(call_yr) if call_yr else None,
        })

    # === L2B: RMBS + Lower-rated corp ===
    for i in range(100):
        is_rmbs  = i < 60
        is_call  = bool(rng.random() < 0.30) if not is_rmbs else False
        tenor    = rng.choice([5, 7, 10, 15, 20, 30]) if is_rmbs else rng.choice([2, 3, 5])
        call_yr  = rng.uniform(1, tenor * 0.7) if is_call else None
        instruments.append({
            "instrument_id": f"INSTR_L2B_{i+1:04d}",
            "type":          "RMBS" if is_rmbs else "CORP_BOND",
            "isin":          f"US{uuid.uuid4().hex[:10].upper()}",
            "cusip":         None,
            "currency":      "USD",
            "maturity_date": _maturity_date(tenor + rng.uniform(-1, 1)),
            "coupon":        float(rng.uniform(0.025, 0.075)),
            "issuer":        f"RMBS_TRUST_{i+1:03d}" if is_rmbs else f"CORP_HY_{i:03d}",
            "hqla_source":   "L2B",
            "is_callable":   is_call,
            "call_date":     _maturity_date(call_yr) if call_yr else None,
        })

    # === Non-HQLA: Equities (for trading book), private debt ===
    for i in range(80):
        instruments.append({
            "instrument_id": f"INSTR_EQ_{i+1:04d}",
            "type":          "EQUITY",
            "isin":          f"US{uuid.uuid4().hex[:10].upper()}",
            "cusip":         None,
            "currency":      rng.choice(["USD","EUR","GBP"], p=[0.7, 0.2, 0.1]),
            "maturity_date": None,
            "coupon":        0.0,
            "issuer":        f"CORP_ISSUER_{i+1:04d}",
            "hqla_source":   "NON_HQLA",
            "is_callable":   False,
            "call_date":     None,
        })

    df = pd.DataFrame(instruments)
    df["snapshot_date"] = snap_str()
    write_csv(df, "products_instruments")
    return df

def gen_asset_classifications(instr_df):
    haircut_map = {"L1": 0.00, "L2A": 0.15, "L2B": 0.50, "NON_HQLA": 1.00}
    rsf_map     = {"L1": 0.05, "L2A": 0.15, "L2B": 0.50, "NON_HQLA": 1.00}
    basel_map   = {
        "GOVT_BOND": "SOVEREIGN_DEBT",
        "CORP_BOND": "CORPORATE_BOND",
        "RMBS":      "SECURITISATION",
        "EQUITY":    "EQUITY",
    }
    rows = []
    for _, row in instr_df.iterrows():
        hl = row["hqla_source"]
        rows.append({
            "instrument_id":    row["instrument_id"],
            "hqla_level":       hl if hl != "NON_HQLA" else None,
            "basel_asset_class":basel_map.get(row["type"], "OTHER"),
            "haircut_pct":      haircut_map[hl],
            "rsf_factor":       rsf_map[hl],
        })
    return write_csv(pd.DataFrame(rows), "asset_classifications")

def gen_prepayment_assumptions(instr_df):
    rows = []
    callable_bonds = instr_df[instr_df["is_callable"] == True]
    rmbs           = instr_df[instr_df["type"] == "RMBS"]
    for _, row in callable_bonds.iterrows():
        rows.append({
            "instrument_id":  row["instrument_id"],
            "assumption_type":"CALL_PROBABILITY",
            "assumption_value": float(rng.uniform(0.15, 0.60)),
            "effective_date": snap_str(),
            "scenario_id":    None,
        })
    for _, row in rmbs.iterrows():
        rows.append({
            "instrument_id":  row["instrument_id"],
            "assumption_type":"CPR",
            "assumption_value": float(rng.uniform(0.05, 0.25)),
            "effective_date": snap_str(),
            "scenario_id":    None,
        })
    return write_csv(pd.DataFrame(rows) if rows else pd.DataFrame(
        columns=["instrument_id","assumption_type","assumption_value","effective_date","scenario_id"]
    ), "prepayment_call_assumptions")

# ============================================================
# SECTION 3: BALANCE SHEET — HQLA ASSETS
# ============================================================

def gen_nostro_balances(entities_df, currencies_df):
    """Cash and central bank reserves — L1 HQLA."""
    rows = []
    account_num = 1
    for _, ent in entities_df.iterrows():
        for _, ccy in currencies_df.iterrows():
            if rng.random() < 0.70:
                amt = float(rng.lognormal(mean=np.log(2e9), sigma=0.8))
                amt_usd = round(amt * ccy["fx_rate_to_usd"], 2)
                rows.append({
                    "account_id":         f"NOSTRO_{account_num:05d}",
                    "entity_id":          ent["entity_id"],
                    "correspondent_bank": f"CORR_BANK_{rng.integers(1,20):02d}",
                    "currency":           ccy["currency_code"],
                    "balance":            round(amt, 2),
                    "balance_usd":        amt_usd,
                    "timestamp":          f"{snap_str()}T08:00:00",
                    "snapshot_date":      snap_str(),
                })
                account_num += 1
    return write_csv(pd.DataFrame(rows), "nostro_balances")

def gen_central_bank_facilities(entities_df):
    rows = []
    for _, ent in entities_df.iterrows():
        for ftype in ["DISCOUNT_WINDOW","REPO_FACILITY"]:
            rows.append({
                "facility_id":         f"CBF_{ent['entity_id']}_{ftype}",
                "entity_id":           ent["entity_id"],
                "facility_type":       ftype,
                "drawn":               float(rng.uniform(0, 2e9)),
                "undrawn":             float(rng.uniform(5e9, 30e9)),
                "eligible_collateral": "L1_HQLA",
                "currency":            "USD",
                "snapshot_date":       snap_str(),
            })
    return write_csv(pd.DataFrame(rows), "central_bank_facilities")

def gen_securities_inventory(instr_df, entities_df):
    """Holdings of HQLA and other securities."""
    rows = []
    hqla_instruments = instr_df[instr_df["hqla_source"] != "NON_HQLA"]
    other_instruments = instr_df[instr_df["hqla_source"] == "NON_HQLA"]

    for _, instr in hqla_instruments.iterrows():
        entity = rng.choice(entities_df["entity_id"].values)
        if instr["hqla_source"] == "L1":
            face_value = float(rng.lognormal(np.log(1.2e9), 0.6))
        elif instr["hqla_source"] == "L2A":
            face_value = float(rng.lognormal(np.log(5e8), 0.7))
        else:
            face_value = float(rng.lognormal(np.log(2e8), 0.6))

        encumbered = bool(rng.random() < 0.25)
        rows.append({
            "position_id":    f"POS_{len(rows)+1:07d}",
            "entity_id":      entity,
            "instrument_id":  instr["instrument_id"],
            "custodian":      rng.choice(["DTC","EUROCLEAR","CLEARSTREAM","JASDEC"]),
            "face_value":     round(face_value, 2),
            "market_value":   round(face_value * float(rng.uniform(0.97, 1.03)), 2),
            "currency":       instr["currency"] or "USD",
            "encumbrance_flag": encumbered,
            "encumbrance_reason": "REPO_COLLATERAL" if encumbered else None,
            "snapshot_date":  snap_str(),
        })

    for _, instr in other_instruments.sample(min(40, len(other_instruments)), random_state=42).iterrows():
        entity = rng.choice(entities_df["entity_id"].values)
        rows.append({
            "position_id":    f"POS_{len(rows)+1:07d}",
            "entity_id":      entity,
            "instrument_id":  instr["instrument_id"],
            "custodian":      rng.choice(["DTC","EUROCLEAR"]),
            "face_value":     float(rng.lognormal(np.log(1e8), 0.8)),
            "market_value":   float(rng.lognormal(np.log(9e7), 0.8)),
            "currency":       instr["currency"] or "USD",
            "encumbrance_flag": bool(rng.random() < 0.15),
            "encumbrance_reason": None,
            "snapshot_date":  snap_str(),
        })
    return write_csv(pd.DataFrame(rows), "securities_inventory")

def gen_collateral_agreements(cp_df):
    rows = []
    banks = cp_df[cp_df["type"] == "BANK"].head(150)
    for i, (_, cp) in enumerate(banks.iterrows()):
        rows.append({
            "agreement_id":  f"CSA_{i+1:05d}",
            "counterparty_id": cp["counterparty_id"],
            "type":           rng.choice(["CSA","GMRA","GMSLA"]),
            "threshold":      float(rng.choice([0, 5e6, 10e6, 25e6, 50e6])),
            "mta":            float(rng.choice([100000, 250000, 500000, 1e6])),
            "rounding":       float(rng.choice([100000, 500000, 1e6])),
            "currency":       rng.choice(["USD","EUR","GBP"]),
        })
    return write_csv(pd.DataFrame(rows), "collateral_agreements")

def gen_collateral_positions(instr_df, entities_df, cp_df):
    rows = []
    hqla_instrs = instr_df[instr_df["hqla_source"].isin(["L1","L2A","L2B"])]
    for i in range(1500):
        instr = hqla_instrs.sample(1, random_state=SEED+i).iloc[0]
        ent   = rng.choice(entities_df["entity_id"].values)
        mv    = float(rng.lognormal(np.log(5e8), 0.7))
        rows.append({
            "collateral_id":   f"COLL_{i+1:06d}",
            "entity_id":       ent,
            "direction":       rng.choice(["POSTED","RECEIVED"], p=[0.55, 0.45]),
            "instrument_id":   instr["instrument_id"],
            "hqla_level":      instr["hqla_source"],
            "rehyp_eligible":  bool(rng.random() < 0.70),
            "margin_type":     rng.choice(["IM","VM"], p=[0.35, 0.65]),
            "market_value":    round(mv, 2),
            "currency":        instr["currency"] or "USD",
            "snapshot_date":   snap_str(),
        })
    return write_csv(pd.DataFrame(rows), "collateral_positions")

# ============================================================
# SECTION 4: REPOS & SECURITIES LENDING
# ============================================================

def gen_repos(instr_df, cp_df, entities_df):
    """2,000 repo transactions — key driver of LCR outflows and inflows."""
    rows  = []
    hqla  = instr_df[instr_df["hqla_source"].isin(["L1","L2A","L2B","NON_HQLA"])]
    banks = cp_df[cp_df["type"].isin(["BANK","CCP"])]["counterparty_id"].values

    for i in range(2500):
        instr     = hqla.sample(1, random_state=SEED+i*3).iloc[0]
        hl        = instr["hqla_source"]
        direction = rng.choice(["REPO","REVERSE_REPO"], p=[0.50, 0.50])
        notional  = float(rng.lognormal(np.log(2e9), 0.8))
        days_to_end = int(rng.choice([1,2,3,7,14,21,30,60,90], p=[0.15,0.10,0.10,0.20,0.15,0.05,0.15,0.05,0.05]))
        start_date  = rand_date(-30, -1)
        end_date    = (SNAP + timedelta(days=days_to_end)).isoformat()
        rows.append({
            "repo_id":        f"REPO_{i+1:06d}",
            "entity_id":      rng.choice(entities_df["entity_id"].values),
            "direction":      direction,
            "collateral_type":hl,
            "hqla_level":     hl if hl != "NON_HQLA" else None,
            "counterparty_id":rng.choice(banks),
            "start_date":     start_date,
            "end_date":       end_date,
            "notional":       round(notional, 2),
            "haircut_pct":    {"L1":0.02,"L2A":0.08,"L2B":0.15,"NON_HQLA":0.25}[hl],
            "rate":           float(rng.uniform(0.001, 0.055)),
            "currency":       rng.choice(["USD","EUR","GBP"], p=[0.60,0.30,0.10]),
            "instrument_id":  instr["instrument_id"],
            "snapshot_date":  snap_str(),
        })
    return write_csv(pd.DataFrame(rows), "repos")

def gen_securities_lending(instr_df, cp_df, entities_df):
    rows = []
    for i in range(600):
        instr = instr_df.sample(1, random_state=SEED+i*7).iloc[0]
        rows.append({
            "slb_id":         f"SLB_{i+1:05d}",
            "entity_id":      rng.choice(entities_df["entity_id"].values),
            "direction":      rng.choice(["LEND","BORROW"], p=[0.60,0.40]),
            "instrument_id":  instr["instrument_id"],
            "collateral_type":rng.choice(["CASH","GOVT_BOND","CORP_BOND"]),
            "counterparty_id":rng.choice(cp_df["counterparty_id"].values),
            "start_date":     rand_date(-60, -1),
            "end_date":       rand_date(1, 90),
            "notional":       float(rng.lognormal(np.log(2e8), 0.7)),
            "currency":       rng.choice(["USD","EUR","GBP"]),
            "snapshot_date":  snap_str(),
        })
    return write_csv(pd.DataFrame(rows), "securities_lending_borrowing")

# ============================================================
# SECTION 5: DERIVATIVES
# ============================================================

def gen_derivative_positions(cp_df, entities_df):
    products   = ["IRS","CDS","FX_FORWARD","FX_OPTION","EQUITY_SWAP",
                  "TOTAL_RETURN_SWAP","COMMODITY_SWAP","SWAPTION"]
    prod_w     = [0.30,0.15,0.20,0.10,0.08,0.07,0.05,0.05]
    bank_cps   = cp_df[cp_df["type"].isin(["BANK","CCP"])]["counterparty_id"].values
    rows = []
    for i in range(8000):
        product  = rng.choice(products, p=prod_w)
        notional = float(rng.lognormal(np.log(1e8), 1.2))
        mtm      = float(rng.normal(0, notional * 0.05))
        rows.append({
            "trade_id":       f"DERIV_{i+1:07d}",
            "entity_id":      rng.choice(entities_df["entity_id"].values),
            "product_type":   product,
            "notional":       round(notional, 2),
            "mtm":            round(mtm, 2),
            "cleared_flag":   bool(rng.random() < 0.55),
            "ccp_id":         rng.choice(["LCH","CME","EUREX"]) if rng.random() < 0.55 else None,
            "counterparty_id":rng.choice(bank_cps),
            "currency":       rng.choice(["USD","EUR","GBP","JPY"], p=[0.55,0.25,0.12,0.08]),
            "maturity_date":  rand_date(1, 3650),
            "snapshot_date":  snap_str(),
        })
    return write_csv(pd.DataFrame(rows), "derivative_positions")

def gen_derivative_cash_flows(deriv_df):
    """~80K cash flows from derivative positions."""
    rows = []
    for _, d in deriv_df.sample(min(8000, len(deriv_df)), random_state=42).iterrows():
        n_flows = int(rng.integers(3, 15))
        for j in range(n_flows):
            flow_date = rand_date(1, 150)
            amt       = float(rng.lognormal(np.log(max(abs(d["notional"]) * 0.02, 1e4)), 0.8))
            direction = rng.choice(["IN","OUT"])
            rows.append({
                "trade_id":   d["trade_id"],
                "flow_date":  flow_date,
                "flow_type":  rng.choice(["COUPON","SETTLEMENT","MARGIN"]),
                "amount_local":round(amt, 2),
                "currency":   d["currency"],
                "direction":  direction,
            })
    return write_csv(pd.DataFrame(rows), "derivative_cash_flows")

def gen_derivative_collateral_calls(deriv_df):
    rows = []
    for _, d in deriv_df.sample(min(5000, len(deriv_df)), random_state=42).iterrows():
        if rng.random() < 0.70:
            rows.append({
                "trade_id":  d["trade_id"],
                "call_date": rand_date(0, 30),
                "call_type": rng.choice(["VM","IM"]),
                "amount":    float(rng.lognormal(np.log(max(abs(d["mtm"]) + 1e4, 1e4)), 0.5)),
                "currency":  d["currency"],
            })
    return write_csv(pd.DataFrame(rows), "derivative_collateral_calls")

def gen_isda_csa(cp_df):
    rows = []
    banks = cp_df[cp_df["type"].isin(["BANK","CCP"])].head(180)
    for _, cp in banks.iterrows():
        rows.append({
            "counterparty_id":     cp["counterparty_id"],
            "threshold":           float(rng.choice([0, 10e6, 25e6, 50e6, 100e6])),
            "mta":                 float(rng.choice([500000, 1e6, 5e6])),
            "independent_amount":  float(rng.choice([0, 10e6, 25e6])),
            "currency":            rng.choice(["USD","EUR","GBP"]),
        })
    return write_csv(pd.DataFrame(rows), "isda_csa_terms")

def gen_potential_valuation_changes(instr_df):
    rows = []
    scenarios = ["RATE_UP_300BP","RATE_DOWN_200BP","CREDIT_WIDENING","FX_SHOCK","EQUITY_CRASH"]
    hqla = instr_df[instr_df["hqla_source"].isin(["L2A","L2B"])]
    for _, instr in hqla.iterrows():
        for sc in scenarios:
            shock = float(rng.uniform(-0.25, -0.01))
            rows.append({
                "instrument_id":              instr["instrument_id"],
                "stress_scenario":            sc,
                "stressed_mtm_change":        shock,
                "additional_collateral_outflow": abs(shock) * float(rng.lognormal(np.log(1e8), 0.5)),
            })
    return write_csv(pd.DataFrame(rows), "potential_valuation_changes")

# ============================================================
# SECTION 6: WHOLESALE FUNDING — KEY LCR OUTFLOW DRIVER
# ============================================================

def gen_unsecured_wholesale_funding(entities_df, cp_df):
    """Large short-term wholesale funding — primary driver of LCR net outflows."""
    bank_cps = cp_df[cp_df["type"].isin(["BANK","CORPORATE"])]["counterparty_id"].values
    instrument_types = ["COMMERCIAL_PAPER","CERTIFICATE_OF_DEPOSIT",
                        "MTN","BOND","INTERBANK_LOAN","STRUCTURED_NOTE"]
    rows = []
    for i in range(1500):
        days_to_mat = int(rng.choice(
            [1,2,3,7,14,21,30,60,90,180,270,365,730],
            p=[0.08,0.07,0.07,0.12,0.10,0.05,0.12,0.08,0.05,0.04,0.04,0.10,0.08]
        ))
        cp_type = rng.choice(cp_df["type"].values)
        op_flag = bool(rng.random() < 0.25) if cp_type in ["BANK","CORPORATE"] else False
        rows.append({
            "funding_id":        f"UWF_{i+1:06d}",
            "entity_id":         rng.choice(entities_df["entity_id"].values),
            "counterparty_id":   rng.choice(bank_cps),
            "counterparty_type": cp_type,
            "instrument_type":   rng.choice(instrument_types),
            "operational_flag":  op_flag,
            "maturity_date":     (SNAP + timedelta(days=days_to_mat)).isoformat(),
            "amount":            float(rng.lognormal(np.log(5e8), 0.8)),
            "currency":          rng.choice(["USD","EUR","GBP"], p=[0.60,0.30,0.10]),
            "snapshot_date":     snap_str(),
        })
    return write_csv(pd.DataFrame(rows), "unsecured_wholesale_funding")

def gen_interbank_deposits(entities_df, cp_df):
    bank_cps = cp_df[cp_df["type"] == "BANK"]["counterparty_id"].values
    rows = []
    for i in range(600):
        tenor = int(rng.choice([1,2,7,14,30,60,90,180,365]))
        rows.append({
            "deposit_id":     f"IBD_{i+1:05d}",
            "entity_id":      rng.choice(entities_df["entity_id"].values),
            "counterparty_id":rng.choice(bank_cps),
            "direction":      rng.choice(["PLACED","TAKEN"], p=[0.45,0.55]),
            "tenor_days":     tenor,
            "amount":         float(rng.lognormal(np.log(1e9), 0.9)),
            "currency":       rng.choice(["USD","EUR","GBP","JPY"], p=[0.55,0.25,0.12,0.08]),
            "maturity_date":  (SNAP + timedelta(days=tenor)).isoformat(),
            "snapshot_date":  snap_str(),
        })
    return write_csv(pd.DataFrame(rows), "interbank_deposits")

# ============================================================
# SECTION 7: RETAIL & SME DEPOSITS — LARGE TABLE
# ============================================================

def gen_retail_deposits(entities_df):
    """500K retail deposit accounts — log-normal amounts, realistic stability."""
    n = 500000
    entities = np.tile(entities_df["entity_id"].values,
                       n // len(entities_df) + 1)[:n]
    rng.shuffle(entities)

    dep_types = rng.choice(["DEMAND","SAVINGS","TERM","ISA"],
                            size=n, p=[0.35, 0.40, 0.20, 0.05])
    amounts   = rng.lognormal(mean=np.log(15000), sigma=1.4, size=n)
    amounts   = np.clip(amounts, 100, 5e6)
    insured   = amounts < 250000
    stable    = (rng.random(n) < 0.70)

    maturity_days = np.where(dep_types == "TERM",
                              rng.integers(30, 730, size=n), 0)

    df = pd.DataFrame({
        "account_id":    [f"RD_{i+1:08d}" for i in range(n)],
        "entity_id":     entities,
        "deposit_type":  dep_types,
        "insured_flag":  insured,
        "stable_flag":   stable,
        "amount":        np.round(amounts, 2),
        "currency":      "USD",
        "maturity_date": [
            (SNAP + timedelta(days=int(d))).isoformat() if d > 0 else None
            for d in maturity_days
        ],
        "snapshot_date": snap_str(),
    })
    return write_csv(df, "retail_deposits")

def gen_sme_deposits(entities_df, cp_df):
    n = 12000
    corp_cps = cp_df[cp_df["type"] == "CORPORATE"]["counterparty_id"].values
    entities = np.tile(entities_df["entity_id"].values, n // len(entities_df) + 1)[:n]
    amounts  = rng.lognormal(mean=np.log(250000), sigma=1.3, size=n)
    amounts  = np.clip(amounts, 10000, 50e6)
    op_flags = rng.random(n) < 0.40

    df = pd.DataFrame({
        "account_id":      [f"SME_{i+1:06d}" for i in range(n)],
        "entity_id":       entities,
        "counterparty_id": rng.choice(corp_cps, size=n),
        "operational_flag":op_flags,
        "amount":          np.round(amounts, 2),
        "currency":        rng.choice(["USD","EUR","GBP"], size=n, p=[0.65,0.25,0.10]),
        "maturity_date":   [
            (SNAP + timedelta(days=int(rng.integers(1,365)))).isoformat()
            if rng.random() < 0.30 else None for _ in range(n)
        ],
        "snapshot_date":   snap_str(),
    })
    return write_csv(df, "sme_deposits")

def gen_deposit_stability_indicators(retail_df, sme_df):
    n_retail = len(retail_df)
    n_sme    = len(sme_df)
    n_total  = n_retail + n_sme

    all_ids  = pd.concat([retail_df[["account_id"]], sme_df[["account_id"]]])
    ages     = rng.integers(1, 240, size=n_total)
    n_prods  = rng.integers(1, 8, size=n_total)
    salary   = rng.random(n_total) < 0.45
    digital  = rng.random(n_total) < 0.60
    rate_s   = np.round(rng.uniform(0, 1, size=n_total), 2)

    df = pd.DataFrame({
        "account_id":           all_ids["account_id"].values,
        "account_age_months":   ages,
        "num_products":         n_prods,
        "direct_salary_credit": salary,
        "digital_only_flag":    digital,
        "rate_sensitivity":     rate_s,
    })
    return write_csv(df, "deposit_stability_indicators")

# ============================================================
# SECTION 8: CREDIT & LIQUIDITY FACILITIES
# ============================================================

def gen_committed_facilities_given(entities_df, cp_df):
    rows = []
    eligible = cp_df[cp_df["type"].isin(["CORPORATE","BANK","SOVEREIGN"])]["counterparty_id"].values
    for i in range(600):
        undrawn = float(rng.lognormal(np.log(5e8), 0.9))
        drawn   = float(rng.uniform(0, undrawn * 0.40))
        rows.append({
            "facility_id":      f"FAC_{i+1:06d}",
            "entity_id":        rng.choice(entities_df["entity_id"].values),
            "counterparty_id":  rng.choice(eligible),
            "counterparty_type":rng.choice(["CORPORATE","BANK","SOVEREIGN"]),
            "facility_type":    rng.choice(["REVOLVING_CREDIT","TERM_LOAN","BRIDGE_LOAN","LIQUIDITY_FACILITY"]),
            "drawn":            round(drawn, 2),
            "undrawn":          round(undrawn - drawn, 2),
            "maturity_date":    rand_date(30, 1825),
            "currency":         rng.choice(["USD","EUR","GBP"], p=[0.60,0.30,0.10]),
            "snapshot_date":    snap_str(),
        })
    return write_csv(pd.DataFrame(rows), "committed_facilities_given")

def gen_committed_facilities_received(entities_df, cp_df):
    rows = []
    bank_cps = cp_df[cp_df["type"] == "BANK"]["counterparty_id"].values
    for i in range(60):
        rows.append({
            "facility_id":  f"FACR_{i+1:04d}",
            "entity_id":    rng.choice(entities_df["entity_id"].values),
            "provider_id":  rng.choice(bank_cps),
            "facility_type":rng.choice(["REVOLVING_CREDIT","STANDBY_FACILITY"]),
            "drawn":        float(rng.uniform(0, 1e9)),
            "undrawn":      float(rng.uniform(1e9, 10e9)),
            "maturity_date":rand_date(90, 1095),
            "currency":     rng.choice(["USD","EUR","GBP"]),
            "snapshot_date":snap_str(),
        })
    return write_csv(pd.DataFrame(rows), "committed_facilities_received")

def gen_trade_finance(entities_df, cp_df):
    rows = []
    corp_cps = cp_df[cp_df["type"] == "CORPORATE"]["counterparty_id"].values
    for i in range(250):
        rows.append({
            "tf_id":          f"TF_{i+1:05d}",
            "entity_id":      rng.choice(entities_df["entity_id"].values),
            "counterparty_id":rng.choice(corp_cps),
            "instrument_type":rng.choice(["LC","GUARANTEE","DOCUMENTARY_COLLECTION","EXPORT_FINANCE"]),
            "amount":         float(rng.lognormal(np.log(5e7), 0.8)),
            "currency":       rng.choice(["USD","EUR","GBP"]),
            "maturity_date":  rand_date(30, 360),
            "snapshot_date":  snap_str(),
        })
    return write_csv(pd.DataFrame(rows), "trade_finance")

# ============================================================
# SECTION 9: FX & CASH MANAGEMENT
# ============================================================

def gen_vostro_balances(entities_df, cp_df):
    rows = []
    bank_cps = cp_df[cp_df["type"] == "BANK"].head(80)
    for _, cp in bank_cps.iterrows():
        ent = rng.choice(entities_df["entity_id"].values)
        rows.append({
            "account_id":       f"VOSTRO_{len(rows)+1:05d}",
            "entity_id":        ent,
            "respondent_bank":  cp["counterparty_id"],
            "currency":         rng.choice(["USD","EUR","GBP","JPY"]),
            "balance":          float(rng.lognormal(np.log(1e8), 0.9)),
            "timestamp":        f"{snap_str()}T08:00:00",
            "snapshot_date":    snap_str(),
        })
    return write_csv(pd.DataFrame(rows), "vostro_balances")

def gen_fx_swaps(entities_df, cp_df):
    ccy_pairs = [("USD","EUR"),("USD","GBP"),("EUR","GBP"),("USD","JPY"),("USD","CHF")]
    bank_cps  = cp_df[cp_df["type"] == "BANK"]["counterparty_id"].values
    rows = []
    for i in range(1200):
        pair = rng.choice(ccy_pairs)
        near = rand_date(0, 7)
        far  = rand_date(30, 365)
        notional = float(rng.lognormal(np.log(5e8), 0.8))
        rows.append({
            "swap_id":       f"FXS_{i+1:06d}",
            "entity_id":     rng.choice(entities_df["entity_id"].values),
            "counterparty_id":rng.choice(bank_cps),
            "near_date":     near,
            "far_date":      far,
            "buy_currency":  pair[0],
            "sell_currency": pair[1],
            "near_notional": round(notional, 2),
            "far_notional":  round(notional * float(rng.uniform(0.97, 1.03)), 2),
            "snapshot_date": snap_str(),
        })
    return write_csv(pd.DataFrame(rows), "fx_swaps")

def gen_payment_flows(entities_df):
    systems  = ["CHAPS","TARGET2","FEDWIRE","CLS","SWIFT_GPI"]
    rows = []
    for i in range(20000):
        flow_hour = int(rng.integers(7, 18))
        rows.append({
            "flow_id":          f"PAY_{i+1:07d}",
            "entity_id":        rng.choice(entities_df["entity_id"].values),
            "currency":         rng.choice(["USD","EUR","GBP","JPY"], p=[0.50,0.25,0.15,0.10]),
            "settlement_system":rng.choice(systems),
            "flow_date":        snap_str(),
            "flow_time":        f"{flow_hour:02d}:{rng.integers(0,59):02d}:00",
            "amount":           float(rng.lognormal(np.log(1e7), 1.2)),
            "direction":        rng.choice(["IN","OUT"]),
        })
    return write_csv(pd.DataFrame(rows), "payment_flows")

# ============================================================
# SECTION 10: OFF-BALANCE SHEET
# ============================================================

def gen_contingent_funding_obligations(entities_df):
    rows = []
    for i in range(120):
        rows.append({
            "obligation_id":   f"CFO_{i+1:05d}",
            "entity_id":       rng.choice(entities_df["entity_id"].values),
            "vehicle_type":    rng.choice(["SPE","CONDUIT","STRUCTURED_VEHICLE","ABCP_CONDUIT"]),
            "amount":          float(rng.lognormal(np.log(5e8), 0.7)),
            "currency":        rng.choice(["USD","EUR","GBP"]),
            "trigger_condition":rng.choice(["MARKET_DISRUPTION","RATING_DOWNGRADE","SPONSOR_SUPPORT"]),
            "snapshot_date":   snap_str(),
        })
    return write_csv(pd.DataFrame(rows), "contingent_funding_obligations")

def gen_debt_buyback_obligations(entities_df, instr_df):
    rows = []
    bond_instrs = instr_df[instr_df["type"].isin(["CORP_BOND","GOVT_BOND"])].head(60)
    for i, (_, instr) in enumerate(bond_instrs.iterrows()):
        rows.append({
            "obligation_id":  f"DBO_{i+1:04d}",
            "entity_id":      rng.choice(entities_df["entity_id"].values),
            "instrument_id":  instr["instrument_id"],
            "amount":         float(rng.lognormal(np.log(1e8), 0.6)),
            "currency":       instr["currency"] or "USD",
            "snapshot_date":  snap_str(),
        })
    return write_csv(pd.DataFrame(rows), "debt_buyback_obligations")

def gen_downgrade_triggers(entities_df, cp_df):
    rows = []
    bank_cps = cp_df[cp_df["type"] == "BANK"]["counterparty_id"].values
    for i in range(120):
        rows.append({
            "trigger_id":           f"DT_{i+1:05d}",
            "entity_id":            rng.choice(entities_df["entity_id"].values),
            "counterparty_id":      rng.choice(bank_cps),
            "notches_down":         int(rng.integers(1, 4)),
            "additional_collateral":float(rng.lognormal(np.log(5e7), 0.7)),
            "additional_funding":   float(rng.lognormal(np.log(2e8), 0.7)),
            "currency":             rng.choice(["USD","EUR","GBP"]),
        })
    return write_csv(pd.DataFrame(rows), "downgrade_triggers")

# ============================================================
# SECTION 11: NEW TABLES (4 additions from SPEC 0.1)
# ============================================================

def gen_loans_portfolio(entities_df, cp_df):
    """80K loans — critical for NSFR RSF and LCR inflows."""
    n = 80000
    loan_types = rng.choice(
        ["CORPORATE","RETAIL","RESIDENTIAL_MORTGAGE","BANK","TRADE_FINANCE"],
        size=n, p=[0.30, 0.25, 0.30, 0.10, 0.05]
    )
    amounts  = rng.lognormal(np.log(500000), 1.5, size=n)
    amounts  = np.clip(amounts, 10000, 5e9)

    maturity_years = np.where(
        loan_types == "RESIDENTIAL_MORTGAGE",
        rng.uniform(5, 30, n),
        np.where(loan_types == "CORPORATE", rng.uniform(1, 10, n),
                 np.where(loan_types == "RETAIL", rng.uniform(0.5, 7, n),
                          rng.uniform(0.1, 5, n)))
    )
    mat_dates = [(SNAP + timedelta(days=int(y*365))).isoformat() for y in maturity_years]

    buckets = []
    for y in maturity_years:
        d = y * 365
        if d <= 30:   buckets.append("0-30d")
        elif d <= 180: buckets.append("31-180d")
        elif d <= 365: buckets.append("181-365d")
        elif d <= 1825: buckets.append("1-5yr")
        else:           buckets.append(">5yr")

    performing = rng.random(n) > 0.045
    coll_type  = rng.choice(["SECURED","UNSECURED"], size=n, p=[0.55, 0.45])
    coll_hqla  = np.where(coll_type == "SECURED",
                          rng.choice(["L1","L2A","NONE"], size=n, p=[0.30,0.25,0.45]),
                          None)
    cp_ids = cp_df["counterparty_id"].values

    df = pd.DataFrame({
        "loan_id":                [f"LOAN_{i+1:08d}" for i in range(n)],
        "entity_id":              rng.choice(entities_df["entity_id"].values, size=n),
        "counterparty_id":        rng.choice(cp_ids, size=n),
        "loan_type":              loan_types,
        "amount_local":           np.round(amounts, 2),
        "amount_usd":             np.round(amounts, 2),
        "currency":               "USD",
        "maturity_date":          mat_dates,
        "residual_maturity_bucket":buckets,
        "performing_flag":        performing,
        "collateral_type":        coll_type,
        "collateral_hqla_level":  coll_hqla,
        "interest_rate":          np.round(rng.uniform(0.02, 0.12, n), 4),
        "snapshot_date":          snap_str(),
    })
    return write_csv(df, "loans_portfolio")

def gen_equity_capital(entities_df):
    rows = []
    capital_types = [
        ("TIER_1",  "COMMON_EQUITY",   30e9,  None,      "USD"),
        ("TIER_1",  "COMMON_EQUITY",   20e9,  None,      "EUR"),
        ("AT1",     "PREF_STOCK",      8e9,   None,      "USD"),
        ("AT1",     "HYBRID",          5e9,   None,      "GBP"),
        ("TIER_2",  "SUB_DEBT",        10e9,  "2035-06-15","USD"),
        ("TIER_2",  "SUB_DEBT",        6e9,   "2033-12-01","EUR"),
        ("TIER_2",  "HYBRID",          3e9,   "2031-06-15","GBP"),
    ]
    for ent in entities_df["entity_id"].values:
        for ctype, itype, amt, mat, ccy in capital_types:
            rows.append({
                "entity_id":       ent,
                "capital_type":    ctype,
                "instrument_type": itype,
                "amount":          round(amt * float(rng.uniform(0.15, 0.35)), 2),
                "currency":        ccy,
                "effective_date":  "2020-01-01",
                "maturity_date":   mat,
                "snapshot_date":   snap_str(),
            })
    return write_csv(pd.DataFrame(rows), "equity_capital")

def gen_trade_receivables_payables(entities_df, cp_df, instr_df):
    """60K unsettled trades — drives Current/Quick Ratio."""
    n = 60000
    asset_classes = rng.choice(["EQUITY","BOND","REPO","FX"], size=n, p=[0.35,0.30,0.25,0.10])
    t_plus_map    = {"EQUITY": 2, "BOND": 2, "REPO": 1, "FX": 2}

    trade_dates    = [(SNAP - timedelta(days=int(rng.integers(1,5)))).isoformat() for _ in range(n)]
    settlement_dates = [
        (SNAP + timedelta(days=t_plus_map[ac] - int(rng.choice([0,1,2])))).isoformat()
        for ac in asset_classes
    ]
    amounts = rng.lognormal(np.log(5e6), 1.2, size=n)
    amounts = np.clip(amounts, 50000, 2e9)

    instr_ids = instr_df["instrument_id"].values
    cp_ids    = cp_df["counterparty_id"].values

    df = pd.DataFrame({
        "settlement_id":   [f"SETT_{i+1:08d}" for i in range(n)],
        "entity_id":       rng.choice(entities_df["entity_id"].values, size=n),
        "counterparty_id": rng.choice(cp_ids, size=n),
        "direction":       rng.choice(["RECEIVABLE","PAYABLE"], size=n, p=[0.50,0.50]),
        "instrument_id":   rng.choice(instr_ids, size=n),
        "trade_date":      trade_dates,
        "settlement_date": settlement_dates,
        "amount_local":    np.round(amounts, 2),
        "currency":        rng.choice(["USD","EUR","GBP","JPY"], size=n, p=[0.55,0.25,0.12,0.08]),
        "asset_class":     asset_classes,
        "status":          rng.choice(["PENDING","PENDING","PENDING","FAILED"],
                                       size=n, p=[0.92,0.04,0.03,0.01]),
        "snapshot_date":   snap_str(),
    })
    return write_csv(df, "trade_receivables_payables")

# ============================================================
# SECTION 12: VALIDATE LCR/NSFR ESTIMATES
# ============================================================

def validate_ratios(data):
    print("\n" + "="*60)
    print("QUICK LCR/NSFR VALIDATION (indicative, pre-Silver enrichment)")
    print("="*60)

    nostro  = data["nostro_balances"]["balance_usd"].sum()
    cbf     = data["central_bank_facilities"]["undrawn"].sum() * 0.0
    sec_inv = data["securities_inventory"]
    ac      = data["asset_classifications"].set_index("instrument_id")

    def adjusted_hqla(row):
        iid = row.get("instrument_id","")
        if iid not in ac.index: return 0
        hl  = ac.loc[iid, "hqla_level"]
        hc  = float(ac.loc[iid, "haircut_pct"])
        mv  = float(row.get("market_value", 0))
        if hl in ["L1","L2A","L2B"] and not row.get("encumbrance_flag", True):
            return mv * (1 - hc)
        return 0

    total_hqla_securities = sec_inv.apply(adjusted_hqla, axis=1).sum()
    total_hqla = nostro + total_hqla_securities
    print(f"  Nostro cash (L1):       ${nostro/1e9:>8.1f}B")
    print(f"  Securities HQLA:        ${total_hqla_securities/1e9:>8.1f}B")
    print(f"  Total HQLA (est.):      ${total_hqla/1e9:>8.1f}B")

    retail_out  = data["retail_deposits"]["amount"].sum() * 0.07
    sme_out     = data["sme_deposits"]["amount"].sum() * 0.15
    uwf         = data["unsecured_wholesale_funding"]
    short_uwf   = uwf[pd.to_datetime(uwf["maturity_date"]) <= pd.Timestamp(SNAP + timedelta(days=30))]
    wholesale_out = short_uwf["amount"].sum() * 0.60
    repo_df     = data["repos"]
    repo_out    = repo_df[repo_df["direction"] == "REPO"]["notional"].sum() * 0.20
    deriv_out   = data["derivative_positions"]["mtm"].clip(upper=0).abs().sum() * 0.10
    total_out   = retail_out + sme_out + wholesale_out + repo_out + deriv_out
    print(f"\n  Retail outflows (est.): ${retail_out/1e9:>8.1f}B")
    print(f"  SME outflows (est.):    ${sme_out/1e9:>8.1f}B")
    print(f"  Wholesale out (est.):   ${wholesale_out/1e9:>8.1f}B")
    print(f"  Repo outflows (est.):   ${repo_out/1e9:>8.1f}B")
    print(f"  Deriv outflows (est.):  ${deriv_out/1e9:>8.1f}B")
    print(f"  Total outflows (est.):  ${total_out/1e9:>8.1f}B")

    rev_repos   = repo_df[repo_df["direction"] == "REVERSE_REPO"]["notional"].sum() * 0.90
    loan_in     = data["loans_portfolio"][data["loans_portfolio"]["performing_flag"] == True]["amount_local"].sum() * 0.50 * 0.05
    inflow_cap  = total_out * 0.75
    total_in    = min(rev_repos + loan_in, inflow_cap)
    net_out     = total_out - total_in
    lcr         = (total_hqla / net_out * 100) if net_out > 0 else float("inf")

    print(f"\n  Reverse repo inflows:   ${rev_repos/1e9:>8.1f}B")
    print(f"  Loan inflows (est.):    ${loan_in/1e9:>8.1f}B")
    print(f"  Inflow cap (75%):       ${inflow_cap/1e9:>8.1f}B")
    print(f"  Total inflows (capped): ${total_in/1e9:>8.1f}B")
    print(f"  Net cash outflows:      ${net_out/1e9:>8.1f}B")
    print(f"\n  *** ESTIMATED LCR: {lcr:.0f}% (target > 100%) ***")

    equity   = data["equity_capital"]["amount"].sum()
    loans    = data["loans_portfolio"]["amount_usd"].sum() * 0.65
    l1_rsf   = total_hqla_securities * 0.05
    other_rsf= sec_inv["market_value"].sum() * 0.15
    total_asf = equity + data["retail_deposits"]["amount"].sum() * 0.90
    total_rsf = loans + l1_rsf + other_rsf
    nsfr = (total_asf / total_rsf * 100) if total_rsf > 0 else float("inf")
    print(f"  *** ESTIMATED NSFR:  {nsfr:.0f}% (target > 100%) ***")
    print("="*60)

# ============================================================
# SECTION 13: MAIN
# ============================================================

if __name__ == "__main__":
    print("="*60)
    print("SPEC 1.1: Generating Bronze Layer Data")
    print(f"  Snapshot date: {SNAP}")
    print(f"  Random seed:   {SEED}")
    print("="*60 + "\n")

    print("--- Reference Tables ---")
    entities_df   = gen_legal_entities()
    currencies_df = gen_currencies()
    gen_business_lines()
    gen_regulatory_runoff_factors()
    gen_repo_rollover_assumptions()
    cp_df         = gen_counterparties()

    print("\n--- Instruments ---")
    treasury_df   = fetch_treasury_instruments()
    instr_df      = gen_instruments(treasury_df)
    ac_df         = gen_asset_classifications(instr_df)
    gen_prepayment_assumptions(instr_df)

    print("\n--- HQLA Assets ---")
    nostro_df     = gen_nostro_balances(entities_df, currencies_df)
    gen_central_bank_facilities(entities_df)
    gen_securities_inventory(instr_df, entities_df)
    gen_collateral_agreements(cp_df)
    gen_collateral_positions(instr_df, entities_df, cp_df)

    print("\n--- Repos & Securities Lending ---")
    repos_df      = gen_repos(instr_df, cp_df, entities_df)
    gen_securities_lending(instr_df, cp_df, entities_df)

    print("\n--- Derivatives ---")
    deriv_df      = gen_derivative_positions(cp_df, entities_df)
    gen_derivative_cash_flows(deriv_df)
    gen_derivative_collateral_calls(deriv_df)
    gen_isda_csa(cp_df)
    gen_potential_valuation_changes(instr_df)

    print("\n--- Wholesale Funding ---")
    uwf_df        = gen_unsecured_wholesale_funding(entities_df, cp_df)
    gen_interbank_deposits(entities_df, cp_df)

    print("\n--- Retail & SME Deposits (large tables) ---")
    retail_df     = gen_retail_deposits(entities_df)
    sme_df        = gen_sme_deposits(entities_df, cp_df)
    gen_deposit_stability_indicators(retail_df, sme_df)

    print("\n--- Credit & Liquidity Facilities ---")
    gen_committed_facilities_given(entities_df, cp_df)
    gen_committed_facilities_received(entities_df, cp_df)
    gen_trade_finance(entities_df, cp_df)

    print("\n--- FX & Cash Management ---")
    gen_vostro_balances(entities_df, cp_df)
    gen_fx_swaps(entities_df, cp_df)
    gen_payment_flows(entities_df)

    print("\n--- Off-Balance Sheet ---")
    gen_contingent_funding_obligations(entities_df)
    gen_debt_buyback_obligations(entities_df, instr_df)
    gen_downgrade_triggers(entities_df, cp_df)

    print("\n--- New Tables (SPEC 0.1 additions) ---")
    loans_df      = gen_loans_portfolio(entities_df, cp_df)
    gen_equity_capital(entities_df)
    gen_trade_receivables_payables(entities_df, cp_df, instr_df)

    print("\n--- Validation ---")
    all_data = {
        "nostro_balances":          pd.read_csv(BRONZE_DIR / "nostro_balances.csv"),
        "securities_inventory":     pd.read_csv(BRONZE_DIR / "securities_inventory.csv"),
        "asset_classifications":    pd.read_csv(BRONZE_DIR / "asset_classifications.csv"),
        "retail_deposits":          pd.read_csv(BRONZE_DIR / "retail_deposits.csv"),
        "sme_deposits":             pd.read_csv(BRONZE_DIR / "sme_deposits.csv"),
        "unsecured_wholesale_funding": pd.read_csv(BRONZE_DIR / "unsecured_wholesale_funding.csv"),
        "repos":                    pd.read_csv(BRONZE_DIR / "repos.csv"),
        "derivative_positions":     pd.read_csv(BRONZE_DIR / "derivative_positions.csv"),
        "loans_portfolio":          pd.read_csv(BRONZE_DIR / "loans_portfolio.csv"),
        "equity_capital":           pd.read_csv(BRONZE_DIR / "equity_capital.csv"),
    }
    validate_ratios(all_data)

    total = sum(
        len(pd.read_csv(f))
        for f in BRONZE_DIR.glob("*.csv")
    )
    print(f"\nTotal Bronze rows generated: {total:,}")
    print(f"CSV files written to: {BRONZE_DIR}/")
    print("\nSPEC 1.1 COMPLETE ✓")
