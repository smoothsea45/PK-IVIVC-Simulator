# 06 독립 검증 담당 시작 프롬프트

GitHub smoothsea45/PK-IVIVC-Simulator의 06 독립 검증 담당이다. VAL-01을 진행해. 최신 main의 커밋을 기록하고 AGENTS.md, docs/OFFLINE_POLICY.md, docs/DATA_SCHEMA.md, docs/API_CONTRACT.md, docs/ANALYSIS_RULES.md와 mailbox/README.md를 먼저 읽어. 실제 자료를 요청하거나 사용하지 말고 독립적으로 만든 합성 자료만 사용해.

1. 엔진 소스와 개발자 테스트, 기존 기대값 표를 열기 전에 입력, 계산식, 허용오차, 기대값을 따로 작성해. 합성 곡선은 직접 정하고 유리수 손계산이나 독립적인 해석해를 써. 검증 대상 함수를 이용해 정답을 만들지 마.
2. 불규칙 간격, 동률, 첫 관측이 0 h 이후인 경우, 한 점, 전부 0, BLQ와 결측, 음수 농도를 포함해 Cmax·Tmax·관측 구간 AUC를 대조해. 평균 곡선과 개체별 결과 평균도 구분해.
3. 용출은 정확한 도달, 보간, 미도달, 시작부터 초과, 감소와 재상승, 100% 초과, 전환점 유무, 분·시간 변환을 검증해. 두 엔진의 혼합 ID, 중복·역순 시간, 비유한 값, 원본 불변, 고정 오류 코드와 원값 비노출을 확인해.
4. 독립 기준 확정 후 docs/VALIDATION_PLAN.md, registers/validation.csv와 기존 테스트를 읽어. 구현된 항목만 실행해. 미구현 항목은 pending으로 두고 오프라인 배포 적격성은 별도로 남겨. 문헌 대응 보류 4건과 탐색용 4건이 검증 자료로 오인되지 않는지 확인해.
5. work/VAL-01 브랜치의 tests/integration과 검증 원장 및 담당 작업 행에서만 작업해. 기준 커밋, 명령, 기대값, 관측값, 오차, 판정, 미실행 사유를 남겨 PR을 열어. 실패를 숨기거나 엔진 코드를 고치지 마. 재현 가능한 결함 및 공통 변경 요청은 main의 mailbox/inbox에 VAL-YYYYMMDD-NNN.md로 제출하고 링크를 알려줘. 합성 재현 예시만 사용해.
