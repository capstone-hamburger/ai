# AI 파트 (프로토타입)

> 이 레포는 프롬프트와 검증 규칙을 시험한 프로토타입입니다.  
> 실제 서비스에서는 이 내용을 [Vstock](https://github.com/capstone-hamburger/Vstock) 백엔드(Java)로 옮겨 사용합니다.

백엔드(Vstock) 프로토타입 구조와 봇 로직 설계(2시간 구간, midPrice·priceStep·ratePerMinute)에 맞춘 AI 파트다. AI가 백엔드에 넘기는 것은 두 가지다.

| 넘기는 것 | 파일 | 언제 | 백엔드에서 |
|-|-|-|-|
| 구간별 봇 파라미터 | `out/params_YYYY-MM-DD_HHMM.json` | 구간 시작 직전 (09:00, 11:00, 13:00) | `bot_parameters`에 행 추가 |
| 하루치 사건 | `out/events_YYYY-MM-DD.json` | 장 시작 전 하루 한 번 | 뉴스 표시, 봇 midPrice에 사건 충격 곱하기 |

섹터·종목·페르소나·이벤트 종류와 수치는 모두 **임시**다. `config/` 파일만 고치면 바뀌고, 코드는 고칠 필요 없다.

코드 작성 규칙은 [CONTRIBUTING.md](CONTRIBUTING.md)에 있다.

---

## 0. 백엔드와 맞춘 이름

| AI 쪽 | 백엔드 | 값 |
|-|-|-|
| 페르소나 | `bots.persona` (Persona enum) | `AGGRESSIVE`, `CONSERVATIVE`, `MOMENTUM` |
| 봇 이름 | `bots.name` (LocalDataInitializer 시드) | `AGGRESSIVE_BUYER`, `AGGRESSIVE_SELLER`, … 6개 |
| 매수/매도 | `bots.side` | `BUYER`, `SELLER` |
| 섹터 | `stocks.sector` (Sector enum) | `FINANCE`(금융), `IT`, `MEDICAL`(의료) |
| 종목 | `stocks.name` | `브이스톡` (IT) |
| 파라미터 | `bot_parameters` 열 | `mid_price`, `price_step`, `rate_per_minute`, `valid_from`, `valid_to` |

---

## 1. 구간별 봇 파라미터: `out/params_YYYY-MM-DD_HHMM.json`

```
구간 시작 직전
  백엔드: 구간 입력 JSON (현재가, 직전 구간 시세, 지금 적용 중인 bot_parameters)
    → render_param_prompt.py: LLM 프롬프트
    → call_llm.py: Gemini API 호출 → LLM 응답 (JSON)
    → build_params.py: 검증·보정 → bot_parameters 행
  백엔드: 행 추가, 구간 시작 시각부터 적용
```

세 단계는 `update_params.py`가 한 번에 실행한다. LLM은 무료 Gemini API를 쓰고, 모델·재시도 횟수는 `config/llm.json`에서 바꾼다 (기본 `gemini-3.5-flash-lite`). 호출이 실패하거나 응답이 JSON이 아니면 1회 다시 보내고, 그래도 안 되면 모든 봇이 지금 값을 유지한다(`source: fallback`). API 키·모델 이름 오류는 다시 보내지 않는다. 결과의 `record.llm`에 모델, 시도 횟수, 오류, 사용 토큰이 남는다.

```json
{
  "segment": { "date": "2027-07-23", "start": "11:00", "end": "13:00" },
  "source": "llm",
  "bot_parameters": [
    { "bot_name": "AGGRESSIVE_BUYER", "stock": "브이스톡", "mid_price": 10511, "price_step": 10,
      "rate_per_minute": 5.0, "valid_from": "2027-07-23T11:00:00", "valid_to": "2027-07-23T13:00:00" }
  ],
  "record": { "shocks_at_start_pct": [ ... ], "corrections": [ ... ], "llm_response": { ... } }
}
```

* `source`: `llm`(응답 사용), `fallback`(응답 형식 오류라 전부 지금 값 유지), `mock`(LLM 없이 만든 시험용)
* `record`: AI 기록용. 구간 시작 시점의 사건 충격, 보정 내역, LLM 원본 응답
* 입력 형식은 `data/examples/segment_input_2027-07-23_1100.json`을 본다. `prev_params`가 없으면 페르소나 기본값(`default_params`)으로 시작한다.

### 검증과 보정 (`config/market.json`의 `param_rules`)

* 응답이 JSON이 아니면 모든 봇이 지금 값을 유지한다.
* 응답에 없는 봇, 숫자가 아닌 값은 그 값만 지금 값을 유지한다.
* midPrice: 지금 값의 ±5% → 현재가의 ±30% 순서로 자른다.
* priceStep: 지금 값의 0.5~2배, 1 이상, 현재가의 1% 이하로 자른다.
* ratePerMinute: 지금 값의 0.5~2배, 30 이하로 자른다.

### 사건 충격 보정

LLM은 사건 충격이 이미 들어간 midPrice를 보고 답한다. 봇은 `mid_price × (1 + 충격/100)`을 쓰므로, 그대로 저장하면 같은 사건이 두 번 반영된다. 그래서 **`mid_price` = LLM 값 ÷ (1 + 구간 시작 시점 충격/100)** 으로 저장한다. 구간 시작 순간에는 봇이 LLM 값 그대로를 쓰고, 이후 충격이 줄어들면 그만큼 돌아온다.

---

## 2. 하루치 사건: `out/events_YYYY-MM-DD.json`

```json
{
  "date": "2027-07-23",
  "unit": "%",
  "news": [
    {
      "event_id": "E-2027-021", "show_at": "09:40", "category": "종속", "type": "실적 발표",
      "targets": ["브이스톡"], "target_names": ["브이스톡"],
      "headline": "브이스톡, 2분기 영업이익 시장 기대 크게 웃돌아",
      "body": "브이스톡의 2분기 영업이익이 시장 예상치를 크게 웃돌았다. …"
    }
  ],
  "mid_price_change": {
    "AGGRESSIVE":   { "브이스톡": [["09:00", 0.0], ["09:40", 0.0], ["09:40", 6.96], ["15:30", 2.8]] },
    "CONSERVATIVE": { "브이스톡": [["09:00", -2.17], ["10:00", -2.1], ["10:00", 3.7], ["15:30", 2.98]] }
  }
}
```

### `news`: 화면에 띄울 뉴스

* `show_at` 시각이 되면 보여 준다.
* `targets`는 영향 대상(`ALL`, 섹터 코드, 종목 이름), `target_names`는 화면용 이름(`전체`, `금융` 등)이다.

### `mid_price_change`: 사건 충격으로 봇 midPrice를 몇 % 바꿀지

* 구조: `페르소나 → 종목 → [["시각", %], ...]`. 그 페르소나의 **매수 봇과 매도 봇 모두**에 같은 값을 적용한다.
* 점과 점 사이는 직선으로 이어서 읽는다. 같은 시각에 점이 두 개면 그 순간 값이 바뀐다.
* 목록에 없는 페르소나·종목은 0%다.

```
봇이 쓰는 midPrice = bot_parameters.mid_price × (1 + 지금 시각의 값 / 100)

지금 시각의 값:
  1. 지금 시각 바로 앞 점(t1, v1)과 바로 뒤 점(t2, v2)을 찾는다 (같은 시각에 점이 두 개면 뒤의 점)
  2. 값 = v1 + (v2 − v1) × (지금 − t1) / (t2 − t1)
```

봇이 주문할 때마다 이 값을 계산하므로, 사건 충격은 다음 구간을 기다리지 않고 바로 반영된다.

---

## 3. 사건 충격 계산 방식

```
충격 크기 = 이벤트 영향(%) × 페르소나 민감도(사건 구분별) × 종목 event_beta
반응 시작 = 이벤트 시각 + 페르소나 반응 지연
지속 시간 = 이벤트 duration_days × 페르소나 duration_factor
```

| 페르소나 | 성향 | 민감도 (비종속 / 종속) | 반응 지연 | 지속 |
|-|-|-|-|-|
| AGGRESSIVE (공격형) | 개인 | 1.5 / 1.2 | 즉시 | 짧게 (×0.5) |
| MOMENTUM (추세추종형) | 개인 | 1.2 / 1.0 | 5분 | ×0.8 |
| CONSERVATIVE (안정형) | 기관 | 0.8 / 1.0 | 20분 | 길게 (×1.5) |

* 반응을 시작한 순간 충격이 가장 크고, 지속 시간 동안 0까지 직선으로 줄어든다.
* 장 시간만 센다. 장 마감 다음은 다음 거래일 장 시작이다. 주말은 건너뛴다 (공휴일은 아직 반영 안 함).
* 같은 페르소나·종목에 사건이 여러 개 걸리면 더한다.
* 사건마다 LLM이 페르소나별 충격을 정하게 되면 `build_daily.py --reaction`으로 설정값을 덮어쓴다.

---

## 4. 이벤트 종류

|구분|유형|주 영향|
|-|-|-|
|비종속|자연재해|IT·의료 생산시설 지진, 또는 태풍으로 전체 −|
|비종속|감염병 확산|전체 −, 의료 +|
|비종속|지정학 위기|전체 −|
|비종속|산업 지원 정책|IT / 의료 / 금융 +|
|비종속|규제 정책|IT / 금융 / 의료 −|
|비종속|무역 분쟁|IT / 의료 −|
|비종속|기술 혁신|IT / 의료 +|
|종속|기준금리 (인상 / 동결 / 인하)|금융과 IT·의료가 반대로 움직임|
|종속|실적 발표 (서프라이즈 / 부합 / 쇼크)|해당 종목 ±|

영향 범위와 뉴스 문장 틀은 `config/event_types.json`에 있다. 1년치 일정은 규칙과 확률로 만든다 (`generate_schedule.py`). LLM으로 만드는 프롬프트도 준비해 두었다.

---

## 5. 폴더 구조

```
ai/
├── config/
│   ├── market.json          장 시간·구간, 섹터, 종목, 페르소나(성향·사건 반응·기본 파라미터), 파라미터 보정 규칙
│   ├── llm.json             LLM 설정 (Gemini 모델, 재시도, 시간 제한)
│   └── event_types.json     이벤트 종류, 영향 범위, 뉴스 문장 틀
├── data/
│   ├── schedule_2027.json   1년치 사건 일정 (36개: 비종속 24, 종속 12)
│   └── examples/            구간 입력 예시, LLM 응답 예시(시험용으로 손으로 씀)
├── out/
│   ├── events_YYYY-MM-DD.json       하루치 사건 (예시 4일치)
│   └── params_YYYY-MM-DD_HHMM.json  구간별 봇 파라미터 (예시)
├── prompts/
│   ├── 구간_봇파라미터_2027-07-23_1100.txt   구간 파라미터 프롬프트 예시
│   └── 연간_비종속_일정_2027.txt              1년치 사건 일정 프롬프트
├── src/
│   ├── common.py               설정·시간·대상 공통 함수
│   ├── generate_schedule.py    1년치 사건 일정 만들기 (규칙·확률)
│   ├── validate_schedule.py    일정 검증
│   ├── build_daily.py          하루치 사건 결과 만들기
│   ├── segment.py              구간 입력·이전 파라미터·적용 중인 충격
│   ├── render_param_prompt.py  구간 파라미터 LLM 프롬프트 만들기
│   ├── build_params.py         LLM 응답 검증·보정 → bot_parameters 행
│   ├── call_llm.py             Gemini API 호출
│   ├── update_params.py        구간 파라미터 갱신 한 번에 (프롬프트 → Gemini → 검증·보정)
│   └── render_prompt.py        1년치 사건 일정 LLM 프롬프트 만들기
└── tests/                    표준 unittest, 실제 API는 부르지 않음
    ├── test_call_llm.py        Gemini 응답에서 문장 꺼내기
    └── test_update_params.py   호출·재시도·fallback
```

---

## 6. 실행 방법

Python 3.10 이상, 추가 설치 없음. `ai/` 폴더에서 실행한다.

Gemini를 부르려면 [Google AI Studio](https://aistudio.google.com/apikey)에서 무료 API 키를 받아 환경 변수 `GEMINI_API_KEY`에 넣거나, `.env.example`을 `.env`로 복사해 키를 적는다. `.env`는 커밋하지 않는다. 무료 등급은 하루 요청 수가 정해져 있고(프로젝트마다 다름, AI Studio에서 확인), 보낸 내용이 Google 서비스 개선에 쓰일 수 있으므로 가상 시장 데이터만 보낸다.

```bash
# 1년치 사건 일정 → data/schedule_2027.json, 검증
python src/generate_schedule.py --year 2027 --seed 42
python src/validate_schedule.py data/schedule_2027.json --year 2027

# 하루치 사건 → out/events_2027-07-23.json
python src/build_daily.py --date 2027-07-23

# 구간 파라미터 프롬프트 → prompts/구간_봇파라미터_2027-07-23_1100.txt
python src/render_param_prompt.py --input data/examples/segment_input_2027-07-23_1100.json

# LLM 응답 검증·보정 → out/params_2027-07-23_1100.json
python src/build_params.py --input data/examples/segment_input_2027-07-23_1100.json --response data/examples/llm_response_2027-07-23_1100.json
python src/build_params.py --input data/examples/segment_input_2027-07-23_1100.json --mock   # LLM 없이

# 프롬프트 → Gemini → 검증·보정을 한 번에 (API 키 필요)
python src/update_params.py --input data/examples/segment_input_2027-07-23_1100.json

# 시험 (실제 API는 부르지 않음)
python -m unittest discover tests
```

LLM 응답 예시에는 일부러 범위를 넘는 값, 잘못된 값, 빠진 봇을 넣어 두었다. 결과의 `record.corrections`에서 보정 내역을 볼 수 있다.

---

## 7. 아직 정해지지 않은 것

* **LLM 호출 위치:** 무료 Gemini로 정했고 AI 쪽(`update_params.py`)에서 부를 수 있다. 백엔드 `infra/llm`이 이 파이썬 코드를 부를지(예: 작은 HTTP 서버), 자바로 직접 부를지는 백엔드와 정해야 한다.
* **전달 방식:** 지금은 파일로 만든다. DB에 직접 넣을지, API로 주고받을지 정해야 한다.
* **구간 입력:** 백엔드가 만들어 줄 현재가·직전 구간 시세의 형식을 맞춰야 한다 (`data/examples` 참고).
* **여러 종목:** `bot_parameters`에 종목 열이 없어서, 종목이 늘어나면 `stock_id`가 필요하다. AI 쪽 출력에는 이미 `stock`이 있다.
* **사건 충격을 LLM이 정하기:** 지금은 설정의 공식으로 계산하고, `--reaction`으로 덮어쓸 자리만 있다.
* **거시 환경(금리·환율) 과거 흐름 재현:** 아직 없다. 기준금리는 사건으로 대신한다.
* 공휴일 반영, 페르소나 성향·민감도·기본 파라미터 값 조정 (봇과 붙여 보면서)
