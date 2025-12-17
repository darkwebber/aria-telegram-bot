"""
ARIA Bot Configuration
Loads settings from environment variables and config files.
"""

import os
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Optional
from dotenv import load_dotenv

# Load environment variables from .env.local in parent directory
env_path = Path(__file__).parent.parent.parent / ".env.local"
load_dotenv(env_path)


@dataclass
class TelegramConfig:
    bot_token: str = field(default_factory=lambda: os.getenv("TELEGRAM_BOT_TOKEN", ""))
    bot_username: str = field(default_factory=lambda: os.getenv("TELEGRAM_BOT_USERNAME", ""))
    allowed_users: List[int] = field(default_factory=list)  # Empty = allow all (for dev)


@dataclass
class GoogleConfig:
    api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    # Model routing strategy:
    # - vision_model: Primary for simple/medium pages
    # - vision_complex: For complex pages requiring more intelligence
    # - reasoning_model: Deep reasoning for nudges, analysis, connections
    vision_model: str = "gemini-2.5-flash-image"  # Primary: fast image understanding
    vision_complex: str = "gemini-3-flash-preview"  # Complex pages: most intelligent
    reasoning_model: str = "gemini-2.5-pro"  # Deep analysis: nudges, insights
    complexity_threshold: str = "complex"


@dataclass
class OpenAIConfig:
    api_key: str = field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    chat_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"


@dataclass
class GrowwConfig:
    api_key: str = field(default_factory=lambda: os.getenv("GROWW_API_KEY", ""))
    api_secret: str = field(default_factory=lambda: os.getenv("GROWW_API_SECRET", ""))


@dataclass
class ObsidianConfig:
    vault_path: Path = field(
        default_factory=lambda: Path(
            os.getenv("OBSIDIAN_VAULT_PATH", "")
        )
    )
    aria_folder: str = "ARIA"
    daily_folder: str = "ARIA/Daily"
    people_folder: str = "ARIA/People"
    projects_folder: str = "ARIA/Projects"
    concepts_folder: str = "ARIA/Concepts"
    meta_folder: str = "ARIA/Meta"
    attachments_folder: str = "ARIA/_attachments/journal-scans"

    @property
    def aria_path(self) -> Path:
        return self.vault_path / self.aria_folder

    @property
    def daily_path(self) -> Path:
        return self.vault_path / self.daily_folder

    @property
    def people_path(self) -> Path:
        return self.vault_path / self.people_folder

    @property
    def projects_path(self) -> Path:
        return self.vault_path / self.projects_folder

    @property
    def concepts_path(self) -> Path:
        return self.vault_path / self.concepts_folder

    @property
    def meta_path(self) -> Path:
        return self.vault_path / self.meta_folder

    @property
    def attachments_path(self) -> Path:
        return self.vault_path / self.attachments_folder


@dataclass
class JobsConfig:
    connection_time: str = "02:00"  # 2am daily
    profile_time: str = "23:00"  # 11pm Sunday


@dataclass
class RAGConfig:
    chunk_size: int = 500
    chunk_overlap: int = 50
    top_k: int = 10
    similarity_threshold: float = 0.7


@dataclass
class Settings:
    telegram: TelegramConfig = field(default_factory=TelegramConfig)
    google: GoogleConfig = field(default_factory=GoogleConfig)
    openai: OpenAIConfig = field(default_factory=OpenAIConfig)
    groww: GrowwConfig = field(default_factory=GrowwConfig)
    obsidian: ObsidianConfig = field(default_factory=ObsidianConfig)
    jobs: JobsConfig = field(default_factory=JobsConfig)
    rag: RAGConfig = field(default_factory=RAGConfig)

    def validate(self) -> bool:
        """Validate that required settings are present."""
        errors = []
        
        if not self.telegram.bot_token:
            errors.append("TELEGRAM_BOT_TOKEN is required")
        if not self.google.api_key:
            errors.append("GEMINI_API_KEY is required")
        if not str(self.obsidian.vault_path):
            errors.append("OBSIDIAN_VAULT_PATH is required")
        
        if errors:
            raise ValueError(f"Configuration errors: {', '.join(errors)}")
        
        return True

    def ensure_directories(self) -> None:
        """Create required directories if they don't exist."""
        dirs = [
            self.obsidian.aria_path,
            self.obsidian.daily_path,
            self.obsidian.people_path,
            self.obsidian.projects_path,
            self.obsidian.concepts_path,
            self.obsidian.meta_path,
            self.obsidian.attachments_path,
        ]
        for d in dirs:
            d.mkdir(parents=True, exist_ok=True)


# Global settings instance
settings = Settings()
