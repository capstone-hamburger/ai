"""Gemini API(generateContent)에 프롬프트를 보내고 응답 문장을 받는다.

설정은 config/llm.json, API 키는 환경 변수 GEMINI_API_KEY에서 읽는다.
환경 변수가 없으면 ai/.env 파일의 GEMINI_API_KEY=... 줄을 읽는다 (.env는 커밋하지 않는다).
JSON만 받도록 responseMimeType을 application/json으로 요청하지만, 응답은 그대로 쓰지 않고
build_params.py에서 형식 검사와 범위 보정을 거친다.

사용: python src/call_llm.py --prompt prompts/구간_봇파라미터_2027-07-23_1100.txt
     (연결 확인용. 응답 문장을 화면에 출력한다)
"""
import argparse
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

from common import CONFIG, ROOT, load_json

# 다시 보내도 결과가 같은 오류(키·모델 이름·요청 형식 문제)는 재시도하지 않는다.
_NO_RETRY = {400: "요청 형식 오류", 401: "API 키 인증 실패", 403: "API 키 권한 없음",
             404: "모델 이름 확인 필요 (config/llm.json의 model)"}


class LlmCallError(RuntimeError):
    """LLM 호출 실패. retryable이 False면 다시 보내도 소용없는 오류다."""

    def __init__(self, message, retryable=True):
        super().__init__(message)
        self.retryable = retryable


def load_llm_config():
    return load_json(CONFIG / "llm.json")


def api_key(cfg):
    name = cfg["api_key_env"]
    key = os.environ.get(name)
    if key:
        return key.strip()
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            k, sep, v = line.partition("=")
            if sep and k.strip() == name and v.strip():
                return v.strip().strip('"').strip("'")
    raise SystemExit(f"{name}가 없습니다. 환경 변수로 넣거나 ai/.env에 {name}=키 를 적어 주세요.")


def request_body(prompt, cfg):
    return {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": cfg["temperature"]},
    }


def extract_text(resp):
    """generateContent 응답 → 모델이 쓴 문장. 생각 과정(thought) 부분은 뺀다."""
    candidates = resp.get("candidates") or []
    if not candidates:
        reason = (resp.get("promptFeedback") or {}).get("blockReason", "후보 없음")
        raise LlmCallError(f"응답이 비어 있음: {reason}")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    if not text.strip():
        raise LlmCallError(f"응답 문장이 없음 (finishReason: {candidates[0].get('finishReason')})")
    return text


def ask(prompt, cfg, key):
    """프롬프트 한 번 보내기 → (응답 문장, 사용 토큰 정보)."""
    url = cfg["endpoint"].format(model=cfg["model"])
    data = json.dumps(request_body(prompt, cfg), ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=cfg["timeout_sec"]) as r:
            resp = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        hint = _NO_RETRY.get(e.code) or ("무료 사용량 초과" if e.code == 429 else "서버 오류")
        raise LlmCallError(f"HTTP {e.code} {hint}: {detail}", retryable=e.code not in _NO_RETRY) from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise LlmCallError(f"연결 실패: {e}") from e
    return extract_text(resp), resp.get("usageMetadata", {})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", required=True, help="보낼 프롬프트 파일")
    args = ap.parse_args()
    cfg = load_llm_config()
    text, usage = ask(Path(args.prompt).read_text(encoding="utf-8"), cfg, api_key(cfg))
    print(text)
    print(f"\n[{cfg['model']}] 토큰: {usage}")


if __name__ == "__main__":
    main()
