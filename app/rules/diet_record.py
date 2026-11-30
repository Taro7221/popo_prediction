"""R1 飲食紀錄驗證（FR-01）。

規則來源：
- D-002：一次進食一筆；纖維、油脂、刺激性各對整餐判斷一個等級。
- D-001：等級為「少」「適中」「多」。
- D-003、D-045：必填為進食時間、纖維、油脂、刺激性；沒填時標示是哪一欄。飲水量可留空（補值見 R2）。
- D-035、D-099：飲水量只收整數，≤ 0 不能送出。
- D-005、D-047、D-097：飲水量 > U（設定檔 water.upper_limit_ml）時要照顧者確認，確認後才能儲存；≤ U 不提醒。
- D-024、D-048、D-099：可以填過去的時間；晚於送出時間不能送出，等於可以。
- D-029：只驗證新增的紀錄，不提供修改或刪除。
- 是否計算與通知由 R10 判斷（D-049、D-091）。
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping

from app.config import load_settings

REQUIRED = ("meal_time", "fiber", "fat", "stimulant")
LEVEL_FIELDS = ("fiber", "fat", "stimulant")
LEVELS = ("少", "適中", "多")


@dataclass(frozen=True)
class DietValidation:
    ok: bool
    missing_fields: tuple[str, ...]
    invalid_fields: tuple[str, ...]
    needs_confirmation: bool


def _valid_time(value: Any, submitted_at: datetime) -> bool:
    return isinstance(value, datetime) and value <= submitted_at


def _valid_level(value: Any) -> bool:
    return type(value) is str and value in LEVELS


def _valid_water(value: Any) -> bool:
    # D-099：只收整數；bool 是 int 的子類別，要排除；250.0 也不算
    return type(value) is int and value > 0


def validate_diet_record(
    entry: Mapping[str, Any],
    submitted_at: datetime,
    confirmed_over_limit: bool = False,
) -> DietValidation:
    """檢查一筆新增的飲食紀錄是否可以儲存。"""
    missing = tuple(f for f in REQUIRED if entry.get(f) is None)

    invalid = []
    if entry.get("meal_time") is not None and not _valid_time(entry["meal_time"], submitted_at):
        invalid.append("meal_time")
    for field in LEVEL_FIELDS:
        if entry.get(field) is not None and not _valid_level(entry[field]):
            invalid.append(field)
    water = entry.get("water_ml")
    if water is not None and not _valid_water(water):
        invalid.append("water_ml")

    needs_confirmation = (
        water is not None and _valid_water(water) and water > load_settings().get("water.upper_limit_ml")
    )
    ok = not missing and not invalid and (not needs_confirmation or confirmed_over_limit)
    return DietValidation(
        ok=ok,
        missing_fields=missing,
        invalid_fields=tuple(invalid),
        needs_confirmation=needs_confirmation,
    )
