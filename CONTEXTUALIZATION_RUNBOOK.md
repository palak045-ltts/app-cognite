# Contextualization Runbook

Written for: engineers who maintain this CDF Toolkit project and need to link data from several source systems to the same assets.

This runbook describes the contextualization process end to end, and lists every artifact it touches. Names are the defaults from `config.dev.yaml` (`qs_*` for the quickstart demo, `ltts_*` for the workspace template).

---

## 1. Concepts

- **Hub entity:** `Asset` (functional location). Everything else links to it.
- **Links to build:**

  | From | To | Typical key |
  |---|---|---|
  | TimeSeries | Asset | PI tag name, `sysTagsFound` |
  | Equipment | Asset | SAP equipment number |
  | MaintenanceOrder | Asset (`mainAsset`, `assets`) | SAP functional location, `sysTagsFound` |
  | Operation | MaintenanceOrder | SAP operation to order key |
  | Operation / MaintenanceOrder | Asset | Tag match, mapping table |
  | File | Asset | Annotation (pattern and tag matching) |

- **Two ways to link:**
  1. **Key-based:** SQL joins on a shared key (tag name, equipment number). Fast and repeatable.
  2. **Annotation-based:** the file annotation pipeline finds asset names in documents, then a reviewer approves or rejects the candidates.
- **Mapping-table based:** for links where no key matches. A RAW table holds the mapping, and transformations read it (see `cdf_ctx_custom`).

---

## 2. Process

### Step 0: Prerequisites
- [ ] Data model deployed (`Asset`, `Equipment`, `TimeSeries`, `MaintenanceOrder`, `Operation`, `File` views exist in the schema space).
- [ ] Source data loaded into RAW (ingestion workflow `qs_ingestion` has run at least once).
- [ ] Base entities populated: assets from SAP assets (`qs_sap_assets_springfield_s4hana`), equipment, time series, and so on.
- [ ] Service account has RAW read, data model write, transformations, workflows, and functions permissions.

### Step 1: Inventory sources and links
- [ ] List every source system and the fields that identify an asset in it.
- [ ] Fill in the link table in section 1 for your project.
- [ ] Decide which links use keys and which need a mapping table.

### Step 2: Profile the keys
Run SQL against RAW before you write any transformation:
- [ ] Count rows, distinct keys, nulls, and empty strings per source.
- [ ] Count duplicate keys on both sides of each join.
- [ ] Check formatting: leading zeros, dashes vs. underscores, case, trailing spaces.
- [ ] Record the match rate per link (matched / total). This is the baseline.

### Step 3: Normalize and match
- [ ] Apply the same normalization (`upper`, `trim`, `replace`) to both sides of every join.
- [ ] Fix duplicates before linking (one asset per key).
- [ ] For keys that still don't match, add rows to the mapping table (`cdf_ctx_custom`), with a `source_system` and `notes` value.

### Step 4: Write the link transformations
- [ ] One transformation per link, each with a YAML config and a SQL file.
- [ ] Use `conflictMode: upsert` and `ignoreNullFields: true`.
- [ ] Use `node_reference(instanceSpace, externalId)` for direct relations.
- [ ] Use arrays for multi-valued relations (`assets`), and single references for `mainAsset`.

### Step 5: Annotate documents (files)
- [ ] Run the file annotation workflow (`qs_file_annotation`): prepare, launch, finalize, promote.
- [ ] Review uncertain candidates in the **Annotation Quality** page of the Streamlit app.
- [ ] Approve or reject candidates. Approved links are promoted to the data model.
- [ ] Check the `file_annotation` RAW tables for failed or pending items.

### Step 6: Orchestrate
- [ ] Order the tasks in a workflow version: base entities, then key-based links, then mapping-table links, then annotation, then reports.
- [ ] Use `dependsOn` to enforce the order.
- [ ] Set a timeout and `retries: 1` on each task, with `onFailure: abortWorkflow`.
- [ ] Set the schedule in the trigger (the defaults are disabled, `0 0 29 2 *`).

### Step 7: Measure
- [ ] Run the contextualization rate workflow (`qs_contextualization_rate`).
- [ ] Check the rate per link in `tbl_contextualization_rate_report` and the Power BI dashboard.
- [ ] Compare against the baseline from Step 2. Set a target per link (for example, 95% of time series linked to an asset).

### Step 8: Review and iterate
- [ ] List the unmatched records for each link.
- [ ] Group them by cause (formatting, missing asset, duplicate, wrong source).
- [ ] Fix each cause: a normalization rule, a mapping row, or a source data fix.
- [ ] Rebuild, redeploy, rerun, and remeasure.

### Step 9: Deploy
- [ ] `cdf build --env dev --verbose`
- [ ] `cdf deploy --env dev --dry-run --verbose`: review the changes, and stop on any unexpected change.
- [ ] `cdf deploy --env dev --verbose`
- [ ] Repeat in `prod` only after dev is validated.

---

## 3. Inventory of artifacts

### 3.1 Existing modules (already in the project)

| Module | What it contributes |
|---|---|
| `modules/quickstart/cdf_common` | Shared data set, data model spaces, RAW state database and table |
| `modules/quickstart/cdf_ingestion` | Ingestion workflow and groups |
| `modules/quickstart/contextualization/cdf_connection_sql` | Key-based SQL links: `timeseries_to_asset`, `maintenance_order_to_asset`, `operation_to_asset`, `timeseries_to_equipment`, `activity_to_timeseries` |
| `modules/quickstart/contextualization/cdf_file_annotation` | Annotation pipeline: functions `qs_fn_file_annotation_prepare`, `_launch`, `_finalize`, `_promote`; workflow `qs_file_annotation`; extraction pipeline; Streamlit app (Pipeline Health, Annotation Quality); RAW tables for docs, tags, patterns, and cache |
| `modules/quickstart/sourcesystem/cdf_sap_assets` | Asset and equipment population, `equipment_to_asset` connection |
| `modules/quickstart/sourcesystem/cdf_sap_events` | Maintenance order, operation, and work task population, `operation_to_maintenance_order` connection |
| `modules/quickstart/sourcesystem/cdf_pi` | Time series population and extractor config |
| `modules/quickstart/sourcesystem/cdf_sharepoint` | File metadata population |
| `modules/quickstart/rpt_quality` | Contextualization rate reports, workflow `qs_contextualization_rate`, Power BI dashboard |
| `modules/quickstart/models/cdf_process_industry_extension` | Data model: containers, views, enterprise data model, schema space |
| `modules/quickstart/industrial_tools/cdf_search` | Search location filter |
| `modules/quickstart/open_industrial_data_sync` | Public reference data sync |

### 3.2 Added for custom links

| Module | Files | Purpose |
|---|---|---|
| `modules/quickstart/contextualization/cdf_ctx_custom` | `module.toml` | Module definition |
| | `raw/ctx_mapping.DataBase.yaml` | RAW database `qs_ctx_mapping` |
| | `raw/ctx_mapping.Table.yaml` | RAW table `ctx_mapping` |
| | `raw/ctx_mapping.Table.csv` | Mapping rows (replace the sample IDs) |
| | `transformations/ctx_maintenance_order_to_asset_mapped.Transformation.yaml` / `.sql` | Maintenance order to asset, from the mapping table |
| | `transformations/ctx_timeseries_to_asset_mapped.Transformation.yaml` / `.sql` | Time series to asset, from the mapping table |
| | `workflows/ctx_custom.Workflow.yaml` | Workflow definition |
| | `workflows/ctx_custom.WorkflowVersion.yaml` | Task order: time series first, then maintenance orders |
| | `workflows/ctx_custom.WorkflowTrigger.yaml` | Schedule (disabled by default) |

### 3.3 Project-level files to update

| File | What to change |
|---|---|
| `config.dev.yaml` | Add each module to `selected`, and set its variables under `variables.modules.quickstart` |
| `config.prod.yaml` | Same changes, with production values |
| `cdf.toml` | Module version, updated by `cdf modules upgrade` (do not edit by hand) |
| `pyproject.toml` | Pin `cognite-toolkit` to the same version as `cdf.toml` |

### 3.4 Groups and access

- [ ] A CDF group for the contextualization workflow, with: RAW read/write on `qs_ctx_mapping`, data model instance write on the schema and instance spaces, transformations and workflows access, and function access for annotation.
- [ ] The group is referenced by the trigger's `authentication` (`functionClientId`, `functionClientSecret`).

### 3.5 Secrets and environment variables

- [ ] `IDP_CLIENT_ID`, `IDP_CLIENT_SECRET`, `INGESTION_CLIENT_ID`, `INGESTION_CLIENT_SECRET`, `OPEN_ID_CLIENT_SECRET`, `TOOLKIT_GROUP_ID`.
- [ ] Keep these in `.env`, never in version control.

### 3.6 Tools

- [ ] `cdf` CLI, the same version as `cdf.toml` (currently 0.8.199). The installed CLI on this machine is 0.6.53, which does not match.
- [ ] Python 3.14 (per `pyproject.toml`; the README says 3.12, which is out of date).
- [ ] Poetry for dependencies.
- [ ] Power BI, to open the contextualization dashboard.
- [ ] Streamlit, to run the annotation dashboard.

### 3.7 Outputs and checks

- [ ] `tbl_contextualization_rate_report` (RAW): contextualization rate per link.
- [ ] `file_annotation` RAW tables: pending and failed annotations.
- [ ] `build_cache.yaml`: the last build report. Check that every module shows `succeeded`.
- [ ] Workflow run history in CDF: any failed task, and its error.

---

## 4. Checklist for a new source system

- [ ] Source extractor or pipeline defined and running.
- [ ] Raw database and table created, with a stable `key` column.
- [ ] Population transformation (source to base entity).
- [ ] Key profiling done and baseline recorded.
- [ ] Connection transformation(s) written.
- [ ] Mapping rows added for keys that cannot match.
- [ ] Added to the contextualization workflow, with the correct `dependsOn`.
- [ ] Added to the rate report.
- [ ] Module added to `config.dev.yaml` and `config.prod.yaml`.
- [ ] Dry-run passes; deployed to dev; rate meets target.
