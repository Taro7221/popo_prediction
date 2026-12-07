"""T-84：期末展示用的五位長者展示資料庫（開發工具；D-125）。

- 劉大爺、王翠花、張阿姨、李叔叔、陳奶奶＝個案 1～5，各寫成 demo.dir 內的 case1.db～case5.db；一個資料庫一位長者（D-102）。
- 以固定種子（demo.seed）產生、可重新產生；重新產生前先刪除資料夾內的 case*.db（其他檔案不動）。
- 長者建立日＝現在往前 demo.days 天；每天 3 餐（07:30、12:00、18:00）各一筆飲食紀錄與計算紀錄（ok）。
- 排便日誌：每天失禁筆數依各位基準期、追蹤期的目標平均，以整數平均分配到 14 天（期間總數＝目標 × 14 四捨五入）。
- 第 15 天起每天 2 則通知與回報；「有排便」回報比例依各位設定，任意連續 20 則剛好符合。
- 只用 Storage 的公開方法新增資料（D-087）。示範資料是虛構的，只能用於展示（D-125）。

用法：python -m devtools.demo_data
"""

import math
import random
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

from app.config import load_settings
from app.rules.report_label import NOT_NO_URGE, NOT_OTHER, NOT_REFUSED, WENT_HAD, WENT_NONE
from app.rules.risk_level import risk_level
from app.storage import Storage

PROJECT_DIR = Path(__file__).resolve().parent.parent
NAMES = ("劉大爺", "王翠花", "張阿姨", "李叔叔", "陳奶奶")
# (基準期每日失禁平均, 追蹤期每日失禁平均, 「有排便」回報比例)——D-125，Claude 自訂
PROFILES = ((2.0, 0.8, 0.80), (1.6, 0.9, 0.75), (1.2, 0.8, 0.70), (1.5, 1.2, 0.60), (1.0, 1.0, 0.55))
MEAL_TIMES = (time(7, 30), time(12, 0), time(18, 0))
LOG_TIMES = (time(8, 10), time(13, 5), time(19, 15))
NOTIFY_TIMES = (time(12, 20), time(18, 20))
LEVELS = ("少", "適中", "多")
MISSES = (WENT_NONE, NOT_NO_URGE, NOT_REFUSED, NOT_OTHER)  # 不使用「沒去—有排便」，每日失禁只來自日誌
WINDOW_MONITOR = 20


def _spread(total: int, days: int) -> list:
    """把 total 次平均分到 days 天（整數，相鄰天數最多差 1）。"""
    return [math.floor((d + 1) * total / days) - math.floor(d * total / days) for d in range(days)]


def _hits(k: int, hits_per_window: int) -> bool:
    """任意連續 WINDOW_MONITOR 則中剛好 hits_per_window 則為「有排便」。"""
    return math.floor((k + 1) * hits_per_window / WINDOW_MONITOR) - math.floor(k * hits_per_window / WINDOW_MONITOR) == 1


def _daily_incontinence(base: float, follow: float, days: int) -> list:
    settings = load_settings()
    b_days, f_days = settings.get("incontinence.baseline_days"), settings.get("incontinence.followup_days")
    counts = _spread(round(base * b_days), b_days) + _spread(round(follow * f_days), f_days)
    rest = days - len(counts)
    if rest > 0:
        counts += _spread(round(follow * rest), rest)
    return counts[:days]


def _write_case(path: Path, name: str, profile: tuple, now: datetime, days: int, rng: random.Random) -> None:
    settings = load_settings()
    zone = ZoneInfo(settings.get("time.timezone"))
    t_high = settings.get("risk.t_high")
    window = settings.get("risk.window_minutes")
    base, follow, hit_rate = profile
    created = now - timedelta(days=days)
    first = created.astimezone(zone).date()
    storage = Storage(path)
    storage.add_elder(name, created)
    incontinence = _daily_incontinence(base, follow, days)
    notify_from = settings.get("incontinence.baseline_days")
    k = 0
    for d in range(days):
        day = first + timedelta(days=d)
        for meal_at in MEAL_TIMES:
            meal_time = datetime.combine(day, meal_at, tzinfo=zone)
            submitted = meal_time + timedelta(minutes=5)
            record_id = storage.add_diet_record({
                "meal_time": meal_time, "fiber": rng.choice(LEVELS), "fat": rng.choice(LEVELS),
                "stimulant": rng.choice(LEVELS), "water_ml": rng.choice((150, 200, 250, 300, 400)),
                "confirmed_over_limit": False,
            }, None, submitted)
            probability = round(rng.uniform(0.02, 0.35), 4)
            storage.add_computation({
                "diet_record_id": record_id, "started_at": submitted,
                "finished_at": submitted + timedelta(milliseconds=rng.randint(2, 9)),
                "status": "ok", "probability": probability, "level": risk_level(probability, t_high),
                "window_start": submitted, "window_end": submitted + timedelta(minutes=window),
                "notification_id": None, "message": None,
            })
        n_incontinent = incontinence[d]
        total_logs = min(len(LOG_TIMES), max(1, n_incontinent + (1 if rng.random() < 0.5 else 0)))
        for i in range(total_logs):
            bowel_time = datetime.combine(day, LOG_TIMES[i], tzinfo=zone)
            storage.add_bowel_log({
                "unrecorded": False, "bowel_time": bowel_time, "bristol": rng.randint(3, 6),
                "incontinent": i < n_incontinent,
            }, bowel_time + timedelta(minutes=10))
        if d >= notify_from:
            for notify_at in NOTIFY_TIMES:
                first_notified = datetime.combine(day, notify_at, tzinfo=zone)
                note_id = storage.add_notification(first_notified, first_notified)
                storage.add_acknowledgement(note_id, first_notified + timedelta(minutes=2))
                option = WENT_HAD if _hits(k, round(hit_rate * WINDOW_MONITOR)) else MISSES[k % len(MISSES)]
                storage.add_report(note_id, option, first_notified + timedelta(minutes=40))
                k += 1


def generate(out_dir, now: datetime, seed: Optional[int] = None, days: Optional[int] = None) -> list:
    settings = load_settings()
    if seed is None:
        seed = settings.get("demo.seed")
    if days is None:
        days = settings.get("demo.days")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("case*.db"):
        old.unlink()  # 只刪展示資料庫，其他檔案不動
    paths = []
    for index, (name, profile) in enumerate(zip(NAMES, PROFILES), start=1):
        path = out / f"case{index}.db"
        _write_case(path, name, profile, now, days, random.Random(seed * 100 + index))
        paths.append(path)
    return paths


def main() -> None:
    settings = load_settings()
    now = datetime.now(ZoneInfo(settings.get("time.timezone")))
    out = PROJECT_DIR / settings.get("demo.dir")
    paths = generate(out, now)
    print(f"已產生 {len(paths)} 個展示資料庫（示範資料，非實際結果）：{out}")
    for index, name in enumerate(NAMES, start=1):
        print(f"  個案 {index}：{name}　→　python -m app.server --demo {name}")


if __name__ == "__main__":
    main()
