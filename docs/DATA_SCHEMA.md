# 입력 규격 v0.1

UTF-8 CSV, 한 행은 한 시점이다. 공통 열은 profile_id, time_h이다. 한 프로파일은 단일 개체, 단일 vessel 또는 하나의 요약 곡선이다. 원본 단위와 변환식을 보존하고 분은 60으로 나눠 시간으로 변환한다.

- PK 열은 concentration_ng_ml, status이다. status는 observed, blq, missing 중 하나다. 비관측값은 숫자를 비워 두며 자동으로 0을 대입하지 않는다.
- 용출 열은 dissolved_pct, stage이다. 최종 누적 백분율만 받는다. 1은 1%다. pH 전환 후에도 시작 시점부터 누적 시간을 유지한다. 단계는 구분용이다. 단일 단계는 single을 쓴다.
- 중복 시간, 음의 시간, 역순, 비유한 수, 단위 미상은 계산 전에 거부한다. 용출률 감소·0~100 이탈은 원값을 유지하고 경고한다. 임의 절단, 평활화, 외삽을 하지 않는다.
- 공개 가능한 문헌 정보만 공개 profiles 원장에 등록한다. 사내 자료를 다루는 원장은 오프라인 전용 경로에 분리한다. 용량의 염/유리형 기준, 종, 식이, 시험 조건, 요약 방식과 배치를 구별한다. 출처가 다른 동일 이름의 제제는 별도 ID를 준다.

## 선택형 PK 메타데이터 · D10

기존 v0.1 CSV와 단일 곡선 API의 필수 열은 그대로 둔다. 추가 정보는 profile_id로 연결한다. 개체와 투여기가 다른 곡선은 별도 profile_id로 관리한다.

| 위치 | 선택 필드 | 원칙 |
|---|---|---|
| 시험과 개체 | study_id, subject_id, sequence | 개체는 시험 내 가명 ID로 구분하고 평균에는 임의 ID를 생성하지 않는다 |
| 투여기 | period, treatment, formulation_id, batch_id | 배정 순서와 실제 처리, 배치 근거를 분리한다 |
| 투여 조건 | dose_mg, dose_basis, food_state, route | 염 기준과 투여 경로를 보존한다. food_state는 fed, fasted 또는 미상이다 |
| 관측 | lloq_ng_ml | 행별 값 우선, 명시된 분석법 기본값만 대체 사용. BLQ 처리와 별개다 |

미상은 빈칸 또는 null로 유지한다. 값이 없는 항목을 추정하지 않는다. 시험 설계가 필요한 분석에서는 필수 정보가 부족한 경우 해당 분석만 보류하고 사유를 표시한다. 공개 원장에는 비공개 자료를 넣지 않는다. [PK 설계](PK_ENGINE.md)의 합성 사례와 기존 v0.1 예시를 함께 검증한다.

## D13~D16 · 선택 메타데이터

- profile_id에 profile_kind(평균 mean, 개체 subject, 개별 vessel), group_id, n, summary_type, original_units, conversion을 연결한다. 평균 이외 요약은 summary로 구분한다. 원장 ID를 유지한다.
- PK는 nominal_time_h, actual_time_h와 time_basis를 보존한다. 선택한 기준만 time_h로 보낸다. 시점별 n과 sd_ng_ml은 해당 관측에 둔다.
- 용출은 vessel_id, condition_id, 검체량과 단위, 전환 목록을 둔다. PK dose_mg와 혼용하지 않는다. stage는 기존 행에 유지한다. 전환 목록은 transfer_h 오름차순이며 단계 시작 시각, 전환 방식, source_id와 위치를 보존한다. 단일 전환도 같은 의미다.
- 대응 근거는 batch_match, formulation_match, dosage_form_consistency, food_state_consistency, hold_reason과 근거별 source_id·위치를 연결한다. 판정은 [D14](ANALYSIS_RULES.md)를 먼저 적용한다. 신규 필드는 기존 CSV에 강제하지 않는다.
