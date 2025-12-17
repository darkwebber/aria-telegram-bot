"""
Intelligence layer for ARIA - embeddings, connections, RAG, and profile updates.
"""

from .embeddings import EmbeddingStore
from .connections import ConnectionFinder
from .rag import RAGQueryEngine

__all__ = ["EmbeddingStore", "ConnectionFinder", "RAGQueryEngine"]
