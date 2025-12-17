"""
Parser for extracted journal data using the ARIA Analog Workflow System.
"""

import json
import re
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from datetime import date, datetime


@dataclass
class Task:
    text: str
    state: str  # open, in_progress, done, migrated, dropped, delegated, blocked
    signifier: str = "[ ]"
    id: Optional[str] = None
    delegated_to: Optional[str] = None
    migrated_to: Optional[str] = None

    def to_markdown(self) -> str:
        """Convert task to Obsidian markdown checkbox format."""
        state_map = {
            "open": "- [ ]",
            "in_progress": "- [/]",
            "done": "- [x]",
            "migrated": "- [>]",
            "dropped": "- [-]",
            "delegated": "- [@]",
            "blocked": "- [?]",
        }
        prefix = state_map.get(self.state, "- [ ]")
        suffix = f" ([[ARIA/People/{self.delegated_to}|{self.delegated_to}]])" if self.delegated_to else ""
        migrate_suffix = f" → {self.migrated_to}" if (self.state == "migrated" and self.migrated_to) else ""
        block_id = f" ^{self.id}" if self.id else ""
        return f"{prefix} {self.text}{suffix}{migrate_suffix}{block_id}"


@dataclass
class Event:
    name: str
    time: Optional[str] = None
    id: Optional[str] = None
    people: List[str] = field(default_factory=list)
    notes: str = ""
    rescheduled_to: Optional[str] = None

    def to_markdown(self) -> str:
        time_str = f"**{self.time}** " if self.time else ""
        if self.people:
            people_links = ", ".join(f"[[ARIA/People/{p}|{p}]]" for p in self.people)
            people_str = f" w/ {people_links}"
        else:
            people_str = ""
        id_str = f"@{self.id} " if self.id else "@"
        resched = f" [>] → {self.rescheduled_to}" if self.rescheduled_to else ""
        block_id = f" ^{self.id}" if self.id else ""
        return f"- {time_str}{id_str}{self.name}{people_str}{resched}{block_id}"


@dataclass
class StreamItem:
    time: Optional[str] = None
    content: str = ""
    action: Optional[str] = None
    task_ids: List[str] = field(default_factory=list)
    event_id: Optional[str] = None


@dataclass
class Quote:
    speaker: str
    text: str

    def to_markdown(self) -> str:
        speaker = self.speaker or ""
        speaker_md = f"[[ARIA/People/{speaker}|{speaker}]]" if speaker else ""
        suffix = f" — *{speaker_md}*" if speaker_md else ""
        return f'> "{self.text}"{suffix}'


@dataclass
class Transaction:
    type: str  # IN, OUT, TFR, INV
    amount: float
    category: str
    note: str = ""

    def to_markdown(self) -> str:
        return f"- **{self.type}** ₹{self.amount:,.0f} | {self.category} | {self.note}"


@dataclass
class Concept:
    name: str
    what: str = ""
    why: str = ""
    how: str = ""
    connects_to: List[str] = field(default_factory=list)
    source: str = ""

    def to_markdown(self) -> str:
        lines = [f"### {self.name}"]
        if self.what:
            lines.append(f"**What:** {self.what}")
        if self.why:
            lines.append(f"**Why:** {self.why}")
        if self.how:
            lines.append(f"**How:** {self.how}")
        if self.connects_to:
            links = ", ".join(f"[[{c}]]" for c in self.connects_to)
            lines.append(f"**Connects to:** {links}")
        if self.source:
            lines.append(f"**Source:** {self.source}")
        return "\n".join(lines)


@dataclass
class QAPair:
    question: str
    answer: str

    def to_markdown(self) -> str:
        return f"**Q:** {self.question}\n**A:** {self.answer}"


@dataclass
class Formula:
    """Mathematical formula with LaTeX and plain text representations."""
    name: str
    latex: str = ""
    plain: str = ""
    description: str = ""
    variables: Dict[str, str] = field(default_factory=dict)

    def to_markdown(self) -> str:
        lines = [f"### {self.name}"]
        if self.latex:
            lines.append(f"$$\n{self.latex}\n$$")
        elif self.plain:
            lines.append(f"`{self.plain}`")
        if self.description:
            lines.append(f"*{self.description}*")
        if self.variables:
            var_list = ", ".join(f"${k}$: {v}" for k, v in self.variables.items())
            lines.append(f"**Variables:** {var_list}")
        return "\n".join(lines)


@dataclass
class Equation:
    """Inline or block equation."""
    latex: str = ""
    plain: str = ""
    context: str = ""

    def to_markdown(self) -> str:
        eq = f"$${self.latex}$$" if self.latex else f"`{self.plain}`"
        if self.context:
            return f"{eq}\n*{self.context}*"
        return eq


@dataclass
class Diagram:
    """ML architecture or system diagram."""
    name: str
    type: str = ""  # architecture, flowchart, dataflow, comparison, timeline
    components: List[str] = field(default_factory=list)
    connections: List[str] = field(default_factory=list)
    description: str = ""

    def to_markdown(self) -> str:
        lines = [f"### {self.name}"]
        if self.type:
            lines.append(f"**Type:** {self.type}")
        if self.description:
            lines.append(f"\n{self.description}")
        if self.components:
            lines.append("\n**Components:**")
            for comp in self.components:
                lines.append(f"- {comp}")
        if self.connections:
            lines.append("\n**Connections:**")
            lines.append("```mermaid")
            lines.append("graph LR")
            for conn in self.connections:
                # Try to parse "A -> B: label" format
                if " -> " in conn:
                    parts = conn.split(" -> ", 1)
                    if ": " in parts[1]:
                        target, label = parts[1].split(": ", 1)
                        lines.append(f"    {parts[0]} -->|{label}| {target}")
                    else:
                        lines.append(f"    {parts[0]} --> {parts[1]}")
                else:
                    lines.append(f"    {conn}")
            lines.append("```")
        return "\n".join(lines)


@dataclass
class Proof:
    """Mathematical proof."""
    theorem: str
    steps: List[str] = field(default_factory=list)
    conclusion: str = ""

    def to_markdown(self) -> str:
        lines = [f"**Theorem:** {self.theorem}", ""]
        lines.append("**Proof:**")
        for i, step in enumerate(self.steps, 1):
            lines.append(f"{i}. {step}")
        if self.conclusion:
            lines.append(f"\n∴ {self.conclusion} ∎")
        return "\n".join(lines)


@dataclass
class Algorithm:
    """Algorithm or pseudocode."""
    name: str
    pseudocode: str = ""
    complexity: str = ""
    description: str = ""

    def to_markdown(self) -> str:
        lines = [f"### {self.name}"]
        if self.description:
            lines.append(f"*{self.description}*")
        if self.complexity:
            lines.append(f"**Complexity:** {self.complexity}")
        if self.pseudocode:
            lines.append("\n```")
            lines.append(self.pseudocode)
            lines.append("```")
        return "\n".join(lines)


@dataclass
class JournalEntry:
    # Core fields
    date: Optional[date]
    page_type: str  # RUNWAY, STREAM, LANDING, LIFE, WEEKLY, MONTHLY, FINANCE, STUDY, CONCEPT, OTHER
    mode: str  # work, life, learning
    domain_tags: List[str]
    raw_text: str
    summary: str

    stream_items: List[StreamItem] = field(default_factory=list)
    comms: List[str] = field(default_factory=list)
    waits: List[str] = field(default_factory=list)
    
    # Common extracted items
    tasks: List[Task] = field(default_factory=list)
    events: List[Event] = field(default_factory=list)
    quotes: List[Quote] = field(default_factory=list)
    key_insights: List[str] = field(default_factory=list)
    parking_lot: List[str] = field(default_factory=list)
    wins: List[str] = field(default_factory=list)
    questions: List[str] = field(default_factory=list)
    feelings: List[str] = field(default_factory=list)
    confusions: List[str] = field(default_factory=list)
    people_mentioned: List[str] = field(default_factory=list)
    cross_references: List[str] = field(default_factory=list)
    
    # Mood and energy
    mood: str = "neutral"
    energy_level: Optional[int] = None
    
    # Work-specific (RUNWAY/STREAM/LANDING)
    anchor: Optional[str] = None
    anchor_status: Optional[str] = None  # done, partial, missed
    must_items: List[str] = field(default_factory=list)
    tomorrows_anchor: Optional[str] = None
    
    # Finance-specific
    transactions: List[Transaction] = field(default_factory=list)
    runway_months: Optional[float] = None
    total_in: Optional[float] = None
    total_out: Optional[float] = None
    
    # Learning-specific
    study_source: Optional[str] = None
    concepts: List[Concept] = field(default_factory=list)
    qa_pairs: List[QAPair] = field(default_factory=list)
    formulas: List["Formula"] = field(default_factory=list)
    equations: List["Equation"] = field(default_factory=list)
    diagrams: List["Diagram"] = field(default_factory=list)
    proofs: List["Proof"] = field(default_factory=list)
    algorithms: List["Algorithm"] = field(default_factory=list)
    next_study: Optional[str] = None
    
    # Weekly-specific
    week_summary_word: Optional[str] = None
    felt_good: List[str] = field(default_factory=list)
    felt_hard: List[str] = field(default_factory=list)
    stealth_hours: Optional[float] = None
    stealth_progress: Optional[str] = None  # yes, no, stuck
    people_connected: List[str] = field(default_factory=list)
    people_missed: List[str] = field(default_factory=list)
    next_intention: Optional[str] = None
    
    # Monthly-specific
    one_sentence: Optional[str] = None
    runway_current: Optional[float] = None
    on_track_to_quit: Optional[str] = None
    what_felt_alive: Optional[str] = None
    what_felt_dead: Optional[str] = None
    patterns_noticed: List[str] = field(default_factory=list)
    
    # Metadata
    source_image: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)

    @property
    def date_str(self) -> str:
        if self.date:
            return self.date.strftime("%Y-%m-%d")
        return datetime.now().strftime("%Y-%m-%d")

    @property
    def tags_formatted(self) -> str:
        return ", ".join(f"#{tag}" for tag in self.domain_tags)

    @property
    def tasks_formatted(self) -> str:
        if not self.tasks:
            return "*No tasks found*"
        return "\n".join(task.to_markdown() for task in self.tasks)

    @property
    def events_formatted(self) -> str:
        if not self.events:
            return "*No events*"
        return "\n".join(event.to_markdown() for event in self.events)

    @property
    def quotes_formatted(self) -> str:
        if not self.quotes:
            return ""
        return "\n\n".join(quote.to_markdown() for quote in self.quotes)

    @property
    def insights_formatted(self) -> str:
        if not self.key_insights:
            return "*No key insights found*"
        return "\n".join(f"* {insight}" for insight in self.key_insights)

    @property
    def wins_formatted(self) -> str:
        if not self.wins:
            return ""
        return "\n".join(f"- + {win}" for win in self.wins)

    @property
    def feelings_formatted(self) -> str:
        if not self.feelings:
            return ""
        return "\n".join(f"- ~ {feeling}" for feeling in self.feelings)

    @property
    def parking_lot_formatted(self) -> str:
        if not self.parking_lot:
            return ""
        return "\n".join(f"- • {idea}" for idea in self.parking_lot)

    @property
    def questions_formatted(self) -> str:
        if not self.questions:
            return "*No questions found*"
        return "\n".join(f"- ? {q}" for q in self.questions)

    @property
    def confusions_formatted(self) -> str:
        if not self.confusions:
            return ""
        return "\n".join(f"- ?? {c}" for c in self.confusions)

    @property
    def people_links(self) -> str:
        if not self.people_mentioned:
            return "*No people mentioned*"
        return ", ".join(f"[[ARIA/People/{name}|{name}]]" for name in self.people_mentioned)

    @property
    def transactions_formatted(self) -> str:
        if not self.transactions:
            return "*No transactions*"
        return "\n".join(t.to_markdown() for t in self.transactions)

    @property
    def concepts_formatted(self) -> str:
        if not self.concepts:
            return ""
        return "\n\n".join(c.to_markdown() for c in self.concepts)

    @property
    def qa_pairs_formatted(self) -> str:
        if not self.qa_pairs:
            return ""
        return "\n\n".join(qa.to_markdown() for qa in self.qa_pairs)

    @property
    def formulas_formatted(self) -> str:
        if not self.formulas:
            return ""
        return "\n\n".join(f.to_markdown() for f in self.formulas)

    @property
    def equations_formatted(self) -> str:
        if not self.equations:
            return ""
        return "\n\n".join(eq.to_markdown() for eq in self.equations)

    @property
    def diagrams_formatted(self) -> str:
        if not self.diagrams:
            return ""
        return "\n\n".join(d.to_markdown() for d in self.diagrams)

    @property
    def proofs_formatted(self) -> str:
        if not self.proofs:
            return ""
        return "\n\n".join(p.to_markdown() for p in self.proofs)

    @property
    def algorithms_formatted(self) -> str:
        if not self.algorithms:
            return ""
        return "\n\n".join(a.to_markdown() for a in self.algorithms)

    def math_summary(self) -> str:
        """Return a summary of math/ML content."""
        parts = []
        if self.formulas:
            parts.append(f"{len(self.formulas)} formulas")
        if self.equations:
            parts.append(f"{len(self.equations)} equations")
        if self.diagrams:
            parts.append(f"{len(self.diagrams)} diagrams")
        if self.proofs:
            parts.append(f"{len(self.proofs)} proofs")
        if self.algorithms:
            parts.append(f"{len(self.algorithms)} algorithms")
        return ", ".join(parts) if parts else ""

    def task_summary(self) -> str:
        """Return a summary of task states."""
        if not self.tasks:
            return "No tasks"
        
        counts = {}
        for task in self.tasks:
            counts[task.state] = counts.get(task.state, 0) + 1
        
        parts = []
        if counts.get("done", 0):
            parts.append(f"{counts['done']} done")
        if counts.get("open", 0):
            parts.append(f"{counts['open']} open")
        if counts.get("in_progress", 0):
            parts.append(f"{counts['in_progress']} in progress")
        if counts.get("migrated", 0):
            parts.append(f"{counts['migrated']} migrated")
        if counts.get("blocked", 0):
            parts.append(f"{counts['blocked']} blocked")
        
        return ", ".join(parts) if parts else "No tasks"

    def finance_summary(self) -> str:
        """Return a summary of financial transactions."""
        if not self.transactions:
            return ""
        
        total_in = sum(t.amount for t in self.transactions if t.type == "IN")
        total_out = sum(t.amount for t in self.transactions if t.type == "OUT")
        
        parts = []
        if total_in:
            parts.append(f"₹{total_in:,.0f} in")
        if total_out:
            parts.append(f"₹{total_out:,.0f} out")
        if self.runway_months:
            parts.append(f"{self.runway_months:.1f} months runway")
        
        return " | ".join(parts) if parts else ""


class JournalParser:
    """Parse LLM extraction output into structured JournalEntry."""

    @staticmethod
    def parse(json_str: str) -> JournalEntry:
        """Parse JSON string from LLM into JournalEntry."""
        # Clean up the JSON string - remove markdown code blocks if present
        json_str = json_str.strip()
        if json_str.startswith("```"):
            lines = json_str.split("\n")
            lines = [l for l in lines if not l.strip().startswith("```")]
            json_str = "\n".join(lines)

        try:
            data = json.loads(json_str)
        except json.JSONDecodeError as e:
            match = re.search(r'\{[\s\S]*\}', json_str)
            if match:
                data = json.loads(match.group())
            else:
                raise ValueError(f"Failed to parse JSON: {e}")

        # Parse date
        entry_date = None
        if data.get("date"):
            try:
                entry_date = datetime.strptime(data["date"], "%Y-%m-%d").date()
            except ValueError:
                pass

        # Parse tasks
        tasks = []
        for task_data in data.get("tasks", []):
            if isinstance(task_data, dict):
                task_id = task_data.get("id")
                task_text = task_data.get("text", "")
                if not task_id and isinstance(task_text, str):
                    m = re.match(r"^((?:M|T|N)\d+(?:\.\d+)*)\s+(.*)$", task_text.strip())
                    if m:
                        task_id = m.group(1)
                        task_text = m.group(2)
                tasks.append(Task(
                    id=task_id,
                    text=task_text,
                    state=task_data.get("state", "open"),
                    signifier=task_data.get("signifier", "[ ]"),
                    delegated_to=task_data.get("delegated_to"),
                    migrated_to=task_data.get("migrated_to")
                ))
            elif isinstance(task_data, str):
                tasks.append(Task(text=task_data, state="open"))

        # Parse events
        events = []
        for event_data in data.get("events", []):
            if isinstance(event_data, dict):
                event_id = event_data.get("id")
                event_name = event_data.get("name", "")
                if not event_id and isinstance(event_name, str):
                    m = re.match(r"^(?:@)?E(\d+)\s*(.*)$", event_name.strip())
                    if m:
                        event_id = f"E{m.group(1)}"
                        event_name = m.group(2).strip() or event_name
                events.append(Event(
                    id=event_id,
                    name=event_name,
                    time=event_data.get("time"),
                    people=event_data.get("people", []),
                    notes=event_data.get("notes", ""),
                    rescheduled_to=event_data.get("rescheduled_to")
                ))

        # Parse quotes
        quotes = []
        for quote_data in data.get("quotes", []):
            if isinstance(quote_data, dict):
                quotes.append(Quote(
                    speaker=quote_data.get("speaker", ""),
                    text=quote_data.get("text", "")
                ))

        # Parse transactions from finance_specific
        transactions = []
        finance_data = data.get("finance_specific", {}) or {}
        for tx_data in finance_data.get("transactions", []):
            if isinstance(tx_data, dict):
                transactions.append(Transaction(
                    type=tx_data.get("type", "OUT"),
                    amount=float(tx_data.get("amount", 0)),
                    category=tx_data.get("category", "Misc"),
                    note=tx_data.get("note", "")
                ))

        # Parse concepts from learning_specific
        concepts = []
        learning_data = data.get("learning_specific", {}) or {}
        for concept_data in learning_data.get("concepts", []):
            if isinstance(concept_data, dict):
                concepts.append(Concept(
                    name=concept_data.get("name", ""),
                    what=concept_data.get("what", ""),
                    why=concept_data.get("why", ""),
                    how=concept_data.get("how", ""),
                    connects_to=concept_data.get("connects_to", []),
                    source=concept_data.get("source", "")
                ))

        # Parse Q&A pairs
        qa_pairs = []
        for qa_data in learning_data.get("qa_pairs", []):
            if isinstance(qa_data, dict):
                qa_pairs.append(QAPair(
                    question=qa_data.get("question", ""),
                    answer=qa_data.get("answer", "")
                ))

        # Parse formulas
        formulas = []
        for formula_data in learning_data.get("formulas", []):
            if isinstance(formula_data, dict):
                formulas.append(Formula(
                    name=formula_data.get("name", ""),
                    latex=formula_data.get("latex", ""),
                    plain=formula_data.get("plain", ""),
                    description=formula_data.get("description", ""),
                    variables=formula_data.get("variables", {})
                ))

        # Parse equations
        equations = []
        for eq_data in learning_data.get("equations", []):
            if isinstance(eq_data, dict):
                equations.append(Equation(
                    latex=eq_data.get("latex", ""),
                    plain=eq_data.get("plain", ""),
                    context=eq_data.get("context", "")
                ))

        # Parse diagrams
        diagrams = []
        for diag_data in learning_data.get("diagrams", []):
            if isinstance(diag_data, dict):
                diagrams.append(Diagram(
                    name=diag_data.get("name", ""),
                    type=diag_data.get("type", ""),
                    components=diag_data.get("components", []),
                    connections=diag_data.get("connections", []),
                    description=diag_data.get("description", "")
                ))

        # Parse proofs
        proofs = []
        for proof_data in learning_data.get("proofs", []):
            if isinstance(proof_data, dict):
                proofs.append(Proof(
                    theorem=proof_data.get("theorem", ""),
                    steps=proof_data.get("steps", []),
                    conclusion=proof_data.get("conclusion", "")
                ))

        # Parse algorithms
        algorithms = []
        for algo_data in learning_data.get("algorithms", []):
            if isinstance(algo_data, dict):
                algorithms.append(Algorithm(
                    name=algo_data.get("name", ""),
                    pseudocode=algo_data.get("pseudocode", ""),
                    complexity=algo_data.get("complexity", ""),
                    description=algo_data.get("description", "")
                ))

        # Extract work_specific data
        work_data = data.get("work_specific", {}) or {}

        # Parse stream items
        stream_items = []
        for si in data.get("stream_items", []) or []:
            if isinstance(si, dict):
                stream_items.append(StreamItem(
                    time=si.get("time"),
                    content=si.get("content", ""),
                    action=si.get("action"),
                    task_ids=si.get("task_ids", []) or [],
                    event_id=si.get("event_id")
                ))
        
        # Extract weekly_specific data
        weekly_data = data.get("weekly_specific", {}) or {}
        
        # Extract monthly_specific data
        monthly_data = data.get("monthly_specific", {}) or {}

        # Enrich people_mentioned with names from events/quotes/delegations
        people_mentioned = set(data.get("people_mentioned", []) or [])
        for e in events:
            for p in e.people:
                if p:
                    people_mentioned.add(p)
        for q in quotes:
            if q.speaker:
                people_mentioned.add(q.speaker)
        for t in tasks:
            if t.delegated_to:
                people_mentioned.add(t.delegated_to)

        return JournalEntry(
            # Core
            date=entry_date,
            page_type=data.get("page_type", "OTHER"),
            mode=data.get("mode", "life"),
            domain_tags=data.get("domain_tags", []),
            raw_text=data.get("raw_text", ""),
            summary=data.get("summary", ""),

            stream_items=stream_items,
            comms=data.get("comms", []) or [],
            waits=data.get("waits", []) or [],
            
            # Common items
            tasks=tasks,
            events=events,
            quotes=quotes,
            key_insights=data.get("key_insights", []),
            parking_lot=data.get("parking_lot", []),
            wins=data.get("wins", []),
            questions=data.get("questions", []),
            feelings=data.get("feelings", []),
            confusions=data.get("confusions", []),
            people_mentioned=sorted(people_mentioned),
            cross_references=data.get("cross_references", []),
            
            # Mood and energy
            mood=data.get("mood", "neutral"),
            energy_level=data.get("energy_level"),
            
            # Work-specific
            anchor=work_data.get("anchor"),
            anchor_status=work_data.get("anchor_status"),
            must_items=work_data.get("must_items", []),
            tomorrows_anchor=work_data.get("tomorrows_anchor"),
            
            # Finance-specific
            transactions=transactions,
            runway_months=finance_data.get("runway_months"),
            total_in=finance_data.get("total_in"),
            total_out=finance_data.get("total_out"),
            
            # Learning-specific
            study_source=learning_data.get("source"),
            concepts=concepts,
            qa_pairs=qa_pairs,
            formulas=formulas,
            equations=equations,
            diagrams=diagrams,
            proofs=proofs,
            algorithms=algorithms,
            next_study=learning_data.get("next_study"),
            
            # Weekly-specific
            week_summary_word=weekly_data.get("week_summary_word"),
            felt_good=weekly_data.get("felt_good", []),
            felt_hard=weekly_data.get("felt_hard", []),
            stealth_hours=weekly_data.get("stealth_hours"),
            stealth_progress=weekly_data.get("stealth_progress"),
            people_connected=weekly_data.get("people_connected", []),
            people_missed=weekly_data.get("people_missed", []),
            next_intention=weekly_data.get("next_intention") or monthly_data.get("next_intention"),
            
            # Monthly-specific
            one_sentence=monthly_data.get("one_sentence"),
            runway_current=monthly_data.get("runway_current"),
            on_track_to_quit=monthly_data.get("on_track_to_quit"),
            what_felt_alive=monthly_data.get("what_felt_alive"),
            what_felt_dead=monthly_data.get("what_felt_dead"),
            patterns_noticed=monthly_data.get("patterns_noticed", []),
        )
