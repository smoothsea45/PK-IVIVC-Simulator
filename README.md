# PK-IVIVC Simulator

> **사내 데이터 입력 금지** · 현재는 오프라인 검증 전이다. 공개 웹 데모는 내장 합성 예시만 지원하도록 설계한다. [사내용 실행 조건과 검증 항목](docs/OFFLINE_POLICY.md)을 확인한다.

탐스로신염산염 서방성 펠렛을 첫 사례로 삼는 범용 연구용 분석 도구. 기본 NCA, 누적 용출률 도달 시간과 공통 입력 검사를 구현했다. 독립 검증과 오프라인 배포 검사는 아직 완료되지 않았다.

[06 독립 검증 시작 프롬프트](docs/VAL_01.md) · 개발 검사는 저장소 루트에서 `python -m pytest -q`로 실행한다.

## 협업

[상향식 우체통](mailbox/README.md) · [새 우편 양식](mailbox/TEMPLATE.md) · [접수 폴더](mailbox/inbox) · [처리 원장](registers/mailbox.csv)

## 새 대화에서 시작하기

smoothsea45/PK-IVIVC-Simulator의 최신 main에서 [개발 지침](AGENTS.md)과 [작업 원장](registers/tasks.csv)을 읽고 담당 ID를 선택한다. 각 대화는 저장소를 직접 확인해야 한다.

| 담당 | 첫 작업 | 기준 문서 |
|---|---|---|
| 00 총괄 | CORE-01 공통 입력 검증 | [구조](docs/ARCHITECTURE.md) · [인터페이스](docs/API_CONTRACT.md) |
| 01 문헌 | LIT-01 동일 배치 근거 조사 | [자료 규격](docs/DATA_SCHEMA.md) |
| 02 PK | PK-01 합성 농도 자료 NCA | [PK 예시](examples/synthetic/pk.csv) |
| 03 용출 | DIS-01 최종 누적 용출률 분석 | [용출 예시](examples/synthetic/dissolution.csv) |
| 06 검증 | VAL-01 독립 기준값 점검 | [검증 계획](docs/VALIDATION_PLAN.md) |

[목표](docs/PROJECT_CHARTER.md) · [로드맵](docs/ROADMAP.md) · [개발 규칙](docs/CODING_STANDARD.md) · [결정 원장](docs/DECISIONS.md) · [원장 안내](registers/README.md)

## 공개 범위

공개 저장소에는 합성 예시와 공개 가능한 문헌 메타데이터만 사용한다. 실제 시험 결과는 저장소 밖에 둔다. 원장과 커밋 이력도 공개되므로 비공개 배치 번호나 사내 파일 경로를 기록하지 않는다.

웹 데모는 아직 배포하지 않았다. 임의 파일, 붙여넣기, 사용자 수치 입력 기능을 포함하지 않는다.

## 다음 개발 작업

[공통 시작 프롬프트](docs/NEXT_TASK.md) · [GUI 비교안](docs/GUI_OPTIONS.md) · [자동 검사 실행 내역](https://github.com/smoothsea45/PK-IVIVC-Simulator/actions/workflows/public-tests.yml)

main 대상 PR과 main 푸시에서 Windows 및 Ubuntu의 Python 3.12로 공개 테스트를 실행한다. 수동 실행도 가능하다. 계산 테스트는 합성 사례를 사용하며 공개 문헌 원장의 구조도 확인한다. 사내 자료와 배포 환경은 검사하지 않는다. 자동 병합은 설정하지 않는다.
