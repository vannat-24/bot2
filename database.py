import json
import os
from datetime import datetime, timedelta, timezone
import aiosqlite
import asyncpg

from config import ADMIN_IDS, DATABASE_URL, DB_PATH, SUPER_ADMIN_IDS

USE_POSTGRES = bool(DATABASE_URL)
_pg_pool: asyncpg.Pool | None = None


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_pg_dsn(raw_dsn: str) -> str:
    """Clean common copy-paste prefixes or quotes from a Postgres DSN."""
    dsn = raw_dsn.strip()
    if dsn.startswith("DATABASE_URL="):
        dsn = dsn[len("DATABASE_URL=") :].strip()
    if dsn.startswith("psql "):
        dsn = dsn[len("psql ") :].strip()
    if len(dsn) >= 2 and dsn[0] == dsn[-1] and dsn[0] in ("'", '"'):
        dsn = dsn[1:-1].strip()
    if dsn.startswith("postgres://"):
        dsn = "postgresql://" + dsn[len("postgres://") :]
    return dsn


async def _get_pg_pool() -> asyncpg.Pool:
    global _pg_pool
    if _pg_pool is None:
        dsn = _normalize_pg_dsn(DATABASE_URL)
        _pg_pool = await asyncpg.create_pool(dsn=dsn, min_size=1, max_size=5)
    return _pg_pool


async def init_db() -> None:
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id BIGINT PRIMARY KEY,
                    username TEXT,
                    full_name TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS subscriptions (
                    user_id BIGINT PRIMARY KEY,
                    plan TEXT NOT NULL,
                    price DOUBLE PRECISION NOT NULL DEFAULT 0,
                    started_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    reminded_3d INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS payments (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT NOT NULL,
                    plan TEXT NOT NULL,
                    amount DOUBLE PRECISION NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS stories (
                    id SERIAL PRIMARY KEY,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    channel_msg_id BIGINT,
                    created_at TEXT NOT NULL
                )
                """
            )
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS pending_payments (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT NOT NULL,
                    plan TEXT NOT NULL,
                    photo_file_id TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL
                )
                """
            )
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS invite_links (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT NOT NULL,
                    invite_link TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS fsm_states (
                    key TEXT PRIMARY KEY,
                    state TEXT,
                    data TEXT NOT NULL DEFAULT '{}'
                )
                """
            )
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS auto_replies (
                    id SERIAL PRIMARY KEY,
                    keyword TEXT NOT NULL,
                    reply_text TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS user_messages (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT NOT NULL,
                    username TEXT,
                    full_name TEXT,
                    message_text TEXT NOT NULL,
                    reply_text TEXT,
                    status TEXT NOT NULL DEFAULT 'open',
                    created_at TEXT NOT NULL
                )
                """
            )
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS bot_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS bot_admins (
                    user_id BIGINT PRIMARY KEY,
                    created_at TEXT NOT NULL
                )
                """
            )
        return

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
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS fsm_states (
                key TEXT PRIMARY KEY,
                state TEXT,
                data TEXT NOT NULL DEFAULT '{}'
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS auto_replies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                keyword TEXT NOT NULL,
                reply_text TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS user_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                username TEXT,
                full_name TEXT,
                message_text TEXT NOT NULL,
                reply_text TEXT,
                status TEXT NOT NULL DEFAULT 'open',
                created_at TEXT NOT NULL
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS bot_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS bot_admins (
                user_id INTEGER PRIMARY KEY,
                created_at TEXT NOT NULL
            )
            """
        )
        await db.commit()


async def upsert_user(user_id: int, username: str | None, full_name: str) -> None:
    now_iso = utc_now().isoformat()
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO users (user_id, username, full_name, created_at)
                VALUES ($1, $2, $3, $4)
                ON CONFLICT(user_id) DO UPDATE SET
                    username = EXCLUDED.username,
                    full_name = EXCLUDED.full_name
                """,
                user_id, username, full_name, now_iso,
            )
        return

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
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1", user_id)
            return dict(row) if row else None

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def grant_subscription(user_id: int, plan: str, days: int, price: float) -> datetime:
    now = utc_now()
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT expires_at, is_active FROM subscriptions WHERE user_id = $1",
                user_id,
            )
            if row and row["is_active"] == 1:
                current_exp = datetime.fromisoformat(row["expires_at"])
                base_time = current_exp if current_exp > now else now
            else:
                base_time = now

            new_expires = base_time + timedelta(days=days)
            await conn.execute(
                """
                INSERT INTO subscriptions (user_id, plan, price, started_at, expires_at, is_active, reminded_3d)
                VALUES ($1, $2, $3, $4, $5, 1, 0)
                ON CONFLICT(user_id) DO UPDATE SET
                    plan = EXCLUDED.plan,
                    price = EXCLUDED.price,
                    started_at = EXCLUDED.started_at,
                    expires_at = EXCLUDED.expires_at,
                    is_active = 1,
                    reminded_3d = 0
                """,
                user_id, plan, price, now.isoformat(), new_expires.isoformat(),
            )
            await conn.execute(
                "INSERT INTO payments (user_id, plan, amount, created_at) VALUES ($1, $2, $3, $4)",
                user_id, plan, price, now.isoformat(),
            )
        return new_expires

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
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE subscriptions SET is_active = 0 WHERE user_id = $1",
                user_id,
            )
        return

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE subscriptions SET is_active = 0 WHERE user_id = ?",
            (user_id,),
        )
        await db.commit()


async def get_subscription(user_id: int) -> dict | None:
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM subscriptions WHERE user_id = $1",
                user_id,
            )
            return dict(row) if row else None

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM subscriptions WHERE user_id = ?",
            (user_id,),
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def get_all_user_ids() -> list[int]:
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch("SELECT user_id FROM users")
            return [r["user_id"] for r in rows]

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id FROM users") as cursor:
            rows = await cursor.fetchall()
            return [r[0] for r in rows]


async def get_stats() -> dict[str, float | int]:
    now = utc_now()
    now_iso = now.isoformat()
    three_days_iso = (now + timedelta(days=3)).isoformat()
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            total_users = await conn.fetchval("SELECT COUNT(*) FROM users")
            active_subs = await conn.fetchval(
                "SELECT COUNT(*) FROM subscriptions WHERE is_active = 1 AND expires_at > $1",
                now_iso,
            )
            revenue = await conn.fetchval("SELECT COALESCE(SUM(amount), 0) FROM payments")
            expiring_soon = await conn.fetchval(
                """
                SELECT COUNT(*) FROM subscriptions
                WHERE is_active = 1 AND expires_at > $1 AND expires_at <= $2
                """,
                now_iso, three_days_iso,
            )
            pending_count = await conn.fetchval(
                "SELECT COUNT(*) FROM pending_payments WHERE status = 'pending'"
            )
        return {
            "total_users": int(total_users or 0),
            "active_subs": int(active_subs or 0),
            "revenue": float(revenue or 0),
            "expiring_soon": int(expiring_soon or 0),
            "pending_count": int(pending_count or 0),
        }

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
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT user_id FROM subscriptions WHERE is_active = 1 AND expires_at <= $1",
                now_iso,
            )
            return [r["user_id"] for r in rows]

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
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT user_id, expires_at FROM subscriptions
                WHERE is_active = 1 AND reminded_3d = 0
                  AND expires_at > $1 AND expires_at <= $2
                """,
                now.isoformat(), three_days.isoformat(),
            )
            return [(r["user_id"], r["expires_at"]) for r in rows]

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
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE subscriptions SET reminded_3d = 1 WHERE user_id = $1",
                user_id,
            )
        return

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE subscriptions SET reminded_3d = 1 WHERE user_id = ?",
            (user_id,),
        )
        await db.commit()


async def create_pending_payment(user_id: int, plan: str, photo_file_id: str) -> int:
    now_iso = utc_now().isoformat()
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            return await conn.fetchval(
                """
                INSERT INTO pending_payments (user_id, plan, photo_file_id, status, created_at)
                VALUES ($1, $2, $3, 'pending', $4)
                RETURNING id
                """,
                user_id, plan, photo_file_id, now_iso,
            )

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
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM pending_payments WHERE id = $1",
                payment_id,
            )
            return dict(row) if row else None

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM pending_payments WHERE id = ?",
            (payment_id,),
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def list_pending_payments() -> list[dict]:
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM pending_payments WHERE status = 'pending' ORDER BY id ASC"
            )
            return [dict(r) for r in rows]

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM pending_payments WHERE status = 'pending' ORDER BY id ASC"
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def update_pending_payment_status(payment_id: int, status: str) -> bool:
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            result = await conn.execute(
                """
                UPDATE pending_payments
                SET status = $1
                WHERE id = $2 AND status = 'pending'
                """,
                status, payment_id,
            )
            return result.endswith("1")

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
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO invite_links (user_id, invite_link, expires_at, created_at)
                VALUES ($1, $2, $3, $4)
                """,
                user_id, invite_link, expires_at.isoformat(), now_iso,
            )
        return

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
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            return await conn.fetchval(
                """
                INSERT INTO stories (title, description, channel_msg_id, created_at)
                VALUES ($1, $2, $3, $4)
                RETURNING id
                """,
                title, description, channel_msg_id, now_iso,
            )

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
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM stories ORDER BY id DESC")
            return [dict(r) for r in rows]

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM stories ORDER BY id DESC") as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


# --- Persistent FSM helpers (for serverless Vercel) ---

async def get_fsm_record(key: str) -> tuple[str | None, dict]:
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT state, data FROM fsm_states WHERE key = $1", key
            )
            if not row:
                return None, {}
            return row["state"], json.loads(row["data"] or "{}")

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT state, data FROM fsm_states WHERE key = ?", (key,)
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                return None, {}
            return row[0], json.loads(row[1] or "{}")


async def set_fsm_state_record(key: str, state: str | None) -> None:
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO fsm_states (key, state, data)
                VALUES ($1, $2, '{}')
                ON CONFLICT(key) DO UPDATE SET state = EXCLUDED.state
                """,
                key, state,
            )
        return

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO fsm_states (key, state, data)
            VALUES (?, ?, '{}')
            ON CONFLICT(key) DO UPDATE SET state = excluded.state
            """,
            (key, state),
        )
        await db.commit()


async def set_fsm_data_record(key: str, data: dict) -> None:
    payload = json.dumps(data)
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO fsm_states (key, state, data)
                VALUES ($1, NULL, $2)
                ON CONFLICT(key) DO UPDATE SET data = EXCLUDED.data
                """,
                key, payload,
            )
        return

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO fsm_states (key, state, data)
            VALUES (?, NULL, ?)
            ON CONFLICT(key) DO UPDATE SET data = excluded.data
            """,
            (key, payload),
        )
        await db.commit()


# --- Auto-Reply & Message Management helpers ---

async def add_auto_reply(keyword: str, reply_text: str) -> int:
    now_iso = utc_now().isoformat()
    kw = keyword.strip().lower()
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            return await conn.fetchval(
                """
                INSERT INTO auto_replies (keyword, reply_text, created_at)
                VALUES ($1, $2, $3)
                RETURNING id
                """,
                kw, reply_text.strip(), now_iso,
            )

    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "INSERT INTO auto_replies (keyword, reply_text, created_at) VALUES (?, ?, ?)",
            (kw, reply_text.strip(), now_iso),
        )
        await db.commit()
        return cursor.lastrowid


async def list_auto_replies() -> list[dict]:
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM auto_replies ORDER BY id ASC")
            return [dict(r) for r in rows]

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM auto_replies ORDER BY id ASC") as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def delete_auto_reply(rule_id: int) -> bool:
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            result = await conn.execute("DELETE FROM auto_replies WHERE id = $1", rule_id)
            return result.endswith("1")

    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute("DELETE FROM auto_replies WHERE id = ?", (rule_id,))
        await db.commit()
        return cursor.rowcount > 0


async def find_auto_reply(text: str) -> str | None:
    lowered = text.lower()
    rules = await list_auto_replies()
    for rule in rules:
        if rule["keyword"] and rule["keyword"] in lowered:
            return rule["reply_text"]
    return None


async def log_user_message(
    user_id: int, username: str | None, full_name: str, message_text: str
) -> int:
    now_iso = utc_now().isoformat()
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            return await conn.fetchval(
                """
                INSERT INTO user_messages (user_id, username, full_name, message_text, status, created_at)
                VALUES ($1, $2, $3, $4, 'open', $5)
                RETURNING id
                """,
                user_id, username, full_name, message_text, now_iso,
            )

    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            """
            INSERT INTO user_messages (user_id, username, full_name, message_text, status, created_at)
            VALUES (?, ?, ?, ?, 'open', ?)
            """,
            (user_id, username, full_name, message_text, now_iso),
        )
        await db.commit()
        return cursor.lastrowid


async def list_recent_messages(limit: int = 15) -> list[dict]:
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM user_messages ORDER BY id DESC LIMIT $1", limit
            )
            return [dict(r) for r in rows]

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM user_messages ORDER BY id DESC LIMIT ?", (limit,)
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def get_user_message(msg_id: int) -> dict | None:
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM user_messages WHERE id = $1", msg_id)
            return dict(row) if row else None

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM user_messages WHERE id = ?", (msg_id,)) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def mark_message_replied(msg_id: int, reply_text: str) -> bool:
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            result = await conn.execute(
                """
                UPDATE user_messages
                SET status = 'replied', reply_text = $1
                WHERE id = $2
                """,
                reply_text, msg_id,
            )
            return result.endswith("1")

    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            """
            UPDATE user_messages
            SET status = 'replied', reply_text = ?
            WHERE id = ?
            """,
            (reply_text, msg_id),
        )
        await db.commit()
        return cursor.rowcount > 0


# --- Bot Settings helpers ---

async def get_setting(key: str, default: str = "") -> str:
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            val = await conn.fetchval("SELECT value FROM bot_settings WHERE key = $1", key)
            return val if val is not None else default

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT value FROM bot_settings WHERE key = ?", (key,)) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else default


async def set_setting(key: str, value: str) -> None:
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO bot_settings (key, value)
                VALUES ($1, $2)
                ON CONFLICT(key) DO UPDATE SET value = EXCLUDED.value
                """,
                key, value,
            )
        return

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO bot_settings (key, value)
            VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, value),
        )
        await db.commit()


async def get_admin_ids() -> list[int]:
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch("SELECT user_id FROM bot_admins")
    else:
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute("SELECT user_id FROM bot_admins") as cursor:
                rows = await cursor.fetchall()
    managed_ids = [int(row["user_id"] if USE_POSTGRES else row[0]) for row in rows]
    return sorted(set(ADMIN_IDS) | set(SUPER_ADMIN_IDS) | set(managed_ids))


async def get_managed_admin_ids() -> list[int]:
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch("SELECT user_id FROM bot_admins ORDER BY user_id")
        return [int(row["user_id"]) for row in rows]

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id FROM bot_admins ORDER BY user_id") as cursor:
            rows = await cursor.fetchall()
    return [int(row[0]) for row in rows]


async def add_managed_admin(user_id: int) -> None:
    created_at = utc_now().isoformat()
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO bot_admins (user_id, created_at)
                VALUES ($1, $2)
                ON CONFLICT(user_id) DO NOTHING
                """,
                user_id, created_at,
            )
        return

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO bot_admins (user_id, created_at)
            VALUES (?, ?)
            ON CONFLICT(user_id) DO NOTHING
            """,
            (user_id, created_at),
        )
        await db.commit()


async def remove_managed_admin(user_id: int) -> bool:
    if USE_POSTGRES:
        pool = await _get_pg_pool()
        async with pool.acquire() as conn:
            result = await conn.execute(
                "DELETE FROM bot_admins WHERE user_id = $1", user_id
            )
        return result.endswith("1")

    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "DELETE FROM bot_admins WHERE user_id = ?", (user_id,)
        )
        await db.commit()
        return cursor.rowcount > 0
