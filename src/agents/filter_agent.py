import logging
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import Dict, List

from src.agents.base import BaseAgent, run_parallel
from src.agents.gemini_utils import GeminiClient
from src.models.article import Article

logger = logging.getLogger(__name__)


class FilterAgent(BaseAgent):
    """기사의 관련성을 평가하고 필터링하는 Agent."""

    def __init__(self, config: dict) -> None:
        super().__init__(config)
        filtering = config.get("filtering", {})
        self.relevance_threshold: float = filtering.get("relevance_threshold", 0.6)
        self.max_articles: int = filtering.get("max_articles", 15)
        self.pre_filter_limit: int = filtering.get("pre_filter_limit", 50)
        self.source_cap: int = filtering.get("source_cap", 3)
        self.priority_weights: Dict[str, float] = filtering.get(
            "priority_weights", {"high": 1.0, "medium": 0.7, "low": 0.4}
        )
        self.hn_score_max: float = float(filtering.get("hn_score_max", 500))
        self.recency_window_hours: float = float(filtering.get("recency_window_hours", 168))
        self.max_workers: int = config.get("gemini", {}).get("max_workers", 5)
        model = config.get("gemini", {}).get("models", {}).get("filter")
        self.client = GeminiClient(config, model_override=model)
        self.rejected: List[Article] = []  # 필터링 탈락 기사 (raw 저장용)

    def run(self, articles: List[Article]) -> List[Article]:
        """기사를 평가, 필터링, 중복 제거, 정렬한다."""
        candidates = self._pre_filter(articles)
        logger.info("FilterAgent 시작: %d개 → pre-filter %d개 → 병렬 평가 (workers=%d)",
                    len(articles), len(candidates), self.max_workers)

        evaluated = self._evaluate_all(candidates)
        passed = [a for a in evaluated if (a.relevance_score or 0) >= self.relevance_threshold]
        self.rejected = [a for a in evaluated if (a.relevance_score or 0) < self.relevance_threshold]
        logger.info("관련성 필터링 후: %d개 통과, %d개 탈락", len(passed), len(self.rejected))

        unique = self._remove_duplicates(passed)
        logger.info("중복 제거 후: %d개 기사", len(unique))

        sorted_all = self._sort_articles(unique)
        result = self._apply_source_cap(sorted_all)
        logger.info("최종 선택: %d개 기사 (소스 cap=%d)", len(result), self.source_cap)
        return result

    def _pre_filter(self, articles: List[Article]) -> List[Article]:
        """priority + score + 최신성 기준으로 상위 pre_filter_limit개를 선별한다."""
        now = datetime.now(timezone.utc)
        window = self.recency_window_hours

        def pre_key(a: Article) -> float:
            pw = self.priority_weights.get(a.priority, 0.4)
            score = min((a.score or 0) / self.hn_score_max, 1.0)
            age_hours = (now - a.published).total_seconds() / 3600 if a.published else window
            recency = max(0.0, 1.0 - age_hours / window)
            return pw * 0.4 + score * 0.3 + recency * 0.3

        sorted_articles = sorted(articles, key=pre_key, reverse=True)
        return sorted_articles[:self.pre_filter_limit]

    def _evaluate_all(self, articles: List[Article]) -> List[Article]:
        """run_parallel로 관련성 평가를 병렬 실행한다."""
        def on_error(article: Article, e: Exception) -> Article:
            logger.error("관련성 평가 예외: %s - %s", article.title, e)
            article.relevance_score = 0.5
            article.relevance_reason = "평가 중 예외 발생"
            return article

        return run_parallel(self._evaluate_relevance, articles, self.max_workers, on_error)

    def _evaluate_relevance(self, article: Article) -> Article:
        """Gemini API로 기사의 관련성을 평가한다."""
        prompt = (
            "당신은 AI/LLM 기술 동향을 분석하는 전문가입니다.\n"
            "다음 기사의 AI/LLM 관련성을 평가해주세요.\n\n"
            f"제목: {article.title}\n"
            f"출처: {article.source}\n"
            f"요약: {article.summary[:200]}\n\n"
            '반드시 아래 JSON 형식으로만 응답하세요. 다른 텍스트를 포함하지 마세요.\n'
            '{"relevance_score": 0.0~1.0, "reason": "판단 이유"}\n\n'
            "평가 기준:\n"
            "- 0.9~1.0: AI/LLM 핵심 주제 (새 모델 발표, 주요 업데이트, 핵심 기술 논문)\n"
            "- 0.7~0.8: AI/ML 관련 기술 (학습 기법, 인프라, 도구, 프레임워크)\n"
            "- 0.5~0.6: 간접적 관련 (데이터 엔지니어링, 클라우드, 일반 소프트웨어)\n"
            "- 0.0~0.4: AI와 무관한 주제"
        )
        try:
            result = self.client.generate_json(prompt, required_keys=["relevance_score"])
            article.relevance_score = float(result.get("relevance_score", 0.0))
            article.relevance_reason = result.get("reason", "")
        except Exception as e:
            logger.error("관련성 평가 실패: %s - %s", article.title, e)
            article.relevance_score = 0.5
            article.relevance_reason = "API 호출 실패로 기본값 사용"
        return article

    def _remove_duplicates(self, articles: List[Article]) -> List[Article]:
        """제목 유사도 0.8 이상인 중복 기사를 제거한다."""
        kept: dict[int, Article] = {}
        for article in articles:
            dup_idx = None
            for idx, existing in kept.items():
                ratio = SequenceMatcher(
                    None,
                    article.title.lower(),
                    existing.title.lower(),
                ).ratio()
                if ratio >= 0.8:
                    dup_idx = idx
                    break
            if dup_idx is None:
                kept[len(kept)] = article
            elif (article.relevance_score or 0) > (kept[dup_idx].relevance_score or 0):
                kept[dup_idx] = article
        return list(kept.values())

    @staticmethod
    def _normalize_source(source: str) -> str:
        """소스 그룹을 정규화한다. 'arXiv (cs.CL)' → 'arXiv'."""
        return source.split(" (")[0]

    def _apply_source_cap(self, articles: List[Article]) -> List[Article]:
        """소스별 최대 source_cap개로 제한하여 다양성을 보장한다."""
        source_count: Dict[str, int] = {}
        result: List[Article] = []
        for a in articles:
            key = self._normalize_source(a.source)
            count = source_count.get(key, 0)
            if count < self.source_cap:
                result.append(a)
                source_count[key] = count + 1
            if len(result) >= self.max_articles:
                break
        return result

    def _sort_articles(self, articles: List[Article]) -> List[Article]:
        """priority_weight * 0.4 + relevance_score * 0.6 기준 내림차순 정렬."""
        def sort_key(a: Article) -> float:
            pw = self.priority_weights.get(a.priority, 0.4)
            rs = a.relevance_score or 0.0
            return pw * 0.4 + rs * 0.6

        return sorted(articles, key=sort_key, reverse=True)
