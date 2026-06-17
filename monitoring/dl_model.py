from __future__ import annotations

from dataclasses import dataclass
from math import exp, tanh
from typing import Protocol

from .models import PresenceStatus, RiskLevel


MODEL_VERSION = "ADL-AttentionRNN-pretrained-demo-v1"
MODEL_NOTE = "Frozen AttentionRNN demo weights with ADL scenario priors; replace with trained weights before production."
ARCHITECTURE = "Hourly sensor sequence -> RNN hidden states -> additive attention -> ADL risk class"


class SummaryLike(Protocol):
    sequence_steps: list[dict[str, object]]


@dataclass(frozen=True)
class DeepLearningPrediction:
    label: str
    display_label: str
    risk_level: str
    confidence: float
    confidence_pct: int
    model_version: str
    model_note: str
    architecture: str
    sequence_length: int
    top_classes: list[dict[str, object]]
    attention: list[dict[str, object]]
    features: list[dict[str, object]]

    def as_dict(self) -> dict[str, object]:
        return {
            "label": self.label,
            "display_label": self.display_label,
            "risk_level": self.risk_level,
            "confidence": self.confidence,
            "confidence_pct": self.confidence_pct,
            "model_version": self.model_version,
            "model_note": self.model_note,
            "architecture": self.architecture,
            "sequence_length": self.sequence_length,
            "top_classes": self.top_classes,
            "attention": self.attention,
            "features": self.features,
        }


CLASS_META = {
    "normal": ("정상 생활 루틴", RiskLevel.NORMAL),
    "low_activity": ("활동량 급감", RiskLevel.CAUTION),
    "meal_gap": ("식사/주방 활동 저하", RiskLevel.CAUTION),
    "danger_inactive": ("재실 중 장시간 무활동", RiskLevel.DANGER),
    "away_absence": ("외출/장기부재 패턴", RiskLevel.NORMAL),
    "sensor_issue": ("센서 이상 패턴", RiskLevel.CAUTION),
    "emergency": ("긴급 호출 패턴", RiskLevel.EMERGENCY),
    "night_activity": ("야간 활동 증가", RiskLevel.CAUTION),
}
CLASS_LABELS = tuple(CLASS_META.keys())

FEATURE_NAMES = (
    "motion",
    "kitchen",
    "fridge",
    "bathroom",
    "entrance",
    "emergency",
    "quiet_daytime",
    "meal_window_no_food",
    "long_inactive",
    "night_motion",
    "sensor_issue_flag",
    "away_flag",
    "long_absence_flag",
)

HIDDEN_NAMES = (
    "normal_routine",
    "low_activity",
    "meal_gap",
    "danger_inactive",
    "away_absence",
    "sensor_issue",
    "emergency",
    "night_activity",
)

# Frozen demo weights. The structure follows the AttentionRNN flow:
# x_t -> h_t, attention(h_t), context -> softmax class.
INPUT_WEIGHTS = (
    (1.2, 0.6, 0.6, 0.4, 0.1, -1.4, -0.9, -0.9, -1.3, -0.8, -1.6, -0.6, -0.8),
    (-0.7, -0.2, -0.2, -0.1, -0.1, -0.7, 1.3, 0.4, 0.4, 0.1, -0.5, -0.2, -0.2),
    (-0.1, -1.0, -1.2, 0.0, 0.0, -0.6, 0.2, 1.8, 0.0, 0.0, -0.4, -0.2, -0.2),
    (-0.8, -0.2, -0.2, -0.2, 0.0, -0.5, 0.3, 0.0, 2.2, 0.0, -0.3, -0.4, -0.4),
    (-0.2, 0.0, 0.0, 0.0, 1.2, -0.5, 0.0, 0.0, -0.3, 0.0, -0.4, 1.8, 2.0),
    (-0.4, -0.4, -0.4, -0.4, -0.2, -0.8, 0.0, 0.0, 0.0, 0.0, 2.8, -0.2, -0.2),
    (-0.6, -0.4, -0.4, -0.4, -0.2, 3.2, 0.0, 0.0, 0.0, 0.0, -0.4, -0.2, -0.2),
    (-0.1, 0.0, 0.0, 0.0, 0.0, -0.5, 0.0, 0.0, 0.1, 2.4, -0.3, -0.2, -0.2),
)
RECURRENT_WEIGHTS = (0.35, 0.55, 0.45, 0.62, 0.58, 0.7, 0.45, 0.5)
HIDDEN_BIASES = (-0.25, -0.2, -0.35, -0.45, -0.35, -0.55, -0.45, -0.5)

ATTENTION_VECTOR = (0.1, 0.75, 0.55, 2.65, 1.45, 1.85, 2.1, 1.7)
ATTENTION_BIAS = -0.1

OUTPUT_WEIGHTS = (
    (2.3, -0.9, -0.7, -1.0, -0.4, -1.0, -1.3, -0.8),
    (-0.8, 2.3, 0.4, 0.4, -0.4, -0.5, -0.8, 0.0),
    (-0.7, 0.2, 2.7, 0.0, -0.4, -0.5, -0.8, 0.0),
    (-1.0, 0.3, 0.0, 3.0, -0.8, -0.5, -0.8, 0.1),
    (-0.4, -0.4, -0.4, -0.7, 2.7, -0.6, -0.9, -0.4),
    (-0.8, -0.5, -0.5, -0.5, -0.5, 3.2, -0.7, -0.4),
    (-1.0, -0.8, -0.8, -0.8, -0.8, -0.7, 3.5, -0.7),
    (-0.7, 0.0, 0.0, 0.1, -0.4, -0.4, -0.7, 3.0),
)
OUTPUT_BIASES = (0.25, -0.1, -0.12, -0.15, -0.1, -0.12, -0.15, -0.12)


def predict_adl_pattern(elder, presence_status: str, summary: SummaryLike) -> DeepLearningPrediction:
    sequence = inject_presence_flags(summary.sequence_steps, presence_status)
    hidden_states = run_rnn(sequence)
    attention_weights = calculate_attention(sequence, hidden_states)
    context = weighted_context(hidden_states, attention_weights)
    logits = [
        dot(weights, context) + bias
        for weights, bias in zip(OUTPUT_WEIGHTS, OUTPUT_BIASES)
    ]
    logits = calibrate_logits(logits, sequence, presence_status)
    probabilities = softmax(logits)
    ranked = sorted(zip(CLASS_LABELS, probabilities), key=lambda item: item[1], reverse=True)
    label, confidence = ranked[0]
    display_label, risk_level = CLASS_META[label]

    return DeepLearningPrediction(
        label=label,
        display_label=display_label,
        risk_level=risk_level,
        confidence=confidence,
        confidence_pct=round(confidence * 100),
        model_version=MODEL_VERSION,
        model_note=MODEL_NOTE,
        architecture=ARCHITECTURE,
        sequence_length=len(sequence),
        top_classes=[
            {
                "label": class_label,
                "display_label": CLASS_META[class_label][0],
                "probability": round(probability, 4),
                "probability_pct": round(probability * 100),
            }
            for class_label, probability in ranked[:4]
        ],
        attention=build_attention_trace(sequence, attention_weights, hidden_states),
        features=[
            {"name": name, "value": round(value, 3)}
            for name, value in zip(HIDDEN_NAMES, context)
        ],
    )


def inject_presence_flags(sequence_steps: list[dict[str, object]], presence_status: str) -> list[dict[str, object]]:
    sequence: list[dict[str, object]] = []
    for step in sequence_steps:
        feature_map = dict(step.get("features", {}))
        feature_map["sensor_issue_flag"] = 1.0 if presence_status == PresenceStatus.SENSOR_ISSUE else 0.0
        feature_map["away_flag"] = 1.0 if presence_status == PresenceStatus.AWAY else 0.0
        feature_map["long_absence_flag"] = 1.0 if presence_status == PresenceStatus.LONG_ABSENCE else 0.0
        if presence_status in {
            PresenceStatus.AWAY,
            PresenceStatus.LONG_ABSENCE,
            PresenceStatus.SENSOR_ISSUE,
        }:
            feature_map["quiet_daytime"] = 0.0
            feature_map["meal_window_no_food"] = 0.0
            feature_map["long_inactive"] = 0.0
        values = tuple(float(feature_map.get(name, 0.0)) for name in FEATURE_NAMES)
        signal = str(step.get("signal", "생활 이벤트"))
        if presence_status == PresenceStatus.SENSOR_ISSUE:
            signal = "센서 통신 이상"
        elif presence_status == PresenceStatus.LONG_ABSENCE:
            signal = "장기부재 지속"
        elif presence_status == PresenceStatus.AWAY:
            signal = "외출 상태 지속"
        sequence.append(
            {
                "label": step.get("label", ""),
                "signal": signal,
                "features": feature_map,
                "values": values,
            }
        )
    if sequence:
        return sequence

    values = tuple(0.0 for _ in FEATURE_NAMES)
    return [{"label": "00:00", "signal": "데이터 없음", "features": {}, "values": values}]


def run_rnn(sequence: list[dict[str, object]]) -> list[tuple[float, ...]]:
    hidden = [0.0 for _ in HIDDEN_NAMES]
    states: list[tuple[float, ...]] = []
    for step in sequence:
        values = step["values"]
        hidden = [
            tanh(dot(weights, values) + recurrence * previous + bias)
            for weights, recurrence, previous, bias in zip(
                INPUT_WEIGHTS,
                RECURRENT_WEIGHTS,
                hidden,
                HIDDEN_BIASES,
            )
        ]
        states.append(tuple(hidden))
    return states


def calculate_attention(sequence: list[dict[str, object]], hidden_states: list[tuple[float, ...]]) -> list[float]:
    scores = []
    for step, state in zip(sequence, hidden_states):
        features = step["features"]
        salient_input_bonus = (
            3.2 * float(features.get("emergency", 0.0))
            + 2.8 * float(features.get("long_inactive", 0.0))
            + 2.0 * float(features.get("sensor_issue_flag", 0.0))
            + 1.7 * float(features.get("night_motion", 0.0))
            + 1.2 * float(features.get("away_flag", 0.0))
            + 1.2 * float(features.get("long_absence_flag", 0.0))
            + 0.55 * float(features.get("meal_window_no_food", 0.0))
        )
        scores.append(dot(ATTENTION_VECTOR, [abs(value) for value in state]) + salient_input_bonus + ATTENTION_BIAS)
    return softmax(scores)


def weighted_context(hidden_states: list[tuple[float, ...]], attention_weights: list[float]) -> tuple[float, ...]:
    context = [0.0 for _ in HIDDEN_NAMES]
    for weight, state in zip(attention_weights, hidden_states):
        for index, value in enumerate(state):
            context[index] += weight * value
    return tuple(context)


def calibrate_logits(logits: list[float], sequence: list[dict[str, object]], presence_status: str) -> list[float]:
    totals = {
        name: sum(float(step["features"].get(name, 0.0)) for step in sequence)
        for name in FEATURE_NAMES
    }
    if presence_status == PresenceStatus.SENSOR_ISSUE:
        logits[CLASS_LABELS.index("sensor_issue")] += 3.0
    if presence_status == PresenceStatus.AWAY or presence_status == PresenceStatus.LONG_ABSENCE:
        logits[CLASS_LABELS.index("away_absence")] += 2.4
    if totals["emergency"] > 0:
        logits[CLASS_LABELS.index("emergency")] += 3.2
    if totals["long_inactive"] > 0:
        logits[CLASS_LABELS.index("danger_inactive")] += 3.0
    if totals["meal_window_no_food"] >= 2:
        logits[CLASS_LABELS.index("meal_gap")] += 1.8
    if totals["night_motion"] >= 2:
        logits[CLASS_LABELS.index("night_activity")] += 2.2
    if totals["quiet_daytime"] >= 2:
        logits[CLASS_LABELS.index("low_activity")] += 1.5
    return logits


def build_attention_trace(
    sequence: list[dict[str, object]],
    attention_weights: list[float],
    hidden_states: list[tuple[float, ...]],
) -> list[dict[str, object]]:
    rows = []
    for step, weight, hidden in zip(sequence, attention_weights, hidden_states):
        hidden_label = HIDDEN_NAMES[max(range(len(hidden)), key=lambda index: abs(hidden[index]))]
        rows.append(
            {
                "label": step["label"],
                "signal": step["signal"],
                "weight": round(weight, 4),
                "weight_pct": round(weight * 100),
                "hidden_focus": hidden_label,
            }
        )
    return sorted(rows, key=lambda row: row["weight"], reverse=True)[:5]


def dot(weights, values) -> float:
    return sum(weight * value for weight, value in zip(weights, values))


def softmax(logits: list[float]) -> list[float]:
    max_logit = max(logits)
    exp_values = [exp(logit - max_logit) for logit in logits]
    total = sum(exp_values)
    return [value / total for value in exp_values]
