"""2시간 구간이 시작되기 직전에 LLM에게 보낼 봇 파라미터 프롬프트를 만든다 (봇 로직 설계 8절).

입력: 구간 입력 JSON(백엔드가 주는 현재가·직전 구간 시세·현재 파라미터) + 사건 일정
출력: prompts/구간_봇파라미터_<날짜>_<HHMM>.txt

사용: python src/render_param_prompt.py --input data/examples/segment_input_2027-01-21_1100.json
"""
import argparse
import json

from common import PROMPTS, bots, load_market
from segment import (current_params, effective_mid, load_schedule, load_segment, published_events,
                     segment_shocks)


def fmt_pct(v):
    return f"{v:+.2f}%"


def render(data, date, start, end, market, schedule):
    rules = market["param_rules"]
    shocks = segment_shocks(schedule, market, date, start)
    params = current_params(data, market)
    lo_ratio, hi_ratio = rules["change_ratio"]

    persona_lines = [f"- {p}({c['label']}, {c['investor_type']} 성향): {c['traits']}"
                     for p, c in market["personas"].items()]

    stock_lines = []
    for s in data["stocks"]:
        sector = market["sectors"].get(s["sector"], s["sector"])
        pv = s.get("prev_segment", {})
        line = f"- {s['name']}({sector}): 현재가 {s['current_price']:,}원"
        if pv:
            line += (f" / 직전 구간 시가 {pv['open']:,} 고가 {pv['high']:,} 저가 {pv['low']:,} 종가 {pv['close']:,},"
                     f" 거래량 {pv['volume']:,}주, 변동성 {pv['volatility_pct']}%")
        stock_lines.append(line)

    event_lines = []
    for e in published_events(schedule, market, date, start):
        event_lines.append(f"- {e['start']} [{e['type']}] {e['news']['headline']}")
    if not event_lines:
        event_lines = ["- 없음"]

    shock_lines = []
    for (p, stock), v in sorted(shocks.items()):
        if v:
            shock_lines.append(f"- {p} / {stock}: midPrice {fmt_pct(v)}")
    if not shock_lines:
        shock_lines = ["- 없음"]

    param_lines = []
    example = []
    for s in data["stocks"]:
        for name, persona, _ in bots(market):
            cur = params[(name, s["name"])]
            mid = effective_mid(cur["midPrice"], shocks.get((persona, s["name"]), 0.0))
            param_lines.append(f"- {name} / {s['name']}: midPrice {mid:,}, priceStep {cur['priceStep']},"
                               f" ratePerMinute {cur['ratePerMinute']}")
            if not example:
                # 이유를 값보다 먼저 쓰게 한다. 값을 먼저 쓰면 이유를 나중에 끼워 맞춰 방향이 어긋났다.
                example.append({"bot": name, "stock": s["name"],
                                "reason": "지금 값에서 올릴지 내릴지와 그 이유 한 문장",
                                "midPrice": mid, "priceStep": cur["priceStep"],
                                "ratePerMinute": cur["ratePerMinute"]})

    n_rows = len(data["stocks"]) * len(bots(market))
    return f"""너는 가상 주식시장에서 거래하는 AI 투자자 봇들의 매매 파라미터를 정하는 설계자다.
가상 기업·가상 사건만 있는 시장이며, 실제 시세와는 관계가 없다.

[봇이 주문하는 방식]
- 페르소나마다 매수 봇(BUYER)과 매도 봇(SELLER)이 하나씩 있다. 봇 이름은 "페르소나_BUYER" 형식이다.
- 매수 확률(%) = 50 + (midPrice − 현재가) ÷ priceStep, 매도 확률(%) = 50 + (현재가 − midPrice) ÷ priceStep (0~100으로 제한)
- 즉 midPrice는 사고팔 확률이 반반이 되는 가격이고, priceStep은 가격이 얼마나 벗어나야 확률이 1%p 바뀌는지다.
- 매수 봇은 midPrice를 올리면 더 많이 사고, 내리면 덜 산다.
- 매도 봇은 반대다. midPrice를 내리면 더 많이 팔고, 올리면 덜 판다. 차익 실현이나 매도를 늘리려면 매도 봇의 midPrice를 내린다.
- 같은 페르소나에서 매수 봇의 midPrice가 매도 봇보다 높으면 가격을 올리는 힘이, 낮으면 내리는 힘이 생긴다.
- ratePerMinute는 봇이 1분에 주문을 시도하는 평균 횟수다. 클수록 거래가 활발하다.

[이번 구간]
{date.isoformat()} {start}~{end}

[페르소나]
{chr(10).join(persona_lines)}

[종목]
{chr(10).join(stock_lines)}

[이미 공개된 사건]
{chr(10).join(event_lines)}

[지금 적용 중인 사건 충격]
{chr(10).join(shock_lines)}

[지금 적용 중인 파라미터 (사건 충격 포함)]
{chr(10).join(param_lines)}

[규칙]
- 모든 봇 × 종목 조합 {n_rows}개를 빠짐없이 정한다
- 페르소나의 성향과 지금까지의 시세·사건에 맞게 정한다. 앞으로 일어날 사건은 알 수 없다
- midPrice: 현재가의 ±{rules['mid_price_range_pct']}% 안, 지금 값의 ±{rules['mid_price_change_pct']}% 안, 원 단위 정수
- priceStep: 1 이상, 현재가의 {rules['price_step_max_pct']}% 이하, 지금 값의 {lo_ratio}~{hi_ratio}배, 원 단위 정수
- ratePerMinute: 0보다 크고 {rules['rate_per_minute_max']} 이하, 지금 값의 {lo_ratio}~{hi_ratio}배
- reason을 먼저 쓴다. midPrice를 지금 값에서 올릴지, 내릴지, 유지할지와 그 이유를 한 문장으로 쓰고, 값은 그 방향대로 정한다

[출력 형식]
아래 형식의 JSON만 출력한다. 설명 문장이나 코드 블록 표시는 쓰지 않는다.
{json.dumps({"params": example}, ensure_ascii=False, indent=2)}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="구간 입력 JSON")
    ap.add_argument("--schedule", help="기본값: data/schedule_<연도>.json")
    args = ap.parse_args()
    market = load_market()
    data, date, start, end = load_segment(args.input, market)
    text = render(data, date, start, end, market, load_schedule(date, args.schedule))
    path = PROMPTS / f"구간_봇파라미터_{date.isoformat()}_{start.replace(':', '')}.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"{path} 저장")


if __name__ == "__main__":
    main()
