"""1년치 이벤트 일정을 규칙과 확률로 만든다 (LLM 없이 쓰는 프로토타입용).

비종속: 유형별 weight로 뽑아 1년 동안 고르게 배치
종속:   기준금리 회의 8회, 종목별 분기 실적 발표 4회 (결과는 확률로 뽑음)
영향 대상은 섹터 코드(FINANCE·IT·MEDICAL)와 종목 이름으로, 뉴스 문장은 한글 섹터 이름으로 쓴다.

사용: python src/generate_schedule.py --year 2027 --seed 42
"""
import argparse
import datetime as dt
import random

from common import CLOSE, DATA, OPEN, load_market, load_types, save_json, trading_days

RATE_MONTHS = [1, 2, 4, 5, 7, 8, 10, 11]                      # 기준금리 회의 달
EARNINGS = [((1, 20), (2, 10), "4분기"), ((4, 20), (5, 10), "1분기"),
            ((7, 20), (8, 10), "2분기"), ((10, 20), (11, 10), "3분기")]


def pick_time(rng, after_open=10, before_close=30, step=5):
    """장 시작 after_open분 뒤부터 장 마감 before_close분 전 사이의 시각."""
    m = rng.randrange(OPEN + after_open, CLOSE - before_close + 1, step)
    return f"{m // 60:02d}:{m % 60:02d}"


def build_event(rng, typ, tcfg, variant, date, time, keys, text):
    """keys: 영향 대상 자리표시자 값(섹터 코드 등), text: 뉴스 문장 자리표시자 값(한글 이름)."""
    impacts = {}
    for target, (lo, hi) in variant["impacts"].items():
        impacts[target.format(**keys)] = round(rng.uniform(lo, hi), 1)
    return {
        "category": tcfg["category"],
        "type": typ,
        "title": variant["title"].format(**text),
        "start": f"{date.isoformat()} {time}",
        "duration_days": rng.randint(*tcfg["duration_days"]),
        "impacts": impacts,
        "news": {"headline": variant["headline"].format(**text),
                 "body": variant["body"].format(**text)},
    }


def pick_outcome(rng, variants):
    r, acc = rng.random(), 0.0
    for v in variants:
        acc += v["prob"]
        if r < acc:
            return v
    return variants[-1]


def nth_weekday(year, month, weekday, n):
    d = dt.date(year, month, 1)
    d += dt.timedelta(days=(weekday - d.weekday()) % 7)
    return d + dt.timedelta(weeks=n - 1)


def generate(year, seed, count):
    rng = random.Random(seed)
    market, types = load_market(), load_types()
    days = trading_days(year)
    events = []

    # 비종속: 1년을 count개 구간으로 나눠 구간마다 하나씩 (고르게 퍼지도록)
    free = [(k, v) for k, v in types.items() if v["category"] == "비종속"]
    weights = [v["weight"] for _, v in free]
    for i in range(count):
        seg = days[len(days) * i // count: len(days) * (i + 1) // count]
        typ, tcfg = rng.choices(free, weights)[0]
        variant = rng.choice(tcfg["variants"])
        sector = rng.choice(variant.get("sector_choices", list(market["sectors"])))
        events.append(build_event(rng, typ, tcfg, variant, rng.choice(seg), pick_time(rng),
                                  {"sector": sector}, {"sector": market["sectors"][sector]}))

    # 종속: 기준금리 (회의 달의 둘째 목요일 10:00)
    tcfg = types["기준금리"]
    for month in RATE_MONTHS:
        variant = pick_outcome(rng, tcfg["variants"])
        events.append(build_event(rng, "기준금리", tcfg, variant,
                                  nth_weekday(year, month, 3, 2), "10:00", {}, {}))

    # 종속: 종목별 분기 실적 발표
    tcfg = types["실적 발표"]
    for (m1, d1), (m2, d2), quarter in EARNINGS:
        window = [d for d in days if dt.date(year, m1, d1) <= d <= dt.date(year, m2, d2)]
        for stock in market["stocks"]:
            variant = pick_outcome(rng, tcfg["variants"])
            ctx = {"stock": stock["name"], "quarter": quarter}
            events.append(build_event(rng, "실적 발표", tcfg, variant, rng.choice(window),
                                      pick_time(rng, 30, 60, 10), ctx, ctx))

    events.sort(key=lambda e: e["start"])
    for i, e in enumerate(events, 1):
        e["event_id"] = f"E-{year}-{i:03d}"
    return [{"event_id": e.pop("event_id"), **e} for e in events]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=2027)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--count", type=int, default=24, help="1년 동안 만들 비종속 이벤트 수")
    args = ap.parse_args()
    events = generate(args.year, args.seed, args.count)
    path = DATA / f"schedule_{args.year}.json"
    save_json(path, events)
    cats = {}
    for e in events:
        cats[e["category"]] = cats.get(e["category"], 0) + 1
    print(f"{path} 저장: 이벤트 {len(events)}개 {cats}")


if __name__ == "__main__":
    main()
