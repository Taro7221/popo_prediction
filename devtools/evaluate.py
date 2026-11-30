"""R16 評估（開發工具；NFR-04）。

規則：
- 以餐次計算（D-021）：Recall＝TP ÷ (TP＋FN)；Precision＝TP ÷ (TP＋FP)。
- 目標讀自設定檔 evaluation.target_recall（0.8）、evaluation.target_precision（0.7）；剛好等於也算達標。
- 分母為 0 時記為 None，視為未達標（D-056、D-086）。
- 只回傳數值，不產生百分比文字（D-086）。
"""

from dataclasses import dataclass
from fractions import Fraction
from typing import Optional, Sequence

from app.config import load_settings


@dataclass(frozen=True)
class Evaluation:
    tp: int
    fp: int
    fn: int
    tn: int
    precision: Optional[float]
    recall: Optional[float]
    precision_met: bool
    recall_met: bool
    passed: bool


def _ratio(numerator: int, denominator: int) -> Optional[Fraction]:
    return None if denominator == 0 else Fraction(numerator, denominator)


def _met(value: Optional[Fraction], target: float) -> bool:
    # 以分數比較，56/80 與 0.7 這類剛好相等的情況不受浮點誤差影響
    return value is not None and value >= Fraction(str(target))


def evaluate(predicted_high: Sequence[bool], actual_positive: Sequence[bool]) -> Evaluation:
    if len(predicted_high) != len(actual_positive):
        raise ValueError("predicted_high 與 actual_positive 的長度必須相同")
    tp = fp = fn = tn = 0
    for predicted, actual in zip(predicted_high, actual_positive):
        if predicted and actual:
            tp += 1
        elif predicted:
            fp += 1
        elif actual:
            fn += 1
        else:
            tn += 1

    settings = load_settings()
    precision = _ratio(tp, tp + fp)
    recall = _ratio(tp, tp + fn)
    precision_met = _met(precision, settings.get("evaluation.target_precision"))
    recall_met = _met(recall, settings.get("evaluation.target_recall"))
    return Evaluation(
        tp=tp,
        fp=fp,
        fn=fn,
        tn=tn,
        precision=None if precision is None else float(precision),
        recall=None if recall is None else float(recall),
        precision_met=precision_met,
        recall_met=recall_met,
        passed=precision_met and recall_met,
    )
