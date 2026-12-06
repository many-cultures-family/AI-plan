# 서술형 답변 검토(F-06·US-05) 화면-서버 e2e 점검

- 작성: 이효상 (Claude 조사, t59)
- 날짜: 2026-12-07
- 목적: `stepping-stone-main`(읽기 전용) 기준으로 검토 화면(`AnswerReviewPage.jsx`)·`api/review.js`·서버 `backend/app/review.py`를 읽고 정리한 자료. 1절은 코드만 읽고 만든 **기대값**이고, 2절은 직접 눌러 보며 "실제 결과"를 채우는 점검표다.
- CLAUDE.md "Claude에게 맡기지 않는 것" 6번: 2절의 "실제 결과"·"통과 여부"는 Claude가 채우지 않는다. 각자 자기 Mac에서 직접 실행한 결과만 적는다. 실행 안 했으면 `미실행`이라고 쓴다.
- 참고 문서: `docs/api/REVIEW-PRIVACY-API.md`(서버 쪽 명세), `docs/domain/03-rules-states-llm.md`(R6·R9, L3)

## 0. 조사 중 발견한 것 (근거 카드 대상) — 확인됨

**`POST /api/drafts/{id}/review:start`를 부르는 화면 코드가 없다.** 재확인 결과 아래 둘 다 사실로 **확인됨**(2026-12-07 재검색).

1. 프론트 전체(`frontend/src`)에서 `"review:start"`·`"review/start"`·`startReview`를 문자열로 검색하면 `api/review.js:13`(주석)·`:18`(정의)·`:19`(본문) 세 줄만 나오고, 호출부는 0건이다. `fetch`/`axios`로 직접 부르는 우회 경로도 없다 — `grep -rn "fetch(\|XMLHttpRequest" frontend/src` 결과 `api/client.js:25`(공용 요청 함수 내부)와 `api/auth.js:18`(구글 로그인 전용)뿐이고, 둘 다 review와 무관하다. 즉 어떤 이름으로도, 직접 fetch로도 `review:start`는 불리지 않는다.
2. 백엔드에서 `draft.step`을 바꾸는 `UPDATE draft SET ... step = ...` 문은 전부 6곳뿐이다: `documents.py:100`(`field_check`), `documents.py:192`(`upload`, 반려 후 재업로드), `drafts.py:284`(`writing`, `:revert`), `writing.py:129`(`writing`, `writing:start`), 그리고 `review.py:72`(`review`, `review:start`)가 **유일하게 `step`을 `'review'`로 바꾸는 곳**이다. 작성 완료·저장 등 다른 엔드포인트(`writing.py`·`fields.py`·`explanations.py`)에는 `step`을 `review`로 바꾸는 경로가 없다.

→ 지금 화면 흐름대로는 **작성을 마쳐도 서버 `step`이 `review`로 바뀌지 않는다.**
- `DraftListPage.jsx`의 "답변 검토하기" 버튼(`next_action === 'REVIEW'`)은 서버 `step`이 이미 `review`일 때만 나타나므로(`drafts.py` `STEP_NEXT_ACTION`), 지금 상태로는 이 버튼 자체가 뜨지 않는다.
- `/drafts/:id/review` 주소로 직접 들어가면 `useAnswerReview.js:107`의 `getReview(draftId)`가 바로 불리는데, 서버 `step`이 아직 `writing`이면 `review.py:45`(`load_draft`)가 409 `DRAFT_STEP_INVALID`를 주고, 화면은 "이 작성 건은 지금 검토 단계가 아니에요..." 문구만 보여준다(`AnswerReviewPage.jsx:19`).
- 2절 체크리스트 1행에서 이 간극이 실제 화면에서도 똑같이 막히는지 직접 확인한다(코드 검색과 실제 동작은 다를 수 있다). 막히면 근거 카드(`docs/domain/cards/_template.md`)로 따로 남기고 PR 댓글에도 적는다.

## 1. 단계별 화면 동작 ↔ 서버 요청·응답 기대값

공통 실패(모든 단계): 401 `LOGIN_REQUIRED` · 403 `FORBIDDEN_DRAFT` · 404 `DRAFT_NOT_FOUND` · 409 `DRAFT_NOT_EDITABLE`(상태가 수정이 아님) / `DRAFT_STEP_INVALID`(단계가 다름). 문구는 `AnswerReviewPage.jsx:12` `ERROR_TEXT` 표 한 곳에서 고른다.

| 단계 | 화면 동작 | 서버 요청 | 기대 응답(성공) | 실패 시 코드 → 화면 문구 | 근거(파일:줄) |
| --- | --- | --- | --- | --- | --- |
| ① 페이지 이미지 다음 단계 (작성 완료 → 검토 진입) | 가상 작성 화면(원본 페이지 이미지 위에 입력, `WritingPage.jsx`)을 마친 뒤 검토 화면으로 들어옴. 화면 코드상으로는 `review:start`를 부르는 곳이 없어, 마운트 즉시 `useAnswerReview`가 `GET review`·`GET privacy-rules`·`GET form`·`GET prior-info`·`GET prior-info-rules`를 한 번에 호출함 | 기대: `POST /drafts/{id}/review:start` (writing→review, `reviewed_at` 비움) 뒤 `GET /drafts/{id}/review`. 실제: `review:start` 호출 자체가 없음(0절) | `review:start` 200 `{draft:{id,status:'수정',step:'review'}}` → `GET review` 200 `{fields:[{id,label,guide}]}` (서술형 칸만, 답변 값은 서버에 없음) | `FIELDS_NOT_CONFIRMED`(review:start, 입력 항목 미확정) · `DRAFT_STEP_INVALID`(단계가 writing 그대로라 GET review가 거절하는 경우, 0절 참고) | `review.js:18-30`, `review.py:59-105`, `useAnswerReview.js:103-131` |
| ② 검토 요청 (AI 검토 받기) | ReviewPanel "AI 검토 받기" 클릭 → `reviewStatus` idle→checking. 브라우저가 먼저 개인정보를 감지(`rules.current`, 서버 규칙 기반). 미결정 감지가 있으면 `PrivacyDecisionDialog`(상태 privacy)를 띄우고, 모두 결정돼야 L3 호출(loading) | `POST /drafts/{id}/review:request` body `{answers:[{form_field_id, masked_text, tokens}]}` (가린 답변만 보냄, 원문·대응표는 서버에 안 감) | 200 `{suggestions:[{form_field_id, kind(맞춤법·문법·질문 의도·보충), suggested_text, explanation}]}` | 400 `INVALID_REVIEW_REQUEST`/`ANSWERS_INCOMPLETE`/`ANSWER_EMPTY`, 404 `FIELD_NOT_FOUND`, 409 `REVIEW_LIMIT_EXCEEDED`(5회 소진), 422 `PII_REMAINING`(+걸린 칸 id), 502 `LLM_CALL_FAILED` | `review.js:33-48`, `review.py:158-241`, `useAnswerReview.js:135-171`, `AnswerReviewPage.jsx:12-28` |
| ③ 최종 확인 (완성하기) | `reviewed && !stale && 미결정 제안 0 && 작성 쪽 남은 조건 0`일 때만 "완성하기" 활성화. 제안마다 "반영"/"무시"(그대로 두기) 버튼으로 결정해야 미결정이 0이 됨(`AnswerReviewCard.jsx:116-117`) | `POST /drafts/{id}:complete` body `{remaining_required, unacknowledged_mismatches, undecided_suggestions, undecided_privacy}` (브라우저가 센 숫자만, 값은 안 보냄) | 숫자 4개 모두 0 → 200 `{draft:{id,status:'성공',step:'review'}}`. 화면은 성공 시 바로 `/drafts` 목록으로 이동 | 하나라도 0 아님 → 200(에러 아님) `{draft:{...,status:'반려',reject_reason:'CONDITION_UNMET'}}` (목록 화면에서 "완성 조건이 아직 남아 있어요" 문구로 보임, `rejectReason.js:7`). `reviewed_at` 없음(검토 요청 통과 이력 없음) → 409 `REVIEW_NOT_DONE` | `review.js:50-60`, `review.py:296-347`, `useAnswerReview.js:228-247`, `App.jsx:167`, `utils/rejectReason.js:7` |
| ④ 되돌리기 | 작성 목록(`DraftListPage.jsx`) "작성중" 탭 카드의 "다시 작성하기" 버튼. `status=수정, step=review`인 건에만 보이고, 확인 창 없이 바로 호출함(`DraftListPage.jsx:266`) | `POST /drafts/{id}:revert` body `{to:'writing'}` | 200 `{id,status:'수정',step:'writing',next_action:'WRITING'}` | 서버 `step`이 `review`가 아니면(이미 되돌렸거나 애초에 writing) 409 `REVERT_NOT_ALLOWED` → "지금 단계에서는 되돌릴 수 없어요. 목록을 새로 불러왔어요." | `drafts.js:46-47`, `drafts.py:249-300`, `DraftListPage.jsx:103-124` |
| ⑤ 되돌린 뒤 다시 검토 | ④로 돌아간 뒤 다시 작성 화면을 거쳐 검토 화면 재진입(①과 같은 경로) | ①과 동일하게 `review:start`(이번엔 호출돼야 `reviewed_at`을 다시 비움) 필요 → `GET review` → `review:request` | `review:start`는 `fields_confirmed_at`이 있으면 200. `review:request`의 `review_count`는 되돌리기 전 누적치에서 이어서 센다(서버가 초기화 안 함, `drafts.py:281` 주석) | 이미 5회를 다 쓴 작성 건이면 되돌린 뒤에도 바로 409 `REVIEW_LIMIT_EXCEEDED`. ①의 간극(`review:start` 미호출)이 재현되는지도 같이 확인 | `drafts.py:251,281`, `review.py:21-22,198-199` |

## 2. 손으로 채우는 점검표

실행 안 한 칸은 비워 두지 말고 `미실행`이라고 쓴다. "AI가 완료라고 답함"은 확인이 아니다 — 자기 Mac에서 직접 눌러 본 결과만 적는다.

| # | 단계 | 할 일 | 기대 결과 | 실제 결과 | 통과 여부 | 비고 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | ①의 간극 확인 | 입력 항목 확정까지 마친 작성 건으로 가상 작성(writing)을 끝낸 뒤, 작성 목록에서 "답변 검토하기" 버튼이 뜨는지, 또는 주소창에 `/drafts/{id}/review`를 직접 쳐서 들어가 보기 | 0절 분석이 맞다면 버튼이 안 뜨거나, 직접 들어가면 409 `DRAFT_STEP_INVALID` 문구가 보임 | | | 막히면 근거 카드로 남기고 PR에 공유 |
| 2 | EasyOCR 첫 실행 모델 다운로드 | `~/.EasyOCR` 폴더를 비우거나 처음 켜는 상태에서 서버를 켜고 문서를 업로드해 인식을 돌림(서버 콘솔 로그 확인) | 처음 실행이라 `~/.EasyOCR`에 모델 약 95MB를 내려받음(`requirements.txt` 주석). 네트워크가 없거나 SSL 인증 실패 시 다운로드가 막혀 인식 요청이 오래 걸리거나 실패로 끝남 | | | SSL 오류 문구가 뜨면 전체 메시지를 그대로 적어 둔다(키·경로 등 민감정보 없는지 확인 후). 반려 사유 `OCR_FAILED`로 끝나는지도 확인 |
| 3 | 검토 요청(②) 정상 경로 | 서술형 칸이 있는 작성 건에서 "AI 검토 받기" 클릭 → (개인정보 감지되면 모달에서 결정) → 결과 확인 | `suggestions` 목록이 칸별로 붙어서 보임. 반영/무시를 고르기 전엔 "완성하기"가 꺼져 있음 | | | |
| 4 | L1 타임아웃 (`app/llm.py:252`) | `fields:infer`(입력 항목 분석) 호출 시 20초 안에 Gemini 응답이 없는 상황을 재현. **실제 Gemini 호출은 하지 않음** — 로컬에서 재현하려면 ⓐ 아웃바운드 네트워크를 막아 둔 채(방화벽/하st 차단 등) 요청을 보내거나 ⓑ `tests/`에 `urllib.request.urlopen`을 모킹해 `TimeoutError`를 던지는 단위 테스트를 추가해 확인 | 20초 뒤 `LLMCallError` → 502 `LLM_CALL_FAILED`. 화면은 "AI가 항목을 찾지 못했어요. 잠시 후 다시 시도해 주세요." (`FieldCheckPage.jsx:31`), 상태·단계는 그대로라 재시도 가능 | | | 실측 시 실제로 20초(±) 걸리는지 시간도 적어 둔다 |
| 5 | L3 타임아웃 (`app/llm.py:252`) | 검토 요청(②) 호출 시 같은 방식으로 20초 타임아웃 재현 | 502 `LLM_CALL_FAILED` → 화면 "AI 검토를 받지 못했어요. 잠시 후 다시 시도해 주세요." (`AnswerReviewPage.jsx:15`). `review_count`는 올라가지 않음(호출부가 실패로 처리, `review.py:223-228`) | | | |
| 6 | Gemini 429/503 응답 | L1·L3 호출 시 Gemini가 429(rate limit)나 503(서버 과부하)을 돌려주는 상황 재현. `urllib.request.urlopen`은 2xx 아닌 응답에 `HTTPError`(=`URLError` 하위)를 던지므로 `llm.py:254`의 `except`가 그대로 잡음. **실제 Gemini 호출 없이** 확인하려면 단위 테스트에서 `urlopen`을 모킹해 `HTTPError(code=429)`/`HTTPError(code=503)`을 던지게 하고 `review_answers`/`infer_fields`가 `LLMCallError`를 내는지 본다 | 429든 503이든 서버는 원인을 구분하지 않고 **같은 502 `LLM_CALL_FAILED`** 하나로만 응답 → 화면 문구도 L1·L3 각각 4·5행과 동일하게 뜸(원인별로 다른 문구는 없음) | | | 코드상 기대이며, 네트워크 재현이 아니라 단위 테스트로 검증한 경우 "비고"에 방법을 적는다 |
| 7 | 최종 확인(③) 성공 경로 | 미결정 제안 0, 작성 쪽 남은 조건 0으로 맞춘 뒤 "완성하기" | `status`가 `성공`으로 바뀌고 작성 목록으로 이동, "검토완료" 탭에 보임 | | | |
| 8 | 되돌리기(④) | 검토 단계(step=review)인 작성 건에서 "다시 작성하기" 클릭 | 작성 화면으로 돌아감, 목록에 "작성 단계로 돌아갔어요..." 토스트 | | | |
| 9 | 되돌린 뒤 다시 검토(⑤) | 8번 직후 다시 작성 → 검토 화면 재진입 → 검토 요청 | 1번과 같은 간극이 재현되는지, 재현되지 않는다면 `review_count`가 되돌리기 전 값에서 이어지는지 확인 | | | 5회를 이미 다 쓴 건으로 테스트하면 409 재현이 쉬움 |

## 3. 로컬 실행 명령 (정리만, 지금 실행하지 않음)

Python은 `~/Desktop/stepping-stone/backend/.venv/bin/python3`(3.14)을 쓴다. `uvicorn`도 같은 가상환경(`.venv/bin/uvicorn`)에 있다. **5000번 포트는 쓰지 않는다**(Mac AirPlay 사용 중, CLAUDE.md).

### 백엔드 (포트 8080)

```bash
cd ~/Desktop/stepping-stone/backend
# backend/.env (gitignore 대상)에 GEMINI_API_KEY·GEMINI_MODEL·GOOGLE_CLIENT_ID 등을 채워 둔 뒤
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
- 린트: `~/Desktop/stepping-stone/backend/.venv/bin/python3 -m ruff check` / `ruff format --check`, `cd frontend && npm run lint`
