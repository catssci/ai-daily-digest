import logging
from abc import ABC, abstractmethod
from typing import List

from src.models.article import Article

logger = logging.getLogger(__name__)


class BaseCollector(ABC):
    """수집기의 기본 추상 클래스."""

    def __init__(self, config: dict) -> None:
        self.config = config

    @abstractmethod
    def collect(self) -> List[Article]:
        """기사를 수집하여 List[Article]로 반환한다."""
        pass
