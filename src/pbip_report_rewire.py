"""
Rewire a Power BI **Report** (PBIR) layer onto a rebuilt semantic model.

When you regenerate a model into a clean star schema, the report's visuals often
still point at the old generic entities the migration emitted (``Table``,
``Table6``, ...) or embed leftover source-tool expressions as field names. This
module remaps every field reference onto the correct table/column/measure.

It is fully **config-driven** - no project-specific values live in this file.
Pass a config dict (or load one from JSON) describing:

    {
      "report_definition": "<...>.Report/definition",
      "measure_entity_remap": {"Table6": "Fact", "Table": "Fact"},
      "column_to_table": {"Product Number": "DimProduct", ...},
      "page_display_names": {"ReportSection": "Overview", ...},
      "empty_slicer_default": {"table": "DimLocation", "column": "Region"}
    }

PBIR field-reference shape (for reference):
    {"Column"|"Measure": {"Expression": {"SourceRef": {"Entity": <TABLE>}},
                          "Property": <NAME>}}
plus a sibling ``queryRef`` = "Entity.Property".
"""
from __future__ import annotations

import glob
import json
import os
from typing import Any, Dict, List, Optional, Tuple


def load_config(path: str) -> Dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


class ReportRewirer:
    def __init__(self, config: Dict[str, Any]):
        self.repdef: str = config["report_definition"]
        self.measure_remap: Dict[str, str] = config.get("measure_entity_remap", {})
        self.col_to_table: Dict[str, str] = config.get("column_to_table", {})
        self.page_names: Dict[str, str] = config.get("page_display_names", {})
        self.slicer_default: Optional[Dict[str, str]] = config.get("empty_slicer_default")
        self.notes: List[str] = []

    # -- single field ---------------------------------------------------
    def _fix_field(self, field: Dict[str, Any]) -> Tuple[Dict[str, Any], str]:
        """Return (field, queryRef)."""
        if "Measure" in field:
            expr = field["Measure"]
            ent = expr.get("Expression", {}).get("SourceRef", {}).get("Entity")
            prop = expr.get("Property")
            if ent in self.measure_remap:
                new_ent = self.measure_remap[ent]
                expr["Expression"]["SourceRef"]["Entity"] = new_ent
                self.notes.append(f"Measure entity {ent} -> {new_ent}")
                ent = new_ent
            return field, f"{ent}.{prop}"

        if "Column" in field:
            col = field["Column"]
            prop = col.get("Property")
            if prop in self.col_to_table:
                new_ent = self.col_to_table[prop]
                col["Expression"]["SourceRef"]["Entity"] = new_ent
                return field, f"{new_ent}.{prop}"
            self.notes.append(
                f"Left column ref unmapped: {prop!r} "
                f"(entity {col.get('Expression', {}).get('SourceRef', {}).get('Entity')})"
            )
            return field, field.get("queryRef", "")
        return field, field.get("queryRef", "")

    # -- one visual -----------------------------------------------------
    def _process_visual(self, path: str) -> bool:
        with open(path, encoding="utf-8") as fh:
            o = json.load(fh)
        before = json.dumps(o, ensure_ascii=False, sort_keys=True)
        v = o.get("visual", {})

        qstate = v.get("query", {}).get("queryState")
        if qstate:
            for _section, block in qstate.items():
                for pr in block.get("projections", []):
                    newf, qref = self._fix_field(pr.get("field", {}))
                    pr["field"] = newf
                    if qref:
                        pr["queryRef"] = qref

        # bind an empty slicer to a sensible default field
        if (v.get("visualType") == "slicer" and "query" not in v
                and self.slicer_default):
            t = self.slicer_default["table"]
            c = self.slicer_default["column"]
            v["query"] = {"queryState": {"Values": {"projections": [{
                "field": {"Column": {"Expression": {"SourceRef": {"Entity": t}},
                                     "Property": c}},
                "queryRef": f"{t}.{c}", "active": True}]}}}
            self.notes.append(f"Bound empty slicer -> {t}[{c}]")

        after = json.dumps(o, ensure_ascii=False, sort_keys=True)
        if after != before:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(o, fh, ensure_ascii=False, indent=2)
            return True
        return False

    # -- page display names --------------------------------------------
    def _set_page_names(self) -> None:
        for name, disp in self.page_names.items():
            pj = os.path.join(self.repdef, "pages", name, "page.json")
            if os.path.isfile(pj):
                with open(pj, encoding="utf-8") as fh:
                    o = json.load(fh)
                if o.get("displayName") != disp:
                    o["displayName"] = disp
                    with open(pj, "w", encoding="utf-8") as fh:
                        json.dump(o, fh, ensure_ascii=False, indent=2)
                    self.notes.append(f"Page {name} displayName -> {disp}")

    # -- entry point ----------------------------------------------------
    def run(self) -> int:
        n = 0
        pattern = os.path.join(self.repdef, "pages", "**", "visual.json")
        for f in glob.glob(pattern, recursive=True):
            if self._process_visual(f):
                n += 1
        self._set_page_names()
        return n


def main(config_path: str) -> int:
    r = ReportRewirer(load_config(config_path))
    n = r.run()
    print(f"Updated {n} visual file(s)")
    print("\nNotes:")
    for x in dict.fromkeys(r.notes):
        print(" -", x)
    return 0


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("usage: python pbip_report_rewire.py <config.json>")
        raise SystemExit(2)
    raise SystemExit(main(sys.argv[1]))
