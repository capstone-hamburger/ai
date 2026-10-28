"""연 1회 비종속 이벤트 일정을 LLM에게 만들게 할 프롬프트를 설정 파일로부터 만든다.
설정(market.json, event_types.json)을 고치면 프롬프트도 다시 만들면 된다.

사용: python src/render_prompt.py --year 2027 --count 24
     → prompts/연간_비종속_일정_2027.txt
"""
import argparse
import json

from common import ROOT, load_market, load_types


def fmt_range(r):
    return f"{r[0]:+g} ~ {r[1]:+g}"


def render(year, count):
    market, types = load_market(), load_types()
    sectors = ", ".join(f"{code}({label})" for code, label in market["sectors"].items())
    stocks = ", ".join(f"{s['name']}({s['sector']}, {s['size']})" for s in market["stocks"])
    lines = []
    for name, t in types.items():
        if t["category"] != "비종속":
            continue
        lines.append(f"- {name} (지속 {t['duration_days'][0]}~{t['duration_days'][1]}거래일)")
        for v in t["variants"]:
            imp = ", ".join(f"{k}: {fmt_range(r)}" for k, r in v["impacts"].items())
            choice = f"  ({'/'.join(v['sector_choices'])} 중 하나)" if "sector_choices" in v else ""
            lines.append(f"    · {v['title']} → {imp}{choice}")
    example = [{
        "event_id": f"E-{year}-001",
        "category": "비종속",
        "type": "산업 지원 정책",
        "title": "IT 산업 지원 대책 발표",
        "start": f"{year}-03-15 10:30",
        "duration_days": 5,
        "impacts": {"IT": 6.0},
        "news": {"headline": "정부, IT 산업 지원 대책 발표… 세제 혜택·보조금 확대",
                 "body": "정부가 IT 산업 경쟁력 강화를 위해 세제 혜택과 보조금을 늘리는 지원 대책을 내놨다."},
    }]
    return f"""너는 가상 주식시장의 1년치 사건 일정을 만드는 설계자다.

[가상 시장]
- 장 운영: 평일 {market['market_hours']['open']}~{market['market_hours']['close']}
- 섹터(코드와 이름): {sectors}
- 종목: {stocks}

[만들 것]
- {year}년 1월 1일부터 12월 31일 사이의 평일에 일어나는 '비종속' 사건 {count}개
- 비종속 사건은 주가와 상관없이 외부에서 일어나는 일이다 (자연재해, 정책, 국제 정세, 기술 변화 등)
- 기준금리, 실적 발표 같은 종속 사건은 만들지 않는다 (매일 따로 정한다)

[사용할 수 있는 사건 유형과 영향 범위]
영향 값의 단위는 %이며, 해당 대상에 대한 봇들의 기준 가격(midPrice)을 얼마나 바꿀지를 뜻한다. 양수는 호재, 음수는 악재다.
{chr(10).join(lines)}

[규칙]
- 위 유형 중에서만 고르고, 영향 값은 해당 범위 안에서 정한다
- impacts의 키는 "ALL"(시장 전체), 섹터 코드, 종목 이름 중 하나다
- 매달 1~3개씩 1년 동안 고르게 분포시킨다
- 호재와 악재의 수가 비슷하게 한다
- 시각은 09:10~15:00 사이로 한다
- 뉴스 문장에는 섹터 코드 대신 섹터 이름을 쓰고, 실제 존재하는 기업·인물·국가 이름은 쓰지 않는다
- event_id는 E-{year}-001부터 시간 순서대로 붙인다

[출력 형식]
아래 형식의 JSON 배열만 출력한다. 설명 문장이나 코드 블록 표시는 쓰지 않는다.
{json.dumps(example, ensure_ascii=False, indent=2)}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=2027)
    ap.add_argument("--count", type=int, default=24)
    args = ap.parse_args()
    path = ROOT / "prompts" / f"연간_비종속_일정_{args.year}.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(args.year, args.count), encoding="utf-8")
    print(f"{path} 저장")


if __name__ == "__main__":
    main()
