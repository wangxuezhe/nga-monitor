"""
状态持久化模块
使用 SQLite 存储：
  - 每个帖子最后已处理的 pid
  - 已推送的 pid 集合（防止重复推送）
  - 监控进程心跳（用于 Web 仪表盘展示运行状态）
"""

import sqlite3
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

DB_PATH = Path("nga_monitor.db")


class Storage:
    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        """初始化数据库表"""
        with self._conn() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS topic_state (
                    tid TEXT PRIMARY KEY,
                    last_pid TEXT NOT NULL,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS pushed_pids (
                    pid TEXT PRIMARY KEY,
                    tid TEXT NOT NULL,
                    pushed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    content TEXT
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS monitor_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    beat_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            # 自动清理 30 天前的推送记录，避免数据库无限增长
            conn.execute("""
                DELETE FROM pushed_pids 
                WHERE pushed_at < datetime('now', '-30 days')
            """)
            # 兼容旧版本数据库：如无 content 列则补充
            cols = [row[1] for row in conn.execute("PRAGMA table_info(pushed_pids)").fetchall()]
            if "content" not in cols:
                conn.execute("ALTER TABLE pushed_pids ADD COLUMN content TEXT")

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    # -------- 帖子最新 pid --------

    def get_last_pid(self, tid: str) -> str | None:
        """获取帖子最后已处理的 pid，None 表示首次运行"""
        with self._conn() as conn:
            row = conn.execute(
                "SELECT last_pid FROM topic_state WHERE tid = ?", (tid,)
            ).fetchone()
        return row[0] if row else None

    def set_last_pid(self, tid: str, pid: str):
        """更新帖子最后已处理的 pid"""
        with self._conn() as conn:
            conn.execute("""
                INSERT INTO topic_state (tid, last_pid, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(tid) DO UPDATE SET
                    last_pid = excluded.last_pid,
                    updated_at = CURRENT_TIMESTAMP
            """, (tid, pid))
        logger.debug(f"帖子 {tid} 最新 pid 更新为 {pid}")

    # -------- 已推送 pid 记录 --------

    def is_pushed(self, pid: str) -> bool:
        """检查某个 pid 是否已推送过"""
        with self._conn() as conn:
            row = conn.execute(
                "SELECT 1 FROM pushed_pids WHERE pid = ?", (pid,)
            ).fetchone()
        return row is not None

    def mark_pushed(self, pid: str, tid: str, content: str | None = None):
        """标记某个 pid 已推送"""
        with self._conn() as conn:
            conn.execute("""
                INSERT OR IGNORE INTO pushed_pids (pid, tid, content) VALUES (?, ?, ?)
            """, (pid, tid, content))
        logger.debug(f"标记 pid {pid} 已推送")

    def is_first_run(self, tid: str) -> bool:
        """判断是否为该帖子的首次监控"""
        return self.get_last_pid(tid) is None

    # -------- 最近推送记录（用于 Web 展示） --------

    def get_recent_pushes(self, limit: int = 50) -> list[dict]:
        """获取最近推送记录列表"""
        with self._conn() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT 
                    pid, 
                    tid, 
                    pushed_at,
                    content,
                    strftime('%s', pushed_at) AS pushed_at_ts
                FROM pushed_pids
                ORDER BY pushed_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_topic_states(self) -> list[dict]:
        """获取所有帖子的监控状态"""
        with self._conn() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT tid, last_pid, updated_at FROM topic_state ORDER BY updated_at DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    # -------- 监控进程心跳（用于 Web 展示是否存活） --------

    def touch_heartbeat(self):
        """更新监控进程心跳时间"""
        with self._conn() as conn:
            conn.execute("""
                INSERT INTO monitor_state (id, beat_at)
                VALUES (1, CURRENT_TIMESTAMP)
                ON CONFLICT(id) DO UPDATE SET
                    beat_at = CURRENT_TIMESTAMP
            """)

    def get_heartbeat(self) -> dict | None:
        """获取最新心跳时间"""
        with self._conn() as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT beat_at, strftime('%s', beat_at) AS beat_ts FROM monitor_state WHERE id = 1"
            ).fetchone()
        return dict(row) if row else None
