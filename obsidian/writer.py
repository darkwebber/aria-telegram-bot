"""
Obsidian vault writer for ARIA.
"""

import logging
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional

import aiofiles

from config import settings
from digitizer.parser import JournalEntry
from .templates import NoteTemplates

logger = logging.getLogger(__name__)


class ObsidianWriter:
    """Write notes and attachments to Obsidian vault."""

    def __init__(self):
        self.vault_path = settings.obsidian.vault_path
        self.templates = NoteTemplates()
        
    def _ensure_directories(self):
        """Ensure all ARIA directories exist."""
        settings.ensure_directories()

    async def save_journal_entry(
        self, 
        entry: JournalEntry, 
        image_path: Optional[Path] = None,
        additional_images: Optional[list] = None
    ) -> Path:
        """
        Save a journal entry as an Obsidian note.
        
        Args:
            entry: The parsed journal entry
            image_path: Optional path to the source image to copy
            additional_images: Optional list of additional image paths (for multi-page)
            
        Returns:
            Path to the created note
        """
        self._ensure_directories()
        
        # Determine note filename
        date_str = entry.date_str
        note_filename = f"{date_str}.md"
        note_path = settings.obsidian.daily_path / note_filename
        
        # Handle duplicate dates by appending a counter
        counter = 1
        while note_path.exists():
            note_filename = f"{date_str}-{counter:03d}.md"
            note_path = settings.obsidian.daily_path / note_filename
            counter += 1
        
        # Copy image(s) to attachments
        saved_images = []
        
        # Copy primary image if provided
        if image_path and image_path.exists():
            img_ext = image_path.suffix
            img_filename = f"{date_str}-{datetime.now().strftime('%H%M%S')}-001{img_ext}"
            dest_img_path = settings.obsidian.attachments_path / img_filename
            
            shutil.copy2(image_path, dest_img_path)
            saved_images.append(str(dest_img_path))
            logger.info(f"Copied image to {dest_img_path}")
        
        # Copy additional images (for multi-page entries)
        if additional_images:
            for idx, add_img_path in enumerate(additional_images, start=2):
                if add_img_path and Path(add_img_path).exists():
                    add_path = Path(add_img_path)
                    img_ext = add_path.suffix
                    img_filename = f"{date_str}-{datetime.now().strftime('%H%M%S')}-{idx:03d}{img_ext}"
                    dest_img_path = settings.obsidian.attachments_path / img_filename
                    
                    shutil.copy2(add_path, dest_img_path)
                    saved_images.append(str(dest_img_path))
                    logger.info(f"Copied additional image to {dest_img_path}")
        
        # Set source_image to all saved images
        entry.source_image = ", ".join(saved_images) if saved_images else None
        
        # Generate note content using appropriate template based on page type
        content = self.templates.generate_note(entry)
        
        # Write note
        async with aiofiles.open(note_path, "w", encoding="utf-8") as f:
            await f.write(content)
        
        logger.info(f"Created note: {note_path}")
        
        # Create person notes for new people
        await self._ensure_person_notes(entry)
        
        return note_path

    async def _ensure_person_notes(self, entry: JournalEntry):
        """Create person notes for people mentioned if they don't exist."""
        for person in entry.people_mentioned:
            person_filename = f"{person}.md"
            person_path = settings.obsidian.people_path / person_filename
            
            if not person_path.exists():
                content = self.templates.person_note(
                    name=person,
                    first_mention_date=entry.date_str,
                    context=entry.summary[:100] if entry.summary else ""
                )
                async with aiofiles.open(person_path, "w", encoding="utf-8") as f:
                    await f.write(content)
                logger.info(f"Created person note: {person_path}")

    async def ensure_meta_files(self, force_recreate: bool = False):
        """
        Ensure meta files exist (Life Profile, Weekly Summaries, Connection Log).
        
        Args:
            force_recreate: If True, recreate files even if they exist (for reset)
        """
        self._ensure_directories()
        
        # Life Profile
        life_profile_path = settings.obsidian.meta_path / "Life-Profile.md"
        if force_recreate or not life_profile_path.exists():
            content = self.templates.life_profile_template()
            async with aiofiles.open(life_profile_path, "w", encoding="utf-8") as f:
                await f.write(content)
            logger.info(f"Created Life Profile: {life_profile_path}")
        
        # Weekly Summaries
        weekly_path = settings.obsidian.meta_path / "Weekly-Summaries.md"
        if force_recreate or not weekly_path.exists():
            content = self.templates.weekly_summary_template()
            async with aiofiles.open(weekly_path, "w", encoding="utf-8") as f:
                await f.write(content)
            logger.info(f"Created Weekly Summaries: {weekly_path}")
        
        # Connection Log
        connection_log_path = settings.obsidian.meta_path / "Connection-Log.md"
        if force_recreate or not connection_log_path.exists():
            content = self.templates.connection_log_template()
            async with aiofiles.open(connection_log_path, "w", encoding="utf-8") as f:
                await f.write(content)
            logger.info(f"Created Connection Log: {connection_log_path}")

    async def save_image(self, image_bytes: bytes, filename: str) -> Path:
        """
        Save image bytes to attachments folder.
        
        Args:
            image_bytes: Raw image data
            filename: Desired filename
            
        Returns:
            Path to saved image
        """
        self._ensure_directories()
        
        dest_path = settings.obsidian.attachments_path / filename
        
        async with aiofiles.open(dest_path, "wb") as f:
            await f.write(image_bytes)
        
        logger.info(f"Saved image: {dest_path}")
        return dest_path
