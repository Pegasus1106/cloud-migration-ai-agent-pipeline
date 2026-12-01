"""In-memory SQLite plan store: the "Ask the plan" back end when Neo4j is not running.

Same facts as the Neo4j graph (one row per server, one row per dependency), built from the run
state in milliseconds, so Q&A works on a laptop without Docker. Read-only is enforced by SQLite
itself: an authorizer callback denies every operation except reading, and `PRAGMA query_only`
is set, so even a query that slips past the text guard cannot change anything.
"""

import re
import sqlite3

SCHEMA_DESCRIPTION = """\
SQLite tables for the current migration plan.
Table servers (one row per server):
  id TEXT (e.g. 'SRV-001'), hostname TEXT, app TEXT (application name), os TEXT, cpu REAL (vCPU), ram REAL (GB),
  storage REAL (GB), transfer_gb REAL, business_tags TEXT (e.g. 'PCI-DSS'), normalized_cpu REAL (%),
  current_monthly_cost REAL (USD), early_migration_requested INTEGER (0/1), audit_flag INTEGER (0/1: incomplete data),
  inbound_degree INTEGER (how many servers call it), outbound_degree INTEGER,
  wcc_id TEXT, scc_id TEXT, scc_size INTEGER (servers in its dependency cycle; 1 = no cycle), community_id TEXT,
  target_size TEXT (AWS instance type), aws_monthly_cost REAL (USD), savings_amount REAL (USD/month),
  risk_level TEXT ('Low' | 'Medium' | 'High'), risk_score INTEGER,
  risk_factors TEXT (comma-separated codes from 'OS_EOL', 'OS_EOL_SOON', 'COMPLIANCE', 'HIGH_INBOUND', 'IN_CYCLE',
    'LARGE_DATA', 'DATA_GAPS', 'EXTERNAL'; test one with: ',' || risk_factors || ',' LIKE '%,OS_EOL,%'),
  wave_id INTEGER (0 = first wave; NULL = excluded), group_id TEXT, pilot INTEGER (0/1), early_related INTEGER (0/1)
Table dependencies (one row per dependency, direction caller -> callee):
  src TEXT (servers.id of the caller), dst TEXT (servers.id of the callee), port TEXT, bandwidth REAL
  "Servers that depend on X" = callers: JOIN servers c ON c.id = d.src JOIN servers x ON x.id = d.dst WHERE x.hostname = 'X'
"""

_WRITE = re.compile(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|ATTACH|DETACH|PRAGMA|VACUUM|REINDEX|"
                    r"ANALYZE|BEGIN|COMMIT|ROLLBACK|SAVEPOINT|RELEASE)\b", re.IGNORECASE)
_COMMENT = re.compile(r"--[^\n]*|/\*.*?\*/", re.DOTALL)
_STRING = re.compile(r"'(?:[^']|'')*'")
_READ_OPS = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}


def check_read_only_sql(sql: str) -> tuple[bool, str]:
    if not sql or not sql.strip():
        return False, "REJECTED: empty query"
    stripped = _STRING.sub("''", _COMMENT.sub(" ", sql)).strip().rstrip(";")
    if ";" in stripped:
        return False, "REJECTED: multiple statements are not allowed"
    if not re.match(r"^\s*(SELECT|WITH)\b", stripped, re.IGNORECASE):
        return False, "REJECTED: query must start with SELECT or WITH (read-only access)"
    m = _WRITE.search(stripped)
    if m:
        return False, f"REJECTED: write or admin keyword '{m.group(0)}' is not allowed (read-only access)"
    return True, "ok"


def _authorizer(action, *_):
    return sqlite3.SQLITE_OK if action in _READ_OPS else sqlite3.SQLITE_DENY


def _num(v):
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


class SQLPlanStore:
    """Duck-types the parts of GraphStore the Q&A agent uses (`run_read`, `dialect`)."""

    dialect = "sql"

    def __init__(self, state: dict):
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._load(state)
        self.conn.execute("PRAGMA query_only = ON")
        self.conn.set_authorizer(_authorizer)

    def _load(self, state: dict) -> None:
        c = self.conn
        c.execute("""CREATE TABLE servers (id TEXT PRIMARY KEY, hostname TEXT, app TEXT, os TEXT, cpu REAL, ram REAL,
            storage REAL, transfer_gb REAL, business_tags TEXT, normalized_cpu REAL, current_monthly_cost REAL,
            early_migration_requested INTEGER, audit_flag INTEGER, inbound_degree INTEGER, outbound_degree INTEGER,
            wcc_id TEXT, scc_id TEXT, scc_size INTEGER, community_id TEXT, target_size TEXT, aws_monthly_cost REAL,
            savings_amount REAL, risk_level TEXT, risk_score INTEGER, risk_factors TEXT, wave_id INTEGER,
            group_id TEXT, pilot INTEGER, early_related INTEGER)""")
        c.execute("CREATE TABLE dependencies (src TEXT, dst TEXT, port TEXT, bandwidth REAL)")
        rows = []
        for s in state["servers"]:
            factors = s.get("Risk_Factor_Codes") or []
            wave = s.get("Wave_ID")
            rows.append((
                s["Server_ID"], s.get("Hostname"), s.get("App_Name"), s.get("OS_Version"), _num(s.get("Allocated_vCPU")),
                _num(s.get("Allocated_RAM_GB")), _num(s.get("Storage_GB")), _num(s.get("Transfer_GB")),
                s.get("Business_Tags"), _num(s.get("Normalized_CPU_Pct")), _num(s.get("Current_Monthly_Cost")),
                int(bool(s.get("Early_Migration_Requested"))), int(bool(s.get("requires_manual_audit"))),
                int(s.get("Inbound_Degree") or 0), int(s.get("Outbound_Degree") or 0), s.get("WCC_Id"), s.get("SCC_Id"),
                int(s.get("SCC_Size") or 1), s.get("Community_Id"), s.get("Target_Size"), _num(s.get("AWS_Monthly_Cost")),
                _num(s.get("Savings_Amount")), s.get("Risk_Level"), int(s.get("Risk_Score") or 0),
                ",".join(factors) if isinstance(factors, list) else str(factors).replace("|", ","),
                None if wave is None else int(wave), s.get("Group_Id"), int(bool(s.get("Pilot"))),
                int(bool(s.get("Early_Related")))))
        c.executemany(f"INSERT INTO servers VALUES ({','.join('?' * 29)})", rows)
        c.executemany("INSERT INTO dependencies VALUES (?, ?, ?, ?)",
                      [(e["src"], e["dst"], str(e.get("port", "")), _num(e.get("bandwidth"))) for e in state["edges"]])
        c.commit()

    def run_read(self, sql: str, params: dict | None = None, limit: int = 200) -> tuple[list[dict], bool]:
        ok, reason = check_read_only_sql(sql)
        if not ok:
            raise PermissionError(reason)
        cur = self.conn.execute(sql.strip().rstrip(";"), params or {})
        rows = [dict(r) for r in cur.fetchmany(limit + 1)]
        return rows[:limit], len(rows) > limit

    def close(self) -> None:
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
