# Discovery Questions — Liquidity Analytics Demo

Use these questions in the pre-demo discovery call or first meeting. They qualify
the opportunity, shape which demo sections to emphasise, and surface objections early.

---

## Current State

1. **Where does your LCR/NSFR calculation currently run?**
   - On-prem batch system → strong Snowflake migration story
   - Databricks → direct competitive displacement story
   - Existing Snowflake → upsell to Spark Connect + Cortex Analyst

2. **What language/framework is the calculation written in?**
   - PySpark / Scala Spark → Spark Connect is the immediate proof point
   - Python/Pandas → Polars or Modin drop-in replacement angle
   - Proprietary system → modernisation / portability angle

3. **Where does the source data live today?**
   - Already in Snowflake → zero-movement story is strongest possible
   - On-prem / other cloud → data migration is the first step, then demo

4. **How long does a full LCR/NSFR calculation run take today?**
   - Establishes baseline for performance comparison
   - If >5 minutes → Snowflake's 18–48 second results are compelling

5. **How do you currently run stress scenarios?**
   - Ad hoc SQL updates to copies of tables → ZCC is a clear improvement
   - Separate environment / manual process → automation story

6. **How many entities / currencies do you calculate?**
   - Scales the demo's representativeness
   - Large entity count → entity-level drill-down in Framework Comparison is relevant

---

## Pain Points

7. **What's your biggest frustration with the current setup?**
   - Data movement latency → zero-movement positioning
   - Platform maintenance overhead → single platform story
   - Results explainability → Framework Comparison parity proof, SQL-backed AI answers

8. **Do you have a Databricks contract currently?**
   - If yes → explore what workloads are on it, when it renews
   - Cost + complexity of maintaining dual platforms

9. **What's driving the evaluation — a specific regulatory deadline, cost review, or platform consolidation?**
   - Urgency and decision timeline
   - Regulatory deadline → emphasise compliance readiness

10. **Who validates the calculation results — Risk Technology, Model Risk, or the Quants themselves?**
    - Model Risk → emphasise the five-framework parity proof as built-in validation
    - Quants → show them the code, the formula reference (`docs/calculations.md`)

---

## Stakeholders

11. **Who is the ultimate decision maker for the compute platform choice?**
    - Often Head of Technology or CTO, not Head of Liquidity
    - Tailor the executive summary accordingly

12. **Is there a Snowflake champion already in the account?**
    - Helps identify who to arm with the technical collateral

13. **Will the Strats / Quants team be in the demo?**
    - Yes → run the technical track, show code portability in depth
    - No → run the executive track, focus on outcomes

---

## Qualification

14. **What does success look like in 6 months?**
    - Defines POC scope and success criteria

15. **What would need to be true for you to consolidate LCR/NSFR onto Snowflake?**
    - Surfaces unstated blockers (IT policy, Databricks contract, governance)

16. **Have you seen Snowflake run Spark workloads before?**
    - If no → Spark Connect demo is high-value, potentially surprising
    - If yes → go deeper on performance and scenario isolation

---

## Post-Discovery: Demo Customisation

| Discovery Answer | Demo Adjustment |
|-----------------|----------------|
| Uses Databricks today | Lead with Section 3 (code portability), extend Section 8 objection handling |
| Executive audience only | Sections 1, 5, 7, 8 only — skip code detail |
| Quants in the room | Add file-based mode, show `docs/calculations.md`, allow deeper Q&A |
| Scala Spark user | Emphasise JAR portability in Section 3, show Snowsight Services & Jobs |
| Already has Snowflake data | Zero-movement story is the primary differentiator — lead with it |
| Model Risk validation concern | Emphasise framework parity table — 5 independent engines, identical results |
| Large entity count (>20) | Show entity-level drill-down in Framework Comparison |
