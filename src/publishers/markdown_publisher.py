import logging
import os
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from src.models.article import Article
from src.models.digest_record import DigestRecord
from src.models.reports import DeltaReport, SynthesisReport, TrendReport

logger = logging.getLogger(__name__)


class MarkdownPublisher:
    """기사를 마크다운 파일로 출력하는 퍼블리셔."""

    def __init__(self, config: dict) -> None:
        output_config = config.get("output", {})
        self.directory: str = output_config.get("directory", "digests")
        self.filename_format: str = output_config.get("filename_format", "{date}.md")
        self.json_filename_format: str = output_config.get("json_filename_format", "{date}.json")

    def publish(
        self,
        articles: List[Article],
        meta: Dict | None = None,
        synthesis_report: Optional[SynthesisReport] = None,
        trend_report: Optional[TrendReport] = None,
        delta_report: Optional[DeltaReport] = None,
    ) -> str:
        """기사 리스트를 마크다운 파일로 저장하고 파일 경로를 반환한다."""
        today = date.today().isoformat()
        filename = self.filename_format.format(date=today)
        filepath = os.path.join(self.directory, filename)

        os.makedirs(self.directory, exist_ok=True)

        content = self._build_content(articles, today, meta or {}, synthesis_report, trend_report, delta_report)

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)

        # JSON 정본 저장
        json_filename = self.json_filename_format.format(date=today)
        json_filepath = os.path.join(self.directory, json_filename)
        record = DigestRecord.from_pipeline(
            today, articles, meta or {}, synthesis_report, trend_report, delta_report,
        )
        record.save(Path(json_filepath))
        logger.info("JSON 정본 저장: %s", json_filepath)

        logger.info("다이제스트 파일 생성: %s (%d개 기사)", filepath, len(articles))
        return filepath

    def _build_content(
        self,
        articles: List[Article],
        today: str,
        meta: Dict,
        synthesis_report: Optional[SynthesisReport],
        trend_report: Optional[TrendReport],
        delta_report: Optional[DeltaReport] = None,
    ) -> str:
        """마크다운 전체 내용을 생성한다."""
        lines = [
            f"# AI Daily Digest - {today}",
            "",
            "> AI/LLM 기술 동향 자동 요약 리포트",
            "",
            "---",
            "",
        ]

        if synthesis_report:
            lines.append(self._format_synthesis(synthesis_report))

        if trend_report:
            lines.append(self._format_trend(trend_report))

        if delta_report:
            lines.append(self._format_delta(delta_report))

        lines.append(f"## 📰 오늘의 기사 ({len(articles)}건)")
        lines.append("")

        for idx, article in enumerate(articles, start=1):
            lines.append(self._format_article(article, idx))

        lines.append(self._format_meta(articles, meta))

        return "\n".join(lines)

    def _format_synthesis(self, report: SynthesisReport) -> str:
        """Big Picture 섹션을 마크다운으로 변환한다."""
        lines = [
            "## 🔭 오늘의 Big Picture",
            "",
            f"**{report.one_liner}**",
            "",
        ]

        if report.themes:
            lines.append("### 주요 테마")
            lines.append("")
            for theme in report.themes:
                indices_str = " ".join(f"#{i}" for i in theme.article_indices) if theme.article_indices else ""
                ref = f" · 관련 기사: {indices_str}" if indices_str else ""
                lines.append(f"**{theme.title}**{ref}")
                lines.append("")
                lines.append(theme.description)
                lines.append("")

        if report.tension:
            lines.append(f"> ⚡ **주목할 구도**: {report.tension}")
            lines.append("")

        lines.append("---")
        lines.append("")
        return "\n".join(lines)

    def _format_trend(self, report: TrendReport) -> str:
        """트렌드 섹션을 마크다운으로 변환한다."""
        lines = [
            "## 📈 이번 주 트렌드",
            "",
        ]

        if report.summary:
            lines.append(report.summary)
            lines.append("")

        rows = []
        if report.rising:
            rows.append(f"| 🆕 부상 | {', '.join(report.rising)} |")
        if report.sustained:
            rows.append(f"| 🔄 지속 | {', '.join(report.sustained)} |")
        if report.keywords:
            rows.append(f"| 🔑 핵심 키워드 | {' · '.join(report.keywords)} |")

        if rows:
            lines.append("| 구분 | 내용 |")
            lines.append("|------|------|")
            lines.extend(rows)
            lines.append("")

        lines.append("---")
        lines.append("")
        return "\n".join(lines)

    def _format_delta(self, report: DeltaReport) -> str:
        """어제 대비 변화 섹션을 마크다운으로 변환한다."""
        lines = [
            "## 🔄 어제 대비 변화",
            "",
        ]

        if report.summary:
            lines.append(report.summary)
            lines.append("")

        rows = []
        if report.new_topics:
            rows.append(f"| 🆕 새로 등장 | {', '.join(report.new_topics)} |")
        if report.gone_topics:
            rows.append(f"| 📉 사라짐 | {', '.join(report.gone_topics)} |")
        if report.rising_topics:
            rows.append(f"| 📈 급상승 | {', '.join(report.rising_topics)} |")

        if rows:
            lines.append("| 구분 | 내용 |")
            lines.append("|------|------|")
            lines.extend(rows)
            lines.append("")

        lines.append("---")
        lines.append("")
        return "\n".join(lines)

    def _format_article(self, article: Article, index: int) -> str:
        """단일 기사를 마크다운 형식으로 변환한다."""
        relevance = f"{article.relevance_score:.2f}" if article.relevance_score is not None else "N/A"
        published = article.published.strftime("%m/%d %H:%M")
        summary = article.ai_summary or article.summary or ""

        lines = [
            f"### {index}. {article.title}",
            "",
        ]

        # 임팩트 레벨 + 행동 지침
        if article.impact_level or article.action:
            impact = article.impact_level or ""
            action = article.action or ""
            if impact and action:
                lines.append(f"{impact} | {action}")
            elif impact:
                lines.append(impact)
            lines.append("")

        lines.append(
            f"**출처**: {article.source} | **관련도**: {relevance} | **우선순위**: {article.priority} | **발행**: {published}"
        )
        lines.append("")
        lines.append(summary)
        lines.append("")

        if article.significance:
            lines.append(f"> 💡 **시사점**: {article.significance}")
            lines.append("")

        if article.key_points:
            lines.append("**핵심 포인트:**")
            for point in article.key_points:
                lines.append(f"- {point}")
            lines.append("")

        # 교차 검증 신뢰도
        if article.confidence:
            badge = {"confirmed": "✅ 교차 확인됨", "conflicting": "⚠️ 정보 불일치", "single_source": "📌 단일 소스"}.get(article.confidence, "")
            if badge:
                corr = ", ".join(article.corroborating_sources) if article.corroborating_sources else ""
                lines.append(f"**신뢰도**: {badge}" + (f" ({corr})" if corr else ""))
                lines.append("")

        # Deep Dive 심층 분석
        if article.deep_dive:
            dd = article.deep_dive
            lines.append("#### 🔍 Deep Dive 심층 분석")
            lines.append("")
            if dd.get("background"):
                lines.append(f"**배경**: {dd['background']}")
                lines.append("")
            if dd.get("innovation"):
                lines.append(f"**핵심 혁신**: {dd['innovation']}")
                lines.append("")
            if dd.get("practical_impact"):
                lines.append(f"**실무 영향**: {dd['practical_impact']}")
                lines.append("")
            if dd.get("related_context"):
                lines.append(f"**관련 컨텍스트**: {dd['related_context']}")
                lines.append("")
            if dd.get("risk_or_limitation"):
                lines.append(f"**주의점**: {dd['risk_or_limitation']}")
                lines.append("")

        # Analyst Team 다관점 분석
        if hasattr(article, 'analyst_opinions') and article.analyst_opinions:
            lines.append("#### 🎯 다관점 분석")
            lines.append("")
            for opinion in article.analyst_opinions:
                persona = opinion.get("persona", "")
                perspective = opinion.get("perspective", "")
                if persona and perspective:
                    lines.append(f"- **{persona}**: {perspective}")
            lines.append("")

        lines.append(f"[원문 링크]({article.link})")
        lines.append("")
        lines.append("---")
        lines.append("")

        return "\n".join(lines)

    def _format_meta(self, articles: List[Article], meta: Dict) -> str:
        """수집 메타데이터 섹션을 생성한다."""
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        source_counts = Counter(a.source for a in articles)
        source_dist = " | ".join(f"{src} {cnt}건" for src, cnt in source_counts.most_common())

        # 임팩트 레벨 분포
        impact_counts: Dict[str, int] = {}
        for a in articles:
            key = (a.impact_level or "🟢 참고").split()[0]
            impact_counts[key] = impact_counts.get(key, 0) + 1
        impact_dist = " | ".join(f"{k} {v}건" for k, v in impact_counts.items())

        lines = [
            "## 📊 수집 메타데이터",
            "",
            "| 항목 | 값 |",
            "|---|---|",
            f"| 실행 시각 | {now} |",
            f"| RSS 수집 | {meta.get('rss_count', '-')}개 ({meta.get('rss_sources', '-')}개 소스) |",
            f"| HN 수집 | {meta.get('hn_count', '-')}개 |",
            f"| arXiv 수집 | {meta.get('arxiv_count', '-')}개 |",
            f"| cross-day 중복 제거 | {meta.get('seen_removed', 0)}개 |",
            f"| 관련성 필터 통과 | {len(articles)}개 / {meta.get('total_collected', '-')}개 |",
            f"| 임팩트 분포 | {impact_dist} |",
            f"| 소스 분포 | {source_dist} |",
            "",
        ]

        if meta.get("failed_feeds"):
            lines.append("**수집 실패 소스:**")
            for feed in meta["failed_feeds"]:
                lines.append(f"- {feed}")
            lines.append("")

        return "\n".join(lines)
