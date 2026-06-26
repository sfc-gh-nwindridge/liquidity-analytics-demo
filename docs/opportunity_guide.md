# Opportunity Guide — Liquidity Analytics Demo

Who to show this demo to, how to qualify the opportunity, and when to call in help.

---

## Ideal Customer Profile (ICP)

### Tier 1 — Perfect Fit

| Signal | Detail |
|--------|--------|
| **Industry** | Tier 1 or Tier 2 investment bank, G-SIB, universal bank |
| **Data in Snowflake** | Already stores position/risk data in Snowflake |
| **Uses Databricks** | Active Databricks contract for analytics/compute |
| **Regulatory obligation** | Basel III LCR/NSFR reporting to regulators |
| **Team structure** | Separate Strats/Quants team with PySpark or Scala Spark code |

**Why this is perfect**: The core proof point (Spark runs on Snowflake, zero data
movement) is immediately relevant and differentiates directly from the incumbent.

### Tier 2 — Strong Fit

| Signal | Detail |
|--------|--------|
| **Industry** | Regional bank, insurance company (ILAAP/ORSA liquidity), asset manager |
| **Analytics modernisation** | Moving from on-prem SAS/R/Excel-based LCR to Python |
| **Cloud migration** | Migrating risk systems to cloud; evaluating compute platforms |
| **Python-first quant team** | No Spark, but uses Polars/Pandas for analytics |

### Tier 3 — Possible but Needs Adaptation

| Signal | Detail |
|--------|--------|
| **Industry** | Corporate treasury, broker-dealer |
| **Use case variant** | Intraday liquidity monitoring, collateral optimisation |
| Note | Demo would need scenario and metric customisation |

---

## Disqualification Signals

Stop and reassess if:

- **No Snowflake footprint**: Data is entirely on-prem or in a competing cloud DW.
  This becomes a Snowflake platform sale first — not a compute workload demo.

- **No regulatory LCR obligation**: If the customer isn't a regulated bank (e.g. FinTech),
  the LCR framing doesn't resonate. Consider adapting to a different risk metric.

- **Greenfield compute platform (no Databricks, no legacy code)**: The code portability
  proof point is irrelevant. Lead with Snowpark + Cortex Analyst instead.

- **Decision already made**: Databricks contract signed, in implementation phase.
  Park for 12–18 months and re-engage at renewal.

---

## Qualification Signals — What to Listen For

In discovery calls or account team briefings, these phrases are green lights:

| Customer says | Why it matters |
|--------------|----------------|
| *"We use PySpark for our LCR calc"* | Direct code portability proof point |
| *"We're evaluating Databricks for compute"* | Competitive displacement opportunity |
| *"Our data is in Snowflake but compute is elsewhere"* | Zero-movement is the killer argument |
| *"We have a Strats team that maintains the calc"* | Technical audience for the deep dive |
| *"Scenario analysis takes too long / too much storage"* | ZCC is the answer |
| *"The regulator wants us to improve our stress testing"* | Urgency + budget driver |
| *"We need to explain the results to Model Risk / Audit"* | Cortex Analyst auditability story |
| *"We're trying to consolidate vendors"* | Single-platform TCO argument |

---

## Stakeholder Map

| Stakeholder | Their concern | Demo section to emphasise |
|-------------|--------------|--------------------------|
| Head of Liquidity Risk | Compliance, accuracy, speed of results | Sections 4, 5, 7 |
| CFO / Head of Finance | Cost, vendor consolidation, TCO | Sections 6, 8 |
| Head of Risk Technology | Platform architecture, DevOps, security | Section 2, devops_playbook.md |
| Quants / Strats | Code portability, formula correctness, file-based flows | Sections 3, 4 + faq.md |
| Model Risk | Result auditability, framework parity, validation | Sections 3, 4 + calculations.md |
| Procurement | Contract value, competitive pricing | snowflake_vs_databricks.md §7 |

---

## Deal Sizing Guidance

| Account Type | Estimated Incremental ACV | Notes |
|--------------|--------------------------|-------|
| Large G-SIB (Tier 1) with full Databricks displacement | $500K–$2M+ | Compute + storage + AI licensing |
| Mid-size bank, Spark Connect add-on to existing Snowflake | $100K–$500K | Incremental compute and Cortex credits |
| Regional bank / new Snowflake customer | $200K–$800K | Platform sale + compute |

**Note**: Engage your SE manager and the FSI specialist team for formal sizing.
These are directional ranges only.

---

## Competitive Context

### Why customers choose Databricks for this use case today

1. **Legacy code base**: Existing PySpark/Scala Spark code — assumed to require Databricks
2. **ML adjacency**: Data scientists also use Databricks for model training → assumed "one platform"
3. **Spark brand recognition**: "If we're using Spark, we need Databricks"
4. **Incumbent relationship**: Databricks sold in first, before Snowflake proved compute capability

### How to reframe each reason

| Databricks reason | Snowflake reframe |
|------------------|------------------|
| Legacy PySpark code | Runs unchanged via Spark Connect — live demo available |
| ML adjacency | LCR/NSFR is a regulatory calculation, not an ML workload |
| Spark brand | Spark runs on Snowflake. The platform changed, the Spark API didn't. |
| Incumbent relationship | When does the Databricks contract renew? What's the total cost including egress? |

---

## Recommended Next Steps After the Demo

### If the demo lands well

1. **Offer a 2-week technical pilot**: Customer's own LCR code + their own data (subset)
   run on Snowflake. No rewrites. Prove portability with their actual scripts.

2. **Set up a framework parity test**: Run their existing Databricks notebook and the
   Snowflake version side by side. Compare outputs and execution time.

3. **Quantify the TCO**: Work with AE to model egress costs, Databricks license
   costs, and storage duplication costs vs Snowflake-only.

### If the customer is still hesitant

1. **Leave the SE enablement package**: Hand over `docs/snowflake_vs_databricks.md`
   and the setup guide. Let the technical champion review at their own pace.

2. **Schedule a follow-up with the Strats team**: Quants are often more receptive than
   management. A 1-hour technical deep dive with the calculation team is often the
   turning point.

3. **Engage the FSI specialist team**: For G-SIBs and Tier 1 banks, bring in
   Snowflake's financial services specialists for regulatory nuance and relationship depth.

---

## Handoff Process

When to bring in additional resources:

| Situation | Resource to engage |
|-----------|-------------------|
| Customer wants a full POC / pilot | SE lead + Solution Architect |
| Regulatory compliance deep dive (Basel IV, FRTB) | FSI Specialist SE |
| Enterprise contract negotiation | AE + Deal Desk |
| Data migration from on-prem required | Professional Services |
| Model Risk / Audit sign-off required | Trust & Safety team + Model documentation |
| Databricks contract displacement | Competitive Specialist + AE |
