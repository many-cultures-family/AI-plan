"""L3(app/llm.review_answers) 호출에서 Gemini가 개인정보 토큰을 지키는 비율을
실제 호출로 측정한다 (`docs/privacy/l3-masking.md` 9절 #5 "Gemini가 토큰을 지키는 비율 — 미확인").

stepping-stone-main/backend의 app 코드를 그대로 불러와 쓴다(프롬프트를 복사하지 않는다).
STEPPING_STONE_BACKEND 환경 변수로 그 backend 폴더 경로를 받아 sys.path에 넣는다.
stepping-stone 쪽 파일은 하나도 고치지 않는다 — 이 스크립트는 AI-plan 저장소 안에만 둔다.

불러오는 것은 app.llm(Gemini 호출)·app.privacy(TOKENS, 토큰 모양의 출처)뿐이다.
둘 다 표준 라이브러리만 쓰므로 fastapi·authlib·sqlite 등 서버 전체 의존성을 설치하지
않아도 돌아간다(app.review는 그 의존성들을 끌어오므로 일부러 불러오지 않는다. 토큰
정규식은 app.review.TOKEN_RE와 같은 재료(privacy.TOKENS)로 이 파일 안에서 다시 만든다).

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
    return token.strip("[]").rstrip("0123456789")


def classify_field(tokens_in_input, suggested_text):
    """한 칸의 토큰 목록(중복 포함, masked_text에 나온 순서)과 L3가 돌려준 suggested_text를 비교한다.

    분류:
    - 그대로_남음: 토큰 글자가 변형 하나 없이 그대로 있음
    - 사라짐: 토큰도, 그 토큰의 원래 값도, 비슷한 대괄호 글자도 안 남음
    - 변형됨: 같은 종류의 다른 대괄호 글자가 대신 나옴(새 번호를 만들거나 모양이 깨짐)
    - 원래_값으로_복원됨: 토큰 대신 그 토큰이 가리키던 원래 값(ORIGINAL_VALUES)이 그대로 나옴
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
