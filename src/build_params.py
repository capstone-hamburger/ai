"""LLM이 정한 구간 파라미터를 검증·보정해 백엔드 bot_parameters 행으로 만든다 (봇 로직 설계 8절).

검증과 보정
- 형식: JSON이 아니거나 params 목록이 없으면 전부 지금 값을 유지한다 (source = fallback)
- 봇 × 종목 조합이 빠졌거나 값이 숫자가 아니면 그 값만 지금 값을 유지한다
- midPrice: 지금 값의 ±mid_price_change_pct%, 현재가의 ±mid_price_range_pct% 순서로 자른다
- priceStep: 지금 값의 change_ratio배 범위, 1 이상·현재가의 price_step_max_pct% 이하로 자른다
- ratePerMinute: 지금 값의 change_ratio배 범위, rate_per_minute_max 이하로 자른다

사건 충격 보정
- LLM은 사건 충격이 포함된 midPrice를 보고 답한다. 봇은 저장값 × (1 + 충격/100)을 쓰므로
  저장값 = LLM 값 ÷ (1 + 구간 시작 시점 충격/100)으로 넣어 같은 사건이 두 번 반영되지 않게 한다.
  이후 충격이 줄어들면 봇의 midPrice도 그만큼 돌아온다.

사용: python src/build_params.py --input data/examples/segment_input_2027-01-21_1100.json --response LLM응답.json
     python src/build_params.py --input data/examples/segment_input_2027-01-21_1100.json --mock
       (--mock: LLM 없이 midPrice는 현재가, 나머지는 지금 값 그대로)
출력: out/params_<날짜>_<HHMM>.json
"""
import argparse
import json
import math
from pathlib import Path

from common import OUT, bots, load_market, save_json
from segment import (current_params, effective_mid, load_schedule, load_segment, segment_shocks,
                     valid_range)


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def number(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        return None
    return x


def parse_response(text):
    """LLM 응답 문자열 → {(봇, 종목): 항목}. 형식이 틀리면 None."""
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`").split("\n", 1)[-1]
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None, text
    rows = data.get("params") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return None, data
    return {(r.get("bot"), r.get("stock")): r for r in rows if isinstance(r, dict)}, data


def correct(entry, cur, price, rules, notes, tag):
    """한 봇 × 종목의 값을 규칙에 맞게 고친다. cur는 지금 값(midPrice는 충격 포함)."""
    lo_r, hi_r = rules["change_ratio"]
    c, r = rules["mid_price_change_pct"] / 100, rules["mid_price_range_pct"] / 100
    specs = [
        ("midPrice", lambda v: round(clamp(clamp(v, cur["midPrice"] * (1 - c), cur["midPrice"] * (1 + c)),
                                           price * (1 - r), price * (1 + r)))),
        ("priceStep", lambda v: round(clamp(clamp(v, cur["priceStep"] * lo_r, cur["priceStep"] * hi_r),
                                            1, max(1, price * rules["price_step_max_pct"] / 100)))),
        ("ratePerMinute", lambda v: round(clamp(clamp(v, cur["ratePerMinute"] * lo_r, cur["ratePerMinute"] * hi_r),
                                                0.01, rules["rate_per_minute_max"]), 2)),
    ]
    if not entry:
        notes.append(f"{tag}: 응답에 없음 → 지금 값 유지")
        return dict(cur)
    out = {}
    for key, fix in specs:
        v = number(entry.get(key))
        if v is None or (key != "midPrice" and v <= 0):
            out[key] = cur[key]
            notes.append(f"{tag} {key}: 값이 없거나 잘못됨 → 지금 값 {cur[key]} 유지")
            continue
        out[key] = fix(v)
        if out[key] != v:
            notes.append(f"{tag} {key}: {v} → {out[key]} (허용 범위로 보정)")
    return out


def build(data, date, start, end, market, schedule, response_text=None):
    rules = market["param_rules"]
    shocks = segment_shocks(schedule, market, date, start)
    params = current_params(data, market)
    valid_from, valid_to = valid_range(date, start, end)

    if response_text is None:
        source, raw = "mock", None
        entries = {(name, s["name"]): {"midPrice": s["current_price"]}
                   for s in data["stocks"] for name, _, _ in bots(market)}
    else:
        entries, raw = parse_response(response_text)
        source = "llm" if entries is not None else "fallback"

    rows, notes = [], []
    if source == "fallback":
        notes.append("응답 형식 오류 → 모든 봇이 지금 값을 유지")
    for s in data["stocks"]:
        price = s["current_price"]
        for name, persona, _ in bots(market):
            shock = shocks.get((persona, s["name"]), 0.0)
            stored = params[(name, s["name"])]
            cur = {**stored, "midPrice": effective_mid(stored["midPrice"], shock)}
            entry = (entries or {}).get((name, s["name"]))
            if source == "mock":
                entry = {**cur, **entry}
            new = correct(entry, cur, price, rules, notes, f"{name}/{s['name']}") if entries is not None else cur
            rows.append({"bot_name": name, "stock": s["name"],
                         "mid_price": round(new["midPrice"] / (1 + shock / 100)),
                         "price_step": new["priceStep"], "rate_per_minute": new["ratePerMinute"],
                         "valid_from": valid_from, "valid_to": valid_to})

    return {
        "segment": {"date": date.isoformat(), "start": start, "end": end},
        "source": source,
        "bot_parameters": rows,
        "record": {
            "shocks_at_start_pct": [{"persona": p, "stock": st, "pct": v}
                                    for (p, st), v in sorted(shocks.items()) if v],
            "corrections": notes,
            "llm_response": raw,
        },
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="구간 입력 JSON")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--response", help="LLM 응답 파일")
    g.add_argument("--mock", action="store_true", help="LLM 없이 단순 규칙으로 만들기")
    ap.add_argument("--schedule", help="기본값: data/schedule_<연도>.json")
    args = ap.parse_args()

    market = load_market()
    data, date, start, end = load_segment(args.input, market)
    text = None if args.mock else Path(args.response).read_text(encoding="utf-8")
    result = build(data, date, start, end, market, load_schedule(date, args.schedule), text)
    path = OUT / f"params_{date.isoformat()}_{start.replace(':', '')}.json"
    save_json(path, result)
    print(f"{path} 저장: {result['source']}, 봇 파라미터 {len(result['bot_parameters'])}행, "
          f"보정 {len(result['record']['corrections'])}건")


if __name__ == "__main__":
    main()
