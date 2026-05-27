"""配置管理 — 从环境变量 + .env 文件加载."""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """MiMo Code 全局配置."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="MIMO_",
    )

    # --- MiMo API ---
    api_key: str = ""
    base_url: str = "https://api.xiaomi.com/v1"
    chat_model: str = "mimo-chat"
    vision_model: str = "mimo-vision"

    # --- 图片处理 ---
    image_max_size: int = 1568      # 长边最大像素
    image_quality: int = 85         # JPEG 压缩质量
    max_images_per_turn: int = 5    # 每轮最多图片数

    # --- Agent ---
    max_tool_calls: int = 20        # 单次任务最大工具调用次数
    context_window: int = 32000     # 上下文窗口 token 上限

    # --- 工作目录 ---
    workspace: Path = Path.cwd()


# 全局单例
settings = Settings()


def reload_config(env_file: str | None = None) -> Settings:
    """重新加载配置（用于测试或运行时切换 .env）."""
    global settings
    kwargs = {"_env_file": env_file} if env_file else {}
    settings = Settings(**kwargs)
    return settings
