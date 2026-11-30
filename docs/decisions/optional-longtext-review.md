# 선택 서술형 칸을 비워 둔 작성 건의 검토 정책

- 작성일: 2026-11-30
- 결정일: 2026-11-30
- 결정 방법: 리더 안건으로 올리고, 팀이 테크 리드 기술안을 채택 (`docs/decisions/l1-direction-and-optional-long-text.md` 2절, PR #147)
- 참석자: 확인 필요
- 기록: 박승목 (tmdahr). 근거 줄 번호는 `stepping-stone` main(`c5f6372`) 기준으로 다시 열어 확인함. 내용 확인은 박승목이 할 일

## 결정

**빈 선택 서술형 칸(`required`가 거짓)은 L3에 보내지 않고 통과시킨다.** 화면은 지금처럼 모든 서술형 칸을 보내고, 서버가 빈 선택 칸만 L3 목록에서 뺀다. 빈 필수 칸은 지금처럼 `400 ANSWER_EMPTY`다.

- 결정 내용·이유·변경 범위(담당자 포함)는 `docs/decisions/l1-direction-and-optional-long-text.md` 2절이 기준이다. 여기에는 옮겨 적지 않는다
- 이 문서는 그 결정의 안건 기록이다. 아래 "왜 결정이 필요했나"의 근거 줄 번호와 "후보별 영향" 표를 보충 자료로 남긴다

## 왜 결정이 필요했나

필수가 아닌(`form_field.required`가 거짓인) 서술형 칸을 비워 둔 작성 건은 지금 코드로는 `성공`으로 갈 방법이 없다. 아래 사실이 겹쳐서 생긴다.

| # | 사실 | 근거 위치 |
| --- | --- | --- |
| 1 | 검토 대상은 `format_code`=`long_text`인 칸 전부이고, `required`로 거르지 않는다 | `stepping-stone/backend/app/review.py` 50~56행 (`long_text_fields`) |
| 2 | 검토 요청에는 서술형 칸이 하나도 빠짐없이 한 번씩 들어와야 한다. 빠지거나 겹치면 `400 ANSWERS_INCOMPLETE` | `review.py` 177~184행 / `docs/api/REVIEW-PRIVACY-API.md` 69행(항목 3 입력 검사 ②) |
| 3 | 들어온 답변 중 하나라도 `masked_text`가 비었거나 공백뿐이면 `400 ANSWER_EMPTY` | `review.py` 185~186행 / `REVIEW-PRIVACY-API.md` 70행(항목 3 "빈 답변") |
| 4 | `reviewed_at`은 검토 요청이 성공해야만 채워진다. 예외는 서술형 칸이 0개인 작성 건(`answers: []`)뿐이다 | `review.py` 188~191행, 239~246행(`_mark_reviewed`), 235행 / `REVIEW-PRIVACY-API.md` 78행(항목 3 "서술형 칸이 없으면") |
| 5 | 최종 확인(`:complete`)은 `reviewed_at`이 비어 있으면 `409 REVIEW_NOT_DONE`으로 받지 않는다 | `review.py` 301~302행 / `REVIEW-PRIVACY-API.md` 105행(항목 5 동작) |
| 6 | 화면도 빈 답변이 하나라도 있으면 검토 요청 버튼을 막는다 | `stepping-stone/frontend/src/pages/AnswerReviewPage.jsx` 93~96행(`emptyAnswers`, `canRequest`), 233~234행(경고 문구), 241행(`disabled={!canRequest}`) |
| 7 | 이 동작의 근거로 US-05 인수 조건을 든다 | `docs/requirements/backlog.md` 134행 "서술형 답변을 비워놓으면 검토를 거절한다" / `AnswerReviewPage.jsx` 94행 주석 / `REVIEW-PRIVACY-API.md` 70행 |

결과: 1~5에 따라 선택 서술형 칸을 비워 두면 검토 요청이 `ANSWERS_INCOMPLETE`(칸을 빼고 보냄) 또는 `ANSWER_EMPTY`(빈 값으로 보냄)로 거절되고, `reviewed_at`이 채워지지 않아 `:complete`도 `REVIEW_NOT_DONE`으로 막힌다. 6에 따라 화면에서는 요청 자체를 보낼 수 없다.

함께 볼 곳: R9는 성공 조건을 "**필수** 항목이 모두 입력"으로 적는다 (`docs/domain/03-rules-states-llm.md` 20행). 선택 칸을 비워 둔 것이 R9를 어기는지, 지금 동작이 R9보다 엄격한 것인지는 팀이 판단할 부분이다.

## 후보

| 안 | 내용 | 결정 문서(`l1-direction-and-optional-long-text.md` 2절)의 이름 |
| --- | --- | --- |
| A | 지금 동작 유지. 서술형 칸은 `required`와 관계없이 전부 필수로 본다 (US-05 인수 조건 문구와 일치) | (없음) |
| B | `required`가 거짓인 서술형 칸이 비어 있으면 그 칸을 검토 요청에서 빼도 되게 허용한다. 서버와 화면이 모두 바뀐다 | A. 빼고 보내기 허용 |
| **C (채택)** | 빈 칸은 L3에 보내지 않고 검토를 통과시킨다 (`reviewed_at`은 채운다). 채택안은 **선택 칸에만** 적용하고 빈 필수 칸은 `ANSWER_EMPTY`로 둔다 | **B. 보내되 L3에서 제외 (채택)** |

> 안건을 올릴 때의 C는 빈 칸 전체를 통과시키는 안이었다. 채택된 안은 이를 선택 칸으로 좁혔으므로, 아래 표의 C 열은 채택된 모양(선택 칸만)으로 적는다.

### 후보별 영향

| 비교 항목 | A (유지) | B (선택 칸 빼기 허용) | C (채택: 빈 선택 칸은 L3에 안 보내고 통과) |
| --- | --- | --- | --- |
| 서버 변경 (`review.py`) | 없음 | ② 비교에서 `required`가 거짓인 칸은 빠져도 통과시킨다. `long_text_fields`(50~56행)가 `required`도 읽어야 한다 | `long_text_fields`(50~56행)가 `required`도 읽는다. `ANSWER_EMPTY`(185~186행)는 필수 칸에만 적용하고, 빈 선택 칸은 L3 입력에서 뺀다. 남는 답변이 없으면 L3 없이 `reviewed_at`을 채운다(188~191행과 같은 처리). `ANSWERS_INCOMPLETE`(177~184행)와 ⑤ 다시 검사는 그대로 |
| 화면 변경 (`AnswerReviewPage.jsx`, `useAnswerReview.js`) | 없음 | `canRequest`(96행)가 필수 칸의 빈 답변만 막아야 한다. 요청을 만드는 쪽(`useAnswerReview.js`)이 비어 있는 선택 칸을 빼고 보내야 한다. 칸 목록 응답(`review.py` 95~105행 `get_review`)에 지금 `required`가 없어 화면이 필수 여부를 알려면 응답에 더해야 한다 | `emptyAnswers`·`canRequest`(93~96행)가 필수 칸의 빈 답변만 세고, 233~234행 경고와 빈 선택 칸 안내(문구 `미정`)를 바꾼다. 칸 목록 응답(`review.py` 95~105행 `get_review`)에 지금 `required`가 없어 화면이 필수 여부를 알려면 응답에 더해야 한다 |
| 테스트 변경 | 없음 | `test_us05_review_request.py` 212~231행(`ANSWERS_INCOMPLETE`)에 선택 칸을 빼는 경우 추가 | `test_us05_review_request.py` 249~253행(`test_review_request_answer_empty`)은 필수 칸 경우로 유지. 빈 선택 칸 + 채운 칸, 모든 칸이 빈 선택 칸 경우 추가 |
| 명세 변경 (`REVIEW-PRIVACY-API.md` 항목 3) | 없음 | 69행 ②의 "하나도 빠짐없이" 문구 | 70행 "빈 답변" 행 (필수 칸만), 78행 "서술형 칸이 없으면"의 L3 없이 검토 완료 조건 |
| 인수 조건 변경 필요 (US-05, 팀이 직접 고침) | 없음 | 134행 "서술형 답변을 비워놓으면 검토를 거절한다"를 필수·선택으로 나눠야 할 수 있음 | 134행 "서술형 답변을 비워놓으면 검토를 거절한다"가 필수 칸에만 맞게 됨. 문구를 고칠지는 팀 |
| 서버 미저장 결정과의 충돌 | 없음 | 없음. 서버가 보는 `required`는 이미 서버에 있는 `form_field` 값이다 | 없음. 빈 답변도 저장하지 않는다 |
| 남는 위험 | 선택 칸을 비워 두려는 사용자는 성공으로 갈 수 없다. 검토를 받으려면 선택 칸에도 무언가를 써야 한다 | `form_field.required`는 비어 있을 수 있는 칸이다(`stepping-stone/backend/app/db.py` 73행 `required INTEGER`). 비어 있는 경우를 필수로 볼지 선택으로 볼지 `확인 필요`. 브라우저가 내용 있는 선택 칸을 빼고 보내면 그 칸은 서버 재검사·L3 검토를 거치지 않는다(개인정보가 서버로 가지는 않음) | `form_field.required`는 비어 있을 수 있는 칸이다(`db.py` 73행 `required INTEGER`). 비어 있는 경우를 필수로 볼지 선택으로 볼지 `확인 필요`. 빈 선택 칸은 L3 검토를 받지 않는다 |

## 이 결정으로 바뀌는 것

| 문서·코드 | 바꿀 내용 | 고칠 사람 |
| --- | --- | --- |
| `stepping-stone` `review.py`, `AnswerReviewPage.jsx`, 테스트 | 위 표 C 열 | `l1-direction-and-optional-long-text.md` 2절 "변경 범위"의 담당자 |
| `REVIEW-PRIVACY-API.md` 항목 3 (70·78행) | `ANSWER_EMPTY`를 필수 칸으로 한정, 빈 선택 칸 처리 | 담당자 (같은 문서 "반영할 곳") |
| `backlog.md` US-05 인수 조건 (134행) | 필수 칸에만 맞는 문구가 됨. 고칠지 | 팀 (인수 조건은 팀이 직접 씀) |

## 아직 정하지 않은 것

- `form_field.required`가 비어 있는(NULL) 서술형 칸을 필수로 볼지 선택으로 볼지 (`db.py` 73행)
- 빈 선택 칸 안내 문구 (`l1-direction-and-optional-long-text.md` 2절, `미정`)
