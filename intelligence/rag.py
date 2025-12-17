"""
RAG Query System for ARIA - answer questions using journal as knowledge base.
"""

import logging
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass

from config import settings
from .embeddings import EmbeddingStore, NoteChunk

logger = logging.getLogger(__name__)


@dataclass
class RAGResponse:
    """Response from RAG query."""
    answer: str
    sources: List[Dict]
    query: str
    chunks_used: int


class RAGQueryEngine:
    """Answer questions using journal entries as knowledge base."""

    SYSTEM_PROMPT = """You are ARIA, a personal journal assistant. You answer questions 
based on the user's journal entries. Be helpful, insightful, and cite your sources.

When answering:
1. Be specific and reference actual entries when possible
2. Note patterns you observe across entries
3. Be honest if information is not available
4. Format dates as readable (e.g., "January 15, 2025")
5. Use markdown formatting for clarity

Always cite sources using [[note-name]] format."""

    QUERY_PROMPT = """Based on the following journal entries, answer the user's question.

JOURNAL ENTRIES:
{context}

USER QUESTION: {query}

Provide a helpful answer based on the journal entries. Cite specific entries using [[note-name]] format.
If the information isn't available in the entries, say so honestly."""

    def __init__(self, embedding_store: EmbeddingStore):
        self.embedding_store = embedding_store
        self.api_key = settings.openai.api_key
        self.model = settings.openai.chat_model

    async def query(
        self, 
        question: str,
        top_k: int = 10,
        threshold: float = 0.6
    ) -> RAGResponse:
        """Answer a question using RAG."""
        
        # Search for relevant chunks
        results = await self.embedding_store.search(
            question,
            top_k=top_k,
            threshold=threshold
        )

        if not results:
            return RAGResponse(
                answer="I couldn't find any relevant entries in your journal to answer this question. "
                       "Try rephrasing or asking about something you've written about.",
                sources=[],
                query=question,
                chunks_used=0
            )

        # Build context from chunks
        context_parts = []
        sources = []
        seen_notes = set()

        for chunk, similarity in results:
            note_name = chunk.metadata.get("note_name", "Unknown")
            
            # Add to context
            context_parts.append(f"[[{note_name}]]:\n{chunk.content}\n")
            
            # Track sources (deduplicate)
            if note_name not in seen_notes:
                sources.append({
                    "note": note_name,
                    "similarity": round(similarity, 2),
                    "date": chunk.metadata.get("date", ""),
                    "page_type": chunk.metadata.get("page_type", ""),
                })
                seen_notes.add(note_name)

        context = "\n---\n".join(context_parts)

        # Generate answer using LLM
        answer = await self._generate_answer(question, context)

        return RAGResponse(
            answer=answer,
            sources=sources,
            query=question,
            chunks_used=len(results)
        )

    async def _generate_answer(self, query: str, context: str) -> str:
        """Generate answer using OpenAI."""
        if not self.api_key:
            return "OpenAI API key not configured. Cannot generate answer."

        try:
            import openai
            # Use async client for proper async operation
            client = openai.AsyncOpenAI(api_key=self.api_key)

            prompt = self.QUERY_PROMPT.format(
                context=context[:12000],  # Limit context size
                query=query
            )

            response = await client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": self.SYSTEM_PROMPT},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=1000,
                temperature=0.7
            )

            return response.choices[0].message.content

        except Exception as e:
            logger.error(f"Error generating RAG answer: {e}")
            return f"Error generating answer: {str(e)}"

    async def analyze_patterns(self, topic: str) -> RAGResponse:
        """Analyze patterns related to a topic."""
        pattern_query = f"""Analyze patterns in my journal related to: {topic}

Look for:
1. Recurring themes or behaviors
2. Changes over time
3. Correlations with mood or energy
4. Insights I've noted about this topic"""

        return await self.query(pattern_query, top_k=15)

    async def summarize_person(self, person_name: str) -> RAGResponse:
        """Summarize interactions with a person."""
        person_query = f"""What do I know about {person_name}? 

Include:
1. When I last interacted with them
2. Key topics we discussed
3. My feelings about our relationship
4. Any action items or follow-ups"""

        return await self.query(person_query, top_k=10)

    async def track_progress(self, project: str) -> RAGResponse:
        """Track progress on a project or goal."""
        progress_query = f"""How has my progress on {project} evolved?

Include:
1. Key milestones achieved
2. Current blockers or challenges
3. Time invested
4. Next steps mentioned"""

        return await self.query(progress_query, top_k=15)

    async def mood_analysis(self, period: str = "last week") -> RAGResponse:
        """Analyze mood patterns."""
        mood_query = f"""How has my mood been {period}?

Analyze:
1. Overall emotional trend
2. What affected my mood positively
3. What affected my mood negatively
4. Energy patterns"""

        return await self.query(mood_query, top_k=20)
