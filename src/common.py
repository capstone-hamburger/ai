"""이벤트 모듈 공통 함수: 설정 읽기, 대상 해석, 장중 시간(거래 분) 계산."""
import datetime as dt
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
DATA = ROOT / "data"
OUT = ROOT / "out"

DAY_MIN = 390                      # 09:00 ~ 15:30
_BASE = dt.date(2000, 1, 3)        # 월요일. 거래일 번호의 기준점


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def load_market():
    return load_json(CONFIG / "market.json")


def load_types():
    types = load_json(CONFIG / "event_types.json")
    return {k: v for k, v in types.items() if not k.startswith("_")}


# ---------- 거래일·거래 분 ----------
# 주말만 쉬는 것으로 단순화했다 (공휴일은 반영하지 않음).

def is_trading_day(d):
    return d.weekday() < 5


def trading_days(year):
    d, end = dt.date(year, 1, 1), dt.date(year, 12, 31)
    days = []
    while d <= end:
        if is_trading_day(d):
            days.append(d)
        d += dt.timedelta(days=1)
    return days


def day_index(d):
    """기준일부터 센 거래일 번호."""
    weeks, rem = divmod((d - _BASE).days, 7)
    return weeks * 5 + min(rem, 5)


def tmin(when):
    """datetime → 거래 분. 장이 열린 시간만 이어 붙인 시계라서 15:30 다음은 다음 거래일 09:00이다."""
    minutes = (when.hour - 9) * 60 + when.minute
    return day_index(when.date()) * DAY_MIN + max(0, min(DAY_MIN, minutes))


def parse_start(s):
    return dt.datetime.strptime(s, "%Y-%m-%d %H:%M")


def hhmm(minute_of_day):
    h, m = divmod(9 * 60 + minute_of_day, 60)
    return f"{h:02d}:{m:02d}"


# ---------- 영향 대상 ----------

def resolve_impacts(impacts, market):
    """{'전체'|섹터|기업: %} → {기업: %}. 여러 대상이 겹치면 더한다."""
    by_sector = {}
    for s in market["stocks"]:
        by_sector.setdefault(s["sector"], []).append(s["name"])
    names = [s["name"] for s in market["stocks"]]
    out = {}
    for target, pct in impacts.items():
        if target == "전체":
            stocks = names
        elif target in by_sector:
            stocks = by_sector[target]
        elif target in names:
            stocks = [target]
        else:
            raise ValueError(f"알 수 없는 영향 대상: {target}")
        for name in stocks:
            out[name] = out.get(name, 0.0) + pct
    return out


def valid_targets(market):
    return {"전체"} | set(market["sectors"]) | {s["name"] for s in market["stocks"]}
