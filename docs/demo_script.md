# Demo Script — Liquidity Analytics
## Snowflake Platform | Morgan Stanley ISG Proof of Concept

**Target audience**: Head of Liquidity Risk / Head of Finance (executive track)
or Quants / Strats (technical track) — variants noted throughout.

**Total time**: 25–30 minutes
**Pre-requisite**: All 5 frameworks have been run, all scenario results populated.
Open the Streamlit app before entering the room.

---

## Pre-Demo Checklist

- [ ] Streamlit app loaded and on Overview page
- [ ] Snowsight open in a second tab (for architecture + code portability section)
- [ ] `notebooks/scala/src/main/scala/.../LCRCalculation.scala` open in editor
- [ ] `notebooks/pyspark/lcr_calculation_pyspark.py` open in editor
- [ ] Snowsight → Monitoring → Services & Jobs open in third tab
- [ ] PAT token not expired (`snow connection test --connection demo_nwindridge`)

---

## Section 1 — Opening (2 minutes)

### Setting the Scene

> *"Thank you for making time. I want to focus this session on a specific question
> you raised in our last conversation: can Snowflake run your existing PySpark and
> Scala Spark liquidity calculations — without rewriting them, and without moving
> your data to Databricks?"*

> *"The short answer is yes. And today I'm going to prove it, using your own use case —
> 30-day LCR, NSFR, and stress scenario analysis — on a representative $500B balance
> sheet running on Snowflake."*

### Framing for Executives

> *"I'll show you three things. First, that your existing code runs here unchanged.
> Second, that you can run stress scenarios instantly without copying data anywhere.
> Third, that your analysts can ask questions about liquidity in plain English and
> get answers immediately — no SQL, no BI tool."*

### Framing for Quants / Strats

> *"I'll show you the exact same PySpark and Scala Spark code you'd run on Databricks
> running on Snowflake via Spark Connect. Same API, same results. Then I'll show you
> four additional framework options — Polars, Modin, and Snowpark — all producing
> identical LCR outputs. No data ever leaves Snowflake."*

---

## Section 2 — Architecture Overview (3 minutes)

**Switch to: Snowsight → second tab**

Navigate to **Data → Databases → LIQUIDITY_DEMO**

> *"This is the database. Notice the structure — Bronze, Silver, Gold, Results,
> Scenarios. This is a Medallion architecture, entirely within Snowflake."*

Click through the schemas briefly:

- **BRONZE** → *"38 tables, 1.3 million rows. Raw positions — securities, deposits,
  repos, derivatives, loans. This is where your trade data lands."*

- **SILVER** → *"8 Dynamic Tables. These refresh automatically every 5 minutes.
  All the enrichment happens here — HQLA classification, run-off rate assignment,
  counterparty lookup. No manual ETL."*

- **GOLD** → *"10 Dynamic Tables. 15-minute lag. Fully aggregated — LCR inputs,
  NSFR inputs, outflows by category. Ready to consume directly from any framework."*

> *"The key point: the data transformation pipeline runs continuously and automatically.
> When a new position hits Bronze, it flows through to Gold without you touching anything."*

### For Quants / Strats — add:

> *"Your quant team can also bypass the medallion entirely. We support file-based
> mode — you point the calculation scripts at a CSV on stage instead of a table,
> and the code path is identical. So your existing flat-file workflows keep working."*

---

## Section 3 — Code Portability Proof (5 minutes)

**Switch to: code editor with both files side by side**

Show `notebooks/pyspark/lcr_calculation_pyspark.py` and
`notebooks/scala/src/main/scala/com/snowflake/liquidity/LCRCalculation.scala`

### PySpark

Point to lines at the top of the PySpark file:

```python
from snowflake import snowpark_connect
spark = snowpark_connect.init_spark_session()
```

> *"This is the only Snowflake-specific line in the entire file. One import, one
> session call. Everything below this — the DataFrame transformations, the LCR
> formula, the inflow cap — is identical to what you'd run on Databricks."*

Scroll through the calculation logic briefly, pointing to:

```python
hqla_df = spark.sql("SELECT * FROM LIQUIDITY_DEMO.GOLD.HQLA_BY_LEVEL")
nco = outflows - F.least(inflows, outflows * 0.75)
lcr_ratio = total_hqla / nco
```

> *"Standard PySpark. Reading from your Gold tables, applying the Basel III formula —
> HQLA over Net Cash Outflows, inflows capped at 75% of outflows — writing results
> back to Snowflake. This is your Strats team's code, running in your data platform."*

### Scala Spark

Switch to `LCRCalculation.scala`:

```scala
val spark = SparkSession.builder().appName("LCR_Calculation_ScalaSpark").getOrCreate()
val hqlaRawDf = spark.sql(s"SELECT * FROM $DATABASE.GOLD.HQLA_BY_LEVEL")
```

> *"Same structure. `getOrCreate()` — standard Spark session. The same SQL, the same
> DataFrame API. Scala instead of Python, but structurally identical. If you have
> Scala Spark jobs running on Databricks today, they run here."*

> *"The JAR is compiled with SBT, uploaded to a Snowflake stage, and submitted
> to a Snowpark compute pool. From your team's perspective, the code didn't change.
> The platform did."*

**Switch to: Snowsight → Monitoring → Services & Jobs**

> *"And this is where you monitor it. Snowsight shows the job status, start time,
> duration, logs — everything you'd expect. No separate Databricks workspace to
> manage, no separate billing, no data movement."*

---

## Section 4 — Multi-Framework Comparison (5 minutes)

**Switch to: Streamlit app → Framework Comparison page**

Select **LCR** from the calculation dropdown.

> *"Here's the headline result. Five frameworks. Every one of them calculated
> the same Group LCR — 189.4%. To one decimal place. Identical."*

Point to the framework comparison table:

| Framework | Group LCR | HQLA | NCO | Execution |
|-----------|-----------|------|-----|-----------|
| SNOWPARK | 189.4% | $161.3B | $85.2B | ~18s |
| PYSPARK | 189.4% | $161.3B | $85.2B | ~40s |
| SCALA_SPARK | 189.4% | $161.3B | $85.2B | ~35s |
| POLARS | 189.4% | $161.3B | $85.2B | ~48s |
| MODIN | 189.4% | $161.3B | $85.2B | ~42s |

> *"This is the proof. It's not a claim — it's a live result. The same calculation,
> the same data, five different execution engines, identical outputs."*

### For Executives — emphasise:

> *"What this means for you: you don't have to choose a single framework and commit
> to it forever. Your Spark teams keep their code. Your Python quants use Polars or
> Pandas. Your Snowflake-native developers use Snowpark. All on the same platform,
> all reading the same data."*

### For Quants / Strats — emphasise:

> *"Notice Snowpark is fastest — 18 seconds. That's because it runs natively on
> the Snowflake query engine with no serialisation overhead. PySpark is 40 seconds
> — still well within acceptable range for a 30-day LCR run. The choice of framework
> is a developer preference, not a performance compromise."*

### Entity-Level Drill Down

Scroll down to entity-level results:

> *"And notice this — Group LCR is 189%, but ENTITY_04 in EUR is at 24%. That's
> a genuine compliance breach at the subsidiary level. This is the kind of insight
> that matters to your Head of Liquidity."*

> *"The group number is fine. But the regulator looks at entity-level. Snowflake
> makes it trivial to drill from group to entity to currency in the same query."*

---

## Section 5 — Scenario Analysis (5 minutes)

**Switch to: Streamlit app → Scenario Analysis page**

Select **Basel Stress** scenario.

> *"Now let's talk about what regulators actually care about — stress testing."*

> *"Basel III requires you to model a 30-day liquidity stress event. What happens
> to your LCR if retail deposits run off at 5 times the normal rate? If wholesale
> counterparties withdraw at 2.5 times? That's the Basel Stress scenario."*

Show the BAU vs Stress comparison:

| | BAU | Basel Stress | Change |
|-|-----|-------------|--------|
| Group LCR | 189.4% | 65.6% | −123.8pp |
| HQLA | $161.3B | $159.2B | −$2.1B |
| Net Cash Outflows | $85.2B | $242.8B | +$157.6B |
| Status | COMPLIANT | **NON-COMPLIANT** | |

> *"That's a dramatic result. The stress scenario drives Net Cash Outflows from
> $85 billion to $243 billion — nearly 3× — while HQLA barely moves. LCR falls
> from 189% to 65%. The bank would breach its regulatory minimum."*

> *"This is exactly the information your Board and regulators need to see."*

### Zero-Copy Clone — the key differentiator

> *"Now let me tell you how that scenario was created — because this is where
> Snowflake has a genuine advantage over Databricks."*

> *"We used a feature called Zero-Copy Clone. When I ran the Basel Stress scenario,
> Snowflake instantly created an isolated copy of the Gold layer — all 10 tables —
> in under 3 seconds. No data was physically copied. It uses metadata pointers until
> you actually change something."*

> *"Then we applied the stress multipliers to the cloned tables and recalculated.
> The production Gold layer was untouched the entire time."*

> *"On Databricks, to do the same thing you'd need to: copy your data out of
> Snowflake, create Delta Lake clones, apply stress parameters, run your Spark jobs,
> and copy results back. That's egress cost, sync lag, and operational complexity —
> for every scenario run."*

> *"Here, it's a single stored procedure call."*

### Combined Stress

If time allows, switch to **Combined Stress**:

> *"And if we combine the bank run with a 300 basis point rate shock simultaneously —
> the Combined Stress scenario — LCR falls to 56.7%. That's your worst-case planning
> number. Instantly available, no data movement."*

---

## Section 6 — Performance Benchmarks (3 minutes)

**Switch to: Streamlit app → Performance Benchmarks page**

> *"A natural question is: how does Snowflake compare to Databricks on raw
> compute performance for this type of work?"*

Point to the execution time chart:

> *"For the LCR calculation on this dataset — 1.3 million raw positions aggregated
> to Gold inputs — Snowpark takes 18 seconds, PySpark via Spark Connect takes 40
> seconds. Both are well within any practical SLA for a daily regulatory run."*

> *"But raw execution time is the wrong comparison. The real cost comparison
> should include data movement. If your LCR data lives in Snowflake, running it
> on Databricks means: egress charges to move data out of Snowflake, Databricks
> compute charges to run the calculation, potential ingress charges to write results
> back, and the operational burden of keeping two platforms synchronised."*

> *"Snowflake eliminates all of that. The data is already here. The compute is here.
> There is no movement."*

### For Executives — simplify to:

> *"The total cost of ownership for a Databricks-based liquidity platform is higher
> than it appears. Every time you run a calculation, you're paying to move data.
> Snowflake eliminates that cost entirely."*

---

## Section 7 — Snowflake Intelligence / Ask Liquidity (3 minutes)

**Switch to: Streamlit app → Ask Liquidity page**

> *"Finally, let me show you something that's going to matter to your Head of
> Liquidity, your CFO, and frankly your regulators."*

Click the suggested question: **"Are we compliant with both LCR and NSFR?"**

Wait for the result to load, then point to:

```
LCR   189.4%   Minimum 100%   COMPLIANT ✓
NSFR  160.4%   Minimum 100%   COMPLIANT ✓
```

> *"That's a natural language question. No SQL. No BI tool configuration. No
> analyst in the loop. The answer is immediate, it's accurate, and it shows the
> regulatory minimum alongside the actual value."*

Click: **"Show me the impact of the Basel Stress scenario on LCR"**

> *"Now I'm asking about a stress scenario in plain English. The system understands
> what Basel Stress means — because we defined a semantic model that gives Cortex
> Analyst the business context: what LCR means, what the scenarios are, what
> compliance looks like."*

> *"This is Snowflake Cortex Analyst — it converts natural language to SQL against
> your semantic view, executes it, and returns the results. The generated SQL is
> visible if you want to audit it."*

Expand **View generated SQL** to show the query.

> *"Every answer is traceable. The SQL is right there. Your quants can review it,
> your model validators can audit it. This isn't a black box."*

### For Executives:

> *"Imagine your Head of Liquidity asking this question at 7am, before markets open,
> from their phone. That's what this enables."*

---

## Section 8 — Wrap-Up (2 minutes)

**Stay on Ask Liquidity page or switch back to Overview**

### Summary

> *"Let me recap what we've just seen."*

> *"One: Code portability. Your PySpark and Scala Spark code runs on Snowflake
> via Spark Connect. No rewrites. One changed import line."*

> *"Two: Framework choice. Five frameworks, five execution paths, one result. Your
> teams can use whatever they're most productive with — Spark, Polars, Pandas, Snowpark."*

> *"Three: Zero data movement. Every calculation ran inside Snowflake. No egress,
> no sync, no stale data. The dynamic tables kept Gold fresh automatically."*

> *"Four: Instant scenario isolation. Zero-Copy Clone created four stress environments
> in seconds. No Databricks cluster, no data copy, no latency."*

> *"Five: Natural language analytics. Your Head of Liquidity can ask compliance
> questions in plain English and get auditable, SQL-backed answers immediately."*

### Addressing the Databricks Objection Directly

> *"I know the conversation has been framed as Snowflake versus Databricks for
> compute. My view is that's a false choice. The question is: where should your
> data live, and where should compute run?"*

> *"If your data is in Snowflake — and it is — then running compute on Databricks
> means you're paying to move your own data in and out of your own platform, every
> single time. That's not a technical win. That's operational complexity and cost."*

> *"Snowflake gives you Spark. It gives you Python. It gives you Scala. And it
> keeps your data exactly where it is."*

### Next Steps

> *"What I'd like to do next is take one of your actual LCR calculation scripts —
> not synthetic data, your real code — and run it here. That's the ultimate proof of
> concept. Can we set up a 2-week technical pilot with your Strats team?"*

---

## Objection Handling Reference

### "We've already invested in Databricks"

> *"I understand. The investment in Databricks is in compute infrastructure and
> potentially some code. Spark Connect means that code investment is portable —
> it runs here without rewriting. The question is whether you want to maintain
> two platforms, or consolidate onto the one where your data already lives."*

### "Databricks is better for ML/model training"

> *"For pure ML training on very large datasets, Databricks has strengths. But
> liquidity risk is a regulatory calculation use case, not a model training use case.
> LCR, NSFR, stress testing — these are deterministic formulas running on structured
> positions data. That's exactly what Snowflake is designed for."*

### "We need Spark for complex transformations"

> *"You have Spark here. PySpark via Spark Connect, Scala via snowpark-submit.
> The transformations you showed me in your notebooks — they run unchanged."*

### "How does Snowflake handle the data volume?"

> *"This demo runs on 1.3 million rows — representative of a single entity's
> daily position file. Snowflake is built for petabyte scale. The Dynamic Tables,
> the warehouse auto-scaling, the query optimiser — all of that scales transparently.
> You'd size the warehouse to your SLA, not your data volume."*

### "What about our on-prem / hybrid data?"

> *"Snowflake supports external stages, Kafka connectors, and REST-based ingestion.
> Whatever your upstream source, the data can land in Bronze. The calculation layer
> we've shown you sits entirely within Snowflake from that point."*

### "The results look the same, but can we trust them?"

> *"Great question — this is exactly why we built the multi-framework architecture.
> Five independent implementations, five independent execution engines, identical
> results to one decimal place. That's your model validation built in. If any
> framework diverged, the Framework Comparison page would show it immediately."*

---

## Audience Customisation Guide

### Head of Liquidity (Executive)

- **Emphasise**: Sections 1, 5, 7, 8
- **Skip or fast-forward**: Section 3 (code detail), most of Section 4
- **Key message**: Compliance at 189%, stress scenarios show Basel breach, AI answers executive questions immediately
- **Time**: 20 minutes

### Head of Finance (CFO)

- **Emphasise**: Sections 1, 5, 6, 8
- **Key message**: Elimination of data movement costs, single platform, Total Cost of Ownership
- **Avoid**: Deep technical detail in Sections 3–4

### Quants / Strats

- **Emphasise**: Sections 2, 3, 4, 6
- **Add**: Show the file-based mode (`DATA_MODE=file`) — *"Your flat-file workflow still works"*
- **Add**: Show `docs/calculations.md` for Basel III formula reference — validates correctness
- **Key message**: Same code, same results, five framework choices, files still work
- **Time**: 35 minutes (allow questions throughout Section 3–4)

### Risk Technology / IT Architecture

- **Emphasise**: Sections 2, 3, 6, and DevOps (mention `docs/devops_playbook.md`)
- **Add**: Show CI/CD pipeline (`.github/workflows/liquidity-demo-ci.yml`)
- **Key message**: Full DevOps story, GitHub integration, automated testing, no separate compute platform to manage

---

## Demo Environment Quick Reference

| Item | Value |
|------|-------|
| Streamlit URL | `https://app.snowflake.com/SFSEEUROPE/demo_nwindridge/#/streamlit-apps/LIQUIDITY_DEMO.STREAMLIT.LIQUIDITY_ANALYTICS` |
| Account | `gf50857.eu-central-1` |
| Database | `LIQUIDITY_DEMO` |
| Group LCR (BAU) | **189.4%** |
| Group NSFR (BAU) | **160.4%** |
| Basel Stress LCR | **65.6%** (non-compliant) |
| Combined Stress LCR | **56.7%** (non-compliant) |
| Entity with lowest LCR | **ENTITY_04 / EUR — 24%** |
| Balance sheet size | ~$500B (representative) |
| PAT expiry | **2026-09-23** — rotate before the demo |
