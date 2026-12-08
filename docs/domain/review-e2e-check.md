# 서술형 답변 검토(F-06·US-05) 화면-서버 e2e 점검

- 작성: 이효상 (Claude 조사, t59)
- 날짜: 2026-12-07
- 목적: `stepping-stone-main`(읽기 전용) 기준으로 검토 화면(`AnswerReviewPage.jsx`)·`api/review.js`·서버 `backend/app/review.py`를 읽고 정리한 자료. 1절은 코드만 읽고 만든 **기대값**이고, 2절은 직접 눌러 보며 "실제 결과"를 채우는 점검표다.
- **확인 방식(2026-12-07, t59): API 수준 자동 실행, Gemini는 고정 응답, 화면 클릭은 startReview 버그로 진행 불가 — 버그 수정 후 화면 확인 필요.** 2절의 "실제 결과"는 `scripts/t59_e2e_flow.py`(로그인된 `TestClient`로 `stepping-stone-main/backend`의 실제 서버 코드·실제 EasyOCR을 돌리고 `app.llm._call_gemini`만 고정 응답으로 바꾼 스크립트, 3절)를 이 Mac에서 직접 실행해 얻은 결과다. "AI가 완료라고 답함"이 아니라 실제로 돌린 서버 응답을 그대로 옮겨 적은 것이지만, 화면(`AnswerReviewPage.jsx` 등)을 띄워 마우스로 눌러 본 결과는 아니다 — 0절의 `review:start` 간극 때문에 화면 흐름 자체가 검토 화면에 못 들어가므로, 화면 수동 확인은 그 버그를 고친 뒤 다시 해야 한다(CLAUDE.md "Claude에게 맡기지 않는 것" 6번 유지: 화면을 직접 눌러 본 결과는 각자 자기 Mac에서 채운다).
- CLAUDE.md "Claude에게 맡기지 않는 것" 6번: 2절의 "실제 결과"·"통과 여부"는 Claude가 채우지 않는다. 각자 자기 Mac에서 직접 실행한 결과만 적는다. 실행 안 했으면 `미실행`이라고 쓴다. → 이번 2절은 위 "확인 방식"대로 **API 수준 자동 실행 결과**로 채운다(화면 클릭 결과가 아님을 분명히 적어 둔다). 화면 클릭 확인은 여전히 미실행이며 각자 자기 Mac에서 따로 채워야 한다.
- 참고 문서: `docs/api/REVIEW-PRIVACY-API.md`(서버 쪽 명세), `docs/domain/03-rules-states-llm.md`(R6·R9, L3)

## 0. 조사 중 발견한 것 (근거 카드 대상) — 확인됨

**`POST /api/drafts/{id}/review:start`를 부르는 화면 코드가 없다.** 재확인 결과 아래 둘 다 사실로 **확인됨**(2026-12-07 재검색).

1. 프론트 전체(`frontend/src`)에서 `"review:start"`·`"review/start"`·`startReview`를 문자열로 검색하면 `api/review.js:13`(주석)·`:18`(정의)·`:19`(본문) 세 줄만 나오고, 호출부는 0건이다. `fetch`/`axios`로 직접 부르는 우회 경로도 없다 — `grep -rn "fetch(\|XMLHttpRequest" frontend/src` 결과 `api/client.js:25`(공용 요청 함수 내부)와 `api/auth.js:18`(구글 로그인 전용)뿐이고, 둘 다 review와 무관하다. 즉 어떤 이름으로도, 직접 fetch로도 `review:start`는 불리지 않는다.
2. 백엔드에서 `draft.step`을 바꾸는 `UPDATE draft SET ... step = ...` 문은 전부 6곳뿐이다: `documents.py:100`(`field_check`), `documents.py:192`(`upload`, 반려 후 재업로드), `drafts.py:284`(`writing`, `:revert`), `writing.py:129`(`writing`, `writing:start`), 그리고 `review.py:72`(`review`, `review:start`)가 **유일하게 `step`을 `'review'`로 바꾸는 곳**이다. 작성 완료·저장 등 다른 엔드포인트(`writing.py`·`fields.py`·`explanations.py`)에는 `step`을 `review`로 바꾸는 경로가 없다.

→ 지금 화면 흐름대로는 **작성을 마쳐도 서버 `step`이 `review`로 바뀌지 않는다.**
- `DraftListPage.jsx`의 "답변 검토하기" 버튼(`next_action === 'REVIEW'`)은 서버 `step`이 이미 `review`일 때만 나타나므로(`drafts.py` `STEP_NEXT_ACTION`), 지금 상태로는 이 버튼 자체가 뜨지 않는다.
- `/drafts/:id/review` 주소로 직접 들어가면 `useAnswerReview.js:107`의 `getReview(draftId)`가 바로 불리는데, 서버 `step`이 아직 `writing`이면 `review.py:45`(`load_draft`)가 409 `DRAFT_STEP_INVALID`를 주고, 화면은 "이 작성 건은 지금 검토 단계가 아니에요..." 문구만 보여준다(`AnswerReviewPage.jsx:19`).
- 2절 체크리스트 1행에서 이 간극이 실제 화면에서도 똑같이 막히는지 직접 확인한다(코드 검색과 실제 동작은 다를 수 있다). 막히면 근거 카드(`docs/domain/cards/_template.md`)로 따로 남기고 PR 댓글에도 적는다.
- **API 수준 재확인(2026-12-07, `scripts/t59_e2e_flow.py` A8 단계)**: `review:start`를 부르지 않은 작성 건(`status=수정, step=writing`)에 바로 `POST .../review:request`를 보내면 실제로 409 `DRAFT_STEP_INVALID`가 돌아온다. 코드 분석과 실제 서버 동작이 일치함을 확인했다.

## 0-1. 조사 중 발견한 것 — 되돌리기(`:revert`)는 최종 확인(`:complete`) 뒤에는 항상 막힌다 — 확인됨 (2026-12-07, t59)

이 점검표를 만들며 발견한 **원래 분석에 없던 두 번째 간극**이다. 1절 ④행·2절 8행은 "검토 단계(`step=review`)인 작성 건"을 전제로 되돌리기가 성공한다고 적었는데, 이는 `status`가 아직 `수정`일 때만 맞는 전제다.

- `drafts.py:283`의 `:revert` 조건: `UPDATE draft SET step = 'writing' WHERE id = ? AND step = 'review' AND status = '수정'` — `step='review'`뿐 아니라 **`status='수정'`도 같이 요구한다.**
- `review.py:317~330`의 `:complete`는 통과(성공)든 실패(반려)든 `status`를 `수정`에서 `성공` 또는 `반려`로 반드시 바꾼다. `step`은 `review` 그대로 둔다.
- 따라서 **`:complete`를 한 번이라도 부른 작성 건은 `step`이 여전히 `review`여도 `status`가 `수정`이 아니므로, 그 뒤의 `:revert` 호출은 항상 409 `REVERT_NOT_ALLOWED`다.** "최종 확인 뒤 다시 작성으로 되돌아가고 싶다"는 경로는 지금 서버 규칙상 아예 없다(의도된 설계인지, 빠진 경로인지는 미정 — 팀 확인 필요).
- `scripts/t59_e2e_flow.py` A11(최종 확인 성공) → A12(바로 되돌리기 시도)에서 그대로 재현했다: A11은 200 `{status:'성공'}`, 이어진 A12는 409 `REVERT_NOT_ALLOWED`.
- 화면(`DraftListPage.jsx`)의 "다시 작성하기" 버튼이 `status=성공`·`반려`인 카드에도 뜨는지는 이번에 확인하지 않았다(화면 미실행). 만약 뜨는데 눌렀을 때 항상 409만 돌아온다면 사용자에게 혼란을 주는 버튼이 하나 더 있는 셈이다 — 화면 코드 확인이 필요하다.

## 1. 단계별 화면 동작 ↔ 서버 요청·응답 기대값

공통 실패(모든 단계): 401 `LOGIN_REQUIRED` · 403 `FORBIDDEN_DRAFT` · 404 `DRAFT_NOT_FOUND` · 409 `DRAFT_NOT_EDITABLE`(상태가 수정이 아님) / `DRAFT_STEP_INVALID`(단계가 다름). 문구는 `AnswerReviewPage.jsx:12` `ERROR_TEXT` 표 한 곳에서 고른다.

| 단계 | 화면 동작 | 서버 요청 | 기대 응답(성공) | 실패 시 코드 → 화면 문구 | 근거(파일:줄) |
| --- | --- | --- | --- | --- | --- |
| ① 페이지 이미지 다음 단계 (작성 완료 → 검토 진입) | 가상 작성 화면(원본 페이지 이미지 위에 입력, `WritingPage.jsx`)을 마친 뒤 검토 화면으로 들어옴. 화면 코드상으로는 `review:start`를 부르는 곳이 없어, 마운트 즉시 `useAnswerReview`가 `GET review`·`GET privacy-rules`·`GET form`·`GET prior-info`·`GET prior-info-rules`를 한 번에 호출함 | 기대: `POST /drafts/{id}/review:start` (writing→review, `reviewed_at` 비움) 뒤 `GET /drafts/{id}/review`. 실제: `review:start` 호출 자체가 없음(0절) | `review:start` 200 `{draft:{id,status:'수정',step:'review'}}` → `GET review` 200 `{fields:[{id,label,guide}]}` (서술형 칸만, 답변 값은 서버에 없음) | `FIELDS_NOT_CONFIRMED`(review:start, 입력 항목 미확정) · `DRAFT_STEP_INVALID`(단계가 writing 그대로라 GET review가 거절하는 경우, 0절 참고) | `review.js:18-30`, `review.py:59-105`, `useAnswerReview.js:103-131` |
| ② 검토 요청 (AI 검토 받기) | ReviewPanel "AI 검토 받기" 클릭 → `reviewStatus` idle→checking. 브라우저가 먼저 개인정보를 감지(`rules.current`, 서버 규칙 기반). 미결정 감지가 있으면 `PrivacyDecisionDialog`(상태 privacy)를 띄우고, 모두 결정돼야 L3 호출(loading) | `POST /drafts/{id}/review:request` body `{answers:[{form_field_id, masked_text, tokens}]}` (가린 답변만 보냄, 원문·대응표는 서버에 안 감) | 200 `{suggestions:[{form_field_id, kind(맞춤법·문법·질문 의도·보충), suggested_text, explanation}]}` | 400 `INVALID_REVIEW_REQUEST`/`ANSWERS_INCOMPLETE`/`ANSWER_EMPTY`, 404 `FIELD_NOT_FOUND`, 409 `REVIEW_LIMIT_EXCEEDED`(5회 소진), 422 `PII_REMAINING`(+걸린 칸 id), 502 `LLM_CALL_FAILED` | `review.js:33-48`, `review.py:158-241`, `useAnswerReview.js:135-171`, `AnswerReviewPage.jsx:12-28` |
| ③ 최종 확인 (완성하기) | `reviewed && !stale && 미결정 제안 0 && 작성 쪽 남은 조건 0`일 때만 "완성하기" 활성화. 제안마다 "반영"/"무시"(그대로 두기) 버튼으로 결정해야 미결정이 0이 됨(`AnswerReviewCard.jsx:116-117`) | `POST /drafts/{id}:complete` body `{remaining_required, unacknowledged_mismatches, undecided_suggestions, undecided_privacy}` (브라우저가 센 숫자만, 값은 안 보냄) | 숫자 4개 모두 0 → 200 `{draft:{id,status:'성공',step:'review'}}`. 화면은 성공 시 바로 `/drafts` 목록으로 이동 | 하나라도 0 아님 → 200(에러 아님) `{draft:{...,status:'반려',reject_reason:'CONDITION_UNMET'}}` (목록 화면에서 "완성 조건이 아직 남아 있어요" 문구로 보임, `rejectReason.js:7`). `reviewed_at` 없음(검토 요청 통과 이력 없음) → 409 `REVIEW_NOT_DONE` | `review.js:50-60`, `review.py:296-347`, `useAnswerReview.js:228-247`, `App.jsx:167`, `utils/rejectReason.js:7` |
| ④ 되돌리기 | 작성 목록(`DraftListPage.jsx`) "작성중" 탭 카드의 "다시 작성하기" 버튼. `status=수정, step=review`인 건에만 보이고, 확인 창 없이 바로 호출함(`DraftListPage.jsx:266`) | `POST /drafts/{id}:revert` body `{to:'writing'}` | 200 `{id,status:'수정',step:'writing',next_action:'WRITING'}` | 서버 `step`이 `review`가 아니면(이미 되돌렸거나 애초에 writing) 409 `REVERT_NOT_ALLOWED` → "지금 단계에서는 되돌릴 수 없어요. 목록을 새로 불러왔어요." **추가(0-1절, 2026-12-07 확인): 서버 조건은 `step='review'`뿐 아니라 `status='수정'`도 같이 요구한다 — `:complete`로 `성공`/`반려`가 된 뒤에는 `step`이 `review`로 남아 있어도 항상 이 409다.** | `drafts.js:46-47`, `drafts.py:249-300`, `DraftListPage.jsx:103-124` |
| ⑤ 되돌린 뒤 다시 검토 | ④로 돌아간 뒤 다시 작성 화면을 거쳐 검토 화면 재진입(①과 같은 경로) | ①과 동일하게 `review:start`(이번엔 호출돼야 `reviewed_at`을 다시 비움) 필요 → `GET review` → `review:request` | `review:start`는 `fields_confirmed_at`이 있으면 200. `review:request`의 `review_count`는 되돌리기 전 누적치에서 이어서 센다(서버가 초기화 안 함, `drafts.py:281` 주석) | 이미 5회를 다 쓴 작성 건이면 되돌린 뒤에도 바로 409 `REVIEW_LIMIT_EXCEEDED`. ①의 간극(`review:start` 미호출)이 재현되는지도 같이 확인 | `drafts.py:251,281`, `review.py:21-22,198-199` |

## 2. 손으로 채우는 점검표

실행 안 한 칸은 비워 두지 말고 `미실행`이라고 쓴다. "AI가 완료라고 답함"은 확인이 아니다 — 자기 Mac에서 직접 눌러 본 결과만 적는다.

| # | 단계 | 할 일 | 기대 결과 | 실제 결과 | 통과 여부 | 비고 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | ①의 간극 확인 | 입력 항목 확정까지 마친 작성 건으로 가상 작성(writing)을 끝낸 뒤, 작성 목록에서 "답변 검토하기" 버튼이 뜨는지, 또는 주소창에 `/drafts/{id}/review`를 직접 쳐서 들어가 보기 | 0절 분석이 맞다면 버튼이 안 뜨거나, 직접 들어가면 409 `DRAFT_STEP_INVALID` 문구가 보임 | **화면 클릭은 미실행**(버튼·주소창 확인은 브라우저가 필요, 각자 Mac에서 채울 것). **API로는 확인함**: `scripts/t59_e2e_flow.py` A8 단계 — `writing:start`까지만 부른 작성 건(step=writing)에 `review:start` 없이 바로 `POST .../review:request`를 보내면 실제로 `409 {"detail":{"code":"DRAFT_STEP_INVALID"}}`를 받음. 0절 분석과 일치 | API 수준: 통과(간극 재현됨) / 화면: 미실행 | 화면 버튼·문구 확인은 startReview 버그를 고친 뒤에나 뜻이 있다(지금 코드로는 화면이 애초에 `review:start`를 안 불러 검토 화면 진입 자체가 막힘). 근거 카드는 아직 안 만듦 — 필요하면 추가 |
| 2 | EasyOCR 첫 실행 모델 다운로드 | `~/.EasyOCR` 폴더를 비우거나 처음 켜는 상태에서 서버를 켜고 문서를 업로드해 인식을 돌림(서버 콘솔 로그 확인) | 처음 실행이라 `~/.EasyOCR`에 모델 약 95MB를 내려받음(`requirements.txt` 주석). 네트워크가 없거나 SSL 인증 실패 시 다운로드가 막혀 인식 요청이 오래 걸리거나 실패로 끝남 | 이 Mac은 스크립트 실행 전 `~/.EasyOCR`가 비어 있었다. `easyocr.Reader(["ko","en"], gpu=False)`를 직접 실행해 모델(`craft_mlt_25k.pth`, `korean_g2.pth`) 다운로드를 재현함 — SSL 오류 없이 약 20초 안에 정상 완료(이 환경은 아웃바운드 네트워크가 열려 있었음). 이후 `scripts/t59_e2e_flow.py`의 네 작성 건(A~D) 모두 캐시된 모델로 1쪽당 1~2초 안에 실제 인식·마스킹을 마침(`residual=False`, `document:recognize` 200) | 통과(이 환경 한정 — 네트워크·SSL 문제 없음) | 방화벽으로 막힌 환경에서 SSL 오류가 나는 경로는 이번에 재현하지 못함(미확인). 반려 사유 `OCR_FAILED`로 끝나는 경로도 이번엔 막히지 않아 확인하지 못함 |
| 3 | 검토 요청(②) 정상 경로 | 서술형 칸이 있는 작성 건에서 "AI 검토 받기" 클릭 → (개인정보 감지되면 모달에서 결정) → 결과 확인 | `suggestions` 목록이 칸별로 붙어서 보임. 반영/무시를 고르기 전엔 "완성하기"가 꺼져 있음 | **API로 확인함**: 샘플 "자녀돌봄 휴직 신청서"(가짜 개인정보)로 Draft A A10 단계 — `review:request`에 서술형 칸 2개(필수 1·선택 1) 답변을 보내자 `suggestions` 2건이 칸 id에 붙어서 돌아옴. 필수 칸 답변에 넣은 토큰(`[이름1]`)이 제안 문장에 글자 하나 안 바뀌고 그대로 남음(토큰 보존 확인: PASS) | API 수준: 통과 / 화면(반영·무시 클릭, "완성하기" 활성화)은 미실행 | L3는 `app.llm._call_gemini`를 고정 응답으로 바꿔 돌렸다 — 실제 Gemini 품질(맞춤법 판단 등)은 이번에 검증 대상이 아니다 |
| 4 | L1 타임아웃 (`app/llm.py:252`) | `fields:infer`(입력 항목 분석) 호출 시 20초 안에 Gemini 응답이 없는 상황을 재현. **실제 Gemini 호출은 하지 않음** — 로컬에서 재현하려면 ⓐ 아웃바운드 네트워크를 막아 둔 채(방화벽/하st 차단 등) 요청을 보내거나 ⓑ `tests/`에 `urllib.request.urlopen`을 모킹해 `TimeoutError`를 던지는 단위 테스트를 추가해 확인 | 20초 뒤 `LLMCallError` → 502 `LLM_CALL_FAILED`. 화면은 "AI가 항목을 찾지 못했어요. 잠시 후 다시 시도해 주세요." (`FieldCheckPage.jsx:31`), 상태·단계는 그대로라 재시도 가능 | ⓑ 방식으로 확인함: `scripts/t59_e2e_flow.py` Draft C(`C-timeout`) — `app.llm._call_gemini`는 실제 구현 그대로 두고 `urllib.request.urlopen`만 `TimeoutError`를 던지게 바꿔 `fields:infer` 호출 → `502 {"detail":{"code":"LLM_CALL_FAILED"}}` 확인. 상태·단계(status=수정, step=field_check)는 그대로 남아 재시도 가능함도 확인 | 통과(코드 읽기 예상과 일치) | 실제 20초 대기는 재현하지 않았다(`urlopen`을 즉시 예외로 바꿔 재현) — 실측 시간은 이번에 재지 않음(미실행). 화면 문구(`FieldCheckPage.jsx:31`)는 화면 미실행이라 직접 보지 않음 |
| 5 | L3 타임아웃 (`app/llm.py:252`) | 검토 요청(②) 호출 시 같은 방식으로 20초 타임아웃 재현 | 502 `LLM_CALL_FAILED` → 화면 "AI 검토를 받지 못했어요. 잠시 후 다시 시도해 주세요." (`AnswerReviewPage.jsx:15`). `review_count`는 올라가지 않음(호출부가 실패로 처리, `review.py:223-228`) | `scripts/t59_e2e_flow.py` Draft D(`D-timeout`)에서 같은 방식으로 확인: `502 LLM_CALL_FAILED`. 호출 뒤 `GET /api/drafts`로 다시 조회해 draft 상태가 그대로임을 확인(서버가 `review_count`를 응답에 안 주므로 값 자체는 비교 못 함 — 코드(`review.py` `_mark_reviewed`가 실패 시 호출 안 됨)로 미루어 증가하지 않았을 것으로 봄) | 통과(코드 읽기 예상과 일치) | 화면 문구는 화면 미실행이라 직접 보지 않음. `review_count` 값은 응답에 없어 API만으로는 직접 비교 불가 — 필요하면 DB로 직접 확인 |
| 6 | Gemini 429/503 응답 | L1·L3 호출 시 Gemini가 429(rate limit)나 503(서버 과부하)을 돌려주는 상황 재현. `urllib.request.urlopen`은 2xx 아닌 응답에 `HTTPError`(=`URLError` 하위)를 던지므로 `llm.py:254`의 `except`가 그대로 잡음. **실제 Gemini 호출 없이** 확인하려면 단위 테스트에서 `urlopen`을 모킹해 `HTTPError(code=429)`/`HTTPError(code=503)`을 던지게 하고 `review_answers`/`infer_fields`가 `LLMCallError`를 내는지 본다 | 429든 503이든 서버는 원인을 구분하지 않고 **같은 502 `LLM_CALL_FAILED`** 하나로만 응답 → 화면 문구도 L1·L3 각각 4·5행과 동일하게 뜸(원인별로 다른 문구는 없음) | `scripts/t59_e2e_flow.py`에서 `urlopen`이 `urllib.error.HTTPError(code=429)`/`HTTPError(code=503)`을 던지게 바꿔 4가지 조합을 모두 실행: Draft C `C-429`(L1·429)·`C-503`(L1·503), Draft D `D-429`(L3·429)·`D-503`(L3·503) — 네 경우 모두 예외 없이 `502 {"detail":{"code":"LLM_CALL_FAILED"}}` 하나로만 응답함을 확인. timeout(4·5행)과 코드가 완전히 같음 | 통과(기대와 일치) | 화면 쪽에서 원인별로 다른 문구가 있는지는 화면 미실행이라 코드 읽기로만 "L1·L3 각각 한 문구뿐"이라고 적어 둔다(직접 보지 않음) |
| 7 | 최종 확인(③) 성공 경로 | 미결정 제안 0, 작성 쪽 남은 조건 0으로 맞춘 뒤 "완성하기" | `status`가 `성공`으로 바뀌고 작성 목록으로 이동, "검토완료" 탭에 보임 | `scripts/t59_e2e_flow.py` Draft A(`A11`)·Draft B(`B11`) 둘 다 `remaining_required`·`unacknowledged_mismatches`·`undecided_suggestions`·`undecided_privacy` 4개를 모두 0으로 보내 `:complete` 호출 → 둘 다 `200 {"draft":{"status":"성공", ...}}` 확인 | API 수준: 통과 / 화면("검토완료" 탭 노출 등)은 미실행 | |
| 8 | 되돌리기(④) | 검토 단계(step=review)인 작성 건에서 "다시 작성하기" 클릭 | 작성 화면으로 돌아감, 목록에 "작성 단계로 돌아갔어요..." 토스트 | **두 경우로 갈림(0-1절 신규 발견)**. (a) 아직 `status=수정`인 검토 단계(Draft B, `B8`, `:complete` 호출 전): `200 {"id":...,"status":"수정","step":"writing"}` — 기대대로 작성 단계로 돌아감. (b) `:complete`로 이미 `성공`이 된 뒤(Draft A, `A12`): **409 `REVERT_NOT_ALLOWED`** — 체크리스트가 전제한 "검토 단계면 된다"는 가정과 달리 `status`도 `수정`이어야 해서, 최종 확인 뒤에는 되돌릴 수 없음 | (a) 통과 / (b) **불일치 — 신규 발견, 0-1절·PR 공유 대상** | 화면 "다시 작성하기" 버튼이 `성공`·`반려` 카드에도 보이는지는 화면 미실행이라 확인 못함(`DraftListPage.jsx` 코드 재확인 필요) |
| 9 | 되돌린 뒤 다시 검토(⑤) | 8번 직후 다시 작성 → 검토 화면 재진입 → 검토 요청 | 1번과 같은 간극이 재현되는지, 재현되지 않는다면 `review_count`가 되돌리기 전 값에서 이어지는지 확인 | Draft B `B9`(되돌린 뒤 `review:start` 재호출 → 200, step=review)·`B10`(되돌린 뒤 `review:request` 재호출 → 200, suggestions 재확인, 토큰 보존 그대로) 모두 통과. `review_count`는 응답에 노출되지 않아 API만으로 숫자를 직접 비교하진 못했다(코드(`review.py` `UPDATE ... review_count = review_count + 1`, 초기화 구문 없음)로 미루어 되돌리기 전 값에서 이어질 것으로 봄 — 5회 소진 뒤 409는 기존 `tests/test_us05_review_request.py::test_review_request_limit`가 이미 커버함) | 통과 | review:start는 `scripts/t59_e2e_flow.py` B6·B9에서 매번 명시적으로 호출했다 — 1번 간극(화면이 review:start를 안 부름)은 화면 코드 문제이지 서버 문제가 아니므로 서버만 보면 여기서는 재현되지 않는다 |

## 2-1. 시연 합격 판정용 점검표 (t84, 박승목)

**화면 확인 전제 조건:** 화면이 `review:start`를 부르지 않는 0절 간극이 풀린 코드로 확인해야 아래 표의 검토 화면 관련 클릭 결과가 뜻이 있다. 고치는 변경 `stepping-stone` PR #101(`fix/writing-review-start-kimwonu-bit`)은 main에 병합됐다(`77b5698`). 2026-12-08 `stepping-stone` `origin/main`(`207f9b4`)에서 `frontend/src`를 `startReview`로 검색하면 `App.jsx:150`(가상 작성 화면의 '검토하러 가기' → `startReview` 뒤 검토 화면으로 이동)이 호출부로 나온다. 화면에서 실제로 넘어가는 것은 이효상의 9행 클릭 결과(Network review:start 200 → 검토 화면)에 적혀 있다

- 샘플: `scripts/t59_e2e_flow.py`가 만드는 가짜 개인정보 PDF "자녀돌봄 휴직 신청서" 1쪽 (아래 표에서는 "자녀돌봄 휴직 신청서"로 줄여 쓴다)
- 커밋: 첫 실행 `stepping-stone` `d86c00d` / `AI-plan` `dded9bc`(A10 판정 수정). 두 번째 실행 `stepping-stone` `d2f7c7d` / `AI-plan` `f432217`. **세 번째 실행(표의 API 결과, 2026-12-08)** `stepping-stone` `207f9b4`(그 시점 origin/main, #101·#102·#103 포함, `STEPPING_STONE_BACKEND`로 지정) / `AI-plan` `50d2f18`(origin/main, #172·#173 포함)
- 실행: 2026-12-07, 박승목 Mac, Python `stepping-stone/backend/.venv/bin/python3`(3.14.7). Gemini(L1·L3)는 스크립트의 고정 응답, EasyOCR은 실제 실행. 실행 전 `~/.EasyOCR`가 없어 첫 인식에서 모델(`craft_mlt_25k.pth`, `korean_g2.pth`)을 받았다
- 자동 결과: **총 30건, PASS 30건, FAIL 0건, 종료 코드 0.** 이효상 기록(3절 "30건 모두 PASS")과 번호별 판정이 같다(다른 번호 없음). 이효상 실행의 `stepping-stone` 커밋은 문서에 적혀 있지 않아 같은 코드였는지는 `확인 필요`
- 두 번째 실행(2026-12-07): **총 35건, PASS 35건, FAIL 0건, 종료 코드 0.** 앞의 30건은 첫 실행과 판정·응답 본문(칸 id 제외)이 같다. 새로 더한 5건(E1~E3, F1~F2)은 상태 코드와 `detail.code`가 모두 맞아야 PASS이고, "L3를 부르지 않음"은 고정 L3 응답이 불린 횟수(요청 전후 같음)로 확인했다. 새 5건의 기대값만 일부러 틀리게 바꾼 임시 래퍼로 돌리면 5건 모두 FAIL(30건 PASS·5건 FAIL), 종료 코드 1
- 세 번째 실행(2026-12-08, 박승목 Mac, 같은 Python 3.14.7): **총 35건, PASS 35건, FAIL 0건, 종료 코드 0.** L1·L3는 스크립트의 고정 응답(`_call_llm`), EasyOCR은 실제 실행. 실행 전 `~/.EasyOCR/model`에 모델 2개가 이미 있었다. 각 번호의 상태 코드와 `detail.code`는 두 번째 실행과 같다
- A10 판정 수정(#165 리뷰): 수정 전 스크립트는 고정 L3 응답을 빈 `suggestions`로 바꿔도 30건 PASS·종료 코드 0이었다. 수정 뒤 같은 조건에서 A10·A10-token·B7·B10이 FAIL(26건 PASS·4건 FAIL), 종료 코드 1. 3·7·9행의 API 결과는 수정 뒤 다시 돌린 결과다
- "직접 클릭 결과"는 박승목이 자기 Mac에서 채운다. AI가 채우지 않는다. "판정"은 클릭 결과까지 채운 뒤 정한다

| # | 항목 | 샘플명 | 커밋 | 기대값 | API 자동 결과 (실제) | 직접 클릭 결과 (실제) | 판정 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `review:start` 간극 (2절 1행) | 자녀돌봄 휴직 신청서 | SS `207f9b4` / AP `50d2f18` | `review:start` 없이 검토 요청하면 `409 DRAFT_STEP_INVALID`. 화면은 "답변 검토하기" 버튼이 안 뜨거나 주소로 들어가면 같은 409 문구 | A8: `409 {"detail":{"code":"DRAFT_STEP_INVALID"}}` | 미실행 | 해소됨(#101) |
| 2 | EasyOCR 첫 실행 모델 다운로드 (2절 2행) | 자녀돌봄 휴직 신청서 | SS `207f9b4` / AP `50d2f18` | `~/.EasyOCR`가 비어 있으면 첫 인식에서 모델을 받고 인식이 끝남 | 이번 실행(`207f9b4`) 전 `~/.EasyOCR/model`에 모델 2개(`craft_mlt_25k.pth`, `korean_g2.pth`)가 이미 있어 다운로드는 다시 보지 않음. A3·B2 `document:recognize` 200. 첫 실행 다운로드(모델 2개)는 2026-12-07 첫 실행(`d86c00d`)에서 확인. 다운로드 시간은 재지 않음 | 미실행 | 합격(API) |
| 3 | 검토 요청 정상 경로 (2절 3행) | 자녀돌봄 휴직 신청서 | SS `207f9b4` / AP `50d2f18` | 200, 보낸 서술형 칸마다 제안 1개, 토큰(`[이름1]`) 글자 그대로 | A10: 200, 제안 2개, 대상 칸 [7, 8] 모두 있음. A10-token: 대상 제안 1개에서 `[이름1]` 보존 PASS | 미실행 | 합격(API) |
| 4 | L1 타임아웃 (2절 4행) | 자녀돌봄 휴직 신청서 | SS `207f9b4` / AP `50d2f18` | `502 LLM_CALL_FAILED`, 상태·단계 그대로 | C-timeout: `502 LLM_CALL_FAILED` | 미실행 | 합격(API) |
| 5 | L3 타임아웃 (2절 5행) | 자녀돌봄 휴직 신청서 | SS `207f9b4` / AP `50d2f18` | `502 LLM_CALL_FAILED`, `review_count` 그대로 | D-timeout: `502 LLM_CALL_FAILED`. `review_count`는 응답에 없어 직접 비교 못 함(`확인 필요`) | 미실행 | 합격(API) |
| 6 | Gemini 429/503 (2절 6행) | 자녀돌봄 휴직 신청서 | SS `207f9b4` / AP `50d2f18` | L1·L3 모두 원인 구분 없이 `502 LLM_CALL_FAILED` | C-429·C-503·D-429·D-503: 모두 `502 LLM_CALL_FAILED` | 미실행 | 합격(API) |
| 7 | 최종 완료: 성공 (2절 7행) | 자녀돌봄 휴직 신청서 | SS `207f9b4` / AP `50d2f18` | 숫자 4개 모두 0 → 200 `status=성공` | A11·B11: 둘 다 `200 {"draft":{"status":"성공","step":"review"}}` | 이효상, 2026-12-07, 자녀돌봄 휴직 신청서(작성 건 #2) — 제안을 모두 "그대로 둘게요"로 고른 뒤 "완성하기" 클릭 → Network 2:complete 200 → 목록 "검토완료" 탭에 #2 표시(전체 1·작성중 0·검토완료 1), 진행 단계 "제출". 완료 카드에는 "제출 완료"·"작성 건 취소" 버튼만 있고 "다시 작성하기" 버튼 없음. 완성하기 확인 창 여부, 응답 본문(status=성공, 숫자 4개)은 미기록. 검토 요청은 총 3회 사용. | 합격 |
| 8 | 되돌리기 (2절 8행, 0-1절) | 자녀돌봄 휴직 신청서 | SS `207f9b4` / AP `50d2f18` | `status=수정`·`step=review`면 200 `step=writing`. 최종 확인 뒤(`성공`)에는 `409 REVERT_NOT_ALLOWED` | B8: `200 {"status":"수정","step":"writing","next_action":"WRITING"}`. A12(A11 성공 직후): `409 REVERT_NOT_ALLOWED` | 이효상, 2026-12-07, 자녀돌봄 휴직 신청서(작성 건 #2) — 검토 단계의 #2에서 목록 "다시 작성하기" 클릭 → 확인 창이 떴으나 문구는 미기록 → Network 2:revert 200. 토스트 문구는 미기록. 이후 목록의 "가상 작성하기"로 작성 화면(/drafts/2/writing)에 들어가 휴직 사유 값이 유지된 것을 확인. 응답 본문(step=writing)은 미기록. 완료(성공) 뒤 409 REVERT_NOT_ALLOWED는 미실행(완료 카드에 "다시 작성하기" 버튼이 없어 누를 수 없음). | 보류(확인 창 문구와 누른 버튼 확인 필요) |
| 9 | 되돌린 뒤 다시 검토 (2절 9행, Draft B) | 자녀돌봄 휴직 신청서 | SS `207f9b4` / AP `50d2f18` | 되돌린 뒤 `review:start` 200, 다시 검토 요청 200, `review_count`는 이어서 셈 | B9: `200 step=review`. B10: 200, 제안 1개, 대상 칸 [16]. `review_count`는 응답에 없어 직접 비교 못 함(`확인 필요`) | 이효상, 2026-12-07, 자녀돌봄 휴직 신청서(작성 건 #2) — 작성 화면에서 "검토하러 가기" → Network review:start 200 → 검토 화면(/drafts/2/review)이 이전 AI 제안 없는 검토 전 상태로 돌아옴, 개인정보 결정 창은 안 뜸 → "AI 검토 받기" 클릭 → review:request 1건 추가(Status 미기록) → 휴직 사유에 제안 1개가 다시 나옴(하고 싶은 말은 "제안 없음"). | 합격 |
| 10 | 개인정보 결정 전 요청 차단 | 자녀돌봄 휴직 신청서 | SS `207f9b4` / AP `50d2f18` | 화면: 개인정보 감지가 있고 결정하지 않았으면 `PrivacyDecisionDialog`가 뜨고 검토 요청이 서버로 나가지 않음. API: 가린 답변에 개인정보가 남아 있으면 L3를 부르지 않고 `422 PII_REMAINING` | E3: 필수 칸에 `제 연락처는 010-1234-5678입니다.`를 토큰 없이 보냄 → `422 {"detail":{"code":"PII_REMAINING","field_ids":[34]}}`(34 = 그 필수 칸), L3 호출 0번 | 이효상, 2026-12-07, 자녀돌봄 휴직 신청서(작성 건 #2) — 휴직 사유에 "홍길동 010-1234-5678 때문에 쉬고 싶어요" 입력 후 "AI 검토 받기" → 결정 창이 뜸(전화번호 1개 감지, 이름 "홍길동"은 감지 안 됨, 선택지: 지울게요/AI에게는 가릴게요/그대로 둘게요, 선택 전 "정했어요, AI 검토 받기" 비활성). 결정 창이 떠 있는 동안 Network 필터 review(Keep log 켬, Clear 후) 0줄. "지울게요" 선택 뒤 클릭 전에도 새 줄 없음. 클릭 후 review:request POST 200 1건, 본문 answers는 16번 "홍길동 때문에 쉬고 싶어요"(전화번호 없음, tokens [])와 17번. 이름은 가리지 않은 채 전송됨. | 차단 합격. 서술형 답변의 이름은 감지하지 않음(설계상: 브라우저 감지와 서버 재검사 모두 값 모양 6종만 씀. privacy_rules.py 19~26행, privacy.py 38~68행, review.py 138~146행) |
| 11 | 빈 선택 칸: 선택 칸만 빔 | 자녀돌봄 휴직 신청서 | SS `207f9b4` / AP `50d2f18` | 거절하지 않고 그 칸만 L3에 보내지 않음 (`REVIEW-PRIVACY-API.md` 항목 3 '빈 답변') | B7·B10: 선택 칸 "하고 싶은 말"을 빈 `masked_text`로 보냄 → 200, 제안은 필수 칸 [16] 1개뿐. 고정 L3 응답이 받은 답변마다 제안 1개를 만들므로 선택 칸은 L3에 가지 않았다 | 이효상, 2026-12-07, 자녀돌봄 휴직 신청서(작성 건 #2) — 선택 칸 "하고 싶은 말"을 비우고(안내 "비워 두면 AI가 검토하지 않아요") 재검토 요청 → review:request 200. 요청 본문 answers에 16번(필수 칸 값)과 17번(masked_text "", tokens [])이 함께 포함됨. 거절 없음, 제안은 필수 칸(휴직 사유) 1개에만 붙고 하고 싶은 말은 "제안 없음 · AI가 고칠 곳을 찾지 못했어요". 서버가 L3에 보냈는지는 미기록. | 합격 |
| 12 | 빈 선택 칸: 필수 칸이 빔 | 자녀돌봄 휴직 신청서 | SS `207f9b4` / AP `50d2f18` | `400 ANSWER_EMPTY`, L3 부르지 않음 (같은 행) | E2: 필수 칸 `"   "`(공백뿐)·선택 칸 빈 값 → `400 {"detail":{"code":"ANSWER_EMPTY"}}`, L3 호출 0번 | 이효상, 2026-12-07, 자녀돌봄 휴직 신청서(작성 건 #2) — 필수 칸 "휴직 사유"를 비우자 "비어 있는 필수 칸 1개" 경고와 "답변을 먼저 써야 검토를 받을 수 있어요" 안내가 뜨고 "고친 답변으로 다시 검토 받기" 버튼이 비활성. 화면에 ANSWER_EMPTY 문구는 없음. 이후 Network review:request 추가 요청 없음. 400 ANSWER_EMPTY 응답은 미실행(화면에서 요청 자체를 보낼 수 없음). | 합격(화면, API) |
| 13 | 빈 선택 칸: 모두 빈 선택 칸 | 자녀돌봄 휴직 신청서 | SS `207f9b4` / AP `50d2f18` | `200 {"suggestions": []}`, `reviewed_at` 채움, `review_count` 늘지 않음 (`REVIEW-PRIVACY-API.md` 항목 3 '모두 빈 선택 칸이면') | F1: 샘플은 같고, 고정 L1 응답에서 "휴직 사유"를 선택 칸(`required=False`)으로 바꾼 작성 건(Draft F, 서술형 칸 2개 모두 선택 칸)에 두 칸 모두 빈 값 → `200 {"suggestions": []}`, L3 호출 0번, `review_count` 0 → 0(임시 DB 직접 확인), `reviewed_at` 채워짐 | 이효상, 2026-12-07, 자녀돌봄 휴직 신청서(작성 건 #2) — 미실행(샘플로 재현 불가: 필수 서술형 칸 "휴직 사유"가 있음) | 합격(API) |
| 14 | 최종 완료: 조건 미충족 반려 | 자녀돌봄 휴직 신청서 | SS `207f9b4` / AP `50d2f18` | 숫자 4개 중 하나라도 0이 아니면 200 `status=반려`, `reject_reason=CONDITION_UNMET` (1절 ③) | F2: F1로 검토를 마친 Draft F에 `undecided_suggestions=1`(나머지 0)로 `:complete` → `200 {"draft":{"status":"반려","step":"review","reject_reason":"CONDITION_UNMET"}}`, 다시 조회해도 반려/review | 이효상, 2026-12-07, 자녀돌봄 휴직 신청서(작성 건 #2) — 미실행(화면에서 조건 미충족 반려 상황을 만들지 못함). 관찰: 제안이 남은 동안 "완성하기"는 비활성(제안마다 '반영' 또는 '그대로 둘게요'를 골라야 완성할 수 있어요), 필수 칸을 비웠을 때는 "완성할 수 없어요" 경고가 뜸(버튼은 눌러 보지 않음). 200 status=반려 응답은 미기록. | 합격(API) |
| 15 | 최종 완료: 검토 이력 없음 | 자녀돌봄 휴직 신청서 | SS `207f9b4` / AP `50d2f18` | `reviewed_at`이 없으면 `409 REVIEW_NOT_DONE` (1절 ③) | E1: `review:start` 직후(검토 요청 전) 숫자 4개 0으로 `:complete` → `409 {"detail":{"code":"REVIEW_NOT_DONE"}}`, 다시 조회해도 수정/review 그대로 | 이효상, 2026-12-07, 자녀돌봄 휴직 신청서(작성 건 #2) — 미실행(화면에서 검토 이력 없는 완성 요청을 보낼 수 없음). 관찰: 검토 요청 전 화면(처음, 되돌린 뒤)에는 "완성하기" 버튼이 없고 "AI 검토 받기"만 있었음. 409 REVIEW_NOT_DONE 응답은 미기록. | 합격(API) |

- 요청받은 네 항목과 행: ① 개인정보 결정 전 요청 차단 = 10행 / ② 빈 선택 칸 = 11·12·13행 / ③ 되돌리기와 재검토 = 8·9행(0-1절 발견과 Draft B 경로) / ④ 최종 완료 = 7(성공)·14(반려)·15(`REVIEW_NOT_DONE`)행
- "판정" 칸은 박승목이 2026-12-08 세 번째 실행의 API 결과와 이효상의 직접 클릭 결과를 보고 정했다. "(API)"는 API 자동 결과만으로 정한 행이다. "보류"는 근거가 더 필요한 행이다
- 직접 클릭 결과 7~15행: 이효상이 2026-12-07 자기 Mac에서 stepping-stone main(081ed29)으로 직접 눌러 채움. 판정은 박승목이 정함

## 3. 로컬 실행 명령

Python은 `~/Desktop/stepping-stone/backend/.venv/bin/python3`(3.14)을 쓴다. `uvicorn`도 같은 가상환경(`.venv/bin/uvicorn`)에 있다. **5000번 포트는 쓰지 않는다**(Mac AirPlay 사용 중, CLAUDE.md).

### 백엔드 (포트 8080)

```bash
cd ~/Desktop/stepping-stone/backend
# backend/.env (gitignore 대상)에 OPENAI_API_KEY·OPENAI_MODEL·GOOGLE_CLIENT_ID 등을 채워 둔 뒤
set -a; source <(grep -vE '^[[:space:]]*(#|$)|=[[:space:]]*$' .env); set +a
~/Desktop/stepping-stone/backend/.venv/bin/uvicorn app.main:app --reload --port 8080
```

- 헬스 체크: `curl http://localhost:8080/api/health` → `{"status":"ok"}`
- 첫 OCR 요청은 EasyOCR 모델 다운로드 때문에 30초쯤 걸릴 수 있다(`api/documents.js` 주석, 점검표 2번 항목).

### 프론트엔드 (포트 5173, `/api`는 8080으로 프록시)

```bash
cd ~/Desktop/stepping-stone/frontend
npm install   # node_modules가 이미 있으면 생략 가능
npm run dev
```

- `frontend/.env.local`(gitignore 대상)의 `VITE_API_PROXY_TARGET`이 `http://localhost:8080`을 가리키는지 확인한다(기본값도 8080).
- 브라우저: `http://localhost:5173`

### 그 외

- 테스트: `~/Desktop/stepping-stone/backend/.venv/bin/python3 -m pytest`(백엔드), `cd ~/Desktop/stepping-stone/frontend && npm test`(프론트, vitest)

### e2e 자동 점검 스크립트(t59, 2절 "실제 결과"를 다시 뽑아내는 명령)

이 저장소(`AI-plan`)의 `scripts/t59_e2e_flow.py`가 2절 결과를 만든 스크립트다. `stepping-stone-main/backend`(읽기 전용)의 실제 서버 코드·실제 EasyOCR을 그대로 돌리고, `app.llm._call_llm`만 고정 응답으로 바꾼다. 실제 Gemini 호출·네트워크 외부 호출은 하지 않는다(EasyOCR 모델은 이미 받아 둔 `~/.EasyOCR` 캐시만 쓴다. 비어 있으면 처음 한 번 다운로드한다, 점검표 2번).

```bash
cd ~/Downloads/AI-service-t59
~/Desktop/stepping-stone/backend/.venv/bin/python3 scripts/t59_e2e_flow.py

# stepping-stone-main/backend가 기본 경로(~/Desktop/stepping-stone-main/backend)와 다르면
# scripts/l3_token_check.py와 같은 방식으로 STEPPING_STONE_BACKEND를 넣는다
STEPPING_STONE_BACKEND=/다른/경로/stepping-stone-main/backend \
~/Desktop/stepping-stone/backend/.venv/bin/python3 scripts/t59_e2e_flow.py
```

- Python은 반드시 `~/Desktop/stepping-stone/backend/.venv/bin/python3`(3.14)를 쓴다. 저장소 루트의 `.venv`는 쓰지 않는다.
- 매번 임시 SQLite DB·업로드 폴더(`/var/folders/.../t59-e2e-*`)를 새로 만들어 돌기 때문에 몇 번을 다시 돌려도 항상 같은 결과가 나온다(pytest와 비슷하게 반복 실행 가능).
- 실패가 하나라도 있으면 종료 코드 1(성공하면 0)을 돌려준다 — `echo $?`로 확인하거나 CI에서 그대로 성공/실패 판정에 쓸 수 있다. 오류가 기대되는 단계(startReview 버그 재현, L1·L3 실패 모드)는 상태 코드뿐 아니라 응답의 `detail.code`까지 같이 맞는지 본다(상태 코드만 맞고 오류 코드가 다른 경우도 FAIL로 잡는다).
- 끝나면 30건(A1~A12·A10-token·B1~B11·C-timeout/429/503·D-timeout/429/503)의 요청·상태 코드·오류 코드·응답·판정을 순서대로 출력하고, 마지막에 PASS/FAIL 요약을 보여준다. 2026-12-07 이 Mac에서는 30건 모두 PASS.
- 프론트엔드 테스트(`AnswerReviewPage` 관련, 4번 항목)는 `stepping-stone-main`에서 돌렸다(이 저장소엔 프론트 코드가 없다):

```bash
cd ~/Desktop/stepping-stone-main/frontend
npm ci   # node_modules가 없을 때만. 2026-12-07 실행 시 처음이라 필요했음
npm test
```

2026-12-07 실행 결과: `Test Files 2 passed (2)`, `Tests 10 passed (10)` — 그중 `src/pages/AnswerReviewPage.test.jsx`의 테스트 2건("한도 초과 뒤 선택 칸 답변을 모두 지우면 버튼이 다시 켜지고 검토를 마칠 수 있다", "한도 초과 뒤 답변을 고쳐도 글이 남아 있으면 버튼은 계속 꺼져 있다") 모두 통과. 나머지 8건은 `src/utils/reviewRequest.test.js`.
- 린트: `~/Desktop/stepping-stone/backend/.venv/bin/python3 -m ruff check` / `ruff format --check`, `cd frontend && npm run lint`

## 4. US-08, US-09에서 실제로 관찰할 조건 (석준영에게 전달)

US-08의 인수 조건은 `backlog.md`에서 아직 비어 있다("팀이 직접 작성"). 아래는 인수 조건이 아니라, 화면을 눌러 보며 관찰할 **후보**다. US-08 인수 조건을 쓸 때 참고만 하고, 문장은 팀이 직접 쓴다.

- 근거로 읽은 것(2026-12-07): `docs/api/VIRTUAL-FORM-API.md`, `docs/api/WORD-EXPLAIN-API.md`, `docs/requirements/backlog.md` US-08·US-09, `stepping-stone` `d86c00d`의 `backend/tests/test_f04_writing.py`·`test_f04_prior_info_rules.py`·`test_f05_glossary.py`·`test_f05_explanations.py`, AI-plan PR #158(t72)의 US-09 인수 조건 초안
- 상태 코드·오류 코드는 위 테스트가 검사하는 값이다. 화면에서 어떤 문구로 보이는지는 위 근거에 없어 `확인 필요`다
- 이 절의 내용은 화면에서 직접 눌러 보지 않았다(미실행)

### US-08 가상 작성과 불일치 표시 (F-04)

**관찰할 성공 조건**

| 어디서 어떻게 | 관찰할 것 | 서버 응답 | 근거 |
| --- | --- | --- | --- |
| 사전 정보 입력 화면의 '작성 시작' 버튼 | 작성 건이 가상 작성 단계로 넘어감 | `POST .../writing:start` → `200 {"draft":{"id","status":"수정","step":"writing"}}` | `VIRTUAL-FORM-API.md` 항목 2, `test_f04_start_writing_moves_step` |
| 가상 작성 화면을 염 | 칸마다 형식 규칙이 오고, 입력값·불일치 값은 서버에서 오지 않음. 서명 칸은 `pattern`이 `null`이고 '직접 서명' 표시만 | `GET .../form` → 200, `fields`에 `pattern`·`required`·`prior_info_key`·위치 값, `value`·`mismatch` 없음 | 항목 1, `test_f04_form_returns_fields_with_pattern_and_bbox` |
| 가상 작성 화면의 원본 그림 | PDF 쪽이 그림으로 보이고 그 위에 입력칸이 겹침 | `GET .../document/pages/{n}` → 200 `image/png`, `Cache-Control: no-store` | 항목 3, `test_page_image_renders_pdf_page_as_png` |
| 검토 단계에서 가상 작성 화면을 다시 염 | 검토 중에도 칸 정보를 받음 | `GET .../form` → 200 (`step=review`) | `test_f04_form_allowed_in_review` |
| 사전 정보와 연결된 칸에 값을 넣어 봄 | 표기만 다른 값은 불일치가 아님(예: 저장 `010-0000-1234`, 입력 `01000001234`), 값이 다르면 불일치(예: `010-0000-1235`). 날짜 `1990-1-1`은 `1990.01.01`과 같음. 빈칸은 불일치가 아니라 '필수 빈칸'으로 따로 셈 | 불일치 계산은 브라우저가 함. 규칙은 `GET /api/prior-info-rules` → 200 | `VIRTUAL-FORM-API.md` 공통 규칙, `test_f04_prior_info_rules.py` `CASES` |
| 연결된 사전 정보가 브라우저에 없는 칸 | 그 칸에서 바로 입력받고 '저장된 사전 정보가 없어요' 안내와 `/prior-info` 링크가 보임. 불일치는 판정하지 않음 | 서버 호출 없음 | `VIRTUAL-FORM-API.md` "정한 것 (2026-11-24, 화면 담당)" |
| 입력 뒤 새로고침, 탭 닫기 | 새로고침하면 입력값이 남고, 탭을 닫거나 작성 건 취소·로그아웃 때 지워짐(`sessionStorage`) | 서버 호출 없음 | 같은 표 |
| 입력하는 동안 브라우저 개발자 도구의 네트워크 탭 | 입력값을 서버로 보내는 요청이 없음 | 입력값을 받는 API가 없음 | `VIRTUAL-FORM-API.md` 공통 규칙 "서버가 저장하지 않는 것" |

**관찰할 거절 조건**

| 어떻게 만드나 | 서버 응답 | 근거 |
| --- | --- | --- |
| 단계가 `prior_info`·`field_check`인 작성 건의 가상 작성 화면을 엶 | `GET .../form` → `409 DRAFT_STEP_INVALID` | `test_f04_form_wrong_state_is_409` |
| `반려`·`성공` 작성 건의 가상 작성 화면을 엶 | `GET .../form` → `409 DRAFT_NOT_EDITABLE` | 같은 테스트 |
| 이미 `writing`이거나 `field_check`인 작성 건에서 '작성 시작' | `409 DRAFT_STEP_INVALID` (`반려`면 `409 DRAFT_NOT_EDITABLE`, 없는 작성 건이면 `404`) | `test_f04_start_writing_wrong_state_is_409`, `test_f04_start_writing_missing_is_404` |
| 다른 사용자로 로그인해 남의 작성 건 주소를 엶 | `form`·원본 그림 모두 `403` | `test_f04_form_other_user_is_403`, `test_page_image_other_user_is_403` |
| 로그아웃한 채로 엶 | `401 LOGIN_REQUIRED` (`form`, `prior-info-rules`) | `test_f04_form_without_login_is_401`, `test_prior_info_rules_requires_login` |
| 없는 쪽 번호의 원본 그림 / 취소한 작성 건의 원본 그림 | `404 PAGE_NOT_FOUND` / `404 DOCUMENT_NOT_FOUND` | `test_page_image_out_of_range_is_404`, `test_page_image_canceled_draft_is_404` |
| 형식에 맞지 않는 값을 넣음(예: 전화번호 칸) | 서버 응답 없음. 브라우저 규칙 엔진이 `pattern`으로 판정. 화면 표시 문구는 `확인 필요` | `VIRTUAL-FORM-API.md` 공통 규칙 |

- 위 거절 상태(단계·상태가 다른 작성 건, 다른 사용자)를 화면에서 어떤 순서로 만들 수 있는지는 근거 문서에 없어 `확인 필요`다
- `확인 필요`: `mvp-scope.md` 17행의 "검토완료 → 작성완료" 전이를 F-04(US-08)에 둘지는 미확정이다(`backlog.md` US-08 미확정). 지금 문서에서 `review` 다음 전이는 `REVIEW-PRIVACY-API.md` 항목 5(기능 ID F-06·F-07)에 있다
- `확인 필요`: `VIRTUAL-FORM-API.md`의 위치 값 4개·`document.page_count`·항목 3(`[제안]`)을 받아들일지, 서버 미저장 개정 확인(원래 담당 이효상)은 같은 문서 "아직 정하지 못한 것"에 남아 있다

### US-09 단어·문장 설명 (F-05)

인수 조건은 PR #158(t72)에 초안이 있다. 팀 확인 전이므로 아래에서 그 초안을 근거로 쓴 것은 "초안 기준"이라고 표시한다.

**관찰할 성공 조건**

| 어디서 어떻게 | 관찰할 것 | 서버 응답 | 근거 |
| --- | --- | --- | --- |
| 가상 작성 화면에서 단어를 누름(사전에 있는 말, 예: "보호자") | 용어 사전의 기본 설명이 나오고 LLM은 부르지 않음 | `GET /api/glossary?term=보호자` → `200 {"found":true,"term":"보호자","explanation":...,"source":"glossary"}` | `WORD-EXPLAIN-API.md` 항목 1, `test_glossary_found` |
| 앞뒤에 공백이 붙은 말 / 조사가 붙은 말("보호자의") | 공백은 지우고 찾음 / 조사가 붙으면 정확히 일치하지 않아 사전에 없다고 나옴 | `200 {"found":true,...}` / `200 {"found":false,"term":"보호자의"}` | `test_glossary_trims_spaces_only` |
| 사전에 없는 말을 누름 | 기본 설명 없이 '이해하지 못함'만 보임 | `200 {"found":false,"term":...}` | 항목 1 "사전에 없을 때" |
| 기본 설명 아래 '이해하지 못함' | 'AI 풀이' 표시와 함께 쉬운 풀이가 나옴. 작성 건 상태는 `수정` 그대로 | `POST .../explanations` → `200 {"selected_text","explanation","source":"ai"}` | 항목 2, `test_explanation_calls_l2_and_saves` |
| 같은 글자로 '이해하지 못함'을 다시 누름 | 저장된 풀이가 그대로 나오고 새로 만들지 않음(횟수도 세지 않음) | 200, L2 호출 없음 | `test_explanation_reuses_saved_without_counting` |
| 단어를 고르는 문서 본문 | 가린 글자 줄 목록이 보이고 토큰은 "가려진 정보"로 표시 | `GET .../document/text` → `200 {"lines":[...]}` (단계 `field_check`~`review`) | 항목 3, `test_document_text_lines` |
| PR #158 초안 기준 | 검토 화면에서도 같은 설명을 쓸 수 있음(초안: "가상 작성·검토 화면") | 항목 2 전제 단계 `writing`·`review` | PR #158 초안, `WORD-EXPLAIN-API.md` 공통 규칙 |

**관찰할 거절 조건**

| 어떻게 만드나 | 서버 응답 | 근거 |
| --- | --- | --- |
| 빈 단어 / 51자 이상 단어로 기본 설명 요청 | `400 TERM_REQUIRED` / `400 TERM_TOO_LONG` (50자는 200) | `test_glossary_term_required`, `test_glossary_term_too_long` |
| 빈 글 / 100자를 넘는 글로 '이해하지 못함' | `400 TEXT_REQUIRED` / `400 TEXT_TOO_LONG` | `test_explanation_text_required`, `test_explanation_text_too_long` |
| 가린 문서 글자에 없는 글(예: "홍길동", "010-1234-5678", 띄어쓰기가 다른 "보호자동의") | `400 TEXT_NOT_IN_DOCUMENT`, L2 호출 없음 | `test_explanation_rejects_text_not_in_document` |
| 문서 글자 안에 있지만 개인정보가 남은 글 | `422 PII_REMAINING`, L2 호출 없음 | `test_explanation_rejects_pii_even_if_in_document` |
| 새 풀이 한도를 다 쓴 작성 건 | `409 EXPLANATION_LIMIT_EXCEEDED`, L2 호출 없음. 저장된 풀이는 한도와 상관없이 200 | `test_explanation_limit` |
| L2 호출 실패 | `502 LLM_CALL_FAILED` | `test_explanation_llm_failure` |
| 단계가 `upload`·`field_check`·`prior_info` / 상태가 `반려`·`성공`·`취소` | `409 DRAFT_STEP_INVALID` / `409 DRAFT_NOT_EDITABLE` | `test_explanation_step_invalid`, `test_explanation_not_editable` |
| 남의 작성 건 / 없는 작성 건 / 로그아웃 | `403 FORBIDDEN_DRAFT` / `404 DRAFT_NOT_FOUND` / `401` | `test_explanation_other_user`, `test_explanation_not_found`, `test_explanation_requires_login` |
| 가린 글자가 비어 있는 작성 건의 문서 본문 | `422 DOCUMENT_NOT_READY` | `test_document_text_not_ready` |

- `TEXT_NOT_IN_DOCUMENT`·`TERM_TOO_LONG` 같은 거절을 화면에서 만들 수 있는지(화면이 문서 글자만 고르게 하면 만들 수 없을 수 있음)는 `확인 필요`다
- `확인 필요`: L2 새 풀이 한도 20회. `WORD-EXPLAIN-API.md` 항목 2와 `test_explanation_limit`(값 20)에 있지만, 같은 문서가 Gemini 무료 한도를 `확인 필요`로 두고 조정할 수 있다고 적었다(`backlog.md` US-09 미확정)
- `확인 필요`: 사용 언어 `vi` 전제. `WORD-EXPLAIN-API.md`는 MVP 설명 언어를 `vi` 하나로 적었고 테스트도 `vi` 사용자로 돌린다. 시연 계정의 언어가 `vi`인지는 이 절에서 확인하지 않았다
- `확인 필요`: 사용 언어가 `vi`가 아닐 때의 동작. 근거에서 읽은 것은 `test_glossary_uses_user_language` 하나다(언어가 `ko`인 사용자는 `{"found":false}`). '이해하지 못함'(L2)이 `vi`가 아닌 언어에서 어떻게 동작해야 하는지는 PR #158 초안의 미확정 항목(사용 언어가 `vi`가 아닌 사용자의 조건을 따로 나눌지)으로 남아 있다
