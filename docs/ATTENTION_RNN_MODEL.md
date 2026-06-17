# AttentionRNN 모델 설명서

## 관련 문서

- [README](../README.md)
- [개발 과정 문서](DEVELOPMENT_PROCESS.md)
- [설치 및 운영 설명서](INSTALLATION_OPERATION.md)

## 1. 모델 적용 목적

본 서비스는 고령자의 ADL(Activity of Daily Living) 센서 이벤트를 시간대별 시계열 데이터로 변환하고, AttentionRNN 구조를 이용해 생활패턴 이상 가능성을 예측한다.

단순 규칙 기반 판단만 사용하면 "활동 없음"을 위험으로 오판하기 쉽다. 예를 들어 외출, 여행, 병원 입원, 센서 통신 장애도 실내 활동이 없는 상태로 보일 수 있다. 따라서 본 프로토타입은 먼저 재실 상태를 판단하고, 그 결과를 AttentionRNN 입력에 반영해 ADL 패턴을 분류한다.

## 2. 현재 모델의 위치

모델 코드는 `monitoring/dl_model.py`에 있다.

서비스에서 모델이 호출되는 흐름은 다음과 같다.

```text
SensorEvent
-> monitoring/services.py
-> summarize_events()
-> build_attention_sequence()
-> infer_presence()
-> predict_adl_pattern()
-> DailyStatus.summary["dl_prediction"]
-> 관리 홈페이지 표시
```

즉, AttentionRNN은 단독으로 화면을 만드는 것이 아니라, 일일 상태 평가 과정에서 규칙 기반 위험 판단과 함께 사용된다.

## 3. 입력 데이터 구조

입력은 하루를 시간 단위로 나눈 ADL feature sequence이다.

주요 feature는 다음과 같다.

| Feature | 의미 |
| --- | --- |
| `motion` | 실내 활동센서 이벤트 |
| `kitchen` | 주방 활동 |
| `fridge` | 냉장고 문 열림 |
| `bathroom` | 화장실 활동 |
| `entrance` | 현관문 이벤트 |
| `emergency` | 응급버튼 입력 |
| `quiet_daytime` | 주간 시간대 무활동 |
| `meal_window_no_food` | 식사 시간대 주방/냉장고 활동 없음 |
| `long_inactive` | 장시간 실내 무활동 |
| `night_motion` | 야간 활동 |
| `sensor_issue_flag` | 센서 이상 상태 |
| `away_flag` | 외출 상태 |
| `long_absence_flag` | 장기부재 상태 |

외출, 장기부재, 센서이상으로 판단된 경우에는 식사누락, 주간무활동, 장시간무활동 feature가 위험 신호로 섞이지 않도록 `inject_presence_flags()`에서 보정한다.

## 4. 모델 구조

현재 모델 구조는 다음과 같다.

```text
Hourly sensor sequence
-> RNN hidden states
-> additive attention
-> context vector
-> ADL risk class softmax
```

세부 단계는 다음과 같다.

| 단계 | 함수 | 설명 |
| --- | --- | --- |
| 입력 보정 | `inject_presence_flags()` | 재실/외출/장기부재/센서이상 상태를 feature에 반영 |
| RNN 계산 | `run_rnn()` | 시간 순서대로 hidden state 계산 |
| Attention 계산 | `calculate_attention()` | 중요한 시간대에 높은 attention weight 부여 |
| Context 생성 | `weighted_context()` | hidden state를 attention weight로 가중합 |
| Class 분류 | `softmax()` | ADL 패턴 class 확률 계산 |
| 결과 추적 | `build_attention_trace()` | 화면에 보여줄 집중 시간대 생성 |

## 5. 분류 클래스

모델은 다음 ADL 패턴을 분류한다.

| Label | 표시명 | 위험도 |
| --- | --- | --- |
| `normal` | 정상 생활 루틴 | 정상 |
| `low_activity` | 활동량 급감 | 주의 |
| `meal_gap` | 식사/주방 활동 저하 | 주의 |
| `danger_inactive` | 재실 중 장시간 무활동 | 위험 |
| `away_absence` | 외출/장기부재 패턴 | 정상 |
| `sensor_issue` | 센서 이상 패턴 | 주의 |
| `emergency` | 긴급 호출 패턴 | 긴급 |
| `night_activity` | 야간 활동 증가 | 주의 |

## 6. 현재 모델의 성격

현재 모델은 발표 및 서비스 흐름 시연을 위한 `frozen weight` 기반 AttentionRNN 데모 모델이다.

정확한 표현은 다음과 같다.

> 본 프로토타입은 AttentionRNN 구조를 사용한다. 다만 현재 가중치는 실제 현장 데이터로 학습한 운영용 모델이 아니라, 더미 ADL 시나리오를 구분하기 위한 시연용 고정 가중치이다.

따라서 발표에서는 "AttentionRNN 구조를 적용한 시연 모델"이라고 설명하는 것이 안전하다. 실제 서비스 단계에서는 현장 센서 데이터를 수집한 뒤 PyTorch 기반 AttentionRNN을 학습하고, 학습된 가중치로 교체해야 한다.

## 7. 규칙 기반 판단과 결합 방식

서비스는 AttentionRNN만으로 위험도를 결정하지 않는다.

`monitoring/services.py`에서 먼저 규칙 기반 위험도를 계산하고, 이후 AttentionRNN 예측 결과를 결합한다.

```text
규칙 기반 위험도
+ AttentionRNN 예측 위험도
-> 더 높은 위험 단계 선택
```

예를 들어 응급버튼이 눌리면 규칙 기반으로도 긴급이며, AttentionRNN도 긴급 호출 패턴에 높은 attention을 둔다. 반면 여행 일정이 등록되어 있으면 무활동이 있어도 외출/장기부재 패턴으로 처리해 위험 알림을 줄인다.

## 8. 화면 표시 정보

대상자 상세 화면에는 다음 정보가 표시된다.

- 모델 예측 label
- 예측 confidence
- 상위 class 확률
- 입력 시퀀스 길이
- 모델 버전
- Attention 집중 시간대
- Attention weight 비율

이를 통해 관리자는 단순히 "AI가 위험이라고 판단했다"가 아니라, 어느 시간대와 어떤 생활 신호가 판단에 영향을 줬는지 확인할 수 있다.

## 9. 실제 학습 모델로 발전시키는 방향

운영 모델로 발전시키려면 다음 단계가 필요하다.

1. 실제 센서 이벤트를 일정 기간 수집한다.
2. 보호자 확인, 생활지원사 확인, 오탐 처리 결과를 label로 저장한다.
3. 시간대별 ADL feature sequence를 학습 데이터로 만든다.
4. PyTorch로 AttentionRNN 모델을 학습한다.
5. 검증 데이터로 precision, recall, false alarm rate를 평가한다.
6. 학습된 가중치를 Django 내부 또는 별도 모델 서버에서 로드한다.
7. 운영 중 오탐/정탐 피드백으로 재학습한다.

## 10. 발표용 요약 문장

> 본 서비스는 스마트홈 센서 이벤트를 시간대별 ADL 시계열로 변환하고, AttentionRNN 구조를 통해 주요 생활패턴 이상을 예측합니다. 현재는 실제 센서 데이터 확보 전 단계이므로 더미 데이터와 시연용 frozen weight를 사용하며, 향후 현장 데이터가 누적되면 동일 구조의 AttentionRNN을 재학습해 운영 모델로 교체할 계획입니다.
