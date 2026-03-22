"""파이프라인 로깅 설정 — 콘솔 + 파일 출력."""
import logging
import time
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Generator


def setup_logging(log_dir: str = "logs", level: int = logging.INFO) -> Path:
    """로거를 초기화하고 로그 파일 경로를 반환한다.

    콘솔(stderr)과 파일(logs/YYYY-MM-DD.log) 두 핸들러를 모두 설정한다.
    같은 날짜에 재실행하면 기존 파일에 이어 쓴다.
    """
    log_path = Path(log_dir)
    log_path.mkdir(exist_ok=True)
    log_file = log_path / f"{date.today().isoformat()}.log"

    fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"

    # basicConfig은 root에 핸들러가 이미 있으면 무시되므로 명시적으로 설정
    root = logging.getLogger()
    root.setLevel(level)

    # 기존 핸들러 제거 (중복 방지)
    for h in root.handlers[:]:
        root.removeHandler(h)

    formatter = logging.Formatter(fmt, datefmt=datefmt)

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    root.addHandler(console)

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)

    # 외부 라이브러리의 verbose 로그 억제
    for noisy in ("httpx", "google_genai", "google.auth", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    return log_file


@contextmanager
def log_phase(name: str, metrics: dict | None = None) -> Generator[None, None, None]:
    """단계별 실행 시간을 INFO 로그로 기록하는 컨텍스트 매니저.

    metrics가 주어지면 ``metrics[name]``에 소요 시간(초)을 기록한다.

    사용:
        with log_phase("RSS 수집", metrics=meta):
            articles = rss.collect()
    """
    logger = logging.getLogger("pipeline")
    logger.info("▶ %s 시작", name)
    start = time.perf_counter()
    try:
        yield
    finally:
        elapsed = time.perf_counter() - start
        logger.info("✔ %s 완료 (%.1f초)", name, elapsed)
        if metrics is not None:
            metrics.setdefault("timings", {})[name] = round(elapsed, 1)
