> F-08은 `backlog.md`에 US-06·US-07 인수 조건이 있다 (F-04와 다름). 다만 둘 다 **우선순위 '선택'**이고, US-07을 필수로 올릴지는 `PRD.md` 8절에 아직 미정으로 남아 있다. 이 문서는 인수 조건이 있는 부분부터 명세하고, 없는 부분(목록·필터)은 `[제안]`으로 채웠다. 2026-12-03 `stepping-stone` `origin/main`과 대조해, 구현·테스트된 값은 `[제안]` 표시를 뗐다 (`backend/app/drafts.py`, `backend/tests/test_f08_draft_list.py`·`test_us06_submit.py`·`test_us07_cancel.py`·`test_f08_revert.py`).

## 공통 규칙
> `DOC-UPLOAD-API.md` 공통 규칙을 그대로 따른다.

| 항목 | 내용 |
| --- | --- |
| 인증·권한 | `LOGIN-API.md` 명세를 따른다 (서버 `backend/app/auth.py`로 구현됨). 세션이 없을 때 `401 LOGIN_REQUIRED`, 작성 건이 본인 것이 아니면 `403 FORBIDDEN_DRAFT`, 없는 작성 건이면 `404 DRAFT_NOT_FOUND`다 (`LOGIN-API.md` "다른 API의 권한 규칙"). US-06 인수 조건의 '관리자'는 이 서비스에 관리자 역할이 없어(`mvp-scope.md`) 적용하지 않는다 — `PRD.md` 8절 93행에 이미 미정으로 적혀 있음 |
| 상태 이름 | `draft.status`(수정·반려·성공·취소)와 `draft.step`을 그대로 쓴다. 프론트 작업 설명의 '작성완료·검토완료·제출완료' 같은 이름은 `backlog.md`식 이름이라 `status`/`step`과 그대로 안 맞는다 (아래 "아직 정하지 못한 것" 1번) |
| 상태 검사(FIELD-CHECK·VIRTUAL-FORM과 다름) | `FIELD-CHECK-API.md`·`VIRTUAL-FORM-API.md`는 `status`가 `수정`일 때만 허용하지만, 이 문서의 제출·취소는 **여러 `status`에 걸쳐 동작하는 게 설계 의도**다(R10·R12). 그래서 "status가 수정이 아니면 막는다" 같은 일괄 규칙을 넣지 않았고, 각 항목마다 필요한 상태 조건을 따로 적는다 |
| 날짜시간 형식 | 모든 날짜시간 값은 UTC, ISO 8601 + `Z` 접미사 (예: `2026-11-09T12:00:00Z`). `backend/app/db.py`의 SQLite `CURRENT_TIMESTAMP`(UTC)를 그대로 쓰는 값은 응답을 만들 때 `Z`를 붙여 변환한다 (`db.to_iso_z`) |

## 항목 1: 작성 목록 조회 (기능 ID: F-08)

| 항목 | 내용 |
| --- | --- |
| 요청 (경로·방식) | `GET /api/drafts` — `DOC-UPLOAD-API.md` "아직 없는 항목"에 있던 "작성 건 조회"를 여기서 채운다 |
| 입력 | 쿼리: `status`(수정·반려·성공, 생략하면 **`취소`를 뺀 전체**) — `취소`는 필터 값에도 넣지 않는다. 아래 참고 |
| **`취소` 건은 목록에서 아예 뺀다** | `DATA-MODEL.md` "상태값" 표의 `취소` 행(작성 목록에서 숨긴다)과 US-07 1번째 인수 조건("취소되고 작성 건이 작성 목록에 남지 않는다")이 둘 다 "숨긴다"고 적고 있어, `status=취소`로 걸러 볼 방법 자체를 안 둔다. 그래서 `next_action` 표에도 취소에 대응하는 코드가 없다(의도적으로 없음) |
| `status`에 허용 목록(`수정`·`반려`·`성공`) 밖의 값을 보내면 | `취소`든 그 외 아무 값(예: `foo`)이든 `400 STATUS_NOT_ALLOWED`로 거절한다 — 조용히 무시하고 기본 목록을 돌려주면 클라이언트가 자신이 허용 안 된 값을 보냈다는 걸 모르고 넘어갈 수 있다. **구현 시 주의**: FastAPI의 `Literal` 타입으로 이 쿼리를 검증하면 기본 `422` 오류가 `{"detail": [...]}`(배열) 모양으로 나와 공통 규칙의 `{"detail": {"code": ...}}` 모양과 어긋난다. `status: str \| None`으로 받고 허용 목록과 수동으로 대조해 `400 STATUS_NOT_ALLOWED`를 직접 던지는 방식으로 구현한다 |
| 출력 (성공) | `200`. **로그인한 사용자 본인 소유의 작성 건만** 돌려준다 (다른 사용자의 작성 건은 목록에도 안 나온다 — 조회 자체를 막는 `FIELD-CHECK-API.md`의 `403 FORBIDDEN_DRAFT`와 달리, 목록은 애초에 본인 것만 쿼리한다). `drafts` 배열: `id`, `status`, `step`, `reject_reason`, `submitted_at`, `next_action`(아래 표). 순서는 `id` 오름차순(만든 순서) |
| `next_action` 코드 | `step`·`status`로 서버가 계산해서 주는 코드. 문구는 프론트 국제화가 만든다 (R3와 같은 방식): `UPLOAD`(수정+upload), `FIELD_CHECK`(수정+field_check), `PRIOR_INFO`(수정+prior_info), `WRITING`(수정+writing), `REVIEW`(수정+review), `REJECTED`(반려), `SUBMIT`(성공, `submitted_at` 없음), `DONE`(성공, `submitted_at` 있음). `취소`는 목록 자체에 안 나오므로 코드가 없다 |
| 실패 응답 | `401 LOGIN_REQUIRED`. `status`가 허용 목록 밖이면 `400 STATUS_NOT_ALLOWED`(위 참고). 그 외는 없음(빈 배열도 `200`) — 목록 API라 특정 작성 건에 대한 `403`/`404`는 해당 없음 |
| 관련 인수 조건 | 인수 조건 없음(목록·필터는 backlog에 스토리 자체가 없음). F-08 설명(`mvp-assumptions-questions.md` 30행 "내 작성 목록에서 작성 건의 지금 단계와 다음 할 일을 보여 준다")만 근거 |
| 화면이 쓰는 곳 | `DESIGN.md` 내 작성 목록 |

## 항목 2: 제출 완료 처리 (기능 ID: F-08 / 스토리: US-06)

| 항목 | 내용 |
| --- | --- |
| 요청 (경로·방식) | `POST /api/drafts/{draft_id}:submit` |
| 입력 | 없음 |
| 동작 | 사용자가 공식 사이트에서 직접 제출한 뒤 누르는 버튼(R10). `draft.submitted_at`을 지금 시각으로 채운다. **상태(`status`)는 바꾸지 않는다** (R10 "기록으로만 남긴다") |
| 출력 (성공) | `200`. `{"id": .., "status": "성공", "submitted_at": "2026-11-09T12:00:00Z"}` |
| 실패 응답 ("유효하지 않은 신청 건", US-06 인수 조건) | `401 LOGIN_REQUIRED`, `403 FORBIDDEN_DRAFT`, `404 DRAFT_NOT_FOUND`. `status`가 `성공`이 아니면(아직 완성본 최종 확인 전) `409 DRAFT_NOT_READY`. 이미 `submitted_at`이 있으면 `409 ALREADY_SUBMITTED` — US-06 미확정("유효하지 않은 신청 건" 기준이 원래 안 적혀 있어 이 두 가지로 구체화함, 팀 확인 필요) |
| 권한 | 로그인한 본인만. 인수 조건의 '관리자'는 위 공통 규칙대로 적용 안 함 |
| 관련 인수 조건 | US-06 전체 |
| 화면이 쓰는 곳 | `DESIGN.md` 내 작성 목록 ('제출 완료' 버튼) |

## 항목 3: 작성 건 취소 (기능 ID: F-08 / 스토리: US-07)

| 항목 | 내용 |
| --- | --- |
| 요청 (경로·방식) | `POST /api/drafts/{draft_id}:cancel` |
| 입력 | 없음 |
| 동작 | `draft.status`를 `취소`로 바꾼다(R12, 되돌릴 수 없음). `수정`·`반려`·`성공` 어느 상태에서든 호출할 수 있다(R12 "제출 전 모든 상태 → 취소"). DB 트랜잭션 하나로 `status` 변경과 업로드 문서(`document`)·입력 항목(`form_field`) 삭제(T3)를 **먼저 커밋**한다. 입력값·검토 제안·개인정보 감지 결과는 서버에 저장하지 않으므로 지울 것이 없고, 브라우저에 남은 입력값은 화면이 지운다 (`docs/decisions/no-server-storage-user-input.md`). 업로드 파일(`document.file_path`)의 디스크 삭제(`unlink`)는 DB 트랜잭션에 묶을 수 없으므로 **커밋 뒤 별도로 시도**하고, 실패해도 DB를 롤백하지 않고 서버 로그만 남긴다 (`drafts.py` `cancel_draft`) — 파일만 남는 경우가 생길 수 있어 정리(cleanup) 방법은 팀이 정해야 한다. 사전 정보(`prior_info`)는 지우지 않는다(T3, 다른 작성 건이 같이 씀) |
| 출력 (성공) | `200`. `{"id": .., "status": "취소"}` |
| 제출 후에도 취소를 허용한다 (팀 투표로 확정, A안) | 03-rules-states-llm.md 79행·`DATA-MODEL.md` "상태값" 표 `취소` 행(제출 조건 없음, 제출은 R10에 따라 `submitted_at` 기록일 뿐 상태를 안 바꿈) vs `backlog.md` 본문·172행·198행(반복해서 "제출 전" 전제, 제안서 Ⅳ-12 근거)의 충돌에서, 개인정보 보호법 제21조(목적 달성 후 파기)·R8·T3 취지를 따라 **허용 쪽으로 팀이 투표로 정했다.** `submitted_at` 유무와 관계없이 취소를 허용하고, `submitted_at` 값 자체는 "제출했었다"는 기록으로 남기고 지우지 않는다. `backlog.md` US-07의 "제출 전이라면" 문구는 이 결정에 맞춰 팀이 직접 고쳐야 한다(인수 조건이라 Claude가 못 고침, 아래 "아직 정하지 못한 것" 참고) |
| 다만 이 취소의 뜻은 분명히 해야 한다 | 제출은 공식 사이트에서 이미 끝났으므로, 제출 후의 "취소"는 실제 신청 취소가 아니라 "이 서비스에 남은 연습 데이터 삭제"다. 화면 문구에서 이 둘을 구분하지 않으면 사용자가 실제 신청이 취소됐다고 오해할 수 있다 — 화면 문구 설계 시 F-08 프론트 담당이 반영해야 한다 |
| 실패 응답 ("유효하지 않은(이미 삭제되었거나 옳지 않은 참조) 작성 건", US-07 인수 조건) | `401 LOGIN_REQUIRED`, `403 FORBIDDEN_DRAFT`, `404 DRAFT_NOT_FOUND`. 이미 `취소`면 `409 ALREADY_CANCELED` |
| 권한 | 로그인한 본인만 |
| 관련 인수 조건 | US-07 전체 |
| 화면이 쓰는 곳 | `DESIGN.md` 내 작성 목록 ('취소' 버튼) |

## 항목 4: 검토 단계에서 작성 단계로 되돌리기 (기능 ID: F-08 / 스토리: 없음)

> 이 문서를 처음 쓸 때는 없던 API다. `stepping-stone` PR #78(서버)·#83(화면 버튼 연결)으로 먼저 만들어져, 2026-12-03 코드에 맞춰 적는다.

| 항목 | 내용 |
| --- | --- |
| 요청 (경로·방식) | `POST /api/drafts/{draft_id}:revert` |
| 입력 | JSON `{"to": "writing"}`. 되돌릴 곳은 지금 `writing` 하나뿐이다. 작성 → 사전 정보, `성공`(제출 전) → 작성은 R11 연결과 함께 정하려고 열지 않았다 (`drafts.py` `REVERT_TARGETS`) |
| 동작 | `status`=`수정`이고 `step`=`review`인 작성 건만 `step`을 `writing`으로 바꾼다. 서버는 입력값을 갖지 않으므로 단계만 바꾼다. 검토·재분석 횟수(`review_count`·`reanalysis_count`)와 `reviewed_at`은 그대로 둔다 (`reviewed_at`은 검토를 다시 시작할 때 비워진다) |
| 출력 (성공) | `200`. `{"id": .., "status": "수정", "step": "writing", "next_action": "WRITING"}` |
| 실패 응답 | 본문이 JSON이 아니거나 `to`가 문자열이 아니면 `400 INVALID_REVERT_REQUEST`. `401 LOGIN_REQUIRED`, `403 FORBIDDEN_DRAFT`, `404 DRAFT_NOT_FOUND`. `to`가 `writing`이 아니거나, `status`가 `수정`이 아니거나 `step`이 `review`가 아니면 `409 REVERT_NOT_ALLOWED` |
| 검사 순서 | 본문 모양(`400`) → 로그인(`401`) 다음 바로 본문을 보고, 그 뒤 작성 건 존재·소유(`404`·`403`) → 되돌릴 곳·상태(`409`). 그래서 남의 작성 건에 본문을 잘못 보내면 `403`이 아니라 `400`이 난다 (아래 "아직 정하지 못한 것") |
| 바뀌는 상태 | `status`는 `수정` 그대로. `step`만 `review` → `writing` |
| 권한 | 로그인한 본인만 |
| 관련 인수 조건 | 없음 (F-08 스토리에 되돌리기가 없다) |
| 화면이 쓰는 곳 | 내 작성 목록 '작성중' 탭의 검토 단계 카드 '다시 작성하기' 버튼 (`frontend/src/pages/DraftListPage.jsx`) |

### 입력·출력 예시
```
요청:
GET /api/drafts?status=수정

응답(성공): 200
{
  "drafts": [
    {"id": 1, "status": "수정", "step": "field_check", "reject_reason": null, "submitted_at": null, "next_action": "FIELD_CHECK"}
  ]
}

요청:
POST /api/drafts/3:submit

응답(실패 예): 409
{"detail": {"code": "DRAFT_NOT_READY"}}

요청:
POST /api/drafts/4:cancel

응답(성공): 200
{"id": 4, "status": "취소"}

요청:
POST /api/drafts/5:revert
{"to": "writing"}

응답(성공): 200
{"id": 5, "status": "수정", "step": "writing", "next_action": "WRITING"}
```

## 아직 없는 항목
> 다음에 추가한다.
- 작성 건 상세 1건 조회(`GET /api/drafts/{draft_id}`) — 지금은 F-02·F-04 문서가 각자 필요한 조각만(`fields`, `answers`) 돌려준다. 상세 화면에 이 셋을 하나로 합쳐 줄지는 미정
- 상태 변경 이력 API — `DATA-MODEL.md` "모델과 필드" 끝 목록에 "상태 변경 기록은 DB 테이블 없이 서버 로그로 남긴다"고 이미 정해져 있어, 화면에 이력을 보여줄 계획이면 이 결정부터 다시 확인해야 함
- **`성공` → `수정` 되돌림(R11, 사전 정보가 바뀌면)을 트리거하는 API가 이 문서에도 다른 어느 문서에도 없다.** (항목 4의 `:revert`는 `수정` 안에서 `review` → `writing` 단계만 되돌린다) 이 로직은 F-03(`prior_info` 수정) API가 생길 때 같이 만들어야 하는데, 그 API 자체가 아직 없다(`VIRTUAL-FORM-API.md` "아직 없는 항목" 1번). 이미 `submitted_at`이 찍힌 뒤 되돌아가는 경우 `submitted_at`을 지울지 유지할지, 이때 목록의 `next_action`을 어떻게 계산할지(`SUBMIT`으로 돌아가는지, `submitted_at`이 있던 이력을 보여줄지)도 같이 정해야 한다

## 아직 정하지 못한 것
| 항목 | 누가 언제 정하나 |
| --- | --- |
| **`status`/`step` 조합과 프론트 작업 설명의 '작성완료·검토완료·제출완료' 같은 이름이 안 맞는다.** `next_action` 코드로 우회했지만, `PRD.md` 8절의 "backlog 단계 이름을 03 상태에 맞출지" 미정이 먼저 풀려야 화면 필터 설계가 정리된다 | 팀 / 확인 필요 (`PRD.md` 8절에 이미 있는 항목) |
| US-07을 필수로 올릴지 (`PRD.md` 81행 미정) — 선택 기능이라도 이 문서 자체는 먼저 만들어 둠 | 팀 |
| US-06 "유효하지 않은 신청 건" 기준을 `DRAFT_NOT_READY`/`ALREADY_SUBMITTED`(제출 API 중복 호출)로 구체화한 것이 맞는지 — 이 기준대로 구현·테스트됨(`test_us06_submit.py`), 팀 확인만 남음 | 팀 |
| **(투표 완료, A안) `backlog.md` US-07의 "제출 전이라면" 문구를 "제출 여부와 관계없이"로 바꾸는 것만 남음** — 항목 3의 동작은 이미 A안대로 적혀 있다. 인수 조건 문구 수정은 팀이 직접 해야 한다(Claude가 못 고침) | 팀 / `backlog.md` 수정, 병합 전 |
| 제출 후 취소가 "실제 신청 취소"가 아니라 "연습 데이터 삭제"라는 걸 화면 문구로 구분하는 방법 (항목 3 "다만 이 취소의 뜻은 분명히 해야 한다") | 화면(F-08 프론트) 담당 / 구현 전 |
| 상태 변경 기록을 서버 로그로만 남기는 지금 결정(`DATA-MODEL.md` "모델과 필드" 끝 목록)을 F-08 "이력 관리" 요구와 함께 다시 볼지 | 팀 (PM) |
| 항목 4 `:revert`가 본문 모양(`400 INVALID_REVERT_REQUEST`)을 작성 건 소유 확인보다 먼저 본다. 남의 작성 건이라도 본문이 틀리면 `403`이 아니라 `400`. `review:request`는 소유를 먼저 보고 본문(`INVALID_REVIEW_REQUEST`)을 나중에 보므로 순서가 다르다. 맞출지 | 서버 담당 / 확인 필요 |
| `writing → review`, `review → 성공`, `성공 → 수정`(R11) 등 단계 전이 담당을 `VIRTUAL-FORM-API.md` "아직 없는 항목"에 모아 적었다 — 이 문서(F-08)의 목록·상태 표시도 그 결정에 영향을 받는다 | 팀(PM) / `VIRTUAL-FORM-API.md`와 같이 정리 |
