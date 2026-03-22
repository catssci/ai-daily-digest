"""하루치 전체 digest를 직렬화/역직렬화하는 모델."""

import json
import logging
import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional

from src.models.article import Article
from src.models.reports import DeltaReport, SynthesisReport, Theme, TrendReport

logger = logging.getLogger(__name__)

_SCHEMA_VERSION = 1

_SOURCE_TYPE_MAP = {
    r"arxiv": "research",
    r"reddit": "community",
    r"hacker\s*news": "community",
    r"github": "community",
    r"hugging\s*face": "community",
}


def _classify_source(source: str) -> str:
    """소스 이름으로 source_type을 분류한다."""
    lower = source.lower()
    for pattern, stype in _SOURCE_TYPE_MAP.items():
        if re.search(pattern, lower):
            return stype
    return "news"


def _relative_time(published_iso: str) -> str:
    """ISO 날짜/시간 문자열을 상대 시간 텍스트로 변환한다."""
    if not published_iso:
        return ""
    try:
        dt = datetime.fromisoformat(published_iso)
        now = datetime.now(dt.tzinfo) if dt.tzinfo else datetime.now()
        diff = now - dt
        hours = diff.total_seconds() / 3600
        if hours < 1:
            return "방금 전"
        if hours < 24:
            return f"{int(hours)}시간 전"
        days = int(hours / 24)
        if days == 1:
            return "어제"
        return f"{days}일 전"
    except (ValueError, TypeError):
        return ""


def _impact_score(impact_class: str) -> int:
    """impact_class를 수치로 변환한다 (🔴=3, 🟡=2, 🟢=1)."""
    return {"red": 3, "yellow": 2, "green": 1}.get(impact_class, 1)


def _impact_class(impact_str: str) -> str:
    """임팩트 문자열에서 CSS 클래스 키를 추출한다."""
    if "\U0001f534" in impact_str:  # 🔴
        return "red"
    if "\U0001f7e1" in impact_str:  # 🟡
        return "yellow"
    return "green"


@dataclass
class DigestRecord:
    """하루치 전체 digest를 담는 직렬화 가능 모델."""

    date: str
    articles: List[dict] = field(default_factory=list)
    meta: Dict = field(default_factory=dict)
    big_picture: Optional[dict] = None
    trend: Optional[dict] = None
    delta: Optional[dict] = None
    schema_version: int = _SCHEMA_VERSION

    # ── 팩토리 ────────────────────────────────────────────────────────────────

    @classmethod
    def from_pipeline(
        cls,
        today: str,
        articles: List[Article],
        meta: Dict,
        synthesis_report: Optional[SynthesisReport] = None,
        trend_report: Optional[TrendReport] = None,
        delta_report: Optional[DeltaReport] = None,
    ) -> "DigestRecord":
        """파이프라인 결과 객체를 DigestRecord로 변환한다."""
        serialized_articles = [cls._serialize_article(a) for a in articles]

        big_picture = None
        if synthesis_report:
            big_picture = cls._serialize_synthesis(synthesis_report)

        trend = None
        if trend_report:
            trend = cls._serialize_trend(trend_report)

        delta = None
        if delta_report:
            delta = {
                "new_topics": delta_report.new_topics,
                "gone_topics": delta_report.gone_topics,
                "rising_topics": delta_report.rising_topics,
                "summary": delta_report.summary,
            }

        return cls(
            date=today,
            articles=serialized_articles,
            meta=meta,
            big_picture=big_picture,
            trend=trend,
            delta=delta,
        )

    @classmethod
    def from_dict(cls, data: dict) -> "DigestRecord":
        """JSON dict에서 DigestRecord를 복원한다."""
        return cls(
            date=data.get("date", ""),
            articles=data.get("articles", []),
            meta=data.get("meta", {}),
            big_picture=data.get("big_picture"),
            trend=data.get("trend"),
            delta=data.get("delta"),
            schema_version=data.get("schema_version", 1),
        )

    @classmethod
    def load(cls, json_path: Path) -> "DigestRecord":
        """JSON 파일에서 DigestRecord를 로드한다."""
        data = json.loads(json_path.read_text(encoding="utf-8"))
        return cls.from_dict(data)

    # ── 직렬화 ────────────────────────────────────────────────────────────────

    def to_dict(self) -> dict:
        """JSON 직렬화용 dict를 반환한다."""
        return {
            "schema_version": self.schema_version,
            "date": self.date,
            "articles": self.articles,
            "meta": self.meta,
            "big_picture": self.big_picture,
            "trend": self.trend,
            "delta": self.delta,
        }

    def save(self, json_path: Path) -> None:
        """JSON 파일로 저장한다."""
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)

    # ── Article 직렬화 ─────────────────────────────────────────────────────────

    @staticmethod
    def _serialize_article(article: Article) -> dict:
        """Article 객체를 viewer 호환 dict로 변환한다."""
        impact_level = article.impact_level or ""
        ic = _impact_class(impact_level) if impact_level else "green"
        published_iso = article.published.isoformat() if article.published else ""
        return {
            "title": article.title,
            "source": article.source,
            "link": article.link,
            "published": published_iso,
            "summary": article.ai_summary or article.summary or "",
            "relevance": article.relevance_score if article.relevance_score is not None else 0.0,
            "priority": article.priority,
            "impact_level": impact_level,
            "impact_class": ic,
            "action": article.action or "",
            "significance": article.significance or "",
            "key_points": article.key_points or [],
            # 마크다운에서 버려지던 필드 — JSON에서는 보존
            "relevance_reason": article.relevance_reason or "",
            "score": article.score,
            # 카테고리 / TL;DR
            "category": article.category or "",
            "tldr": article.tldr or "",
            # Phase B 확장 필드
            "source_type": _classify_source(article.source),
            "freshness": _relative_time(published_iso),
            "impact_score": _impact_score(ic),
            # Phase 0: Quality Gate
            "quality_score": article.quality_score,
            "quality_flags": article.quality_flags or [],
            # Phase 1: Deep Dive
            "deep_dive": article.deep_dive,
            # Phase 2: Cross-Source Verification
            "confidence": article.confidence,
            "corroborating_sources": article.corroborating_sources or [],
            # Phase 3: Analyst Team
            "analyst_opinions": article.analyst_opinions or [],
        }

    # ── SynthesisReport 직렬화 ────────────────────────────────────────────────

    @staticmethod
    def _serialize_synthesis(report: SynthesisReport) -> dict:
        """SynthesisReport를 viewer 호환 dict로 변환한다."""
        themes = []
        for theme in report.themes:
            refs = " ".join(f"#{i}" for i in theme.article_indices) if theme.article_indices else ""
            themes.append({
                "title": theme.title,
                "description": theme.description,
                "article_indices": theme.article_indices,
                "refs": refs,
            })
        return {
            "one_liner": report.one_liner,
            "themes": themes,
            "tension": report.tension or "",
            "highlight_indices": report.highlight_indices,
        }

    # ── Raw 데이터 저장 ──────────────────────────────────────────────────────

    @staticmethod
    def save_raw(
        raw_path: Path,
        today: str,
        articles: List[Article],
        rejected: Optional[List[Article]] = None,
    ) -> None:
        """원본 수집 데이터를 별도 JSON으로 저장한다.

        Gemini 처리 후 버려지는 original summary/content를 보존하여
        요약 검증, 프롬프트 개선, URL 소멸 대비에 활용한다.
        """
        raw_path.parent.mkdir(parents=True, exist_ok=True)

        raw_articles = []
        for a in articles:
            # SummarizerAgent와 동일한 로직으로 gemini_input 재현
            raw = a.content if len(a.content) > len(a.summary) else a.summary
            gemini_input = raw[:1500] if raw else ""

            raw_articles.append({
                "link": a.link,
                "title": a.title,
                "source": a.source,
                "published": a.published.isoformat() if a.published else "",
                "original_summary": a.summary,
                "original_content": a.content,
                "gemini_input_text": gemini_input,
                "score": a.score,
            })

        rejected_list = []
        for a in (rejected or []):
            rejected_list.append({
                "link": a.link,
                "title": a.title,
                "source": a.source,
                "relevance_score": a.relevance_score,
                "relevance_reason": a.relevance_reason or "",
            })

        data = {
            "schema_version": _SCHEMA_VERSION,
            "date": today,
            "articles": raw_articles,
            "filtered_out_count": len(rejected_list),
            "filtered_out": rejected_list,
        }

        with open(raw_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        logger.info(
            "Raw 데이터 저장: %s (%d개 기사, %d개 탈락)",
            raw_path, len(raw_articles), len(rejected_list),
        )

    # ── TrendReport 직렬화 ────────────────────────────────────────────────────

    @staticmethod
    def _serialize_trend(report: TrendReport) -> dict:
        """TrendReport를 viewer 호환 dict로 변환한다."""
        return {
            "summary": report.summary,
            "rising": report.rising,
            "sustained": report.sustained,
            "keywords": report.keywords,
        }
