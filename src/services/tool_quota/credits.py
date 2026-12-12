"""Points for AI replies, the Easter egg and voucher codes."""

import uuid

from src.services.tool_quota.tiers import AI_RESERVATION_SECONDS
from src.services.tool_quota.tiers import valid_id
from src.utils.i18n import text as tx


class Credits:
    """AI points, the Easter egg and vouchers."""

    def ai_reserve(self, user_id, cost):
        """Hold ``cost`` points for one AI request; ``None`` when the allowance is short.

        AI requests share the file tools' weekly and three-hour allowance. Unlike a
        file job they may run alongside other work, so no single-job rule applies.
        """
        if type(cost) is not int or cost <= 0:
            raise ValueError("invalid AI cost")
        job_id = "ai-" + uuid.uuid4().hex
        with self.connection(locked=True) as db:
            user = self._user(db, user_id)
            data = self._snapshot(db, user)
            if any(
                data[period]["used"] + data["reserved"] + cost > data[period]["limit"]
                for period in ("weekly", "rolling")
            ):
                return None
            db.execute(
                "INSERT INTO tool_jobs(job_id,user_id,epoch,created_at,expires_at,state,reserved,input_bytes) VALUES (?,?,?,?,?,'pending',?,0)",
                (
                    job_id,
                    user[0],
                    user[2],
                    self.clock(),
                    self.clock() + AI_RESERVATION_SECONDS,
                    cost,
                ),
            )
        return job_id

    def ai_settle(self, user_id, job_id, charge):
        """Charge ``charge`` points (at most what was held; 0 frees it)."""
        with self.connection(locked=True) as db:
            user = self._user(db, user_id)
            row = db.execute(
                "SELECT state,reserved FROM tool_jobs WHERE job_id=? AND user_id=?",
                (job_id, user[0]),
            ).fetchone()
            if row is None or row[0] != "pending" or not str(job_id).startswith("ai-"):
                return 0
            charge = max(0, min(row[1], int(charge)))
            db.execute(
                "UPDATE tool_jobs SET state=?,charged=?,seconds=0,finished_at=?,epoch=? WHERE job_id=?",
                ("done" if charge else "failed", charge, self.clock(), user[2], job_id),
            )
            return charge

    def easter_egg(self, user_id):
        """One reset voucher per account for finding the website's terminal easter egg.

        The voucher id is fixed per account, so asking again (or twice at once)
        can never issue a second one.
        """
        uid = valid_id(user_id)
        coupon_id = f"egg-rm-rf-{uid}"
        ignore = "INSERT IGNORE" if self.mysql else "INSERT OR IGNORE"
        with self.connection(locked=True) as db:
            self._user(db, uid)
            # The insert itself decides: only the request that adds the row says "issued".
            added = db.execute(
                f"{ignore} INTO tool_coupons(coupon_id,user_id,issued_at) VALUES (?,?,?)",
                (coupon_id, uid, self.clock()),
            ).rowcount
        return {"issued": added == 1, "couponId": coupon_id}

    def redeem(self, user_id, coupon_id):
        with self.connection(locked=True) as db:
            user = self._user(db, user_id)
            coupon = db.execute(
                "SELECT used_at FROM tool_coupons WHERE coupon_id=? AND user_id=?",
                (coupon_id, user[0]),
            ).fetchone()
            if coupon is None or coupon[0] is not None:
                raise ValueError(tx("tool_quota.the_reset_voucher_does_not_exist"))
            state = self._snapshot(db, user)
            if state["weekly"]["used"] == 0 and state["rolling"]["used"] == 0:
                raise ValueError(tx("tool_quota.there_is_no_recorded_usage_to"))
            db.execute(
                "UPDATE tool_coupons SET used_at=? WHERE coupon_id=?",
                (self.clock(), coupon_id),
            )
            db.execute(
                "UPDATE tool_users SET epoch=epoch+1 WHERE user_id=?", (user[0],)
            )
        return self.snapshot(user_id)
