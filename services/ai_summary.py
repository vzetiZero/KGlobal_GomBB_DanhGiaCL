"""Tổng hợp nhận định hồ sơ bằng AI qua provider OpenAI-compatible của OpenCode.

Đọc cấu hình provider từ ~/.config/opencode/opencode.json (baseURL, apiKey dạng
{file:...}, model và giới hạn context) để dùng đúng model đang cấu hình.

Nguyên tắc: AI chỉ diễn giải dữ liệu đã quan sát, không được tạo ra bằng chứng
mới, không suy đoán thuộc tính nhạy cảm, không kết luận tài khoản giả.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

CONFIG_PATH = Path.home() / ".config" / "opencode" / "opencode.json"
DEFAULT_BASE = "https://api.vilao.ai/v1"
DEFAULT_MODEL = "gpt-6.2-astra"

#: Thư mục chứa bản build: cho phép đặt `vilao.key` cạnh file exe.
from app_paths import api_key_file as _api_key_file  # noqa: E402
from app_paths import app_dir as _app_dir  # noqa: E402

APP_DIR = _app_dir()
BUNDLED_KEY = _api_key_file()

SYSTEM_PROMPT = """Bạn là chuyên viên phân tích dữ liệu hồ sơ công khai trong một công cụ nội bộ.

Chỉ được dùng dữ liệu JSON được cung cấp. Tuyệt đối không thêm sự kiện, con số hay
thuộc tính mà JSON không có. Không suy đoán hoặc nhận xét về giới tính, dân tộc,
tôn giáo, sức khỏe, quan điểm chính trị, xu hướng tính dục, tình trạng hôn nhân.

Các quy tắc bắt buộc:
- "Không quan sát được" KHÔNG phải "chất lượng kém".
- Hồ sơ bị khóa trang cá nhân là hạn chế quan sát, không phải bằng chứng tài khoản giả.
- Follow cao chỉ là tín hiệu tiếp cận, không phải bằng chứng phù hợp nghiệp vụ.
- Không có mô tả nghề nghiệp/kinh doanh thì Business Fit là chưa xác định.

Trả về JSON đúng schema sau, không thêm chữ ngoài JSON:
{
  "summary": "2-4 câu tiếng Việt mô tả tập dữ liệu",
  "groups": [
    {"label": "tên nhóm ngắn", "count": 0, "criteria": "dấu hiệu quan sát dùng để nhóm", "profile_ids": ["id"]}
  ],
  "observations": ["nhận định có số liệu cụ thể từ dữ liệu"],
  "cautions": ["điều chưa chứng minh được từ dữ liệu này"],
  "next_actions": ["hành động kiểm chứng tiếp theo"]
}
"""


def read_key(value: str) -> str:
    """Hỗ trợ apiKey trực tiếp, {env:...} và {file:...} như config OpenCode."""
    value = (value or "").strip()
    match = re.fullmatch(r"\{env:([^}]+)\}", value)
    if match:
        return os.environ.get(match.group(1), "")
    match = re.fullmatch(r"\{file:([^}]+)\}", value)
    if match:
        path = Path(os.path.expanduser(match.group(1)))
        try:
            return path.read_text(encoding="utf-8").strip()
        except OSError:
            return ""
    return value


def load_provider(config_path: Path = CONFIG_PATH, provider: str = "vilao") -> dict:
    """Trả về cấu hình provider; không bao giờ trả về api key trong log.

    Thứ tự ưu tiên: ``vilao.key`` cạnh bản build (di động) → config OpenCode
    → biến môi trường ``VILAO_API_KEY``.
    """
    result = {"base_url": DEFAULT_BASE, "api_key": "", "models": []}
    try:
        data = json.loads(config_path.read_text(encoding="utf-8-sig"))
        section = data.get("providers", {}).get(provider) or data.get("provider", {}).get(provider) or {}
        settings = section.get("settings") or section.get("options") or {}
        result["base_url"] = settings.get("baseURL") or DEFAULT_BASE
        result["api_key"] = read_key(settings.get("apiKey", ""))
        result["models"] = list((section.get("models") or {}).keys())
    except (OSError, json.JSONDecodeError, AttributeError):
        pass
    # Bản build mang theo key cạnh exe: ưu tiên để chạy được trên máy mới.
    if BUNDLED_KEY.is_file():
        try:
            bundled = BUNDLED_KEY.read_text(encoding="utf-8-sig").strip()
        except OSError:
            bundled = ""
        if bundled:
            result["api_key"] = bundled
            result["source"] = "bundled_key"
    if not result["api_key"]:
        result["api_key"] = os.environ.get("VILAO_API_KEY", "")
        if result["api_key"]:
            result["source"] = "env"
    return result


def available_models(provider: dict | None = None) -> list[str]:
    provider = provider or load_provider()
    models = provider.get("models") or []
    return models if models else [DEFAULT_MODEL]


def is_configured(provider: dict | None = None) -> bool:
    provider = provider or load_provider()
    return bool(provider.get("api_key"))


def _payload(rows: list[dict], summary: dict, criteria: dict) -> dict:
    """Chỉ gửi trường quan sát được; cắt bớt để giữ context hợp lý."""
    trimmed = []
    for row in rows[:150]:
        trimmed.append({
            "id": row.get("id"),
            "name": row.get("name"),
            "friends": row.get("friends_count"),
            "followers": row.get("followers_count"),
            "mutual_labels": row.get("mutual_labels"),
            "headline": row.get("headline"),
            "work": row.get("work"),
            "city": row.get("city"),
            "reach": row.get("reach_tier"),
            "observability": row.get("observability"),
            "dq": row.get("dq_score"),
            "bf": row.get("bf_score"),
            "bf_coverage": row.get("bf_coverage"),
            "classification": row.get("classification"),
            "locked": row.get("locked"),
        })
    return {"summary": summary, "criteria": criteria, "profiles": trimmed,
            "total_profiles": len(rows), "sent_profiles": len(trimmed)}


def _parse_json(text: str) -> dict:
    """Chịu được khối ```json và văn bản thừa quanh JSON."""
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(.+?)```", cleaned, re.S)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start >= 0 and end > start:
            return json.loads(cleaned[start:end + 1])
        raise


def analyze(rows: list[dict], summary: dict, criteria: dict, model: str = DEFAULT_MODEL,
            timeout: int = 120, provider: dict | None = None) -> dict:
    """Gọi chat completions; trả dict đã kiểm tra schema hoặc raise RuntimeError."""
    provider = provider or load_provider()
    if not provider.get("api_key"):
        raise RuntimeError("Chưa tìm thấy API key cho provider vilao trong config OpenCode.")
    base = provider["base_url"].rstrip("/")
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(_payload(rows, summary, criteria), ensure_ascii=False)},
        ],
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    }
    request = urllib.request.Request(
        f"{base}/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {provider['api_key']}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"API trả HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError(f"Không kết nối được API: {type(exc).__name__}") from exc
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("Phản hồi API thiếu choices[0].message.content") from exc
    parsed = _parse_json(content)
    return _validate(parsed, data.get("usage") or {})


def _validate(parsed: Any, usage: dict) -> dict:
    if not isinstance(parsed, dict):
        raise RuntimeError("AI không trả về JSON object.")
    labels = {"summary", "groups", "observations", "cautions", "next_actions"}
    if not labels.issubset(parsed):
        missing = labels - set(parsed)
        raise RuntimeError(f"Phản hồi AI thiếu trường: {', '.join(sorted(missing))}")
    groups = []
    for item in parsed["groups"] if isinstance(parsed["groups"], list) else []:
        if isinstance(item, dict) and item.get("label"):
            groups.append({
                "label": str(item.get("label"))[:80],
                "count": int(item.get("count") or 0),
                "criteria": str(item.get("criteria") or "")[:300],
                "profile_ids": [str(x) for x in (item.get("profile_ids") or [])][:200],
            })
    def strings(key: str) -> list[str]:
        value = parsed.get(key)
        return [str(x)[:400] for x in value][:10] if isinstance(value, list) else []
    return {
        "summary": str(parsed.get("summary") or "")[:1200],
        "groups": groups,
        "observations": strings("observations"),
        "cautions": strings("cautions"),
        "next_actions": strings("next_actions"),
        "model": None,
        "usage": usage,
    }
