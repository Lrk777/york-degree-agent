-- Generates docs/data-dictionary.md from the database's own comments:
--   psql "$DATABASE_URL" -X -q -t -A -f tools/data_dictionary.sql > docs/data-dictionary.md
WITH t AS (
  SELECT n.nspname AS sch, c.relname AS tbl, c.oid, c.relkind, obj_description(c.oid) AS tdesc
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
  WHERE n.nspname IN ('ref', 'rules', 'ops', 'api') AND c.relkind IN ('r', 'v')
), cols AS (
  SELECT t.sch, t.tbl, a.attnum, a.attname, format_type(a.atttypid, a.atttypmod) AS typ, a.attnotnull,
         col_description(t.oid, a.attnum) AS cdesc,
         EXISTS (SELECT 1 FROM pg_index i WHERE i.indrelid = t.oid AND i.indisprimary AND a.attnum = ANY (i.indkey)) AS pk
  FROM t JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum > 0 AND NOT a.attisdropped
)
SELECT '# Data dictionary' || E'\n\nGenerated from the database comments by tools/data_dictionary.sql. '
       || 'Schemas: `ref` (calendar data), `rules` (reviewed rule data), `ops` (pipeline runs, data quality), '
       || '`api` (read views the API uses).' || E'\n'
UNION ALL
SELECT * FROM (
  SELECT E'\n## ' || t.sch || '.' || t.tbl || CASE WHEN t.relkind = 'v' THEN ' (view)' ELSE '' END || E'\n\n'
         || COALESCE(t.tdesc || E'\n\n', '')
         || E'| Column | Type | Key | Null | Description |\n|---|---|---|---|---|\n'
         || string_agg('| ' || c.attname || ' | ' || c.typ || ' | ' || CASE WHEN c.pk THEN 'PK' ELSE '' END || ' | '
                       || CASE WHEN c.attnotnull THEN 'no' ELSE 'yes' END || ' | ' || COALESCE(c.cdesc, '') || ' |',
                       E'\n' ORDER BY c.attnum)
  FROM t JOIN cols c USING (sch, tbl)
  GROUP BY t.sch, t.tbl, t.relkind, t.tdesc
  ORDER BY t.sch, t.tbl) x;
