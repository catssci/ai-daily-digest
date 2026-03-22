"""피드 품질을 추적하고 수집 최적화를 제안하는 Agent."""
import json
import logging
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Optional

from src.models.article import Article

logger = logging.getLogger(__name__)


class AdaptiveCollector:
    """피드별 품질 메트릭을 추적하고 수집 최적화를 제안한다."""

    def __init__(self, config: dict) -> None:
        self.config = config
        ac_config = config.get("adaptive_collection", {})
        self.enabled: bool = ac_config.get("enabled", False)
        self.min_pass_rate: float = ac_config.get("min_pass_rate", 0.1)
        self.evaluation_days: int = ac_config.get("evaluation_days", 30)
        self.data_path = Path(ac_config.get("data_path", "data/feed_metrics.json"))

    def update_metrics(self, articles: List[Article], rejected: List[Article]) -> None:
        """오늘 수집/필터링 결과로 피드 메트릭을 업데이트한다."""
        if not self.enabled:
            return

        data = self._load()
        today = date.today().isoformat()

        # 통과/탈락 기사를 소스별로 집계
        source_passed: Dict[str, int] = {}
        source_rejected: Dict[str, int] = {}

        for a in articles:
            source_passed[a.source] = source_passed.get(a.source, 0) + 1
        for a in rejected:
            source_rejected[a.source] = source_rejected.get(a.source, 0) + 1

        all_sources = set(list(source_passed.keys()) + list(source_rejected.keys()))
        for source in all_sources:
            if source not in data:
                data[source] = {"daily": {}}
            data[source]["daily"][today] = {
                "passed": source_passed.get(source, 0),
                "rejected": source_rejected.get(source, 0),
            }

        self._prune(data)
        self._save(data)
        logger.info("피드 메트릭 업데이트: %d개 소스", len(all_sources))

    def evaluate_feeds(self) -> Dict[str, dict]:
        """피드별 품질을 평가하고 조치를 제안한다."""
        if not self.enabled:
            return {}

        data = self._load()
        evaluations: Dict[str, dict] = {}

        for source, info in data.items():
            daily = info.get("daily", {})
            if not daily:
                continue

            total_passed = sum(d.get("passed", 0) for d in daily.values())
            total_rejected = sum(d.get("rejected", 0) for d in daily.values())
            total = total_passed + total_rejected

            if total == 0:
                continue

            pass_rate = total_passed / total
            days_tracked = len(daily)

            suggestion = "유지"
            if pass_rate < self.min_pass_rate and days_tracked >= 7:
                suggestion = "비활성화 검토"
            elif pass_rate < 0.3 and days_tracked >= 14:
                suggestion = "빈도 감소 검토"

            evaluations[source] = {
                "pass_rate": round(pass_rate, 3),
                "total_articles": total,
                "days_tracked": days_tracked,
                "suggestion": suggestion,
            }

        low_quality = {k: v for k, v in evaluations.items() if v["suggestion"] != "유지"}
        if low_quality:
            logger.warning(
                "저품질 피드 감지: %s",
                ", ".join(f"{k} ({v['pass_rate']:.1%})" for k, v in low_quality.items()),
            )

        return evaluations

    def _load(self) -> dict:
        if self.data_path.exists():
            try:
                return json.loads(self.data_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {}

    def _save(self, data: dict) -> None:
        self.data_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.data_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _prune(self, data: dict) -> None:
        cutoff = (date.today() - timedelta(days=self.evaluation_days)).isoformat()
        for source in data:
            daily = data[source].get("daily", {})
            old = [k for k in daily if k < cutoff]
            for k in old:
                del daily[k]
