import os
from functools import lru_cache

from deepeval.config.settings import get_settings
from deepeval.models import LocalModel


@lru_cache(maxsize=1)
def get_judge_model() -> LocalModel:
    """Load .env via DeepEval settings and return the shared DeepSeek judge model."""
    get_settings()
    return LocalModel(
        model=os.environ.get("DEEPSEEK_MODEL_NAME", "deepseek-chat"),
        base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
        api_key=os.environ.get("DEEPSEEK_API_KEY", ""),
    )
