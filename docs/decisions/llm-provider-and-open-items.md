# LLM 제공자 변경과 미결정 안건 4건

- 작성일: 2026-12-03
- 결정일: 2026-12-03
- 결정 방법: 리더 결정 (팀에 공지 후 이견이 없으면 확정)
- 참석자: 박승목
- 기록: 박승목 (tmdahr). 코드 근거 줄 번호는 `stepping-stone` main(`c6010cf`, PR #91 병합 뒤) 기준, 문서 근거 줄 번호는 이 저장소 main(`4b246f8`) 기준으로 열어 확인함

> 이 문서는 안건 4건의 후보와 영향, 리더 결정을 기록한다. 정하지 않은 칸은 `미정`으로 둔다 (안건 3, 1 g temperature 등). 결정은 팀이 한다 (`CLAUDE.md` 맡기지 않는 것 1번 "최종 결정").

> `stepping-stone` main 상태 주의: PR #91이 PR #86(t54 선택 서술형 칸 화면)과 PR #90(t56 L1 재현 테스트)을 되돌렸다. 그래서 아래 근거에서 t54 화면 코드와 t56 테스트는 main에 없고, 되돌리기 전 커밋(`b2e0b9c`, `ada8b6c`)을 따로 적는다.

## 안건 1. LLM 제공자를 Gemini에서 OpenAI로 바꾸기

### 왜 결정이 필요한가

팀은 Gemini 키 대신 OpenAI 키를 쓰기로 했고, 박승목은 그 키로 호출이 성공하는 것을 확인했다. 그런데 서버 코드, 테스트, 문서는 모두 Gemini 호출 방식과 Gemini 무료 티어를 전제로 쓰여 있다. 바꾸려면 아래 a~g를 각각 정해야 한다.

선생님이 이 키를 쓰라고 하셔서 OpenAI를 쓴다.

OpenAI로 확인한 호출:

| 대상 | 확인한 것 |
| --- | --- |
| 키 연결 | 호출이 성공하는 것만 확인함 (확인한 사람 박승목). 사용한 모델과 날짜: 확인 안 함 |
| L1 (입력 항목 추론) | 확인 안 함 |
| L2 (쉬운 풀이) | 확인 안 함 |
| L3 (서술형 검토) | 확인 안 함 |

### 지금 상태 (근거 위치)

**호출 코드** (`stepping-stone/backend/app/llm.py`)

| 무엇 | 근거 위치 |
| --- | --- |
| Gemini 주소 `https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` | 8~10행 (`GEMINI_URL_TEMPLATE`) |
| 호출 함수 `_call_gemini(prompt, schema=None)`. 키는 주소 뒤 `?key=`로 붙인다 | 231~259행, 키 238행 |
| 요청 형식: `contents: [{parts: [{text}]}]`, `generationConfig: {responseMimeType: "application/json", responseSchema}` | 239~247행 |
| 응답 경로: `payload["candidates"][0]["content"]["parts"][0]["text"]` | 258행 |
| HTTP 호출은 표준 라이브러리 `urllib.request`로 직접 한다 (SDK 없음). 제한 시간 20초 | 5~6행(import), 248~253행 |
| `_call_gemini`를 부르는 곳: L1 `infer_fields`, L2 `explain_text`, L3 `review_answers` | 91행, 282행, 357행 |
| 파일 머리 주석에 "Gemini 호출은 서버 코드 중 이 파일에서만", "모델명은 .env(GEMINI_MODEL)에서만" | 1~2행 |

**응답 스키마** (Gemini `responseSchema` 방식: `type` 값이 대문자 `ARRAY`·`OBJECT`·`STRING`·`BOOLEAN`·`INTEGER`·`NUMBER`, 빈 값 허용은 `"nullable": True`)

| 호출 | 이름 | 근거 위치 |
| --- | --- | --- |
| L1 | `RESPONSE_SCHEMA` | `llm.py` 39~69행 (주석 36~38행, `nullable` 54행) |
| L2 | `EXPLAIN_SCHEMA` | `llm.py` 265~269행 |
| L3 | `REVIEW_RESPONSE_SCHEMA` | `llm.py` 326~338행 (`nullable` 333행) |

**`GEMINI_API_KEY`·`GEMINI_MODEL`이 쓰이는 파일** (`stepping-stone` 전체 grep)

| 파일 | 줄 |
| --- | --- |
| `backend/app/llm.py` | 2, 233, 234, 236 |
| `backend/tests/test_llm.py` | 10, 11, 111, 112 |
| `backend/.env.example` | 14, 16 (13·15행 주석이 "이름만 예약, 이번에는 쓰지 않음"으로 남아 있음) |
| 루트·`backend/` `README.md` | 없음 |
| 루트 `.env.example` | 파일 없음 |
| `scripts/` | `stepping-stone`에는 없음. 이 저장소 `scripts/l3_token_check.py` 17~18행, 33~35행 (사용 예에 모델명 `gemini-3.5-flash`) |

이름은 아니지만 Gemini가 적힌 `stepping-stone` 파일: `frontend/README.md` 57행, `frontend/.env.example` 3행, `frontend/src/api/client.js` 3행, `backend/app/fields.py` 97행 (주석).

**테스트**

- `_call_gemini`를 `monkeypatch.setattr`로 바꾸는 곳: 2개 파일 16곳
  - `backend/tests/test_llm.py` 14곳: 18, 35, 44, 60, 77, 99, 149, 168, 195, 222, 229, 314, 350, 368행
  - `backend/tests/test_f05_explanations.py` 2곳: 271, 284행
- `_call_gemini`를 직접 부르고 요청 본문을 확인하는 테스트: `test_llm.py` 110~138행 `test_llm_call_gemini_requests_json_response_format`. 가짜 응답을 `candidates` 모양으로 만들고(122~125행), `generationConfig.responseMimeType`과 `responseSchema`가 있는지 본다(135~138행)
- 그보다 위 함수(`infer_fields`, `explain_text`, `review_answers`)를 바꾸는 테스트는 호출 방식과 무관하다: `test_us03_reanalysis.py` 10곳, `test_us05_review_request.py` 2곳, `test_f05_explanations.py` 2곳, `test_f03_prior_info_key.py` 1곳

**Gemini가 적힌 문서** (이 저장소, `grep -i gemini` 줄 수)

| 문서 | 줄 수 | 주요 위치 |
| --- | --- | --- |
| `CLAUDE.md` | 3 | 11행(스택 "LLM은 Gemini 무료 티어"), 44행(환경변수), 106행 |
| `docs/STACK.md` | 5 | 33, 38, 41, 71, 74행 |
| `docs/SETUP-PLAN.md` | 3 | 36, 95, 114행 |
| `docs/api/FIELD-CHECK-API.md` | 2 | 34, 41행 |
| `docs/api/REVIEW-PRIVACY-API.md` | 1 | 196행 |
| `docs/api/WORD-EXPLAIN-API.md` | 3 | 49, 50, 121행 |
| `docs/privacy/data-flow.md` | 6 | 18, 48, 76, 81, 108, 113행 |
| `docs/privacy/l3-masking.md` | 5 | 11, 19, 88, 117, 131행 |
| `docs/privacy/pii-items.md` | 1 | 13행 (표 머리 "Gemini 전송") |
| `docs/domain/LLM-comparison.md` | 11 | 241행, 334행("L1~L3 호출을 Gemini로 유지할지 Groq로 옮길지 … 미정") 등 |
| `docs/requirements/backlog.md` | 1 | 251행 |

`docs/domain/ai-check-log.md`의 Gemini 언급은 그때 있었던 일의 기록이라 제공자를 바꿔도 고치지 않는다.

**의존성**: `llm.py`가 `urllib`로 직접 호출하므로 지금 LLM용 패키지는 `backend/requirements.txt`에 없다. 같은 방식으로 OpenAI를 부르면 `requirements.txt`(공유 파일, `CODE-STYLE.md` 규칙 4, 테크리더만 고침)는 바뀌지 않는다. OpenAI SDK를 쓰면 `requirements.txt`를 바꾸는 공유 파일 PR이 하나 더 필요하다.

### 결정할 항목

#### a. 호출 함수 이름

| 후보 | 영향 |
| --- | --- |
| `_call_gemini` 유지 | 테스트 변경 없음. 함수 이름과 실제 제공자가 달라진다 |
| `_call_llm` 등으로 변경 | 위 16곳 monkeypatch와 110~138행 테스트의 이름을 바꿔야 한다. `CODE-STYLE.md` 규칙 7("테스트의 기대값을 구현에 맞춰 바꾸지 않는다", 확인 방법 "`git diff`에 tests가 없다")과 담당 폴더 규칙(`backend/tests/`는 테스트 담당) 때문에 구현 PR에서 테스트를 같이 고칠 수 없다. 테스트 PR이 먼저 병합되어야 한다 |

어느 쪽이든 110~138행 테스트는 요청 본문(`generationConfig`)과 응답 모양(`candidates`)을 직접 확인하므로, 요청·응답 형식을 OpenAI 방식으로 바꾸면 이 테스트는 이름과 관계없이 바뀌어야 한다.

결정: `_call_llm`으로 변경

#### b. 모델명

- 모델명은 코드에 적지 않고 `.env`에서만 읽는 규칙(`llm.py` 1~2행, `CLAUDE.md` 44행)은 유지한다는 전제로 정리한다
- L1·L2·L3에 같은 모델을 쓸지: `미정`. 지금 코드는 `GEMINI_MODEL` 하나를 세 호출이 같이 쓴다(233~234행)

**이 키로 쓸 수 있는 모델**

박승목이 `/v1/models`로 조회한 결과를 전달받아, 텍스트 생성 후보만 정리했다. 이미지, 음성, 임베딩, 실시간, healthcare 모델은 L1~L3에 쓰지 않으므로 표에서 뺐다. 종료 예정일은 조회 결과의 `shutdown_date` 값이다.

| 종료 예정일 (`shutdown_date`) | 모델 |
| --- | --- |
| 2026-12-11 | gpt-5, gpt-5-mini, gpt-5-nano, gpt-5-pro, o3 |
| 2027-01-14 | gpt-4o, gpt-4o-mini, gpt-4.1, gpt-4.1-mini |
| 2027-04-01 | gpt-5.1, gpt-5.4-nano |
| 없음 (null) | gpt-5.2, gpt-5.4, gpt-5.4-mini, gpt-5.5, gpt-5.6-luna, gpt-5.6-terra, gpt-5.6-sol, gpt-6 계열(gpt-6-luna, gpt-6-astra, gpt-6-sol, gpt-6.1-terra, gpt-6.1-sol, gpt-6.2-sol, gpt-6.2-astra 등) |

- 위 종료 예정일은 OpenAI 지원 중단 안내 페이지(https://developers.openai.com/api/docs/deprecations, 2026-12-03 확인)의 예정 표와 같다. 표에 gpt-5.4와 gpt-5.4-mini는 모델 단위로 올라 있지 않다. 다만 "EU data residency"와 `service_tier: fast`·`priority`를 함께 쓰는 GPT-5.2·GPT-5.4·GPT-5.4 mini 사용은 2027-01-11 종료로 올라 있다
- gpt-5.5 이후 모델과 gpt-6 계열은 이 문서에서 사양과 가격을 확인하지 못했다

**결정: gpt-5.4-mini**

- 결정: gpt-5.4-mini (박승목 결정, 결정일은 확인 필요)
- 결정 방법: 리더 결정
- 종료 예정일이 없는 모델을 쓰는 이유: 프로젝트 기간 중 모델이 종료되어 호출이 끊길 위험을 줄이기 위해서다
- 베트남어·한국어 품질은 아직 실측하지 않았다. t75 실측 결과가 나쁘면 모델을 다시 정한다

공식 문서에서 확인한 gpt-5.4-mini 사양 (2026-12-03 확인):

| 항목 | gpt-5.4-mini | 출처 |
| --- | --- | --- |
| 구조화 응답 (Structured Outputs) | 지원 기능 목록에 있음 | 모델 페이지 |
| 가격 (100만 토큰, 입력 / 캐시 입력 / 출력) | $0.75 / $0.075 / $4.50 | 모델 페이지, 가격 페이지 |
| 컨텍스트 길이 | 400,000 (최대 입력 272,000) | 모델 페이지 |
| 최대 출력 토큰 | 128,000 | 모델 페이지 |
| `reasoning.effort` 값 / 기본값 | none, low, medium, high, xhigh / 기본 none | 모델 페이지 |
| temperature를 받는지 | 확인 필요 (모델 페이지·가격 페이지·추론 가이드에서 찾지 못함) | 같음 |
| 종료 예정 안내 | 없음 | 모델 페이지, 지원 중단 안내 페이지 |
| 베트남어·한국어 품질 | 확인 필요 (실측 전) | 없음 |

출처 URL:

- https://developers.openai.com/api/docs/models/gpt-5.4-mini
- https://developers.openai.com/api/docs/pricing
- https://developers.openai.com/api/docs/deprecations
- https://developers.openai.com/api/docs/guides/reasoning (기본 추론 강도는 모델마다 다르다고 적고, gpt-5.5는 기본 medium이라고 적음)

박승목이 참고한 제3자 다국어 점수는 추론 강도를 가장 높게 둔 설정으로 잰 값이라, 기본 설정(none)에서 같은 품질이 나온다고 볼 수 없다.

결정: gpt-5.4-mini (박승목 결정, 결정일은 확인 필요). 결정 방법: 리더 결정

#### c. 환경변수 이름

| 후보 | 영향 |
| --- | --- |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | `llm.py` 233~236행, `test_llm.py` 10·11·111·112행, `backend/.env.example` 13~16행, 이 저장소 `CLAUDE.md` 44행·`SETUP-PLAN.md` 95행·`scripts/l3_token_check.py` 17~18행을 같이 바꿔야 한다 |
| 제공자 이름이 없는 이름 (예: `LLM_API_KEY`, `LLM_MODEL`) | 바꿀 곳은 위와 같다. 다음에 제공자를 다시 바꿀 때 이름은 그대로 둘 수 있다 |
| `GEMINI_*` 이름 유지 | 코드 변경은 없지만 이름과 실제 제공자가 달라진다 |

`CLAUDE.md` 44행은 이름 확정을 "확인 필요"로 두고 있다.

결정: `OPENAI_API_KEY`, `OPENAI_MODEL`

#### d. 비용 상한과 키 공유 방식

`STACK.md`의 무료 전제가 깨지는 위치:

| 위치 | 지금 적힌 것 |
| --- | --- |
| `docs/STACK.md` 22행 | "비용: 무료만" |
| `docs/STACK.md` 33행 | "LLM: Gemini 무료 티어 (한도 확인 필요)" |
| `docs/STACK.md` 41행 | "비용·무료 한도: Gemini 무료 티어 사용 (한도 확인 필요)" |
| `docs/STACK.md` 71행 | 위험 "무료 티어 호출 한도 확인 필요" |
| `docs/STACK.md` 75행 | 위험 "무료 한도·모델명 문제로 시연 중 호출 실패 가능" |
| `CLAUDE.md` 11행 | "LLM은 Gemini 무료 티어" |

월 비용 상한과 키 공유 조건: 확인하지 않음

결정: `미정`

#### e. 호출 횟수 한도 재검토

| 값 | 코드 위치 | 정한 근거 (문서) |
| --- | --- | --- |
| L2 `MAX_EXPLANATION_COUNT = 20` | `stepping-stone/backend/app/explanations.py` 24행 | `docs/api/WORD-EXPLAIN-API.md` 50행: "20회는 샘플 신청서 칸 수(10개 안팎)의 두 배로 잡은 값이고, Gemini 무료 한도는 `확인 필요`라 확인 뒤 조정한다". 121행, `backlog.md` 251행에 "Gemini 무료 한도에 맞춰 조정할지"가 남아 있음 |
| L3 `MAX_REVIEW_COUNT = 5` | `stepping-stone/backend/app/review.py` 22행 | `docs/api/REVIEW-PRIVACY-API.md` 75행: F-02 재분석 한도 3회에 맞추고 "서술형은 답변을 고칠 때마다 다시 검토해야 해서 2회 더 둠". Gemini 무료 한도를 근거로 든 문장은 찾지 못함 |

즉 20회는 Gemini 무료 한도를 확인한 뒤 조정하기로 한 임시값이고, 5회는 무료 한도와 관계없이 정한 값이다.

| 후보 | 영향 |
| --- | --- |
| 둘 다 유지 | 코드·테스트 변경 없음. 비용 상한(d)과 맞는지는 확인 필요 |
| 비용 상한에 맞춰 조정 | 상수 2개와 관련 테스트, `WORD-EXPLAIN-API.md` 50행, `REVIEW-PRIVACY-API.md` 75행을 바꿔야 한다. 한 작성 건의 호출 비용은 확인 필요 |

결정: 20회(L2)와 5회(L3)를 그대로 유지

#### f. 개인정보 처리

LLM으로 나가는 것 (`llm.py`의 함수 설명과 `data-flow.md` 기준):

| 호출 | 나가는 것 | 근거 |
| --- | --- | --- |
| L1 | 서버가 가린 문서 글자(`masked_text`)와 언어 | `llm.py` 77~91행, `data-flow.md` 18행 |
| L2 | 가린 문서 글자 안에서 고른 단어·문장, 용어 사전 설명, 언어 | `llm.py` 275~285행 함수 설명 |
| L3 | 칸 id, 칸 이름, 질문 안내문, 브라우저가 토큰으로 가린 답변, 언어 | `llm.py` 341~357행 함수 설명, `l3-masking.md` 11행 |

`docs/privacy/`의 Gemini 전제: `data-flow.md` 18행(외부 Gemini API), 76행, 81행 표 머리, 113행(#6 "Gemini 무료 티어의 입력 데이터 처리", 확인 필요), `l3-masking.md` 11·19·88·117·131행, `pii-items.md` 13행 표 머리. `LLM-comparison.md` 107·233·288행은 Gemini 무료 티어 약관 내용을 근거로 들고 있다.

OpenAI 데이터 이용·보관 정책: 공식 문서 3곳에서 확인함(2026-12-08, 표 7번). 선생님 키·계정의 개별 설정(승인 여부, 프로젝트 지역, 계정 종류)은 확인하지 않음

확인한 질문과 답 (2026-12-08):

| # | 질문 | 답 |
| --- | --- | --- |
| 1 | API로 보낸 입력·출력을 모델 학습에 쓰는지, 기본값과 끄는 방법 | API로 보낸 입력·출력은 2023-03-01부터 모델 학습에 쓰이지 않는다. 사용자가 명시적으로 공유(opt-in)를 선택한 경우만 예외다. 기본값이 쓰지 않음(enterprise-privacy "By default, we do not use your business data for training")이어서 끄는 작업은 필요 없다. |
| 2 | 입력·출력을 얼마나 보관하는지 (남용 감시용 보관 포함) | 남용 감시 로그에 기본으로 최대 30일 보관한다(법적 요구나 위해 방지가 필요하면 더 길어질 수 있다). /v1/chat/completions는 추가 저장(Application state)이 없고 예외로 오디오 출력 1시간, 프롬프트 캐시 24시간(GPU 로컬)이 있다. /v1/responses는 기본으로, 또는 store를 true로 두면 응답 데이터(Application state)를 30일 저장한다. store의 기본값 자체는 페이지에 적혀 있지 않다(확인 필요). ZDR이면 store는 항상 false로 본다. llm.py는 /v1/chat/completions를 쓴다(`stepping-stone` main `backend/app/llm.py` 10행 `OPENAI_CHAT_URL`, #102 병합). |
| 3 | 보관하지 않는 설정(무보관)을 쓸 수 있는지, 조건은 무엇인지 | 가능하지만 기본이 아니다. Zero Data Retention(ZDR) 또는 Modified Abuse Monitoring(MAM)은 OpenAI의 사전 승인과 영업팀 문의, 추가 조건 동의가 필요하다. 승인받으면 조직이나 프로젝트 단위로 켠다. 선생님 계정의 승인 여부는 확인하지 않음. |
| 4 | 데이터가 처리·저장되는 지역을 고를 수 있는지 | 프로젝트를 만들 때 Data and inference residency에서 지역을 고르고, 만든 뒤에는 바꿀 수 없다. 대상은 eligible organizations이고 영업팀 문의가 필요하다. 한국(kr)은 저장만 되고 처리는 안 된다(캐나다, 싱가포르, 영국도 저장만 된다. 미국, 유럽(EEA와 스위스), 일본, 호주, 인도, UAE는 저장과 처리 모두 됨, UAE는 영업팀 연락 필요). 처리를 지원하지 않는 지역을 고르면 지역 밖에서 처리하고 임시 저장할 수 있다고 적혀 있다. 지역을 고르지 않으면 Global로 두는데, 그때의 기본 처리 위치는 문서에 명확히 없다(확인 필요). 선생님 키의 프로젝트와 지역 설정은 확인하지 않음. |
| 5 | 사람이 입력·출력을 읽을 수 있는 경우가 있는지 | 일반 상태에서는 읽을 수 있다. 엔지니어링 지원, 남용 조사, 법적 준수를 위해 권한 있는 직원이, 남용 검토를 위해 비밀 유지 의무가 있는 외부 계약자가 볼 수 있다. ZDR과 MAM을 쓰면 남용 감시 로그에서 제외된다. Private Retention with PSP를 쓰면 법적 요구가 없는 한 사람 검토에서 제외되고, Safety Retention에서는 분류기가 걸러 낸 내용을 사람이 검토할 수 있다. 이미지·파일 입력은 아동 성착취물(CSAM) 여부를 검사하고, CSAM으로 걸러진 이미지는 ZDR, MAM, PSP를 켜도 사람 검토를 위해 보관된다. |
| 6 | 팀이 쓰는 계정 종류(개인/조직)에 따라 1~5가 달라지는지 | 공식 페이지는 개인과 조직의 차이를 비교해서 설명하지 않는다. 학습 안 함 약속은 API Platform을 포함한 업무용 제품에 적용되는 것으로 적혀 있다. ZDR, MAM, 지역 지정은 승인받은 조직과 프로젝트 단위로 켜진다. 선생님 키가 개인 계정인지 조직 계정인지는 확인하지 않음. 이 값에 따라 1~5의 적용 범위가 달라지는지는 문서로 확인되지 않음. |
| 7 | 출처 URL과 확인한 날짜 | https://developers.openai.com/api/docs/guides/your-data , https://developers.openai.com/api/docs/guides/data-residency , https://openai.com/enterprise-privacy/ . 확인 날짜 2026-12-08. your-data 페이지와 data-residency 페이지는 갱신 날짜가 표시되지 않고, enterprise-privacy 페이지는 2026-01-08 갱신이라고 적혀 있다. |

[제안] 마스킹 누락이 있으면 그 값은 30일 보관 대상이 된다(질문 2). 알려진 한계로 적을지는 팀이 정한다.

결정: `미정`

#### g. 기존 결과의 효력

아래는 모두 Gemini 호출을 기준으로 만들거나 잰 것이다. OpenAI로 실제 호출해 보기 전에는 같은 효과가 있다고 말할 수 없다.

| 결과 | 위치 | Gemini에 묶인 부분 |
| --- | --- | --- |
| t50 OCR 오타 라벨 교정 프롬프트 (PR #87) | `llm.py` 163~171행 | 프롬프트 문장 자체는 제공자와 무관하지만, 오타가 잡히는 비율은 실측하지 않았다 (`l1-direction-and-optional-long-text.md` 37행 "확인 필요") |
| t51 형식 규칙 프롬프트 (PR #88) | `llm.py` 196~199행부터 | 위와 같다 |
| t56 L1 재현 테스트 (PR #90) | `stepping-stone` main에 없음 (PR #91로 되돌려짐). 되돌리기 전 `ada8b6c`의 `backend/tests/test_f02_llm_response_contract.py`, `backend/scripts/l1_consistency_check.py` | 측정 스크립트가 Gemini 429/503 재시도와 호출 간격을 다룬다 (`stepping-stone` 커밋 `6a4b7ef` 메시지) |
| L3 토큰 보존 측정 | 이 저장소 `scripts/l3_token_check.py` 1~2행, 17~18행 | "Gemini가 개인정보 토큰을 지키는 비율"을 잰다. 환경변수 `GEMINI_*`, 모델 `gemini-3.5-flash` 기준 |
| L1 개선 방향 결정 1절 | `l1-direction-and-optional-long-text.md` 30행(`_call_gemini`의 `generationConfig`는 바꾸지 않음, temperature는 `미정`), 36행(실제 Gemini 호출은 L1 동작 확인 때만) | `generationConfig`는 Gemini 요청 형식 이름이다 |

| 정할 것 | 값 |
| --- | --- |
| temperature를 조정할지 | `미정` |
| 쓸 OpenAI 모델이 응답 형식 강제(구조화 응답)를 지원하는지 | gpt-5.4-mini는 모델 페이지 지원 기능 목록에 있음 (1 b 표, 2026-12-03 확인). 지금 Gemini 스키마(대문자 `type`, `nullable`)를 그대로 쓸 수 있는지는 확인 필요 |
| 쓸 OpenAI 모델이 temperature를 받는지 | 확인 필요 (1 b 표) |
| 위 측정(L1 재현, L3 토큰 보존)을 OpenAI로 다시 잴지, 언제 | `미정` |

결정: Gemini 기준 결과는 OpenAI 재측정(t75) 전까지 효력이 없다. temperature 조정 여부는 t75 뒤에 정한다 (`미정`)

## 안건 2. `form_field.required`가 NULL인 서술형 칸의 처리

### 왜 결정이 필요한가

선택 서술형 칸 결정(`l1-direction-and-optional-long-text.md` 2절)은 `required`가 false인 칸만 다룬다. `required`가 NULL인 칸을 필수로 볼지 선택으로 볼지는 `optional-longtext-review.md` "아직 정하지 않은 것"에 남아 있다. 지금 서버는 임시로 필수로 본다.

### 지금 상태 (근거 위치)

| # | 사실 | 근거 위치 (`stepping-stone`) |
| --- | --- | --- |
| 1 | `form_field.required`는 `INTEGER`이고 `NOT NULL`이 없어 NULL을 허용한다 | `backend/app/db.py` 73행 |
| 2 | 서버는 `required`가 0인 칸만 선택으로 보고, NULL은 필수로 본다. 주석에 "NULL은 필수로 본다 (미정)", "required가 NULL인 칸은 어떻게 볼지 미정이라 화면(t54)과 같이 필수로 본다" | `backend/app/review.py` 244~246행(`_is_required`), 185~190행 |
| 3 | 2번 주석이 가리키는 화면(t54)은 지금 main에 없다 (PR #91로 되돌려짐). t54 화면은 `required === false`인 칸만 선택으로 보고 NULL은 필수로 봤다 | 되돌리기 전 `b2e0b9c`의 `frontend/src/hooks/useAnswerReview.js` 35~49행 |
| 4 | 지금 main 화면은 `required`를 보지 않고, 빈 서술형 답변이 하나라도 있으면 검토 요청 버튼을 막는다 | `frontend/src/pages/AnswerReviewPage.jsx` 93~96행, 234행 |
| 5 | NULL을 필수로 보는 동작을 고정한 테스트가 있다 | `backend/tests/test_us05_review_request.py` 307~313행 (`test_review_request_null_required_empty_is_treated_as_required`) |

**NULL이 생기는 경로** (코드에서 확인한 것):

1. L1 응답 스키마는 `required`를 필수 키로 적는다 (`llm.py` 67행). 하지만 응답 검사 `_validate_field_shape`는 `required`가 없거나 null이어도 통과시킨다 (`llm.py` 131~133행). `fields.py` 97행 주석도 "Gemini가 늘 지키지는 않으므로 서버에서 다시 거른다"고 적는다
2. 저장할 때 `_to_int_bool`이 None을 그대로 None으로 넘겨 NULL로 저장된다 (`fields.py` 86~89행, 105행부터인 `_insert_fields`의 110~117행). `form_field`에 행을 넣는 곳은 이 한 곳뿐이다 (`backend/app/` grep)
3. 그런데 NULL인 칸이 있으면 규칙 검사가 `REQUIRED_MISSING`을 내고 (`fields.py` 71~72행), 항목 확정 `fields:confirm`은 오류가 있으면 `400 FIELDS_INVALID`로 막는다 (`fields.py` 275~281행). 검토 시작 `review:start`는 항목 확정(`fields_confirmed_at`)이 없으면 `409 FIELDS_NOT_CONFIRMED`다 (`review.py` 65~68행). 재분석은 `field_check` 단계에서만 되고 `fields_confirmed_at`을 비운다 (`fields.py` 32~33행, 232행)
4. `form_field.required`를 바꾸는 `UPDATE` 문은 `backend/app/`에 없다

정리: NULL은 L1이 `required`를 빠뜨리면 저장될 수 있다. 다만 확정 단계에서 막히므로, 정상 API 흐름으로 NULL인 서술형 칸이 검토 단계까지 가는 경로는 찾지 못했다. 테스트(5번)는 DB에 직접 NULL을 넣어 만든 경우다.

### 후보

| 안 | 내용 |
| --- | --- |
| A | NULL을 필수로 본다 (지금 서버 동작, 되돌려진 t54 화면과 같음) |
| B | NULL을 선택으로 본다 |
| C | 저장 단계에서 NULL이 생기지 않게 막는다 (예: L1 응답에 `required`가 없으면 거절하거나 값을 정해 넣음) |

### 후보별 영향

| 비교 항목 | A (필수로 봄) | B (선택으로 봄) | C (저장 단계에서 막음) |
| --- | --- | --- | --- |
| 서버 | 변경 없음. `review.py` 187행 주석의 "화면(t54)과 같이"는 t54가 main에 없어 맞지 않게 됨 | `_is_required`(244~246행)를 `required == 1`로 바꿈 | `llm.py` `_validate_field_shape`(131~133행) 또는 `fields.py` `_insert_fields`(105행부터)를 바꿈. 그 뒤 `compute_errors`의 `REQUIRED_MISSING`(71~72행)은 생기지 않는 경우가 됨 |
| 화면 | t54를 다시 넣는다면 t54와 같음 | t54를 다시 넣는다면 `useAnswerReview.js`의 판정(`b2e0b9c` 43·49행)을 같이 바꿔야 서버와 맞음 | 변경 없음 (NULL이 오지 않음) |
| 테스트 | 변경 없음 | `test_us05_review_request.py` 307행 테스트의 기대값이 반대가 됨. 테스트 PR이 먼저 (`CODE-STYLE.md` 규칙 7) | L1 응답에 `required`가 없을 때의 테스트 추가. 307행 테스트는 남길지 `미정` |
| 명세 | `REVIEW-PRIVACY-API.md` 항목 3에 NULL 처리 문장 추가 여부 | 같음 | `FIELD-CHECK-API.md`의 L1 응답 처리, `REQUIRED_MISSING` 설명 |
| 남는 위험 | 실제로는 선택인 칸이 NULL로 저장되면 비워 둘 수 없다. 다만 3번 이유로 그 칸은 확정 단계에서 먼저 막힌다 | 실제로는 필수인 칸이 NULL이면 비워도 통과해 R9 "필수 항목이 모두 입력"(`03-rules-states-llm.md` 20행)을 어길 수 있다 | L1이 `required`를 자주 빠뜨리면 거절이 늘거나, 서버가 정해 넣은 값이 틀릴 수 있다. 빠뜨리는 빈도는 확인 필요 |

결정: 필수로 본다 (지금 서버와 화면 동작 유지)

결정 근거: 정상 API 흐름으로 NULL인 서술형 칸이 검토 단계까지 가는 경로를 찾지 못했다 (위 "NULL이 생기는 경로" 3번)

## 안건 3. 빈 선택 서술형 칸 안내 문구

### 왜 결정이 필요한가

선택 서술형 칸 결정 2절은 안내 문구를 정하지 않았다. `l1-direction-and-optional-long-text.md` 74행: "빈 선택 칸은 \"비워 둔 칸은 검토하지 않아요\" 같은 안내를 보여 준다 (문구 `미정`)". t54가 제안 문구를 넣었지만 PR #91로 되돌려져 지금 main에는 없다.

### 지금 상태 (근거 위치)

t54가 제안한 문구 (되돌리기 전 `b2e0b9c`, 지금 main에는 없음):

| 위치 (`b2e0b9c`) | 문구 |
| --- | --- |
| `frontend/src/components/answer-review/AnswerReviewCard.jsx` 97행 (빈 선택 칸 카드) | "비워 둔 선택 칸이에요. 비워 두면 AI가 검토하지 않아요. 쓰고 싶으면 '답변 고치기'로 써 주세요." |
| `frontend/src/pages/AnswerReviewPage.jsx` 244행 (오른쪽 패널, 빈 선택 칸 개수) | "비워 둔 선택 칸 {skippedCount}개는 AI가 검토하지 않아요. 비워 둔 채로 마칠 수 있어요." |
| `AnswerReviewPage.jsx` 240행 (빈 필수 칸 경고) | "답변이 비어 있는 필수 칸이 {emptyCount}개 있어요. 답변을 먼저 써야 검토를 받을 수 있어요." |
| `AnswerReviewPage.jsx` 24행 (`ANSWER_EMPTY` 오류) | "비어 있는 필수 답변이 있어요. 답변을 먼저 써 주세요." |

지금 main 문구 (선택 칸 구분 없음):

| 위치 (main) | 문구 |
| --- | --- |
| `AnswerReviewCard.jsx` 92행 | "아직 답변을 쓰지 않았어요. '답변 고치기'로 답변을 써야 검토를 받을 수 있어요." |
| `AnswerReviewPage.jsx` 234행 | "답변이 비어 있는 칸이 {emptyCount}개 있어요. 답변을 먼저 써야 검토를 받을 수 있어요." |
| `AnswerReviewPage.jsx` 24행 | "비어 있는 답변이 있어요. 작성 화면에서 답변을 먼저 써 주세요." |

다국어 처리 (코드에서 확인한 사실):

- 화면 문구를 언어별로 두는 표는 `frontend/src/i18n/priorInfo.js` 하나이고, 사전 정보 화면(F-03) 문구만 담는다. 언어 목록은 `ko`·`vi`·`zh`·`en`(10행), 베트남어 등은 원어민 검수 전(4행)
- 검토 화면(`AnswerReviewPage.jsx`, `AnswerReviewCard.jsx`)의 안내 문구는 한국어 문자열로 바로 적혀 있고 언어별 표를 쓰지 않는다
- 검토 카드의 칸 이름과 안내문은 `ExplainableText`로 감싸 단어·문장 설명(F-05)을 받을 수 있다 (`AnswerReviewCard.jsx` 39행, 52행). 위 안내 문구는 `Typography`로 바로 그려 설명 기능이 붙어 있지 않다 (main 92행)

### 후보

| 안 | 카드 문구 | 패널 문구 |
| --- | --- | --- |
| A (t54 제안 유지) | 비워 둔 선택 칸이에요. 비워 두면 AI가 검토하지 않아요. 쓰고 싶으면 '답변 고치기'로 써 주세요. | 비워 둔 선택 칸 N개는 AI가 검토하지 않아요. 비워 둔 채로 마칠 수 있어요. |
| B (더 짧게) | 안 써도 되는 칸이에요. 비워 두면 검토하지 않아요. | 안 써도 되는 칸 N개는 검토하지 않아요. |
| C (할 수 있는 일을 먼저) | 이 칸은 비워 둬도 돼요. 쓰면 AI가 검토해 줘요. | 비워 둔 칸 N개가 있어요. 이 칸들은 비워 둔 채로 마칠 수 있어요. |

### 후보별 영향

| 비교 항목 | A | B | C |
| --- | --- | --- | --- |
| "선택 칸"이라는 말 | 씀. 화면 다른 곳에서 이 말을 설명하는지는 확인 필요 | "안 써도 되는 칸"으로 풀어 씀 | 쓰지 않음 |
| "AI"라는 말 | 씀 | 쓰지 않음 | 씀 |
| 길이 | 가장 김 (세 문장) | 가장 짧음 | 중간 |
| 바꿀 곳 | 화면 코드 (t54를 다시 넣을 때 그대로) | 화면 코드 문자열 2곳 | 화면 코드 문자열 2곳 |
| 베트남어 등 다른 언어 | 검토 화면에 언어별 표가 없어 어느 안이든 한국어로만 나온다. 다른 언어로 보여 줄지는 `미정` | 같음 | 같음 |
| 사용자가 이해하는지 | 확인 필요 (이주 사용자에게 읽혀 본 적 없음) | 확인 필요 | 확인 필요 |

결정: `미정`. 되돌려진 #86(t54) 처리가 정해져야 화면에 들어갈 문구를 정할 수 있다

## 안건 4. US-07(작성 건 취소)을 필수로 올릴지

### 왜 결정이 필요한가

첫 데모 흐름에는 중도 포기(취소)가 들어 있지만 US-07은 '선택'이다. 필수로 올릴지 두 문서 모두 정하지 않은 채로 남아 있다.

### 지금 상태 (근거 위치)

| # | 사실 | 근거 위치 |
| --- | --- | --- |
| 1 | `mvp-scope.md` 선택 표에 US-07이 있다. "첫 데모 흐름 9단계(중도 포기)에는 들어 있으나 backlog 우선순위는 '선택'이라 필수로 올릴지는 아직 정하지 않았다" | `docs/decisions/mvp-scope.md` 22~26행 |
| 2 | 첫 데모 흐름 9단계 "유저 / 중도 포기 / 취소됨". 바로 아래 "US-07을 필수로 올리지 않으면 시연에서는 기록만 보여 준다" | `mvp-scope.md` 55행, 57행 |
| 3 | backlog US-07 우선순위 '선택', 미확정 "필수로 올릴지" | `docs/requirements/backlog.md` 169행, 183행 |
| 4 | 취소 조건은 2026-11-10 팀 투표로 '모든 상태(제출 여부 관계없이)'로 정함 | `backlog.md` 172행, 265행 |
| 5 | 서버 `POST /api/drafts/{id}:cancel`이 이미 있다. 상태를 '취소'로 바꾸고 `form_field`·`document`를 지운다 | `stepping-stone/backend/app/drafts.py` 207~246행 |
| 6 | 테스트 7개가 있다 (정상, 제출 후 취소, 이미 취소 409, 없는 작성 건 404, 문서·칸 삭제, 남의 작성 건, 비로그인 401) | `stepping-stone/backend/tests/test_us07_cancel.py` 10, 23, 35, 45, 53, 89, 103행 |
| 7 | 화면에서도 취소를 부른다 | `stepping-stone/frontend/src/api/drafts.js` 26~33행(`cancelDraft`), `frontend/src/pages/DraftListPage.jsx` 18행 |

### 후보

| 안 | 내용 |
| --- | --- |
| A | 선택 유지 |
| B | 필수로 올림 |

### 후보별 영향

| 비교 항목 | A (선택 유지) | B (필수로 올림) |
| --- | --- | --- |
| 바뀌는 문서 | 없음. 다만 `mvp-scope.md` 26행·`backlog.md` 183행의 미확정 문장을 "선택 유지"로 정리할지는 팀 | `mvp-scope.md` (US-07을 선택 표에서 포함 표로 옮김, 57행 문장), `backlog.md` 169행 우선순위, 183행 미확정 |
| 코드 | 변경 없음 (서버·테스트·화면 호출이 이미 있음) | 필수 범위로서 더 필요한 코드가 있는지 확인 필요 |
| 인수 조건 | 그대로 | 필수 스토리로서 인수 조건(`backlog.md` 176~180행)을 다시 볼지는 팀이 정하고 팀이 직접 쓴다 (`CLAUDE.md`) |
| 첫 데모 9단계 | 시연에서 "기록만 보여 준다"(`mvp-scope.md` 57행) | 시연에서 취소 동작을 보여 줄 수 있음 |

결정: 선택 유지

## 이 결정으로 바뀔 수 있는 것

담당자는 이 문서에서 정하지 않는다.

| 안건 | 고칠 곳 | 후속 태스크 |
| --- | --- | --- |
| 1 a~c | `stepping-stone` `backend/app/llm.py` (호출 함수 `_call_llm`, 응답 스키마 3개, 환경변수 `OPENAI_API_KEY`·`OPENAI_MODEL`) | t80 (호출 구현) |
| 1 a, c | `stepping-stone` `backend/tests/test_llm.py`, `test_f05_explanations.py` (테스트 PR 먼저) | t81 (테스트 변경) |
| 1 c | `stepping-stone` `backend/.env.example` 13~16행 | t79 (`.env.example`) |
| 1 c | 이 저장소 `scripts/l3_token_check.py` 17~18행 | 확인 필요 |
| 1 전체 | `CLAUDE.md` 11·44·106행, `docs/STACK.md` 22·33·38·41·71·74·75행, `docs/SETUP-PLAN.md` 36·95·114행 | t78 (문서 표기 정리) |
| 1 전체 | `docs/api/FIELD-CHECK-API.md`, `REVIEW-PRIVACY-API.md`, `WORD-EXPLAIN-API.md`의 Gemini 줄 | t78 (문서 표기 정리) |
| 1 f | `docs/privacy/data-flow.md`, `l3-masking.md`, `pii-items.md` | t78 (문서 표기 정리) |
| 1 전체 | `docs/domain/LLM-comparison.md` 241·334행, `docs/requirements/backlog.md` 251행 | t78 (문서 표기 정리) |
| 1 e | `explanations.py` 24행, `review.py` 22행 | 변경 없음 (한도 유지) |
| 1 g | L1 재현, L3 토큰 보존 측정을 OpenAI로 다시 잼 | t75 (실측) |
| 1 g | `stepping-stone` `backend/app/llm.py` 프롬프트 (163~171행, 199행부터) | t70 (프롬프트 보정) |
| 2 | 결정이 "필수로 본다"이므로 서버·화면·테스트 변경 없음 | 없음 (t68, t77은 필요 없음) |
| 3 | `stepping-stone` `frontend/src/hooks/useAnswerReview.js`, `AnswerReviewPage.jsx`, `AnswerReviewCard.jsx`, `l1-direction-and-optional-long-text.md` 74행, `optional-longtext-review.md` "아직 정하지 않은 것" | t73 (되돌려진 t54 처리 뒤) |
| 4 | 변경 없음 | 없음 |

## 아직 정하지 못한 것

확인 필요 (값을 알아내야 하는 것):

- 월 비용 상한과 키 공유 조건 (1 d, 확인하지 않음)
- OpenAI 데이터 정책: 공식 문서 확인은 끝남(1 f 표 7번). 남은 것은 지역을 고르지 않았을 때 기본 처리 위치, 선생님 키·계정 개별 설정(ZDR/MAM 승인 여부, 프로젝트 지역, 계정 종류, 확인하지 않음). /v1/responses의 store 기본값은 남은 것에서 뺐다: llm.py가 /v1/chat/completions를 써서(#102) Responses API의 응답 저장(store)과 관계가 없다
- gpt-5.4-mini가 temperature를 받는지, 지금 Gemini 스키마를 구조화 응답에 그대로 쓸 수 있는지 (1 b, 1 g)

미정 (팀이 정할 것):

- 1 g temperature 조정 여부 (t75 뒤에 정함)
- 3 빈 선택 칸 안내 문구 (되돌려진 #86(t54) 처리가 정해진 뒤)
