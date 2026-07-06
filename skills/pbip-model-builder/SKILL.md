---
name: pbip-model-builder
description: Use this skill to build or rebuild a clean star-schema Power BI semantic model in TMDL from a SQL source, especially when migrating from Qlik. Triggers include "rebuild the Power BI model", "generate TMDL", "create a star schema from SQL", "fix keys showing as sum in Power BI", "dimensions won't join the fact", or "the migrated PBIP model is a mess". Produces tables, relationships, measures, model, expressions (SQL server/database as parameters) and perspectives using the repo's pbip_tmdl helpers.
license: MIT
---

# Build a clean star-schema Power BI model (TMDL)

Set `REPO` to the cloned `qlik-to-powerbi-migration` path.

## Steps

1. Copy and fill the config:
   ```bash
   cp $REPO/examples/model_config.example.json ./model_config.json
   ```
   Set `definition_dir` to the target `*.SemanticModel/definition`, the SQL
   `parameters` (server/database) and `schema`, and the fact + dimensions +
   measures.
2. Generate:
   ```bash
   python $REPO/examples/build_model_from_config.py ./model_config.json
   ```

## Conventions enforced (do not skip)

- **Keys never summed:** key/ID columns get `summarizeBy: none` AND
  `annotation SummarizationSetBy = User`. `Automatic` lets Power BI re-default
  integer keys to Sum. Use `pbip_tmdl.key_col` / `dim_col`.
- **Unique dimension keys:** each dimension M ends with
  `Table.Distinct(t, {"<key>"})` so many-to-one relationships activate. Effect
  is only visible after a refresh against the real source.
- **No hardcoded connection:** SQL server/database are emitted as TMDL
  parameters (`expressions.tmdl`) and set in Power BI Desktop.

## Advanced: concatenated fact

For a Qlik-style single fact assembled from several loads, write a custom M that
`Table.Combine`s them (missing columns become null - half-empty keys are by
design). See `$REPO/docs/troubleshooting.md` sections 3-4.

## Building blocks

`$REPO/src/pbip_tmdl.py` provides: `key_col`, `dim_col`, `value_col`,
`measure_block`, `table_file`, `partition_block`, `relationships_file`,
`model_file`, `expressions_file`, `perspectives_file`.
