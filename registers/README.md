# 원장 운영

profiles.csv의 dose_mg와 dose_basis는 PK 전용이다. 기존 용출 검체량과 기준은 notes에 보존하며 PK 투여량으로 전용하지 않는다.

이 디렉터리는 공개된다. 사내 자료와 식별자, 파생값, 파일명, 경로를 모든 원장에서 제외한다. 개발 검증 결과에는 합성값만 기록한다. [오프라인 처리 지침](../docs/OFFLINE_POLICY.md)을 따른다.

- tasks.csv에서 ready → active → review → done 순으로 관리한다. 선행조건 미충족은 waiting으로 표시한다. 완료 시 PR 또는 근거를 기록한다.
- sources.csv에 근거 위치별 SRC ID와 표 전사, 그래프 추출, 계산, 가정 여부를 남긴다.
- profiles.csv에서 각 PK 또는 용출 프로파일을 source_id로 연결한다. 미상은 빈칸으로 둔다.
- links.csv에서 대응 수준을 same_batch, same_formulation, unknown, conflict로 구분한다. unknown과 conflict는 분석에서 제외한다. 검증에는 근거를 확인한 same_batch만 사용한다. analysis_role은 exploratory, train, validation 중 선택한다.
- validation.csv에서 pending을 실제 실행 후 pass 또는 fail로 갱신한다. 실제값과 실행 근거를 남긴다. SYN은 합성 자료 전용이다.

실제 문헌·프로파일·대응 원장은 원문 확인 전까지 빈 상태로 유지한다.

- [mailbox.csv](mailbox.csv)는 00 총괄 전용이다. [처리 절차](../mailbox/README.md)에 따라 우편 ID별 상태와 결정 근거를 기록한다.

분석 역할을 정하기 전에 [D14 적격성 판정](../docs/ANALYSIS_RULES.md)을 적용한다. hold는 exploratory보다 우선한다. 미배정은 빈칸으로 유지한다.
