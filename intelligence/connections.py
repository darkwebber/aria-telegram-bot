"""
Connection finder for ARIA - discovers meaningful links between notes.
"""

import logging
from pathlib import Path
from typing import List, Dict, Optional
from dataclasses import dataclass
from datetime import datetime, timedelta

import aiofiles

from config import settings
from .embeddings import EmbeddingStore

logger = logging.getLogger(__name__)


@dataclass
class Connection:
    """A connection between two notes."""
    source_note: str
    target_note: str
    connection_type: str  # PERSON, THEME, PATTERN, FOLLOW_UP, PROGRESS
    explanation: str
    similarity: float
    created_at: str


class ConnectionFinder:
    """Find meaningful connections between notes."""

    CONNECTION_TYPES = [
        "PERSON",      # Same person mentioned in multiple contexts
        "THEME",       # Similar topics/ideas across time
        "PATTERN",     # Recurring behaviors or feelings
        "FOLLOW_UP",   # Question in one note, answer in another
        "PROGRESS",    # Evolution of a project/skill over time
    ]

    def __init__(self, embedding_store: EmbeddingStore):
        self.embedding_store = embedding_store
        self.connection_log_path = settings.obsidian.meta_path / "Connection-Log.md"

    async def find_connections_for_note(
        self, 
        note_path: Path,
        threshold: float = 0.75,
        max_connections: int = 5
    ) -> List[Connection]:
        """Find connections for a specific note."""
        try:
            content = note_path.read_text()
            
            # Search for similar notes
            results = await self.embedding_store.search(
                content[:2000],  # Use first 2000 chars as query
                top_k=max_connections + 1,  # +1 to exclude self
                threshold=threshold
            )
            
            connections = []
            for chunk, similarity in results:
                # Skip self-matches
                if chunk.note_path == str(note_path):
                    continue
                
                # Determine connection type based on content analysis
                connection_type = self._classify_connection(content, chunk.content)
                
                connection = Connection(
                    source_note=note_path.stem,
                    target_note=Path(chunk.note_path).stem,
                    connection_type=connection_type,
                    explanation=f"Similar content (similarity: {similarity:.2f})",
                    similarity=similarity,
                    created_at=datetime.now().isoformat()
                )
                connections.append(connection)
            
            return connections[:max_connections]
            
        except Exception as e:
            logger.error(f"Error finding connections for {note_path}: {e}")
            return []

    def _classify_connection(self, source_content: str, target_content: str) -> str:
        """Classify the type of connection between two notes."""
        source_lower = source_content.lower()
        target_lower = target_content.lower()
        
        # Check for person mentions (names starting with @)
        if "@" in source_content and "@" in target_content:
            return "PERSON"
        
        # Check for questions and answers
        if "?" in source_content and ("A:" in target_content or "answer" in target_lower):
            return "FOLLOW_UP"
        
        # Check for project/progress keywords
        progress_keywords = ["progress", "update", "milestone", "shipped", "done", "completed"]
        if any(kw in source_lower for kw in progress_keywords) or any(kw in target_lower for kw in progress_keywords):
            return "PROGRESS"
        
        # Check for mood/pattern keywords
        pattern_keywords = ["always", "usually", "pattern", "notice", "feeling", "energy"]
        if any(kw in source_lower for kw in pattern_keywords) or any(kw in target_lower for kw in pattern_keywords):
            return "PATTERN"
        
        # Default to theme
        return "THEME"

    async def add_related_section(self, note_path: Path, connections: List[Connection]) -> bool:
        """Add or update ## Related section in a note."""
        if not connections:
            return False

        try:
            content = note_path.read_text()
            
            # Build related section
            related_lines = ["\n## Related\n"]
            for conn in connections:
                related_lines.append(
                    f"- [[{conn.target_note}]] ({conn.connection_type}): {conn.explanation}"
                )
            related_section = "\n".join(related_lines) + "\n"
            
            # Check if ## Related already exists
            if "## Related" in content:
                # Find and replace existing section
                start = content.index("## Related")
                # Find next ## or end of file
                next_section = content.find("\n## ", start + 10)
                if next_section == -1:
                    next_section = content.find("\n---", start + 10)
                if next_section == -1:
                    next_section = len(content)
                
                content = content[:start] + related_section.strip() + "\n" + content[next_section:]
            else:
                # Add before final --- or at end
                if "\n---\n*Digitized" in content:
                    insert_pos = content.index("\n---\n*Digitized")
                    content = content[:insert_pos] + related_section + content[insert_pos:]
                else:
                    content += related_section
            
            async with aiofiles.open(note_path, "w") as f:
                await f.write(content)
            
            logger.info(f"Added {len(connections)} connections to {note_path.name}")
            return True
            
        except Exception as e:
            logger.error(f"Error adding related section to {note_path}: {e}")
            return False

    async def log_connections(self, connections: List[Connection]):
        """Log connections to the Connection-Log.md file."""
        if not connections:
            return

        try:
            # Ensure file exists
            if not self.connection_log_path.exists():
                async with aiofiles.open(self.connection_log_path, "w") as f:
                    await f.write("# Connection Log\n\nConnections discovered by ARIA.\n\n---\n\n")
            
            # Append new connections
            log_entry = f"\n## {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
            for conn in connections:
                log_entry += f"- **{conn.source_note}** → **{conn.target_note}** ({conn.connection_type})\n"
                log_entry += f"  {conn.explanation}\n"
            
            async with aiofiles.open(self.connection_log_path, "a") as f:
                await f.write(log_entry)
                
        except Exception as e:
            logger.error(f"Error logging connections: {e}")

    async def run_nightly_job(self) -> Dict:
        """Run the nightly connection finding job."""
        logger.info("Starting nightly connection job...")
        
        daily_path = settings.obsidian.daily_path
        if not daily_path.exists():
            return {"status": "error", "message": "Daily path not found"}

        # Get notes modified in last 24 hours
        cutoff = datetime.now() - timedelta(hours=24)
        recent_notes = []
        
        for note_path in daily_path.glob("*.md"):
            try:
                mtime = datetime.fromtimestamp(note_path.stat().st_mtime)
                if mtime > cutoff:
                    recent_notes.append(note_path)
            except Exception:
                continue

        if not recent_notes:
            logger.info("No recent notes to process")
            return {"status": "ok", "notes_processed": 0, "connections_found": 0}

        # First, ensure all notes are indexed
        await self.embedding_store.index_all_notes()

        # Find connections for recent notes
        all_connections = []
        for note_path in recent_notes:
            connections = await self.find_connections_for_note(note_path)
            if connections:
                await self.add_related_section(note_path, connections)
                all_connections.extend(connections)

        # Log all connections
        await self.log_connections(all_connections)

        result = {
            "status": "ok",
            "notes_processed": len(recent_notes),
            "connections_found": len(all_connections)
        }
        
        logger.info(f"Nightly job complete: {result}")
        return result
