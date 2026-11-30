"""R11 資料存取（NFR-02、NFR-06）。

規則來源：
- D-022、D-059、D-087：本機 SQLite，檔案為設定檔 storage.db_path（data/popo.db），不進版本庫。
- D-029、D-087：只能新增與查詢；程式不提供修改、刪除，資料庫也以觸發器擋下 UPDATE、DELETE。
- D-055、D-087：只能有一位長者（程式與觸發器兩層）；還沒有長者時不能新增排便日誌與通知。
- D-075、D-087：一則通知只能回報一次（程式檢查＋UNIQUE 限制）。
- D-087：長者只存編號、稱呼、建立時間；時間一律帶時區，存成 ISO 8601 文字。
- D-101：飲食紀錄（照顧者填的飲水量與補值分開存，design B2）與每一次計算的紀錄。

每次操作開一個連線、用完就關，供多執行緒的伺服器（R20）使用。
"""

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping, Optional

from app.config import load_settings

PROJECT_DIR = Path(__file__).resolve().parent.parent
TABLES = ("elders", "bowel_logs", "notifications", "acknowledgements", "reports", "diet_records", "computations")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS elders (
    id INTEGER PRIMARY KEY,
    nickname TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bowel_logs (
    id INTEGER PRIMARY KEY,
    elder_id INTEGER NOT NULL REFERENCES elders(id),
    unrecorded INTEGER NOT NULL,
    bowel_time TEXT,
    bristol INTEGER,
    incontinent INTEGER,
    submitted_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY,
    elder_id INTEGER NOT NULL REFERENCES elders(id),
    meal_time TEXT NOT NULL,
    first_notified_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS acknowledgements (
    id INTEGER PRIMARY KEY,
    notification_id INTEGER NOT NULL REFERENCES notifications(id),
    acknowledged_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY,
    notification_id INTEGER NOT NULL UNIQUE REFERENCES notifications(id),
    option TEXT NOT NULL,
    reported_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS diet_records (
    id INTEGER PRIMARY KEY,
    elder_id INTEGER NOT NULL REFERENCES elders(id),
    meal_time TEXT NOT NULL,
    fiber TEXT NOT NULL,
    fat TEXT NOT NULL,
    stimulant TEXT NOT NULL,
    water_ml INTEGER,
    water_imputed_ml REAL,
    confirmed_over_limit INTEGER NOT NULL,
    submitted_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS computations (
    id INTEGER PRIMARY KEY,
    diet_record_id INTEGER NOT NULL REFERENCES diet_records(id),
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    status TEXT NOT NULL,
    probability REAL,
    level TEXT,
    window_start TEXT,
    window_end TEXT,
    notification_id INTEGER REFERENCES notifications(id),
    message TEXT
);
CREATE TRIGGER IF NOT EXISTS elders_only_one BEFORE INSERT ON elders
WHEN (SELECT COUNT(*) FROM elders) >= 1
BEGIN SELECT RAISE(ABORT, 'MVP 只能有一位長者（D-055）'); END;
"""

_APPEND_ONLY = """
CREATE TRIGGER IF NOT EXISTS {table}_no_update BEFORE UPDATE ON {table}
BEGIN SELECT RAISE(ABORT, '只能新增，不能修改（D-029）'); END;
CREATE TRIGGER IF NOT EXISTS {table}_no_delete BEFORE DELETE ON {table}
BEGIN SELECT RAISE(ABORT, '只能新增，不能刪除（D-029）'); END;
"""


class StorageError(Exception):
    """R11 的錯誤。"""


class SecondElderError(StorageError):
    """MVP 只能有一位長者（D-055）。"""


class NoElderError(StorageError):
    """還沒有長者（D-087）。"""


class AlreadyReportedError(StorageError):
    """這則通知已經回報過（D-075）。"""


class UnknownNotificationError(StorageError):
    """找不到這則通知。"""


def default_db_path() -> Path:
    return PROJECT_DIR / load_settings().get("storage.db_path")


def _time(value: datetime) -> str:
    if not isinstance(value, datetime):
        raise ValueError("時間必須是 datetime")
    if value.tzinfo is None:
        raise ValueError("時間必須帶有時區")
    return value.isoformat()


def _optional_time(value: Optional[datetime]) -> Optional[str]:
    return None if value is None else _time(value)


def _read_time(text: Optional[str]) -> Optional[datetime]:
    return None if text is None else datetime.fromisoformat(text)


def _bool(value: Optional[bool]) -> Optional[int]:
    return None if value is None else int(bool(value))


def _read_bool(value: Optional[int]) -> Optional[bool]:
    return None if value is None else bool(value)


class Storage:
    def __init__(self, path: Optional[Path] = None):
        self.path = Path(default_db_path() if path is None else path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn, conn:
            conn.executescript(_SCHEMA + "".join(_APPEND_ONLY.format(table=t) for t in TABLES))

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _insert(self, sql: str, params: tuple) -> int:
        with closing(self._connect()) as conn, conn:
            return conn.execute(sql, params).lastrowid

    def _query(self, sql: str, params: tuple = ()) -> list:
        with closing(self._connect()) as conn:
            return conn.execute(sql, params).fetchall()

    def _elder_id(self) -> int:
        rows = self._query("SELECT id FROM elders")
        if not rows:
            raise NoElderError("還沒有長者")
        return rows[0][0]

    def _require_notification(self, notification_id: int) -> None:
        if not self._query("SELECT 1 FROM notifications WHERE id = ?", (notification_id,)):
            raise UnknownNotificationError(f"找不到通知 {notification_id}")

    # ---- 長者 ----
    def add_elder(self, nickname: str, created_at: datetime) -> int:
        created = _time(created_at)
        if self._query("SELECT 1 FROM elders"):
            raise SecondElderError("MVP 只能有一位長者")
        try:
            return self._insert("INSERT INTO elders (nickname, created_at) VALUES (?, ?)", (nickname, created))
        except sqlite3.IntegrityError as error:  # 同時新增時，由觸發器擋下
            raise SecondElderError("MVP 只能有一位長者") from error

    def get_elder(self) -> Optional[dict]:
        rows = self._query("SELECT id, nickname, created_at FROM elders")
        if not rows:
            return None
        elder_id, nickname, created_at = rows[0]
        return {"id": elder_id, "nickname": nickname, "created_at": _read_time(created_at)}

    # ---- 排便日誌 ----
    def add_bowel_log(self, entry: Mapping[str, Any], submitted_at: datetime) -> int:
        params = (
            _bool(entry["unrecorded"]),
            _optional_time(entry.get("bowel_time")),
            entry.get("bristol"),
            _bool(entry.get("incontinent")),
            _time(submitted_at),
        )
        elder_id = self._elder_id()
        return self._insert(
            "INSERT INTO bowel_logs (elder_id, unrecorded, bowel_time, bristol, incontinent, submitted_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (elder_id, *params),
        )

    def list_bowel_logs(self) -> list:
        rows = self._query(
            "SELECT id, unrecorded, bowel_time, bristol, incontinent, submitted_at FROM bowel_logs ORDER BY id"
        )
        return [
            {
                "id": row_id,
                "unrecorded": bool(unrecorded),
                "bowel_time": _read_time(bowel_time),
                "bristol": bristol,
                "incontinent": _read_bool(incontinent),
                "submitted_at": _read_time(submitted_at),
            }
            for row_id, unrecorded, bowel_time, bristol, incontinent, submitted_at in rows
        ]

    # ---- 通知 ----
    def add_notification(self, meal_time: datetime, first_notified_at: datetime) -> int:
        params = (_time(meal_time), _time(first_notified_at))
        elder_id = self._elder_id()
        return self._insert(
            "INSERT INTO notifications (elder_id, meal_time, first_notified_at) VALUES (?, ?, ?)",
            (elder_id, *params),
        )

    def list_notifications(self) -> list:
        rows = self._query("SELECT id, meal_time, first_notified_at FROM notifications ORDER BY id")
        return [
            {"id": row_id, "meal_time": _read_time(meal), "first_notified_at": _read_time(first)}
            for row_id, meal, first in rows
        ]

    def add_acknowledgement(self, notification_id: int, acknowledged_at: datetime) -> int:
        moment = _time(acknowledged_at)
        self._require_notification(notification_id)
        return self._insert(
            "INSERT INTO acknowledgements (notification_id, acknowledged_at) VALUES (?, ?)",
            (notification_id, moment),
        )

    def first_acknowledged_at(self, notification_id: int) -> Optional[datetime]:
        rows = self._query("SELECT acknowledged_at FROM acknowledgements WHERE notification_id = ?", (notification_id,))
        times = [_read_time(r[0]) for r in rows]
        return min(times) if times else None  # 依實際時間比較，不依文字

    # ---- 回報 ----
    def add_report(self, notification_id: int, option: str, reported_at: datetime) -> int:
        moment = _time(reported_at)
        self._require_notification(notification_id)
        if self.get_report(notification_id) is not None:
            raise AlreadyReportedError(f"通知 {notification_id} 已經回報過")
        try:
            return self._insert(
                "INSERT INTO reports (notification_id, option, reported_at) VALUES (?, ?, ?)",
                (notification_id, option, moment),
            )
        except sqlite3.IntegrityError as error:  # 同時回報時，由 UNIQUE 限制擋下
            raise AlreadyReportedError(f"通知 {notification_id} 已經回報過") from error

    # ---- 飲食紀錄（D-101） ----
    def add_diet_record(self, entry: Mapping[str, Any], water_imputed_ml: Optional[float], submitted_at: datetime) -> int:
        params = (
            _time(entry["meal_time"]),
            entry["fiber"],
            entry["fat"],
            entry["stimulant"],
            entry.get("water_ml"),
            water_imputed_ml,
            int(bool(entry.get("confirmed_over_limit"))),
            _time(submitted_at),
        )
        elder_id = self._elder_id()
        return self._insert(
            "INSERT INTO diet_records (elder_id, meal_time, fiber, fat, stimulant, water_ml, water_imputed_ml,"
            " confirmed_over_limit, submitted_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (elder_id, *params),
        )

    def list_diet_records(self) -> list:
        rows = self._query(
            "SELECT id, meal_time, fiber, fat, stimulant, water_ml, water_imputed_ml, confirmed_over_limit,"
            " submitted_at FROM diet_records ORDER BY id"
        )
        return [
            {
                "id": row_id,
                "meal_time": _read_time(meal_time),
                "fiber": fiber,
                "fat": fat,
                "stimulant": stimulant,
                "water_ml": water_ml,
                "water_imputed_ml": imputed,
                "confirmed_over_limit": bool(confirmed),
                "submitted_at": _read_time(submitted_at),
            }
            for row_id, meal_time, fiber, fat, stimulant, water_ml, imputed, confirmed, submitted_at in rows
        ]

    # ---- 計算紀錄（D-101） ----
    _COMPUTATION_FIELDS = (
        "diet_record_id", "started_at", "finished_at", "status", "probability", "level",
        "window_start", "window_end", "notification_id", "message",
    )
    _COMPUTATION_TIMES = ("started_at", "finished_at", "window_start", "window_end")

    def add_computation(self, record: Mapping[str, Any]) -> int:
        values = tuple(
            _optional_time(record[f]) if f in self._COMPUTATION_TIMES else record[f]
            for f in self._COMPUTATION_FIELDS
        )
        return self._insert(
            f"INSERT INTO computations ({', '.join(self._COMPUTATION_FIELDS)})"
            f" VALUES ({', '.join('?' for _ in self._COMPUTATION_FIELDS)})",
            values,
        )

    def list_computations(self, diet_record_id: Optional[int] = None) -> list:
        sql = f"SELECT id, {', '.join(self._COMPUTATION_FIELDS)} FROM computations"
        params: tuple = ()
        if diet_record_id is not None:
            sql += " WHERE diet_record_id = ?"
            params = (diet_record_id,)
        result = []
        for row in self._query(sql + " ORDER BY id", params):
            item = {"id": row[0]}
            for field, value in zip(self._COMPUTATION_FIELDS, row[1:]):
                item[field] = _read_time(value) if field in self._COMPUTATION_TIMES else value
            result.append(item)
        return result

    def get_report(self, notification_id: int) -> Optional[dict]:
        rows = self._query("SELECT option, reported_at FROM reports WHERE notification_id = ?", (notification_id,))
        if not rows:
            return None
        option, reported_at = rows[0]
        return {"option": option, "reported_at": _read_time(reported_at)}
