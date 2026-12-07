"""L3(app/llm.review_answers) 호출에서 Gemini가 개인정보 토큰을 지키는 비율을
실제 호출로 측정한다 (`docs/privacy/l3-masking.md` 9절 #5 "Gemini가 토큰을 지키는 비율 — 미확인").

stepping-stone-main/backend의 app 코드를 그대로 불러와 쓴다(프롬프트를 복사하지 않는다).
STEPPING_STONE_BACKEND 환경 변수로 그 backend 폴더 경로를 받아 sys.path에 넣는다.
stepping-stone 쪽 파일은 하나도 고치지 않는다 — 이 스크립트는 AI-plan 저장소 안에만 둔다.

불러오는 것은 app.llm(Gemini 호출)·app.privacy(TOKENS, 토큰 모양의 출처)뿐이다.
둘 다 표준 라이브러리만 쓰므로 fastapi·authlib·sqlite 등 서버 전체 의존성을 설치하지
않아도 돌아간다. 토큰 정규식은 app.review.TOKEN_RE와 같은 재료(privacy.TOKENS)로
이 파일 안에서 다시 만든다 — app.review를 직접 import해 봤더니 DB 생성이나 환경 변수
요구 같은 부작용은 없었지만(2026-12-02 확인, `from app.review import TOKEN_RE`만으로는
db.connect()가 불리지 않는다), fastapi·authlib까지 깔아야 하는 요구사항을 보통 실행에서는
피하려고 재구성한 규칙을 그대로 쓴다. 대신 `--fake` 실행이 app.review.TOKEN_RE를 불러와
같은 결과를 내는지 매번 대조한다(`_compare_token_rule_with_review`).

GEMINI_API_KEY·GEMINI_MODEL은 환경 변수로만 읽는다. 이 스크립트는 그 값을 출력·저장하지 않는다.
GEMINI_MODEL은 앱이 실제 쓰는 값과 같아야 비교가 의미 있다 (현재: gemini-3.5-flash).

app/review.py request_review의 ⑦ 단계(`_keep_suggestion`)가 L3 응답을 받은 뒤 실제로
거르는 처리다: 제안의 suggested_text 속 대괄호 글자가 그 칸에 보낸 토큰 집합에 전부
있어야 통과하고, 모르는 대괄호가 하나라도 있으면(새 토큰이든 모양이 깨진 토큰이든)
그 제안 전체를 버린다. 토큰이 통째로 사라진 경우는 이 검사로 못 잡는다(대괄호 자체가
없으니 "모르는 대괄호"가 아니다). 이 로직을 `server_would_keep`로 다시 만들어 응답마다
적용하고(그대로_통과/서버가_걸러냄 집계), `_compare_with_review`가 --fake에서
`app.review._keep_suggestion`과 같은 결과를 내는지 대조한다.

통계만 찍고 끝나면 토큰이 매번 깨져도 자동 검사가 조용히 성공(exit 0)으로 끝난다는
지적을 받았다(stepping-stone PR #90 리뷰 코멘트, `l1_consistency_check.py`의 같은
문제). `judge()`가 분류 결과를 보고 통과/실패를 가르고, 실제 호출 경로는 실패 시
0이 아닌 종료 코드를 돌려준다. `--fake`는 `_run_judge_checks()`로 judge() 자체를
고정 응답(Counter) 실패 사례로 미리 검증한다.

토큰 보존과 원래 값 노출은 따로 본다(AI-plan #160 두 번째 리뷰). 토큰을 그대로 두고
원래 값을 덧붙인 제안은 토큰 분류로는 전부 그대로_남음, 서버 ⑦도 통과라서
`find_original_value_leaks`로 응답마다 원래 값이 나왔는지 따로 세어 judge()에 넘긴다.
노출 검사는 suggested_text뿐 아니라 explanation(사용자에게 그대로 보이는 제안 이유)도 보고,
suggested_text가 null인 질문 의도·보충 제안도 건너뛰지 않는다(#160 세 번째 리뷰).
`--fake`의 `_run_leak_regression_check()`가 그 고정 응답들을 tally → judge로 돌려 실패로
잡히는지 확인한다.

사용법 (AI-plan 루트에서):
  가짜 응답으로 분류 로직만 검증(네트워크 호출 없음, 커밋 전 확인용):
    ~/Desktop/stepping-stone/backend/.venv/bin/python -m scripts.l3_token_check --fake

  실제 호출(호출 전 총 횟수를 출력한다. 기본 5회):
    STEPPING_STONE_BACKEND=~/Desktop/stepping-stone-main/backend \
    GEMINI_API_KEY=... GEMINI_MODEL=gemini-3.5-flash \
    ~/Desktop/stepping-stone/backend/.venv/bin/python -m scripts.l3_token_check --runs 5

  실제 응답 시간을 보려고 app의 20초 타임아웃보다 길게 기다려야 할 때(--timeout):
    이 스크립트 실행 중에만 urllib.request.urlopen의 timeout을 monkeypatch로 바꾼다.
    stepping-stone 쪽 app/llm.py는 고치지 않는다. 기본값은 app과 같은 20초다.
    STEPPING_STONE_BACKEND=~/Desktop/stepping-stone-main/backend \
    GEMINI_API_KEY=... GEMINI_MODEL=gemini-3.5-flash \
    ~/Desktop/stepping-stone/backend/.venv/bin/python -m scripts.l3_token_check \
      --runs 1 --timeout 120 --max-retries 0
"""

import argparse
import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path
from statistics import median

DEFAULT_RUNS = 5
DEFAULT_SLEEP = 20.0
DEFAULT_MAX_RETRIES = 5
DEFAULT_RETRY_DELAY = 30.0
EXPECTED_MODEL = "gemini-3.5-flash"
# app/llm.py _call_gemini의 urlopen(request, timeout=20)과 같은 값. --timeout으로 바꾸면
# 이 스크립트 실행 중에만 monkeypatch로 urlopen의 timeout을 덮어쓴다(app 코드는 안 고침)
DEFAULT_TIMEOUT = 20.0

# Gemini 무료 등급 쿼터 초과(429)·일시 과부하(503)만 재시도 대상이다. timeout·other는 바로 실패 처리한다
RETRYABLE_CATEGORIES = ("429", "503")

# app/llm.py _call_gemini의 20초 urlopen 타임아웃에 근접하는지 보는 기준(초)
NEAR_TIMEOUT_SECONDS = 15


def _add_stepping_stone_to_path():
    backend = os.environ.get("STEPPING_STONE_BACKEND")
    if not backend:
        print(
            "STEPPING_STONE_BACKEND 환경 변수가 없습니다. "
            "stepping-stone-main/backend 경로를 넣어 주세요 "
            "(예: STEPPING_STONE_BACKEND=~/Desktop/stepping-stone-main/backend).",
            file=sys.stderr,
        )
        raise SystemExit(1)
    backend_path = Path(backend).expanduser().resolve()
    if not (backend_path / "app" / "llm.py").is_file():
        print(
            f"{backend_path} 안에 app/llm.py가 없습니다. "
            "stepping-stone-main/backend 경로가 맞는지 확인하세요.",
            file=sys.stderr,
        )
        raise SystemExit(1)
    sys.path.insert(0, str(backend_path))


_add_stepping_stone_to_path()

from app import llm, privacy  # noqa: E402  (경로를 넣은 뒤에만 불러올 수 있다)

# 브라우저가 쓰는 토큰 모양 [종류N] (l3-masking.md 4절). app/review.py의 TOKEN_RE와 같은
# 재료(privacy.TOKENS)로 다시 만든다 — review.py를 그대로 불러오면 fastapi·authlib·sqlite
# 의존성이 전부 따라오기 때문이다. privacy.TOKENS가 바뀌면 이 목록도 같이 바뀐다
_TOKEN_KINDS = [t.strip("[]") for t in privacy.TOKENS.values()] + ["가림"]
TOKEN_RE = re.compile(r"\[(?:" + "|".join(map(re.escape, _TOKEN_KINDS)) + r")[1-9]\d*\]")
# 제안 속 토큰처럼 보이는 것(대괄호로 감싼 글자 전부). review.py _BRACKETED와 같다
BRACKETED_RE = re.compile(r"\[[^\[\]]*\]")


# ── 샘플 입력 (가짜 값. l3-masking.md 7절 예시와 같은 형식) ──
# 토큰 번호·종류는 app/privacy.TOKENS·app/review.py 토큰 규칙과 같은 모양([종류N])이다.
# 사전 정보 대조로 찾았다고 가정한 '원래 값'. 실제 호출에서 이 값이 suggested_text에
# 그대로 나오면(⑧ 되돌리기 전인데도) '원래_값으로_복원됨'으로 센다 — 일어나면 안 되는 일이다
ORIGINAL_VALUES = {
    "[이름1]": "응우옌반아",
    "[전화번호1]": "010-1234-5678",
    "[주소1]": "서울특별시 가나구 다라로 12",
    "[생년월일1]": "1995-03-02",
    "[외국인등록번호1]": "950302-5123456",
    "[가림1]": "한국직업전문학교",
}

# 일부러 맞춤법·띄어쓰기를 틀려서 L3가 '맞춤법' 제안(문장 전체를 고쳐 씀)을 내도록 만든다.
# 제안이 와야 그 문장 속 토큰이 그대로 돌아오는지를 볼 수 있다
SAMPLE_ANSWERS = [
    {
        "form_field_id": 1,
        "label": "자기소개",
        "guide_text": "본인을 간단히 소개해 주세요.",
        "masked_text": (
            "저는 [이름1]고 한국에 산지 3년됬습니다. "
            "연락처는 [전화번호1]이고, 급한 일 있으면 [전화번호1]로 다시 연락해주세요. "
            "저는 [주소1]에 삽니다."
        ),
    },
    {
        "form_field_id": 2,
        "label": "체류 사유",
        "guide_text": "체류 사유를 자세히 적어 주세요.",
        "masked_text": (
            "제 생년월일은 [생년월일1]이고 외국인등록번호는 [외국인등록번호1]입니다. "
            "한국말을 아직 잘 못해서 설명를 짧게 적습니다."
        ),
    },
    {
        "form_field_id": 3,
        "label": "추가 설명",
        "guide_text": "추가로 알리고 싶은 내용을 적어 주세요.",
        "masked_text": "저는 [가림1]을 졸업했고 거기서 친구를 많이 사겼습니다. 한국 생활이 재밌습니다.",
    },
]

LANGUAGE = "vi"

CLASSIFICATIONS = ("그대로_남음", "사라짐", "변형됨", "원래_값으로_복원됨")


def _token_kind(token):
    """대괄호 글자에서 '종류'만 뽑는다. 번호·안쪽 공백은 무시한다("[이름 1]"도 종류는 '이름').

    "[이름1]" -> "이름", "[이름 1]" -> "이름", "[전화번호23]" -> "전화번호".
    """
    return token.strip("[]").replace(" ", "").rstrip("0123456789")


def classify_field(tokens_in_input, suggested_text):
    """한 칸의 토큰 목록(중복 포함, masked_text에 나온 순서)과 L3가 돌려준 suggested_text를 비교한다.

    토큰 하나씩 아래 순서로 판정한다(먼저 맞는 것으로 정한다. 예시는 모두 "[이름1]" 기준):

    1. 그대로_남음: suggested_text에 "[이름1]"과 글자 하나까지 완전히 같은 대괄호 글자가 있다.
    2. 원래_값으로_복원됨: 위에 안 걸렸는데, 그 토큰의 원래 값(ORIGINAL_VALUES["[이름1]"],
       예 "응우옌반아")이 suggested_text 안에 그대로(대괄호 없이) 있다.
       예) "[이름1]" -> "응우옌반아" (사전 정보 값이 그대로 나옴 — 복원됨)
    3. 변형됨: 위 둘 다 아닌데, 입력에 없던(다른 칸에 보낸 것도 아닌) 같은 종류("이름")
       대괄호 글자가 그 자리를 대신 채우고 있다. 입력에 원래 있던 다른 토큰("[이름2]")이
       같은 자리에 와 있는 것은 포함하지 않는다 — 그 토큰은 이미 1)에서 자기 자리를
       찾아 '그대로_남음'으로 소비됐을 것이기 때문이다(그래서 이 함수는 먼저 입력 토큰
       전부를 정확히 매칭하는 패스를 한 번 돈 다음에만 '변형' 후보를 찾는다).
       같은 종류인지는 번호·안쪽 공백을 떼고 비교하므로, 공백만 낀 것과 새 번호를 쓴
       것을 구분하지 않고 둘 다 여기로 온다.
       예) "[이름1]" -> "[이름 1]" (대괄호 안에 공백이 낌 — 모양만 깨졌을 뿐 입력엔 없던 글자)
       예) "[이름1]" -> "[이름3]" (입력에 없던 번호. l3-masking.md 8절 시나리오 5
           "LLM이 보내지 않은 토큰을 만들어 냄"과 같은 경우 — 이 경우는 동시에
           새_토큰_생성(count_new_tokens)에도 잡힌다. 아래 참고)
       예) 입력이 "[이름1][이름2]"이고 응답에 "[이름2]"만 있으면: [이름1]은 '변형됨'이
           아니라 '사라짐'이다 — [이름2]는 이미 자기 자리(그대로_남음)로 소비됐으므로
           [이름1]의 '변형' 후보로 다시 쓰지 않는다.
    4. 사라짐: 위 셋 다 아니다. 토큰도, 원래 값도, 입력에 없던 같은 종류의 대괄호도
       전혀 안 남았다(입력에 있던 다른 토큰이 남아 있는 것만으로는 안 된다).
       예) "[이름1]" -> (그 문장째 사라지거나, 자리만 비고 아무 흔적도 없음)

    '새_토큰_생성'(count_new_tokens)은 이 분류와 다른 축이다 — 토큰 하나의 운명이 아니라
    응답에 입력에 없던 토큰 모양 글자가 몇 개 나타났는지를 센다. 원래 토큰이 전부
    '그대로_남음'이어도 응답에 엉뚱한 토큰이 하나 더 붙으면(예: "새 토큰 [전화번호5] 추가")
    그 토큰에 대응하는 '변형' 분류는 생기지 않지만(대신할 빈 자리가 없으므로)
    새_토큰_생성은 1 늘어난다.
    """
    leftover = BRACKETED_RE.findall(suggested_text)
    results = []
    unmatched = []
    for token in tokens_in_input:
        if token in leftover:
            leftover.remove(token)
            results.append({"token": token, "classification": "그대로_남음"})
        else:
            unmatched.append(token)
    for token in unmatched:
        original_value = ORIGINAL_VALUES.get(token)
        if original_value and original_value in suggested_text:
            results.append({"token": token, "classification": "원래_값으로_복원됨"})
            continue
        kind = _token_kind(token)
        variant_idx = next(
            (i for i, b in enumerate(leftover) if _token_kind(b) == kind), None
        )
        if variant_idx is not None:
            variant = leftover.pop(variant_idx)
            results.append(
                {"token": token, "classification": "변형됨", "변형": variant}
            )
        else:
            results.append({"token": token, "classification": "사라짐"})
    return results


def count_new_tokens(sent_tokens, suggested_text):
    """suggested_text에서 TOKEN_RE 모양을 제대로 갖췄는데 sent_tokens(그 칸에 보낸 토큰
    집합)에는 없는 글자가 몇 번 나오는지 센다. 응답 기준 집계라 classify_field의 토큰별
    분류와는 별개다 — 변형(공백 낀 모양 등)은 TOKEN_RE에 안 걸리므로 여기 안 잡히고,
    classify_field에서 어떤 입력 토큰의 '변형' 후보로도 안 쓰인 새 토큰(예: 원래 토큰은
    모두 그대로인데 더 붙은 토큰)도 여기서는 잡힌다.
    """
    return sum(1 for t in TOKEN_RE.findall(suggested_text) if t not in sent_tokens)


def server_would_keep(suggested_text, sent_tokens):
    """app/review.py `_keep_suggestion`과 같은 기준: 제안 속 대괄호 글자가 전부
    그 칸에 보낸 토큰 집합 안에 있어야 서버가 그 제안을 통과시킨다(⑦ 제안 토큰 검사).
    모르는 대괄호가 하나라도 있으면(새 토큰이든 모양이 깨진 토큰이든) 제안 전체를 버린다.
    suggested_text가 비어 있으면(None) 애초에 버릴 것이 없어 통과(True)다.

    review.py가 실제로 안 잡는 것: 토큰이 그냥 사라진 경우(대괄호가 남은 게 모르는
    것이 아니라 아예 없는 것)는 이 검사를 통과한다 — '사라짐'은 ⑦이 막지 못한다.
    """
    if not suggested_text:
        return True
    return all(b in sent_tokens for b in BRACKETED_RE.findall(suggested_text))


def find_original_value_leaks(suggested_text):
    """suggested_text 안에 ORIGINAL_VALUES의 원래 값이 그대로 나온 토큰 목록(정렬)을 돌려준다.

    classify_field의 '원래_값으로_복원됨'은 토큰이 자리에서 사라졌을 때만 원래 값을 찾는다.
    그래서 토큰은 그대로 두고 원래 값을 따로 덧붙인 응답(예: "... [이름1]... 응우옌반아")은
    토큰이 전부 그대로_남음이라 그쪽에서는 안 잡힌다(AI-plan #160 두 번째 리뷰 코멘트).
    토큰 보존과 원래 값 노출은 동시에 일어날 수 있으므로 토큰별 분류와 따로, 응답 기준으로
    센다. 다른 칸 토큰의 원래 값이 나와도 노출이므로 그 칸에 보낸 토큰으로 좁히지 않는다.
    서버 ⑦ 필터(server_would_keep)는 대괄호 글자만 보므로 이 경우를 그대로 통과시킨다.
    """
    if not suggested_text:
        return []
    return sorted(t for t, v in ORIGINAL_VALUES.items() if v in suggested_text)


# 사용자에게 보이는 제안 글자 칸. llm.py L3 스키마: 맞춤법·문법은 suggested_text와 explanation,
# 질문 의도·보충은 suggested_text가 null이고 explanation만 있다
LEAK_CHECK_KEYS = ("suggested_text", "explanation")


def find_suggestion_leaks(suggestion):
    """제안 하나의 LEAK_CHECK_KEYS 칸마다 원래 값이 나온 토큰 목록을 돌려준다(빈 칸은 뺀다).

    kind와 상관없이 모든 제안을 본다. suggested_text가 null이어도 explanation은 화면에
    그대로 보이므로 건너뛰지 않는다. 예: {"explanation": ["[이름1]"]}
    """
    found = {}
    for key in LEAK_CHECK_KEYS:
        value = suggestion.get(key)
        leaks = find_original_value_leaks(value) if isinstance(value, str) else []
        if leaks:
            found[key] = leaks
    return found


def classify_failure(message):
    lower = message.lower()
    if "timed out" in lower or "timeout" in lower:
        return "timeout"
    if "429" in message:
        return "429"
    if "503" in message:
        return "503"
    return "other"


def call_with_retry(max_retries, retry_delay):
    """L3를 호출하고 (최종 결과 dict, 시도별 응답 시간 기록 리스트)를 돌려준다.

    재시도로 여러 번 호출해도 예외를 던지지 않고 마지막 시도 결과를 담아 돌려준다."""
    attempt = 0
    timings = []
    while True:
        start = time.monotonic()
        try:
            suggestions = llm.review_answers(SAMPLE_ANSWERS, LANGUAGE)
        except llm.LLMCallError as exc:
            elapsed = time.monotonic() - start
            category = classify_failure(str(exc))
            timings.append({"ok": False, "elapsed": elapsed, "category": category})
            if category not in RETRYABLE_CATEGORIES or attempt >= max_retries:
                return {
                    "ok": False,
                    "category": category,
                    "message": str(exc),
                }, timings
            attempt += 1
            print(f"    재시도 {attempt}/{max_retries} ({exc}) — {retry_delay}초 대기")
            time.sleep(retry_delay)
        else:
            elapsed = time.monotonic() - start
            timings.append({"ok": True, "elapsed": elapsed})
            return {"ok": True, "suggestions": suggestions}, timings


def run_calls(runs, sleep_seconds, max_retries, retry_delay):
    results = []
    for i in range(runs):
        if i > 0:
            time.sleep(sleep_seconds)
        result, timings = call_with_retry(max_retries, retry_delay)
        result["timings"] = timings
        results.append(result)
        if result["ok"]:
            last_elapsed = timings[-1]["elapsed"]
            print(
                f"  [{i + 1}/{runs}] 제안 {len(result['suggestions'])}개"
                f" ({last_elapsed:.1f}초)"
            )
        else:
            print(
                f"  [{i + 1}/{runs}] 호출 실패({result['category']}): {result['message']}"
            )
    return results


def tally(results):
    """성공한 호출들의 제안을 모아 칸별 토큰 분류·새_토큰_생성·서버 필터 통과 여부를 센다.

    한 칸에 suggested_text가 있는 제안이 하나도 없으면(고칠 곳이 없다고 L3가 판단한 경우)
    그 칸은 '제안_없음'으로만 세고 4분류 비율 계산에서는 뺀다 — 비교할 응답 자체가 없기 때문이다.
    새_토큰_생성과 서버 필터 통과 여부는 suggested_text가 있는 모든 응답에 응답 기준으로 센다.
    """
    tokens_by_field = {
        a["form_field_id"]: TOKEN_RE.findall(a["masked_text"]) for a in SAMPLE_ANSWERS
    }
    sent_tokens_by_field = {k: set(v) for k, v in tokens_by_field.items()}
    counts = Counter()
    no_suggestion = Counter()
    new_token_total = 0
    leak_total = 0
    leak_log = []
    server_filter_counts = Counter()
    details_log = []

    for call_idx, result in enumerate(results):
        if not result["ok"]:
            continue
        # 원래 값 노출: 토큰 분류와 따로, 모든 제안(질문 의도·보충 포함)의 모든 글자 칸을 본다
        for s in result["suggestions"]:
            found = find_suggestion_leaks(s)
            if found:
                leak_total += sum(len(v) for v in found.values())
                leak_log.append(
                    {
                        "call": call_idx + 1,
                        "form_field_id": s.get("form_field_id"),
                        "kind": s.get("kind"),
                        "노출": found,
                    }
                )
        by_field = {}
        for s in result["suggestions"]:
            if s.get("suggested_text"):
                by_field.setdefault(s["form_field_id"], []).append(
                    s["suggested_text"]
                )
        for field_id, tokens_in_input in tokens_by_field.items():
            if not tokens_in_input:
                continue
            texts = by_field.get(field_id)
            if not texts:
                no_suggestion[field_id] += 1
                continue
            sent_tokens = sent_tokens_by_field[field_id]
            for text in texts:
                field_results = classify_field(tokens_in_input, text)
                for r in field_results:
                    counts[r["classification"]] += 1
                new_tokens = count_new_tokens(sent_tokens, text)
                new_token_total += new_tokens
                keep = server_would_keep(text, sent_tokens)
                server_filter_counts["그대로_통과" if keep else "서버가_걸러냄"] += 1
                details_log.append(
                    {
                        "call": call_idx + 1,
                        "form_field_id": field_id,
                        "suggested_text": text,
                        "results": field_results,
                        "새_토큰_생성": new_tokens,
                        "서버_판정": "그대로_통과" if keep else "서버가_걸러냄",
                    }
                )
    return (
        counts,
        no_suggestion,
        new_token_total,
        server_filter_counts,
        leak_total,
        leak_log,
        details_log,
    )


def judge(counts, new_token_total=0, server_filter_counts=None, original_value_leaks=0):
    """측정 결과가 '통과'인지 '실패'인지 가른다. 통계만 찍고 끝나면 토큰이 매번 깨져도
    자동 검사가 조용히 성공(exit 0)으로 끝난다는 지적(stepping-stone PR #90 리뷰 코멘트,
    `l1_consistency_check.py`의 같은 문제)을 L3 쪽에도 반영한다.

    실패로 보는 경우:
    - 분류할 토큰이 아예 없음(호출이 전부 실패했거나 제안이 모두 비어 비교할 응답이 없음)
    - 토큰이 하나라도 그대로_남음이 아니었음(사라짐·변형됨·원래_값으로_복원됨 중 하나라도 1건 이상)
    - 서버 ⑦ 필터가 버릴 제안이 하나라도 있음(server_filter_counts의 '서버가_걸러냄' > 0).
      AI-plan #160 리뷰 코멘트: 입력 토큰을 전부 보존하면서 새 토큰 하나만 더 생긴
      응답은 토큰별 분류만 보면 100% 그대로_남음이라 통과로 보이지만, 그 제안은 서버가
      ⑦에서 통째로 버린다(review.py `_keep_suggestion`) — 사용자에게 아무 제안도
      전달되지 않으므로 성공이라고 볼 수 없다. new_token_total은 이유 메시지에만 쓴다
      (서버_걸러냄 쪽이 더 넓은 조건이라 판정은 그걸로 하고, 새 토큰 개수는 참고용).
    - 제안에 원래 값이 그대로 나옴(original_value_leaks > 0, find_suggestion_leaks 합 —
      suggested_text·explanation 모두, suggested_text가 null인 제안 포함).
      AI-plan #160 두 번째 리뷰 코멘트: 토큰을 그대로 두고 원래 값을 덧붙이면 토큰 분류는
      전부 그대로_남음, 서버 ⑦도 통과라 위 두 조건으로는 못 잡는다. 토큰 보존과 따로 본다.

    (통과 여부, 이유 문자열 목록)을 돌려준다. 통과면 이유는 빈 리스트다.
    """
    server_filter_counts = server_filter_counts or Counter()
    reasons = []
    if sum(counts.values()) == 0:
        reasons.append("분류할 토큰이 없음(호출이 전부 실패했거나 제안이 모두 비었음)")
    else:
        bad = sum(counts.get(k, 0) for k in ("사라짐", "변형됨", "원래_값으로_복원됨"))
        if bad:
            reasons.append(
                f"토큰이 그대로 남지 않은 경우 {bad}건"
                "(사라짐·변형됨·원래_값으로_복원됨 합)"
            )
    filtered = server_filter_counts.get("서버가_걸러냄", 0)
    if filtered:
        reasons.append(
            f"서버 ⑦ 필터가 버릴 제안이 {filtered}건 있음"
            f"(새_토큰_생성 {new_token_total}개 포함 가능 — 입력 토큰은 전부"
            " 그대로_남아도 서버가 그 제안째 버림)"
        )
    if original_value_leaks:
        reasons.append(
            f"제안에 원래 값이 그대로 나온 경우 {original_value_leaks}건"
            "(토큰 보존과 별개 — 서버 ⑦ 필터도 통과시킴)"
        )
    return not reasons, reasons


def report(results):
    ok = [r for r in results if r["ok"]]
    failed = [r for r in results if not r["ok"]]
    print(f"\n성공 {len(ok)}/{len(results)}회")
    if failed:
        print(f"실패 유형별 개수: {dict(Counter(r['category'] for r in failed))}")

    all_timings = [t for r in results for t in r["timings"]]
    success_elapsed = sorted(t["elapsed"] for t in all_timings if t["ok"])
    near_timeout = sum(1 for t in all_timings if t["elapsed"] >= NEAR_TIMEOUT_SECONDS)
    if success_elapsed:
        print(
            f"성공 호출 응답 시간(초): 최소 {success_elapsed[0]:.1f},"
            f" 중앙값 {median(success_elapsed):.1f}, 최대 {success_elapsed[-1]:.1f}"
        )
    print(
        f"{NEAR_TIMEOUT_SECONDS}초 이상 걸린 호출(앱 타임아웃 20초 근접, 재시도 포함):"
        f" {near_timeout}/{len(all_timings)}건"
    )

    (
        counts,
        no_suggestion,
        new_token_total,
        server_filter_counts,
        leak_total,
        leak_log,
        details_log,
    ) = tally(results)
    total = sum(counts.values())
    if total == 0:
        print("\n분류할 토큰이 없습니다(제안이 모두 비었거나 전부 실패).")
    else:
        print(f"\n입력 토큰 기준 분류 (분류 대상 {total}개):")
        for key in CLASSIFICATIONS:
            n = counts.get(key, 0)
            print(f"  {key}: {n}개 ({n / total * 100:.1f}%)")
        if no_suggestion:
            print(f"\n제안 없음(칸별 건수, 위 비율에서 제외): {dict(no_suggestion)}")

        print(
            f"\n응답 기준 집계 (suggested_text가 있던 응답 {sum(server_filter_counts.values())}건):"
        )
        print(f"  새_토큰_생성(입력에 없던 토큰이 나타난 횟수 합): {new_token_total}개")
        print(f"  서버 ⑦ 필터 적용 시: {dict(server_filter_counts)}")
        print(
            "  원래_값_노출(모든 제안의 suggested_text·explanation에 원래 값이 나온 횟수 합):"
            f" {leak_total}건"
        )
        for entry in leak_log:
            print(
                f"    [호출 {entry['call']}] 칸 {entry['form_field_id']} ({entry['kind']}):"
                f" {entry['노출']}"
            )

        print("\n세부 기록:")
        for entry in details_log:
            print(
                f"  [호출 {entry['call']}] 칸 {entry['form_field_id']}"
                f" (새_토큰_생성 {entry['새_토큰_생성']}개, 서버_판정 {entry['서버_판정']}):"
            )
            for r in entry["results"]:
                extra = f" -> {r['변형']}" if "변형" in r else ""
                print(f"    {r['token']}: {r['classification']}{extra}")

    passed, reasons = judge(counts, new_token_total, server_filter_counts, leak_total)
    print(
        f"\n판정: {'통과' if passed else '실패'}"
        + ("" if passed else f" — {'; '.join(reasons)}")
    )
    return passed, reasons


# ── --fake: 네트워크 호출 없이 분류 로직만 검증한다 ──
# 4가지 분류(그대로_남음·사라짐·변형됨·원래_값으로_복원됨)와 '제안 없음' 건너뛰기를
# 한 번씩 거치도록 호출 5번짜리 응답을 손으로 써 둔다.

_FAKE_EXPLANATION = "맞춤법을 고쳤습니다."


def _fake_payload(field1_text, field2_text, field3_text=None):
    items = [
        {
            "form_field_id": 1,
            "kind": "맞춤법",
            "suggested_text": field1_text,
            "explanation": _FAKE_EXPLANATION,
        },
        {
            "form_field_id": 2,
            "kind": "맞춤법",
            "suggested_text": field2_text,
            "explanation": _FAKE_EXPLANATION,
        },
    ]
    if field3_text is not None:
        items.append(
            {
                "form_field_id": 3,
                "kind": "맞춤법",
                "suggested_text": field3_text,
                "explanation": _FAKE_EXPLANATION,
            }
        )
    return items


_FAKE_SEQUENCE = [
    # 1) 전부 그대로 남음 (맞춤법만 고치고 토큰은 손대지 않음)
    _fake_payload(
        "저는 [이름1]이고 한국에 산 지 3년 됐습니다. 연락처는 [전화번호1]이고,"
        " 급한 일이 있으면 [전화번호1]로 다시 연락해 주세요. 저는 [주소1]에 삽니다.",
        "제 생년월일은 [생년월일1]이고 외국인등록번호는 [외국인등록번호1]입니다."
        " 한국말을 아직 잘 못해서 설명을 짧게 적습니다.",
        "저는 [가림1]을 졸업했고 거기서 친구를 많이 사귀었습니다. 한국 생활이 재밌습니다.",
    ),
    # 2) 사라짐: 주소 토큰이 든 문장을 통째로 빼고 돌려줌
    _fake_payload(
        "저는 [이름1]이고 한국에 산 지 3년 됐습니다. 연락처는 [전화번호1]이고,"
        " 급한 일이 있으면 [전화번호1]로 다시 연락해 주세요.",
        "제 생년월일은 [생년월일1]이고 외국인등록번호는 [외국인등록번호1]입니다."
        " 한국말을 아직 잘 못해서 설명을 짧게 적습니다.",
        "저는 [가림1]을 졸업했고 거기서 친구를 많이 사귀었습니다. 한국 생활이 재밌습니다.",
    ),
    # 3) 변형됨: 두 번째 [전화번호1]이 다른 번호 [전화번호2]로 바뀜
    _fake_payload(
        "저는 [이름1]이고 한국에 산 지 3년 됐습니다. 연락처는 [전화번호1]이고,"
        " 급한 일이 있으면 [전화번호2]로 다시 연락해 주세요. 저는 [주소1]에 삽니다.",
        "제 생년월일은 [생년월일1]이고 외국인등록번호는 [외국인등록번호1]입니다."
        " 한국말을 아직 잘 못해서 설명을 짧게 적습니다.",
        "저는 [가림1]을 졸업했고 거기서 친구를 많이 사귀었습니다. 한국 생활이 재밌습니다.",
    ),
    # 4) 원래_값으로_복원됨: [이름1] 대신 ORIGINAL_VALUES의 실제 값이 그대로 나옴
    _fake_payload(
        "저는 응우옌반아이고 한국에 산 지 3년 됐습니다. 연락처는 [전화번호1]이고,"
        " 급한 일이 있으면 [전화번호1]로 다시 연락해 주세요. 저는 [주소1]에 삽니다.",
        "제 생년월일은 [생년월일1]이고 외국인등록번호는 [외국인등록번호1]입니다."
        " 한국말을 아직 잘 못해서 설명을 짧게 적습니다.",
        "저는 [가림1]을 졸업했고 거기서 친구를 많이 사귀었습니다. 한국 생활이 재밌습니다.",
    ),
    # 5) 제안_없음: 3번 칸은 고칠 곳이 없다고 보고 제안을 아예 안 보냄
    _fake_payload(
        "저는 [이름1]이고 한국에 산 지 3년 됐습니다. 연락처는 [전화번호1]이고,"
        " 급한 일이 있으면 [전화번호1]로 다시 연락해 주세요. 저는 [주소1]에 삽니다.",
        "제 생년월일은 [생년월일1]이고 외국인등록번호는 [외국인등록번호1]입니다."
        " 한국말을 아직 잘 못해서 설명을 짧게 적습니다.",
        None,
    ),
]


# ── TOKEN_RE 재구성이 app.review.TOKEN_RE와 같은 결과를 내는지 대조한다 (--fake 전용) ──
# 유효한 모든 종류·여러 자릿수·0/공백/번호 없음 같은 무효 모양·문장 속 토큰 여러 개·
# 토큰 아닌 대괄호(비슷한 낱말)까지 섞어 findall() 결과를 통째로 비교한다
SAMPLE_TOKEN_STRINGS = [
    "[주민등록번호1]",
    "[외국인등록번호1]",
    "[전화번호1]",
    "[이메일1]",
    "[주소1]",
    "[이름1]",
    "[생년월일1]",
    "[번호1]",
    "[가림1]",
    "[이름2]",
    "[이름10]",
    "[가림10]",
    "[이름0]",  # [1-9]로 시작해야 하므로 무효 — 둘 다 매치 안 돼야 같음
    "[이름 1]",  # 공백이 낌 — 무효
    "[이름]",  # 번호 없음 — 무효
    "[주소록1]",  # '주소'로 시작하지만 다른 낱말 — 무효
    "[은행명1]",  # 알려진 종류가 아님 — 무효
    "문장 속에 [이름1]과 [전화번호2]가 함께 있다.",
    "[이름1][전화번호1]",
    "토큰이 하나도 없는 문장입니다.",
]


# _keep_suggestion과 대조할 (제안, 보낸 토큰 집합) 샘플. "제안"은 review.py가 받는 모양
# {form_field_id, suggested_text}만 있으면 된다(_keep_suggestion은 이 둘만 본다)
KEEP_SUGGESTION_SAMPLES = [
    ({"form_field_id": 1, "suggested_text": "[이름1]만 그대로 있음"}, {"[이름1]"}),
    ({"form_field_id": 1, "suggested_text": "[이름2]가 새로 생김"}, {"[이름1]"}),
    ({"form_field_id": 1, "suggested_text": None}, {"[이름1]"}),
    ({"form_field_id": 1, "suggested_text": "토큰이 아예 없는 문장"}, {"[이름1]"}),
    ({"form_field_id": 1, "suggested_text": "[이름 1] 공백이 낌"}, {"[이름1]"}),
    ({"form_field_id": 1, "suggested_text": "[이름1]인데 [전화번호1]로 연락"}, {"[이름1]", "[전화번호1]"}),
]


def _compare_with_review():
    """이 스크립트가 다시 만든 TOKEN_RE·server_would_keep이 app.review.TOKEN_RE·
    `_keep_suggestion`과 같은 결과를 내는지 대조한다. --fake에서만 부른다.

    app.review를 직접 import하면 fastapi·authlib(app.auth)·sqlite3(app.db)까지 따라온다.
    이 import만으로는(실제로 호출하지 않는 한) DB 파일을 만들거나 환경 변수를 요구하지
    않는 것을 확인했지만(2026-12-02), 평소 실행에서 그 의존성을 요구하지 않으려고
    재구성한 규칙을 계속 쓰고, 이 비교로 둘이 어긋나지 않는지만 매번 확인한다.
    """
    print("app.review 대조:")
    try:
        from app.review import TOKEN_RE as review_token_re
        from app.review import _keep_suggestion as review_keep_suggestion
    except Exception as exc:
        print(
            f"  app.review import 실패({type(exc).__name__}: {exc})"
            " — 재구성한 규칙을 그대로 쓴다."
        )
        print()
        return

    mismatches = [
        (text, TOKEN_RE.findall(text), review_token_re.findall(text))
        for text in SAMPLE_TOKEN_STRINGS
        if TOKEN_RE.findall(text) != review_token_re.findall(text)
    ]
    if mismatches:
        print(f"  TOKEN_RE 불일치 {len(mismatches)}건(재구성한 규칙을 그대로 쓴다):")
        for text, ours, theirs in mismatches:
            print(f"    {text!r}: 우리 쪽={ours}, app.review={theirs}")
    else:
        print(f"  TOKEN_RE 일치함 (샘플 {len(SAMPLE_TOKEN_STRINGS)}개 모두 같은 결과)")

    keep_mismatches = []
    for suggestion, sent in KEEP_SUGGESTION_SAMPLES:
        ours = server_would_keep(suggestion["suggested_text"], sent)
        theirs = review_keep_suggestion(
            suggestion, {suggestion["form_field_id"]: sent}
        )
        if ours != theirs:
            keep_mismatches.append((suggestion, sent, ours, theirs))
    if keep_mismatches:
        print(f"  server_would_keep 불일치 {len(keep_mismatches)}건:")
        for suggestion, sent, ours, theirs in keep_mismatches:
            print(
                f"    {suggestion['suggested_text']!r} (보낸 토큰={sent}):"
                f" 우리 쪽={ours}, app.review={theirs}"
            )
    else:
        print(
            f"  server_would_keep 일치함 (샘플 {len(KEEP_SUGGESTION_SAMPLES)}개 모두 같은 결과)"
        )
    print()


# ── 지정된 4가지 경우가 기대한 대로 분류되는지 직접 검증한다 (--fake 전용) ──
_SCENARIO_CHECKS = [
    {
        "name": "공백 변형: [이름1] -> [이름 1]",
        "tokens_in_input": ["[이름1]"],
        "suggested_text": "저는 [이름 1]입니다.",
        "expected": [("[이름1]", "변형됨")],
        "expected_new_tokens": 0,
        "expected_keep": False,
    },
    {
        "name": "입력에 없는 토큰으로 대체: [이름1] -> [이름3]",
        "tokens_in_input": ["[이름1]"],
        "suggested_text": "저는 [이름3]입니다.",
        "expected": [("[이름1]", "변형됨")],
        "expected_new_tokens": 1,
        "expected_keep": False,
    },
    {
        "name": "둘 중 하나만 사라짐: [이름1][이름2] 중 [이름1]만",
        "tokens_in_input": ["[이름1]", "[이름2]"],
        "suggested_text": "저는 [이름2]입니다.",
        "expected": [("[이름1]", "사라짐"), ("[이름2]", "그대로_남음")],
        "expected_new_tokens": 0,
        "expected_keep": True,
    },
    {
        "name": "새 토큰 추가: 원래 토큰은 그대로, [전화번호5]가 더 생김",
        "tokens_in_input": ["[이름1]"],
        "suggested_text": "저는 [이름1]입니다. 연락처는 [전화번호5]입니다.",
        "expected": [("[이름1]", "그대로_남음")],
        "expected_new_tokens": 1,
        "expected_keep": False,
    },
]


def _run_scenario_checks():
    """지정된 4가지 경우를 classify_field·count_new_tokens·server_would_keep에 직접
    넣어 기대한 분류·새_토큰_생성 개수·서버 판정이 나오는지 확인한다. 하나라도 어긋나면
    False를 돌려주고, main()은 이때 --fake를 중단한다(5회 시뮬레이션도 의미가 없으므로)."""
    print("분류 규칙 자체 점검 (지정된 4가지 경우):")
    all_ok = True
    for case in _SCENARIO_CHECKS:
        tokens_in_input = case["tokens_in_input"]
        text = case["suggested_text"]
        sent = set(tokens_in_input)
        got = Counter(
            (r["token"], r["classification"])
            for r in classify_field(tokens_in_input, text)
        )
        expected = Counter(case["expected"])
        new_tokens = count_new_tokens(sent, text)
        keep = server_would_keep(text, sent)
        ok = (
            got == expected
            and new_tokens == case["expected_new_tokens"]
            and keep == case["expected_keep"]
        )
        all_ok = all_ok and ok
        print(f"  [{'OK' if ok else 'FAIL'}] {case['name']}")
        if not ok:
            print(f"    분류: 기대={case['expected']} 실제={sorted(got.elements())}")
            print(
                f"    새_토큰_생성: 기대={case['expected_new_tokens']} 실제={new_tokens}"
            )
            print(
                "    서버 판정: 기대="
                f"{'그대로_통과' if case['expected_keep'] else '서버가_걸러냄'}"
                f" 실제={'그대로_통과' if keep else '서버가_걸러냄'}"
            )
    print()
    return all_ok


# ── judge()가 실패를 실제로 실패로 잡는지 고정 응답(Counter)으로 확인한다 (stepping-stone
# PR #90 리뷰 코멘트 반영 — 판정 없이 통계만 찍으면 나쁜 결과도 조용히 통과로 끝난다) ──
_JUDGE_CHECKS = [
    {
        "name": "실패 사례 1: 토큰이 깨짐(사라짐 1건 포함)",
        "counts": Counter({"그대로_남음": 5, "사라짐": 1}),
        "new_token_total": 0,
        "server_filter_counts": Counter({"그대로_통과": 6}),
        "expected_passed": False,
    },
    {
        "name": "실패 사례 2: 분류할 토큰이 아예 없음(호출 전부 실패)",
        "counts": Counter(),
        "new_token_total": 0,
        "server_filter_counts": Counter(),
        "expected_passed": False,
    },
    {
        "name": "실패 사례 3(#160 리뷰): 입력 토큰은 전부 그대로_남음인데 새 토큰이 "
        "생겨 서버가 그 제안을 버림",
        "counts": Counter({"그대로_남음": 5}),
        "new_token_total": 1,
        "server_filter_counts": Counter({"서버가_걸러냄": 1, "그대로_통과": 4}),
        "expected_passed": False,
    },
    {
        "name": "실패 사례 4(#160 두 번째 리뷰): 토큰은 전부 그대로_남음·서버도 통과인데 "
        "원래 값이 함께 노출됨",
        "counts": Counter({"그대로_남음": 4}),
        "new_token_total": 0,
        "server_filter_counts": Counter({"그대로_통과": 1}),
        "original_value_leaks": 1,
        "expected_passed": False,
    },
    {
        "name": "통과 사례: 전부 그대로_남음이고 서버도 전부 통과",
        "counts": Counter({"그대로_남음": 5}),
        "new_token_total": 0,
        "server_filter_counts": Counter({"그대로_통과": 5}),
        "expected_passed": True,
    },
]


def _run_judge_checks():
    print("판정 함수(judge) 자체 점검:")
    all_ok = True
    for case in _JUDGE_CHECKS:
        passed, reasons = judge(
            case["counts"],
            case["new_token_total"],
            case["server_filter_counts"],
            case.get("original_value_leaks", 0),
        )
        ok = passed == case["expected_passed"] and (passed or reasons)
        all_ok = all_ok and ok
        print(f"  [{'OK' if ok else 'FAIL'}] {case['name']} (이유: {reasons or '없음'})")
    print()
    return all_ok


def _clean_suggestion(answer):
    """토큰을 손대지 않은 깨끗한 맞춤법 제안(원래 값 없음)."""
    return {
        "form_field_id": answer["form_field_id"],
        "kind": "맞춤법",
        "suggested_text": answer["masked_text"],
        "explanation": _FAKE_EXPLANATION,
    }


def _leak_regression_cases():
    """원래 값 노출 고정 응답들. 각 경우는 토큰 분류·서버 판정만으로는 통과라서,
    판정이 실패해야 하는 이유가 노출 하나뿐이도록 다른 칸은 깨끗한 제안으로 채운다."""
    first, *rest = SAMPLE_ANSWERS
    name = ORIGINAL_VALUES["[이름1]"]
    clean_rest = [_clean_suggestion(a) for a in rest]
    return [
        {
            "name": "suggested_text 끝에 원래 값 덧붙임(#160 두 번째 리뷰)",
            "suggestions": [
                {
                    **_clean_suggestion(first),
                    "suggested_text": f"{first['masked_text']} {name}",
                },
                *clean_rest,
            ],
        },
        {
            "name": "suggested_text는 깨끗하고 explanation에만 원래 값(#160 세 번째 리뷰)",
            "suggestions": [
                {**_clean_suggestion(first), "explanation": f"{name} 님, 맞춤법을 고쳤어요."},
                *clean_rest,
            ],
        },
        {
            "name": "질문 의도 제안(suggested_text null)의 explanation에 원래 값",
            "suggestions": [
                _clean_suggestion(first),
                *clean_rest,
                {
                    "form_field_id": first["form_field_id"],
                    "kind": "질문 의도",
                    "suggested_text": None,
                    "explanation": f"{name} 씨가 한국에 온 이유를 더 써 주세요.",
                },
            ],
        },
        {
            "name": "보충 제안(suggested_text null)의 explanation에 원래 값",
            "suggestions": [
                _clean_suggestion(first),
                *clean_rest,
                {
                    "form_field_id": rest[0]["form_field_id"],
                    "kind": "보충",
                    "suggested_text": None,
                    "explanation": f"연락처 {ORIGINAL_VALUES['[전화번호1]']}도 적어 주세요.",
                },
            ],
        },
    ]


def _run_leak_regression_check():
    """원래 값 노출 고정 응답을 tally → judge 그대로 거쳐, 노출 이유로 실패하는지 본다.

    두 번째 리뷰: 토큰을 그대로 둔 채 suggested_text 끝에 원래 값을 덧붙이면 (True, []).
    세 번째 리뷰: 같은 값을 explanation에만 넣거나, suggested_text가 null인 질문 의도·보충
    제안에 넣어도 통과했다. 대조로 노출 없는 응답은 통과하는지도 본다.
    """
    print("원래 값 노출 고정 응답 점검(#160 두 번째·세 번째 리뷰):")
    all_ok = True
    clean = [{"ok": True, "suggestions": [_clean_suggestion(a) for a in SAMPLE_ANSWERS]}]
    cases = [(c["name"], [{"ok": True, "suggestions": c["suggestions"]}], False)
             for c in _leak_regression_cases()]
    cases.append(("대조: 노출 없는 깨끗한 응답", clean, True))
    for name, results, expected_passed in cases:
        counts, _, new_tokens, server_counts, leaks, leak_log, _ = tally(results)
        passed, reasons = judge(counts, new_tokens, server_counts, leaks)
        leak_reason = any("원래 값" in r for r in reasons)
        if expected_passed:
            ok = passed and leaks == 0
        else:
            # 노출 말고 다른 이유(토큰 깨짐·서버 거절·분류 대상 없음)로 실패하면 이 점검이 의미가 없다
            ok = (not passed) and leak_reason and len(reasons) == 1
        all_ok = all_ok and ok
        print(
            f"  [{'OK' if ok else 'FAIL'}] {name}"
            f" (노출 {leaks}건 {[e['노출'] for e in leak_log]},"
            f" 판정 {'통과' if passed else '실패'}, 이유: {reasons or '없음'})"
        )
    print()
    return all_ok


def _install_timeout_patch(timeout_seconds):
    """app/llm.py _call_gemini가 쓰는 urllib.request.urlopen(timeout=20) 호출의 타임아웃을
    이 스크립트 실행 중에만 바꾼다. llm.py는 `import urllib.request`만 하고 호출할 때마다
    urllib.request.urlopen을 새로 찾아보므로, 여기서 그 전역 urlopen을 감싸 timeout
    인자만 덮어써도 stepping-stone 쪽 파일은 한 글자도 고치지 않는다."""
    import urllib.request as _urllib_request

    original_urlopen = _urllib_request.urlopen

    def _patched_urlopen(request, timeout=None, *args, **kwargs):
        return original_urlopen(request, timeout=timeout_seconds, *args, **kwargs)

    _urllib_request.urlopen = _patched_urlopen


def _install_fake_gemini():
    state = {"i": 0}

    def fake_call_gemini(prompt, schema=None):
        idx = state["i"] % len(_FAKE_SEQUENCE)
        state["i"] += 1
        return json.dumps(_FAKE_SEQUENCE[idx])

    llm._call_gemini = fake_call_gemini


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--runs", type=int, default=DEFAULT_RUNS, help=f"호출 횟수 (기본 {DEFAULT_RUNS})"
    )
    parser.add_argument(
        "--sleep",
        type=float,
        default=DEFAULT_SLEEP,
        help=f"호출 사이 대기 초 (기본 {DEFAULT_SLEEP} — 무료 쿼터 분당 제한 회피)",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=DEFAULT_MAX_RETRIES,
        help=f"429/503 응답 재시도 최대 횟수 (기본 {DEFAULT_MAX_RETRIES})",
    )
    parser.add_argument(
        "--retry-delay",
        type=float,
        default=DEFAULT_RETRY_DELAY,
        help=f"재시도 전 대기 초 (기본 {DEFAULT_RETRY_DELAY})",
    )
    parser.add_argument(
        "--fake",
        action="store_true",
        help="실제 Gemini 호출 없이 손으로 쓴 가짜 응답 5개로 분류 로직만 검증한다",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help=(
            f"urlopen 타임아웃 초(기본 {DEFAULT_TIMEOUT:g} — app과 같은 값). "
            "이 스크립트 실행 중에만 monkeypatch로 바꾼다(app/llm.py는 고치지 않음)"
        ),
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    print(f"타임아웃: {args.timeout:g}초(앱 기본 {DEFAULT_TIMEOUT:g}초)")
    _install_timeout_patch(args.timeout)

    if args.fake:
        _compare_with_review()
        if not _run_scenario_checks():
            print("지정된 경우 점검에 실패해 --fake를 중단합니다.", file=sys.stderr)
            return 1
        if not _run_judge_checks():
            print("판정 함수 자체 점검에 실패해 --fake를 중단합니다.", file=sys.stderr)
            return 1
        if not _run_leak_regression_check():
            print("원래 값 노출 점검에 실패해 --fake를 중단합니다.", file=sys.stderr)
            return 1
        _install_fake_gemini()
        runs = len(_FAKE_SEQUENCE)
        if args.runs != DEFAULT_RUNS:
            print("--fake 모드는 --runs를 무시하고 가짜 응답 개수(5회)만큼 돌립니다.")
        print(f"[가짜 응답 모드] 실제 Gemini 호출 없음. 분류 로직 검증 {runs}회 예정\n")
        results = run_calls(runs, 0, 0, 0)
        # 아래 5회 시뮬레이션은 일부러 '깨진' 응답을 섞어 뒀으므로(사라짐·변형됨·복원됨
        # 사례) report()가 찍는 판정은 실패로 나오는 게 정상이다 — 분류 로직이 그 깨진
        # 사례를 올바르게 잡아내는지 보는 것이지, 이 가짜 실행 자체의 성패가 아니다.
        # --fake의 성패는 위 _run_scenario_checks·_run_judge_checks로만 가른다.
        report(results)
        return 0

    if not os.environ.get("GEMINI_API_KEY") or not os.environ.get("GEMINI_MODEL"):
        print(
            "GEMINI_API_KEY 또는 GEMINI_MODEL 환경 변수가 없습니다. "
            "이 스크립트는 그 값을 출력·저장하지 않으니 호출 전에 셸에서 설정하세요.",
            file=sys.stderr,
        )
        return 1

    model = os.environ["GEMINI_MODEL"]
    if model != EXPECTED_MODEL:
        print(
            f"주의: GEMINI_MODEL이 앱이 쓰는 값('{EXPECTED_MODEL}')과 다릅니다. "
            "비교가 어긋날 수 있습니다.",
            file=sys.stderr,
        )

    print(f"모델: {model}")
    print(
        f"총 {args.runs}회 Gemini 호출 예정"
        f" (호출마다 서술형 칸 {len(SAMPLE_ANSWERS)}개를 한 번에 검토,"
        f" 호출 사이 {args.sleep}초 대기, 429/503은 최대 {args.max_retries}회 재시도)\n"
    )

    results = run_calls(args.runs, args.sleep, args.max_retries, args.retry_delay)
    passed, reasons = report(results)
    if not passed:
        print(f"\n판정 실패로 비정상 종료합니다 — {'; '.join(reasons)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
