---
name: pbip-report-rewire
description: Use this skill to rewire a Power BI report (PBIR) layer onto a rebuilt semantic model after a Qlik migration or model rebuild. Triggers include "fix the report bindings", "visuals point at the wrong table", "remap Table6/Table to the real entities", "bind empty slicers", or "set page display names" in a .pbip Report. Remaps every visual field reference (measures and columns) onto the correct table/column and can bind empty slicers, all driven by a JSON config.
license: MIT
---

# Rewire a Power BI report onto a rebuilt model

After rebuilding the semantic model, visuals often still reference old generic
entities (`Table`, `Table6`, ...). Remap them. Set `REPO` to the cloned
`qlik-to-powerbi-migration` path.

## Steps

1. Copy and fill the config:
   ```bash
   cp $REPO/examples/report_rewire.example.json ./report_rewire.json
   ```
   Set `report_definition` to the `*.Report/definition`, and provide
   `measure_entity_remap`, `column_to_table`, `page_display_names` and an
   optional `empty_slicer_default`.
2. Run:
   ```bash
   python $REPO/src/pbip_report_rewire.py ./report_rewire.json
   ```

## What it does

- Remaps measure entities (e.g. `Table6` → `FactSales`).
- Remaps column references by property name to the owning dimension table and
  fixes each projection's `queryRef` (`Entity.Property`).
- Binds empty slicers to a sensible default field.
- Sets page display names.

## Notes

- PBIR field reference shape:
  `{"Column"|"Measure": {"Expression": {"SourceRef": {"Entity": T}}, "Property": N}}`
  with a sibling `queryRef`.
- The rewirer only writes files it actually changed (idempotent).
- Unmapped columns are reported in the run notes - review them.
