from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List


@dataclass
class Article:
    """수집된 기사 데이터를 담는 모델."""

    # Collector가 채우는 필드
    source: str
    title: str
    link: str
    published: datetime
    summary: str = ""
    content: str = ""
    score: Optional[int] = None
    priority: str = "medium"

    # Agent가 채우는 필드
    relevance_score: Optional[float] = None
    relevance_reason: Optional[str] = None
    ai_summary: Optional[str] = None
    significance: Optional[str] = None   # 왜 중요한가 (업계 시사점)
    key_points: List[str] = field(default_factory=list)
    impact_level: Optional[str] = None   # "🔴 즉시" | "🟡 주시" | "🟢 참고"
    action: Optional[str] = None          # 실무자 행동 지침 1문장
    category: Optional[str] = None        # "모델출시" | "연구" | "오픈소스" | "비즈니스" | "안전규제" | "도구"
    tldr: Optional[str] = None            # 30자 이내 핵심 한줄

    # Quality Gate 필드 (Phase 0)
    quality_score: Optional[float] = None
    quality_flags: List[str] = field(default_factory=list)

    # Deep Dive 필드 (Phase 1)
    deep_dive: Optional[dict] = None

    # Cross-Source Verification 필드 (Phase 2)
    confidence: Optional[str] = None          # "confirmed" | "single_source" | "conflicting"
    corroborating_sources: List[str] = field(default_factory=list)

    # Analyst Team 필드 (Phase 3)
    analyst_opinions: List[dict] = field(default_factory=list)
