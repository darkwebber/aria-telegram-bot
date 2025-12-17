"""
Obsidian note templates for ARIA Analog Workflow System.
Mode-specific templates for Work, Life, and Learning.
"""

from datetime import datetime
from pathlib import Path
from digitizer.parser import JournalEntry


class NoteTemplates:
    """Templates for generating Obsidian markdown notes based on page type and mode."""

    @staticmethod
    def _get_source_image(entry: JournalEntry) -> str:
        """Get relative path to source image."""
        if entry.source_image:
            first_image = entry.source_image.split(",", 1)[0].strip()
            img_name = Path(first_image).name
            return f"ARIA/_attachments/journal-scans/{img_name}"
        return ""

    @staticmethod
    def _linkify_cross_reference(entry: JournalEntry, ref: str) -> str:
        import re
        r = (ref or "").strip()
        if not r:
            return ""

        # Handle ^ prefix references
        if r.startswith("^"):
            token = r[1:].strip()
            
            # Meeting references: ^E2
            if token.startswith("E") and len(token) > 1 and token[1:].isdigit():
                # Prefer in-note link if the meeting is present in this entry
                if any(getattr(e, "id", None) == token for e in getattr(entry, "events", []) or []):
                    return f"[[#^{token}|{r}]]"
                return f"[[{entry.date_str}#^{token}|{r}]]"

            # In-note task/thread references: ^M2.1, ^T3, ^N1
            m_task = re.match(r"^((?:M|T|N)\d+(?:\.\d+)*)$", token)
            if m_task:
                task_id = m_task.group(1)
                if any(getattr(t, "id", None) == task_id for t in getattr(entry, "tasks", []) or []):
                    return f"[[#^{task_id}|{r}]]"
                return f"[[{entry.date_str}#^{task_id}|{r}]]"

            # Cross-day task/thread reference: ^ 17-12-25:T2 or ^ 17-12-25:M4.2
            m = re.match(r"^(\d{1,2})-(\d{1,2})-(\d{2}):(\w\d+(?:\.\d+)*)$", token)
            if m:
                dd, mm, yy, block = m.groups()
                yyyy = int(yy)
                yyyy = 2000 + yyyy if yyyy < 70 else 1900 + yyyy
                date_str = f"{yyyy:04d}-{int(mm):02d}-{int(dd):02d}"
                return f"[[{date_str}#^{block}|{r}]]"
            
            # Same notebook page reference: ^ p.42
            m_page = re.match(r"^p\.(\d+)$", token)
            if m_page:
                # Can't link to physical page, just format nicely
                return f"*{r}*"
            
            # Other notebook reference: ^ Work:p.12 or ^ Life:Dec-15
            m_notebook = re.match(r"^(\w+):(.+)$", token)
            if m_notebook:
                notebook, page_ref = m_notebook.groups()
                return f"*{r}* ({notebook} notebook)"
            
            # External references: ^ Slack:#channel, ^ Doc:Name, ^ Code:path/file
            if ":" in token:
                return f"*{r}*"

        return r

    @staticmethod
    def _frontmatter(entry: JournalEntry) -> str:
        """Generate YAML frontmatter."""
        domains_yaml = ", ".join(entry.domain_tags) if entry.domain_tags else ""
        source_image = NoteTemplates._get_source_image(entry)
        energy = entry.energy_level if entry.energy_level else ""
        
        return f"""---
date: {entry.date_str}
page_type: {entry.page_type}
mode: {entry.mode}
domains: [{domains_yaml}]
mood: {entry.mood}
energy: {energy}
source_image: {source_image}
created: {entry.created_at.isoformat()}
---"""

    @staticmethod
    def generate_note(entry: JournalEntry) -> str:
        """Generate appropriate note based on page type."""
        page_type = entry.page_type.upper()
        
        # Work mode pages
        if page_type == "RUNWAY":
            return NoteTemplates.runway_note(entry)
        elif page_type == "STREAM":
            return NoteTemplates.stream_note(entry)
        elif page_type == "LANDING":
            return NoteTemplates.landing_note(entry)
        
        # Life mode pages
        elif page_type == "LIFE":
            return NoteTemplates.life_note(entry)
        elif page_type == "WEEKLY":
            return NoteTemplates.weekly_note(entry)
        elif page_type == "MONTHLY":
            return NoteTemplates.monthly_note(entry)
        elif page_type == "FINANCE":
            return NoteTemplates.finance_note(entry)
        
        # Learning mode pages
        elif page_type == "STUDY":
            return NoteTemplates.study_note(entry)
        elif page_type == "CONCEPT":
            return NoteTemplates.concept_note(entry)
        elif page_type == "MATH":
            return NoteTemplates.math_note(entry)
        elif page_type == "DIAGRAM":
            return NoteTemplates.diagram_note(entry)
        
        # Default
        else:
            return NoteTemplates.daily_note(entry)

    # =========================================================================
    # WORK MODE TEMPLATES
    # =========================================================================

    @staticmethod
    def runway_note(entry: JournalEntry) -> str:
        """Generate RUNWAY note (start of work session)."""
        frontmatter = NoteTemplates._frontmatter(entry)
        
        # Ensure energy_level is an int
        energy = entry.energy_level
        if isinstance(energy, str):
            try:
                energy = int(energy)
            except (ValueError, TypeError):
                energy = 3
        energy = energy or 3
        energy = max(1, min(5, energy))  # Clamp to 1-5
        energy_display = "●" * energy + "○" * (5 - energy)
        
        must_items = "\n".join(f"- [ ] {item}" for item in entry.must_items) if entry.must_items else "*No MUST items*"
        events = entry.events_formatted if entry.events else "*No fixed meetings*"
        
        # Build additional sections for STREAM content (tasks, insights, etc.)
        additional_sections = []
        
        if entry.tasks:
            additional_sections.append(f"## Tasks\n{entry.tasks_formatted}")
            
        if entry.key_insights:
            additional_sections.append(f"## Key Insights\n{entry.insights_formatted}")
            
        if entry.questions:
            additional_sections.append(f"## Blockers & Questions\n{entry.questions_formatted}")
            
        if entry.parking_lot:
            additional_sections.append(f"## Parking Lot\n{entry.parking_lot_formatted}")
            
        additional_content = "\n\n".join(additional_sections)
        
        return f"""{frontmatter}

# RUNWAY - {entry.date_str}

**Energy:** {energy_display}

## Anchor
> {entry.anchor or "*No anchor set*"}

## MUST (Max 3)
{must_items}

## Fixed
{events}

{additional_content}

## Summary
{entry.summary}

## Raw Transcription
{entry.raw_text}

---
*Digitized from handwritten journal via ARIA Bot*
"""

    @staticmethod
    def stream_note(entry: JournalEntry) -> str:
        """Generate STREAM note (during work)."""
        frontmatter = NoteTemplates._frontmatter(entry)

        # Prefer v4 structured stream items when available
        stream_table = ""
        if getattr(entry, "stream_items", None):
            rows = []
            for si in entry.stream_items:
                time = si.time or ""
                action = si.action or ""
                content = (si.content or "").replace("\n", " ").strip()
                # Link to meeting block if present
                if si.event_id:
                    content = f"{content} [[#^{si.event_id}|^@{si.event_id}]]" if content else f"[[#^{si.event_id}|^@{si.event_id}]]"
                # Link to task blocks if present
                if si.task_ids:
                    task_links = " ".join(f"[[#^{tid}|^{tid}]]" for tid in si.task_ids if tid)
                    content = f"{content} {task_links}".strip()
                rows.append(f"| {time} | {action} | {content} |")

            if rows:
                stream_table = "\n".join([
                    "## Stream (v4)",
                    "| Time | Action | Content |",
                    "| --- | --- | --- |",
                    *rows,
                ])
        
        # Build sections
        sections = []

        if stream_table:
            sections.append(stream_table)

        if entry.events:
            sections.append(f"## Events & Meetings\n{entry.events_formatted}")
        
        if entry.quotes:
            sections.append(f"## Quotes\n{entry.quotes_formatted}")
        
        if entry.tasks:
            sections.append(f"## Tasks\n{entry.tasks_formatted}")
        
        if entry.key_insights:
            sections.append(f"## Key Insights\n{entry.insights_formatted}")
        
        if entry.questions:
            sections.append(f"## Blockers & Questions\n{entry.questions_formatted}")

        # v4 explicit waiting/comms sections (if extracted)
        if getattr(entry, "waits", None):
            waits = "\n".join(f"- {w}" for w in entry.waits) if entry.waits else ""
            if waits:
                sections.append(f"## Waiting\n{waits}")

        if getattr(entry, "comms", None):
            comms = "\n".join(f"- {c}" for c in entry.comms) if entry.comms else ""
            if comms:
                sections.append(f"## Comms\n{comms}")
        
        if entry.parking_lot:
            sections.append(f"## Parking Lot\n{entry.parking_lot_formatted}")
        
        if entry.feelings:
            sections.append(f"## Energy & Feelings\n{entry.feelings_formatted}")

        if entry.cross_references:
            refs = "\n".join(
                f"- {NoteTemplates._linkify_cross_reference(entry, ref)}" for ref in entry.cross_references
            )
            sections.append(f"## References\n{refs}")
        
        sections_text = "\n\n".join(sections) if sections else ""
        
        return f"""{frontmatter}

# STREAM - {entry.date_str}

## Summary
{entry.summary}

{sections_text}

## Raw Transcription
{entry.raw_text}

## People
{entry.people_links}

---
*Digitized from handwritten journal via ARIA Bot*
"""

    @staticmethod
    def landing_note(entry: JournalEntry) -> str:
        """Generate LANDING note (end of work session)."""
        frontmatter = NoteTemplates._frontmatter(entry)
        
        # Anchor status emoji
        status_emoji = {"done": "✓", "partial": "◐", "missed": "✗"}.get(entry.anchor_status or "", "")
        
        # Filter tasks by state
        done_tasks = [t for t in entry.tasks if t.state == "done"]
        carrying_tasks = [t for t in entry.tasks if t.state in ["in_progress", "migrated", "blocked"]]
        
        done_formatted = "\n".join(t.to_markdown() for t in done_tasks) if done_tasks else "*Nothing completed*"
        carrying_formatted = "\n".join(t.to_markdown() for t in carrying_tasks) if carrying_tasks else "*Nothing carrying*"
        
        return f"""{frontmatter}

# LANDING - {entry.date_str}

## Anchor Status
{status_emoji} {entry.anchor or "*No anchor*"} — {entry.anchor_status or "unknown"}

## Done
{done_formatted}

## Carrying
{carrying_formatted}

## Tomorrow's Anchor
> {entry.tomorrows_anchor or "*Not set*"}

## Summary
{entry.summary}

## Raw Transcription
{entry.raw_text}

---
*Digitized from handwritten journal via ARIA Bot*
"""

    # =========================================================================
    # LIFE MODE TEMPLATES
    # =========================================================================

    @staticmethod
    def life_note(entry: JournalEntry) -> str:
        """Generate LIFE note (freeform daily capture)."""
        frontmatter = NoteTemplates._frontmatter(entry)
        
        sections = []
        
        if entry.feelings:
            sections.append(f"## Feelings\n{entry.feelings_formatted}")
        
        if entry.wins:
            sections.append(f"## Wins & Gratitude\n{entry.wins_formatted}")
        
        if entry.tasks:
            sections.append(f"## Tasks\n{entry.tasks_formatted}")
        
        if entry.key_insights:
            sections.append(f"## Insights\n{entry.insights_formatted}")
        
        if entry.questions:
            sections.append(f"## Questions\n{entry.questions_formatted}")
        
        if entry.parking_lot:
            sections.append(f"## Ideas (Parking Lot)\n{entry.parking_lot_formatted}")
        
        sections_text = "\n\n".join(sections) if sections else ""
        
        return f"""{frontmatter}

# {entry.date_str}

## Summary
{entry.summary}

{sections_text}

## Raw Transcription
{entry.raw_text}

## People
{entry.people_links}

---
*Digitized from handwritten journal via ARIA Bot*
"""

    @staticmethod
    def weekly_note(entry: JournalEntry) -> str:
        """Generate WEEKLY note (weekly check-in)."""
        frontmatter = NoteTemplates._frontmatter(entry)
        
        felt_good = "\n".join(f"- + {item}" for item in entry.felt_good) if entry.felt_good else "*Nothing noted*"
        felt_hard = "\n".join(f"- - {item}" for item in entry.felt_hard) if entry.felt_hard else "*Nothing noted*"
        
        stealth_section = ""
        if entry.stealth_hours or entry.stealth_progress:
            stealth_section = f"""## Stealth Check
- **Hours:** {entry.stealth_hours or "?"}
- **Progress:** {entry.stealth_progress or "unknown"}
"""
        
        people_section = ""
        if entry.people_connected or entry.people_missed:
            connected = ", ".join(f"[[ARIA/People/{p}|{p}]]" for p in entry.people_connected) if entry.people_connected else "None"
            missed = ", ".join(f"[[ARIA/People/{p}|{p}]]" for p in entry.people_missed) if entry.people_missed else "None"
            people_section = f"""## People
- **Connected with:** {connected}
- **Missing:** {missed}
"""
        
        return f"""{frontmatter}

# Week of {entry.date_str}

## How Was This Week?
**{entry.week_summary_word or entry.mood}**

## What Felt Good
{felt_good}

## What Felt Hard
{felt_hard}

{stealth_section}
{people_section}
## Next Week Intention
> {entry.next_intention or "*Not set*"}

## Raw Transcription
{entry.raw_text}

---
*Digitized from handwritten journal via ARIA Bot*
"""

    @staticmethod
    def monthly_note(entry: JournalEntry) -> str:
        """Generate MONTHLY note (monthly reflection)."""
        frontmatter = NoteTemplates._frontmatter(entry)
        
        patterns = "\n".join(f"- {p}" for p in entry.patterns_noticed) if entry.patterns_noticed else "*None identified*"
        
        runway_section = ""
        if entry.runway_current or entry.runway_months:
            runway_section = f"""## Runway Check
- **Current:** ₹{entry.runway_current:,.0f if entry.runway_current else "?"}
- **Months:** {entry.runway_months or "?"}
- **On track to quit:** {entry.on_track_to_quit or "unknown"}
"""
        
        return f"""{frontmatter}

# {entry.date_str[:7]} Monthly Review

## One Sentence
> {entry.one_sentence or entry.summary}

{runway_section}
## What Felt Alive
{entry.what_felt_alive or "*Not noted*"}

## What Felt Dead
{entry.what_felt_dead or "*Not noted*"}

## Patterns Noticed
{patterns}

## Next Month Intention
> {entry.next_intention or "*Not set*"}

## Raw Transcription
{entry.raw_text}

---
*Digitized from handwritten journal via ARIA Bot*
"""

    @staticmethod
    def finance_note(entry: JournalEntry) -> str:
        """Generate FINANCE note (money tracking)."""
        frontmatter = NoteTemplates._frontmatter(entry)
        
        # Calculate totals
        total_in = sum(t.amount for t in entry.transactions if t.type == "IN")
        total_out = sum(t.amount for t in entry.transactions if t.type == "OUT")
        total_inv = sum(t.amount for t in entry.transactions if t.type == "INV")
        
        # Group by category
        by_category = {}
        for t in entry.transactions:
            if t.type == "OUT":
                by_category[t.category] = by_category.get(t.category, 0) + t.amount
        
        category_breakdown = "\n".join(
            f"- **{cat}:** ₹{amt:,.0f}" for cat, amt in sorted(by_category.items(), key=lambda x: -x[1])
        ) if by_category else "*No expenses*"
        
        return f"""{frontmatter}

# Finance - {entry.date_str}

## Summary
- **Total In:** ₹{total_in:,.0f}
- **Total Out:** ₹{total_out:,.0f}
- **Invested:** ₹{total_inv:,.0f}
- **Net:** ₹{total_in - total_out:,.0f}

## By Category
{category_breakdown}

## Transactions
{entry.transactions_formatted}

## Runway
{f"**{entry.runway_months:.1f} months**" if entry.runway_months else "*Not calculated*"}

## Raw Transcription
{entry.raw_text}

---
*Digitized from handwritten journal via ARIA Bot*
"""

    # =========================================================================
    # LEARNING MODE TEMPLATES
    # =========================================================================

    @staticmethod
    def study_note(entry: JournalEntry) -> str:
        """Generate STUDY note (study session)."""
        frontmatter = NoteTemplates._frontmatter(entry)
        
        sections = []
        
        if entry.study_source:
            sections.append(f"**Source:** {entry.study_source}")
        
        if entry.concepts:
            sections.append(f"## Concepts\n{entry.concepts_formatted}")
        
        if entry.formulas:
            sections.append(f"## Formulas\n{entry.formulas_formatted}")
        
        if entry.equations:
            sections.append(f"## Equations\n{entry.equations_formatted}")
        
        if entry.diagrams:
            sections.append(f"## Diagrams\n{entry.diagrams_formatted}")
        
        if entry.proofs:
            sections.append(f"## Proofs\n{entry.proofs_formatted}")
        
        if entry.algorithms:
            sections.append(f"## Algorithms\n{entry.algorithms_formatted}")
        
        if entry.key_insights:
            sections.append(f"## Insights (>>)\n{entry.insights_formatted}")
        
        if entry.qa_pairs:
            sections.append(f"## Q&A\n{entry.qa_pairs_formatted}")
        
        if entry.confusions:
            sections.append(f"## Confusions (??)\n{entry.confusions_formatted}")
        
        if entry.cross_references:
            refs = "\n".join(f"- {ref}" for ref in entry.cross_references)
            sections.append(f"## Connections (->)\n{refs}")
        
        sections_text = "\n\n".join(sections) if sections else ""
        
        next_study = f"\n## Next\n> {entry.next_study}" if entry.next_study else ""
        
        return f"""{frontmatter}

# Study - {entry.date_str}

{sections_text}

## Summary
{entry.summary}
{next_study}

## Raw Transcription
{entry.raw_text}

---
*Digitized from handwritten journal via ARIA Bot*
"""

    @staticmethod
    def concept_note(entry: JournalEntry) -> str:
        """Generate CONCEPT note (concept card)."""
        frontmatter = NoteTemplates._frontmatter(entry)
        
        # Use first concept as main, or create from summary
        if entry.concepts:
            main_concept = entry.concepts[0]
            concept_content = main_concept.to_markdown()
        else:
            concept_content = f"## Definition\n{entry.summary}"
        
        return f"""{frontmatter}

# Concept: {entry.domain_tags[0] if entry.domain_tags else "Unknown"}

{concept_content}

## Raw Transcription
{entry.raw_text}

---
*Digitized from handwritten journal via ARIA Bot*
"""

    @staticmethod
    def math_note(entry: JournalEntry) -> str:
        """Generate MATH note (mathematical derivations, proofs, equations)."""
        frontmatter = NoteTemplates._frontmatter(entry)
        
        sections = []
        
        if entry.study_source:
            sections.append(f"**Source:** {entry.study_source}")
        
        if entry.formulas:
            sections.append(f"## Formulas\n{entry.formulas_formatted}")
        
        if entry.equations:
            sections.append(f"## Equations\n{entry.equations_formatted}")
        
        if entry.proofs:
            sections.append(f"## Proofs\n{entry.proofs_formatted}")
        
        if entry.algorithms:
            sections.append(f"## Algorithms\n{entry.algorithms_formatted}")
        
        if entry.concepts:
            sections.append(f"## Related Concepts\n{entry.concepts_formatted}")
        
        if entry.key_insights:
            sections.append(f"## Insights\n{entry.insights_formatted}")
        
        if entry.confusions:
            sections.append(f"## Still Unclear (??)\n{entry.confusions_formatted}")
        
        if entry.qa_pairs:
            sections.append(f"## Q&A\n{entry.qa_pairs_formatted}")
        
        sections_text = "\n\n".join(sections) if sections else ""
        
        next_study = f"\n## Next\n> {entry.next_study}" if entry.next_study else ""
        
        return f"""{frontmatter}

# Math - {entry.date_str}

{sections_text}

## Summary
{entry.summary}
{next_study}

## Raw Transcription
{entry.raw_text}

---
*Digitized from handwritten journal via ARIA Bot*
"""

    @staticmethod
    def diagram_note(entry: JournalEntry) -> str:
        """Generate DIAGRAM note (ML architecture, system diagrams)."""
        frontmatter = NoteTemplates._frontmatter(entry)
        
        sections = []
        
        if entry.study_source:
            sections.append(f"**Source:** {entry.study_source}")
        
        if entry.diagrams:
            sections.append(f"## Diagrams\n{entry.diagrams_formatted}")
        
        if entry.concepts:
            sections.append(f"## Related Concepts\n{entry.concepts_formatted}")
        
        if entry.formulas:
            sections.append(f"## Related Formulas\n{entry.formulas_formatted}")
        
        if entry.key_insights:
            sections.append(f"## Insights\n{entry.insights_formatted}")
        
        if entry.confusions:
            sections.append(f"## Questions (??)\n{entry.confusions_formatted}")
        
        if entry.cross_references:
            refs = "\n".join(f"- {ref}" for ref in entry.cross_references)
            sections.append(f"## Connections\n{refs}")
        
        sections_text = "\n\n".join(sections) if sections else ""
        
        next_study = f"\n## Next\n> {entry.next_study}" if entry.next_study else ""
        
        return f"""{frontmatter}

# Diagram - {entry.date_str}

{sections_text}

## Summary
{entry.summary}
{next_study}

## Raw Transcription
{entry.raw_text}

---
*Digitized from handwritten journal via ARIA Bot*
"""

    # =========================================================================
    # DEFAULT / LEGACY TEMPLATE
    # =========================================================================

    @staticmethod
    def daily_note(entry: JournalEntry) -> str:
        """Generate a generic daily note (fallback)."""
        frontmatter = NoteTemplates._frontmatter(entry)
        
        return f"""{frontmatter}

# {entry.date_str} - {entry.page_type}

## Summary
{entry.summary}

## Raw Transcription
{entry.raw_text}

## Tasks
{entry.tasks_formatted}

## Key Insights
{entry.insights_formatted}

## Questions
{entry.questions_formatted}

## People
{entry.people_links}

---
*Digitized from handwritten journal via ARIA Bot*
"""

    # =========================================================================
    # META TEMPLATES
    # =========================================================================

    @staticmethod
    def person_note(name: str, first_mention_date: str, context: str = "") -> str:
        """Generate a person note."""
        return f"""---
name: {name}
first_mentioned: {first_mention_date}
created: {datetime.now().isoformat()}
---

# {name}

## About
*Add notes about this person here*

## Mentions
- [[ARIA/Daily/{first_mention_date}]] - First mention
{f"  - Context: {context}" if context else ""}

## Notes
*Add personal notes, reminders, or context about your relationship*

---
*Auto-created by ARIA Bot*
"""

    @staticmethod
    def life_profile_template() -> str:
        """Generate the initial Life Profile template."""
        return f"""---
last_updated: {datetime.now().isoformat()}
---

# Life Profile

## Current State
- **Primary Focus:** *To be discovered from journal entries*
- **Energy Pattern:** *To be discovered*
- **Current Mood Trend:** *To be discovered*

## Goals & Progress
*Goals will be extracted from journal entries*

## Relationships
### Priority People
*People frequently mentioned will appear here*

### Recent Connections
*Recent interactions will be logged here*

## Patterns I've Noticed
*Patterns will be identified over time*

## Financial Runway
- **Current:** *To be tracked*
- **Target:** *6 months burn*
- **ETA to quit:** *To be calculated*

## Values (extracted from decisions)
*Values will be inferred from journal content*

---
*Auto-updated weekly from journal entries*
"""

    @staticmethod
    def weekly_summary_template() -> str:
        """Generate the weekly summaries template."""
        return f"""---
created: {datetime.now().isoformat()}
---

# Weekly Summaries

*Weekly summaries will be appended here*

---
"""

    @staticmethod
    def connection_log_template() -> str:
        """Generate the connection log template."""
        return f"""---
created: {datetime.now().isoformat()}
type: log
---

# Connection Log

*ARIA discovers connections between your journal entries nightly.*

## How Connections Work

The nightly job (2 AM) analyzes your recent entries and finds:
- **PERSON:** Same people mentioned across entries
- **THEME:** Recurring topics or domains
- **PATTERN:** Behavioral or emotional patterns
- **FOLLOW_UP:** Questions that got answered later
- **PROGRESS:** Evolution of projects or goals

## Recent Connections

*Connections will appear here as ARIA processes your entries.*

---

| Date | Source | Target | Type | Explanation |
|------|--------|--------|------|-------------|
| - | - | - | - | *No connections yet* |

---

*Updated nightly by ARIA bot*
"""
