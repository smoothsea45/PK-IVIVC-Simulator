# Python 인터페이스 초안 v0.1

한 번에 한 profile_id의 행 목록을 전달한다. 열은 DATA_SCHEMA.md를 따른다. 원본 변경 없이 결과를 반환한다.

| 호출 | 초기 metrics 키와 단위 |
|---|---|
| pk.analyze(rows, method="linear") | cmax_ng_ml, tmax_h, auc_first_last_ng_h_ml |
| dissolution.analyze(rows, targets_pct=(50,)) | t50_h 등 목표별 최초 도달 시간 |
| ivivc.rank(pairs, pk_metric, dissolution_metric) | 대응 확인 후 제제별 순위와 유효 쌍 수 |

반환 공통 키는 schema_version, profile_id(순위는 pair_ids), metrics, warnings, settings다. 지표 미산출은 null과 사유를 남긴다. 입력 위반은 ValueError에 행 번호와 필드를 포함한다.

초기 NCA는 관측 구간 선형 사다리꼴과 최초 최고점만 사용한다. BLQ·결측 처리 정책 미지정 시 해당 곡선의 AUC는 보류한다. 목표 도달 시간은 인접 관측점 선형 보간으로 구한다. 정확한 관측값은 그 시점을 사용한다. 시작부터 목표 초과 또는 미도달이면 외삽하지 않는다. 단계 경계에서 임의로 시간이나 누적량을 초기화하지 않는다.
