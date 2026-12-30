# Python 인터페이스 초안 v0.1

한 번에 한 profile_id의 행 목록을 전달한다. 열은 DATA_SCHEMA.md를 따른다. 원본 변경 없이 결과를 반환한다.

| 호출 | 초기 metrics 키와 단위 |
|---|---|
| pk.analyze(rows, method="linear") | cmax_ng_ml, tmax_h, auc_first_last_ng_h_ml |
| dissolution.analyze(rows, targets_pct=(50,)) | t50_h 등 목표별 최초 도달 시간 |
| ivivc.rank(pairs, pk_metric, dissolution_metric) | 대응 확인 후 제제별 순위와 유효 쌍 수 |

반환 공통 키는 schema_version, profile_id(순위는 pair_ids), metrics, warnings, settings다. 지표 미산출은 null과 사유를 남긴다. 입력 위반은 ValueError에 행 번호와 필드를 포함한다.

초기 NCA는 관측 구간 선형 사다리꼴과 최초 최고점만 사용한다. BLQ·결측 처리 정책 미지정 시 해당 곡선의 AUC는 보류한다. 목표 도달 시간은 인접 관측점 선형 보간으로 구한다. 정확한 관측값은 그 시점을 사용한다. 시작부터 목표 초과 또는 미도달이면 외삽하지 않는다. 단계 경계에서 임의로 시간이나 누적량을 초기화하지 않는다.

## D15·D18 · 경계값과 사유

첫 데이터 행은 1이다. ValueError에는 row 번호, 고정 필드명, 코드만 넣는다. 원값을 넣지 않는다. warnings는 중복 없는 고정 코드 목록으로, settings.missing_reasons는 미산출 지표 키별 코드 사전으로 반환한다. 위치가 필요한 경고는 settings.warning_details에 row, field, code를 기록한다. CORE-01부터 DIS 경고의 모든 발생 위치를 warning_details에 보존한다. PK의 BLQ와 결측 위치도 같은 형식으로 제공한다. time_h는 항상 시간 단위이며 분 단위 표는 입구에서 한 번만 변환한다.

- 빈 입력은 EMPTY_PROFILE 오류다. 음수 농도는 NEGATIVE_CONCENTRATION 오류로 원자료 확인 전 계산을 중단한다.
- observed 중 최초 최고점을 쓴다. 관측점이 없으면 Cmax와 Tmax는 NO_OBSERVATIONS다. BLQ 또는 missing이 하나라도 있으면 기본 AUC는 BLQ_OR_MISSING이다. 그 외 한 점이면 INSUFFICIENT_POINTS다. 첫 시점 전 외삽은 없다.
- 관측값이 모두 0이면 ALL_OBSERVED_ZERO를 경고하고 최초 최고점을 유지한다. 결측 없이 두 점 이상이면 AUC는 0이다.
- 용출은 DECREASE와 OUT_OF_RANGE 경고에도 원값을 유지한다. 전환점 실측이 없으면 추가량과 잔존량 기준 지표에 NO_TRANSFER_OBSERVATION을 쓴다. 잔존량 기준 경계값 부적합은 INVALID_BASELINE이다.

## D19 · 후속 전달 규격

- 02 → 04는 candidate_id, evidence, time_h, uir_ng_ml_per_mg, dose_basis, f_application, linearity, conditions를 전달한다. 시각과 응답 배열 길이는 같아야 한다. 전신 단위 투여 응답과 경구 상대 응답을 구분한다. F의 반영 위치와 필요 여부를 확인하며 이중 적용을 금지한다.
- 03 → 04는 time_h, dissolved_pct, fdiss(누적 % / 100), delta_f(인접 분율 차), method를 제공한다. n개 경계에 증분 n−1개를 매핑한다. 초기 분율은 별도 보존하며 첫 분율 + 증분합 = 끝 분율이다. 구간 내 분포 가정과 선택 순간속도(h⁻¹)를 구분한다. 용출분율을 전신 흡수분율로 자동 대입하지 않는다.
