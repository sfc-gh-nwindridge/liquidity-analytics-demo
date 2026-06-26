# SE Enablement Package — Liquidity Analytics Demo

**Asset owner**: Nick Windridge (`nwindridge`) — EMEA FSI SE
**Account**: Morgan Stanley ISG (primary)
**Reusable for**: Any investment bank, G-SIB, or regulated bank evaluating Snowflake
for compute-intensive regulatory analytics

---

## What This Asset Is

A fully deployable investment bank liquidity analytics platform built on Snowflake,
demonstrating that PySpark and Scala Spark code runs identically on Snowflake
via Spark Connect with zero data movement — the core proof point against Databricks.

**Primary competitive displacement**: Databricks as a compute layer for regulatory analytics.

---

## 5-Minute Orientation

If you have 5 minutes before a customer call, read this section.

### The One-Line Pitch

> *"Your PySpark and Scala Spark LCR/NSFR calculations run on Snowflake unchanged.
> Zero data movement. Five framework choices. Instant stress scenarios.
> Natural language compliance queries."*

### The Three Proof Points

1. **Code portability**: One import line changed in PySpark. Scala JAR submitted
   unchanged. Both produce identical LCR results to five other frameworks.

2. **Zero-Copy Clone scenarios**: A Basel Stress scenario drops group LCR from
   189% to 65% (regulatory breach). Created in <3 seconds. No data movement.

3. **Cortex Analyst**: Ask *"Are we compliant with both LCR and NSFR?"* in plain
   English. Get the answer in 3 seconds with the SQL shown for audit.

### The Key Numbers

| Metric | Value |
|--------|-------|
| Group LCR (BAU) | **189.4%** — compliant |
| Group NSFR (BAU) | **160.4%** — compliant |
| LCR under Basel Stress | **65.6%** — breach |
| LCR under Combined Stress | **56.7%** — worst case |
| Framework parity | **5/5 identical** |
| Demo balance sheet | ~$500B representative |

---

## Package Contents

### For Getting the Demo Running

| Resource | Purpose | Time to complete |
|----------|---------|-----------------|
| [docs/setup_guide.md](setup_guide.md) | Full step-by-step setup for a new account | 45–60 min |
| [scripts/setup.sh](../scripts/setup.sh) | One-command automated setup | 45–60 min unattended |
| [README.md](../README.md) | Quick start and repo overview | 5 min read |

### For Running the Demo

| Resource | Purpose |
|----------|---------|
| [docs/demo_script.md](demo_script.md) | Full 25-min presentation script with talking points |
| [docs/discovery_questions.md](discovery_questions.md) | Pre-meeting qualification questions |

### For Handling Customer Questions

| Resource | Purpose |
|----------|---------|
| [docs/snowflake_vs_databricks.md](snowflake_vs_databricks.md) | Head-to-head competitive comparison |
| [docs/faq.md](faq.md) | Technical FAQ for Quants, Risk Tech, Model Risk |
| [docs/calculations.md](calculations.md) | Basel III formula reference (LCR, NSFR, ratios, WAM/WAL) |

### For Customising the Demo

| Resource | Purpose |
|----------|---------|
| [docs/customisation_guide.md](customisation_guide.md) | Scale, rebrand, add scenarios/entities/calculations |
| [docs/scenario_guide.md](scenario_guide.md) | ZCC scenario design, add your own scenarios |
| [docs/architecture.md](architecture.md) | Full architecture diagram and object inventory |

### For Managing the Asset (SE / Manager)

| Resource | Purpose |
|----------|---------|
| [docs/devops_playbook.md](devops_playbook.md) | Branching, CI/CD, environments, PR process |
| [docs/git_integration_setup.md](git_integration_setup.md) | Snowflake native Git Integration |
| [docs/opportunity_guide.md](opportunity_guide.md) | ICP, qualification signals, deal sizing, handoff |

---

## Deployment Options

### Option A — Full automated setup (recommended for first-time SE)

```bash
git clone https://github.com/<org>/liquidity-demo.git
cd liquidity-demo
# Configure ~/.snowflake/connections.toml (see docs/setup_guide.md §3)
./scripts/setup.sh --connection my_demo_connection
```

Handles everything: warehouses, DDL, data generation, all 5 frameworks, scenarios,
Streamlit, semantic view, verification tests.

**Time**: ~45–60 minutes, mostly unattended.

### Option B — Use the existing demo account (fastest)

If you just need to show the demo without building fresh:

- **Account**: `gf50857.eu-central-1`
- **Connection**: `demo_nwindridge` (requires SE account access — contact Nick Windridge)
- **Streamlit URL**: `https://app.snowflake.com/SFSEEUROPE/demo_nwindridge/#/streamlit-apps/LIQUIDITY_DEMO.STREAMLIT.LIQUIDITY_ANALYTICS`

**Note**: PAT expires 2026-09-23. Contact Nick to refresh before using.

### Option C — Deploy to your own SE demo account

Follow Option A with your own `connections.toml`. The setup script is fully
parameterised — it deploys fresh into any target account.

---

## Audience Variants (Quick Reference)

| Audience | Time | Sections | Skip |
|----------|------|---------|------|
| Head of Liquidity / CFO (exec) | 20 min | 1, 5, 7, 8 | Sections 3–4 (code detail) |
| Quants / Strats | 35 min | 2, 3, 4, 6 | — add file-based mode |
| Risk Technology | 30 min | 2, 3, 6 | — add DevOps section |
| Full mixed audience | 30 min | All sections | — |

See `docs/demo_script.md` for exact talking points and what to click at each step.

---

## Key Objections and Where to Find Responses

| Objection | Resource |
|-----------|---------|
| "We've already invested in Databricks" | [snowflake_vs_databricks.md §1, §8](snowflake_vs_databricks.md) |
| "Databricks is better for ML" | [snowflake_vs_databricks.md §6](snowflake_vs_databricks.md) |
| "We need Scala Spark specifically" | [faq.md — Spark Connect section](faq.md) |
| "Can we trust the calculation results?" | [calculations.md](calculations.md) + [faq.md — Correctness](faq.md) |
| "How does ZCC compare to Delta Clone?" | [snowflake_vs_databricks.md §4](snowflake_vs_databricks.md) |
| "What's the total cost?" | [snowflake_vs_databricks.md §7](snowflake_vs_databricks.md) |

---

## Known Limitations

| Issue | Workaround |
|-------|-----------|
| Scala jobs emit `REGISTER_PENDING_SNOWPARK_SUBMIT_JOB` warnings | Show Snowsight → Services & Jobs instead of raw CLI logs |
| Cortex Analyst `assistant` role error if history corrupted | Clear chat using the "Clear conversation" button |
| Dynamic Tables take ~3 min on first refresh | Run `setup.sh` before the meeting starts |
| PAT token expires 2026-09-23 | Rotate in Snowsight before expiry; update `connections.toml` |
| `uv` not on PATH after install | Run `source ~/.bashrc` or `source ~/.zshrc` then retry |

---

## Feedback and Updates

Found a bug, added a new scenario, or have a better talking point?

1. Create a branch: `git checkout -b feature/your-change`
2. Make the change
3. Open a PR targeting `dev`
4. Tag `@nwindridge` for review

This keeps the asset maintained and improves it for the next SE who runs it.

---

## Contact

| Role | Contact |
|------|---------|
| Asset owner / questions | Nick Windridge — `nwindridge@snowflake.com` |
| FSI Specialist SE | [EMEA FSI SE team Slack channel] |
| Demo account access | Nick Windridge |
