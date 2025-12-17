"""
Vision LLM integration for journal digitization using Google Gemini.
Includes complexity check and confidence scoring for review deck.
"""

import base64
import hashlib
import json
import logging
from pathlib import Path
from typing import Optional, Tuple, Dict, List
from dataclasses import dataclass, asdict
from datetime import datetime
import io

import google.generativeai as genai
from PIL import Image

from config import settings
from .prompts import EXTRACTION_PROMPT, COMPLEXITY_PROMPT
from .parser import JournalParser, JournalEntry

logger = logging.getLogger(__name__)

# Simple in-memory cache for parsed results (by image hash)
_result_cache: Dict[str, JournalEntry] = {}
MAX_CACHE_SIZE = 50

# Review deck for low-confidence extractions
_review_deck: List["ReviewItem"] = []
MAX_REVIEW_DECK_SIZE = 20


@dataclass
class ReviewItem:
    """An item needing manual review."""
    image_path: str
    entry: JournalEntry
    confidence: float
    issues: List[str]
    timestamp: str
    reviewed: bool = False
    
    def to_dict(self) -> dict:
        return {
            "image_path": self.image_path,
            "date": self.entry.date_str,
            "summary": self.entry.summary[:100] if self.entry.summary else "",
            "confidence": self.confidence,
            "issues": self.issues,
            "timestamp": self.timestamp,
            "reviewed": self.reviewed
        }


class VisionDigitizer:
    """
    Digitize journal pages using Gemini Vision with intelligent model routing.
    
    Model Strategy:
    - gemini-2.5-flash-image: Fast image understanding (simple/medium pages)
    - gemini-3-flash-preview: Most intelligent + fast (complex pages, multi-page)
    - gemini-2.5-pro: Deep reasoning (nudges, analysis, connections)
    """

    # Settings
    MAX_IMAGE_SIZE = 1024  # Max dimension in pixels
    JPEG_QUALITY = 85  # Compression quality
    DEFAULT_MAX_TOKENS = 3072  # Balanced for quality
    CONFIDENCE_THRESHOLD = 0.7  # Below this, add to review deck

    def __init__(self):
        genai.configure(api_key=settings.google.api_key)
        # Model hierarchy for different tasks
        self.flash_model = genai.GenerativeModel(settings.google.vision_model)  # Fast image OCR
        self.flash_complex_model = genai.GenerativeModel(settings.google.vision_complex)  # Complex/multi-page
        self.pro_model = genai.GenerativeModel(settings.google.reasoning_model)  # Deep reasoning
        self.parser = JournalParser()

    def _get_image_hash(self, image_path: Path) -> str:
        """Generate hash of image for caching."""
        with open(image_path, "rb") as f:
            return hashlib.md5(f.read()).hexdigest()

    def _optimize_image(self, img: Image.Image) -> Image.Image:
        """
        Optimize image for API cost reduction.
        - Resize to max dimension
        - Convert to grayscale (black ink on white paper - no color info needed)
        """
        # Resize if too large
        max_dim = max(img.size)
        if max_dim > self.MAX_IMAGE_SIZE:
            ratio = self.MAX_IMAGE_SIZE / max_dim
            new_size = (int(img.size[0] * ratio), int(img.size[1] * ratio))
            img = img.resize(new_size, Image.Resampling.LANCZOS)
            logger.debug(f"Resized image to {new_size}")

        # Convert to grayscale for black ink on white paper (saves tokens)
        # Keep RGB format for API compatibility
        if img.mode == "RGBA":
            # Handle transparency with white background first
            background = Image.new("RGB", img.size, (255, 255, 255))
            background.paste(img, mask=img.split()[3])
            img = background
        
        # Convert to grayscale then back to RGB (API expects RGB)
        img = img.convert("L").convert("RGB")
        logger.debug("Converted to grayscale for cost optimization")

        return img

    def _choose_model(self, complexity: str):
        """
        Choose model based on complexity assessment.
        
        Routing:
        - simple/medium → gemini-2.5-flash-image (fast, cheap)
        - complex → gemini-3-flash-preview (most intelligent)
        """
        if complexity == "complex":
            logger.info("Using Gemini 3 Flash for complex page")
            return self.flash_complex_model, 4096
        logger.info(f"Using Gemini 2.5 Flash Image for {complexity} page")
        return self.flash_model, self.DEFAULT_MAX_TOKENS

    async def assess_complexity(self, img: Image.Image) -> str:
        """
        Quick complexity check using Flash model.
        Returns: 'simple' | 'medium' | 'complex'
        """
        try:
            response = await self.flash_model.generate_content_async(
                [COMPLEXITY_PROMPT, img],
                generation_config=genai.GenerationConfig(
                    max_output_tokens=10,
                    temperature=0.1,
                )
            )
            result = response.text.strip().lower()
            if result in ["simple", "medium", "complex"]:
                logger.info(f"Complexity assessment: {result}")
                return result
            return "medium"
        except Exception as e:
            logger.warning(f"Complexity assessment failed: {e}, defaulting to medium")
            return "medium"

    def _calculate_confidence(self, entry: JournalEntry, raw_response: str) -> Tuple[float, List[str]]:
        """
        Calculate confidence score for extraction and identify issues.
        Returns: (confidence_score, list_of_issues)
        """
        confidence = 1.0
        issues = []
        
        # Check for missing critical fields
        if not entry.date_str or entry.date_str == datetime.now().strftime("%Y-%m-%d"):
            confidence -= 0.15
            issues.append("Date may be incorrect or defaulted")
        
        if not entry.summary or len(entry.summary) < 20:
            confidence -= 0.2
            issues.append("Summary is missing or too short")
        
        if not entry.raw_text or len(entry.raw_text) < 50:
            confidence -= 0.25
            issues.append("Raw text extraction seems incomplete")
        
        # Check for parsing issues
        if "error" in raw_response.lower() or "unable" in raw_response.lower():
            confidence -= 0.2
            issues.append("LLM indicated difficulty reading content")
        
        # Check for uncertain markers in response
        uncertain_markers = ["unclear", "illegible", "cannot read", "might be", "possibly", "uncertain"]
        for marker in uncertain_markers:
            if marker in raw_response.lower():
                confidence -= 0.1
                issues.append(f"LLM expressed uncertainty: '{marker}'")
                break
        
        # Check page type confidence
        if entry.page_type == "OTHER":
            confidence -= 0.1
            issues.append("Page type could not be determined")
        
        # Check for empty task list on work pages
        if entry.mode == "work" and not entry.tasks:
            confidence -= 0.1
            issues.append("Work page but no tasks extracted")
        
        # Clamp confidence
        confidence = max(0.0, min(1.0, confidence))
        
        return confidence, issues

    def _add_to_review_deck(self, image_path: str, entry: JournalEntry, confidence: float, issues: List[str]):
        """Add an entry to the review deck for manual review."""
        global _review_deck
        
        review_item = ReviewItem(
            image_path=image_path,
            entry=entry,
            confidence=confidence,
            issues=issues,
            timestamp=datetime.now().isoformat()
        )
        
        # Add to deck, remove oldest if full
        if len(_review_deck) >= MAX_REVIEW_DECK_SIZE:
            _review_deck.pop(0)
        
        _review_deck.append(review_item)
        logger.info(f"Added to review deck: {image_path} (confidence: {confidence:.2f})")

    async def digitize(
        self, 
        image_path: Path, 
        use_cache: bool = True
    ) -> Tuple[JournalEntry, str, float, List[str]]:
        """
        Digitize a journal page image with complexity routing and confidence scoring.
        
        Args:
            image_path: Path to the journal page image
            use_cache: Check cache before making API call
            
        Returns:
            Tuple of (JournalEntry, complexity_level, confidence, issues)
        """
        global _result_cache

        # Check cache first
        if use_cache:
            img_hash = self._get_image_hash(image_path)
            if img_hash in _result_cache:
                logger.info(f"Cache hit for {image_path}")
                return _result_cache[img_hash], "cached", 1.0, []

        # Load and optimize image
        img = Image.open(image_path)
        img = self._optimize_image(img)
        
        # Assess complexity first
        complexity = await self.assess_complexity(img)
        
        # Choose model based on complexity
        model, max_tokens = self._choose_model(complexity)
        
        # Extract content
        logger.info(f"Extracting content from {image_path}")
        try:
            response = await model.generate_content_async(
                [EXTRACTION_PROMPT, img],
                generation_config=genai.GenerationConfig(
                    max_output_tokens=max_tokens,
                    temperature=0.2,
                )
            )
            
            raw_response = response.text
            logger.debug(f"Raw LLM response: {raw_response[:500]}...")
            
            entry = self.parser.parse(raw_response)
            
        except Exception as e:
            # Fallback to Gemini 3 Flash on error (most intelligent)
            logger.warning(f"Model failed: {e}, trying Gemini 3 Flash")
            model = self.flash_complex_model
            complexity = "fallback"
            
            response = await model.generate_content_async(
                [EXTRACTION_PROMPT, img],
                generation_config=genai.GenerationConfig(
                    max_output_tokens=4096,
                    temperature=0.2,
                )
            )
            
            raw_response = response.text
            entry = self.parser.parse(raw_response)
        
        entry.source_image = str(image_path)
        
        # Calculate confidence and identify issues
        confidence, issues = self._calculate_confidence(entry, raw_response)
        
        # Add to review deck if low confidence
        if confidence < self.CONFIDENCE_THRESHOLD:
            self._add_to_review_deck(str(image_path), entry, confidence, issues)
        
        # Cache result
        if use_cache:
            if len(_result_cache) >= MAX_CACHE_SIZE:
                _result_cache.pop(next(iter(_result_cache)))
            _result_cache[img_hash] = entry
        
        return entry, complexity, confidence, issues

    async def digitize_from_bytes(
        self, 
        image_bytes: bytes, 
        temp_path: Optional[Path] = None
    ) -> Tuple[JournalEntry, str, float, List[str]]:
        """
        Digitize a journal page from bytes (e.g., from Telegram).
        
        Args:
            image_bytes: Raw image bytes
            temp_path: Optional path to save the image
            
        Returns:
            Tuple of (JournalEntry, complexity_level, confidence, issues)
        """
        # Create image from bytes
        img = Image.open(io.BytesIO(image_bytes))
        
        # Save to temp path if provided
        if temp_path:
            temp_path.parent.mkdir(parents=True, exist_ok=True)
            img.save(temp_path)
            return await self.digitize(temp_path)
        
        # Optimize image
        img = self._optimize_image(img)
        
        # Assess complexity
        complexity = await self.assess_complexity(img)
        model, max_tokens = self._choose_model(complexity)
        
        response = await model.generate_content_async(
            [EXTRACTION_PROMPT, img],
            generation_config=genai.GenerationConfig(
                max_output_tokens=max_tokens,
                temperature=0.2,
            )
        )
        
        raw_response = response.text
        entry = self.parser.parse(raw_response)
        confidence, issues = self._calculate_confidence(entry, raw_response)
        
        return entry, complexity, confidence, issues

    async def digitize_multiple(
        self, 
        image_paths: List[Path]
    ) -> Tuple[JournalEntry, str, float, List[str]]:
        """
        Digitize multiple journal pages together as a single context.
        Useful when a single entry spans multiple pages.
        
        Args:
            image_paths: List of paths to journal page images
            
        Returns:
            Tuple of (JournalEntry, complexity_level, confidence, issues)
        """
        if len(image_paths) == 1:
            return await self.digitize(image_paths[0])
        
        logger.info(f"Processing {len(image_paths)} images together")
        
        # Load and optimize all images
        images = []
        for path in image_paths:
            img = Image.open(path)
            img = self._optimize_image(img)
            images.append(img)
        
        # Use Gemini 3 Flash for multi-page context (most intelligent + fast)
        model = self.flash_complex_model
        
        # Build multi-page prompt
        multi_page_prompt = f"""You are digitizing a MULTI-PAGE journal entry. The user has sent {len(image_paths)} pages that belong together.

Process ALL pages as a SINGLE coherent entry. Combine the content intelligently:
- If tasks span pages, merge them
- If a thought continues across pages, connect it
- Maintain chronological order
- Note page breaks with "---" in raw_text

{EXTRACTION_PROMPT}

IMPORTANT: This is {len(image_paths)} pages of the SAME entry. Output ONE combined JSON response."""

        # Build content list with all images
        content = [multi_page_prompt] + images
        
        try:
            response = await model.generate_content_async(
                content,
                generation_config=genai.GenerationConfig(
                    max_output_tokens=4096,  # More tokens for multi-page
                    temperature=0.2,
                )
            )
            
            raw_response = response.text
            logger.debug(f"Multi-page raw response: {raw_response[:500]}...")
            
            entry = self.parser.parse(raw_response)
            
        except Exception as e:
            logger.error(f"Multi-page digitization failed: {e}")
            # Fallback: process first image only
            return await self.digitize(image_paths[0])
        
        # Store all source images
        entry.source_image = ", ".join(str(p) for p in image_paths)
        
        # Calculate confidence
        confidence, issues = self._calculate_confidence(entry, raw_response)
        
        # Add to review deck if low confidence
        if confidence < self.CONFIDENCE_THRESHOLD:
            self._add_to_review_deck(entry.source_image, entry, confidence, issues)
        
        return entry, "multi-page", confidence, issues

    @staticmethod
    def get_review_deck() -> List[Dict]:
        """Get the current review deck as a list of dicts."""
        return [item.to_dict() for item in _review_deck]

    @staticmethod
    def get_review_deck_count() -> int:
        """Get the number of items in the review deck."""
        return len(_review_deck)

    @staticmethod
    def mark_reviewed(index: int) -> bool:
        """Mark a review item as reviewed."""
        if 0 <= index < len(_review_deck):
            _review_deck[index].reviewed = True
            return True
        return False

    @staticmethod
    def clear_reviewed():
        """Remove all reviewed items from the deck."""
        global _review_deck
        _review_deck = [item for item in _review_deck if not item.reviewed]

    async def check_adherence(self, entry: JournalEntry, raw_text: str) -> Tuple[float, List[str], Optional[str]]:
        """
        Check how well the user is adhering to the ARIA notation system.
        Uses Gemini Pro for deeper analysis when issues are detected.
        
        Returns:
            Tuple of (adherence_score, issues, nudge_message)
        """
        adherence_score = 1.0
        issues = []
        
        # Check for expected signifiers based on mode
        expected_signifiers = {
            "work": ["[ ]", "[x]", "[/]", "[>]", "→", "✓", "@", "RUNWAY", "STREAM", "LANDING"],
            "life": ["~", "+", "•", "?", "#", "[ ]", "[x]"],
            "learning": ["SRC:", "Q:", "A:", ">>", "->", "??", "CONCEPT:", "FORMULA:"],
        }
        
        mode = entry.mode or "life"
        mode_signifiers = expected_signifiers.get(mode, expected_signifiers["life"])
        
        # Count how many expected signifiers are present
        signifiers_found = 0
        for sig in mode_signifiers:
            if sig in raw_text:
                signifiers_found += 1
        
        signifier_ratio = signifiers_found / len(mode_signifiers) if mode_signifiers else 0
        
        # Check for common issues
        if signifier_ratio < 0.2:
            adherence_score -= 0.3
            issues.append("Very few ARIA signifiers used")
        elif signifier_ratio < 0.4:
            adherence_score -= 0.15
            issues.append("Limited use of ARIA signifiers")
        
        # Check for work mode structure
        if mode == "work":
            if "RUNWAY" not in raw_text and "STREAM" not in raw_text and "LANDING" not in raw_text:
                adherence_score -= 0.2
                issues.append("Missing RUNWAY/STREAM/LANDING structure")
            if "ANCHOR" not in raw_text and entry.page_type in ["RUNWAY", "LANDING"]:
                adherence_score -= 0.1
                issues.append("Missing ANCHOR in work session")
        
        # Check for task notation
        task_markers = ["[ ]", "[x]", "[/]", "[>]", "[-]", "[@]", "[?]"]
        has_tasks = any(marker in raw_text for marker in task_markers)
        has_plain_bullets = raw_text.count("- ") > 3 and not has_tasks
        
        if has_plain_bullets:
            adherence_score -= 0.15
            issues.append("Using plain bullets instead of task notation [ ]")
        
        # Check for domain tags
        if "#" not in raw_text:
            adherence_score -= 0.1
            issues.append("No domain tags (#Work, #Stealth, etc.)")
        
        # Check for timestamps in work mode
        if mode == "work" and entry.page_type == "STREAM":
            import re
            time_pattern = r'\d{1,2}:\d{2}'
            if not re.search(time_pattern, raw_text):
                adherence_score -= 0.1
                issues.append("STREAM page missing timestamps")
        
        adherence_score = max(0.0, min(1.0, adherence_score))
        
        # If adherence is low, use Gemini 2.5 Pro for detailed analysis and nudge
        nudge = None
        if adherence_score < 0.7 and issues:
            nudge = await self._generate_adherence_nudge(entry, raw_text, issues)
        
        return adherence_score, issues, nudge

    async def _generate_adherence_nudge(self, entry: JournalEntry, raw_text: str, issues: List[str]) -> Optional[str]:
        """
        Use Gemini 2.5 Pro (deep reasoning) to generate a helpful nudge about ARIA notation adherence.
        """
        try:
            nudge_prompt = f"""You are ARIA, a journaling assistant. The user has written a journal page but isn't fully using the ARIA notation system.

PAGE TYPE: {entry.page_type}
MODE: {entry.mode}

DETECTED ISSUES:
{chr(10).join(f"- {issue}" for issue in issues)}

RAW TEXT FROM PAGE:
{raw_text[:1500]}

Based on the ARIA system:
- Work mode uses RUNWAY (start), STREAM (during), LANDING (end)
- Tasks use [ ] open, [x] done, [>] migrated, [/] in progress
- Signifiers: → started, ✓ done, ! important, ? question, ~ feeling, + win, • idea
- Domain tags: #Work, #Stealth, #ML, #Music, #Finance, #Social

Write a SHORT, friendly nudge (2-3 sentences max) that:
1. Acknowledges what they did write
2. Gently suggests ONE specific improvement for tomorrow
3. Keeps it encouraging, not preachy

Example tone: "Nice capture today! I noticed you're using plain bullets - try [ ] for tasks so I can track them for you. Tomorrow, maybe start with ANCHOR: to set your focus?"

Write the nudge:"""

            response = await self.pro_model.generate_content_async(
                nudge_prompt,
                generation_config=genai.GenerationConfig(
                    max_output_tokens=150,
                    temperature=0.7,
                )
            )
            
            return response.text.strip()
            
        except Exception as e:
            logger.error(f"Error generating adherence nudge: {e}")
            return None
