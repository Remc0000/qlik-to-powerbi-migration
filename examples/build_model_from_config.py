"""
Example: build a clean star-schema Power BI semantic model (TMDL) from a JSON
config, using the reusable helpers in ``src/pbip_tmdl.py``.

This is a *generic template*. It generates, for each table, an M partition that
reads one SQL table via ``Sql.Database(SqlServer, SqlDatabase)`` and selects the
configured columns. Adapt the M templates for anything more advanced (e.g. a
concatenated fact assembled from several source loads - see docs/troubleshooting.md).

Usage:
    python examples/build_model_from_config.py examples/model_config.json
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pbip_tmdl as T  # noqa: E402


def m_select(schema: str, source_table: str, columns: list[str]) -> str:
    """Minimal M: read one SQL table and keep the requested columns, then force
    unique keys on the first column (dimension key) so relationships activate."""
    col_list = ", ".join('"' + c + '"' for c in columns)
    return (
        "let\n"
        "    DB = Sql.Database(SqlServer, SqlDatabase),\n"
        f'    Src = DB{{[Schema="{schema}", Item="{source_table}"]}}[Data],\n'
        f"    Sel = Table.SelectColumns(Src, {{{col_list}}})\n"
        "in\n"
        "    Sel"
    )


def m_select_distinct(schema: str, source_table: str, columns: list[str], key: str) -> str:
    col_list = ", ".join('"' + c + '"' for c in columns)
    return (
        "let\n"
        "    DB = Sql.Database(SqlServer, SqlDatabase),\n"
        f'    Src = DB{{[Schema="{schema}", Item="{source_table}"]}}[Data],\n'
        f"    Sel = Table.SelectColumns(Src, {{{col_list}}}),\n"
        f'    Dedup = Table.Distinct(Sel, {{"{key}"}})\n'
        "in\n"
        "    Dedup"
    )


def build(cfg: dict) -> None:
    definition = cfg["definition_dir"]
    schema = cfg.get("schema", "dbo")
    tables_dir = os.path.join(definition, "tables")
    os.makedirs(tables_dir, exist_ok=True)

    order: list[str] = []
    rels: list[tuple[str, str, str, str]] = []

    # ---- Fact ----
    fact = cfg["fact"]
    fname = fact["name"]
    order.append(fname)
    fcols = [T.key_col(k) for k in fact["keys"]] + \
            [T.value_col(v) for v in fact["values"]]
    fact_cols = "\n".join(fcols)
    fact_m = m_select(schema, fact["source_table"], fact["keys"] + fact["values"])
    # measures on the fact table
    measures = "\n".join(
        T.measure_block(m["name"], m["dax"], m.get("format"), m.get("folder"))
        for m in cfg.get("measures", [])
    )
    _write(tables_dir, fname, T.table_file(fname, fact_cols, fact_m, measures))

    # ---- Dimensions ----
    for dim in cfg["dimensions"]:
        dname = dim["name"]
        order.append(dname)
        key = dim["key"]
        key_type = dim.get("key_type", "int64")
        cols = [T.key_col(key, key_type, is_key=True)]
        col_names = [key]
        for c in dim.get("columns", []):
            cols.append(T.dim_col(c["name"], c.get("type", "string")))
            col_names.append(c["name"])
        dim_cols = "\n".join(cols)
        dim_m = m_select_distinct(schema, dim["source_table"], col_names, key)
        _write(tables_dir, dname, T.table_file(dname, dim_cols, dim_m))
        # star relationship: fact[key] (many) -> dim[key] (one)
        rels.append((fname, key, dname, key))

    # ---- relationships / model / expressions / perspectives ----
    _write_file(definition, "relationships.tmdl", T.relationships_file(rels))
    _write_file(definition, "model.tmdl",
                T.model_file(order, expression_refs=list(cfg.get("parameters", {}).keys())))
    params = list(cfg.get("parameters", {}).items())
    _write_file(definition, "expressions.tmdl", T.expressions_file(params))
    _write_file(definition, "perspectives.tmdl", T.perspectives_file(order))

    print(f"Wrote {len(order)} tables + relationships + model + expressions + perspectives")
    print("Tables:", ", ".join(order))


def _write(tables_dir: str, name: str, content: str) -> None:
    with open(os.path.join(tables_dir, f"{name}.tmdl"), "w",
              encoding="utf-8", newline="\n") as fh:
        fh.write(content)


def _write_file(definition: str, name: str, content: str) -> None:
    with open(os.path.join(definition, name), "w",
              encoding="utf-8", newline="\n") as fh:
        fh.write(content)


def main(config_path: str) -> int:
    with open(config_path, encoding="utf-8") as fh:
        cfg = json.load(fh)
    build(cfg)
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: python build_model_from_config.py <config.json>")
        raise SystemExit(2)
    raise SystemExit(main(sys.argv[1]))
