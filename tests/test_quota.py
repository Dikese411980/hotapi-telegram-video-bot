"""Unit tests for UnlimitedQuotaStore and SQLiteQuotaStore."""

from __future__ import annotations

from pathlib import Path

from bot.quota import SQLiteQuotaStore, UnlimitedQuotaStore


async def test_unlimited_quota_store_allows_all() -> None:
    store = UnlimitedQuotaStore()
    decision = await store.check_and_reserve(123, cost=5)
    assert decision.allowed is True
    assert await store.get_balance(123) == (None, None)
    await store.refund(123, cost=5)
    await store.close()


async def test_sqlite_quota_store_credits_refund_and_idempotency(tmp_path: Path) -> None:
    db_file = tmp_path / "quota.sqlite3"
    store = SQLiteQuotaStore(db_file, initial_credits=2, daily_limit=3)

    d1 = await store.check_and_reserve(42, cost=1)
    assert d1.allowed is True
    assert d1.remaining_credits == 1
    assert d1.remaining_daily == 2

    d2 = await store.check_and_reserve(42, cost=1)
    assert d2.allowed is True
    assert d2.remaining_credits == 0

    d3 = await store.check_and_reserve(42, cost=1)
    assert d3.allowed is False
    assert d3.reason == "credits"

    await store.refund(42, cost=1)
    assert await store.get_balance(42) == (1, 2)

    # Idempotent payment top-up hook (e.g. Telegram Stars XTR charge ID).
    bal_first = await store.add_credits(42, 5, reference="stars:chg_001")
    bal_dup = await store.add_credits(42, 5, reference="stars:chg_001")
    assert bal_first == 6
    assert bal_dup == 6

    await store.close()

    # Persistence check across reopen.
    reopened = SQLiteQuotaStore(db_file, initial_credits=2, daily_limit=3)
    assert await reopened.get_balance(42) == (6, 2)
    await reopened.close()


async def test_sqlite_quota_store_daily_limit_without_credits(tmp_path: Path) -> None:
    store = SQLiteQuotaStore(tmp_path / "daily.sqlite3", initial_credits=0, daily_limit=1)

    d1 = await store.check_and_reserve(7, cost=1)
    assert d1.allowed is True
    assert d1.remaining_credits is None
    assert d1.remaining_daily == 0

    d2 = await store.check_and_reserve(7, cost=1)
    assert d2.allowed is False
    assert d2.reason == "daily"

    await store.refund(7, cost=1)
    assert await store.get_balance(7) == (None, 1)

    # After topping up a user who started with initial_credits=0, credit mode stays enforced.
    await store.add_credits(7, 1, reference="cb:inv_1")
    d3 = await store.check_and_reserve(7, cost=1)
    assert d3.allowed is True
    assert d3.remaining_credits == 0
    await store.refund(7, cost=0, refund_daily=True)  # free daily slot, keep credits=0
    d4 = await store.check_and_reserve(7, cost=1)
    assert d4.allowed is False
    assert d4.reason == "credits"
    await store.close()
