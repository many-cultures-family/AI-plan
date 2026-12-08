# 용어 사전 베트남어 설명 검증(t69) 보류

- 작성일: 2026-12-03
- 결정일: 확인 필요
- 결정 방법: 확인 필요
- 참석자: 확인 필요
- 기록: 박승목 (tmdahr). 코드 근거 줄 번호는 `stepping-stone` `origin/main`(`c6010cf`) 기준, 문서 근거 줄 번호는 이 저장소 main(`4b246f8`) 기준으로 열어 확인함

> 이 문서는 정해진 사실 1건(검증 보류)과, 그 때문에 생긴 위험을 어떻게 다룰지에 대한 안건과 팀 결정(2026-12-08, 4절 A안)을 함께 적는다.

## 1. 정해진 것

**베트남어 검토자를 구하지 못해 용어 사전 베트남어 설명의 검증(태스크 t69)을 하지 않는다. 검토자를 구하면 다시 한다.**

## 2. 지금 상태 (근거 위치)

### 사전 데이터 (`stepping-stone/backend/app/glossary_seed.py`)

| 무엇 | 근거 위치 |
| --- | --- |
| `SEED_GLOSSARY` 항목 수: **36개**. 묶음별로 신청서 칸 이름 22개(14~53행), 서명·날짜 6개(55~68행), 동의서 8개(70~93행) | 12~94행 (묶음 주석 13·54·69행) |
| 설명 언어는 `vi` 하나 | 10행 (`GLOSSARY_LANGUAGE`), 5행 주석 |
| 머리 주석: 아래 베트남어 설명은 AI 초안이며 팀(베트남어 검토자)이 검증한 뒤 쓴다고 적혀 있고 `[확인 필요]` 표시가 붙어 있다. 같은 줄에 R5를 "팀이 검증해 구축"으로 인용한다 | 8행 |
| 사전 추가·수정은 API 없이 이 시드로만 한다. `db.init_db()`가 시드를 넣고, 이미 있는 용어는 설명을 시드 값으로 바꾼다 | 1~2행 주석, `backend/app/db.py` 155~160행 |
| `glossary_term` 테이블 열은 `id`·`term`·`language`·`explanation` 4개다. 검증 여부를 담는 열은 없다. 테이블 위 주석은 "팀이 검증해 넣는다" | `backend/app/db.py` 81~89행 |

### 사전 조회 응답 (`stepping-stone/backend/app/glossary.py`)

| 무엇 | 근거 위치 |
| --- | --- |
| `GET /api/glossary`는 `term`, `explanation`만 읽는다 | 35~38행 |
| 찾으면 `{"found": true, "term", "explanation", "source": "glossary"}`를 돌려준다. `source`는 항상 `"glossary"`로 고정이고, 검증 여부를 나누는 값은 응답에 없다 | 44~49행 |
| 테스트도 `source == "glossary"`만 확인한다 | `backend/tests/test_f05_glossary.py` 40행 |

### 사전 설명이 L2 입력으로도 쓰인다

| 무엇 | 근거 위치 |
| --- | --- |
| '이해하지 못함' 요청 때 사전에서 같은 말을 찾아, 그 설명을 L2 `explain_text`에 넘긴다 | `backend/app/explanations.py` 123~126행(조회), 132~134행(호출) |
| L2 프롬프트에 "용어 사전 기본 설명(사용자가 이것으로 이해하지 못했다)"으로 들어간다 | `backend/app/llm.py` 275행(`explain_text`), 311~313행 |
| 명세: L2에 보내는 것에 "용어 사전의 기본 설명(있으면)"이 들어 있다 | `docs/api/WORD-EXPLAIN-API.md` 48행 |

### 화면에서 사전 설명과 AI 풀이가 구분되는 방식 (`stepping-stone/frontend/src/components/explain/ExplanationPopover.jsx`)

| 무엇 | 근거 위치 |
| --- | --- |
| 사전 설명은 "용어 사전" 표시를 붙여 보여 준다. 검증 여부에 대한 문구는 없다 | 98~104행 (표시 100행) |
| AI 풀이는 따로 상자에 "AI 풀이" 표시를 붙이고, 아래에 "AI가 만든 풀이라 틀릴 수 있어요. 중요한 내용은 신청하는 기관에 확인해 주세요." 안내를 붙인다 | 142~155행 (표시 146행, 안내 152행) |
| 파일 머리 주석: AI 풀이는 'AI 풀이'로 표시하고 사전 설명과 섞지 않는다 | 24행 |

정리하면, 지금 화면은 "사전 설명"과 "AI 풀이"를 구분하지만, 사전 설명 자체가 AI 초안이고 검증 전이라는 것은 응답에도 화면에도 나오지 않는다.

## 3. 위험: 사전 설명을 "팀이 검증한 설명"으로 전제하는 문구와 어긋나는가

### 문구 그대로

| 문서 | 문구 | 위치 |
| --- | --- | --- |
| `03-rules-states-llm.md` R5 | "단어·문장의 기본 설명은 항상 서버 용어 사전에서 제공한다. 사용자가 '이해하지 못함'을 고를 때만 LLM이 쉬운 풀이를 만들고, AI 풀이임을 표시한다." | 16행 |
| `03-rules-states-llm.md` 3-4 L2 "누가 보고 확인하나" | "사용자. 자주 요청되는 풀이는 팀이 검토해 용어 사전에 추가" | 161행 |
| `WORD-EXPLAIN-API.md` 공통 규칙 | "단어를 누르면 **서버 용어 사전(`glossary_term`)의 설명을 먼저** 보여 준다." | 16행 |
| `WORD-EXPLAIN-API.md` 공통 규칙 "번역 API" | "기본 설명은 팀이 만든 용어 사전, 그 밖은 L2로 충분하다." | 19행 |
| `WORD-EXPLAIN-API.md` 운영 방식 | "검토한 풀이는 시드 데이터로 옮긴다 (`03` 3-4 L2)" | 107행 |
| `DATA-MODEL.md` `glossary_term` | "팀이 검증해 서버에 구축한다." | 61행 |
| `domain/LLM-comparison.md` T-B | "`03` R5: 기본 설명은 서버 용어 사전에서 제공. 팀이 검증해 구축" / "한 번 번역해 저장하고 사람이 검수한다." | 33행 |
| `glossary_seed.py` 머리 주석 | R5를 "팀이 검증해 구축"으로 인용 | 8행 |
| `db.py` 테이블 주석 | "팀이 검증해 넣는다." | 81행 |

### 확인한 사실

- `03-rules-states-llm.md` R5 본문(16행)에는 "검증"이라는 말이 없다. R5가 적은 것은 "기본 설명은 항상 서버 용어 사전에서"와 "LLM 풀이는 AI 풀이임을 표시"다.
- `WORD-EXPLAIN-API.md`도 사전을 "팀이 만든"(19행)이라고만 적고, 사전 설명이 검증된 것이라는 문구는 없다. 107행의 "검토"는 L2 풀이를 사전으로 옮길 때의 이야기다.
- "팀이 검증해 구축"이라는 문구는 `DATA-MODEL.md` 61행, `LLM-comparison.md` 33행, 코드 주석(`glossary_seed.py` 8행, `db.py` 81행)에 있다. `LLM-comparison.md` 33행과 `glossary_seed.py` 8행은 이 문구를 R5의 내용으로 적는다.
- 검증 없이 쓰면 위 네 곳의 "팀이 검증해" 문구와는 사실이 다르다.
- R5는 LLM이 만든 풀이에만 AI 표시를 요구한다(16행). 사전 설명은 AI 초안이지만 "용어 사전"으로만 표시된다(`ExplanationPopover.jsx` 100행).

### `확인 필요`로 남긴 것

- R5가 사전 설명을 "팀이 검증한 설명"으로 전제하는지: R5 본문에는 그 말이 없고, 다른 문서와 코드 주석은 그렇게 인용한다. 어느 쪽이 R5의 뜻인지 이 문서에서 단정할 수 없다 (`확인 필요`).
- 따라서 검증 없이 쓰는 것이 R5와 어긋나는지도 `확인 필요`. `DATA-MODEL.md` 61행 등 "팀이 검증해" 문구와 다르다는 것만 사실로 적는다.
- 사전에서 온 AI 초안 설명을 "AI 풀이임을 표시"(R5) 대상으로 볼지: `확인 필요`.

## 4. 안건: 검증 전 사전 설명을 어떻게 다룰지

### 후보

| 후보 | 내용 |
| --- | --- |
| A | 검증 없이 그대로 쓰고, 데모 한정이라고 기록한다 |
| B | 응답과 화면에 "검증 전" 표시를 붙인다 |
| C | 사전의 베트남어 설명을 쓰지 않고 L2만 쓴다 |
| D | 다른 방식으로 확인한다 (예: 번역 대조). 방법·기준·누가 할지는 `미정` |

### 후보별로 바뀌는 곳

| 후보 | 코드 | 명세·문서 | 테스트 |
| --- | --- | --- | --- |
| A | 바꾸지 않는다. `glossary_seed.py` 8행 `[확인 필요]` 주석을 그대로 둘지 고칠지 `미정` | 데모 한정이라는 기록을 둘 곳 `미정`. `DATA-MODEL.md` 61행, `LLM-comparison.md` 33행의 "팀이 검증해" 문구와 다른 상태가 남는다 | 바꾸지 않는다 |
| B | `glossary.py` 44~49행 응답에 검증 여부 값 추가(이름·모양 `미정`). 값의 출처로 `db.py` 83~89행 `glossary_term` 열 또는 `glossary_seed.py` 항목 모양 변경. 화면 `ExplanationPopover.jsx` 98~104행 사전 설명 영역, `frontend/src/api/explain.js` 17행 응답 모양 주석. L2에 검증 전 설명을 계속 넘길지(`explanations.py` 132~134행)는 `미정` | `WORD-EXPLAIN-API.md` 항목 1 출력(31행)과 예시(80행), `DATA-MODEL.md` `glossary_term` | `test_f05_glossary.py` 34~41행(`source` 확인), 25~31·81~95행(시드 모양이 바뀌면) |
| C | 사전 조회를 끄거나 시드를 빼는 방식 `미정`: `glossary.py` 23~49행, `db.py` 155~160행, `glossary_seed.py`. L2에 사전 설명을 넘기는 `explanations.py` 123~134행. 화면은 사전이 비면 "용어 사전에 없는 말이에요" 문구와 'AI 쉬운 풀이 받기' 버튼이 나온다(`ExplanationPopover.jsx` 105~122행) | R5 16행 "기본 설명은 항상 서버 용어 사전에서"와 `WORD-EXPLAIN-API.md` 16행과 달라진다. 규칙 문서를 고칠지 `확인 필요`. 새 L2 호출이 늘어 작성 건당 20회 한도(`WORD-EXPLAIN-API.md` 50행)에 닿을 수 있다 | `test_f05_glossary.py` 25~58행, 81~95행. `test_f05_explanations.py`에서 사전 설명 전달을 보는 곳(22~23행의 가짜 L2 인자) |
| D | 확인이 끝나기 전까지는 A~C 중 무엇으로 둘지 `미정`. 확인 결과에 따라 `glossary_seed.py` 설명과 8행 주석 | 확인 방법·결과를 남길 곳 `미정` | 설명 문자열만 바뀌면 `확인 필요` (지금 테스트는 설명 내용을 비교하지 않는 것으로 보이나, 전체를 다 보지는 않았다) |

### 결정

결정: 사전 검증 없이 사용 (4절 A안: 검증 없이 그대로 쓰고, 데모 한정이라고 기록한다. 2026-12-08)

A안을 골라 따라 남는 것 (이번에 고치지 않음):

- `DATA-MODEL.md` 61행 "팀이 검증해 서버에 구축한다."와 `domain/LLM-comparison.md` 33행 "팀이 검증해 구축"은 지금 사실(검증 없이 사용)과 어긋난 채 남는다. 고칠지 `미정`
- `stepping-stone` `backend/app/glossary_seed.py` 8행의 `[확인 필요]` 주석을 그대로 둘지 고칠지 `미정`
- 데모 한정이라는 기록은 이 문서 4절과 `backlog.md` US-09 "결정"에 적었다

## 5. 이 결정으로 바뀔 수 있는 것

- `stepping-stone` `backend/app/glossary_seed.py`(설명과 8행 주석), `glossary.py`(조회 응답), `db.py`(테이블·시드), `explanations.py`·`llm.py`(L2에 사전 설명 전달)
- `stepping-stone` `frontend/src/components/explain/ExplanationPopover.jsx`(사전 설명 표시), `frontend/src/api/explain.js`
- `stepping-stone` `backend/tests/test_f05_glossary.py`, `backend/tests/test_f05_explanations.py`
- `docs/api/WORD-EXPLAIN-API.md` 항목 1, 공통 규칙, 운영 방식
- `docs/DATA-MODEL.md` 61행, `docs/domain/LLM-comparison.md` 33행
- `docs/requirements/backlog.md` US-09 인수 조건 (팀이 직접 작성)

## 6. 아직 정하지 못한 것

- 4절 후보 A~D 중 무엇으로 할지: A안으로 정함 (2026-12-08, 4절 "결정")
- 검토자를 구하는 방법, 시한, 누가 찾을지: `미정`
- 검증을 다시 할 때 기준(무엇을 맞는 설명으로 볼지): `미정`
- R5가 사전 설명을 "팀이 검증한 설명"으로 전제하는지: `확인 필요` (3절)
- 사전 설명(AI 초안)에도 AI 표시를 붙여야 하는지: `확인 필요` (3절)
- 결정일, 결정 방법, 참석자: `확인 필요`
