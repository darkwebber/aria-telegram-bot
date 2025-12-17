"""
Embedding generation and storage for ARIA.
Uses OpenAI text-embedding-3-small for cost efficiency.
"""

import logging
import json
import hashlib
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, asdict
import numpy as np

from config import settings

logger = logging.getLogger(__name__)

# Try to import chromadb, fall back to simple file-based storage
try:
    import chromadb
    from chromadb.config import Settings as ChromaSettings
    CHROMA_AVAILABLE = True
except ImportError:
    CHROMA_AVAILABLE = False
    logger.warning("ChromaDB not installed. Using file-based embedding storage.")


@dataclass
class NoteChunk:
    """A chunk of a note for embedding."""
    note_path: str
    chunk_id: str
    content: str
    metadata: Dict
    embedding: Optional[List[float]] = None


class EmbeddingStore:
    """Store and retrieve embeddings for notes."""

    def __init__(self):
        self.api_key = settings.openai.api_key
        self.model = settings.openai.embedding_model
        self.chunk_size = settings.rag.chunk_size
        self.chunk_overlap = settings.rag.chunk_overlap
        
        # Storage path
        self.storage_path = settings.obsidian.meta_path / ".embeddings"
        self.storage_path.mkdir(parents=True, exist_ok=True)
        
        # Initialize storage
        if CHROMA_AVAILABLE and self.api_key:
            self._init_chroma()
        else:
            self._init_file_storage()

    def _init_chroma(self):
        """Initialize ChromaDB for vector storage."""
        try:
            self.client = chromadb.PersistentClient(
                path=str(self.storage_path / "chroma"),
            )
            self.collection = self.client.get_or_create_collection(
                name="aria_notes",
                metadata={"hnsw:space": "cosine"}
            )
            self.use_chroma = True
            logger.info("Initialized ChromaDB for embeddings")
        except Exception as e:
            logger.error(f"Failed to initialize ChromaDB: {e}")
            self._init_file_storage()

    def _init_file_storage(self):
        """Initialize simple file-based storage as fallback."""
        self.use_chroma = False
        self.embeddings_file = self.storage_path / "embeddings.json"
        self.embeddings_cache: Dict[str, Dict] = {}
        
        if self.embeddings_file.exists():
            try:
                with open(self.embeddings_file, "r") as f:
                    self.embeddings_cache = json.load(f)
                logger.info(f"Loaded {len(self.embeddings_cache)} cached embeddings")
            except Exception as e:
                logger.error(f"Failed to load embeddings cache: {e}")
                self.embeddings_cache = {}

    def _save_file_storage(self):
        """Save file-based storage to disk."""
        if not self.use_chroma:
            try:
                with open(self.embeddings_file, "w") as f:
                    json.dump(self.embeddings_cache, f)
            except Exception as e:
                logger.error(f"Failed to save embeddings cache: {e}")

    def _chunk_text(self, text: str, note_path: str) -> List[NoteChunk]:
        """Split text into overlapping chunks."""
        chunks = []
        words = text.split()
        
        if len(words) <= self.chunk_size:
            # Single chunk
            chunks.append(NoteChunk(
                note_path=note_path,
                chunk_id=f"{note_path}:0",
                content=text,
                metadata={"chunk_index": 0, "total_chunks": 1}
            ))
        else:
            # Multiple chunks with overlap
            start = 0
            chunk_index = 0
            while start < len(words):
                end = min(start + self.chunk_size, len(words))
                chunk_text = " ".join(words[start:end])
                chunks.append(NoteChunk(
                    note_path=note_path,
                    chunk_id=f"{note_path}:{chunk_index}",
                    content=chunk_text,
                    metadata={"chunk_index": chunk_index}
                ))
                start = end - self.chunk_overlap
                chunk_index += 1
            
            # Update total chunks
            for chunk in chunks:
                chunk.metadata["total_chunks"] = len(chunks)
        
        return chunks

    async def get_embedding(self, text: str) -> Optional[List[float]]:
        """Get embedding for text using OpenAI API."""
        if not self.api_key:
            logger.warning("OpenAI API key not configured")
            return None

        try:
            import openai
            # Use async client for proper async operation
            client = openai.AsyncOpenAI(api_key=self.api_key)
            
            response = await client.embeddings.create(
                model=self.model,
                input=text[:8000]  # Limit input length
            )
            
            return response.data[0].embedding
            
        except Exception as e:
            logger.error(f"Failed to get embedding: {e}")
            return None

    async def index_note(self, note_path: Path) -> int:
        """Index a note by creating embeddings for its chunks."""
        try:
            content = note_path.read_text()
            
            # Extract metadata from frontmatter
            metadata = self._extract_metadata(content)
            metadata["note_path"] = str(note_path)
            metadata["note_name"] = note_path.stem
            
            # Chunk the content
            chunks = self._chunk_text(content, str(note_path))
            
            indexed = 0
            for chunk in chunks:
                chunk.metadata.update(metadata)
                
                # Get embedding
                embedding = await self.get_embedding(chunk.content)
                if embedding:
                    chunk.embedding = embedding
                    
                    if self.use_chroma:
                        self.collection.upsert(
                            ids=[chunk.chunk_id],
                            embeddings=[embedding],
                            documents=[chunk.content],
                            metadatas=[chunk.metadata]
                        )
                    else:
                        self.embeddings_cache[chunk.chunk_id] = {
                            "content": chunk.content,
                            "embedding": embedding,
                            "metadata": chunk.metadata
                        }
                    
                    indexed += 1
            
            if not self.use_chroma:
                self._save_file_storage()
            
            logger.info(f"Indexed {indexed} chunks from {note_path.name}")
            return indexed
            
        except Exception as e:
            logger.error(f"Failed to index note {note_path}: {e}")
            return 0

    def _extract_metadata(self, content: str) -> Dict:
        """Extract metadata from note frontmatter."""
        metadata = {}
        
        if content.startswith("---"):
            try:
                end = content.index("---", 3)
                frontmatter = content[3:end]
                
                for line in frontmatter.strip().split("\n"):
                    if ":" in line:
                        key, value = line.split(":", 1)
                        metadata[key.strip()] = value.strip()
            except ValueError:
                pass
        
        return metadata

    async def search(
        self, 
        query: str, 
        top_k: int = 10,
        threshold: float = 0.7
    ) -> List[Tuple[NoteChunk, float]]:
        """Search for similar chunks using query embedding."""
        query_embedding = await self.get_embedding(query)
        if not query_embedding:
            return []

        results = []

        if self.use_chroma:
            try:
                search_results = self.collection.query(
                    query_embeddings=[query_embedding],
                    n_results=top_k
                )
                
                for i, (doc, metadata, distance) in enumerate(zip(
                    search_results["documents"][0],
                    search_results["metadatas"][0],
                    search_results["distances"][0]
                )):
                    # Convert distance to similarity (cosine)
                    similarity = 1 - distance
                    if similarity >= threshold:
                        chunk = NoteChunk(
                            note_path=metadata.get("note_path", ""),
                            chunk_id=search_results["ids"][0][i],
                            content=doc,
                            metadata=metadata
                        )
                        results.append((chunk, similarity))
                        
            except Exception as e:
                logger.error(f"ChromaDB search failed: {e}")
        else:
            # File-based search
            for chunk_id, data in self.embeddings_cache.items():
                embedding = data.get("embedding", [])
                if embedding:
                    similarity = self._cosine_similarity(query_embedding, embedding)
                    if similarity >= threshold:
                        chunk = NoteChunk(
                            note_path=data["metadata"].get("note_path", ""),
                            chunk_id=chunk_id,
                            content=data["content"],
                            metadata=data["metadata"]
                        )
                        results.append((chunk, similarity))
            
            # Sort by similarity
            results.sort(key=lambda x: x[1], reverse=True)
            results = results[:top_k]

        return results

    def _cosine_similarity(self, a: List[float], b: List[float]) -> float:
        """Calculate cosine similarity between two vectors."""
        a = np.array(a)
        b = np.array(b)
        return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))

    async def index_all_notes(self) -> int:
        """Index all notes in the ARIA Daily folder."""
        daily_path = settings.obsidian.daily_path
        if not daily_path.exists():
            return 0

        total_indexed = 0
        for note_path in daily_path.glob("*.md"):
            indexed = await self.index_note(note_path)
            total_indexed += indexed

        logger.info(f"Indexed {total_indexed} total chunks from all notes")
        return total_indexed

    def get_stats(self) -> Dict:
        """Get embedding store statistics."""
        if self.use_chroma:
            count = self.collection.count()
        else:
            count = len(self.embeddings_cache)
        
        return {
            "storage_type": "chromadb" if self.use_chroma else "file",
            "chunk_count": count,
            "chunk_size": self.chunk_size,
            "model": self.model,
        }
