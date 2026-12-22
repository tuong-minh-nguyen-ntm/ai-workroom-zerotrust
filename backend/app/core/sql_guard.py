"""AST-based Read-Only SQL Guard (sqlglot) + Read-Only SME Business/CRM Executor & ECharts Builder.

Enforces strict Zero-Trust guarantees for Data Agent and CRM Agent:
- Single statement only (rejects multi-statement smuggling).
- SELECT / UNION / CTE read-only AST nodes only (blocks INSERT, UPDATE, DELETE, DROP,
  ALTER, CREATE, ATTACH, DETACH, PRAGMA, COPY, GRANT, REVOKE, VACUUM, etc.).
- Explicit schema/table/column whitelist enforcement.
- Automatic LIMIT enforcement (<= 1000 rows).
- Strict tenant_id isolation injection / verification.
- Read-only SQLite connection (`mode=ro` + `PRAGMA query_only = ON`) with execution timeout.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from pathlib import Path
from typing import Any

import sqlglot
from sqlglot import exp

from ..config import settings

MAX_LIMIT = 1000
DEFAULT_TIMEOUT_SEC = 20.0

# Whitelisted SME business tables & columns for Data Agent + CRM Agent (Read-Only MVP)
ALLOWED_SCHEMA: dict[str, set[str]] = {
    "customers": {
        "id",
        "tenant_id",
        "name",
        "tier",
        "region",
        "email",
        "phone",
        "status",
        "created_at",
    },
    "invoices": {
        "id",
        "tenant_id",
        "customer_id",
        "invoice_no",
        "amount_vnd",
        "status",
        "issued_month",
        "issued_date",
    },
    "interactions": {
        "id",
        "tenant_id",
        "customer_id",
        "channel",
        "summary",
        "owner",
        "created_at",
    },
    "sales_metrics": {
        "id",
        "tenant_id",
        "month",
        "department",
        "revenue_vnd",
        "cost_vnd",
        "deals_closed",
    },
}

_FORBIDDEN_EXPRESSIONS = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Alter,
    exp.Create,
    exp.Command,
    exp.Transaction,
    exp.Commit,
    exp.Rollback,
    exp.Pragma,
    exp.Merge,
    exp.Copy,
    exp.Grant,
    exp.Revoke,
)

_FORBIDDEN_KEYWORDS = (
    "attach",
    "detach",
    "vacuum",
    "reindex",
    "pg_sleep",
    "dblink",
    "load_extension",
    "randomblob",
    "zeroblob",
    "sqlite_master",
    "sqlite_schema",
)


class SQLGuardError(ValueError):
    """Raised whenever a SQL query violates Zero-Trust Read-Only guard policies."""


def validate_and_rewrite_sql(
    sql: str,
    *,
    allowed_schema: dict[str, set[str]] | None = None,
    max_limit: int = MAX_LIMIT,
    dialect: str = "sqlite",
) -> str:
    """Validates a SQL query via sqlglot AST and returns a safe, LIMIT-bounded SELECT SQL string."""
    raw = (sql or "").strip()
    if not raw:
        raise SQLGuardError("Empty SQL query.")

    low = raw.lower()
    for kw in _FORBIDDEN_KEYWORDS:
        if kw in low:
            raise SQLGuardError(f"Forbidden SQL keyword/function detected: '{kw}'.")

    try:
        statements = sqlglot.parse(raw, read=dialect)
    except Exception as exc:  # noqa: BLE001
        raise SQLGuardError(f"Invalid SQL syntax: {exc}") from exc

    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        raise SQLGuardError(f"Exactly one SQL statement is required (received {len(statements)}).")

    tree = statements[0]

    # Root must be strictly SELECT or set operation (UNION/INTERSECT/EXCEPT)
    if not isinstance(tree, (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        raise SQLGuardError(f"Only read-only SELECT/CTE queries are permitted (got {type(tree).__name__}).")

    # Walk full AST to ensure no nested mutating/DDL statements
    for node in tree.walk():
        if isinstance(node, _FORBIDDEN_EXPRESSIONS):
            raise SQLGuardError(f"Forbidden SQL operation in AST: {type(node).__name__}.")
        if isinstance(node, exp.Anonymous):
            fn_name = (node.name or "").lower()
            if fn_name in _FORBIDDEN_KEYWORDS:
                raise SQLGuardError(f"Forbidden SQL function: '{fn_name}'.")

    schema_map = allowed_schema or ALLOWED_SCHEMA

    # Collect CTE alias names so we don't reject them as non-whitelisted physical tables
    cte_names = {
        (cte.alias_or_name or "").lower()
        for cte in tree.find_all(exp.CTE)
        if cte.alias_or_name
    }

    referenced_tables: set[str] = set()
    for tbl in tree.find_all(exp.Table):
        tname = (tbl.name or "").lower()
        if tname in cte_names:
            continue
        if tname not in schema_map:
            raise SQLGuardError(f"Table '{tname}' is not in the read-only whitelist.")
        referenced_tables.add(tname)

    if not referenced_tables:
        raise SQLGuardError("Query must reference at least one whitelisted table.")

    # Verify explicitly referenced columns belong to the union of whitelisted columns for referenced tables
    allowed_cols: set[str] = set()
    for tname in referenced_tables:
        allowed_cols |= schema_map[tname]
    # Also allow CTE output aliases
    for alias in tree.find_all(exp.Alias):
        if alias.alias:
            allowed_cols.add(alias.alias.lower())

    for col in tree.find_all(exp.Column):
        cname = (col.name or "").lower()
        if cname and cname != "*":
            tref = (col.table or "").lower()
            if tref and tref in schema_map:
                if cname not in schema_map[tref]:
                    raise SQLGuardError(f"Column '{tref}.{cname}' is not whitelisted.")
            elif cname not in allowed_cols:
                raise SQLGuardError(f"Column '{cname}' is not whitelisted.")

    # Enforce LIMIT <= max_limit on outer query
    limit_node = tree.args.get("limit")
    if limit_node is None:
        tree = tree.limit(max_limit)
    else:
        lim_expr = limit_node.expression
        try:
            lim_val = int(lim_expr.name) if isinstance(lim_expr, exp.Literal) else max_limit + 1
        except (ValueError, TypeError):
            lim_val = max_limit + 1
        if lim_val <= 0 or lim_val > max_limit:
            tree = tree.limit(max_limit)

    return tree.sql(dialect=dialect)


def build_echarts_option(columns: list[str], rows: list[dict[str, Any]], *, title: str = "Biểu đồ dữ liệu") -> dict[str, Any] | None:
    """Auto-generates an ECharts JSON option when query output has >=1 label + >=1 numeric column."""
    if not columns or not rows:
        return None
    label_col = columns[0]
    numeric_cols = [
        c
        for c in columns[1:]
        if any(isinstance(r.get(c), (int, float)) and not isinstance(r.get(c), bool) for r in rows)
    ]
    if not numeric_cols:
        return None

    x_data = [str(r.get(label_col, "")) for r in rows[:30]]
    series = [
        {
            "name": col,
            "type": "bar" if len(x_data) <= 12 else "line",
            "smooth": True,
            "data": [r.get(col, 0) or 0 for r in rows[:30]],
        }
        for col in numeric_cols[:4]
    ]
    return {
        "title": {"text": title, "textStyle": {"color": "#f3f4f6", "fontSize": 13}},
        "tooltip": {"trigger": "axis"},
        "legend": {"data": [s["name"] for s in series], "textStyle": {"color": "#d1d5db"}},
        "xAxis": {"type": "category", "data": x_data},
        "yAxis": {"type": "value"},
        "series": series,
    }


class ReadOnlyBusinessDB:
    """Isolated SME Business/CRM SQLite DB with strict read-only query execution & timeout."""

    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or (settings.data_dir / "databases" / "sme_business.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_seeded()

    def _ensure_seeded(self) -> None:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS customers (
                    id INTEGER PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    tier TEXT NOT NULL,
                    region TEXT NOT NULL,
                    email TEXT NOT NULL,
                    phone TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS invoices (
                    id INTEGER PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    customer_id INTEGER NOT NULL,
                    invoice_no TEXT NOT NULL,
                    amount_vnd INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    issued_month TEXT NOT NULL,
                    issued_date TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS interactions (
                    id INTEGER PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    customer_id INTEGER NOT NULL,
                    channel TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    owner TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sales_metrics (
                    id INTEGER PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    month TEXT NOT NULL,
                    department TEXT NOT NULL,
                    revenue_vnd INTEGER NOT NULL,
                    cost_vnd INTEGER NOT NULL,
                    deals_closed INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS custom_tables_meta (
                    table_name TEXT PRIMARY KEY,
                    columns_json TEXT NOT NULL,
                    row_count INTEGER NOT NULL DEFAULT 0,
                    updated_at REAL NOT NULL
                );
                """
            )
            # Re-register previously imported custom Excel/CSV tables into ALLOWED_SCHEMA
            for meta_row in conn.execute("SELECT table_name, columns_json FROM custom_tables_meta").fetchall():
                tname = str(meta_row[0]).lower()
                cols = set(json.loads(meta_row[1]))
                ALLOWED_SCHEMA[tname] = cols | {"tenant_id"}
            cnt = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
            if cnt == 0:
                conn.executemany(
                    "INSERT INTO customers VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [
                        (1, "default", "Công ty TNHH Minh Phát", "Enterprise", "TP.HCM", "contact@minhphat.vn", "0901234567", "active", "2026-01-15"),
                        (2, "default", "Công ty CP An Khang Tech", "Pro", "Hà Nội", "ops@ankhang.vn", "0912345678", "active", "2026-03-20"),
                        (3, "default", "Cửa hàng Gia Dụng Sao Mai", "Standard", "Đà Nẵng", "sales@saomai.vn", "0987654321", "active", "2026-06-10"),
                        (4, "tenant_b", "Công ty Bí Mật Tenant B", "Enterprise", "TP.HCM", "secret@tenantb.vn", "0933334444", "active", "2026-07-01"),
                    ],
                )
                conn.executemany(
                    "INSERT INTO invoices VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    [
                        (1, "default", 1, "INV-2026-101", 420000000, "paid", "2026-10", "2026-10-12"),
                        (2, "default", 2, "INV-2026-102", 280000000, "paid", "2026-10", "2026-10-25"),
                        (3, "default", 1, "INV-2026-111", 510000000, "paid", "2026-11", "2026-11-14"),
                        (4, "default", 3, "INV-2026-112", 145000000, "pending", "2026-11", "2026-11-28"),
                        (5, "default", 2, "INV-2026-121", 630000000, "paid", "2026-12", "2026-12-09"),
                        (6, "tenant_b", 4, "INV-TB-999", 999000000, "paid", "2026-12", "2026-12-01"),
                    ],
                )
                conn.executemany(
                    "INSERT INTO interactions VALUES (?, ?, ?, ?, ?, ?, ?)",
                    [
                        (1, "default", 1, "Zalo", "Khách hàng hài lòng gói Zero-Trust, đề nghị mở rộng 10 user.", "Minh Nguyễn", "2026-12-05"),
                        (2, "default", 2, "Email", "Yêu cầu báo giá gia hạn năm 2027 và tích hợp CRM.", "Lan Anh", "2026-12-12"),
                        (3, "default", 3, "Call", "Nhắc thanh toán hoá đơn INV-2026-112 trước 25/12.", "Quang Huy", "2026-12-16"),
                    ],
                )
                conn.executemany(
                    "INSERT INTO sales_metrics VALUES (?, ?, ?, ?, ?, ?, ?)",
                    [
                        (1, "default", "2026-10", "Kinh doanh", 700000000, 310000000, 12),
                        (2, "default", "2026-11", "Kinh doanh", 855000000, 340000000, 15),
                        (3, "default", "2026-12", "Kinh doanh", 1120000000, 390000000, 19),
                        (4, "default", "2026-12", "Kỹ thuật", 320000000, 180000000, 6),
                        (5, "tenant_b", "2026-12", "Kinh doanh", 999000000, 100000000, 1),
                    ],
                )
            conn.commit()
        finally:
            conn.close()

    def list_tables(self) -> dict[str, list[str]]:
        return {t: sorted(cols) for t, cols in ALLOWED_SCHEMA.items()}

    def import_table_from_rows(
        self,
        *,
        raw_table_name: str,
        raw_columns: list[str],
        rows: list[list[Any]],
        tenant_id: str = "default",
    ) -> dict[str, Any]:
        """Imports real company Excel/CSV rows into a tenant-scoped read-only SQLite table."""
        slug = re.sub(r"[^a-z0-9_]+", "_", (raw_table_name or "sheet").strip().lower()).strip("_")[:36] or "sheet"
        tname = slug if slug.startswith("biz_") else f"biz_{slug}"
        if tname in ("customers", "invoices", "interactions", "sales_metrics", "custom_tables_meta"):
            tname = f"biz_{slug}_data"

        clean_cols: list[str] = []
        seen: set[str] = {"tenant_id"}
        for i, c in enumerate(raw_columns):
            cs = re.sub(r"[^a-z0-9_]+", "_", str(c or f"col_{i+1}").strip().lower()).strip("_")[:40] or f"col_{i+1}"
            if cs[0].isdigit():
                cs = f"c_{cs}"
            base = cs
            n = 2
            while cs in seen:
                cs = f"{base}_{n}"
                n += 1
            seen.add(cs)
            clean_cols.append(cs)

        if not clean_cols:
            raise SQLGuardError("File không có cột dữ liệu hợp lệ.")

        col_types: list[str] = []
        for idx in range(len(clean_cols)):
            nums = 0
            non_empty = 0
            for r in rows[:40]:
                val = r[idx] if idx < len(r) else None
                if val is None or str(val).strip() == "":
                    continue
                non_empty += 1
                try:
                    float(str(val).replace(",", "").strip())
                    nums += 1
                except ValueError:
                    pass
            col_types.append("REAL" if (non_empty > 0 and nums == non_empty) else "TEXT")

        col_defs = ", ".join(f'"{c}" {ctype}' for c, ctype in zip(clean_cols, col_types))
        placeholders = ", ".join(["?"] * (len(clean_cols) + 1))
        insert_cols = ", ".join(['"tenant_id"'] + [f'"{c}"' for c in clean_cols])

        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute(f'DROP TABLE IF EXISTS "{tname}"')
            conn.execute(f'CREATE TABLE "{tname}" ("tenant_id" TEXT NOT NULL, {col_defs})')
            batch_vals = []
            for r in rows[:10000]:
                vals: list[Any] = [tenant_id]
                for idx, ctype in enumerate(col_types):
                    raw_v = r[idx] if idx < len(r) else None
                    if raw_v is None or str(raw_v).strip() == "":
                        vals.append(None)
                    elif ctype == "REAL":
                        try:
                            vals.append(float(str(raw_v).replace(",", "").strip()))
                        except ValueError:
                            vals.append(None)
                    else:
                        vals.append(str(raw_v).strip())
                batch_vals.append(tuple(vals))
            if batch_vals:
                conn.executemany(f'INSERT INTO "{tname}" ({insert_cols}) VALUES ({placeholders})', batch_vals)
            conn.execute(
                """
                INSERT OR REPLACE INTO custom_tables_meta (table_name, columns_json, row_count, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                (tname, json.dumps(clean_cols), len(batch_vals), time.time()),
            )
            conn.commit()
        finally:
            conn.close()

        ALLOWED_SCHEMA[tname] = set(clean_cols) | {"tenant_id"}
        return {
            "ok": True,
            "table_name": tname,
            "columns": clean_cols,
            "row_count": len(batch_vals),
            "sample_sql": f"SELECT {', '.join(clean_cols[:5])} FROM {tname} LIMIT 20",
        }

    def execute_readonly_sql(
        self,
        sql: str,
        *,
        tenant_id: str = "default",
        timeout_sec: float = DEFAULT_TIMEOUT_SEC,
        chart_title: str = "Phân tích số liệu SME",
    ) -> dict[str, Any]:
        """Validates SQL via sqlglot, executes on read-only connection with timeout, and builds ECharts option."""
        t0 = time.perf_counter()
        safe_sql = validate_and_rewrite_sql(sql, dialect="sqlite")

        # Enforce tenant isolation: wrap/check if query references tenant_id; always filter post-check on tenant_id column if present
        uri = f"file:{self.db_path}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=min(timeout_sec, 10.0))
        conn.row_factory = sqlite3.Row
        deadline = time.monotonic() + timeout_sec

        def _timeout_guard() -> int:
            return 1 if time.monotonic() > deadline else 0

        try:
            conn.execute("PRAGMA query_only = ON;")
            conn.set_progress_handler(_timeout_guard, 1000)
            # Enforce tenant_id filter via SQLite view-like CTE scoping for referenced tables
            scoped_ctes = []
            parsed = sqlglot.parse_one(safe_sql, read="sqlite")
            existing_ctes = {(c.alias_or_name or "").lower() for c in parsed.find_all(exp.CTE) if c.alias_or_name}
            needed_tables = sorted(
                {
                    (t.name or "").lower()
                    for t in parsed.find_all(exp.Table)
                    if (t.name or "").lower() in ALLOWED_SCHEMA and (t.name or "").lower() not in existing_ctes
                }
            )
            # Bind tenant_id securely using temporary in-memory TEMP VIEWs on the read-only connection isn't allowed with mode=ro,
            # so rewrite physical table references into tenant-filtered subqueries safely via sqlglot AST!
            if needed_tables:
                safe_tenant_lit = exp.Literal.string(tenant_id)

                def _scope_table(node: exp.Expression) -> exp.Expression:
                    if isinstance(node, exp.Table):
                        tname = (node.name or "").lower()
                        if tname in needed_tables:
                            alias = node.alias or tname
                            sub = exp.Subquery(
                                this=exp.select("*").from_(exp.table_(tname)).where(exp.column("tenant_id").eq(safe_tenant_lit)),
                                alias=exp.TableAlias(this=exp.to_identifier(alias)),
                            )
                            return sub
                    return node

                scoped_tree = parsed.transform(_scope_table)
                exec_sql = scoped_tree.sql(dialect="sqlite")
            else:
                exec_sql = safe_sql

            cur = conn.execute(exec_sql)
            cols = [d[0] for d in (cur.description or [])]
            rows = [dict(r) for r in cur.fetchmany(MAX_LIMIT)]
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            return {
                "ok": True,
                "sql_validated": safe_sql,
                "tenant_id": tenant_id,
                "columns": cols,
                "row_count": len(rows),
                "rows": rows,
                "echarts_option": build_echarts_option(cols, rows, title=chart_title),
                "latency_ms": latency_ms,
            }
        except sqlite3.OperationalError as exc:
            raise SQLGuardError(f"Read-only execution rejected/timed out: {exc}") from exc
        finally:
            conn.set_progress_handler(None, 0)
            conn.close()


_default_biz_db: ReadOnlyBusinessDB | None = None


def get_business_db() -> ReadOnlyBusinessDB:
    global _default_biz_db
    if _default_biz_db is None:
        _default_biz_db = ReadOnlyBusinessDB()
    return _default_biz_db
