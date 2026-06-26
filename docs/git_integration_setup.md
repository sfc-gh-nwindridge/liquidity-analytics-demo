# Snowflake Git Integration Setup

This guide connects the `liquidity-demo` GitHub repository directly to Snowflake
so notebooks and SQL files are always in sync with the repo without manual uploads.

---

## 1. Create a GitHub Personal Access Token

1. Go to **GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens**
2. Click **Generate new token**
3. Set:
   - **Repository access**: Only `liquidity-demo`
   - **Permissions**: `Contents: Read-only`
4. Copy the token — you will add it to Snowflake as a secret below

---

## 2. Create a Snowflake Secret (stores the GitHub PAT securely)

```sql
USE DATABASE LIQUIDITY_DEMO;
USE SCHEMA BRONZE;

CREATE OR REPLACE SECRET LIQUIDITY_DEMO.BRONZE.GITHUB_PAT
    TYPE = GENERIC_STRING
    SECRET_STRING = '<paste-your-github-PAT-here>';
```

---

## 3. Create the API Integration

```sql
CREATE OR REPLACE API INTEGRATION LIQUIDITY_DEMO_GITHUB
    API_PROVIDER = git_https_api
    API_ALLOWED_PREFIXES = ('https://github.com/<your-org>/')
    ALLOWED_AUTHENTICATION_SECRETS = (LIQUIDITY_DEMO.BRONZE.GITHUB_PAT)
    ENABLED = TRUE;
```

---

## 4. Create the Git Repository Object

```sql
CREATE OR REPLACE GIT REPOSITORY LIQUIDITY_DEMO.BRONZE.LIQUIDITY_DEMO_REPO
    API_INTEGRATION = LIQUIDITY_DEMO_GITHUB
    GIT_CREDENTIALS = LIQUIDITY_DEMO.BRONZE.GITHUB_PAT
    ORIGIN = 'https://github.com/<your-org>/liquidity-demo.git';
```

---

## 5. Fetch Latest Code

```sql
-- Pull the latest commits from GitHub
ALTER GIT REPOSITORY LIQUIDITY_DEMO.BRONZE.LIQUIDITY_DEMO_REPO FETCH;

-- Verify files are available
LS @LIQUIDITY_DEMO.BRONZE.LIQUIDITY_DEMO_REPO/branches/main/;
```

---

## 6. Execute SQL Directly from the Repo

Instead of uploading SQL files manually, reference them from the Git stage:

```sql
-- Run DDL directly from the repo branch
EXECUTE IMMEDIATE FROM @LIQUIDITY_DEMO.BRONZE.LIQUIDITY_DEMO_REPO/branches/main/sql/02_bronze_ddl.sql;
EXECUTE IMMEDIATE FROM @LIQUIDITY_DEMO.BRONZE.LIQUIDITY_DEMO_REPO/branches/main/sql/03_silver_dynamic_tables.sql;
EXECUTE IMMEDIATE FROM @LIQUIDITY_DEMO.BRONZE.LIQUIDITY_DEMO_REPO/branches/main/sql/04_gold_dynamic_tables.sql;
```

---

## 7. Create Snowflake Notebooks Directly from the Repo

Notebooks can be created pointing directly at Python files in the repo:

```sql
CREATE OR REPLACE NOTEBOOK LIQUIDITY_DEMO.NOTEBOOKS.LCR_PYSPARK
    FROM '@LIQUIDITY_DEMO.BRONZE.LIQUIDITY_DEMO_REPO/branches/main/notebooks/pyspark/'
    MAIN_FILE = 'lcr_calculation_pyspark.py'
    QUERY_WAREHOUSE = LIQUIDITY_WH;
```

---

## 8. Schema-per-Developer Pattern

Each developer creates their own isolated Gold clone for development:

```sql
-- Run once per developer (replace USERNAME with your Snowflake username)
CREATE TRANSIENT SCHEMA IF NOT EXISTS LIQUIDITY_DEMO.DEV_NWINDRIDGE
    DATA_RETENTION_TIME_IN_DAYS = 0
    CLONE LIQUIDITY_DEMO.GOLD;
```

Then set `SNOWFLAKE_SCHEMA=DEV_NWINDRIDGE` in your local environment to point
notebooks at your personal schema without touching shared GOLD data.

---

## 9. Auto-Refresh on Merge (Optional)

Add this step to the CI/CD pipeline to automatically fetch the latest repo
contents into Snowflake whenever code is merged to `main`:

```yaml
- name: Refresh Snowflake Git Repo
  run: |
    snow sql \
      --query "ALTER GIT REPOSITORY LIQUIDITY_DEMO.BRONZE.LIQUIDITY_DEMO_REPO FETCH;" \
      --connection demo_nwindridge
```

This means Snowflake always has the latest SQL and notebook code available
at `@LIQUIDITY_DEMO.BRONZE.LIQUIDITY_DEMO_REPO/branches/main/` within seconds
of a merge.

---

## Benefits vs Manual Stage Uploads

| | Manual PUT | Git Integration |
|--|-----------|----------------|
| Sync method | Manual `snow sql PUT ...` | Automatic on `ALTER ... FETCH` |
| Version history | None in Snowflake | Full git history visible |
| Rollback | Re-upload old file | `EXECUTE IMMEDIATE FROM .../branches/v1.2/` |
| Audit trail | None | Commit SHA traceable |
| Multi-developer | Race conditions | Isolated branches |
