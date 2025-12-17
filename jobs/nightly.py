"""
Nightly job for ARIA - runs connection finding and indexing.
Scheduled to run at 2am daily.
"""

import logging
from datetime import datetime

from config import settings
from intelligence.embeddings import EmbeddingStore
from intelligence.connections import ConnectionFinder

logger = logging.getLogger(__name__)


async def run_nightly_job() -> dict:
    """
    Run the nightly connection finding job.
    
    This job:
    1. Indexes any new or modified notes
    2. Finds connections between recent notes and existing notes
    3. Updates notes with ## Related sections
    4. Logs connections to Connection-Log.md
    
    Returns:
        dict with job results
    """
    logger.info(f"Starting nightly job at {datetime.now()}")
    
    try:
        # Initialize components
        embedding_store = EmbeddingStore()
        connection_finder = ConnectionFinder(embedding_store)
        
        # Run the job
        result = await connection_finder.run_nightly_job()
        
        logger.info(f"Nightly job completed: {result}")
        return result
        
    except Exception as e:
        logger.error(f"Nightly job failed: {e}", exc_info=True)
        return {
            "status": "error",
            "message": str(e)
        }


def schedule_nightly_job(scheduler):
    """
    Schedule the nightly job with APScheduler.
    
    Args:
        scheduler: APScheduler instance
    """
    from apscheduler.triggers.cron import CronTrigger
    
    # Parse time from settings (format: "HH:MM")
    time_parts = settings.jobs.connection_time.split(":")
    hour = int(time_parts[0])
    minute = int(time_parts[1]) if len(time_parts) > 1 else 0
    
    scheduler.add_job(
        run_nightly_job,
        CronTrigger(hour=hour, minute=minute),
        id="nightly_connections",
        name="Nightly Connection Finder",
        replace_existing=True
    )
    
    logger.info(f"Scheduled nightly job for {hour:02d}:{minute:02d}")
