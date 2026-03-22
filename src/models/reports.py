from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class DeltaReport:
    """DeltaAnalyzer가 생성하는 어제 대비 변화 리포트."""

    new_topics: List[str] = field(default_factory=list)
    gone_topics: List[str] = field(default_factory=list)
    rising_topics: List[str] = field(default_factory=list)
    summary: str = ""


@dataclass
class Theme:
    """Big Picture의 개별 테마."""

    title: str
    description: str
    article_indices: List[int] = field(default_factory=list)  # 1-based 기사 번호


@dataclass
class SynthesisReport:
    """CrossArticleSynthesisAgent가 생성하는 오늘의 Big Picture 리포트."""

    one_liner: str
    themes: List[Theme] = field(default_factory=list)
    tension: Optional[str] = None  # 주목할 경쟁·대립 또는 협력 구도
    highlight_indices: List[int] = field(default_factory=list)  # 오늘의 핵심 기사 번호 (최대 3개)


@dataclass
class TrendReport:
    """TrendDetectionAgent가 생성하는 이번 주 트렌드 리포트."""

    rising: List[str] = field(default_factory=list)     # 이번 주 새로 부상한 주제
    sustained: List[str] = field(default_factory=list)  # 며칠째 지속되는 트렌드
    keywords: List[str] = field(default_factory=list)   # 반복 등장 핵심 키워드
    summary: str = ""                                    # 트렌드 전체 요약 2~3문장
