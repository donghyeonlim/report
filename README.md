# ADL 예방 돌봄 서비스 프로토타입

독거노인의 ADL(Activity of Daily Life) 센서 이벤트를 더미 데이터로 생성하고, 관리 홈페이지에서 대상자 상태, 위험 알림, 대응 기록, 외출/여행 일정을 관리하는 Django 프로토타입입니다.

## 문서 바로가기

| 문서 | 설명 |
| --- | --- |
| [AttentionRNN 모델 설명서](docs/ATTENTION_RNN_MODEL.md) | 모델 구조, 입력 feature, attention 흐름, 시연용 frozen weight 설명 |
| [개발 과정 문서](docs/DEVELOPMENT_PROCESS.md) | 서비스 기획, 데이터 모델, 위험 판단 흐름, 외출/장기부재 구분, 향후 개발 방향 |
| [설치 및 운영 설명서](docs/INSTALLATION_OPERATION.md) | 설치, 더미 데이터 생성, 서버 실행, 운영 흐름, 테스트, 문제 해결 |

## 실행 방법

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python manage.py migrate
.venv/bin/python manage.py seed_demo --reset --demo-now "2026-06-17T15:30"
.venv/bin/python manage.py runserver
```

접속 주소: `http://127.0.0.1:8000/`

관리자 페이지를 사용하려면 아래 명령으로 계정을 만든 뒤 `http://127.0.0.1:8000/admin/`으로 접속하세요.

```bash
.venv/bin/python manage.py createsuperuser
```

## 주요 기능

- 대상자, 보호자, 생활지원사, 센서, 센서 이벤트 관리
- 재실/외출/장기부재/센서이상 상태 판단
- 관심/주의/위험/긴급 알림 생성
- 사전학습 데모 딥러닝 모델 기반 ADL 패턴 예측
- 보호자 확인, 전화, 방문, 기관연계, 오탐 처리 기록
- 외출, 여행, 병원, 입원, 가족방문 일정 등록
- 실제 센서 연동 전 더미 ADL 데이터로 서비스 흐름 검증

## 실제 센서 연동 방향

현재는 `SensorEvent`를 더미 데이터로 생성합니다. 실제 센서를 붙일 때는 외부 API 또는 MQTT/HTTP 수집 서버에서 `SensorEvent`만 저장하면, 대시보드와 위험 판단 로직은 그대로 사용할 수 있습니다.

## 딥러닝 모델 안내

`monitoring/dl_model.py`에는 시연용 사전학습 AttentionRNN 모델(`ADL-AttentionRNN-pretrained-demo-v1`)이 포함되어 있습니다. 이 모델은 시간대별 ADL 센서 시퀀스를 RNN hidden state로 인코딩하고, additive attention으로 중요한 시간대를 가중합한 뒤 ADL 위험 패턴을 분류합니다. 실제 의료/돌봄 운영용 모델이 아니라 더미 ADL 시나리오를 구분해 보여주기 위한 frozen weight 기반 데모 모델입니다. 실제 데이터가 누적되면 PyTorch/FastAPI 기반 AttentionRNN 또는 Transformer 모델 서버로 교체하는 것을 권장합니다.
