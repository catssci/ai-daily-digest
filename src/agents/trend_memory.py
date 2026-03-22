import json
import logging
import re
from datetime import date, timedelta
from pathlib import Path
from typing import List

from src.models.article import Article

logger = logging.getLogger(__name__)


class TrendMemory:
    """JSON 파일 기반 키워드 시계열 저장 및 트렌드 감지."""

    _AI_TERMS = {
        "llm", "gpt", "claude", "gemini", "rag", "transformer", "openai",
        "anthropic", "fine-tuning", "embedding", "multimodal", "agent",
        "langchain", "diffusion", "rlhf", "mcp", "reasoning", "benchmark",
    }

    def __init__(self, config: dict) -> None:
        self.config = config
        tm_config = config.get("trend_memory", {})
        self.enabled: bool = tm_config.get("enabled", True)
        self.data_path = Path(tm_config.get("data_path", "data/trends.json"))
        self.short_window: int = tm_config.get("short_window_days", 7)
        self.long_window: int = tm_config.get("long_window_days", 30)
        self.ema_alpha: float = tm_config.get("ema_alpha", 0.3)

    def update(self, articles: List[Article], today: str) -> None:
        """오늘 기사의 키워드를 시계열에 추가한다."""
        if not self.enabled:
            logger.info("TrendMemory: 비활성화, 업데이트 스킵")
            return

        data = self._load()

        keywords = self._extract_keywords(articles)

        data["daily"][today] = {
            "keywords": keywords,
            "article_count": len(articles),
        }

        self._prune(data)
        data["ema"] = self._compute_ema(data)
        self._save(data)

        logger.info("Trend Memory 업데이트: %s (%d개 키워드)", today, len(keywords))

    def detect_trends(self) -> dict:
        """최근 데이터에서 급상승/하락 키워드를 감지한다."""
        data = self._load()
        daily = data.get("daily", {})

        if len(daily) < 3:
            logger.info("TrendMemory: 데이터 부족 (%d일), 트렌드 감지 스킵", len(daily))
            return {"surging": [], "declining": [], "steady": [], "lifecycle": {}}

        ema_scores = data.get("ema", self._compute_ema(data))
        lifecycle = self._classify_lifecycle(data, ema_scores)

        today = date.today()
        short_freq = self._window_frequency(daily, today, self.short_window)
        long_freq = self._window_frequency(daily, today, self.long_window)

        surging: List[str] = []
        declining: List[str] = []
        steady: List[str] = []

        all_keywords = set(list(short_freq.keys()) + list(long_freq.keys()))

        if ema_scores:
            max_ema = max(ema_scores.values()) if ema_scores else 1.0
            top20_threshold = max_ema * 0.8
        else:
            top20_threshold = 0.0

        for kw in all_keywords:
            ema = ema_scores.get(kw, 0.0)
            sf = short_freq.get(kw, 0)
            lf = long_freq.get(kw, 0)

            if ema >= top20_threshold and sf > 0:
                surging.append(kw)
            elif lf > 0 and sf > 0 and sf / max(lf, 0.01) <= 0.5:
                declining.append(kw)
            elif sf > 0 and lf > 0:
                steady.append(kw)

        result = {
            "surging": sorted(surging)[:10],
            "declining": sorted(declining)[:10],
            "steady": sorted(steady)[:10],
            "lifecycle": lifecycle,
        }

        logger.info(
            "트렌드 감지 완료: 급상승=%d개, 하락=%d개, 지속=%d개, 라이프사이클=%d개",
            len(result["surging"]), len(result["declining"]),
            len(result["steady"]), len(result["lifecycle"]),
        )
        return result

    def _compute_ema(self, data: dict) -> dict:
        """날짜 순서대로 각 키워드의 EMA를 계산한다."""
        daily = data.get("daily", {})
        sorted_dates = sorted(daily.keys())

        ema: dict[str, float] = {}
        alpha = self.ema_alpha

        for d in sorted_dates:
            day_keywords = daily[d].get("keywords", {})
            seen_today = set(day_keywords.keys())

            for kw, freq in day_keywords.items():
                prev = ema.get(kw, 0.0)
                ema[kw] = alpha * freq + (1 - alpha) * prev

            for kw in set(ema.keys()) - seen_today:
                ema[kw] = (1 - alpha) * ema[kw]

        return ema

    def _classify_lifecycle(self, data: dict, ema_scores: dict) -> dict:
        """EMA 기반으로 각 키워드의 라이프사이클 상태를 분류한다."""
        daily = data.get("daily", {})
        sorted_dates = sorted(daily.keys())

        keyword_days: dict[str, list] = {}
        for d in sorted_dates:
            for kw in daily[d].get("keywords", {}).keys():
                keyword_days.setdefault(kw, []).append(d)

        if ema_scores:
            max_ema = max(ema_scores.values())
            top20_threshold = max_ema * 0.8
        else:
            top20_threshold = 0.0

        ema_history = self._compute_ema_history(data)

        result: dict[str, dict] = {}

        for kw, ema in ema_scores.items():
            appearances = len(keyword_days.get(kw, []))
            history = ema_history.get(kw, [])

            momentum = self._compute_momentum(history)

            state = self._determine_state(
                kw=kw,
                ema=ema,
                momentum=momentum,
                appearances=appearances,
                history=history,
                top20_threshold=top20_threshold,
            )

            result[kw] = {"state": state, "ema": round(ema, 4), "momentum": round(momentum, 4)}

        return result

    def _compute_ema_history(self, data: dict) -> dict:
        """날짜별 EMA 값 이력을 키워드별로 반환한다."""
        daily = data.get("daily", {})
        sorted_dates = sorted(daily.keys())
        alpha = self.ema_alpha

        running_ema: dict[str, float] = {}
        history: dict[str, list] = {}

        for d in sorted_dates:
            day_keywords = daily[d].get("keywords", {})
            seen_today = set(day_keywords.keys())

            for kw, freq in day_keywords.items():
                prev = running_ema.get(kw, 0.0)
                running_ema[kw] = alpha * freq + (1 - alpha) * prev

            for kw in set(running_ema.keys()) - seen_today:
                running_ema[kw] = (1 - alpha) * running_ema[kw]

            for kw, val in running_ema.items():
                history.setdefault(kw, []).append(val)

        return history

    def _compute_momentum(self, history: list) -> float:
        """최근 3일 EMA 변화율을 모멘텀으로 반환한다."""
        if len(history) < 2:
            return 0.0
        recent = history[-3:] if len(history) >= 3 else history
        if recent[0] == 0.0:
            return 0.0
        return (recent[-1] - recent[0]) / recent[0]

    def _determine_state(
        self,
        kw: str,
        ema: float,
        momentum: float,
        appearances: int,
        history: list,
        top20_threshold: float,
    ) -> str:
        """단일 키워드의 라이프사이클 상태를 결정한다."""
        if ema < 0.1 and len(history) >= 3 and all(v < 0.1 for v in history[-3:]):
            return "DORMANT"

        peak = max(history) if history else ema
        declining_from_peak = (peak > 0 and (peak - ema) / peak > 0.3
                               and ema < top20_threshold)

        if declining_from_peak:
            return "DECLINING"

        if ema >= top20_threshold and appearances >= 3:
            return "TRENDING"

        if momentum > 0.5 and appearances < 5:
            return "EMERGING"

        return "STEADY"

    def _extract_keywords(self, articles: List[Article]) -> dict:
        """기사에서 키워드를 추출한다."""
        keywords: dict[str, int] = {}

        for a in articles:
            words = re.findall(r'[A-Za-z][A-Za-z0-9.-]{2,}', a.title)
            for w in words:
                w_lower = w.lower()
                keywords[w_lower] = keywords.get(w_lower, 0) + 1

            for kp in (a.key_points or []):
                words = re.findall(r'[A-Za-z][A-Za-z0-9.-]{2,}', kp)
                for w in words:
                    w_lower = w.lower()
                    keywords[w_lower] = keywords.get(w_lower, 0) + 1

        return {
            kw: count
            for kw, count in keywords.items()
            if count >= 2 or kw in self._AI_TERMS
        }

    def _window_frequency(self, daily: dict, today: date, window_days: int) -> dict:
        """특정 윈도우 내 키워드 평균 빈도를 계산한다."""
        freq: dict[str, float] = {}
        count = 0

        for days_back in range(window_days):
            d = (today - timedelta(days=days_back)).isoformat()
            if d in daily:
                count += 1
                for kw, n in daily[d].get("keywords", {}).items():
                    freq[kw] = freq.get(kw, 0) + n

        if count > 0:
            for kw in freq:
                freq[kw] /= count

        return freq

    def _load(self) -> dict:
        """저장된 시계열 데이터를 로드한다. 파일 없거나 손상 시 빈 구조 반환."""
        if self.data_path.exists():
            try:
                return json.loads(self.data_path.read_text(encoding="utf-8"))
            except Exception as e:
                logger.warning("Trend Memory 파일 로드 실패, 초기화: %s", e)
        return {"daily": {}}

    def _save(self, data: dict) -> None:
        """시계열 데이터를 JSON 파일에 저장한다."""
        self.data_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.data_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _prune(self, data: dict) -> None:
        """long_window보다 오래된 데이터를 삭제한다."""
        cutoff = (date.today() - timedelta(days=self.long_window)).isoformat()
        daily = data.get("daily", {})
        old_keys = [k for k in daily if k < cutoff]
        for k in old_keys:
            del daily[k]
        if old_keys:
            logger.info("Trend Memory 정리: %d개 오래된 항목 삭제", len(old_keys))
