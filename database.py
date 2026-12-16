import os
from datetime import datetime, timedelta, timezone
import aiosqlite
from config import DB_PATH


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


async def init_db() -> None:
    db_dir = os.path.dirname(DB_PATH)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS subscriptions (
                user_id INTEGER PRIMARY KEY,
                plan TEXT NOT NULL,
                price REAL NOT NULL DEFAULT 0,
                started_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                reminded_3d INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                plan TEXT NOT NULL,
                amount REAL NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS stories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                channel_msg_id INTEGER,
                created_at TEXT NOT NULL
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS pending_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                plan TEXT NOT NULL,
                photo_file_id TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS invite_links (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                invite_link TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        await db.commit()


async def upsert_user(user_id: int, username: str | None, full_name: str) -> None:
    now_iso = utc_now().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO users (user_id, username, full_name, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                full_name = excluded.full_name
            """,
            (user_id, username, full_name, now_iso),
        )
        await db.commit()


async def get_user(user_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def grant_subscription(user_id: int, plan: str, days: int, price: float) -> datetime:
    now = utc_now()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT expires_at, is_active FROM subscriptions WHERE user_id = ?",
            (user_id,),
        ) as cursor:
            row = await cursor.fetchone()

        if row and row[1] == 1:
            current_exp = datetime.fromisoformat(row[0])
            base_time = current_exp if current_exp > now else now
        else:
            base_time = now

        new_expires = base_time + timedelta(days=days)
        await db.execute(
            """
            INSERT INTO subscriptions (user_id, plan, price, started_at, expires_at, is_active, reminded_3d)
            VALUES (?, ?, ?, ?, ?, 1, 0)
            ON CONFLICT(user_id) DO UPDATE SET
                plan = excluded.plan,
                price = excluded.price,
                started_at = excluded.started_at,
                expires_at = excluded.expires_at,
                is_active = 1,
                reminded_3d = 0
            """,
            (user_id, plan, price, now.isoformat(), new_expires.isoformat()),
        )
        await db.execute(
            "INSERT INTO payments (user_id, plan, amount, created_at) VALUES (?, ?, ?, ?)",
            (user_id, plan, price, now.isoformat()),
        )
        await db.commit()
    return new_expires


async def revoke_subscription(user_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE subscriptions SET is_active = 0 WHERE user_id = ?",
            (user_id,),
        )
        await db.commit()


async def get_subscription(user_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM subscriptions WHERE user_id = ?",
            (user_id,),
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def get_all_user_ids() -> list[int]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id FROM users") as cursor:
            rows = await cursor.fetchall()
            return [r[0] for r in rows]


async def get_stats() -> dict[str, float | int]:
    now = utc_now()
    now_iso = now.isoformat()
    three_days_iso = (now + timedelta(days=3)).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as c1:
            total_users = (await c1.fetchone())[0]
        async with db.execute(
            "SELECT COUNT(*) FROM subscriptions WHERE is_active = 1 AND expires_at > ?",
            (now_iso,),
        ) as c2:
            active_subs = (await c2.fetchone())[0]
        async with db.execute("SELECT COALESCE(SUM(amount), 0) FROM payments") as c3:
            revenue = (await c3.fetchone())[0]
        async with db.execute(
            """
            SELECT COUNT(*) FROM subscriptions
            WHERE is_active = 1 AND expires_at > ? AND expires_at <= ?
            """,
            (now_iso, three_days_iso),
        ) as c4:
            expiring_soon = (await c4.fetchone())[0]
        async with db.execute(
            "SELECT COUNT(*) FROM pending_payments WHERE status = 'pending'"
        ) as c5:
            pending_count = (await c5.fetchone())[0]
    return {
        "total_users": total_users,
        "active_subs": active_subs,
        "revenue": revenue,
        "expiring_soon": expiring_soon,
        "pending_count": pending_count,
    }


async def get_expired_subscriptions() -> list[int]:
    now_iso = utc_now().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT user_id FROM subscriptions WHERE is_active = 1 AND expires_at <= ?",
            (now_iso,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [r[0] for r in rows]


async def get_due_reminders() -> list[tuple[int, str]]:
    now = utc_now()
    three_days = now + timedelta(days=3)
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            """
            SELECT user_id, expires_at FROM subscriptions
            WHERE is_active = 1 AND reminded_3d = 0
              AND expires_at > ? AND expires_at <= ?
            """,
            (now.isoformat(), three_days.isoformat()),
        ) as cursor:
            return await cursor.fetchall()


async def mark_reminded(user_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE subscriptions SET reminded_3d = 1 WHERE user_id = ?",
            (user_id,),
        )
        await db.commit()


async def create_pending_payment(user_id: int, plan: str, photo_file_id: str) -> int:
    now_iso = utc_now().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            """
            INSERT INTO pending_payments (user_id, plan, photo_file_id, status, created_at)
            VALUES (?, ?, ?, 'pending', ?)
            """,
            (user_id, plan, photo_file_id, now_iso),
        )
        await db.commit()
        return cursor.lastrowid


async def get_pending_payment(payment_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM pending_payments WHERE id = ?",
            (payment_id,),
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def list_pending_payments() -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM pending_payments WHERE status = 'pending' ORDER BY id ASC"
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def update_pending_payment_status(payment_id: int, status: str) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            """
            UPDATE pending_payments
            SET status = ?
            WHERE id = ? AND status = 'pending'
            """,
            (status, payment_id),
        )
        await db.commit()
        return cursor.rowcount > 0


async def save_invite_link(user_id: int, invite_link: str, expires_at: datetime) -> None:
    now_iso = utc_now().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO invite_links (user_id, invite_link, expires_at, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (user_id, invite_link, expires_at.isoformat(), now_iso),
        )
        await db.commit()


async def add_story(title: str, description: str = "", channel_msg_id: int | None = None) -> int:
    now_iso = utc_now().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            """
            INSERT INTO stories (title, description, channel_msg_id, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (title, description, channel_msg_id, now_iso),
        )
        await db.commit()
        return cursor.lastrowid


async def get_all_stories() -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM stories ORDER BY id DESC") as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]
