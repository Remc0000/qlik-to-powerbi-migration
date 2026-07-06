"""
Adapter: recovered binary-QVF objects -> QVFExtractor.extract_all() shape.

The Qlik-To-PowerBI ExtractionOrchestrator's QVF path calls
``QVFExtractor.extract_all()`` and expects a dict with these keys:

    metadata        {name, description, author, created, modified, ...}
    loadScript      str
    dimensions      [{id, name, field, label, description, grouping, fields}]
    measures        [{id, name, expression, label, formatString, description}]
    sheets          [{id, name, description, cells}]
    visualizations  [{id, type, title, sheetId, dimensions, measures, position}]
    dataModel       {tables, associations}
    variables       [{name, value, comment}]

This module builds that structure from the JSON objects recovered by
``qvf_binary_extractor.extract_json_objects``.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List

from qvf_binary_extractor import extract_json_objects, qtype_of


# ─────────────────────────────────────────────────────────────────────
# Classification helpers
# ─────────────────────────────────────────────────────────────────────
def _partition(objs: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    buckets: Dict[str, List[Dict[str, Any]]] = {
        "measure": [], "dimension": [], "sheet": [], "appmeta": [],
        "script": [], "other": [],
    }
    for o in objs:
        t = qtype_of(o)
        if t == "measure":
            buckets["measure"].append(o)
        elif t == "dimension":
            buckets["dimension"].append(o)
        elif t == "sheet":
            buckets["sheet"].append(o)
        elif "qScript" in o:
            buckets["script"].append(o)
        elif "qTitle" in o and "qLastReloadTime" in o:
            buckets["appmeta"].append(o)
        else:
            buckets["other"].append(o)
    return buckets


# ─────────────────────────────────────────────────────────────────────
# Field extractors
# ─────────────────────────────────────────────────────────────────────
def _build_metadata(appmeta: List[Dict], fallback_name: str) -> Dict[str, Any]:
    m = appmeta[0] if appmeta else {}
    return {
        "name": m.get("qTitle", fallback_name),
        "description": m.get("description", ""),
        "author": m.get("owner", ""),
        "createdDate": m.get("createdDate", ""),
        "modifiedDate": m.get("modifiedDate", ""),
        "id": m.get("originAppId", ""),
        "qSavedInProductVersion": m.get("qSavedInProductVersion", ""),
    }


def _build_measures(objs: List[Dict]) -> List[Dict[str, Any]]:
    out = []
    for o in objs:
        qm = o.get("qMeasure", {})
        meta = o.get("qMetaDef", {})
        num = qm.get("qNumFormat", {}) or {}
        out.append({
            "id": o.get("qInfo", {}).get("qId", ""),
            "name": meta.get("title") or qm.get("qLabel", ""),
            "label": qm.get("qLabel") or meta.get("title", ""),
            "expression": qm.get("qDef", ""),
            "description": meta.get("description", ""),
            "formatString": num.get("qFmt", ""),
        })
    return out


def _build_dimensions(objs: List[Dict]) -> List[Dict[str, Any]]:
    out = []
    for o in objs:
        qd = o.get("qDim", {})
        meta = o.get("qMetaDef", {})
        field_defs = qd.get("qFieldDefs", []) or []
        field_labels = qd.get("qFieldLabels", []) or []
        title = meta.get("title") or qd.get("title") or (field_labels[0] if field_labels else "")
        out.append({
            "id": o.get("qInfo", {}).get("qId", ""),
            "name": title,
            "field": field_defs[0] if field_defs else "",
            "label": field_labels[0] if field_labels else title,
            "description": meta.get("description", ""),
            "grouping": qd.get("qGrouping", "N"),
            "fields": list(field_defs),
        })
    return out


_TYPE_MAP = {
    "barchart": "barchart", "linechart": "linechart", "piechart": "piechart",
    "combochart": "combo", "scatterplot": "scatter", "table": "table",
    "pivot-table": "pivot-table", "kpi": "kpi", "gauge": "gauge", "map": "map",
    "treemap": "treemap", "filterpane": "filterpane", "listbox": "filterpane",
    "text-image": "text-image", "qlik-variable-input": "text-image",
    "waterfallchart": "waterfall", "histogram": "histogram", "boxplot": "boxplot",
    "sn-pivot-table": "pivot-table", "sn-table": "table", "sn-kpi": "kpi",
    "sn-line-chart": "linechart", "sn-bar-chart": "barchart", "sn-pie-chart": "piechart",
}


def _resolve_measure_binding(qmeas: Dict, master_by_id: Dict[str, Dict]) -> Dict[str, Any]:
    lib_id = qmeas.get("qLibraryId")
    if lib_id and lib_id in master_by_id:
        m = master_by_id[lib_id]
        return {"name": m["name"], "label": m["label"], "expression": m["expression"]}
    qdef = qmeas.get("qDef", {})
    if isinstance(qdef, dict):
        expr = qdef.get("qDef", "")
        label = qdef.get("qLabel", "") or qdef.get("qLabelExpression", "")
    else:
        expr, label = str(qdef), ""
    return {"name": label or expr, "label": label, "expression": expr}


def _resolve_dimension_binding(qdim: Dict, master_by_id: Dict[str, Dict]) -> Dict[str, Any]:
    lib_id = qdim.get("qLibraryId")
    if lib_id and lib_id in master_by_id:
        d = master_by_id[lib_id]
        return {"name": d["name"], "label": d["label"], "field": d["field"]}
    qdef = qdim.get("qDef", {})
    if isinstance(qdef, dict):
        fds = qdef.get("qFieldDefs", []) or []
        fls = qdef.get("qFieldLabels", []) or []
        field = fds[0] if fds else ""
        label = (fls[0] if fls and fls[0] else field)
    else:
        field = str(qdef)
        label = field
    return {"name": label or field, "label": label, "field": field}


def _build_sheets_and_visuals(
    sheet_objs: List[Dict],
    master_measures: List[Dict],
    master_dims: List[Dict],
) -> tuple[List[Dict], List[Dict]]:
    m_by_id = {m["id"]: m for m in master_measures if m.get("id")}
    d_by_id = {d["id"]: d for d in master_dims if d.get("id")}

    sheets: List[Dict] = []
    visuals: List[Dict] = []

    for so in sheet_objs:
        prop = so.get("qRoot", {}).get("qProperty", {})
        info = prop.get("qInfo", {})
        sheet_id = info.get("qId", "")
        meta = prop.get("qMetaDef", {})
        cells = prop.get("cells", []) or []
        sheets.append({
            "id": sheet_id,
            "name": meta.get("title", ""),
            "description": meta.get("description", ""),
            "cells": cells,
        })

        # position lookup by child object name
        pos_by_name = {c.get("name"): c for c in cells}

        for child in so.get("qRoot", {}).get("qChildren", []) or []:
            cprop = child.get("qProperty", child)
            cinfo = cprop.get("qInfo", {})
            cid = cinfo.get("qId", "")
            raw_type = cinfo.get("qType", "unknown")
            vtype = _TYPE_MAP.get(raw_type, raw_type)

            hc = cprop.get("qHyperCubeDef", {}) or {}
            dims = [_resolve_dimension_binding(d, d_by_id)
                    for d in hc.get("qDimensions", []) or []]
            meas = [_resolve_measure_binding(m, m_by_id)
                    for m in hc.get("qMeasures", []) or []]

            cell = pos_by_name.get(cid, {})
            bounds = cell.get("bounds", {})
            title = (cprop.get("qMetaDef", {}) or {}).get("title", "") \
                or hc.get("qTitleDef", "") or raw_type

            visuals.append({
                "id": cid,
                "type": vtype,
                "title": title if isinstance(title, str) else raw_type,
                "sheetId": sheet_id,
                "dimensions": dims,
                "measures": meas,
                "settings": {},
                "position": {
                    "x": bounds.get("x", cell.get("col", 0)),
                    "y": bounds.get("y", cell.get("row", 0)),
                    "width": bounds.get("width", 0),
                    "height": bounds.get("height", 0),
                },
            })
    return sheets, visuals


# ─────────────────────────────────────────────────────────────────────
# Load-script → data model (tables + variables)
# ─────────────────────────────────────────────────────────────────────
def _build_variables(script: str, script_objs: List[Dict]) -> List[Dict[str, Any]]:
    variables: List[Dict[str, Any]] = []
    seen = set()
    # Only user LET variables (computed). Qlik SET statements are locale/system
    # settings (ThousandSep, DateFormat, MonthNames, ...) that have no Power BI
    # equivalent and whose ';'-containing values break naive parsing.
    for m in re.finditer(r"(?im)^\s*LET\s+([A-Za-z_]\w*)\s*=\s*(.*?);",
                         script, re.DOTALL):
        name = m.group(1).strip()
        if name.lower() in seen:
            continue
        seen.add(name.lower())
        variables.append({"name": name, "value": m.group(2).strip(), "comment": ""})
    # favorite variables carried in the script object
    for so in script_objs:
        for fav in so.get("qFavoriteVariables", []) or []:
            if isinstance(fav, str) and fav.lower() not in seen:
                seen.add(fav.lower())
                variables.append({"name": fav, "value": "", "comment": ""})
    return variables


# ─────────────────────────────────────────────────────────────────────
# Public entry point
# ─────────────────────────────────────────────────────────────────────
def build_app_data(qvf_path: str | Path) -> Dict[str, Any]:
    qvf_path = Path(qvf_path)
    objs = extract_json_objects(qvf_path)
    b = _partition(objs)

    measures = _build_measures(b["measure"])
    dimensions = _build_dimensions(b["dimension"])
    metadata = _build_metadata(b["appmeta"], qvf_path.stem)

    script = ""
    if b["script"]:
        script = b["script"][0].get("qScript", "")

    sheets, visuals = _build_sheets_and_visuals(b["sheet"], measures, dimensions)
    variables = _build_variables(script, b["script"])

    return {
        "metadata": metadata,
        "loadScript": script,
        "dimensions": dimensions,
        "measures": measures,
        "sheets": sheets,
        "visualizations": visuals,
        "dataModel": {"tables": [], "associations": []},
        "variables": variables,
    }


if __name__ == "__main__":
    import json
    import sys

    if len(sys.argv) < 2:
        print("usage: python binary_qvf_adapter.py <app.qvf>")
        raise SystemExit(2)
    path = sys.argv[1]
    data = build_app_data(path)
    print("app name      :", data["metadata"]["name"])
    print("script length :", len(data["loadScript"]))
    print("measures      :", len(data["measures"]))
    print("dimensions    :", len(data["dimensions"]))
    print("sheets        :", len(data["sheets"]))
    print("visualizations:", len(data["visualizations"]))
    print("variables     :", len(data["variables"]))
    print("\n-- visuals --")
    for v in data["visualizations"]:
        print(f"  [{v['type']:>18}] {v['title'][:30]:30} dims={len(v['dimensions'])} meas={len(v['measures'])} (sheet {v['sheetId']})")
    print("\n-- variables --")
    for v in data["variables"]:
        print(f"  {v['name']} = {v['value'][:50]}")
