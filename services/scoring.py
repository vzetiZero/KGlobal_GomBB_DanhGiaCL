"""Chấm điểm hồ sơ: chất lượng dữ liệu (DQ) và mức phù hợp nghiệp vụ (BF).

Nguyên tắc bắt buộc:
- Thiếu dữ liệu KHÔNG phải điểm 0; trường không quan sát được ghi "unknown".
- Không dùng thuộc tính nhạy cảm (giới tính, tôn giáo, sức khỏe, chính trị).
- "Khóa trang cá nhân" là hạn chế quan sát, không phải bằng chứng tài khoản giả.
"""
from __future__ import annotations

from dataclasses import dataclass, field

DQ_WEIGHTS = {"completeness": 0.35, "validity": 0.30, "reliability": 0.20, "structure": 0.15}
COMPLETENESS_WEIGHTS = {
    "display_name": 0.20,
    "profile_url": 0.25,
    "business_description": 0.25,
    "business_category": 0.15,
    "contact": 0.15,
}
BF_WEIGHTS = {
    "business_relevance": 0.35,
    "partnership_relevance": 0.30,
    "explicit_need": 0.20,
    "evidence": 0.15,
}
SCORING_VERSION = "ffi-1.0.0"
THRESHOLDS = {
    "strong": 80, "strong_bf": 80, "potential": 60, "potential_bf": 65,
    "low_evidence": 40, "min_coverage": 50,
}
LABELS = {
    "STRONG_MATCH": "Strong Match",
    "POTENTIAL_MATCH": "Potential Match",
    "NEEDS_MORE_DATA": "Needs More Data",
    "LOW_EVIDENCE": "Low Evidence Match",
    "LOW_MATCH": "Low Match",
    "INSUFFICIENT_DATA": "Insufficient Data",
    "LOCKED_PROFILE": "Locked Profile – Chưa đánh giá",
}

REACH_TIERS = {
    "HIGH": ("Tầm ảnh hưởng cao", 70),
    "MEDIUM": ("Tầm ảnh hưởng trung bình", 40),
    "LOW": ("Tầm ảnh hưởng thấp", 1),
    "UNKNOWN": ("Chưa quan sát được", 0),
}

OBSERVABILITY_TIERS = {
    "OPEN": "Hồ sơ mở – quan sát tốt",
    "LIMITED": "Hồ sơ hạn chế thông tin",
    "LOCKED": "Hồ sơ bị khóa",
    "UNAVAILABLE": "Không khả dụng",
}


def reach_tier(reach: float | None) -> tuple[str, str]:
    if reach is None:
        return "UNKNOWN", REACH_TIERS["UNKNOWN"][0]
    for key in ("HIGH", "MEDIUM", "LOW"):
        if reach >= REACH_TIERS[key][1]:
            return key, REACH_TIERS[key][0]
    return "LOW", REACH_TIERS["LOW"][0]


def observability(signals: dict, dq: float | None) -> tuple[str, str]:
    """Phân biệt 'hạn chế thông tin' với 'khóa trang' và 'chất lượng thấp'."""
    if signals.get("locked"):
        return "LOCKED", OBSERVABILITY_TIERS["LOCKED"]
    if signals.get("unavailable"):
        return "UNAVAILABLE", OBSERVABILITY_TIERS["UNAVAILABLE"]
    observed = sum(1 for key in ("friends_count", "followers_count", "mutual_friend_labels", "headline", "work")
                   if signals.get(key))
    if observed >= 3 and (dq or 0) >= 60:
        return "OPEN", OBSERVABILITY_TIERS["OPEN"]
    return "LIMITED", OBSERVABILITY_TIERS["LIMITED"]


def weighted(items: dict[str, float | None], weights: dict[str, float]) -> tuple[float | None, float]:
    numerator = 0.0
    denominator = 0.0
    for key, weight in weights.items():
        score = items.get(key)
        if score is None:
            continue
        numerator += max(0.0, min(100.0, float(score))) * weight
        denominator += weight
    if denominator == 0:
        return None, 0.0
    coverage = denominator / sum(weights.values()) * 100
    return round(numerator / denominator, 2), round(coverage, 2)


def _present(value) -> bool:
    return value is not None and str(value).strip() != ""


def data_quality(record: dict, source_reliability: float = 60.0) -> dict:
    """DQ = 0.35 C + 0.30 V + 0.20 R + 0.15 S (chuẩn hóa theo trường áp dụng)."""
    applicable = 0.0
    gained = 0.0
    present: list[str] = []
    for key in COMPLETENESS_WEIGHTS:
        if key in record.get("applicable_fields", COMPLETENESS_WEIGHTS):
            applicable += COMPLETENESS_WEIGHTS[key]
            if _present(record.get(key)):
                gained += COMPLETENESS_WEIGHTS[key]
                present.append(key)
    completeness = (gained / applicable * 100) if applicable else None

    checks: list[bool] = []
    if _present(record.get("display_name")):
        checks.append(1 <= len(str(record["display_name"]).strip()) <= 160)
    if _present(record.get("id")):
        checks.append(str(record["id"]).isdigit() and len(str(record["id"])) >= 5)
    if _present(record.get("profile_url")):
        checks.append(str(record["profile_url"]).startswith("https://"))
    validity = (sum(checks) / len(checks) * 100) if checks else None

    structure_fields = [record.get(k) for k in ("id", "display_name", "profile_url", "business_category")]
    structure = sum(1 for v in structure_fields if _present(v)) / len(structure_fields) * 100

    parts = {
        "completeness": completeness,
        "validity": validity,
        "reliability": source_reliability if applicable else None,
        "structure": structure,
    }
    score, coverage = weighted(parts, DQ_WEIGHTS)
    return {
        "dq_score": score, "dq_coverage": coverage, "components": parts,
        "present_fields": present,
    }


def observable_signals(signals: dict) -> dict:
    """Chỉ số quan sát được từ dữ liệu công khai; mỗi chỉ số có mức bằng chứng."""
    followers = signals.get("followers_count")
    friends = signals.get("friends_count")
    mutual = signals.get("mutual_friend_labels") or 0
    reach = None
    if followers is not None:
        if followers >= 100_000:
            reach = 100
        elif followers >= 10_000:
            reach = 85
        elif followers >= 1_000:
            reach = 70
        elif followers >= 100:
            reach = 50
        else:
            reach = 25
    network = None
    if friends is not None:
        network = 40 if friends < 50 else 60 if friends < 500 else 75 if friends < 3000 else 85
    interaction = None
    if mutual:
        interaction = min(100, 35 + mutual * 15)
    known = [v for v in (reach, network, interaction) if v is not None]
    return {
        "reach_score": reach,
        "network_score": network,
        "interaction_score": interaction,
        "signal_coverage": round(len(known) / 3 * 100, 1),
        "observed": {"followers": followers, "friends": friends, "mutual_labels": mutual},
    }


def business_fit(record: dict, criteria: dict | None = None, signals: dict | None = None) -> dict:
    """BF theo tiêu chí chiến dịch; chỉ tính tiêu chí có bằng chứng.

    Không có mô tả nghề nghiệp/kinh doanh thì BF = None: hệ thống không được
    suy ra mức phù hợp từ chỉ số mạng xã hội hay từ học vấn/thành phố.
    """
    criteria = criteria or {}
    keywords: list[str] = [k.lower() for k in criteria.get("keywords", [])]
    categories: list[str] = [c.lower() for c in criteria.get("categories", [])]
    desc = " ".join(str(record.get(k) or "") for k in ("business_description", "business_category")).strip().lower()
    # Headline ngắn như "Hà Nội" hay tên trường không đủ để đánh giá phù hợp.
    has_business_text = len(desc) >= 12 and not desc.startswith(("sinh sống", "sống ở"))

    relevance = partnership = explicit = None
    if has_business_text:
        pool = keywords + categories
        hits = sum(1 for token in pool if token and token in desc)
        relevance = min(100, 25 + hits * 35) if hits else 12
        partner_tokens = [t.lower() for t in criteria.get("partnership_terms", ["hợp tác", "đối tác", "bán buôn", "wholesale", "partner"])]
        partnership = 85 if any(t in desc for t in partner_tokens) else 35
        need_terms = [t.lower() for t in criteria.get("need_terms", ["cần tìm", "tìm đối tác", "cần nhập", "tìm nguồn"])]
        explicit = 100 if any(t in desc for t in need_terms) else 0

    signal_block = observable_signals(signals or {})
    evidence = None
    if has_business_text and signal_block["signal_coverage"] > 0:
        evidence = round(signal_block["signal_coverage"] * 0.6 + (signal_block["interaction_score"] or 0) * 0.4, 1)

    parts = {
        "business_relevance": relevance,
        "partnership_relevance": partnership,
        "explicit_need": explicit,
        "evidence": evidence,
    }
    score, coverage = weighted(parts, BF_WEIGHTS)
    return {"bf_score": score if has_business_text else None,
            "bf_coverage": coverage if has_business_text else 0.0,
            "components": parts, "has_business_text": has_business_text}


def classify(dq: float | None, bf: float | None, coverage: float, signals: dict | None = None,
             thresholds: dict | None = None, locked: bool = False) -> tuple[str, str]:
    t = {**THRESHOLDS, **(thresholds or {})}
    signals = signals or {}
    if signals.get("locked"):
        return "LOCKED_PROFILE", "Trang cá nhân bị khóa: không quan sát được nội dung. Không đủ cơ sở kết luận chất lượng."
    if signals.get("unavailable"):
        return "INSUFFICIENT_DATA", "Hồ sơ không khả dụng trong phiên hiện tại."
    if bf is None:
        return "INSUFFICIENT_DATA", "Chưa có mô tả nghề nghiệp/kinh doanh công khai để đánh giá mức phù hợp nghiệp vụ."
    if coverage < t["min_coverage"]:
        return "INSUFFICIENT_DATA", f"Độ phủ bằng chứng {coverage:.0f}% dưới ngưỡng {t['min_coverage']}%."
    if dq is not None and dq >= t["strong"] and bf >= t["strong_bf"]:
        return "STRONG_MATCH", f"DQ {dq:.0f} ≥ {t['strong']} và BF {bf:.0f} ≥ {t['strong_bf']}."
    if bf >= t["potential_bf"] and (dq is None or dq < t["potential"]):
        return "NEEDS_MORE_DATA", f"BF {bf:.0f} đạt ngưỡng nhưng DQ {dq if dq is not None else 'n/a'} thấp."
    if dq is not None and dq >= t["potential"] and bf >= t["potential_bf"]:
        return "POTENTIAL_MATCH", f"DQ {dq:.0f} và BF {bf:.0f} đạt mức tiềm năng."
    if bf >= t["low_evidence"]:
        return "LOW_EVIDENCE", f"BF {bf:.0f} trong khoảng {t['low_evidence']}–{t['potential_bf']}."
    return "LOW_MATCH", f"BF {bf:.0f} dưới {t['low_evidence']} với độ phủ {coverage:.0f}%."


@dataclass
class Analysis:
    profile_id: str
    dq_score: float | None = None
    bf_score: float | None = None
    coverage: float = 0.0
    label: str = "INSUFFICIENT_DATA"
    reason: str = ""
    dq_parts: dict = field(default_factory=dict)
    bf_parts: dict = field(default_factory=dict)
    signals: dict = field(default_factory=dict)
    scoring_version: str = SCORING_VERSION
    reach_tier: str = "UNKNOWN"
    reach_label: str = "Chưa quan sát được"
    observability: str = "LIMITED"
    observability_label: str = "Hồ sơ hạn chế thông tin"


def analyze(record: dict, criteria: dict | None = None, source_reliability: float = 60.0,
            signals: dict | None = None, thresholds: dict | None = None) -> Analysis:
    dq = data_quality(record, source_reliability)
    bf = business_fit(record, criteria, signals)
    label, reason = classify(dq["dq_score"], bf["bf_score"], bf["bf_coverage"], signals, thresholds)
    signals = signals or {}
    reach_key, reach_label = reach_tier(observable_signals(signals)["reach_score"])
    obs_key, obs_label = observability(signals, dq["dq_score"])
    return Analysis(
        profile_id=str(record.get("id") or record.get("profile_url") or record.get("display_name")),
        dq_score=dq["dq_score"], bf_score=bf["bf_score"], coverage=bf["bf_coverage"],
        label=label, reason=reason, dq_parts=dq["components"], bf_parts=bf["components"],
        signals=observable_signals(signals),
        reach_tier=reach_key, reach_label=reach_label,
        observability=obs_key, observability_label=obs_label,
    )
