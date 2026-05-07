"""SQL query constants for database introspection.

Toutes les requêtes sont compatibles Odoo v12 à v19.
Les colonnes optionnelles (absentes dans certaines versions)
sont gérées via COALESCE ou LEFT JOIN avec des valeurs par défaut.
"""

# ──────────────────────────────────────────────
# ORM-level queries (Odoo system tables)
# ──────────────────────────────────────────────

GET_ODOO_VERSION = """
SELECT latest_version FROM ir_module_module
WHERE name = 'base' AND state = 'installed'
LIMIT 1;
"""

# ir_model : pas de colonne "info" dans toutes les versions.
# transient existe en bool depuis v8.
GET_MODELS = """
SELECT
    m.id,
    m.model,
    m.name,
    COALESCE(m.transient, false) AS transient
FROM ir_model m
ORDER BY m.model;
"""

# ir_model_fields :
#   - "selection" existe en v12-v15 (TEXT contenant repr Python).
#     En v16+, cette colonne N'EXISTE PLUS (migré vers ir_model_fields_selection).
#   - "store" est le nom réel (pas "stored").
#   - "index" existe depuis v8 (boolean).
#   - "compute" contient le nom de la méthode (text, nullable).
#   - "related" contient le chemin (char, nullable).
#   - "translate" est un boolean.
GET_MODEL_FIELDS = """
SELECT
    f.id,
    f.name,
    f.model,
    f.ttype,
    f.relation,
    f.relation_field,
    COALESCE(f.required, false) AS required,
    COALESCE(f.store, true) AS stored,
    COALESCE(f.index, false) AS index,
    COALESCE(f.readonly, false) AS readonly,
    COALESCE(f.translate, false) AS translate,
    f.compute,
    f.related
FROM ir_model_fields f
WHERE f.store = true OR f.ttype IN ('many2many', 'one2many')
ORDER BY f.model, f.name;
"""

# Requête pour les sélections - v12-v15 (colonne 'selection' sur ir_model_fields)
GET_FIELD_SELECTIONS_LEGACY = """
SELECT f.id AS field_id, f.selection
FROM ir_model_fields f
WHERE f.selection IS NOT NULL AND f.selection != '[]'
ORDER BY f.id;
"""

# Requête pour les sélections - v16+ (table séparée ir_model_fields_selection)
GET_FIELD_SELECTIONS_V16 = """
SELECT
    fs.field_id,
    array_agg(fs.value ORDER BY fs.sequence, fs.id) AS selection_keys
FROM ir_model_fields_selection fs
GROUP BY fs.field_id
ORDER BY fs.field_id;
"""

GET_XMLIDS = """
SELECT module, name, model, res_id, noupdate
FROM ir_model_data
ORDER BY module, name;
"""

# ir_module_module : "author" est un text, "category_id" est un FK int.
# On fait un LEFT JOIN pour récupérer le nom de la catégorie si besoin.
GET_MODULES = """
SELECT
    m.name,
    m.state,
    m.latest_version,
    m.author,
    c.name AS category
FROM ir_module_module m
LEFT JOIN ir_module_category c ON c.id = m.category_id
ORDER BY m.name;
"""

GET_MODEL_XMLIDS = """
SELECT d.module, d.name, d.model, d.res_id
FROM ir_model_data d
WHERE d.model IN ('ir.model', 'ir.model.fields')
ORDER BY d.module, d.name;
"""

# ──────────────────────────────────────────────
# PostgreSQL schema introspection queries
# ──────────────────────────────────────────────

GET_TABLES = """
SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'public'
  AND table_type = 'BASE TABLE'
ORDER BY table_name;
"""

GET_COLUMNS = """
SELECT
    table_name,
    column_name,
    data_type,
    is_nullable = 'YES' AS is_nullable,
    column_default,
    character_maximum_length,
    numeric_precision
FROM information_schema.columns
WHERE table_schema = 'public'
ORDER BY table_name, ordinal_position;
"""

GET_INDEXES = """
SELECT
    i.relname AS index_name,
    t.relname AS table_name,
    array_agg(a.attname ORDER BY k.n) AS columns,
    ix.indisunique AS is_unique,
    pg_get_indexdef(ix.indexrelid) AS index_definition
FROM pg_index ix
JOIN pg_class i ON i.oid = ix.indexrelid
JOIN pg_class t ON t.oid = ix.indrelid
JOIN pg_namespace n ON n.oid = t.relnamespace
CROSS JOIN LATERAL unnest(ix.indkey) WITH ORDINALITY AS k(attnum, n)
JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = k.attnum
WHERE n.nspname = 'public'
GROUP BY i.relname, t.relname, ix.indisunique, ix.indexrelid
ORDER BY t.relname, i.relname;
"""

GET_CONSTRAINTS = """
SELECT
    c.conname AS constraint_name,
    t.relname AS table_name,
    c.contype AS constraint_type,
    array_agg(a.attname ORDER BY k.n) FILTER (WHERE a.attname IS NOT NULL) AS columns,
    ft.relname AS foreign_table,
    array_agg(fa.attname ORDER BY fk.n) FILTER (WHERE fa.attname IS NOT NULL) AS foreign_columns,
    pg_get_constraintdef(c.oid) AS definition
FROM pg_constraint c
JOIN pg_class t ON t.oid = c.conrelid
JOIN pg_namespace n ON n.oid = t.relnamespace
LEFT JOIN pg_class ft ON ft.oid = c.confrelid
CROSS JOIN LATERAL unnest(c.conkey) WITH ORDINALITY AS k(attnum, n)
LEFT JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = k.attnum
LEFT JOIN LATERAL unnest(c.confkey) WITH ORDINALITY AS fk(attnum, n) ON true
LEFT JOIN pg_attribute fa ON fa.attrelid = ft.oid AND fa.attnum = fk.attnum AND fk.n = k.n
WHERE n.nspname = 'public'
GROUP BY c.conname, t.relname, c.contype, ft.relname, c.oid
ORDER BY t.relname, c.conname;
"""

GET_TABLE_ROW_COUNTS = """
SELECT
    relname AS table_name,
    n_live_tup AS row_count
FROM pg_stat_user_tables
WHERE schemaname = 'public'
ORDER BY relname;
"""

CHECK_TABLE_EXISTS = """
SELECT EXISTS (
    SELECT 1 FROM information_schema.tables
    WHERE table_schema = 'public' AND table_name = %s
);
"""

CHECK_COLUMN_EXISTS = """
SELECT EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'public' AND table_name = %s AND column_name = %s
);
"""

# ──────────────────────────────────────────────
# Vues Odoo (ir_ui_view)
# Utilisé par ViewExtractor.
# arch_db existe depuis v13 (JSONB traduit).
# On utilise COALESCE pour retomber sur arch (XML) si arch_db est NULL.
# ──────────────────────────────────────────────

GET_VIEWS = """
SELECT
    v.id,
    v.name,
    COALESCE(v.model, '') AS model,
    COALESCE(v.type, '') AS type,
    COALESCE(v.priority, 16) AS priority,
    v.arch_db AS arch,
    d.module,
    d.name AS xmlid_name
FROM ir_ui_view v
LEFT JOIN ir_model_data d
    ON d.model = 'ir.ui.view' AND d.res_id = v.id
WHERE v.active = true
ORDER BY v.model, v.priority;
"""
