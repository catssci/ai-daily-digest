import logging
from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, List, Optional, TypeVar

from src.models.article import Article

logger = logging.getLogger(__name__)

T = TypeVar("T")


class BaseAgent(ABC):
    """기사 목록을 입력받아 처리하는 Agent의 추상 베이스 클래스.

    NOTE: Phase 1 Agent(CrossArticleSynthesisAgent, TrendDetectionAgent)는
    입출력 시그니처가 달라 이 클래스를 상속하지 않는 독립 클래스다.
    """

    def __init__(self, config: dict) -> None:
        self.config = config

    @abstractmethod
    def run(self, articles: List[Article]) -> List[Article]:
        """기사 리스트를 처리하여 List[Article]로 반환한다."""


def run_parallel(
    fn: Callable[[T], T],
    items: List[T],
    max_workers: int,
    on_error: Callable[[T, Exception], T],
) -> List[T]:
    """ThreadPoolExecutor로 items를 병렬 처리하여 결과 리스트를 반환한다.

    각 항목을 fn으로 처리하고, 예외 발생 시 on_error로 fallback 값을 채운다.
    입력 순서를 보장한다.

    Args:
        fn: 각 항목에 적용할 함수
        items: 처리할 항목 리스트
        max_workers: 최대 병렬 스레드 수
        on_error: 예외 발생 시 fallback 반환 함수 (item, exception) -> item
    """
    results: List[Optional[T]] = [None] * len(items)
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_idx = {
            executor.submit(fn, item): idx
            for idx, item in enumerate(items)
        }
        for future in as_completed(future_to_idx):
            idx = future_to_idx[future]
            try:
                results[idx] = future.result()
            except Exception as e:
                results[idx] = on_error(items[idx], e)
    return results  # type: ignore[return-value]
