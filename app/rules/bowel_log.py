"""R3 排便日誌驗證（FR-02）。

規則來源：
- D-036：沒選「未記錄」時，排便時間、Bristol 型態、是否失禁三欄必填。
- D-074：送出被擋下時標示是哪一欄沒填；選「未記錄」時其他欄位不檢查、照存。
- AC-FR-02.2：Bristol 型態只能是 1～7 的整數。
- AC-FR-02.3：是否失禁只能是「是」或「否」（True／False）。
- D-024、D-048：可以填過去的時間；晚於送出時間就擋下，等於送出時間可以。
- D-006：「未記錄」的紀錄不用於訓練。
- D-029：只驗證新增的紀錄，不提供修改或刪除。

一筆排便日誌：
    {"unrecorded": bool, "bowel_time": datetime | None,
     "bristol": int | None, "incontinent": bool | None}
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping

FIELDS = ("bowel_time", "bristol", "incontinent")

# AC-FR-02.2：Bristol 糞便型態量表 type 1～7
BRISTOL_TYPES = range(1, 8)


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    missing_fields: tuple[str, ...]
    invalid_fields: tuple[str, ...]


def _is_valid_bristol(value: Any) -> bool:
    # bool 是 int 的子類別，要排除；3.5 等非整數不接受
    return type(value) is int and value in BRISTOL_TYPES


def _is_valid_incontinent(value: Any) -> bool:
    return type(value) is bool


def _is_valid_time(value: Any, submitted_at: datetime) -> bool:
    return isinstance(value, datetime) and value <= submitted_at


def validate_bowel_log(entry: Mapping[str, Any], submitted_at: datetime) -> ValidationResult:
    """檢查一筆新增的排便日誌是否可以儲存。"""
    if entry.get("unrecorded") is True:
        # D-074：「未記錄」時其他欄位不論填了什麼都照存
        return ValidationResult(ok=True, missing_fields=(), invalid_fields=())

    missing = tuple(f for f in FIELDS if entry.get(f) is None)

    checks = {
        "bowel_time": lambda v: _is_valid_time(v, submitted_at),
        "bristol": _is_valid_bristol,
        "incontinent": _is_valid_incontinent,
    }
    invalid = tuple(
        f for f in FIELDS if entry.get(f) is not None and not checks[f](entry[f])
    )

    return ValidationResult(
        ok=not missing and not invalid,
        missing_fields=missing,
        invalid_fields=invalid,
    )


def is_used_for_training(entry: Mapping[str, Any]) -> bool:
    """D-006：「未記錄」的紀錄不用於訓練。"""
    return entry.get("unrecorded") is not True
