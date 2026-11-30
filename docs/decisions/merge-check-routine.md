# 병합 순서와 병합 직후 main 테스트 확인 절차

- 작성일: 2026-11-30
- 정한 사람: 석준영 (테크 리드, w9 t49)
- 대상 저장소: `stepping-stone` (서비스 코드). 문서 저장소(`AI-plan`)의 문서 PR에는 적용하지 않는다

## 왜 정했나

PR #38(반려 건 문서 다시 올리기 API)과 PR #49(`prior_info`·`field_answer` 제거)는 각자 브랜치에서는 테스트를 통과했지만, 2026-11-24 3분 간격으로 차례로 병합된 뒤 main에서 깨졌다. 각 PR은 병합 전 main이 아니라 자기가 갈라져 나온 시점의 main 기준으로만 확인됐기 때문이다.
지금 `stepping-stone`에는 CI(`.github/workflows/`)가 없어서, 병합 뒤 main이 깨져도 누군가 직접 돌려 보기 전까지 아무도 모른다.

## 규칙

### 1. 병합 순서는 테크 리드가 정한다

- 코드 PR(`backend/`, `frontend/`, 공유 파일)은 **한 번에 하나씩** 병합한다. 앞 PR의 병합 직후 확인(3절)이 끝나기 전에는 다음 PR을 병합하지 않는다
- 여러 PR이 동시에 준비되면 아래 순서로 병합한다
  1. 공유 파일 PR (`requirements.txt`, `package.json`·`package-lock.json`, `ruff.toml`, `vite.config.js`, `.env.example`, `.gitignore`)
  2. DB 스키마·서버 API를 바꾸는 PR
  3. 그 API를 쓰는 화면 PR
  4. 나머지 (주석·문구 정리 등)
- 순서가 애매하면 디스코드에서 석준영에게 묻는다

### 2. 병합 전: 최신 main을 받은 상태로 확인한다

- PR 작성자는 리뷰 승인 뒤 **최신 main을 자기 브랜치에 합친 다음**(`git merge origin/main` 또는 GitHub의 "Update branch") 3절의 명령을 다시 돌린다
- 앞 PR이 병합돼 main이 바뀌었으면, 이미 승인받은 PR도 다시 최신 main을 받고 돌린다. #38·#49 같은 사고는 이 단계에서 막는다
- 결과를 PR 댓글에 남긴다 (3절 형식)

### 3. 병합 직후: main에서 전체 확인을 돌린다

병합한 사람이 바로 main을 받아(`git pull`) 아래를 모두 돌린다.

| 영역 | 명령 | 실행 위치 | 통과 기준 |
| --- | --- | --- | --- |
| 서버 테스트 | `python -m pytest -q` | `backend/` (venv 켠 상태) | `failed` 0개 |
| 서버 린트 | `ruff check .` | `backend/` | `All checks passed!` |
| 서버 포맷 | `ruff format --check .` | `backend/` | 바꿀 파일 0개 |
| 화면 린트 | `npm run lint` | `frontend/` | 오류 없이 종료 |
| 화면 빌드 | `npm run build` | `frontend/` | `built` 로 끝남 (경고는 허용) |

- 화면만 바꾼 PR이어도 서버까지 **전부** 돌린다. 어느 쪽이 깨질지 PR만 보고 알 수 없기 때문이다
- 결과는 **병합된 PR에 댓글**로 남긴다

```
병합 직후 main 확인 (커밋 <main 커밋 7자리>, <이름> Mac)
- pytest: 424 passed, 1 xfailed
- ruff check: 통과 / ruff format: 통과
- npm run lint: 통과 / npm run build: 통과
```

- 실제로 돌리지 않은 칸은 `미실행`으로 쓴다. "AI가 통과라고 답함"은 확인이 아니다 (CLAUDE.md)

### 4. main이 깨졌을 때

1. 병합한 사람이 바로 디스코드에 알린다 (깨진 명령, 실패한 테스트 이름, main 커밋)
2. **고칠 때까지 다른 코드 PR은 병합하지 않는다**
3. 원인 PR 작성자가 `fix/<내용>-<GitHub아이디>` 브랜치로 고친다. 30분 안에 원인을 못 찾으면 원인 PR을 되돌리는 PR(`git revert`)을 먼저 올린다
4. 고친 PR이 병합되면 3절을 다시 돌린다

### 5. 공유 파일 변경 요청

- 공유 파일(1절 목록)은 석준영이 받아 공유 PR로 반영한다 (`docs/SETUP-PLAN.md` 2절)
- 요청 방법: 디스코드에 "무엇을, 왜, 어느 PR에 필요한지"를 적어 석준영에게 보낸다. 다른 PR에 공유 파일 변경을 섞지 않는다
- 공유 PR은 1절 순서상 먼저 병합하고, 병합 뒤 전원 `git pull`과 의존성 재설치(`pip install -r requirements.txt` 또는 `npm install`)를 한다

## 첫 확인 결과 (2026-11-30)

- 대상: `stepping-stone` main `c5f6372` (PR #83 병합 뒤 몇 시간 지나 확인. 그 사이 다른 병합은 없음. 이 절차를 정하기 전이라 병합 직후 확인은 하지 않았음)
- 실행: 석준영 Mac에서 Claude가 실행 (venv의 ruff 0.17.3은 `requirements.txt` 고정 버전과 같음)

| 명령 | 결과 |
| --- | --- |
| `python -m pytest -q` | 424 passed, 1 xfailed |
| `ruff check .` | 통과 |
| `ruff format --check .` | **실패**: `app/drafts.py` 1개 |
| `npm run lint` | 통과 |
| `npm run build` | 통과 (500kB 넘는 청크 경고) |

`ruff format` 실패 원인: `ruff.toml`의 `target-version = "py314"` 때문에 ruff가 `app/drafts.py`의 `except (PyPdfError, AttributeError, ...)` 괄호를 빼라고 한다(Python 3.14 문법). 그런데 이 괄호는 3773248 커밋("except 구문 문법 오류 수정")에서 일부러 넣은 것이다. 괄호를 빼면 3.14 아래 버전에서는 문법 오류가 난다 `[추정]`.
팀원 모두 3.14를 쓰는지 `확인 필요`. 공유 파일(`ruff.toml`) 문제라 석준영이 따로 정한다. 정하기 전까지 3절 포맷 칸은 이 파일 1개만 예외로 본다.

## 정하지 않은 것

- GitHub Actions로 3절을 자동으로 돌릴지: `미정`. 무료 범위인지 `확인 필요`
- GitHub 브랜치 보호에서 "병합 전 최신 main 필수"를 켤지: `미정`. 저장소 설정 권한 `확인 필요`
