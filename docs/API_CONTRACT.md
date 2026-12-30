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

## D22 · 확장 NCA (PK-02)

`pk.extended.analyze_extended(rows, method="linear", partial_auc=(), blq_before="strict", blq_between="strict", blq_after="strict", lloq_ng_ml=None)`은 기존 기본 호출을 유지하는 별도 기능이다. method는 linear, log, linear_up_log_down이다. 로그 후보 구간의 0은 선형 대체하고 행 위치를 기록한다. 선형 AUMC는 t*C 사다리꼴, 로그는 해석 적분을 사용한다. tlast_h는 마지막 양의 실측점이다. auc_last_ng_h_ml 및 aumc_last_ng_h2_ml는 0~tlast이며 0시점 부재 시 미산출이다. auc_first_last_ng_h_ml는 첫 행~마지막 행이다. partial_auc_<번호>_ng_h_ml은 지정 구간과 입력 순서를 따른다. 외삽 금지. BLQ는 위치별 strict/zero/half_lloq이며 양의 실측점이 없으면 대체하지 않는다. 행별 LLOQ 우선, 명시 기본값만 사용. 결측 strict 유지. 대체는 적분에 한정하고 실측 Cmax/Tmax와 tlast에 반영하지 않는다. settings의 적분 범위, 정책, 대체 기록 및 계산 방법을 PK-03/GUI에 연결한다. WinNonlin 직접 대조는 미완료다.

## D23 · 실측 용출 (DIS-02)

`dissolution.observed.summarize(rows, *, start_h=None, end_h=None, query_times_h=())`의 metrics는 q_start_pct, q_end_pct, duration_h, auc_pct_h, de_pct, mdt_h, vdt_h2, max_rate_pct_points_per_h, max_rate_midpoint_h, t80_minus_t20_h, t90_minus_t10_h다. 모멘트는 시험 시작 시간축의 관측 구간 중점과 증분 가중값이다. queries는 time_h, dissolved_pct, reason을 제공하고 intervals는 start_h, end_h, midpoint_h, delta_pct_points, rate_pct_points_per_h를 제공한다. 동률 최고 속도는 최초 구간을 사용한다. 구간 밖 외삽 금지.

`transfer_analysis(rows, *, transfer_h=None, remaining_basis=False)`는 transfer_q_pct 및 별도 curve를 반환한다. 경계 미측정은 NO_TRANSFER_OBSERVATION, 잔존량 부적합은 INVALID_BASELINE, 수치 표현 불가는 NUMERIC_RANGE다. `isotonic_view(rows)`는 선택 시 관측/보정값을 함께 반환하며 무절단·동일 가중치다. 기본 실측값을 유지한다.

## D26 · 수치 표현 및 오류

중간 계산이 유한수 표현 범위를 넘으면 NUMERIC_RANGE로 미산출 또는 고정 오류 처리한다. 정상 보간은 스케일 조정으로 오버플로를 회피한다. 원값을 포함하는 숫자 변환 예외의 연쇄를 남기지 않는다. 예외의 프레임이나 locals에는 원자료가 존재할 수 있으므로 디버거, 원격 오류보고, 원값 포함 로그는 금지한다.
