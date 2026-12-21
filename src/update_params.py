"""구간 시작 직전에 봇 파라미터를 한 번에 갱신한다: 프롬프트 만들기 → Gemini 호출 → 검증·보정 → 저장.

호출이 실패하거나 응답이 JSON이 아니면 config/llm.json의 retries만큼 다시 보낸다.
그래도 안 되면 모든 봇이 지금 값을 유지한다 (source = fallback). 시장은 멈추지 않는다.
API 키·모델 이름 오류처럼 다시 보내도 같은 오류는 바로 fallback으로 넘어간다.

사용: python src/update_params.py --input data/examples/segment_input_2027-07-23_1100.json
출력: prompts/구간_봇파라미터_<날짜>_<HHMM>.txt, out/params_<날짜>_<HHMM>.json
     (record.llm에 모델·시도 횟수·오류·사용 토큰을 남긴다)
"""
import argparse
import time

from build_params import build, parse_response
from call_llm import LlmCallError, api_key, ask, load_llm_config
from common import OUT, PROMPTS, load_market, save_json
from render_param_prompt import render
from segment import load_schedule, load_segment


def call_with_retry(prompt, cfg, key):
    """→ (응답 문장 또는 "", 기록). 응답이 JSON으로 읽히면 바로 멈춘다."""
    text, errors, usage, attempts = "", [], {}, 0
    for attempt in range(1 + cfg["retries"]):
        if attempt:
            time.sleep(cfg["retry_wait_sec"])
        attempts += 1
        try:
            text, usage = ask(prompt, cfg, key)
        except LlmCallError as e:
            errors.append(str(e))
            if not e.retryable:
                break
            continue
        if parse_response(text)[0] is not None:
            break
        errors.append("응답이 형식에 맞는 JSON이 아님")
    return text, {"model": cfg["model"], "attempts": attempts, "errors": errors, "usage": usage}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="구간 입력 JSON")
    ap.add_argument("--schedule", help="기본값: data/schedule_<연도>.json")
    args = ap.parse_args()

    market = load_market()
    cfg = load_llm_config()
    key = api_key(cfg)
    data, date, start, end = load_segment(args.input, market)
    schedule = load_schedule(date, args.schedule)
    tag = f"{date.isoformat()}_{start.replace(':', '')}"

    prompt = render(data, date, start, end, market, schedule)
    prompt_path = PROMPTS / f"구간_봇파라미터_{tag}.txt"
    prompt_path.parent.mkdir(parents=True, exist_ok=True)
    prompt_path.write_text(prompt, encoding="utf-8")

    text, llm = call_with_retry(prompt, cfg, key)
    result = build(data, date, start, end, market, schedule, text)
    result["record"]["llm"] = llm

    path = OUT / f"params_{tag}.json"
    save_json(path, result)
    print(f"{path} 저장: {result['source']}, 봇 파라미터 {len(result['bot_parameters'])}행, "
          f"보정 {len(result['record']['corrections'])}건, 시도 {llm['attempts']}회")
    for err in llm["errors"]:
        print(f"  오류: {err}")


if __name__ == "__main__":
    main()
