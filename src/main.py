"""AI Daily Digest 메인 엔트리포인트.

LangGraph StateGraph 기반 파이프라인을 실행한다.
"""
import logging

from src.config import get_config
from src.graph.pipeline import run_pipeline
from src.logging_setup import setup_logging

logger = logging.getLogger(__name__)


def main() -> None:
    """LangGraph 파이프라인을 실행한다."""
    config = get_config()
    run_pipeline(config)


if __name__ == "__main__":
    log_file = setup_logging()
    logger.info("로그 파일: %s", log_file)
    main()
