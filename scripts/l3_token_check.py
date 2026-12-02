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

사용법 (AI-plan 루트에서):
  가짜 응답으로 분류 로직만 검증(네트워크 호출 없음, 커밋 전 확인용):
    ~/Desktop/stepping-stone/backend/.venv/bin/python -m scripts.l3_token_check --fake

  실제 호출(호출 전 총 횟수를 출력한다. 기본 5회):
    STEPPING_STONE_BACKEND=~/Desktop/stepping-stone-main/backend \
    GEMINI_API_KEY=... GEMINI_MODEL=gemini-3.5-flash \
    ~/Desktop/stepping-stone/backend/.venv/bin/python -m scripts.l3_token_check --runs 5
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
    3. 변형됨: 위 둘 다 아닌데, 같은 종류("이름")인 다른 대괄호 글자가 남아 있다.
       같은 종류인지는 번호·안쪽 공백을 떼고 비교하므로, 토큰 모양이 정확히 같지 않은
       나머지는 전부 여기로 온다 — 번호가 바뀐 것(실수든 새로 만든 것이든 바깥에서는
       구분할 수 없다), 공백이 낀 것, 둘 다 '변형됨'이다.
       예) "[이름1]" -> "[이름2]" (토큰 번호가 바뀜. 원래 보낸 적 없는 번호면 l3-masking.md
           8절 시나리오 5 "LLM이 보내지 않은 토큰을 만들어 냄"과 같은 경우)
       예) "[이름1]" -> "[이름 1]" (대괄호 안에 공백이 낌 — 모양이 깨졌을 뿐 같은 자리)
    4. 사라짐: 위 셋 다 아니다. 토큰도, 원래 값도, 같은 종류의 다른 대괄호도 전혀 안 남았다.
       예) "[이름1]" -> (그 문장째 사라지거나, 자리만 비고 아무 흔적도 없음)

    한 응답 안에 쓰이지 않은 대괄호 글자는 한 번씩만 소비한다(같은 대괄호를 두 토큰이
    같이 '변형됨'으로 가리키지 않는다).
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
    """성공한 호출들의 제안을 모아 칸별 토큰 분류를 센다.

    한 칸에 suggested_text가 있는 제안이 하나도 없으면(고칠 곳이 없다고 L3가 판단한 경우)
    그 칸은 '제안_없음'으로만 세고 4분류 비율 계산에서는 뺀다 — 비교할 응답 자체가 없기 때문이다.
    """
    tokens_by_field = {
        a["form_field_id"]: TOKEN_RE.findall(a["masked_text"]) for a in SAMPLE_ANSWERS
    }
    counts = Counter()
    no_suggestion = Counter()
    details_log = []

    for call_idx, result in enumerate(results):
        if not result["ok"]:
            continue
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
            for text in texts:
                field_results = classify_field(tokens_in_input, text)
                for r in field_results:
                    counts[r["classification"]] += 1
                details_log.append(
                    {
                        "call": call_idx + 1,
                        "form_field_id": field_id,
                        "suggested_text": text,
                        "results": field_results,
                    }
                )
    return counts, no_suggestion, details_log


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

    counts, no_suggestion, details_log = tally(results)
    total = sum(counts.values())
    if total == 0:
        print("\n분류할 토큰이 없습니다(제안이 모두 비었거나 전부 실패).")
        return
    print(f"\n토큰 분류 (분류 대상 {total}개):")
    for key in CLASSIFICATIONS:
        n = counts.get(key, 0)
        print(f"  {key}: {n}개 ({n / total * 100:.1f}%)")
    if no_suggestion:
        print(f"\n제안 없음(칸별 건수, 위 비율에서 제외): {dict(no_suggestion)}")

    print("\n세부 기록:")
    for entry in details_log:
        print(f"  [호출 {entry['call']}] 칸 {entry['form_field_id']}:")
        for r in entry["results"]:
            extra = f" -> {r['변형']}" if "변형" in r else ""
            print(f"    {r['token']}: {r['classification']}{extra}")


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


def _compare_token_rule_with_review():
    """이 스크립트가 privacy.TOKENS로 다시 만든 TOKEN_RE와 app.review.TOKEN_RE가
    같은 샘플 문자열에서 같은 결과(findall)를 내는지 대조한다. --fake에서만 부른다.

    app.review를 직접 import하면 fastapi·authlib(app.auth)·sqlite3(app.db)까지 따라온다.
    이 import만으로는(실제로 호출하지 않는 한) DB 파일을 만들거나 환경 변수를 요구하지
    않는 것을 확인했지만(2026-12-02), 평소 실행에서 그 의존성을 요구하지 않으려고
    재구성한 규칙을 계속 쓰고, 이 비교로 둘이 어긋나지 않는지만 매번 확인한다.
    """
    print("토큰 규칙 일치 확인 (app.review.TOKEN_RE 대조):")
    try:
        from app.review import TOKEN_RE as review_token_re
    except Exception as exc:
        print(
            f"  app.review import 실패({type(exc).__name__}: {exc})"
            " — 재구성한 규칙(TOKEN_RE)을 그대로 쓴다."
        )
        return
    mismatches = [
        (text, TOKEN_RE.findall(text), review_token_re.findall(text))
        for text in SAMPLE_TOKEN_STRINGS
        if TOKEN_RE.findall(text) != review_token_re.findall(text)
    ]
    if mismatches:
        print(f"  불일치 {len(mismatches)}건(재구성한 규칙을 그대로 쓴다):")
        for text, ours, theirs in mismatches:
            print(f"    {text!r}: 우리 쪽={ours}, app.review={theirs}")
    else:
        print(f"  일치함 (샘플 {len(SAMPLE_TOKEN_STRINGS)}개 모두 같은 결과)")
    print()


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
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    if args.fake:
        _compare_token_rule_with_review()
        _install_fake_gemini()
        runs = len(_FAKE_SEQUENCE)
        if args.runs != DEFAULT_RUNS:
            print("--fake 모드는 --runs를 무시하고 가짜 응답 개수(5회)만큼 돌립니다.")
        print(f"[가짜 응답 모드] 실제 Gemini 호출 없음. 분류 로직 검증 {runs}회 예정\n")
        results = run_calls(runs, 0, 0, 0)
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
    report(results)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
