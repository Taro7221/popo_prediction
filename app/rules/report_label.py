"""R8 通知結果回報與標籤（FR-07）。

規則來源：
- AC-FR-07.1：回報只能從六個選項中選一個（用字依 D-020）。
- D-020：標籤從回報選項推得（有排便／沒有排便）。
- D-018、AC-FR-07.3：「沒去—有排便」計為一次失禁。
- D-052：沒有回報的通知不用於訓練與評估。
- D-075：一則通知只能回報一次；回報沒有期限。
- D-029：不提供修改或刪除。
- D-023：排便日誌與通知不連結，R8 不處理排便日誌。
"""

from dataclasses import dataclass
from typing import Optional, Sequence

WENT_HAD = "去了且有排便"
WENT_NONE = "去了但沒排便"
NOT_REFUSED = "沒去—長者拒絕"
NOT_NO_URGE = "沒去—沒有便意"
NOT_HAD = "沒去—有排便"
NOT_OTHER = "沒去—其他"

# AC-FR-07.1 的順序
REPORT_OPTIONS = (WENT_HAD, WENT_NONE, NOT_REFUSED, NOT_NO_URGE, NOT_HAD, NOT_OTHER)

# D-020：推得「有排便」的選項；其餘四個為「沒有排便」
_HAD_BOWEL_MOVEMENT = frozenset({WENT_HAD, NOT_HAD})

# D-018：計為失禁的選項
_INCONTINENCE = frozenset({NOT_HAD})


@dataclass(frozen=True)
class ReportValidation:
    ok: bool
    error: Optional[str]  # None、"already_reported"、"no_option"、"multiple_options"、"unknown_option"


def validate_report(selected: Sequence[str], existing_report: Optional[str]) -> ReportValidation:
    """檢查一次回報是否可以儲存。

    selected：照顧者勾選的選項；existing_report：這則通知已存的回報（沒有則 None）。
    """
    if existing_report is not None:
        return ReportValidation(ok=False, error="already_reported")  # D-075
    if len(selected) == 0:
        return ReportValidation(ok=False, error="no_option")
    if len(selected) > 1:
        return ReportValidation(ok=False, error="multiple_options")
    if selected[0] not in REPORT_OPTIONS:
        return ReportValidation(ok=False, error="unknown_option")  # AC-FR-07.1
    return ReportValidation(ok=True, error=None)


def training_label(report: Optional[str]) -> Optional[bool]:
    """True＝有排便；False＝沒有排便；None＝沒有回報，不用於訓練與評估（D-052）。"""
    if report is None:
        return None
    if report not in REPORT_OPTIONS:
        raise ValueError(f"不是有效的回報選項：{report!r}")
    return report in _HAD_BOWEL_MOVEMENT


def is_incontinence(report: Optional[str]) -> bool:
    """「沒去—有排便」計為一次失禁（D-018）；沒有回報則不計。"""
    return report in _INCONTINENCE
