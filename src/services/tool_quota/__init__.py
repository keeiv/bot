"""Transactional quotas shared by Discord and the web file tools."""

from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
import sqlite3
import time
import uuid

from src.services.tool_protocol import FORMATS
from src.services.tool_protocol import MAX_TOTAL_BYTES
from src.services.tool_quota.admin import Admin
from src.services.tool_quota.credits import Credits
from src.services.tool_quota.schema import TOOL_COLUMNS
from src.services.tool_quota.schema import TOOL_SCHEMA
from src.services.tool_quota.tiers import AI_RESERVATION_SECONDS
from src.services.tool_quota.tiers import job_seconds
from src.services.tool_quota.tiers import MIB
from src.services.tool_quota.tiers import NOVA_TIER
from src.services.tool_quota.tiers import points
from src.services.tool_quota.tiers import RESERVATION_SECONDS
from src.services.tool_quota.tiers import TAIPEI
from src.services.tool_quota.tiers import TIERS
from src.services.tool_quota.tiers import valid_id
from src.services.tool_quota.tiers import week_start
from src.utils.document_store import read_document
from src.utils.document_store import using_mysql
from src.utils.i18n import text as tx
from src.utils.mysql_compat import MySQLConnection


class ToolQuota(
    Credits,
    Admin,
):
    def __init__(self, path="data/storage/tool_quota.sqlite3", clock=time.time):
        self.path = Path(path)
        self.clock = clock
        self.mysql = using_mysql()
        with self.connection() as db:
            for sql in TOOL_SCHEMA:
                db.execute(sql + (" ENGINE=InnoDB" if self.mysql else ""))
            ignore = "INSERT IGNORE" if self.mysql else "INSERT OR IGNORE"
            db.execute(f"{ignore} INTO tool_guard(id) VALUES (1)")
            # Index definitions are portable and checked before creation.
            for table, name, columns in (
                ("tool_jobs", "tool_jobs_user_time", "user_id, finished_at"),
                ("tool_coupons", "tool_coupons_owner", "user_id, issued_at"),
            ):
                if self.mysql:
                    present = db.execute(
                        "SELECT 1 FROM information_schema.statistics WHERE table_schema=DATABASE() AND table_name=? AND index_name=?",
                        (table, name),
                    ).fetchone()
                else:
                    present = db.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='index' AND name=?",
                        (name,),
                    ).fetchone()
                if not present:
                    db.execute(f"CREATE INDEX {name} ON {table} ({columns})")

    @contextmanager
    def connection(self, locked=False):
        if self.mysql:
            db = MySQLConnection()
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            db = sqlite3.connect(self.path, timeout=10)
        try:
            if locked:
                if self.mysql:
                    db.execute(
                        "SELECT id FROM tool_guard WHERE id=1 FOR UPDATE"
                    ).fetchone()
                else:
                    db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def _user(self, db, user_id, first_seen=None):
        uid = valid_id(user_id)
        now = self.clock()
        ignore = "INSERT IGNORE" if self.mysql else "INSERT OR IGNORE"
        db.execute(
            f"{ignore} INTO tool_users(user_id,first_seen,epoch) VALUES (?,?,0)",
            (uid, min(now, first_seen) if first_seen is not None else now),
        )
        if first_seen is not None:
            db.execute(
                "UPDATE tool_users SET first_seen=? WHERE user_id=? AND first_seen>?",
                (min(now, first_seen), uid, min(now, first_seen)),
            )
        return db.execute(
            "SELECT user_id,first_seen,epoch FROM tool_users WHERE user_id=?", (uid,)
        ).fetchone()

    def register(self, user_id):
        with self.connection(locked=True) as db:
            self._user(db, user_id)

    def import_history(self):
        """Seed age from existing achievement timestamps, never account creation age."""
        try:
            history = read_document("data/storage/achievements.json")
        except FileNotFoundError:
            return
        if not isinstance(history, dict):
            return
        with self.connection(locked=True) as db:
            for uid, guilds in history.items():
                if not str(uid).isdecimal() or not isinstance(guilds, dict):
                    continue
                dates = []
                for record in guilds.values():
                    if not isinstance(record, dict):
                        continue
                    for key, value in record.items():
                        if str(key).startswith("unlocked_at_") and isinstance(
                            value, str
                        ):
                            try:
                                parsed = datetime.fromisoformat(value)
                                if parsed.tzinfo is not None:
                                    dates.append(parsed.timestamp())
                            except ValueError:
                                continue
                if dates:
                    self._user(db, uid, min(dates))

    def _snapshot(self, db, user):
        uid, first_seen, epoch = user
        now = self.clock()
        days = max(0, int((now - first_seen) // 86400))
        tier = next((dict(t) for t in reversed(TIERS) if days >= t["days"]), None)
        from src.config.constants import DEVELOPER_IDS

        private_tier = (
            int(uid) in DEVELOPER_IDS
            or db.execute(
                "SELECT 1 FROM tool_tier_grants WHERE user_id=?", (uid,)
            ).fetchone()
        )
        if private_tier:
            tier = dict(NOVA_TIER)
        natural_tier = dict(tier)
        override = None
        if int(uid) in DEVELOPER_IDS:
            override = db.execute(
                "SELECT tier,expires_at FROM tool_tier_overrides WHERE user_id=? AND expires_at>?",
                (uid, now),
            ).fetchone()
            if override:
                tier = next((dict(t) for t in TIERS if t["name"] == override[0]), tier)
        next_tier = (
            None if private_tier else next((t for t in TIERS if days < t["days"]), None)
        )
        start = week_start(now)
        rows = db.execute(
            "SELECT finished_at,charged FROM tool_jobs WHERE user_id=? AND epoch=? AND state='done' AND finished_at>=? ORDER BY finished_at",
            (uid, epoch, min(start, now - 10800)),
        ).fetchall()
        weekly = sum(cost for at, cost in rows if at >= start)
        rolling = sum(cost for at, cost in rows if at > now - 10800)
        pending = db.execute(
            "SELECT COALESCE(SUM(reserved),0) FROM tool_jobs WHERE user_id=? AND state='pending' AND expires_at>?",
            (uid, now),
        ).fetchone()[0]
        coupons = db.execute(
            "SELECT COUNT(*) FROM tool_coupons WHERE user_id=? AND used_at IS NULL",
            (uid,),
        ).fetchone()[0]
        return {
            "userId": uid,
            "days": days,
            "firstSeen": first_seen,
            "tier": tier,
            "naturalTier": natural_tier,
            "testTierExpiresAt": override[1] if override else None,
            "nextTier": dict(next_tier) if next_tier else None,
            "nextUnlockAt": (
                first_seen + next_tier["days"] * 86400 if next_tier else None
            ),
            "weekly": {
                "used": weekly,
                "limit": tier["weekly"] if tier else 0,
                "resetAt": start + 604800,
            },
            "rolling": {
                "used": rolling,
                "limit": tier["rolling"] if tier else 0,
                "nextRestoreAt": next(
                    (at + 10800 for at, cost in rows if cost and at > now - 10800), None
                ),
            },
            "reserved": int(pending),
            "coupons": coupons,
            "tiers": [dict(t) for t in TIERS],
            "formats": list(FORMATS),
            "pricing": tx("tool_quota.points_ceil_input_mib_processing_seconds"),
        }

    def snapshot(self, user_id):
        with self.connection(locked=True) as db:
            return self._snapshot(db, self._user(db, user_id))

    def quote(self, user_id, sizes, operation):
        if (
            operation not in FORMATS
            or not sizes
            or any(type(s) is not int or s <= 0 for s in sizes)
        ):
            raise ValueError(tx("tool_quota.invalid_files_or_output_format"))
        with self.connection(locked=True) as db:
            data = self._snapshot(db, self._user(db, user_id))
            tier = data["tier"]
            if len(sizes) > tier["batch"]:
                raise ValueError(tx("tool_quota.the_batch_exceeds_this_tier_s"))
            if max(sizes) > tier["max_mb"] * MIB or sum(sizes) > MAX_TOTAL_BYTES:
                raise ValueError(tx("tool_quota.the_file_exceeds_the_current_size"))
            timeout = min(tier["seconds"], job_seconds(len(sizes)))
            ceiling = points(sum(sizes), timeout)
            if any(
                data[period]["used"] + data["reserved"] + ceiling
                > data[period]["limit"]
                for period in ("weekly", "rolling")
            ):
                raise ValueError(
                    tx("tool_quota.insufficient_allowance_to_reserve_the_maximum")
                )
            return {
                "maximumPoints": ceiling,
                "inputBytes": sum(sizes),
                "timeout": timeout,
                "count": len(sizes),
                "operation": operation,
                "tierName": tier["name"],
            }

    def reserve(self, user_id, quote, job_id=None):
        job_id = job_id or uuid.uuid4().hex
        with self.connection(locked=True) as db:
            user = self._user(db, user_id)
            data = self._snapshot(db, user)
            if data["tier"]["name"] != quote["tierName"]:
                raise ValueError(tx("tool_quota.the_tier_has_changed_request_a"))
            if db.execute(
                "SELECT 1 FROM tool_jobs WHERE job_id=?", (job_id,)
            ).fetchone():
                raise ValueError(
                    tx("tool_quota.this_processing_request_has_already_been")
                )
            if db.execute(
                # AI requests hold points too, but they are not file jobs.
                "SELECT 1 FROM tool_jobs WHERE user_id=? AND state='pending' AND expires_at>? AND job_id NOT LIKE ?",
                (user[0], self.clock(), "ai-%"),
            ).fetchone():
                raise ValueError(tx("tool_quota.a_file_job_is_already_in"))
            cost = quote["maximumPoints"]
            if any(
                data[period]["used"] + data["reserved"] + cost > data[period]["limit"]
                for period in ("weekly", "rolling")
            ):
                raise ValueError(
                    tx("tool_quota.insufficient_allowance_to_reserve_the_maximum")
                )
            db.execute(
                "INSERT INTO tool_jobs(job_id,user_id,epoch,created_at,expires_at,state,reserved,input_bytes) VALUES (?,?,?,?,?,'pending',?,?)",
                (
                    job_id,
                    user[0],
                    user[2],
                    self.clock(),
                    self.clock() + RESERVATION_SECONDS,
                    cost,
                    quote["inputBytes"],
                ),
            )
        return job_id

    def finish(self, user_id, job_id, seconds=0, success=False, changed=True):
        with self.connection(locked=True) as db:
            user = self._user(db, user_id)
            row = db.execute(
                "SELECT state,reserved,input_bytes,charged,expires_at FROM tool_jobs WHERE job_id=? AND user_id=?",
                (job_id, user[0]),
            ).fetchone()
            if row is None:
                raise ValueError(tx("tool_quota.processing_record_not_found"))
            if row[0] != "pending":
                return row[3]
            success = success and row[4] > self.clock()
            charge = min(row[1], points(row[2], seconds)) if success and changed else 0
            db.execute(
                "UPDATE tool_jobs SET state=?,charged=?,seconds=?,finished_at=?,epoch=? WHERE job_id=?",
                (
                    "done" if success else "failed",
                    charge,
                    max(0, seconds),
                    self.clock(),
                    user[2],
                    job_id,
                ),
            )
            return charge

    def inventory(self, user_id, used=False, page=0):
        uid = valid_id(user_id)
        page = max(0, min(100000, int(page)))
        with self.connection(locked=True) as db:
            self._user(db, uid)
            count = db.execute(
                "SELECT COUNT(*) FROM tool_coupons WHERE user_id=? AND (used_at IS NOT NULL)=?",
                (uid, int(used)),
            ).fetchone()[0]
            rows = db.execute(
                "SELECT coupon_id,issued_at,used_at FROM tool_coupons WHERE user_id=? AND (used_at IS NOT NULL)=? ORDER BY issued_at DESC,coupon_id LIMIT 10 OFFSET ?",
                (uid, int(used), page * 10),
            ).fetchall()
            return {
                "total": count,
                "page": page,
                "items": [{"id": r[0], "issuedAt": r[1], "usedAt": r[2]} for r in rows],
            }


__all__ = [
    "AI_RESERVATION_SECONDS",
    "MIB",
    "NOVA_TIER",
    "RESERVATION_SECONDS",
    "TAIPEI",
    "TIERS",
    "TOOL_COLUMNS",
    "TOOL_SCHEMA",
    "ToolQuota",
    "job_seconds",
    "points",
    "valid_id",
    "week_start",
]
