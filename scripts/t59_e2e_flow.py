"""t59: F-06 서술형 답변 검토(review:start~되돌리기) e2e 흐름 점검 스크립트.

stepping-stone-main(읽기 전용) 서버 코드를 그대로 불러와 로그인된 TestClient로 실제 API를
순서대로 호출한다. 실제로 호출하는 것: 로그인(가짜 Google 콜백), 업로드, EasyOCR 인식·마스킹,
가상 작성 화면 API. 고정 응답으로 바꾸는 것: app.llm._call_gemini(L1·L3)만. 실제 Gemini는
부르지 않는다.

실행 (STEPPING_STONE_BACKEND으로 stepping-stone-main/backend 경로를 바꿀 수 있다.
기본값은 ~/Desktop/stepping-stone-main/backend. scripts/l3_token_check.py와 같은 방식):
    ~/Desktop/stepping-stone/backend/.venv/bin/python3 scripts/t59_e2e_flow.py

    # 경로가 다르면
    STEPPING_STONE_BACKEND=/다른/경로/stepping-stone-main/backend \
    ~/Desktop/stepping-stone/backend/.venv/bin/python3 scripts/t59_e2e_flow.py

실패가 하나라도 있으면 종료 코드 1을 돌려준다(pytest처럼 CI·재실행 판단에 쓸 수 있게).

docs/domain/review-e2e-check.md 3절에 같은 명령이 있다.
"""

import io
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path


def _resolve_backend_dir():
    """stepping-stone-main/backend 경로. STEPPING_STONE_BACKEND 환경 변수로 바꿀 수 있고,
    없으면 기본값(~/Desktop/stepping-stone-main/backend)을 쓴다. stepping-stone 쪽 파일은
    하나도 고치지 않는다 — 여기서는 sys.path에 넣어 읽기만 한다 (scripts/l3_token_check.py와 같은 방식)."""
    backend = os.environ.get("STEPPING_STONE_BACKEND", "~/Desktop/stepping-stone-main/backend")
    backend_path = Path(backend).expanduser().resolve()
    if not (backend_path / "app" / "llm.py").is_file():
        print(
            f"{backend_path} 안에 app/llm.py가 없습니다. STEPPING_STONE_BACKEND 환경 변수로 "
            "stepping-stone-main/backend 경로를 넣어 주세요 "
            "(예: STEPPING_STONE_BACKEND=~/Desktop/stepping-stone-main/backend).",
            file=sys.stderr,
        )
        raise SystemExit(1)
    return backend_path


BACKEND_DIR = _resolve_backend_dir()
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TMP_DIR = Path(tempfile.mkdtemp(prefix="t59-e2e-"))
os.environ.setdefault("SESSION_SECRET_KEY", "t59-e2e-session-secret")
os.environ["DATABASE_PATH"] = str(TMP_DIR / "t59-e2e.db")
os.environ["UPLOAD_DIR"] = str(TMP_DIR / "uploads")
os.environ["GOOGLE_CLIENT_ID"] = "t59-e2e-fake-client-id"
os.environ["GOOGLE_CLIENT_SECRET"] = "t59-e2e-fake-client-secret"
os.environ["GOOGLE_REDIRECT_URI"] = "http://localhost:5173/api/auth/google/callback"
# L1·L3 실패 모드 재현(③)에서만 쓴다. 값은 가짜이고, 실제 Gemini는 부르지 않는다 (urlopen을 모킹한다)
os.environ["GEMINI_API_KEY"] = "t59-e2e-fake-key-not-real"
os.environ["GEMINI_MODEL"] = "t59-e2e-fake-model-not-real"

from fastapi.testclient import TestClient  # noqa: E402

from app import auth, db, llm  # noqa: E402
from app.main import app  # noqa: E402

RESULTS = []  # (번호, 단계 이름, 통과 여부(bool|None), 비고)


def record(number, label, method, path, resp, expect_status, expect_note, expect_code=None, note="", check=None):
    """한 단계 출력. status_code == expect_status로 판정한다.

    expect_code를 주면(오류 코드가 기대값인 단계) body.detail.code == expect_code까지 같이
    봐서, 상태 코드만 맞고 오류 코드가 다른 경우(예: 409는 맞는데 DRAFT_NOT_EDITABLE이 아니라
    다른 409 코드)를 FAIL로 잡는다.

    check를 주면(응답 본문의 목록 개수·대상까지 봐야 하는 단계) 상태 코드가 맞을 때 check(body)를
    불러 (통과 여부, 이유)를 받는다. 상태 코드만 맞고 목록이 비었거나 대상이 틀린 경우를 FAIL로 잡는다.
    """
    try:
        body = resp.json()
    except ValueError:
        body = resp.text
    passed = resp.status_code == expect_status
    actual_code = None
    if passed and expect_code is not None:
        actual_code = body.get("detail", {}).get("code") if isinstance(body, dict) else None
        passed = actual_code == expect_code
    check_line = None
    if passed and check is not None:
        passed, reason = check(body)
        check_line = f"  내용 확인: {'PASS' if passed else 'FAIL'} — {reason}"
    mark = "PASS" if passed else "FAIL"
    print(f"\n[{number}] {label}")
    print(f"  요청: {method} {path}")
    print(f"  상태 코드: {resp.status_code} (기대: {expect_status})")
    if expect_code is not None:
        print(f"  오류 코드: {actual_code} (기대: {expect_code})")
    print(f"  응답 핵심 필드: {json.dumps(body, ensure_ascii=False)[:500]}")
    print(f"  기대값: {expect_note}")
    if check_line:
        print(check_line)
    print(f"  판정: {mark}" + (f" — {note}" if note else ""))
    RESULTS.append((number, label, passed, note))
    return passed


def suggestions_check(answers):
    """review:request 응답의 suggestions를 먼저 확인하는 check 함수를 만든다(#165 리뷰).

    기대 대상 = 보낸 답변 중 비어 있지 않은 서술형 칸의 form_field_id 집합(빈 선택 칸은 서버가
    L3에 보내지 않는다). 고정 L3 응답은 칸마다 제안 하나를 만들므로 개수도 그 집합 크기와 같아야 한다.
    빈 배열이거나 개수·대상이 틀리면 FAIL."""
    expected = {a["form_field_id"] for a in answers if a["masked_text"].strip()}

    def check(body):
        suggestions = body.get("suggestions") if isinstance(body, dict) else None
        if not isinstance(suggestions, list) or not suggestions:
            return False, f"suggestions가 비었음 (기대 칸 {sorted(expected)})"
        got = [s.get("form_field_id") for s in suggestions]
        if len(got) != len(expected):
            return False, f"제안 {len(got)}개, 기대 {len(expected)}개 (기대 칸 {sorted(expected)}, 받은 칸 {got})"
        if set(got) != expected:
            return False, f"대상 칸이 다름 (기대 {sorted(expected)}, 받은 {got})"
        return True, f"제안 {len(got)}개, 대상 칸 {sorted(expected)} 모두 있음"

    return check


def list_count_check(key, expected_count):
    """응답의 목록(body[key]) 개수가 기대값과 같은지 보는 check 함수. 빈 목록이면 FAIL."""

    def check(body):
        items = body.get(key) if isinstance(body, dict) else None
        if not isinstance(items, list) or not items:
            return False, f"{key}가 비었음 (기대 {expected_count}개)"
        if len(items) != expected_count:
            return False, f"{key} {len(items)}개, 기대 {expected_count}개"
        return True, f"{key} {len(items)}개"

    return check


def draft_state(client, draft_id):
    """GET /api/drafts로 작성 건의 현재 status·step을 서버에서 직접 받아온다(응답에 안 들어있을 때용)."""
    rows = client.get("/api/drafts").json()["drafts"]
    for row in rows:
        if row["id"] == draft_id:
            return row
    return None


# ── 샘플 문서: 가짜 개인정보가 담긴 "자녀돌봄 휴직 신청서" 1쪽 PDF ──────────────


def make_sample_pdf():
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = "korea-s"
    page.insert_font(fontname=font, fontbuffer=pymupdf.Font(font).buffer)
    lines = [
        (50, 80, "자녀돌봄 휴직 신청서", 16),
        (50, 130, "성명 홍길동", 12),
        (50, 160, "생년월일 1990-01-01", 12),
        (50, 190, "연락처 010-1234-5678", 12),
        (50, 220, "이메일 hong@example.com", 12),
        (50, 250, "주소 서울특별시 강남구 테헤란로 123", 12),
        (50, 300, "개인정보 수집 이용 동의 동의합니다 동의하지 않습니다", 12),
        (50, 340, "휴직 사유", 12),
        (50, 400, "하고 싶은 말 (선택)", 12),
        (50, 460, "신청인 성명 홍길동 (인)", 12),
    ]
    for x, y, text, size in lines:
        page.insert_text((x, y), text, fontsize=size, fontname=font)
    path = TMP_DIR / "sample_form.pdf"
    doc.save(path)
    return path.read_bytes()


# ── L1 고정 응답: 샘플 문서 항목에 맞춘 입력 항목 목록 ──────────────────────

L1_FIELDS = [
    {
        "label": "성명",
        "format_code": "name",
        "required": True,
        "prior_info_key": "name",
        "description": "신청인의 이름을 적습니다.",
        "guide_text": None,
        "options": None,
        "bbox": {"page": 1, "x": 0.08, "y": 0.14, "w": 0.12, "h": 0.02},
    },
    {
        "label": "생년월일",
        "format_code": "date",
        "required": True,
        "prior_info_key": "birth_date",
        "description": "신청인의 생년월일을 적습니다.",
        "guide_text": None,
        "options": None,
        "bbox": {"page": 1, "x": 0.08, "y": 0.18, "w": 0.30, "h": 0.02},
    },
    {
        "label": "연락처",
        "format_code": "phone",
        "required": True,
        "prior_info_key": "phone",
        "description": "연락 가능한 전화번호를 적습니다.",
        "guide_text": None,
        "options": None,
        "bbox": {"page": 1, "x": 0.08, "y": 0.21, "w": 0.34, "h": 0.02},
    },
    {
        "label": "이메일",
        "format_code": "email",
        "required": True,
        "prior_info_key": None,
        "description": "연락 가능한 이메일 주소를 적습니다.",
        "guide_text": None,
        "options": None,
        "bbox": {"page": 1, "x": 0.08, "y": 0.24, "w": 0.41, "h": 0.02},
    },
    {
        "label": "주소",
        "format_code": "address",
        "required": True,
        "prior_info_key": "address",
        "description": "현재 거주지 주소를 적습니다.",
        "guide_text": None,
        "options": None,
        "bbox": {"page": 1, "x": 0.08, "y": 0.28, "w": 0.42, "h": 0.02},
    },
    {
        "label": "개인정보 수집 이용 동의",
        "format_code": "choice",
        "required": True,
        "prior_info_key": None,
        "description": "개인정보 수집·이용에 동의하는지 고릅니다.",
        "guide_text": None,
        "options": ["동의합니다", "동의하지 않습니다"],
        "bbox": {"page": 1, "x": 0.08, "y": 0.34, "w": 0.59, "h": 0.02},
    },
    {
        "label": "휴직 사유",
        "format_code": "long_text",
        "required": True,
        "prior_info_key": None,
        "description": "직장 생활과 돌봄을 병행하기 어려운 사정을 적습니다.",
        "guide_text": "휴직이 필요한 이유를 적어 주세요.",
        "options": None,
        "bbox": {"page": 1, "x": 0.08, "y": 0.39, "w": 0.10, "h": 0.02},
    },
    {
        "label": "하고 싶은 말",
        "format_code": "long_text",
        "required": False,
        "prior_info_key": None,
        "description": "그 밖에 자유롭게 적습니다.",
        "guide_text": None,
        "options": None,
        "bbox": {"page": 1, "x": 0.08, "y": 0.45, "w": 0.19, "h": 0.02},
    },
    {
        "label": "신청인 서명",
        "format_code": "signature",
        "required": True,
        "prior_info_key": None,
        "description": "이 칸은 사용자가 실제 서류에 직접 서명하거나 도장을 찍는 칸입니다.",
        "guide_text": None,
        "options": None,
        "bbox": {"page": 1, "x": 0.08, "y": 0.52, "w": 0.27, "h": 0.02},
    },
]

_BRACKET_RE = re.compile(r"\[[^\[\]]*\]")


def fake_call_gemini(prompt, schema=None):
    """L1·L3 고정 응답. L3는 프롬프트에 그대로 실린 답변 목록 JSON을 다시 읽어
    보낸 토큰을 그대로 지킨 제안을 만든다 (별도 상태 없이 프롬프트만으로 결정)."""
    if schema is llm.REVIEW_RESPONSE_SCHEMA:
        marker = "답변 목록:\n"
        answers = json.loads(prompt[prompt.index(marker) + len(marker):])
        suggestions = []
        for a in answers:
            tokens = _BRACKET_RE.findall(a["answer"])
            if tokens:
                suggestions.append(
                    {
                        "form_field_id": a["form_field_id"],
                        "kind": "맞춤법",
                        # 토큰을 그대로 지킨 제안: 가린 토큰은 한 글자도 바꾸지 않는다
                        "suggested_text": a["answer"],
                        "explanation": "Câu trả lời đã rõ ràng, giữ nguyên các mục đã che.",
                    }
                )
            else:
                suggestions.append(
                    {
                        "form_field_id": a["form_field_id"],
                        "kind": "보충",
                        "suggested_text": None,
                        "explanation": "Bạn có thể viết thêm một chút để rõ ý hơn.",
                    }
                )
        return json.dumps(suggestions, ensure_ascii=False)
    if schema is llm.EXPLAIN_SCHEMA:
        raise AssertionError("이 스크립트는 L2(explain_text)를 부르지 않는다")
    return json.dumps(L1_FIELDS, ensure_ascii=False)


REAL_CALL_GEMINI = llm._call_gemini


def call_with_urlopen_exception(exc_factory):
    """llm._call_gemini를 원래 구현으로 되돌리고, urllib.request.urlopen만 지정한 예외를
    던지게 바꾼 채로 블록을 실행한다. _call_gemini 안의 except 절이 실제로 LLMCallError로
    바꾸는지(원인 종류와 상관없이 502 LLM_CALL_FAILED 하나로 응답하는지) 확인하기 위함이다."""

    class _Ctx:
        def __enter__(self):
            llm._call_gemini = REAL_CALL_GEMINI
            self._orig_urlopen = urllib.request.urlopen
            urllib.request.urlopen = lambda *a, **k: (_ for _ in ()).throw(exc_factory())
            return self

        def __exit__(self, *exc):
            urllib.request.urlopen = self._orig_urlopen
            llm._call_gemini = fake_call_gemini
            return False

    return _Ctx()


def http_error(code, reason):
    return lambda: urllib.error.HTTPError("https://fake-gemini.invalid", code, reason, {}, io.BytesIO(b""))


def main():
    llm._call_gemini = fake_call_gemini
    pdf_bytes = make_sample_pdf()

    with TestClient(app) as client:
        userinfo = {"sub": db.SEED_GOOGLE_SUB, "email": db.SEED_EMAIL, "email_verified": True}

        async def fake_fetch(request, client_id, client_secret):
            return userinfo

        auth.fetch_google_userinfo = fake_fetch
        login_res = client.get(
            "/api/auth/google/callback",
            params={"code": "fake-code", "state": "fake-state"},
            follow_redirects=False,
        )
        print(f"로그인: {login_res.status_code} (기대 302) — 시드 사용자 {db.SEED_GOOGLE_SUB}, language={db.SEED_LANGUAGE}")
        assert login_res.status_code == 302

        # ── Draft A: 문서 지침 순서대로(업로드 ~ 되돌리기) ───────────────────
        print("\n" + "=" * 70)
        print("Draft A — 요청 순서대로 실행 (업로드 → … → 최종 확인 → 되돌리기)")
        print("=" * 70)

        res = client.post(
            "/api/drafts", files={"file": ("sample_form.pdf", pdf_bytes, "application/pdf")}
        )
        record(
            "A1", "업로드", "POST", "/api/drafts", res, 201,
            "status=수정, step=upload",
        )
        draft_a = res.json()["draft"]["id"]

        res = client.get(f"/api/drafts/{draft_a}/document/pages/1")
        record(
            "A2", "페이지 이미지", "GET", f"/api/drafts/{draft_a}/document/pages/1", res, 200,
            "PNG 이미지 1장 (step 상관없이 조회 가능)",
        )

        res = client.post(f"/api/drafts/{draft_a}/document:recognize")
        record(
            "A3", "문서 인식(OCR, 실제 EasyOCR)", "POST",
            f"/api/drafts/{draft_a}/document:recognize", res, 200,
            "status=수정, step=field_check (실제 EasyOCR 인식·마스킹, residual 없음)",
        )

        res = client.post(f"/api/drafts/{draft_a}/fields:infer")
        record(
            "A4", "L1 분석(fields:infer, L1 고정 응답)", "POST",
            f"/api/drafts/{draft_a}/fields:infer", res, 200,
            f"입력 항목 {len(L1_FIELDS)}개 저장, errors 없음",
            check=list_count_check("fields", len(L1_FIELDS)),
        )
        fields_a = res.json()["fields"]
        a_required = next(f for f in fields_a if f["label"] == "휴직 사유")["id"]
        a_optional = next(f for f in fields_a if f["label"] == "하고 싶은 말")["id"]

        res = client.post(f"/api/drafts/{draft_a}/fields:confirm")
        record(
            "A5", "입력 항목 확정(fields:confirm)", "POST",
            f"/api/drafts/{draft_a}/fields:confirm", res, 200,
            "fields_confirmed_at 채워짐, step=prior_info",
        )

        res = client.post(f"/api/drafts/{draft_a}/writing:start")
        record(
            "A6", "작성 시작(writing:start, 구조상 필요한 전이)", "POST",
            f"/api/drafts/{draft_a}/writing:start", res, 200,
            "step=writing (사용자 목록에 없지만 prior_info → writing 전이가 있어야 다음 단계로 간다)",
        )

        res = client.get(f"/api/drafts/{draft_a}/form")
        record(
            "A7", "답변 작성 준비(GET form, 가상 작성 화면 칸 정보)", "GET",
            f"/api/drafts/{draft_a}/form", res, 200,
            "칸 9개 (서버는 값을 받지 않는다, no-server-storage-user-input)",
            check=list_count_check("fields", len(L1_FIELDS)),
        )
        answers_a = [
            {
                "form_field_id": a_required,
                "masked_text": "저는 [이름1] 때문에 아이를 돌볼 시간이 필요해서 휴직을 신청합니다.",
                "tokens": ["[이름1]"],
            },
            {
                "form_field_id": a_optional,
                "masked_text": "이해해 주셔서 감사합니다.",
                "tokens": [],
            },
        ]
        print("  (서버 호출 없음 — 브라우저만 들고 있는 답변을 다음 단계에서 보낼 모양으로 준비)")
        print(f"  준비한 답변: {json.dumps(answers_a, ensure_ascii=False)}")

        res = client.post(f"/api/drafts/{draft_a}/review:request", json={"answers": answers_a})
        record(
            "A8", "review:start 없이 검토 요청 (startReview 버그 재현)", "POST",
            f"/api/drafts/{draft_a}/review:request", res, 409,
            "409 DRAFT_STEP_INVALID — 0절 분석대로, 화면이 review:start를 안 부르면 이 요청은 항상 막힌다",
            expect_code="DRAFT_STEP_INVALID",
        )

        res = client.post(f"/api/drafts/{draft_a}/review:start")
        record(
            "A9", "review:start", "POST", f"/api/drafts/{draft_a}/review:start", res, 200,
            "status=수정, step=review",
        )

        res = client.post(f"/api/drafts/{draft_a}/review:request", json={"answers": answers_a})
        a10_ok = record(
            "A10", "검토 요청(review:request, L3 고정 응답)", "POST",
            f"/api/drafts/{draft_a}/review:request", res, 200,
            "suggestions 2개(필수·선택 칸 하나씩), 토큰([이름1])이 그대로 보존됨",
            check=suggestions_check(answers_a),
        )
        # 토큰 보존은 A10의 제안 개수·대상이 맞고, 토큰을 넣은 칸의 고친 문장이 실제로 있을 때만 볼 수 있다.
        # 빈 배열이나 대상 칸이 없는 응답에서 all([])이 참이 되어 통과하던 문제를 막는다(#165 리뷰).
        token_targets = (
            [s for s in res.json().get("suggestions", []) if s["form_field_id"] == a_required and s["suggested_text"]]
            if a10_ok
            else []
        )
        kept_tokens = bool(token_targets) and all("[이름1]" in s["suggested_text"] for s in token_targets)
        reason = (
            "A10 제안 개수·대상 확인 실패로 토큰 보존을 볼 수 없음"
            if not a10_ok
            else ("토큰을 넣은 칸의 고친 문장이 없음" if not token_targets else f"대상 제안 {len(token_targets)}개")
        )
        print(f"  토큰 보존 확인: {'PASS' if kept_tokens else 'FAIL'} — {reason}")
        RESULTS.append(("A10-token", "A10 토큰 보존 확인", kept_tokens, ""))

        res = client.post(
            f"/api/drafts/{draft_a}:complete",
            json={
                "remaining_required": 0,
                "unacknowledged_mismatches": 0,
                "undecided_suggestions": 0,
                "undecided_privacy": 0,
            },
        )
        record(
            "A11", "최종 확인(:complete, 조건 4개 모두 0)", "POST",
            f"/api/drafts/{draft_a}:complete", res, 200,
            "status=성공",
        )

        res = client.post(f"/api/drafts/{draft_a}:revert", json={"to": "writing"})
        state_a = draft_state(client, draft_a)
        record(
            "A12", "되돌리기(:revert) — 최종 확인(성공) 직후 시도", "POST",
            f"/api/drafts/{draft_a}:revert", res, 409,
            "[점검표 8번 기존 기대값과 다름] :revert는 step='review' AND status='수정' 조건의 UPDATE 1개뿐이라,"
            " :complete가 status를 성공/반려로 바꾼 뒤에는 항상 409 REVERT_NOT_ALLOWED — 성공 뒤에는 되돌릴 수 없다"
            f" (현재 draft 상태: {state_a['status']}/{state_a['step']})",
            expect_code="REVERT_NOT_ALLOWED",
        )
        print(
            "  → Draft A는 되돌리기 전용 플로우를 더 보여줄 수 없으므로(상태가 '수정'이 아님),"
            " 정상적인 되돌리기(아직 '수정' 상태일 때)는 Draft B로 이어서 확인한다."
        )

        # ── Draft B: 되돌리기 → 되돌린 뒤 다시 검토 → 다시 최종 확인 (정상 순서) ──
        print("\n" + "=" * 70)
        print("Draft B — 되돌리기(review 단계, status=수정)부터 다시 최종 확인까지")
        print("=" * 70)

        res = client.post(
            "/api/drafts", files={"file": ("sample_form.pdf", pdf_bytes, "application/pdf")}
        )
        draft_b = res.json()["draft"]["id"]
        record("B1", "업로드", "POST", "/api/drafts", res, 201, "status=수정, step=upload")

        res = client.post(f"/api/drafts/{draft_b}/document:recognize")
        record(
            "B2", "문서 인식(OCR)", "POST", f"/api/drafts/{draft_b}/document:recognize",
            res, 200, "step=field_check",
        )

        res = client.post(f"/api/drafts/{draft_b}/fields:infer")
        record(
            "B3", "L1 분석", "POST", f"/api/drafts/{draft_b}/fields:infer", res, 200,
            f"입력 항목 {len(L1_FIELDS)}개",
            check=list_count_check("fields", len(L1_FIELDS)),
        )
        fields_b = res.json()["fields"]
        b_required = next(f for f in fields_b if f["label"] == "휴직 사유")["id"]
        b_optional = next(f for f in fields_b if f["label"] == "하고 싶은 말")["id"]

        res = client.post(f"/api/drafts/{draft_b}/fields:confirm")
        record("B4", "입력 항목 확정", "POST", f"/api/drafts/{draft_b}/fields:confirm", res, 200, "step=prior_info")

        res = client.post(f"/api/drafts/{draft_b}/writing:start")
        record("B5", "작성 시작(writing:start)", "POST", f"/api/drafts/{draft_b}/writing:start", res, 200, "step=writing")

        res = client.post(f"/api/drafts/{draft_b}/review:start")
        record("B6", "review:start", "POST", f"/api/drafts/{draft_b}/review:start", res, 200, "step=review")

        answers_b = [
            {
                "form_field_id": b_required,
                "masked_text": "[이름1]입니다. 부모님 간병 때문에 휴직이 필요합니다.",
                "tokens": ["[이름1]"],
            },
            {"form_field_id": b_optional, "masked_text": "", "tokens": []},
        ]
        res = client.post(f"/api/drafts/{draft_b}/review:request", json={"answers": answers_b})
        record(
            "B7", "검토 요청(첫 번째, 되돌리기 전)", "POST",
            f"/api/drafts/{draft_b}/review:request", res, 200,
            "suggestions 1개(필수 칸만), review_count=1 (선택 칸은 빈 답변이라 L3에 보내지 않음)",
            check=suggestions_check(answers_b),
        )

        res = client.post(f"/api/drafts/{draft_b}:revert", json={"to": "writing"})
        state_b = draft_state(client, draft_b)
        record(
            "B8", "되돌리기(:revert, status=수정일 때)", "POST", f"/api/drafts/{draft_b}:revert", res, 200,
            "step=writing으로 돌아감" + f" (실제: {state_b['status']}/{state_b['step']})",
        )

        res = client.post(f"/api/drafts/{draft_b}/review:start")
        record(
            "B9", "되돌린 뒤 다시 review:start", "POST", f"/api/drafts/{draft_b}/review:start", res, 200,
            "fields_confirmed_at이 남아 있어 다시 200, step=review, reviewed_at 다시 비워짐",
        )

        res = client.post(f"/api/drafts/{draft_b}/review:request", json={"answers": answers_b})
        record(
            "B10", "되돌린 뒤 다시 검토 요청", "POST", f"/api/drafts/{draft_b}/review:request", res, 200,
            "200, suggestions 1개(필수 칸만), review_count가 되돌리기 전 값(1)에서 이어서 2가 됨(서버가 초기화하지 않음)",
            check=suggestions_check(answers_b),
        )
        row_b = draft_state(client, draft_b)
        print(f"  review_count 확인(서버 미제공 필드라 DB 직접 확인 필요 — next_action/step만 조회): {row_b}")

        res = client.post(
            f"/api/drafts/{draft_b}:complete",
            json={
                "remaining_required": 0,
                "unacknowledged_mismatches": 0,
                "undecided_suggestions": 0,
                "undecided_privacy": 0,
            },
        )
        record(
            "B11", "다시 최종 확인(:complete)", "POST", f"/api/drafts/{draft_b}:complete", res, 200,
            "status=성공",
        )

        # ── Draft C: L1(fields:infer) 실패 모드 — timeout / 429 / 503 ──────
        print("\n" + "=" * 70)
        print("Draft C — L1(fields:infer) 실패 모드: _call_gemini 안 urlopen이 예외를 던지게 함")
        print("=" * 70)

        res = client.post(
            "/api/drafts", files={"file": ("sample_form.pdf", pdf_bytes, "application/pdf")}
        )
        draft_c = res.json()["draft"]["id"]
        client.post(f"/api/drafts/{draft_c}/document:recognize")
        print(f"  (Draft C={draft_c} 업로드·인식 완료, step=field_check)")

        with call_with_urlopen_exception(lambda: TimeoutError("t59 e2e: fake timeout")):
            res = client.post(f"/api/drafts/{draft_c}/fields:infer")
        record(
            "C-timeout", "L1 타임아웃 재현", "POST", f"/api/drafts/{draft_c}/fields:infer", res, 502,
            "502 LLM_CALL_FAILED (urlopen이 TimeoutError를 던지면 _call_gemini가 LLMCallError로 바꾼다)",
            expect_code="LLM_CALL_FAILED",
        )

        with call_with_urlopen_exception(http_error(429, "Too Many Requests")):
            res = client.post(f"/api/drafts/{draft_c}/fields:infer")
        record(
            "C-429", "L1 429(rate limit) 재현", "POST", f"/api/drafts/{draft_c}/fields:infer", res, 502,
            "502 LLM_CALL_FAILED (urllib.error.HTTPError(429)도 URLError라 같은 처리)",
            expect_code="LLM_CALL_FAILED",
        )

        with call_with_urlopen_exception(http_error(503, "Service Unavailable")):
            res = client.post(f"/api/drafts/{draft_c}/fields:infer")
        record(
            "C-503", "L1 503(서버 과부하) 재현", "POST", f"/api/drafts/{draft_c}/fields:infer", res, 502,
            "502 LLM_CALL_FAILED — timeout·429·503 모두 같은 코드 하나로만 응답, 화면에서 원인 구분 불가",
            expect_code="LLM_CALL_FAILED",
        )

        # ── Draft D: L3(review:request) 실패 모드 — timeout / 429 / 503 ────
        print("\n" + "=" * 70)
        print("Draft D — L3(review:request) 실패 모드: _call_gemini 안 urlopen이 예외를 던지게 함")
        print("=" * 70)

        res = client.post(
            "/api/drafts", files={"file": ("sample_form.pdf", pdf_bytes, "application/pdf")}
        )
        draft_d = res.json()["draft"]["id"]
        client.post(f"/api/drafts/{draft_d}/document:recognize")
        res = client.post(f"/api/drafts/{draft_d}/fields:infer")
        fields_d = res.json()["fields"]
        d_required = next(f for f in fields_d if f["label"] == "휴직 사유")["id"]
        d_optional = next(f for f in fields_d if f["label"] == "하고 싶은 말")["id"]
        client.post(f"/api/drafts/{draft_d}/fields:confirm")
        client.post(f"/api/drafts/{draft_d}/writing:start")
        client.post(f"/api/drafts/{draft_d}/review:start")
        # review:request는 서술형 칸 전부를 한 번씩(②) 요구한다 — 서술형 칸 2개 모두 보낸다
        answers_d = [
            {"form_field_id": d_required, "masked_text": "사유를 적었습니다.", "tokens": []},
            {"form_field_id": d_optional, "masked_text": "", "tokens": []},
        ]
        print(f"  (Draft D={draft_d} 준비 완료, step=review)")

        with call_with_urlopen_exception(lambda: TimeoutError("t59 e2e: fake timeout")):
            res = client.post(f"/api/drafts/{draft_d}/review:request", json={"answers": answers_d})
        record(
            "D-timeout", "L3 타임아웃 재현", "POST", f"/api/drafts/{draft_d}/review:request", res, 502,
            "502 LLM_CALL_FAILED, review_count 증가 안 함(호출부가 실패로 처리)",
            expect_code="LLM_CALL_FAILED",
        )

        with call_with_urlopen_exception(http_error(429, "Too Many Requests")):
            res = client.post(f"/api/drafts/{draft_d}/review:request", json={"answers": answers_d})
        record(
            "D-429", "L3 429 재현", "POST", f"/api/drafts/{draft_d}/review:request", res, 502,
            "502 LLM_CALL_FAILED",
            expect_code="LLM_CALL_FAILED",
        )

        with call_with_urlopen_exception(http_error(503, "Service Unavailable")):
            res = client.post(f"/api/drafts/{draft_d}/review:request", json={"answers": answers_d})
        record(
            "D-503", "L3 503 재현", "POST", f"/api/drafts/{draft_d}/review:request", res, 502,
            "502 LLM_CALL_FAILED — timeout·429·503 모두 같은 코드 하나, L1과 동일",
            expect_code="LLM_CALL_FAILED",
        )

    # ── 요약 ──────────────────────────────────────────────────────────
    print("\n" + "=" * 70)
    print("요약")
    print("=" * 70)
    for number, label, ok, note in RESULTS:
        mark = "PASS" if ok else "FAIL"
        print(f"  [{mark}] {number} {label}" + (f" — {note}" if note else ""))
    pass_count = sum(1 for _n, _l, ok, _note in RESULTS if ok)
    fail_count = len(RESULTS) - pass_count
    print(f"\n총 {len(RESULTS)}건 중 PASS {pass_count}건, FAIL {fail_count}건")
    print(f"\n임시 DB·업로드 폴더: {TMP_DIR} (스크립트 종료 뒤에도 남아 있음, 필요 없으면 지워도 됨)")
    return fail_count


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
