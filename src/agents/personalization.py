"""사용자 프로필 기반 개인화 Agent."""
import logging
import re
from datetime import date
from pathlib import Path
from typing import List

import yaml

from src.models.article import Article

logger = logging.getLogger(__name__)


class PersonalizationAgent:
    """사용자 관심사 프로필 기반으로 기사 가중치를 조정한다."""

    def __init__(self, config: dict) -> None:
        self.config = config
        pz_config = config.get("personalization", {})
        self.enabled: bool = pz_config.get("enabled", False)
        self.profile_path = Path(pz_config.get("profile_path", "user_profile.yaml"))
        self.profile: dict = self._load_profile()

    def adjust_scores(self, articles: List[Article]) -> List[Article]:
        """사용자 프로필에 따라 관련성 점수를 조정한다."""
        if not self.enabled or not self.profile:
            return articles

        interest_keywords = self.profile.get("interests", {})
        preferred_sources = self.profile.get("preferred_sources", [])
        impact_sensitivity = self.profile.get("impact_sensitivity", "medium")

        boost_factor = {"high": 0.15, "medium": 0.1, "low": 0.05}.get(
            impact_sensitivity, 0.1
        )

        adjusted_count = 0
        for article in articles:
            boost = 0.0

            title_lower = article.title.lower()
            for keyword, value in interest_keywords.items():
                if keyword.lower() in title_lower:
                    if isinstance(value, dict):
                        weight = float(value.get("weight", 0.0))
                    else:
                        weight = float(value)
                    boost += weight * boost_factor
                    break

            if article.source in preferred_sources:
                boost += boost_factor * 0.5

            if boost > 0 and article.relevance_score is not None:
                article.relevance_score = min(1.0, article.relevance_score + boost)
                adjusted_count += 1

        if adjusted_count:
            logger.info("개인화 적용: %d개 기사 점수 조정", adjusted_count)

        return articles

    def update_interests(self, articles: List[Article]) -> None:
        """Deep Dive 등 사용자 상호작용에서 암묵적으로 관심사를 업데이트한다."""
        if not self.enabled:
            return

        interests = self.profile.get("interests", {})
        today_str = date.today().isoformat()
        updated = False

        for keyword, value in list(interests.items()):
            if isinstance(value, dict):
                weight = float(value.get("weight", 0.0))
                last_seen_str = value.get("last_seen", today_str)
                feedback_count = int(value.get("feedback_count", 0))
            else:
                weight = float(value)
                last_seen_str = today_str
                feedback_count = 0

            try:
                last_seen = date.fromisoformat(last_seen_str)
            except ValueError:
                last_seen = date.today()

            days_since = (date.today() - last_seen).days
            decay_factor = 0.95 ** days_since
            new_weight = weight * decay_factor

            if new_weight < 0.05:
                del interests[keyword]
                updated = True
            else:
                interests[keyword] = {
                    "weight": new_weight,
                    "last_seen": last_seen_str,
                    "feedback_count": feedback_count,
                }
                if new_weight != weight:
                    updated = True

        for a in articles:
            if a.deep_dive:
                words = re.findall(r"[A-Za-z][A-Za-z0-9.-]{2,}", a.title)
                for w in words:
                    w_lower = w.lower()
                    if len(w_lower) > 3:
                        if w_lower in interests:
                            existing = interests[w_lower]
                            interests[w_lower] = {
                                "weight": existing.get("weight", 0.5),
                                "last_seen": today_str,
                                "feedback_count": existing.get("feedback_count", 0),
                            }
                        else:
                            interests[w_lower] = {
                                "weight": 0.5,
                                "last_seen": today_str,
                                "feedback_count": 0,
                            }
                        updated = True

        if updated:
            self.profile["interests"] = interests
            self._save_profile()
            logger.info("관심사 자동 업데이트: %d개 키워드", len(interests))

    def record_feedback(self, article_title: str, feedback: str) -> None:
        """기사에 대한 명시적 피드백으로 관심사 가중치를 조정한다."""
        if not self.enabled:
            return

        if feedback not in ("useful", "not_useful"):
            logger.warning("알 수 없는 피드백 유형: %s", feedback)
            return

        interests = self.profile.get("interests", {})
        today_str = date.today().isoformat()
        words = re.findall(r"[A-Za-z][A-Za-z0-9.-]{2,}", article_title)

        for w in words:
            w_lower = w.lower()
            if len(w_lower) <= 3:
                continue

            if w_lower in interests:
                existing = interests[w_lower]
                if isinstance(existing, dict):
                    weight = float(existing.get("weight", 0.5))
                    feedback_count = int(existing.get("feedback_count", 0))
                    last_seen = existing.get("last_seen", today_str)
                else:
                    weight = float(existing)
                    feedback_count = 0
                    last_seen = today_str
            else:
                weight = 0.5
                feedback_count = 0
                last_seen = today_str

            if feedback == "useful":
                weight = min(1.0, weight + 0.2)
                feedback_count += 1
            else:
                weight = max(0.0, weight - 0.15)

            interests[w_lower] = {
                "weight": weight,
                "last_seen": last_seen,
                "feedback_count": feedback_count,
            }

        self.profile["interests"] = interests
        self._save_profile()
        logger.info("피드백 반영 완료: '%s' → %s", article_title, feedback)

    def _load_profile(self) -> dict:
        """사용자 프로필을 로드한다."""
        if self.profile_path.exists():
            try:
                profile = yaml.safe_load(
                    self.profile_path.read_text(encoding="utf-8")
                ) or {}
                profile = self._migrate_profile(profile)
                return profile
            except Exception as e:
                logger.warning("프로필 로드 실패: %s", e)
        return {}

    def _migrate_profile(self, profile: dict) -> dict:
        """구 형식 {kw: float}을 신 형식 {kw: {weight, last_seen, feedback_count}}로 마이그레이션한다."""
        interests = profile.get("interests", {})
        if not interests:
            return profile

        needs_migration = any(
            not isinstance(v, dict) for v in interests.values()
        )
        if not needs_migration:
            return profile

        today_str = date.today().isoformat()
        migrated = {}
        for keyword, value in interests.items():
            if isinstance(value, dict):
                migrated[keyword] = value
            else:
                migrated[keyword] = {
                    "weight": float(value),
                    "last_seen": today_str,
                    "feedback_count": 0,
                }

        profile["interests"] = migrated
        logger.info("프로필 형식 마이그레이션 완료: %d개 키워드", len(migrated))
        return profile

    def _save_profile(self) -> None:
        """사용자 프로필을 저장한다."""
        self.profile_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.profile_path, "w", encoding="utf-8") as f:
            yaml.dump(
                self.profile, f, allow_unicode=True, default_flow_style=False
            )
