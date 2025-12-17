"""
ARIA Telegram Bot - Main Entry Point
"""

import logging
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from telegram.ext import Application
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from config import settings
from bot.handlers import setup_handlers

# Configure logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("aria_bot.log"),
    ]
)
logger = logging.getLogger(__name__)


def setup_scheduled_jobs(scheduler: AsyncIOScheduler):
    """Setup scheduled jobs for nightly connections and weekly summaries."""
    try:
        from jobs.nightly import schedule_nightly_job
        from jobs.weekly import schedule_weekly_job
        
        schedule_nightly_job(scheduler)
        schedule_weekly_job(scheduler)
        
        logger.info("Scheduled jobs configured successfully")
    except Exception as e:
        logger.warning(f"Could not setup scheduled jobs: {e}")


def main():
    """Start the bot."""
    # Validate configuration
    try:
        settings.validate()
    except ValueError as e:
        logger.error(f"Configuration error: {e}")
        sys.exit(1)
    
    # Ensure directories exist
    settings.ensure_directories()
    logger.info(f"Obsidian vault path: {settings.obsidian.vault_path}")
    logger.info(f"ARIA folder: {settings.obsidian.aria_path}")
    
    # Create application
    application = Application.builder().token(settings.telegram.bot_token).build()
    
    # Setup handlers
    setup_handlers(application)
    
    # Setup scheduled jobs
    scheduler = AsyncIOScheduler()
    setup_scheduled_jobs(scheduler)
    scheduler.start()
    
    # Start the bot
    logger.info(f"Starting ARIA bot (@{settings.telegram.bot_username})...")
    logger.info("Press Ctrl+C to stop")
    
    application.run_polling(allowed_updates=["message"])


if __name__ == "__main__":
    main()
