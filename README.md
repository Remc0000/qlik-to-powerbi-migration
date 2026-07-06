# qlik-to-powerbi-migration

A pragmatic toolkit for migrating **Qlik Sense** apps (`.qvf`) to **Power BI**
(`.pbip`). It grew out of a real migration and captures the parts that the
generic converters get wrong: reading modern **binary** QVF containers, repairing
invalid generated Power Query M, rebuilding a clean **star-schema** semantic model
from SQL, and rewiring the report layer onto that model.

> This repository contains **tooling only** - no customer data, no `.qvf`, no
> QVD/QSDA exports, no generated `.pbip`. Point the scripts at your own inputs.

## Why this exists

The upstream [`Qlik-To-PowerBI`](https://github.com/cyphou/Qlik-To-PowerBI)
converter is a great starting point but assumes ZIP/JSON QVFs and emits an
intermediate model that doesn't open cleanly in Desktop for modern apps. This
toolkit fills the gaps:

| Problem | Tool |
|---|---|
| Modern Qlik Sense `.qvf` is a proprietary **binary** container | `src/qvf_binary_extractor.py` |
| Convert recovered objects into the shape the converter expects | `src/binary_qvf_adapter.py` |
| Drive the converter against a binary QVF | `src/migrate_binary.py` |
| Generated M has hard parse errors → project won't open | `src/fix_pbip_m.py` |
| Rebuild a clean star schema from SQL as TMDL | `src/pbip_tmdl.py` + `examples/build_model_from_config.py` |
| Rewire report visuals onto the rebuilt model | `src/pbip_report_rewire.py` |

## Workflow

See [`docs/workflow.md`](docs/workflow.md) for the full sequence. In short:

```text
.qvf ─(extract)→ objects ─(adapt)→ app data ─(convert)→ .pbip
                                                   │
                              (repair M) ──────────┘
                                   │
        (rebuild model from SQL) ──┴──→ (rewire report) → open in Desktop
```

## Quick start

```bash
python -m venv .venv && .venv\Scripts\activate      # Windows
pip install -r requirements.txt

# 1. Inspect a binary QVF
python src/qvf_binary_extractor.py "MyApp.qvf"

# 2. Build a clean star-schema model from SQL (edit the config first)
copy examples\model_config.example.json examples\model_config.json
python examples/build_model_from_config.py examples/model_config.json

# 3. Rewire the report onto the rebuilt model
python src/pbip_report_rewire.py examples/report_rewire.example.json
```

## Hard-won lessons

Collected in [`docs/troubleshooting.md`](docs/troubleshooting.md). Highlights:

* **Keys showing a Σ (sum):** set `summarizeBy: none` **and**
  `annotation SummarizationSetBy = User`. Without `User`, Power BI re-defaults
  integer keys to Sum.
* **Dimensions won't join:** the "one" side must have **unique** keys. Force it
  with `Table.Distinct(t, {"<key>"})` in the dimension's M.
* **Concatenated fact:** a Qlik-style single fact table (union of several loads)
  legitimately has half-empty key columns per row-type - by design, not a bug.

## Reusable Copilot skills

The [`skills/`](skills) folder contains GitHub Copilot CLI skills that encode this
workflow so it can be re-run on the next migration. See
[`skills/README.md`](skills/README.md) for install instructions.

## License

MIT - see [`LICENSE`](LICENSE).
