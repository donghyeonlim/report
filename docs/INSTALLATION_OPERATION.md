# ADL 예방 돌봄 서비스 설치 및 운영 설명서

## 관련 문서

- [README](../README.md)
- [AttentionRNN 모델 설명서](ATTENTION_RNN_MODEL.md)
- [개발 과정 문서](DEVELOPMENT_PROCESS.md)

## 1. 문서 목적

이 문서는 ADL 예방 돌봄 Django 프로토타입을 로컬 환경에서 설치, 실행, 시연, 점검하는 방법을 정리한 운영 설명서이다.

현재 프로젝트는 실제 운영 배포보다는 프로토타입 시연과 기능 검증에 초점을 둔다. 따라서 기본 데이터베이스는 SQLite를 사용하며, 실제 서비스 배포 전에는 보안 설정과 운영 데이터베이스 전환이 필요하다.

## 2. 실행 환경

| 항목 | 권장값 |
| --- | --- |
| Python | 3.10 이상 권장 |
| Web Framework | Django 4.2 계열 |
| Database | SQLite, 프로토타입 기준 |
| Browser | Chrome, Edge, Safari 최신 버전 |

현재 의존성은 `requirements.txt`에 정의되어 있다.

```text
Django>=4.2,<5.0
```

## 3. 최초 설치 절차

프로젝트 루트에서 아래 명령을 실행한다.

```bash
cd /Users/limdonghyeon/Desktop/test
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python manage.py migrate
```

이미 `.venv`와 `db.sqlite3`가 있는 경우에는 가상환경 생성과 마이그레이션을 생략할 수 있다. 새 PC나 새 폴더에서 실행한다면 위 절차를 그대로 진행하는 것이 안전하다.

## 4. 더미 데이터 생성

시연용 데이터를 생성하려면 아래 명령을 사용한다.

```bash
.venv/bin/python manage.py seed_demo --reset --demo-now "2026-06-17T15:30"
```

옵션 설명은 다음과 같다.

| 옵션 | 설명 |
| --- | --- |
| `--reset` | 기존 대상자, 센서, 이벤트, 알림, 대응 기록을 삭제하고 새로 생성 |
| `--demo-now` | 더미 데이터와 위험 평가의 기준시각 지정 |

`--demo-now`를 사용하는 이유는 시연 결과를 고정하기 위해서다. 기준시각 없이 실행하면 현재 시간이 오전인지 오후인지에 따라 아직 발생하지 않은 이벤트가 빠질 수 있다.

## 5. 서버 실행

개발 서버는 다음 명령으로 실행한다.

```bash
.venv/bin/python manage.py runserver
```

브라우저에서 아래 주소로 접속한다.

```text
http://127.0.0.1:8000/
```

## 6. 주요 화면

| 화면 | 주소 |
| --- | --- |
| 대시보드 | `http://127.0.0.1:8000/` |
| 대상자 목록 | `http://127.0.0.1:8000/elders/` |
| 알림 관리 | `http://127.0.0.1:8000/alerts/` |
| Django 관리자 | `http://127.0.0.1:8000/admin/` |

## 7. 관리자 계정 생성

Django 관리자 페이지를 사용하려면 관리자 계정을 생성한다.

```bash
.venv/bin/python manage.py createsuperuser
```

생성 후 아래 주소로 접속한다.

```text
http://127.0.0.1:8000/admin/
```

## 8. 일일 위험도 재평가

이미 생성된 데이터에 대해 위험도를 다시 계산하려면 `evaluate_risks` 명령을 사용한다.

```bash
.venv/bin/python manage.py evaluate_risks
```

특정 날짜와 기준시각으로 평가하려면 다음처럼 실행한다.

```bash
.venv/bin/python manage.py evaluate_risks --date 2026-06-17 --as-of "2026-06-17T15:30"
```

`--as-of`는 일정, 센서 이상, 외출 지속시간 판단에 사용되는 기준시각이다.

## 9. 기본 운영 흐름

1. 대시보드에서 미처리 알림 수와 위험/긴급 건수를 확인한다.
2. 위험 또는 긴급 알림이 있으면 알림 관리 화면으로 이동한다.
3. 알림 상세 내용을 보고 보호자 확인, 전화 확인, 방문 확인, 기관연계 여부를 판단한다.
4. 처리 상태를 `확인중`, `해결`, `기관연계`, `오탐` 중 하나로 기록한다.
5. 대상자 상세 화면에서 센서 상태, 최근 이벤트, AttentionRNN 예측, 판단 사유를 확인한다.
6. 외출, 여행, 병원/입원 일정이 확인되면 대상자 상세 화면에서 일정을 등록한다.

## 10. 위험 단계별 대응 기준

| 단계 | 시스템 판단 예시 | 권장 대응 |
| --- | --- | --- |
| 정상 | 평소 생활 패턴 범위 | 알림 없음 |
| 관심 | 활동량 30% 이상 감소 | 다음 날까지 추이 관찰 |
| 주의 | 냉장고 미사용, 주방 활동 감소, 센서 이상 | 보호자 또는 담당자 확인 |
| 위험 | 재실 추정 상태에서 장시간 무활동 | 보호자 알림 후 생활지원사 전화/방문 확인 |
| 긴급 | 응급버튼 입력 | 즉시 보호자 통화, 필요 시 119 또는 응급안전안심서비스 연계 |

외출 또는 장기부재로 판단된 경우에는 실내 무활동을 위험으로 보지 않는다. 센서 이상은 사람 위험과 분리해 장비 점검 대상으로 처리한다.

## 11. 테스트 및 상태 점검

개발 또는 시연 전에는 아래 명령으로 상태를 확인한다.

```bash
.venv/bin/python manage.py check
.venv/bin/python manage.py test
PYTHONPYCACHEPREFIX=/private/tmp/codex_pycache_compile .venv/bin/python -m compileall care_service monitoring manage.py
```

정상이라면 다음 조건을 만족해야 한다.

- `manage.py check`에서 시스템 오류가 없어야 한다.
- `manage.py test`에서 모든 테스트가 통과해야 한다.
- `compileall`에서 Python 문법 오류가 없어야 한다.

## 12. 자주 발생하는 문제

### 서버 실행 시 모듈을 찾을 수 없음

가상환경이 활성화되지 않았거나 의존성이 설치되지 않은 상태일 수 있다.

```bash
.venv/bin/python -m pip install -r requirements.txt
```

### 테이블이 없다는 오류

마이그레이션이 적용되지 않은 상태일 수 있다.

```bash
.venv/bin/python manage.py migrate
```

### 대시보드에 데이터가 없음

더미 데이터가 생성되지 않았을 수 있다.

```bash
.venv/bin/python manage.py seed_demo --reset --demo-now "2026-06-17T15:30"
```

## 13. 실제 운영 전 필수 보완사항

- `DEBUG=False` 설정
- `SECRET_KEY` 환경변수 분리
- `ALLOWED_HOSTS` 운영 도메인 설정
- SQLite 대신 PostgreSQL 등 운영 DB 사용
- 관리자 및 대시보드 로그인 권한 적용
- 개인정보 접근 통제 및 접속 로그 관리
- HTTPS 적용
- 센서 이벤트 수집 API 인증
- 알림 발송 채널 연동
- 백업 및 장애 복구 정책 수립
- 실제 학습 데이터 기반 AttentionRNN 모델 교체

## 14. 시연 추천 순서

1. `seed_demo --reset --demo-now "2026-06-17T15:30"`로 데이터를 초기화한다.
2. 대시보드에서 전체 위험 현황을 보여준다.
3. 대상자 목록에서 정상, 주의, 위험, 긴급, 외출, 장기부재, 센서이상 케이스를 비교한다.
4. 위험 대상자 상세 화면에서 판단 사유와 AttentionRNN 집중 시간대를 설명한다.
5. 외출 또는 여행 대상자는 무활동이 위험으로 올라가지 않는 점을 설명한다.
6. 알림 관리 화면에서 확인중, 해결, 기관연계, 오탐 처리 흐름을 보여준다.
7. 실제 센서 연동 시 `SensorEvent`만 저장하면 기존 판단 로직이 유지된다는 확장 방향을 설명한다.
