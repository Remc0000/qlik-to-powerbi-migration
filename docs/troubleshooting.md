# Troubleshooting & hard-won lessons

Concrete problems hit during a real Qlik→Power BI migration, and the fixes.

## 1. Key columns show a Σ (get summed)

**Symptom:** integer key/ID columns appear with a summation icon and get
aggregated in visuals.

**Cause:** setting only `summarizeBy: none` is not enough. If the column also
has `annotation SummarizationSetBy = Automatic`, Power BI re-applies a default
aggregation (Sum) to integer columns.

**Fix:** lock it by setting **both**:

```tmdl
	column ProductKey
		dataType: int64
		summarizeBy: none
		sourceColumn: ProductKey
		annotation SummarizationSetBy = User
```

`pbip_tmdl.key_col()` / `dim_col()` do this for you.

## 2. A dimension won't join the fact

**Symptom:** a relationship exists in `relationships.tmdl` but stays inactive;
the dimension doesn't filter the fact.

**Cause:** the "one" side (dimension) has **non-unique** key values in the
source, so Power BI cannot activate a many-to-one relationship.

**Fix:** force uniqueness in the dimension's M as the final step:

```m
    Dedup = Table.Distinct(Sel, {"ProductKey"})
in
    Dedup
```

`examples/build_model_from_config.py` applies `Table.Distinct` to every
dimension automatically. **Note:** the effect is only visible after a refresh
against the real source.

## 3. Fact key columns look "empty"

**Symptom:** in a single (concatenated) fact table, some key columns are null
for large numbers of rows.

**Cause / verdict:** this is **by design** for a Qlik-style concatenated fact.
When you union several loads (e.g. movements + current-stock + overstock) into
one table with `Table.Combine`, each row-type only populates its own keys;
missing columns are filled with null. It is faithful to the Qlik model, not a
bug. If you prefer no empty keys, split into separate fact tables instead.

## 4. Concatenated fact pattern (M sketch)

```m
let
    Movements = ... ,          // rows with MovementKey, DateKey
    Stock     = ... ,          // rows with StockKey (no MovementKey/DateKey)
    Combined  = Table.Combine({Movements, Stock}),   // fills missing cols with null
    Typed     = Table.TransformColumnTypes(Combined, { ... })
in
    Typed
```

`Table.Combine` unions tables with differing columns, filling gaps with null -
exactly the concatenated-fact behaviour.

## 5. Generated project won't open ("Token Literal expected")

**Symptom:** the freshly converted `.pbip` fails to open; Power BI reports an
M-engine parse error.

**Cause:** Power BI parses **every** partition's M on load. One converted
partition with a syntax error (doubled quotes, single-quoted strings,
`%`-prefixed bare identifiers, `null()`, `each //`, or the non-existent
`Qvd.Document` connector) blocks the whole project.

**Fix:** `src/fix_pbip_m.py` replaces only the broken partition M with a valid
empty typed table (keeping the original M as comments) so the project opens;
you then wire real sources per table.

## 6. Date-key type / calendar generation

* When building a Calendar from the fact's date range, guard against an empty or
  failed date list (fall back to a fixed range) so the table always generates.
* Qlik dates may arrive as numeric serials (days since 1899-12-30) or native
  date/datetime; convert defensively in M based on the value type.

## 7. TMDL / PBIR format notes

* m-partition sources are indented **4 tabs** under `source =`.
* Identifiers with spaces / `%` / `/` are single-quoted in TMDL and referenced
  as `#"name"` in M; single quotes inside TMDL identifiers are doubled.
* PBIR field references:
  `{"Column"|"Measure": {"Expression": {"SourceRef": {"Entity": T}}, "Property": N}}`
  plus a sibling `queryRef` = `"Entity.Property"`. Empty slicers have no `query`.
* Keep SQL server/database as TMDL **parameters** (`expressions.tmdl`) so real
  values are set in Desktop and never committed.
