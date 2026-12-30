# 모듈 경계

| 담당 | 경로 | 책임 |
|---|---|---|
| 00 | src/core, docs | 공통 자료형, 단위, 오류, 계약 버전 |
| 01 | registers/sources.csv, profiles.csv, links.csv | 출처와 제제·배치 대응 검토 |
| 02 | src/pk, tests/pk | NCA, 구획 모델, disposition |
| 03 | src/dissolution, tests/dissolution | 누적 용출률 분석, 피팅, pH 전환 |
| 04 | src/ivivc | 대응 확인, 순위, 상관성, 역합성곱 및 합성곱 |
| 05 | src/gui | 결과 표시와 입력, 계산은 공개 API 호출 |
| BE | src/be, tests/be | 개체별 NCA 결과와 설계 정보로 실제 생동성 통계 수행. 가상시험에서 통계 함수 재사용 |
| 06 | tests/integration, registers/validation.csv | 독립 기준값 및 회귀 검증 |

위 경로는 구현 계획이다. PK와 용출은 core만 공유하고 서로를 import하지 않는다. IVIVC가 두 엔진의 결과를 조합한다. 초기 개발은 합성 CSV로 병렬 진행한다.

## 배포 경계

공개 데모와 오프라인 실행본은 별도 빌드로 분리한다. 공개 빌드에는 실자료 입출력 모듈을 포함하지 않는다. 공통 계산 엔진은 네트워크와 파일 I/O 없이 메모리에서 계산한다. [오프라인 처리 지침](OFFLINE_POLICY.md)을 적용한다.

## D13 · 로컬 저장 계층

01이 src/storage와 tests/storage에서 문헌본 literature.db와 명시적 저장용 workspace.db를 분리한다. 05는 01의 조회 계층에서 00의 공통 행을 받아 02·03·04를 호출한다. DB 없는 계산도 지원한다. [분석 모듈 간 합의](ANALYSIS_RULES.md)를 따른다.
