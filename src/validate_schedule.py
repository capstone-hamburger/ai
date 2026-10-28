"""이벤트 일정 JSON 검증. 규칙으로 만든 일정과 LLM이 만든 일정 모두에 쓴다.

사용: python src/validate_schedule.py data/schedule_2027.json --year 2027
"""
import argparse
import datetime as dt
import sys

from common import CLOSE, OPEN, load_json, load_market, load_types, valid_targets

REQUIRED = ["event_id", "category", "type", "title", "start", "duration_days", "impacts", "news"]


def type_bounds(tcfg):
    lo = min((r[0] for v in tcfg["variants"] for r in v["impacts"].values()), default=0)
    hi = max((r[1] for v in tcfg["variants"] for r in v["impacts"].values()), default=0)
    return lo, hi


def validate(events, year=None):
    market, types = load_market(), load_types()
    targets = valid_targets(market)
    errors, seen = [], set()
    for i, e in enumerate(events):
        tag = e.get("event_id", f"#{i}")
        missing = [k for k in REQUIRED if k not in e]
        if missing:
            errors.append(f"{tag}: 필드 없음 {missing}")
            continue
        if e["event_id"] in seen:
            errors.append(f"{tag}: event_id 중복")
        seen.add(e["event_id"])
        if e["type"] not in types:
            errors.append(f"{tag}: 알 수 없는 유형 '{e['type']}'")
            continue
        tcfg = types[e["type"]]
        if e["category"] != tcfg["category"]:
            errors.append(f"{tag}: '{e['type']}'은(는) {tcfg['category']} 사건인데 {e['category']}로 표시됨")
        try:
            start = dt.datetime.strptime(e["start"], "%Y-%m-%d %H:%M")
            if start.weekday() >= 5:
                errors.append(f"{tag}: 주말({e['start']})")
            if not (OPEN <= start.hour * 60 + start.minute < CLOSE):
                errors.append(f"{tag}: 장 시간 밖({e['start']})")
            if year and start.year != year:
                errors.append(f"{tag}: {year}년이 아님({e['start']})")
        except ValueError:
            errors.append(f"{tag}: 시각 형식 오류 '{e['start']}' (YYYY-MM-DD HH:MM)")
        d_lo, d_hi = tcfg["duration_days"]
        if not (isinstance(e["duration_days"], int) and d_lo <= e["duration_days"] <= d_hi):
            errors.append(f"{tag}: duration_days {e['duration_days']} (허용 {d_lo}~{d_hi})")
        lo, hi = type_bounds(tcfg)
        for target, pct in e["impacts"].items():
            if target not in targets:
                errors.append(f"{tag}: 알 수 없는 영향 대상 '{target}'")
            if not isinstance(pct, (int, float)) or not (lo <= pct <= hi):
                errors.append(f"{tag}: '{target}' 영향 {pct} (허용 {lo}~{hi})")
        news = e["news"]
        if not (isinstance(news, dict) and news.get("headline") and news.get("body")):
            errors.append(f"{tag}: 뉴스 headline/body 없음")
    return errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--year", type=int)
    args = ap.parse_args()
    events = load_json(args.path)
    errors = validate(events, args.year)
    if errors:
        print(f"오류 {len(errors)}개")
        for msg in errors:
            print(" -", msg)
        sys.exit(1)
    print(f"통과: 이벤트 {len(events)}개")


if __name__ == "__main__":
    main()
