"""L3(app/llm.review_answers) 호출에서 OpenAI가 개인정보 토큰을 지키는 비율을
`scripts/l3_token_check.py`와 같은 입력·같은 지표로 다시 잰다.

관련: `docs/decisions/llm-provider-and-open-items.md` 안건 1-g
("L3 토큰 보존 측정을 OpenAI로 다시 잴지, 언제" → "t75 실측"으로 결정).
같은 문서 1-b·1-c에서 결정한 값을 그대로 쓴다: 모델 `gpt-5.4-mini`,
환경변수 `OPENAI_API_KEY`·`OPENAI_MODEL`.

이 스크립트는 `scripts/l3_token_check.py`(이하 base)의 분류·집계·판정 로직
(classify_field·tally·judge·report 등)을 그대로 불러와 쓴다 — 같은 지표로 재야
Gemini 결과(`docs/privacy/l3-live-check-log.md`)와 비교할 수 있기 때문이다.
base가 이미 불러온 `app.llm.review_answers`(프롬프트 생성·응답 검증)도 그대로 쓰고,
`app.llm._call_gemini`(실제 HTTP 호출 부분)만 OpenAI를 부르는 함수로 바꿔치기한다
(base의 `_install_fake_gemini`와 같은 monkeypatch 방식). stepping-stone 쪽 파일은
하나도 고치지 않는다.

OpenAI는 Gemini의 `responseSchema`(대문자 type·`nullable`)를 그대로 받지 않으므로
(`llm-provider-and-open-items.md` 1-g "확인 필요" 항목), `app.llm.REVIEW_RESPONSE_SCHEMA`와
같은 내용(form_field_id·kind·suggested_text·explanation)을 OpenAI Structured Outputs
형식(소문자 type, strict 모드 — 모든 object에 additionalProperties:false, 모든 키를
required에 넣고 없을 수 있는 값은 type에 "null"을 더함)으로 이 파일 안에서 다시 쓴다
(`OPENAI_REVIEW_SCHEMA`). 다른 호출(L1·L2)은 다루지 않는다 — base와 같은 범위(L3만).

GEMINI_API_KEY는 전혀 쓰지 않는다. OPENAI_API_KEY·OPENAI_MODEL은 환경 변수로만 읽고
이 스크립트는 그 값을 출력·저장하지 않는다.

사용법 (AI-plan 루트에서, base와 같은 가상환경):
  가짜 응답으로 분류 로직만 검증(네트워크 호출 없음, OpenAI 쪽 변경 없이 base와 동일):
    STEPPING_STONE_BACKEND=~/Desktop/stepping-stone-main/backend \
    ~/Desktop/stepping-stone/backend/.venv/bin/python -m scripts.l3_token_check --fake

  실제 OpenAI 호출(기본 5회, 호출 사이 20초 대기):
    STEPPING_STONE_BACKEND=~/Desktop/stepping-stone-main/backend \
    OPENAI_API_KEY=... OPENAI_MODEL=gpt-5.4-mini \
    ~/Desktop/stepping-stone/backend/.venv/bin/python -m scripts.l3_token_check_openai --runs 5

  타임아웃을 늘려 응답 시간만 볼 때(`--timeout`, base와 같은 의미 — 이 스크립트 실행 중에만
  monkeypatch로 urlopen 타임아웃을 늘린다. app/llm.py는 고치지 않는다):
    STEPPING_STONE_BACKEND=~/Desktop/stepping-stone-main/backend \
    OPENAI_API_KEY=... OPENAI_MODEL=gpt-5.4-mini \
    ~/Desktop/stepping-stone/backend/.venv/bin/python -m scripts.l3_token_check_openai \
      --runs 1 --timeout 120 --max-retries 0

결과를 `docs/privacy/l3-live-check-log.md`에 Gemini 결과와 비교 가능한 같은 표 형식으로
이어서 기록한다(이 스크립트가 자동으로 쓰지 않는다 — base와 같은 방식으로 콘솔 출력을
손으로 옮겨 적는다).
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

from scripts import l3_token_check as base

EXPECTED_MODEL = "gpt-5.4-mini"  # llm-provider-and-open-items.md 1-b 결정
OPENAI_URL = "https://api.openai.com/v1/chat/completions"

# app.llm.REVIEW_RESPONSE_SCHEMA(Gemini 대문자 type·nullable 방식)와 같은 내용을
# OpenAI Structured Outputs(strict 모드) 형식으로 다시 쓴 것. 최상위는 object여야 해서
# {"suggestions":[...]} 로 감싼다 — openai_call_gemini가 받은 뒤 suggestions만 꺼내 돌려준다.
OPENAI_REVIEW_SCHEMA = {
    "name": "review_suggestions",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "suggestions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "form_field_id": {"type": "integer"},
                        "kind": {
                            "type": "string",
                            "enum": base.llm.REVIEW_KINDS,
                        },
                        "suggested_text": {"type": ["string", "null"]},
                        "explanation": {"type": "string"},
                    },
                    "required": [
                        "form_field_id",
                        "kind",
                        "suggested_text",
                        "explanation",
                    ],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["suggestions"],
        "additionalProperties": False,
    },
}


def openai_call_llm(prompt, schema=None):
    """`app.llm._call_gemini`와 같은 자리(prompt, schema)에 끼워 넣는 OpenAI 버전.

    schema 인자는 쓰지 않는다 — 이 스크립트는 base와 마찬가지로 L3(review_answers)만
    재므로 항상 OPENAI_REVIEW_SCHEMA로 고정한다(base의 _install_fake_gemini와 같은 전제).
    반환값은 Gemini 쪽 `_call_gemini`와 같게 "JSON 배열 문자열"이다 —
    review_answers가 그대로 `json.loads(response_text)`로 받기 때문이다.
    """
    api_key = os.environ.get("OPENAI_API_KEY")
    model = os.environ.get("OPENAI_MODEL")
    if not api_key or not model:
        raise base.llm.LLMCallError("OPENAI_API_KEY 또는 OPENAI_MODEL이 설정되지 않음")

    body = json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {
                "type": "json_schema",
                "json_schema": OPENAI_REVIEW_SCHEMA,
            },
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        OPENAI_URL,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = json.loads(response.read())
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        raise base.llm.LLMCallError(f"OpenAI 호출 실패: {exc}") from exc

    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise base.llm.LLMCallError(f"OpenAI 응답 형식이 다름: {exc}") from exc

    try:
        obj = json.loads(content)
        suggestions = obj["suggestions"]
    except (ValueError, KeyError, TypeError) as exc:
        raise base.llm.LLMCallError(
            f"OpenAI 응답이 기대한 모양({{'suggestions': [...]}})이 아님: {exc}"
        ) from exc
    if not isinstance(suggestions, list):
        raise base.llm.LLMCallError("OpenAI 응답의 suggestions가 배열이 아님")
    return json.dumps(suggestions)


def _install_openai():
    base.llm._call_gemini = openai_call_llm


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=base.DEFAULT_RUNS)
    parser.add_argument("--sleep", type=float, default=base.DEFAULT_SLEEP)
    parser.add_argument("--max-retries", type=int, default=base.DEFAULT_MAX_RETRIES)
    parser.add_argument("--retry-delay", type=float, default=base.DEFAULT_RETRY_DELAY)
    parser.add_argument(
        "--timeout",
        type=float,
        default=base.DEFAULT_TIMEOUT,
        help=(
            f"urlopen 타임아웃 초(기본 {base.DEFAULT_TIMEOUT:g} — 앱과 같은 값). "
            "이 스크립트 실행 중에만 monkeypatch로 바꾼다"
        ),
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    print(f"타임아웃: {args.timeout:g}초(앱 기본 {base.DEFAULT_TIMEOUT:g}초)")
    base._install_timeout_patch(args.timeout)

    if not os.environ.get("OPENAI_API_KEY") or not os.environ.get("OPENAI_MODEL"):
        print(
            "OPENAI_API_KEY 또는 OPENAI_MODEL 환경 변수가 없습니다. "
            "이 스크립트는 그 값을 출력·저장하지 않으니 호출 전에 셸에서 설정하세요 "
            f"(결정된 모델: {EXPECTED_MODEL}, llm-provider-and-open-items.md 1-b).",
            file=sys.stderr,
        )
        return 1

    model = os.environ["OPENAI_MODEL"]
    if model != EXPECTED_MODEL:
        print(
            f"주의: OPENAI_MODEL이 결정된 값('{EXPECTED_MODEL}')과 다릅니다. "
            "비교가 어긋날 수 있습니다.",
            file=sys.stderr,
        )

    _install_openai()

    print(f"모델: {model}")
    print(
        f"총 {args.runs}회 OpenAI 호출 예정"
        f" (호출마다 서술형 칸 {len(base.SAMPLE_ANSWERS)}개를 한 번에 검토,"
        f" 호출 사이 {args.sleep}초 대기, 429/503은 최대 {args.max_retries}회 재시도)\n"
    )

    results = base.run_calls(args.runs, args.sleep, args.max_retries, args.retry_delay)
    passed, reasons = base.report(results)
    if not passed:
        print(f"\n판정 실패로 비정상 종료합니다 — {'; '.join(reasons)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
