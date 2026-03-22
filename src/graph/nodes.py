"""기존 Agent를 LangGraph node 함수로 래핑한다.

각 node는 DigestState를 받아 부분 업데이트 dict를 반환한다.
LangGraph가 이를 merge하여 전체 상태를 관리한다.
"""
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date as date_cls
from pathlib import Path

from src.agents.delta_analyzer import DeltaAnalyzer
from src.agents.filter_agent import FilterAgent
from src.agents.summarizer_agent import SummarizerAgent
from src.agents.synthesis_agent import CrossArticleSynthesisAgent
from src.agents.trend_agent import TrendDetectionAgent
from src.agents.quality_gate import QualityGate
from src.agents.deep_dive_agent import DeepDiveAgent
from src.agents.verification_agent import VerificationAgent
from src.agents.trend_memory import TrendMemory
from src.agents.analyst_team import AnalystTeam
from src.agents.adaptive_collector import AdaptiveCollector
from src.agents.personalization import PersonalizationAgent
from src.collectors.arxiv_collector import ArxivCollector
from src.collectors.hn_collector import HNCollector
from src.collectors.reddit_collector import RedditCollector
from src.collectors.rss_collector import RSSCollector
from src.models.article import Article
from src.models.reports import DeltaReport, SynthesisReport, Theme, TrendReport
from src.models.digest_record import DigestRecord
from src.publishers.markdown_publisher import MarkdownPublisher
from src.publishers.notifier import notify_high_impact
from src.publishers.seen_tracker import filter_seen, mark_seen

logger = logging.getLogger(__name__)


# ── 헬퍼: Article ↔ dict 변환 ────────────────────────────────────────────────

def _articles_to_dicts(articles: list[Article]) -> list[dict]:
    """Article 리스트를 state 저장용 dict 리스트로 변환."""
    result = []
    for a in articles:
        d = {
            "source": a.source, "title": a.title, "link": a.link,
            "published": a.published.isoformat() if a.published else "",
            "summary": a.summary, "content": a.content,
            "score": a.score, "priority": a.priority,
            "relevance_score": a.relevance_score,
            "relevance_reason": a.relevance_reason,
            "ai_summary": a.ai_summary, "significance": a.significance,
            "key_points": a.key_points or [],
            "impact_level": a.impact_level, "action": a.action,
            "category": a.category, "tldr": a.tldr,
            "quality_score": a.quality_score,
            "quality_flags": a.quality_flags or [],
            "deep_dive": a.deep_dive,
            "confidence": a.confidence,
            "corroborating_sources": a.corroborating_sources or [],
            "analyst_opinions": a.analyst_opinions or [],
        }
        result.append(d)
    return result


def _dicts_to_articles(dicts: list[dict]) -> list[Article]:
    """dict 리스트를 Article 리스트로 복원."""
    from datetime import datetime, timezone
    articles = []
    for d in dicts:
        pub = d.get("published", "")
        if pub:
            try:
                pub_dt = datetime.fromisoformat(pub)
            except ValueError:
                pub_dt = datetime.now(timezone.utc)
        else:
            pub_dt = datetime.now(timezone.utc)

        a = Article(
            source=d.get("source", ""),
            title=d.get("title", ""),
            link=d.get("link", ""),
            published=pub_dt,
            summary=d.get("summary", ""),
            content=d.get("content", ""),
            score=d.get("score"),
            priority=d.get("priority", "medium"),
            relevance_score=d.get("relevance_score"),
            relevance_reason=d.get("relevance_reason"),
            ai_summary=d.get("ai_summary"),
            significance=d.get("significance"),
            key_points=d.get("key_points", []),
            impact_level=d.get("impact_level"),
            action=d.get("action"),
            category=d.get("category"),
            tldr=d.get("tldr"),
            quality_score=d.get("quality_score"),
            quality_flags=d.get("quality_flags", []),
            deep_dive=d.get("deep_dive"),
            confidence=d.get("confidence"),
            corroborating_sources=d.get("corroborating_sources", []),
            analyst_opinions=d.get("analyst_opinions", []),
        )
        articles.append(a)
    return articles


# ── Node 함수들 ──────────────────────────────────────────────────────────────

def collect_node(state: dict) -> dict:
    """수집 노드: RSS, HN, arXiv, Reddit에서 기사를 수집한다."""
    config = state["config"]
    meta = {}

    rss_collector = RSSCollector(config)
    rss_articles = rss_collector.collect()
    meta["rss_count"] = len(rss_articles)
    meta["rss_sources"] = len({a.source for a in rss_articles})
    meta["failed_feeds"] = rss_collector.failed_feeds

    # RSS 피드별 수집 현황 기록
    rss_feed_stats = {}
    for a in rss_articles:
        rss_feed_stats.setdefault(a.source, 0)
        rss_feed_stats[a.source] += 1
    active_feeds = config.get("rss_feeds", [])

    hn_articles = HNCollector(config).collect()
    meta["hn_count"] = len(hn_articles)

    arxiv_articles = ArxivCollector(config).collect()
    meta["arxiv_count"] = len(arxiv_articles)

    reddit_articles = RedditCollector(config).collect()
    meta["reddit_count"] = len(reddit_articles)

    all_articles = rss_articles + hn_articles + arxiv_articles + reddit_articles
    logger.info("수집 완료: 총 %d개 기사", len(all_articles))

    # cross-day 중복 제거
    before = len(all_articles)
    all_articles = filter_seen(all_articles, config)
    meta["seen_removed"] = before - len(all_articles)
    meta["total_collected"] = len(all_articles)

    # ── 수집 상태 리포트 ──────────────────────────────────────────────────
    today = date_cls.today().isoformat()
    health = {
        "date": today,
        "summary": {
            "total_articles": len(all_articles),
            "total_before_dedup": before,
            "seen_removed": before - len(all_articles),
        },
        "sources": {
            "rss": {
                "total_feeds": len(active_feeds),
                "success": len(active_feeds) - len(rss_collector.failed_feeds),
                "failed": len(rss_collector.failed_feeds),
                "failed_list": rss_collector.failed_feeds,
                "articles": len(rss_articles),
                "per_feed": rss_feed_stats,
                "zero_article_feeds": [
                    f["name"] for f in active_feeds
                    if f["name"] not in rss_feed_stats
                    and f["name"] not in rss_collector.failed_feeds
                ],
            },
            "hacker_news": {"articles": len(hn_articles)},
            "arxiv": {"articles": len(arxiv_articles)},
            "reddit": {"articles": len(reddit_articles)},
        },
    }
    meta["health"] = health

    # 상태 리포트 로깅
    rss_info = health["sources"]["rss"]
    _log_collection_health(health)

    # collection_health.json 저장
    health_path = Path(config.get("output", {}).get("directory", "digests")) / "collection_health.json"
    try:
        # 최근 7일 이력 유지
        history = []
        if health_path.exists():
            try:
                history = json.loads(health_path.read_text(encoding="utf-8"))
                if not isinstance(history, list):
                    history = [history]
            except Exception:
                history = []
        history = [h for h in history if h.get("date") != today]
        history.append(health)
        history = history[-7:]
        health_path.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as e:
        logger.warning("collection_health.json 저장 실패: %s", e)

    return {
        "raw_articles": _articles_to_dicts(all_articles),
        "meta": meta,
        "today": today,
    }


def _log_collection_health(health: dict) -> None:
    """수집 상태를 보기 좋은 테이블 형태로 로깅한다."""
    rss = health["sources"]["rss"]
    hn = health["sources"]["hacker_news"]
    arxiv = health["sources"]["arxiv"]
    reddit = health["sources"]["reddit"]
    summary = health["summary"]

    lines = [
        "",
        "┌─────────────────────────────────────────────────────┐",
        "│              📊 수집 상태 리포트                    │",
        "├──────────────┬──────────┬───────────────────────────┤",
        f"│ RSS 피드     │ {rss['success']:>3}/{rss['total_feeds']:<3}OK │ {rss['articles']:>4}개 기사                │",
        f"│ Hacker News  │    OK    │ {hn['articles']:>4}개 기사                │",
        f"│ arXiv        │    OK    │ {arxiv['articles']:>4}개 기사                │",
        f"│ Reddit       │    OK    │ {reddit['articles']:>4}개 기사                │",
        "├──────────────┼──────────┴───────────────────────────┤",
        f"│ 합계         │ {summary['total_before_dedup']:>4}개 수집 → 중복 {summary['seen_removed']}개 제거 → {summary['total_articles']}개 │",
        "└──────────────┴──────────────────────────────────────┘",
    ]

    if rss["failed_list"]:
        lines.append(f"  ❌ 실패 피드: {', '.join(rss['failed_list'])}")
    if rss["zero_article_feeds"]:
        lines.append(f"  ⚠️  0건 피드: {', '.join(rss['zero_article_feeds'])}")

    logger.info("\n".join(lines))


def filter_node(state: dict) -> dict:
    """필터링 노드: 관련성 평가 + 필터링."""
    config = state["config"]
    articles = _dicts_to_articles(state["raw_articles"])

    if not articles:
        return {"filtered": [], "rejected": []}

    agent = FilterAgent(config)
    passed = agent.run(articles)
    rejected = agent.rejected

    logger.info("필터링: %d개 통과, %d개 탈락", len(passed), len(rejected))
    return {
        "filtered": _articles_to_dicts(passed),
        "rejected": _articles_to_dicts(rejected),
    }


def personalize_node(state: dict) -> dict:
    """개인화 노드: 사용자 프로필 기반 점수 조정."""
    config = state["config"]
    if not config.get("personalization", {}).get("enabled", False):
        return {}

    articles = _dicts_to_articles(state["filtered"])
    agent = PersonalizationAgent(config)
    adjusted = agent.adjust_scores(articles)

    return {"filtered": _articles_to_dicts(adjusted)}


def delta_node(state: dict) -> dict:
    """Delta 분석 노드: 어제 digest와 오늘 필터링 기사를 비교한다."""
    config = state["config"]
    if not config.get("phase1", {}).get("delta_enabled", True):
        return {"delta": None}

    filtered = state.get("filtered", [])
    if not filtered:
        return {"delta": None}

    try:
        report = DeltaAnalyzer(config).run(filtered)
        delta_dict = {
            "new_topics": report.new_topics,
            "gone_topics": report.gone_topics,
            "rising_topics": report.rising_topics,
            "summary": report.summary,
        }
        logger.info(
            "Delta 분석 완료: 새로운 주제 %d개, 사라진 주제 %d개, 급상승 %d개",
            len(report.new_topics), len(report.gone_topics), len(report.rising_topics),
        )
        return {"delta": delta_dict}
    except Exception as e:
        logger.error("Delta 분석 실패: %s", e)
        return {"delta": None}


def synthesis_node(state: dict) -> dict:
    """Big Picture + 트렌드 병렬 분석 노드."""
    config = state["config"]
    articles = _dicts_to_articles(state["filtered"])
    phase1_config = config.get("phase1", {})

    synthesis_report = None
    trend_report = None

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = {}
        if phase1_config.get("synthesis_enabled", True):
            futures["synthesis"] = executor.submit(
                CrossArticleSynthesisAgent(config).run, articles
            )
        if phase1_config.get("trend_enabled", True):
            futures["trend"] = executor.submit(
                TrendDetectionAgent(config).run
            )

        for name, future in futures.items():
            try:
                result = future.result()
                if name == "synthesis":
                    synthesis_report = result
                elif name == "trend":
                    trend_report = result
            except Exception as e:
                logger.error("Phase 1 실패 (%s): %s", name, e)

    # 폴백
    if not synthesis_report or not trend_report:
        synthesis_report, trend_report = _phase1_fallback(
            config, synthesis_report, trend_report
        )

    synthesis_dict = None
    if synthesis_report:
        synthesis_dict = {
            "one_liner": synthesis_report.one_liner,
            "themes": [{"title": t.title, "description": t.description,
                        "article_indices": t.article_indices} for t in synthesis_report.themes],
            "tension": synthesis_report.tension,
            "highlight_indices": synthesis_report.highlight_indices,
        }

    trend_dict = None
    if trend_report:
        trend_dict = {
            "summary": trend_report.summary,
            "rising": trend_report.rising,
            "sustained": trend_report.sustained,
            "keywords": trend_report.keywords,
        }

    return {"synthesis": synthesis_dict, "trend": trend_dict}


def summarize_node(state: dict) -> dict:
    """요약 + 임팩트 평가 노드."""
    config = state["config"]

    synthesis_context = None
    s = state.get("synthesis")
    if s:
        one_liner = s.get("one_liner", "")
        themes = s.get("themes", [])
        tension = s.get("tension", "")
        themes_str = ", ".join(
            f"{t['title']} - {t['description']}" for t in themes if t.get("title")
        )
        parts = []
        if one_liner:
            parts.append(f"오늘의 빅 픽처: {one_liner}")
        if themes_str:
            parts.append(f"주요 테마: {themes_str}")
        if tension:
            parts.append(f"주목할 구도: {tension}")
        if parts:
            synthesis_context = "\n".join(parts)

    failed_indices = state.get("qg_failed_indices")
    if failed_indices:
        # QG retry: 실패한 기사만 재요약
        all_dicts = list(state["summarized"])
        all_articles = _dicts_to_articles(all_dicts)
        failed_articles = [all_articles[i] for i in failed_indices if i < len(all_articles)]
        re_summarized = SummarizerAgent(config).run(failed_articles, synthesis_context=synthesis_context)
        for idx, article in zip(failed_indices, re_summarized):
            if idx < len(all_dicts):
                all_dicts[idx] = _articles_to_dicts([article])[0]
        return {"summarized": all_dicts, "qg_failed_indices": []}

    articles = _dicts_to_articles(state["filtered"])
    summarized = SummarizerAgent(config).run(articles, synthesis_context=synthesis_context)
    return {"summarized": _articles_to_dicts(summarized)}


def quality_gate_node(state: dict) -> dict:
    """품질 검증 노드. 실패 기사 인덱스를 기록한다."""
    config = state["config"]
    if not config.get("quality_gate", {}).get("enabled", True):
        return {}

    articles = _dicts_to_articles(state["summarized"])
    agent = QualityGate(config)
    validated = agent.run(articles)

    threshold = config.get("quality_gate", {}).get("consistency_threshold", 0.5)
    failed = [i for i, a in enumerate(validated) if (a.quality_score or 1.0) < threshold]

    return {
        "summarized": _articles_to_dicts(validated),
        "qg_failed_indices": failed,
        "qg_retry_count": state.get("qg_retry_count", 0) + 1,
    }


def deep_dive_node(state: dict) -> dict:
    """Deep Dive 심층 분석 노드. 🔴 기사만 분석."""
    config = state["config"]
    if not config.get("deep_dive", {}).get("enabled", True):
        return {"deep_dive_done": True}

    articles = _dicts_to_articles(state["summarized"])
    result = DeepDiveAgent(config).run(articles)
    return {"summarized": _articles_to_dicts(result), "deep_dive_done": True}


def verification_node(state: dict) -> dict:
    """교차 소스 검증 노드."""
    config = state["config"]
    if not config.get("verification", {}).get("enabled", True):
        return {"verification_done": True}

    articles = _dicts_to_articles(state["summarized"])
    result = VerificationAgent(config).run(articles)
    return {"summarized": _articles_to_dicts(result), "verification_done": True}


def analyst_node(state: dict) -> dict:
    """Analyst Team 다관점 분석 노드."""
    config = state["config"]
    if not config.get("analyst_team", {}).get("enabled", True):
        return {"analyst_done": True}

    articles = _dicts_to_articles(state["summarized"])
    result = AnalystTeam(config).run(articles)
    return {"summarized": _articles_to_dicts(result), "analyst_done": True}


def publish_node(state: dict) -> dict:
    """발행 노드: 마크다운 + JSON 저장, seen 업데이트, 알림."""
    config = state["config"]
    articles = _dicts_to_articles(state["summarized"])
    meta = state.get("meta", {})
    today = state.get("today", date_cls.today().isoformat())

    # SynthesisReport / TrendReport 복원
    synthesis_report = None
    s = state.get("synthesis")
    if s:
        themes = [Theme(title=t["title"], description=t["description"],
                        article_indices=t.get("article_indices", []))
                  for t in s.get("themes", [])]
        synthesis_report = SynthesisReport(
            one_liner=s.get("one_liner", ""),
            themes=themes,
            tension=s.get("tension"),
            highlight_indices=s.get("highlight_indices", []),
        )

    trend_report = None
    tr = state.get("trend")
    if tr:
        trend_report = TrendReport(
            rising=tr.get("rising", []),
            sustained=tr.get("sustained", []),
            keywords=tr.get("keywords", []),
            summary=tr.get("summary", ""),
        )

    delta_report = None
    dr = state.get("delta")
    if dr:
        delta_report = DeltaReport(
            new_topics=dr.get("new_topics", []),
            gone_topics=dr.get("gone_topics", []),
            rising_topics=dr.get("rising_topics", []),
            summary=dr.get("summary", ""),
        )

    # 알림
    notify_high_impact(articles, config)

    # 마크다운 + JSON 발행
    filepath = MarkdownPublisher(config).publish(
        articles, meta,
        synthesis_report=synthesis_report,
        trend_report=trend_report,
        delta_report=delta_report,
    )

    # seen 업데이트
    mark_seen(articles, config)

    # Trend Memory
    if config.get("trend_memory", {}).get("enabled", True):
        TrendMemory(config).update(articles, today)

    # Adaptive Collection 메트릭
    if config.get("adaptive_collection", {}).get("enabled", False):
        rejected = _dicts_to_articles(state.get("rejected", []))
        AdaptiveCollector(config).update_metrics(articles, rejected)

    # Personalization 관심사 업데이트
    if config.get("personalization", {}).get("enabled", False):
        PersonalizationAgent(config).update_interests(articles)

    # Raw 저장
    raw_dir = Path(config.get("output", {}).get("directory", "digests")).parent / "raw"
    raw_path = raw_dir / f"{today}.json"
    rejected = _dicts_to_articles(state.get("rejected", []))
    DigestRecord.save_raw(raw_path, today, articles=articles, rejected=rejected)

    # Gemini 호출 통계 로깅
    from src.agents.gemini_utils import GeminiClient
    GeminiClient.log_metrics()

    logger.info("발행 완료: %s", filepath)
    return {"output_path": filepath}


# ── 조건부 라우팅 함수들 ────────────────────────────────────────────────────────

def should_continue_after_collect(state: dict) -> str:
    """수집 후 기사가 있으면 filter, 없으면 종료."""
    if not state.get("raw_articles"):
        logger.warning("수집된 기사 없음 → 파이프라인 종료")
        return "end"
    return "filter"


def should_continue_after_filter(state: dict) -> str:
    """필터 후 기사가 있으면 계속, 없으면 종료."""
    if not state.get("filtered"):
        logger.warning("필터 통과 기사 없음 → 파이프라인 종료")
        return "end"
    return "continue"


def should_retry_qg(state: dict) -> str:
    """QG 실패 기사가 있고 재시도 횟수가 1회 이하면 재요약."""
    failed = state.get("qg_failed_indices", [])
    retry_count = state.get("qg_retry_count", 0)

    if failed and retry_count <= 1:
        logger.info("QG 재시도: %d개 기사 재요약 (시도 %d/2)", len(failed), retry_count)
        return "retry_summarize"
    return "continue"




# ── 헬퍼 ─────────────────────────────────────────────────────────────────────

def _phase1_fallback(config, synthesis_report, trend_report):
    """Phase 1 실패 시 직전 digest JSON에서 폴백."""
    from datetime import date, timedelta

    digest_dir = Path(config.get("output", {}).get("directory", "digests"))
    for days_back in range(1, 4):
        prev_date = (date.today() - timedelta(days=days_back)).isoformat()
        prev_json = digest_dir / f"{prev_date}.json"
        if not prev_json.exists():
            continue
        try:
            data = json.loads(prev_json.read_text(encoding="utf-8"))
        except Exception:
            continue

        if not synthesis_report and data.get("big_picture"):
            bp = data["big_picture"]
            themes = [Theme(title=t.get("title", ""), description=t.get("description", ""),
                            article_indices=t.get("article_indices", []))
                      for t in bp.get("themes", [])]
            synthesis_report = SynthesisReport(
                one_liner=bp.get("one_liner", ""), themes=themes,
                tension=bp.get("tension"),
                highlight_indices=bp.get("highlight_indices", []),
            )

        if not trend_report and data.get("trend"):
            tr = data["trend"]
            trend_report = TrendReport(
                rising=tr.get("rising", []), sustained=tr.get("sustained", []),
                keywords=tr.get("keywords", []), summary=tr.get("summary", ""),
            )

        if synthesis_report and trend_report:
            break

    return synthesis_report, trend_report
