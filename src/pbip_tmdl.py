"""
Reusable helpers for generating Power BI **TMDL** semantic-model definitions
(the text format used by a ``.pbip`` project's ``*.SemanticModel/definition``).

These helpers contain *no* project- or customer-specific data. Feed them your
own table/column/measure/relationship definitions (e.g. from a JSON config) and
they emit valid TMDL that Power BI Desktop can open.

Hard-won conventions baked in (see docs/troubleshooting.md):

* Key / ID columns get ``summarizeBy: none`` **and**
  ``annotation SummarizationSetBy = User``. Without the ``User`` annotation
  Power BI re-defaults integer columns to Sum (the field shows a Σ), which is
  wrong for keys. Use :func:`key_col` / :func:`dim_col` for those.
* Value columns that really are additive facts use ``summarizeBy: sum``.
* m-partition sources are indented 4 tabs under ``source =`` (proven to load).
* Identifiers containing spaces / ``%`` / ``/`` are single-quoted in TMDL and
  referenced as ``#"name"`` inside M.
"""
from __future__ import annotations

import uuid
from typing import Iterable, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# Identifier + primitive helpers
# ---------------------------------------------------------------------------
def tag() -> str:
    """A fresh lineageTag (GUID)."""
    return str(uuid.uuid4())


def q(name: str) -> str:
    """TMDL-quote an identifier only if it contains special characters."""
    if name and all(c.isalnum() or c == "_" for c in name):
        return name
    return "'" + name.replace("'", "''") + "'"


# ---------------------------------------------------------------------------
# Columns
# ---------------------------------------------------------------------------
def col_block(
    name: str,
    dtype: str,
    summarize: str = "none",
    is_key: bool = False,
    data_category: Optional[str] = None,
    fmt: Optional[str] = None,
    set_by: str = "Automatic",
) -> str:
    """One TMDL ``column`` block.

    Parameters
    ----------
    dtype:      TMDL data type (int64, double, string, dateTime, boolean, ...)
    summarize:  default aggregation (none | sum | ...).
    is_key:     mark the column as the table key (``isKey``).
    set_by:     ``SummarizationSetBy`` annotation. Use ``"User"`` to *lock* the
                summarization so Power BI does not auto-override it.
    """
    lines = [f"\tcolumn {q(name)}"]
    lines.append(f"\t\tdataType: {dtype}")
    if fmt:
        lines.append(f"\t\tformatString: {fmt}")
    lines.append(f"\t\tlineageTag: {tag()}")
    lines.append(f"\t\tsummarizeBy: {summarize}")
    lines.append(f"\t\tsourceColumn: {q(name)}")
    if is_key:
        lines.append("\t\tisKey")
    if data_category:
        lines.append(f"\t\tdataCategory: {data_category}")
    lines.append("")
    lines.append(f"\t\tannotation SummarizationSetBy = {set_by}")
    lines.append("")
    return "\n".join(lines)


def dim_col(name: str, dtype: str, is_key: bool = False,
            data_category: Optional[str] = None) -> str:
    """A dimension column that must never auto-aggregate (locked to ``none``)."""
    return col_block(name, dtype, summarize="none", is_key=is_key,
                     data_category=data_category, set_by="User")


def key_col(name: str, dtype: str = "int64", is_key: bool = False,
            data_category: Optional[str] = None) -> str:
    """A key / foreign-key column: locked so it never shows a Σ (sum)."""
    return col_block(name, dtype, summarize="none", is_key=is_key,
                     data_category=data_category, set_by="User")


def value_col(name: str, dtype: str = "double", fmt: Optional[str] = None) -> str:
    """An additive fact measure column (summarizeBy: sum)."""
    return col_block(name, dtype, summarize="sum", fmt=fmt, set_by="Automatic")


# ---------------------------------------------------------------------------
# Measures
# ---------------------------------------------------------------------------
def measure_block(name: str, dax: str, fmt: Optional[str] = None,
                  folder: Optional[str] = None) -> str:
    """One TMDL ``measure`` block."""
    lines = [f"\tmeasure {q(name)} = {dax}"]
    if fmt:
        lines.append(f"\t\tformatString: {fmt}")
    if folder:
        lines.append(f"\t\tdisplayFolder: {folder}")
    lines.append(f"\t\tlineageTag: {tag()}")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Partitions (Power Query M source) + table assembly
# ---------------------------------------------------------------------------
def indent_m(m: str, tabs: int = 4) -> str:
    """Indent an M expression so it sits correctly under ``source =``."""
    pad = "\t" * tabs
    return "\n".join(pad + ln if ln else pad + ln for ln in m.split("\n"))


def partition_block(table_name: str, m_source: str, mode: str = "import") -> str:
    return (
        f"\tpartition {q(table_name)} = m\n"
        f"\t\tmode: {mode}\n"
        f"\t\tsource =\n"
        f"{indent_m(m_source, 4)}\n"
    )


def table_file(table_name: str, columns_tmdl: str, m_source: str,
               measures_tmdl: str = "", mode: str = "import") -> str:
    """Assemble a full ``<table>.tmdl`` file body."""
    parts = [f"table {q(table_name)}", f"\tlineageTag: {tag()}", ""]
    if measures_tmdl:
        parts.append(measures_tmdl)
    parts.append(columns_tmdl)
    parts.append(partition_block(table_name, m_source, mode))
    parts.append("\tannotation PBI_ResultType = Table")
    parts.append("")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Relationships (star schema: dimension = one side, fact = many side)
# ---------------------------------------------------------------------------
def rel_block(from_tbl: str, from_col: str, to_tbl: str, to_col: str,
              cross_filter: str = "oneDirection") -> str:
    """A single relationship. ``from`` is the MANY side (fact), ``to`` the ONE
    side (dimension)."""
    return (
        f"relationship {tag()}\n"
        f"\tfromColumn: {q(from_tbl)}.{q(from_col)}\n"
        f"\ttoColumn: {q(to_tbl)}.{q(to_col)}\n"
        f"\tcrossFilteringBehavior: {cross_filter}\n"
    )


def relationships_file(rels: Iterable[Tuple[str, str, str, str]]) -> str:
    """Render a ``relationships.tmdl`` from ``(fact, fk, dim, pk)`` tuples."""
    return "\n".join(rel_block(*r) for r in rels)


# ---------------------------------------------------------------------------
# model.tmdl / expressions.tmdl / perspectives.tmdl
# ---------------------------------------------------------------------------
def model_file(table_order: Sequence[str],
               expression_refs: Sequence[str] = (),
               perspective: Optional[str] = "Full Model",
               culture: str = "en-US") -> str:
    lines = [
        "model Model",
        f"\tculture: {culture}",
        "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
        f"\tsourceQueryCulture: {culture}",
        "\tdataAccessOptions",
        "\t\tlegacyRedirects",
        "\t\treturnErrorValuesAsNull",
        "",
        'annotation PBI_QueryOrder = ["' + '","'.join(table_order) + '"]',
        "",
    ]
    for t in table_order:
        lines.append(f"ref table {q(t)}")
    lines.append("")
    for e in expression_refs:
        lines.append(f"ref expression {q(e)}")
    if expression_refs:
        lines.append("")
    if perspective:
        lines.append(f"ref perspective {q(perspective)}")
    lines.append("")
    return "\n".join(lines)


def text_parameter(name: str, value: str) -> str:
    """A TMDL text *parameter* expression (e.g. a SQL server / database name).

    Kept as a parameter so the actual value is set in Power BI Desktop and never
    hardcoded into source control.
    """
    return (f'expression {q(name)} = "{value}" '
            f'meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]')


def expressions_file(parameters: Sequence[Tuple[str, str]]) -> str:
    """Render an ``expressions.tmdl`` from ``(name, default_value)`` pairs."""
    return "\n\n".join(text_parameter(n, v) for n, v in parameters) + "\n"


def perspectives_file(table_order: Sequence[str],
                      perspective: str = "Full Model") -> str:
    lines = [f"perspective {q(perspective)}"]
    lines += [f"\tperspectiveTable {q(t)}" for t in table_order]
    lines.append("")
    return "\n".join(lines)
