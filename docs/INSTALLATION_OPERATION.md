# ADL 예방 돌봄 서비스 설치 및 운영 설명서

## 1. 설치

```bash
cd /Users/limdonghyeon/Desktop/test
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python manage.py migrate
```

## 2. 더미 데이터 생성

```bash
.venv/bin/python manage.py seed_demo --reset --demo-now "2026-06-17T15:30"
```

`--demo-now`는 시연 결과를 고정하기 위한 기준시각이다.

## 3. 서버 실행

```bash
.venv/bin/python manage.py runserver
```

접속 주소는 `http://127.0.0.1:8000/`이다.

## 4. 주요 화면

| 화면 | 주소 |
| --- | --- |
| 대시보드 | `/` |
| 대상자 목록 | `/elders/` |
| 알림 관리 | `/alerts/` |
| 관리자 | `/admin/` |

## 5. 위험도 재평가

```bash
.venv/bin/python manage.py evaluate_risks --date 2026-06-17 --as-of "2026-06-17T15:30"
```

## 6. 테스트

```bash
.venv/bin/python manage.py check
.venv/bin/python manage.py test
PYTHONPYCACHEPREFIX=/private/tmp/codex_pycache_compile .venv/bin/python -m compileall care_service monitoring manage.py
```

## 7. 운영 전 보완사항

- `DEBUG=False`
- `SECRET_KEY` 환경변수 분리
- 운영 DB 전환
- 로그인/권한 적용
- HTTPS 적용
- 실제 센서 API 인증
- 실제 학습 데이터 기반 모델 교체
