# Architecture

## Overview

The Liquidity Analytics Demo is built on a **Medallion architecture** inside a single
Snowflake database (`LIQUIDITY_DEMO`). Data flows from raw Bronze positions through
enriched Silver layers to calculation-ready Gold aggregations, which are then consumed
by 5 independent compute frameworks.

---

## Medallion Layers

```
┌─────────────────────────────────────────────────────────────────────────────┐
│  BRONZE  (38 tables, ~1.3M rows)                                            │
│  Raw positions — loaded once via COPY INTO                                  │
│                                                                             │
│  Securities · Deposits · Repos · Derivatives · Loans · Collateral          │
│  Counterparties · FX Swaps · Trade Finance · Payment Flows · ...           │
└────────────────────────────┬────────────────────────────────────────────────┘
                              │  Dynamic Tables (5-min target lag)
┌─────────────────────────────▼────────────────────────────────────────────────┐
│  SILVER  (8 Dynamic Tables)                                                  │
│  Enriched, joined, classified — all joins pre-computed                      │
│                                                                             │
│  ENRICHED_SECURITIES  ENRICHED_DEPOSITS   ENRICHED_REPOS                   │
│  ENRICHED_DERIVATIVES ENRICHED_LOANS      ENRICHED_FACILITIES              │
│  ENRICHED_WHOLESALE_FUNDING               ENRICHED_CAPITAL                 │
└────────────────────────────┬────────────────────────────────────────────────┘
                              │  Dynamic Tables (15-min target lag)
┌─────────────────────────────▼────────────────────────────────────────────────┐
│  GOLD  (10 Dynamic Tables)                                                   │
│  Aggregated, calculation-ready — no joins needed by compute layer           │
│                                                                             │
│  LCR_INPUTS          HQLA_BY_LEVEL        OUTFLOWS_BY_CATEGORY             │
│  INFLOWS_BY_CATEGORY NSFR_INPUTS          TRADITIONAL_RATIO_INPUTS         │
│  WAM_WAL_INPUTS      COUNTERPARTY_HQLA    SCENARIO_ADJUSTMENTS             │
│  ENTITY_METRICS                                                             │
└────────────────────────────┬────────────────────────────────────────────────┘
                              │  Compute Layer (5 frameworks)
             ┌────────────────┼───────────────────┐
             ▼                ▼                   ▼
    ┌─────────────────┐  ┌─────────┐  ┌────────────────────┐
    │  PySpark        │  │ Polars  │  │  Snowpark Python   │
    │  Spark Connect  │  │         │  │  (native Snowflake)│
    └─────────────────┘  └─────────┘  └────────────────────┘
             ▼                ▼                   ▼
    ┌─────────────────┐  ┌─────────┐
    │  Scala Spark    │  │  Modin  │
    │  snowpark-submit│  │  Pandas │
    └─────────────────┘  └─────────┘
                              │
┌─────────────────────────────▼────────────────────────────────────────────────┐
│  RESULTS  (4 tables)                                                         │
│                                                                             │
│  LCR_FRAMEWORK_RESULTS       (5 frameworks × 15 entity-currency combos)     │
│  NSFR_FRAMEWORK_RESULTS      (5 × 15)                                       │
│  TRADITIONAL_RATIOS_FRAMEWORK_RESULTS  (5 × 13)                             │
│  WAM_WAL_FRAMEWORK_RESULTS   (5 × 15 × 3 HQLA levels)                       │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Scenario Engine

```
Gold Layer
    │
    │  CREATE_SCENARIO stored procedure
    │  ↓ Zero-Copy Clone of 6 Gold tables into transient schema
    │
┌───▼───────────────────────────────────┐
│  SCN_BASEL_STRESS  (transient schema) │  ← instant clone, ~0 extra storage
│  SCN_RATE_SHOCK_300BP                 │    until data is modified
│  SCN_COMBINED_STRESS                  │
│  SCN_BAU                              │
└───────────────────────────────────────┘
    │
    │  Scenario calculations overwrite cloned tables
    │  Results written to SCENARIOS.SCENARIO_LCR_RESULTS
    │
┌───▼──────────────────────┐
│  SCENARIOS schema         │
│  SCENARIOS table          │
│  SCENARIO_LCR_RESULTS     │
│  SCENARIO_COMPARISON view │
└──────────────────────────┘
```

---

## Intelligence Layer

```
RESULTS + GOLD tables
    │
    │  Cortex Analyst semantic view
    │  LIQUIDITY_DEMO.RESULTS.LIQUIDITY_ANALYTICS
    │  (7 tables, 5 metrics, 10 verified queries)
    │
┌───▼──────────────────────────────────┐
│  Streamlit App                        │
│  LIQUIDITY_DEMO.STREAMLIT             │
│  ─────────────────────────────────── │
│  Page 1: Overview                     │
│  Page 2: Framework Comparison         │
│  Page 3: Scenario Analysis            │
│  Page 4: Performance Benchmarks       │
│  Page 5: Regulatory Dashboard         │
│  Page 6: Ask Liquidity (Cortex AI)    │
└──────────────────────────────────────┘
```

---

## Snowflake Object Inventory

| Schema | Type | Count | Notes |
|--------|------|-------|-------|
| BRONZE | Tables | 38 | ~1.3M rows, clustered |
| SILVER | Dynamic Tables | 8 | 5-min lag, enriched |
| GOLD | Dynamic Tables | 10 | 15-min lag, aggregated |
| RESULTS | Tables | 4 | Written by compute frameworks |
| SCENARIOS | Tables + Views | 2 + 2 | ZCC-based stress tests |
| STREAMLIT | Streamlit App | 1 | 6 pages, Streamlit 1.35.0 |

---

## Compute Infrastructure

| Component | Snowflake Object | Size |
|-----------|-----------------|------|
| General compute | `COMPUTE_WH` (XS) | XS, auto-suspend 60s |
| Spark + frameworks | `LIQUIDITY_WH` (M) | Medium, auto-suspend 60s |
| Scala Spark | `LIQUIDITY_SPARK_POOL` | CPU_X64_XS compute pool |

---

## Data Flow Timing

```
Bronze ingest (one-time):    ~8 minutes
Silver DT first refresh:     ~2 minutes
Gold DT first refresh:       ~1 minute
LCR calc (Snowpark):         ~18 seconds
LCR calc (PySpark):          ~40 seconds
LCR calc (Polars):           ~48 seconds
LCR calc (Scala Spark):      ~35 seconds (JAR submit)
Scenario creation (ZCC):     ~3 seconds
```
