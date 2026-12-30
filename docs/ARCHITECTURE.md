# 모듈 경계

| 담당 | 경로 | 책임 |
|---|---|---|
| 00 | src/core, docs | 공통 자료형, 단위, 오류, 계약 버전 |
| 01 | registers/sources.csv, profiles.csv, links.csv | 출처와 제제·배치 대응 검토 |
| 02 | src/pk, tests/pk | NCA, 구획 모델, disposition |
| 03 | src/dissolution, tests/dissolution | 누적 용출률 분석, 피팅, pH 전환 |
| 04 | src/ivivc | 대응 확인, 순위, 상관성, 역합성곱 및 합성곱 |
| 05 | src/gui | 결과 표시와 입력, 계산은 공개 API 호출 |
| 06 | tests/integration, registers/validation.csv | 독립 기준값 및 회귀 검증 |

위 경로는 구현 계획이다. PK와 용출은 core만 공유하고 서로를 import하지 않는다. IVIVC가 두 엔진의 결과를 조합한다. 초기 개발은 합성 CSV로 병렬 진행한다.
