"""Lightweight per-user quota interface with default and SQLite implementations.

Payment hook example (Telegram Stars `XTR` or CryptoBot webhook):
    When a user completes a top-up payment, verify the invoice payload and
    amount server-side, then credit the user idempotently using the provider's
    unique charge/invoice ID as `reference`:

        await quota_store.add_credits(
            user_id=message.from_user.id,
            amount=credits_to_grant,
            reference=f"stars:{message.successful_payment.telegram_payment_charge_id}",
        )
"""

from __future__ import annotations

import asyncio
import sqlite3
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True, slots=True)
class QuotaDecision:
    """Result returned by `QuotaStore.check_and_reserve`."""

    allowed: bool
    reason: str | None = None  # "credits" | "daily" | None
    remaining_credits: int | None = None
    remaining_daily: int | None = None


class QuotaStore(Protocol):
    """Minimal async interface for per-user credit and daily generation limits."""

    async def check_and_reserve(self, user_id: int, cost: int = 1) -> QuotaDecision:
        """Atomically verify balance/daily limit and reserve `cost` credits."""

    async def refund(self, user_id: int, cost: int = 1, *, refund_daily: bool = True) -> None:
        """Return reserved credits (and optionally the daily counter) after a failure."""

    async def add_credits(self, user_id: int, amount: int, *, reference: str = "") -> int:
        """Grant credits to `user_id` (idempotent when `reference` is non-empty)."""

    async def get_balance(self, user_id: int) -> tuple[int | None, int | None]:
        """Return `(remaining_credits, remaining_daily)` where `None` means unlimited."""

    async def close(self) -> None:
        """Release underlying storage handles."""


class UnlimitedQuotaStore:
    """Default no-op quota store for private or single-operator deployments."""

    async def check_and_reserve(self, user_id: int, cost: int = 1) -> QuotaDecision:
        del user_id, cost
        return QuotaDecision(allowed=True)

    async def refund(self, user_id: int, cost: int = 1, *, refund_daily: bool = True) -> None:
        del user_id, cost, refund_daily

    async def add_credits(self, user_id: int, amount: int, *, reference: str = "") -> int:
        del user_id, reference
        return max(0, amount)

    async def get_balance(self, user_id: int) -> tuple[int | None, int | None]:
        del user_id
        return (None, None)

    async def close(self) -> None:
        return None


def _utc_today() -> str:
    return datetime.now(UTC).date().isoformat()


class SQLiteQuotaStore:
    """Zero-dependency SQLite quota store using stdlib `sqlite3` in worker threads.

    Set `initial_credits=0` and `daily_limit=0` to disable either limit independently.
    """

    def __init__(
        self,
        db_path: str | Path = "data/quotas.sqlite3",
        *,
        initial_credits: int = 0,
        daily_limit: int = 0,
    ) -> None:
        self.db_path = str(db_path)
        self.initial_credits = max(0, initial_credits)
        self.daily_limit = max(0, daily_limit)
        self._lock = threading.Lock()

        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock, self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS user_quotas (
                    user_id INTEGER PRIMARY KEY,
                    credits INTEGER NOT NULL,
                    daily_used INTEGER NOT NULL DEFAULT 0,
                    daily_date TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS quota_ledger (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    delta INTEGER NOT NULL,
                    kind TEXT NOT NULL,
                    reference TEXT UNIQUE,
                    created_at TEXT NOT NULL
                );
                """
            )

    def _ensure_user_locked(self, user_id: int, today: str) -> sqlite3.Row:
        row = self._conn.execute(
            "SELECT user_id, credits, daily_used, daily_date FROM user_quotas WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if row is None:
            now = datetime.now(UTC).isoformat()
            self._conn.execute(
                """
                INSERT INTO user_quotas (user_id, credits, daily_used, daily_date, updated_at)
                VALUES (?, ?, 0, ?, ?)
                """,
                (user_id, self.initial_credits, today, now),
            )
            row = self._conn.execute(
                "SELECT user_id, credits, daily_used, daily_date FROM user_quotas "
                "WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        elif row["daily_date"] != today:
            now = datetime.now(UTC).isoformat()
            self._conn.execute(
                """
                UPDATE user_quotas
                SET daily_used = 0, daily_date = ?, updated_at = ?
                WHERE user_id = ?
                """,
                (today, now, user_id),
            )
            row = self._conn.execute(
                "SELECT user_id, credits, daily_used, daily_date FROM user_quotas "
                "WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        assert row is not None
        return row

    def _check_and_reserve_sync(self, user_id: int, cost: int, today: str) -> QuotaDecision:
        if cost < 0:
            raise ValueError("cost must be >= 0")
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                row = self._ensure_user_locked(user_id, today)
                credits = int(row["credits"])
                daily_used = int(row["daily_used"])

                if self.daily_limit > 0 and daily_used >= self.daily_limit:
                    self._conn.rollback()
                    return QuotaDecision(
                        allowed=False,
                        reason="daily",
                        remaining_credits=credits if self.initial_credits > 0 or credits else None,
                        remaining_daily=0,
                    )

                enforce_credits = (
                    self.initial_credits > 0
                    or credits > 0
                    or self._has_credit_ledger_locked(user_id)
                )
                if enforce_credits and credits < cost:
                    self._conn.rollback()
                    return QuotaDecision(
                        allowed=False,
                        reason="credits",
                        remaining_credits=credits,
                        remaining_daily=(
                            max(0, self.daily_limit - daily_used) if self.daily_limit > 0 else None
                        ),
                    )

                new_credits = credits - cost if enforce_credits else credits
                new_daily_used = daily_used + 1
                now = datetime.now(UTC).isoformat()
                self._conn.execute(
                    """
                    UPDATE user_quotas
                    SET credits = ?, daily_used = ?, daily_date = ?, updated_at = ?
                    WHERE user_id = ?
                    """,
                    (new_credits, new_daily_used, today, now, user_id),
                )
                if enforce_credits and cost > 0:
                    self._conn.execute(
                        """
                        INSERT INTO quota_ledger (user_id, delta, kind, reference, created_at)
                        VALUES (?, ?, 'reserve', NULL, ?)
                        """,
                        (user_id, -cost, now),
                    )
                self._conn.commit()
                return QuotaDecision(
                    allowed=True,
                    remaining_credits=new_credits if enforce_credits else None,
                    remaining_daily=(
                        max(0, self.daily_limit - new_daily_used) if self.daily_limit > 0 else None
                    ),
                )
            except Exception:
                self._conn.rollback()
                raise

    def _refund_sync(self, user_id: int, cost: int, refund_daily: bool, today: str) -> None:
        if cost < 0:
            raise ValueError("cost must be >= 0")
        with self._lock, self._conn:
            row = self._ensure_user_locked(user_id, today)
            credits = int(row["credits"])
            daily_used = int(row["daily_used"])
            use_credits = (
                self.initial_credits > 0
                or credits > 0
                or self._has_credit_ledger_locked(user_id)
            )
            new_credits = credits + cost if use_credits else credits
            new_daily_used = max(0, daily_used - 1) if refund_daily else daily_used
            now = datetime.now(UTC).isoformat()
            self._conn.execute(
                """
                UPDATE user_quotas
                SET credits = ?, daily_used = ?, updated_at = ?
                WHERE user_id = ?
                """,
                (new_credits, new_daily_used, now, user_id),
            )
            if new_credits > credits:
                self._conn.execute(
                    """
                    INSERT INTO quota_ledger (user_id, delta, kind, reference, created_at)
                    VALUES (?, ?, 'refund', NULL, ?)
                    """,
                    (user_id, new_credits - credits, now),
                )

    def _has_credit_ledger_locked(self, user_id: int) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM quota_ledger WHERE user_id = ? LIMIT 1",
            (user_id,),
        ).fetchone()
        return row is not None

    def _add_credits_sync(self, user_id: int, amount: int, reference: str, today: str) -> int:
        if amount <= 0:
            raise ValueError("amount must be > 0")
        ref_value = reference.strip() or None
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                row = self._ensure_user_locked(user_id, today)
                if ref_value is not None:
                    existing = self._conn.execute(
                        "SELECT 1 FROM quota_ledger WHERE reference = ?",
                        (ref_value,),
                    ).fetchone()
                    if existing is not None:
                        self._conn.commit()
                        return int(row["credits"])

                new_credits = int(row["credits"]) + amount
                now = datetime.now(UTC).isoformat()
                self._conn.execute(
                    "UPDATE user_quotas SET credits = ?, updated_at = ? WHERE user_id = ?",
                    (new_credits, now, user_id),
                )
                self._conn.execute(
                    """
                    INSERT INTO quota_ledger (user_id, delta, kind, reference, created_at)
                    VALUES (?, ?, 'topup', ?, ?)
                    """,
                    (user_id, amount, ref_value, now),
                )
                self._conn.commit()
                return new_credits
            except Exception:
                self._conn.rollback()
                raise

    def _get_balance_sync(self, user_id: int, today: str) -> tuple[int | None, int | None]:
        with self._lock, self._conn:
            row = self._ensure_user_locked(user_id, today)
            credits = int(row["credits"])
            daily_used = int(row["daily_used"])
            has_credit_mode = self.initial_credits > 0 or credits > 0 or (
                self._has_credit_ledger_locked(user_id)
            )
            remaining_credits = credits if has_credit_mode else None
            remaining_daily = (
                max(0, self.daily_limit - daily_used) if self.daily_limit > 0 else None
            )
            return (remaining_credits, remaining_daily)

    async def check_and_reserve(self, user_id: int, cost: int = 1) -> QuotaDecision:
        return await asyncio.to_thread(self._check_and_reserve_sync, user_id, cost, _utc_today())

    async def refund(self, user_id: int, cost: int = 1, *, refund_daily: bool = True) -> None:
        await asyncio.to_thread(self._refund_sync, user_id, cost, refund_daily, _utc_today())

    async def add_credits(self, user_id: int, amount: int, *, reference: str = "") -> int:
        return await asyncio.to_thread(
            self._add_credits_sync, user_id, amount, reference, _utc_today()
        )

    async def get_balance(self, user_id: int) -> tuple[int | None, int | None]:
        return await asyncio.to_thread(self._get_balance_sync, user_id, _utc_today())

    async def close(self) -> None:
        with self._lock:
            self._conn.close()
