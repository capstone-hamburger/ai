"""2시간 구간 파라미터 갱신에 쓰는 공통 함수: 구간 입력 읽기, 이전 파라미터, 적용 중인 사건 충격.

구간 입력(백엔드가 구간 시작 직전에 만들어 주는 값)은 data/examples/의 예시 파일과 같은 형식이다.
- segment: 날짜와 구간 시작 시각
- stocks: 종목별 현재가와 직전 구간 시세 요약
- prev_params: 지금 적용 중인 bot_parameters (없으면 페르소나 기본값으로 시작)
"""
import datetime as dt

from build_daily import shocks_at
from common import DATA, DAY_MIN, bots, find_segment, load_json, parse_start, tmin


def load_segment(path, market):
    data = load_json(path)
    date = dt.date.fromisoformat(data["segment"]["date"])
    start, end = find_segment(market, data["segment"]["start"])
    return data, date, start, end


def valid_range(date, start, end):
    """bot_parameters.valid_from / valid_to 값."""
    return f"{date.isoformat()}T{start}:00", f"{date.isoformat()}T{end}:00"


def load_schedule(date, path=None):
    return load_json(path or DATA / f"schedule_{date.year}.json")


def segment_shocks(schedule, market, date, start):
    """구간 시작 시각에 적용 중인 충격 {(페르소나, 종목): %}."""
    t0 = tmin(parse_start(f"{date.isoformat()} {start}"))
    return shocks_at(schedule, market, market["personas"], t0)


def published_events(schedule, market, date, start):
    """구간 시작 전에 이미 공개된 사건 중 오늘 나왔거나 충격이 아직 남은 것. 앞으로 일어날 사건은 넣지 않는다."""
    t0 = tmin(parse_start(f"{date.isoformat()} {start}"))
    out = []
    for e in schedule:
        when = parse_start(e["start"])
        s = tmin(when)
        if s >= t0:
            continue
        end = s + max(p["delay_min"] + e["duration_days"] * DAY_MIN * p.get("duration_factor", 1.0)
                      for p in market["personas"].values())
        if when.date() == date or end > t0:
            out.append(e)
    return out


def default_params(market, stock, price):
    """이전 파라미터가 없을 때 쓰는 페르소나 기본값 (midPrice는 현재가)."""
    rows = {}
    for name, persona, _ in bots(market):
        d = market["personas"][persona]["default_params"]
        rows[(name, stock)] = {"midPrice": price,
                               "priceStep": max(1, round(price * d["step_pct"] / 100)),
                               "ratePerMinute": d["rate_per_minute"]}
    return rows


def current_params(data, market):
    """지금 적용 중인 파라미터 {(봇 이름, 종목): {midPrice, priceStep, ratePerMinute}}. midPrice는 충격을 뺀 저장값."""
    params = {}
    for s in data["stocks"]:
        params.update(default_params(market, s["name"], s["current_price"]))
    for row in data.get("prev_params", []):
        key = (row["bot_name"], row.get("stock", data["stocks"][0]["name"]))
        if key in params:
            params[key] = {"midPrice": row["mid_price"], "priceStep": row["price_step"],
                           "ratePerMinute": row["rate_per_minute"]}
    return params


def effective_mid(stored_mid, shock_pct):
    """봇이 실제로 쓰는 midPrice = 저장값 × (1 + 충격/100)."""
    return round(stored_mid * (1 + shock_pct / 100))
