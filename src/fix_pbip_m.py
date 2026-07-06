"""
Repair invalid Power Query M in a generated PBIP SemanticModel so the project
opens in Power BI Desktop.

The Qlik->M converter emitted partition sources with hard M parse errors
(doubled quotes, single-quoted strings, %-prefixed bare identifiers,
comment-as-expression, null(), and the non-existent Qvd.Document connector).
Power BI parses every partition when loading a .pbip, so one bad expression
blocks the whole project ("M Engine error: Token Literal expected").

This tool replaces ONLY broken partition M with a syntactically valid empty
typed table built from each table's declared columns, and preserves the
original converted M as inline comments for later QVD wiring. Partitions whose
M already parses (e.g. the generated Calendar) are left untouched.
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

TYPE_MAP = {
    "int64": "Int64.Type",
    "double": "type number",
    "decimal": "type number",
    "string": "type text",
    "datetime": "type datetime",
    "date": "type date",
    "time": "type time",
    "boolean": "type logical",
}

# Tokens that make a partition's M fail to *parse* (not merely fail at refresh).
PARSE_BREAKERS = ('""', "each //", "null()", re.compile(r"%[A-Za-z]"),
                  re.compile(r"'[^']"))


def _m_type(dtype: str) -> str:
    return TYPE_MAP.get(dtype.strip().lower(), "type any")


def _m_colname(name: str) -> str:
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        return name
    return '#"' + name.replace('"', '""') + '"'


def _parse_columns(lines: list[str]) -> list[tuple[str, str]]:
    """Return ordered [(sourceColumn, dataType)] for import columns."""
    cols: list[tuple[str, str]] = []
    cur_name = None
    cur_type = "string"
    cur_src = None
    in_col = False

    def flush():
        nonlocal cur_name, cur_src, cur_type
        if in_col and cur_name is not None:
            cols.append((cur_src or cur_name, cur_type))

    for ln in lines:
        m = re.match(r"^\tcolumn\s+(?:'([^']*)'|\"([^\"]*)\"|(\S+))\s*$", ln)
        if m:
            flush()
            cur_name = m.group(1) or m.group(2) or m.group(3)
            cur_type = "string"
            cur_src = None
            in_col = True
            continue
        if in_col:
            dt = re.match(r"^\t\tdataType:\s*(\S+)", ln)
            if dt:
                cur_type = dt.group(1)
                continue
            sc = re.match(r"^\t\tsourceColumn:\s*(?:'([^']*)'|\"([^\"]*)\"|(\S+))", ln)
            if sc:
                cur_src = sc.group(1) or sc.group(2) or sc.group(3)
                continue
            # a non-indented / new top-level element ends the column
            if re.match(r"^\t(?:column|measure|partition|annotation|hierarchy)\b", ln) \
                    or (ln.strip() and not ln.startswith("\t\t")):
                flush()
                in_col = False
    flush()
    return cols


def _build_empty_table(cols: list[tuple[str, str]], original_m: list[str]) -> list[str]:
    ind = "\t\t\t\t"
    out = [f"{ind}let"]
    out.append(f"{ind}    // ---- Original converted M preserved for QVD wiring ----")
    for oml in original_m:
        stripped = oml.rstrip("\n")
        out.append(f"{ind}    // {stripped.strip()}" if stripped.strip() else f"{ind}    //")
    out.append(f"{ind}    // ---- Placeholder empty table (valid M) until data is wired ----")
    if cols:
        col_defs = ", ".join(f"{_m_colname(n)} = {_m_type(t)}" for n, t in cols)
    else:
        col_defs = '#"Column1" = type any'
    out.append(f"{ind}    Source = #table(")
    out.append(f"{ind}        type table [{col_defs}],")
    out.append(f"{ind}        {{}}")
    out.append(f"{ind}    )")
    out.append(f"{ind}in")
    out.append(f"{ind}    Source")
    return out


def _partition_m_bounds(lines: list[str]) -> tuple[int, int] | None:
    """Return (start, end) line indices spanning the partition M expression.

    start = first M line after 'source ='; end = exclusive (the following
    top-level 'annotation' line, or EOF).
    """
    src_idx = None
    for i, ln in enumerate(lines):
        if re.match(r"^\t\tsource\s*=\s*$", ln) or re.match(r"^\t\tsource\s*=", ln):
            src_idx = i
            break
    if src_idx is None:
        return None
    start = src_idx + 1
    end = len(lines)
    for j in range(start, len(lines)):
        if re.match(r"^\tannotation\b", lines[j]):
            end = j
            break
    return start, end


def _has_parse_error(m_text: str) -> bool:
    for tok in PARSE_BREAKERS:
        if isinstance(tok, str):
            if tok in m_text:
                return True
        elif tok.search(m_text):
            return True
    return False


def repair_file(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    bounds = _partition_m_bounds(lines)
    if not bounds:
        return "skip (no partition)"
    start, end = bounds
    original_m = lines[start:end]
    m_text = "\n".join(original_m)
    if not _has_parse_error(m_text):
        return "skip (M already valid)"

    cols = _parse_columns(lines)
    # strip trailing blank lines inside the M block for cleaner comments
    while original_m and not original_m[-1].strip():
        original_m.pop()
    new_m = _build_empty_table(cols, original_m)
    # preserve one trailing blank line before annotation if it existed
    new_lines = lines[:start] + new_m + [""] + lines[end:]
    path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    return f"fixed ({len(cols)} cols)"


def main(model_dir: str) -> int:
    tables_dir = Path(model_dir) / "definition" / "tables"
    if not tables_dir.is_dir():
        print(f"tables dir not found: {tables_dir}")
        return 1

    # one-time backup
    backup = Path(model_dir).parent / (Path(model_dir).name + ".backup")
    if not backup.exists():
        shutil.copytree(model_dir, backup)
        print(f"backup -> {backup}")

    for tmdl in sorted(tables_dir.glob("*.tmdl")):
        status = repair_file(tmdl)
        print(f"  {tmdl.name:<45} {status}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(r"usage: python fix_pbip_m.py <path\to\Project.SemanticModel>")
        raise SystemExit(2)
    md = sys.argv[1]
    raise SystemExit(main(md))
