"""장 시작 전에 오늘 하루치 이벤트 결과(JSON)를 만든다. 백엔드는 이 파일만 읽으면 된다.

계산 방식
- 영향 = impact(%) × 페르소나 민감도(사건 구분별) × 기업 event_beta
- 반응 시작 = 이벤트 시각 + 페르소나 반응 지연(분)
- 반응 시작 순간 영향이 최대이고, duration_days 거래일 동안 0까지 직선으로 줄어든다
- 장이 닫힌 시간은 건너뛴다 (15:30 다음은 다음 거래일 09:00)
- 같은 페르소나·기업에 여러 이벤트가 겹치면 더한다

사용: python src/build_daily.py --date 2027-03-15
     python src/build_daily.py --date 2027-03-15 --reaction 반응값.json   (LLM이 정한 페르소나 반응값으로 덮어쓰기)
"""
import argparse
import datetime as dt

from common import (DATA, DAY_MIN, OUT, day_index, hhmm, is_trading_day, load_json,
                    load_market, parse_start, resolve_impacts, save_json, tmin)


def components(events, market, personas, day_start, day_end):
    """오늘 장중에 걸치는 (페르소나, 기업)별 직선 조각 목록."""
    beta = {s["name"]: s["event_beta"] for s in market["stocks"]}
    parts = {}
    for e in events:
        t0 = tmin(parse_start(e["start"]))
        length = e["duration_days"] * DAY_MIN
        for stock, pct in resolve_impacts(e["impacts"], market).items():
            for p, cfg in personas.items():
                amp = pct * cfg["sensitivity"][e["category"]] * beta[stock]
                if amp == 0:
                    continue
                s = t0 + cfg["delay_min"]
                if s < day_end and s + length > day_start:
                    parts.setdefault((p, stock), []).append((s, length, amp))
    return parts


def value(parts, t, side):
    """t에서의 합. side='right'는 t 이후 값, 'left'는 t 직전 값."""
    total = 0.0
    for s, length, amp in parts:
        inside = (s <= t < s + length) if side == "right" else (s < t <= s + length)
        if inside:
            total += amp * (1 - (t - s) / length)
    return total


def curve(parts, day_start, day_end):
    """하루를 [["HH:MM", %], ...] 점들로. 값이 갑자기 바뀌는 순간은 같은 시각에 점 두 개."""
    marks = {day_start, day_end}
    for s, length, _ in parts:
        for t in (s, s + length):
            if day_start < t < day_end:
                marks.add(t)
    pts = []
    for t in sorted(marks):
        left, right = round(value(parts, t, "left"), 2), round(value(parts, t, "right"), 2)
        label = hhmm(t - day_start)
        if t == day_start:
            pts.append([label, right])
        elif t == day_end:
            pts.append([label, left])
        elif left != right:
            pts += [[label, left], [label, right]]
        else:
            pts.append([label, right])
    return pts


def build(date, schedule, market, personas):
    day_start = day_index(date) * DAY_MIN
    day_end = day_start + DAY_MIN
    news = []
    for e in schedule:
        start = parse_start(e["start"])
        if start.date() == date:
            news.append({"event_id": e["event_id"], "show_at": start.strftime("%H:%M"),
                         "category": e["category"], "type": e["type"],
                         "targets": list(e["impacts"].keys()),
                         "headline": e["news"]["headline"], "body": e["news"]["body"]})
    news.sort(key=lambda n: n["show_at"])

    ref = {}
    for (p, stock), parts in sorted(components(schedule, market, personas, day_start, day_end).items()):
        pts = curve(parts, day_start, day_end)
        if any(v != 0 for _, v in pts):
            ref.setdefault(p, {})[stock] = pts
    ordered = {p: ref[p] for p in personas if p in ref}
    return {"date": date.isoformat(), "unit": "%", "news": news, "ref_price_change": ordered}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True, help="YYYY-MM-DD (평일)")
    ap.add_argument("--schedule", help="기본값: data/schedule_<연도>.json")
    ap.add_argument("--reaction", help="페르소나 반응값 JSON (market.json의 personas와 같은 형식)")
    args = ap.parse_args()

    date = dt.date.fromisoformat(args.date)
    if not is_trading_day(date):
        raise SystemExit(f"{date}은(는) 주말이라 장이 열리지 않습니다.")
    market = load_market()
    personas = load_json(args.reaction) if args.reaction else market["personas"]
    schedule = load_json(args.schedule or DATA / f"schedule_{date.year}.json")

    result = build(date, schedule, market, personas)
    path = OUT / f"events_{date.isoformat()}.json"
    save_json(path, result)
    n_curves = sum(len(v) for v in result["ref_price_change"].values())
    print(f"{path} 저장: 뉴스 {len(result['news'])}개, 영향 곡선 {n_curves}개")


if __name__ == "__main__":
    main()
