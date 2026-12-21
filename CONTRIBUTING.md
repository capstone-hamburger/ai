# AI 파트 코드 컨벤션

ai 레포(Python)의 코드 작성 규칙. 팀 공통 규칙(커밋 형식, 커밋 금지 파일, AI 도구 표기 금지)은 Vstock 레포의 [README](https://github.com/capstone-hamburger/Vstock/blob/develop/README.md)와 [CONTRIBUTING](https://github.com/capstone-hamburger/Vstock/blob/develop/CONTRIBUTING.md)을 따르고, 이 문서는 Python 코드에만 해당하는 규칙을 정한다. 기본은 [PEP 8](https://peps.python.org/pep-0008/)이다.

---

## 1. 폴더 구조

| 폴더 | 내용 | 규칙 |
|-|-|-|
| `config/` | 섹터·종목·페르소나·사건 종류·보정 규칙 | 숫자와 이름은 여기에만 둔다. 코드에 직접 쓰지 않는다 |
| `data/` | 1년치 사건 일정, 입력 예시 (`data/examples/`) | 손으로 쓴 시험용 파일은 `_설명` 키로 표시한다 |
| `out/` | 백엔드가 읽는 결과 JSON | 스크립트가 만든 파일만 둔다 |
| `prompts/` | LLM에 보낼 프롬프트 | 스크립트가 만든 파일만 둔다 |
| `src/` | Python 코드 | 아래 규칙을 따른다 |

---

## 2. 파일과 모듈

- 파일 이름은 snake_case로, 하는 일을 동사로 시작한다: `build_daily.py`, `render_param_prompt.py`
- 여러 파일이 같이 쓰는 함수는 `common.py`(설정·시간·대상)와 `segment.py`(구간 파라미터)에 둔다.
- 실행 파일은 맨 위 docstring에 **무엇을 만드는지, 계산 방식, 사용법**을 적는다.

  ```python
  """장 시작 전에 오늘 하루치 이벤트 결과(JSON)를 만든다.

  사용: python src/build_daily.py --date 2027-07-23
  """
  ```

- 실행 파일은 `argparse`로 인자를 받고, `main()`과 `if __name__ == "__main__":`을 둔다.

---

## 3. 네이밍

| 대상 | 규칙 | 예시 |
|-|-|-|
| 함수·변수 | snake_case | `resolve_impacts`, `day_start` |
| 상수 | UPPER_SNAKE_CASE | `DAY_MIN`, `ALL` |
| 모듈 안에서만 쓰는 이름 | 앞에 밑줄 | `_BASE`, `_HOURS` |
| 설정 JSON 키 | snake_case 영어 | `market_hours`, `event_beta` |
| 결과 JSON 필드 | 백엔드 DB 열 이름과 같게 | `mid_price`, `price_step`, `rate_per_minute` |
| 백엔드와 공유하는 값 | 백엔드 enum·시드 데이터와 같게 | `AGGRESSIVE`, `AGGRESSIVE_BUYER`, `IT` |

---

## 4. 작성 규칙

- 들여쓰기는 공백 4칸, 한 줄은 120자 이내로 한다.
- import는 표준 라이브러리, 프로젝트 모듈 순서로 두고 각각 알파벳순으로 적는다.
- **표준 라이브러리만 쓴다.** 외부 패키지가 꼭 필요하면 `requirements.txt`를 만들고 README 실행 방법에 적는다.
- 주석과 docstring은 한국어로 쓴다. 코드만 봐도 알 수 있는 내용은 쓰지 않고, 왜 그렇게 하는지를 적는다.
- 오류는 `ValueError`(잘못된 값)나 `SystemExit`(실행 인자 오류)로 알리고, 메시지는 한국어로 쓴다.
- 외부 API 호출 실패는 `call_llm.LlmCallError`로 알린다. 다시 보내도 같은 오류(키·모델 이름 문제)는 `retryable=False`로 표시한다.
- JSON은 UTF-8, `ensure_ascii=False`, `indent=2`로 저장한다 (`common.save_json`).
- LLM 응답은 그대로 쓰지 않는다. 항상 형식 검사와 범위 보정을 거친다 (`build_params.py`).

---

## 5. 비밀값과 개인정보

- LLM API 키는 환경 변수로만 읽는다. 코드·설정 파일·커밋 메시지에 적지 않는다.
- `.env`는 `.gitignore`에 들어 있다. 예시가 필요하면 `.env.example`에 값 없이 키 이름만 둔다.
- 팀원의 학번·연락처·이메일은 레포에 올리지 않는다.

---

## 6. 저장소 규칙

- 혼자 쓰는 레포라 `main`에 바로 커밋한다. 백엔드 구조를 바꾸는 큰 변경은 `feat/<영문-설명>` 브랜치에서 작업한 뒤 합친다.
- 커밋 메시지는 `<타입>: <한국어 설명>` 형식이다. 영역이 하나뿐이라 범위는 생략한다. 타입은 Vstock과 같다 (`feat`, `fix`, `refactor`, `docs`, `test`, `chore`).

  ```
  feat: 구간별 봇 파라미터 검증·보정 추가
  docs: README 실행 방법 수정
  ```

- AI 도구를 기여자로 표기하지 않는다 (`Co-Authored-By` 금지). `.git/hooks/commit-msg`가 이런 줄을 지운다.
- 테스트를 추가할 때는 `tests/test_<모듈>.py`에 표준 `unittest`로 작성한다.
