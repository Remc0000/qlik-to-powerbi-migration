# Migration workflow

End-to-end sequence for migrating a modern Qlik Sense app to a Power BI `.pbip`.

## 0. Prerequisites

* Python 3.10+
* The upstream converter cloned next to this repo:
  ```bash
  git clone https://github.com/cyphou/Qlik-To-PowerBI
  pip install -r Qlik-To-PowerBI/requirements.txt
  ```
* Your source `.qvf` (kept outside this repo).
* Access details for the SQL source that will replace the QVD loads.

## 1. Extract the binary QVF

Modern Qlik Sense apps are a proprietary binary container (FileFormat 12000)
whose objects are individual zlib streams of JSON. Inspect what's inside:

```bash
python src/qvf_binary_extractor.py "MyApp.qvf"
python src/binary_qvf_adapter.py   "MyApp.qvf"    # normalized app-data view
```

`binary_qvf_adapter.build_app_data()` returns metadata, load script,
dimensions, measures, sheets, visualizations and variables in the shape the
upstream converter expects.

## 2. Convert to a first-cut .pbip

```bash
python src/migrate_binary.py "MyApp.qvf" --output-dir output/myapp
```

`migrate_binary.py` monkeypatches the converter's `QVFExtractor.extract_all`
to use the binary adapter, runs the normal conversion, then post-processes the
generated model with `fix_pbip_m.py`.

## 3. Repair invalid generated M (if needed)

The Qlik→M converter can emit partition sources with hard parse errors that
stop the whole project from opening. Repair them (idempotent, makes a backup):

```bash
python src/fix_pbip_m.py "output/myapp/MyApp.SemanticModel"
```

This replaces only *broken* partition M with a valid empty typed table and
preserves the original M as comments for later wiring.

## 4. Rebuild a clean star-schema model from SQL

The first-cut model is usually messy (junk tables, split facts, missing
dimensions, few relationships). Rebuild it deliberately from the SQL source.

1. Copy and fill the config:
   ```bash
   cp examples/model_config.example.json examples/model_config.json
   ```
   Set `definition_dir` to your project's `*.SemanticModel/definition`, the SQL
   `parameters`/`schema`, and your fact + dimensions + measures.
2. Generate:
   ```bash
   python examples/build_model_from_config.py examples/model_config.json
   ```

The builder uses `src/pbip_tmdl.py` and applies the conventions in
[`troubleshooting.md`](troubleshooting.md) (locked key summarization, unique
dimension keys, SQL server/database as parameters).

> For a **concatenated fact** (a single fact assembled from several source
> loads, Qlik-style) the simple one-table-per-M template isn't enough - write a
> custom M that `Table.Combine`s the loads. See troubleshooting.md.

## 5. Rewire the report onto the rebuilt model

Visuals may still reference the old generic entities. Remap them:

```bash
cp examples/report_rewire.example.json examples/report_rewire.json   # then edit
python src/pbip_report_rewire.py examples/report_rewire.json
```

## 6. Open in Power BI Desktop

Open the `.pbip`, set the `SqlServer` / `SqlDatabase` parameters and
credentials, and **refresh**. Some fixes (e.g. `Table.Distinct` on dimension
keys) only take effect after a refresh against the real source.
