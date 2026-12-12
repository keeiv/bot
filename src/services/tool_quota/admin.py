"""What developers see and change: tiers, registered members and jobs."""

import uuid

from src.services.tool_quota.tiers import TIERS
from src.services.tool_quota.tiers import valid_id
from src.utils.i18n import text as tx


class Admin:
    """The developers' view and switches."""

    def admin(self, actor_id, action, event_id, user_ids=None, target="all"):
        """Authorization is checked here as well as at the Discord boundary."""
        from src.config.constants import DEVELOPER_IDS

        if int(valid_id(actor_id)) not in DEVELOPER_IDS:
            raise PermissionError(tx("file_tools.developers_only"))
        if action not in ("reset", "issue"):
            raise ValueError(tx("tool_quota.unknown_administration_operation"))
        with self.connection(locked=True) as db:
            prior = db.execute(
                "SELECT affected FROM tool_actions WHERE action_id=?", (str(event_id),)
            ).fetchone()
            if prior:
                return prior[0]
            if user_ids is None:
                ids = [
                    r[0]
                    for r in db.execute("SELECT user_id FROM tool_users").fetchall()
                ]
            else:
                ids = sorted({valid_id(uid) for uid in user_ids})
            for uid in ids:
                self._user(db, uid)
                if action == "reset":
                    db.execute(
                        "UPDATE tool_users SET epoch=epoch+1 WHERE user_id=?", (uid,)
                    )
                else:
                    db.execute(
                        "INSERT INTO tool_coupons(coupon_id,user_id,issued_at) VALUES (?,?,?)",
                        (f"{event_id}-{uid}", uid, self.clock()),
                    )
            db.execute(
                "INSERT INTO tool_actions(action_id,actor_id,action,target,created_at,affected) VALUES (?,?,?,?,?,?)",
                (
                    str(event_id),
                    str(actor_id),
                    action,
                    str(target),
                    self.clock(),
                    len(ids),
                ),
            )
            return len(ids)

    def registered_ids(self):
        with self.connection() as db:
            return [
                r[0] for r in db.execute("SELECT user_id FROM tool_users").fetchall()
            ]

    def set_nova(self, actor_id, user_id, enabled=True, event_id=None):
        """Grant one private tier, without granting any developer permissions."""
        from src.config.constants import DEVELOPER_IDS

        actor, uid = valid_id(actor_id), valid_id(user_id)
        if int(actor) not in DEVELOPER_IDS:
            raise PermissionError(tx("tool_quota.only_developers_can_grant_or_revoke"))
        if not isinstance(enabled, bool):
            raise ValueError(tx("tool_quota.invalid_authorization_operation"))
        if int(uid) in DEVELOPER_IDS:
            raise ValueError(tx("tool_quota.developers_receive_nova_20x_by_default"))
        event = str(event_id) if event_id is not None else uuid.uuid4().hex
        if not 1 <= len(event) <= 64:
            raise ValueError(tx("tool_quota.invalid_operation_id"))
        action = "nova_grant" if enabled else "nova_revoke"
        with self.connection(locked=True) as db:
            prior = db.execute(
                "SELECT actor_id,action,target FROM tool_actions WHERE action_id=?",
                (event,),
            ).fetchone()
            if prior and tuple(prior) != (actor, action, uid):
                raise ValueError(tx("tool_quota.this_operation_id_was_used_for"))
            if not prior:
                self._user(db, uid)
                db.execute("DELETE FROM tool_tier_grants WHERE user_id=?", (uid,))
                if enabled:
                    db.execute(
                        "INSERT INTO tool_tier_grants(user_id,granted_by,granted_at) VALUES (?,?,?)",
                        (uid, actor, self.clock()),
                    )
                db.execute(
                    "INSERT INTO tool_actions(action_id,actor_id,action,target,created_at,affected) VALUES (?,?,?,?,?,?)",
                    (event, actor, action, uid, self.clock(), 1),
                )
        return self.snapshot(uid)

    def set_test_tier(self, actor_id, tier_name):
        """Local developer console only; overrides never alter tenure or usage."""
        from src.config.constants import DEVELOPER_IDS

        uid = valid_id(actor_id)
        if int(uid) not in DEVELOPER_IDS:
            raise PermissionError(tx("tool_quota.only_developer_accounts_can_use_test"))
        normalized = str(tier_name).lower().rstrip(".")
        tier = next(
            (t for t in TIERS if t["name"].lower().rstrip(".") == normalized), None
        )
        restore = normalized in {"auto", "nova", "nova 20x"}
        if tier is None and not restore:
            raise ValueError(tx("tool_quota.tier_free_run_dash_grow_ultra"))
        with self.connection(locked=True) as db:
            self._user(db, uid)
            db.execute("DELETE FROM tool_tier_overrides WHERE user_id=?", (uid,))
            if tier:
                db.execute(
                    "INSERT INTO tool_tier_overrides(user_id,tier,expires_at) VALUES (?,?,?)",
                    (uid, tier["name"], self.clock() + 86400),
                )
            db.execute(
                "INSERT INTO tool_actions(action_id,actor_id,action,target,created_at,affected) VALUES (?,?,?,?,?,?)",
                (
                    uuid.uuid4().hex,
                    uid,
                    "test_tier",
                    tier["name"] if tier else "auto",
                    self.clock(),
                    1,
                ),
            )
        return self.snapshot(uid)

    def jobs(self, user_id):
        with self.connection() as db:
            rows = db.execute(
                "SELECT job_id,state,created_at,finished_at,charged,input_bytes,seconds,expires_at FROM tool_jobs WHERE user_id=? AND job_id NOT LIKE ? ORDER BY created_at DESC LIMIT 20",
                # a parameter, not a literal: MySQL's driver would read "%" as a placeholder
                (valid_id(user_id), "ai-%"),
            ).fetchall()
        return [
            {
                "id": r[0],
                "state": (
                    "failed" if r[1] == "pending" and r[7] <= self.clock() else r[1]
                ),
                "createdAt": r[2],
                "finishedAt": r[3],
                "points": r[4],
                "inputBytes": r[5],
                "seconds": r[6],
            }
            for r in rows
        ]
