import json
import logging
import os
import re
from datetime import date, timedelta
from typing import List, Optional

from src.agents.gemini_utils import GeminiClient
from src.models.reports import TrendReport

logger = logging.getLogger(__name__)


class TrendDetectionAgent:
    """과거 digest 파일을 분석해 이번 주 트렌드를 감지하는 Agent.

    최근 N일간의 digest .md 파일에서 제목과 시사점을 추출하고,
    단일 Gemini 호출로 상승/지속 트렌드 및 핵심 키워드를 생성한다.
    BaseAgent를 상속하지 않음 — 반환 타입이 List[Article]이 아닌 Optional[TrendReport].
    """

    def __init__(self, config: dict) -> None:
        self.config = config
        model = config.get("gemini", {}).get("models", {}).get("trend")
        self.client = GeminiClient(config, model_override=model)
        phase1_config = config.get("phase1", {})
        self.trend_days: int = phase1_config.get("trend_days", 7)
        output_config = config.get("output", {})
        self.digest_dir: str = output_config.get("directory", "digests")

    def run(self) -> Optional[TrendReport]:
        """과거 digest에서 트렌드를 감지하여 TrendReport를 반환한다. 데이터 부족 시 None."""
        past_data = self._load_past_digests()
        if not past_data:
            logger.info("TrendDetectionAgent: 분석할 과거 digest 없음, 스킵")
            return None

        logger.info("TrendDetectionAgent 시작: %d일치 데이터 분석", len(past_data))

        digest_text = "\n\n".join(
            f"=== {day} ===\n{content}" for day, content in past_data
        )

        prompt = f"""당신은 AI/LLM 업계 트렌드 분석 전문가입니다.
최근 {len(past_data)}일간의 AI 뉴스 요약을 보고 트렌드를 분석하세요.

{digest_text}

반드시 아래 JSON 형식으로만 응답하세요:
{{
  "rising": ["이번 주 새로 부상한 주제나 기술 (2~4개)"],
  "sustained": ["며칠째 반복 등장하는 지속 트렌드 (2~3개)"],
  "keywords": ["전체 기간을 대표하는 핵심 키워드 5~7개"],
  "summary": "최근 {len(past_data)}일 AI 업계 트렌드를 2~3문장으로 요약. 변화 방향과 주목 이유 포함"
}}

분석 기준:
- rising: 최근 1~2일 새로 등장했거나 갑자기 언급 빈도가 늘어난 주제
- sustained: 3일 이상 꾸준히 언급되는 주제
- keywords: 가장 자주 등장한 기술명·기업명·개념
- summary: 단순 나열 금지, 흐름과 의미 중심으로"""

        try:
            result = self.client.generate_json(
                prompt, required_keys=["rising", "sustained", "keywords", "summary"],
            )
            report = TrendReport(
                rising=result.get("rising", []),
                sustained=result.get("sustained", []),
                keywords=result.get("keywords", []),
                summary=result.get("summary", ""),
            )
            logger.info(
                "트렌드 감지 완료: 상승 %d개, 지속 %d개, 키워드 %d개",
                len(report.rising), len(report.sustained), len(report.keywords),
            )
            return report
        except Exception as e:
            logger.error("TrendDetectionAgent 실패: %s", e)
            return None

    def _load_past_digests(self) -> List[tuple[str, str]]:
        """최근 N일 digest 파일에서 제목·시사점 텍스트를 추출한다. JSON 우선, md 폴백."""
        today = date.today()
        results = []

        for i in range(1, self.trend_days + 1):
            target_date = today - timedelta(days=i)
            date_str = target_date.isoformat()

            # JSON 우선
            json_path = os.path.join(self.digest_dir, f"{date_str}.json")
            if os.path.exists(json_path):
                try:
                    extracted = self._load_from_json(json_path)
                    if extracted:
                        results.append((date_str, extracted))
                        continue
                except Exception as e:
                    logger.warning("JSON 파싱 실패 (%s): %s", json_path, e)

            # md 폴백
            md_path = os.path.join(self.digest_dir, f"{date_str}.md")
            if not os.path.exists(md_path):
                continue
            try:
                extracted = self._extract_key_lines(md_path)
                if extracted:
                    results.append((date_str, extracted))
            except Exception as e:
                logger.warning("digest 파일 읽기 실패 (%s): %s", md_path, e)

        return results

    def _load_from_json(self, filepath: str) -> Optional[str]:
        """JSON 파일에서 제목·시사점 텍스트를 추출한다."""
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)
        lines = []
        for a in data.get("articles", []):
            if a.get("title"):
                lines.append(a["title"])
            if a.get("significance"):
                lines.append(f"→ {a['significance']}")
        return "\n".join(lines) if lines else None

    def _extract_key_lines(self, filepath: str) -> str:
        """digest 파일에서 제목·시사점 라인만 추출한다 (전체 파일 불필요)."""
        lines = []
        with open(filepath, encoding="utf-8") as f:
            for line in f:
                line = line.rstrip()
                # 기사 제목 (## 2. ... 형식)
                if re.match(r"^## \d+\.", line):
                    lines.append(line.lstrip("# ").strip())
                # 시사점 블록
                elif line.startswith("> 💡 **시사점**:"):
                    lines.append(line.replace("> 💡 **시사점**:", "→").strip())
        return "\n".join(lines)
