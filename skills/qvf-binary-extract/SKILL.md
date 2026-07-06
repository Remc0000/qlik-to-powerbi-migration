---
name: qvf-binary-extract
description: Use this skill to read, inspect, or extract objects from a modern binary Qlik Sense .qvf file (FileFormat 12000) whose contents are zlib-compressed JSON. Triggers include "extract a QVF", "read a Qlik .qvf", "what's inside this Qlik app", "list measures/dimensions/sheets in a QVF", or when a generic Qlik reader fails because the QVF is a binary (not ZIP/JSON) container. Recovers metadata, load script, master measures, master dimensions, sheets, visualizations and variables.
license: MIT
---

# Extract a binary Qlik Sense QVF

Modern Qlik Sense apps are a proprietary binary container; objects are
individual zlib streams of JSON. Set `REPO` to the cloned
`qlik-to-powerbi-migration` path.

## Commands

Raw object inventory (qType counts):
```bash
python $REPO/src/qvf_binary_extractor.py "<app.qvf>"
```

Normalized app-data view (metadata, script, measures, dimensions, sheets,
visuals, variables):
```bash
python $REPO/src/binary_qvf_adapter.py "<app.qvf>"
```

## Programmatic use

```python
import sys; sys.path.insert(0, f"{REPO}/src")
from binary_qvf_adapter import build_app_data
data = build_app_data("app.qvf")
print(len(data["measures"]), "measures", len(data["dimensions"]), "dimensions")
```

## Notes

- `extract_json_objects()` scans for zlib headers (`78 01/9c/da/5e`), inflates,
  and JSON-parses each stream (trailing bytes handled via `raw_decode`).
- Only user `LET` variables are surfaced; Qlik `SET` locale statements are
  intentionally skipped.
- Never commit the `.qvf` or any extracted CSV/JSON to a shared repo.
