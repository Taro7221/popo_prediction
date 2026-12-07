"""R15 門檻搜尋（開發工具；D-012、D-041、D-042、D-043、D-088）。

規則：
- 候選門檻＝驗證集中每個不同的機率值；機率 ≥ 門檻判為高風險（D-037、D-088）。
- 選擇順序（D-088）：
  1. 同時達到 Recall、Precision 目標 → Recall 最高者（D-041）。
  2. 只達 Precision 目標 → Recall 最高者。
  3. 都沒達 Precision 目標 → 只在 Recall ≥ evaluation.min_recall_when_not_met 的門檻中選 Precision 最高者
     （D-122；沒有這樣的門檻時，從全部門檻中選），標示「模型未達標」（D-042）。
  平手：比 Recall 平手看 Precision；比 Precision 平手看 Recall；仍平手選數值較高的門檻。
  Recall 無法計算（沒有陽性）時視為最低。
- T_low ＝ T_high × 設定檔 risk.t_low_ratio（D-043）。
- 選出的門檻另以 R16 評估，回傳評估結果。

計算方式：機率由高到低掃一次，累計每個門檻的 TP、FP，以分數比較，不受浮點誤差影響。
"""

from dataclasses import dataclass
from fractions import Fraction
from itertools import groupby
from typing import Sequence

from app.config import load_settings
from devtools.evaluate import Evaluation, evaluate

BOTH, PRECISION_ONLY, NEITHER = "both", "precision_only", "neither"
_LOWEST = Fraction(-1)


@dataclass(frozen=True)
class ThresholdResult:
    t_high: float
    t_low: float
    case: str
    model_not_met: bool
    evaluation: Evaluation


def search_threshold(probabilities: Sequence[float], actual_positive: Sequence[bool]) -> ThresholdResult:
    if len(probabilities) != len(actual_positive):
        raise ValueError("probabilities 與 actual_positive 的長度必須相同")
    if not probabilities:
        raise ValueError("驗證集不得為空")

    settings = load_settings()
    target_precision = Fraction(str(settings.get("evaluation.target_precision")))
    target_recall = Fraction(str(settings.get("evaluation.target_recall")))
    min_recall = Fraction(str(settings.get("evaluation.min_recall_when_not_met")))
    positives = sum(1 for a in actual_positive if a)

    # (門檻, Precision, Recall)；Recall 無法計算時記為 _LOWEST
    candidates = []
    tp = fp = 0
    ordered = sorted(zip(probabilities, actual_positive), key=lambda pa: pa[0], reverse=True)
    for threshold, group in groupby(ordered, key=lambda pa: pa[0]):
        for _, actual in group:
            if actual:
                tp += 1
            else:
                fp += 1
        precision = Fraction(tp, tp + fp)
        recall = Fraction(tp, positives) if positives else _LOWEST
        candidates.append((threshold, precision, recall))

    both = [c for c in candidates if c[1] >= target_precision and c[2] >= target_recall]
    precision_only = [c for c in candidates if c[1] >= target_precision]
    if both:
        case, pool, key = BOTH, both, lambda c: (c[2], c[1], c[0])
    elif precision_only:
        case, pool, key = PRECISION_ONLY, precision_only, lambda c: (c[2], c[1], c[0])
    else:
        enough = [c for c in candidates if c[2] >= min_recall]  # D-122
        case, pool, key = NEITHER, enough or candidates, lambda c: (c[1], c[2], c[0])
    t_high = max(pool, key=key)[0]

    return ThresholdResult(
        t_high=t_high,
        t_low=t_high * settings.get("risk.t_low_ratio"),
        case=case,
        model_not_met=case == NEITHER,
        evaluation=evaluate([p >= t_high for p in probabilities], list(actual_positive)),
    )
