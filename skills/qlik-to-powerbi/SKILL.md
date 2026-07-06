---
name: qlik-to-powerbi
description: Use this skill to migrate a Qlik Sense app (.qvf) to a Power BI project (.pbip). Triggers include any request to "migrate Qlik to Power BI", "convert a QVF", "port a Qlik app/dashboard to Power BI", rebuild a Qlik data model or measures in Power BI, or fix a converted PBIP that won't open. Orchestrates the full workflow: extract the binary QVF, run the upstream converter, repair invalid Power Query M, rebuild a clean star-schema semantic model from SQL, and rewire the report layer. Delegates focused steps to the qvf-binary-extract, pbip-model-builder and pbip-report-rewire skills.
license: MIT
---

# Qlik → Power BI migration (orchestrator)

Runs the end-to-end migration. Assumes the `qlik-to-powerbi-migration` repo is
cloned locally; set `REPO` to its path.

## Workflow

1. **Extract & inspect the QVF** (see `qvf-binary-extract` skill)
   ```bash
   python $REPO/src/qvf_binary_extractor.py "<app.qvf>"
   python $REPO/src/binary_qvf_adapter.py   "<app.qvf>"
   ```
   Confirm counts (measures, dimensions, sheets, variables) look right.

2. **First-cut conversion**
   ```bash
   python $REPO/src/migrate_binary.py "<app.qvf>" --output-dir <out>
   ```
   Requires the upstream converter cloned next to the repo (see repo README).

3. **Repair generated M** if the project won't open
   ```bash
   python $REPO/src/fix_pbip_m.py "<out>/<App>.SemanticModel"
   ```

4. **Rebuild a clean star schema from SQL** (see `pbip-model-builder` skill).
   Never hardcode the SQL server/database - emit them as TMDL parameters.

5. **Rewire the report** onto the rebuilt model (see `pbip-report-rewire` skill).

6. **Open in Power BI Desktop**, set parameters/credentials, and **refresh**.
   Some fixes (e.g. `Table.Distinct` on dimension keys) only apply after refresh.

## Guardrails

- Keep all customer data (`.qvf`, `.qvd`, QSDA CSVs, generated `.pbip`) OUT of
  any shared/public repo. This toolkit is data-free by design.
- Verify against source documentation (e.g. QSDA) that table counts, measures
  and relationships match before declaring parity.
- See `$REPO/docs/troubleshooting.md` for the common failure modes and fixes.
