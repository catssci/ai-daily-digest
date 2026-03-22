import logging
import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _resolve_gcloud_credentials() -> None:
    """GOOGLE_APPLICATION_CREDENTIALS가 상대 경로이면 프로젝트 루트 기준으로 절대 경로로 변환한다."""
    cred_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if cred_path and not Path(cred_path).is_absolute():
        resolved = (PROJECT_ROOT / cred_path).resolve()
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(resolved)


def get_config(path: str = "config.yaml") -> dict:
    """config.yaml을 읽어 dict로 반환한다."""
    load_dotenv()
    _resolve_gcloud_credentials()

    config_path = Path(path)
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config: dict = yaml.safe_load(f)
        logger.info("설정 파일 로드 완료: %s", config_path)
        return config
    except FileNotFoundError:
        logger.error("설정 파일을 찾을 수 없습니다: %s", config_path)
        raise
    except yaml.YAMLError as e:
        logger.error("설정 파일 파싱 실패: %s", e)
        raise
