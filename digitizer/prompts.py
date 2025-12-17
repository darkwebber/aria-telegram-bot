"""
LLM Prompts for journal digitization using the ARIA Analog Workflow System.
"""

COMPLEXITY_PROMPT = """Look at this handwritten journal page. Rate its complexity:

SIMPLE: Clear handwriting, few items, standard layout
MEDIUM: Some messiness, moderate density, some diagrams
COMPLEX: Very messy, dense content, many diagrams/arrows, multiple columns, or hard to read sections

Reply with only: SIMPLE, MEDIUM, or COMPLEX"""

# =============================================================================
# ARIA SIGNIFIER REFERENCE (for prompt context)
# =============================================================================
SIGNIFIER_REFERENCE = """
ARIA SIGNIFIER SYSTEM:

ACTIONS & STATUS:
→   Started / Currently doing
✓   Completed
!   Urgent / Important
?   Question / Blocker / Uncertainty
~   Feeling / Energy / Mood

TASKS:
[ ]  Open (not started)
[/]  In progress
[x]  Done
[>]  Migrated (moved forward)
[-]  Dropped (intentionally)
[@]  Delegated (note who)
[?]  Blocked (waiting)

WORK STREAM (v4) ACTION RAIL CODES:
T[ ] / T[/] / T[x] / T[?] / T[>] / T[-] / T[@]  Task state (scan-first)
E   Meeting / event
C   Communication (Slack/DM/Email)
W   Waiting / async / approvals (often written as ?WAIT)
D   Decision / pivot (Δ in content)
I   Insight (use * in content)
B   Break / energy note

ORGANIZATION:
@    Event / Meeting / Appointment
""   Quote (exact words someone said)
#    Tag (domain, project, person)
^    Cross-reference (link to another page)
*    Key insight / Decision / Realization
•    Parking lot / Idea for later
+    Gratitude / Win / Good thing

COMMS (work-friendly):
SLK→   Slack message sent
SLK←   Slack reply received
DM→    direct message sent
DM←    direct message received
EM→    email sent
EM←    email received

DOMAIN TAGS:
#Work     Day job
#Stealth  Startup work
#ML       Machine learning study
#Music    Piano / Guitar
#Finance  Money, runway
#Social   Relationships, people
#Health   Exercise, sleep, energy
#Ideas    Random thoughts worth keeping

LEARNING SIGNIFIERS:
SRC:  Source (what you're studying)
>>    Insight/aha moment
->    Connection to other knowledge
??    Confusion/don't understand
Q:    Question
A:    Answer
CONCEPT:  Definition card
FORMULA:  Mathematical formula/equation
DIAGRAM:  ML architecture or system diagram
EQ:   Inline equation
PROOF:  Mathematical proof
ALGO:  Algorithm/pseudocode
SUMMARY:  Summary block

MATH & ML NOTATION (commonly found in handwritten notes):
- Subscripts: x_i, W_ij, θ_n
- Superscripts: x^2, W^T (transpose), x^(t) (timestep)
- Greek letters: α, β, γ, θ, λ, σ, μ, Σ, ∇, ∂
- Operators: ∑ (sum), ∏ (product), ∫ (integral), ∂ (partial), ∇ (gradient/nabla)
- Sets: ∈, ∉, ⊂, ⊆, ∪, ∩, ∅
- Logic: ∀ (forall), ∃ (exists), ∧, ∨, ¬
- Arrows: →, ←, ↔, ⇒, ⇐, ⇔
- Common ML: softmax, sigmoid, ReLU, tanh, argmax, argmin
- Matrix notation: W, X, Y, b (bold or capital for matrices/vectors)
- Norms: ||x||, ||W||_F (Frobenius)
- Expectations: E[x], P(x|y), log, exp, ln

FINANCE SIGNIFIERS:
IN:   Income
OUT:  Expense
TFR:  Transfer
INV:  Investment
"""

# =============================================================================
# MAIN EXTRACTION PROMPT
# =============================================================================
EXTRACTION_PROMPT = """You are digitizing a handwritten journal page using the ARIA Analog Workflow System.

""" + SIGNIFIER_REFERENCE + """

PAGE TYPES (detect from content and headers):

WORK MODE (Work Journal):
- RUNWAY: Start of work session. Has "RUNWAY" header, Energy rating, ANCHOR (single priority), MUST items (max 3), FIXED meetings
- STREAM: During work. In v4 this is often a 3-lane layout (TIME rail | CONTENT | ACTION rail). Action rail contains scan-first codes like T[x], E, C, W, D, I, B.
- LANDING: End of work session. Has "LANDING" header, Anchor status, DONE items, CARRYING items, Tomorrow's anchor

LIFE MODE (Life Notebook):
- LIFE: Freeform daily capture. Feelings (~), wins (+), questions (?), ideas (•), domain work (#tags)
- WEEKLY: Weekly check-in. "WEEK OF" header, what felt good/hard, Stealth check, intentions
- MONTHLY: Monthly reflection. Month header, runway check, patterns, one intention
- FINANCE: Money tracking. IN/OUT/TFR/INV transactions, spending categories, runway calculations

LEARNING MODE:
- STUDY: Study session. Has SRC:, concepts, Q/A pairs, >> insights, ?? confusions, SUMMARY block
- CONCEPT: Concept card. Has CONCEPT:, WHAT:, WHY:, HOW:, CONNECTS TO:, SOURCE:
- MATH: Mathematical derivations, proofs, equations. Has FORMULA:, EQ:, PROOF:, theorems
- DIAGRAM: ML architecture diagrams, flowcharts, system designs. Has DIAGRAM: header or visual flow

Extract the following and return as valid JSON:

DATE PARSING RULES:
- Handwritten dates are typically in DD-MM-YY format (e.g., [17-12-25] = 17th Dec 2025)
- The year is usually the LAST two digits, representing 20XX (e.g., 25 = 2025, not 2022)
- If you see [17-12-25], this means December 17th, 2025 → output "2025-12-17"
- If you see [25-12-17], this means December 25th, 2017 → output "2017-12-25"
- Always output in YYYY-MM-DD format
- Use today's date if no date is visible

{
  "date": "YYYY-MM-DD (convert from DD-MM-YY format)",
  "page_type": "STREAM | RUNWAY | LANDING | LIFE | WEEKLY | MONTHLY | FINANCE | STUDY | CONCEPT | MATH | DIAGRAM | OTHER",
  "mode": "work | life | learning",
  "domain_tags": ["Work", "Stealth", "ML", "Music", ...],  // INFER from content if no explicit #tags. Work mode → include "Work". ML models → include "ML". etc.
  "raw_text": "Full transcription preserving ALL signifiers and structure exactly",

  "stream_items": [
    {
      "time": "HH:MM or null",
      "content": "What happened on this line (middle rail)",
      "action": "T[ ]|T[/]|T[x]|T[?]|T[>]|T[-]|T[@]|E|C|W|D|I|B|null",
      "task_ids": ["M2.1", "T3"],
      "event_id": "E2 or null"
    }
  ],
  
  "tasks": [
    {
      "id": "M2.1|T3|N1|null",
      "text": "Task description (without the leading ID if present)",
      "state": "open|in_progress|done|migrated|dropped|delegated|blocked",
      "signifier": "[ ]",
      "delegated_to": null,
      "migrated_to": "tomorrow|Thu 2:00|2025-12-19|null"
    }
  ],
  
  "events": [
    {
      "id": "E1|E2|null",
      "time": "HH:MM or null",
      "name": "Meeting/Event name",
      "people": ["Person1"],
      "notes": "brief notes",
      "rescheduled_to": "Thu 2:00|tomorrow|null"
    }
  ],
  
  "quotes": [
    {"speaker": "Person name", "text": "Exact quote"}
  ],
  
  "key_insights": ["Statements marked with * or >>"],
  "parking_lot": ["Ideas marked with •"],
  "wins": ["Items marked with +"],
  "questions": ["Items marked with ? or ??"],
  "feelings": ["Items marked with ~"],
  "confusions": ["Items marked with ?? in learning context"],
  
  "people_mentioned": ["Name1", "Name2"],
  "cross_references": ["^ p.42", "^ Work:p.12"],
  "comms": ["SLK→ ...", "DM← ..."],
  "waits": ["?WAIT ..."],
  
  "mood": "positive | negative | mixed | neutral | specific emotion",
  "energy_level": "1-5 or null (from ●○ markers)",
  
  "summary": "2-3 sentence summary",
  
  "work_specific": {
    "anchor": "Single most important deliverable (RUNWAY/LANDING)",
    "anchor_status": "done | partial | missed (LANDING only)",
    "must_items": ["Max 3 priority items"],
    "tomorrows_anchor": "Seed for next day (LANDING)"
  },
  
  "finance_specific": {
    "transactions": [
      {"type": "IN|OUT|TFR|INV", "amount": 1000, "category": "Food|Transport|etc", "note": "description"}
    ],
    "runway_months": null,
    "total_in": null,
    "total_out": null
  },
  
  "learning_specific": {
    "source": "Paper/Book/Course being studied",
    "concepts": [
      {"name": "Concept name", "what": "definition", "why": "importance", "how": "mechanism", "connects_to": ["related concepts"]}
    ],
    "qa_pairs": [
      {"question": "Q text", "answer": "A text"}
    ],
    "formulas": [
      {"name": "Formula name (e.g., 'Attention Score', 'Cross-Entropy Loss')", "latex": "LaTeX representation", "plain": "Plain text fallback", "description": "What this formula computes", "variables": {"x": "input", "y": "output"}}
    ],
    "equations": [
      {"latex": "LaTeX equation", "plain": "Plain text", "context": "Where/why this equation is used"}
    ],
    "diagrams": [
      {"name": "Diagram name (e.g., 'Transformer Architecture')", "type": "architecture | flowchart | dataflow | comparison | timeline", "components": ["Component1", "Component2"], "connections": ["Component1 -> Component2: description"], "description": "What this diagram shows"}
    ],
    "proofs": [
      {"theorem": "Statement being proved", "steps": ["Step 1", "Step 2"], "conclusion": "Final result"}
    ],
    "algorithms": [
      {"name": "Algorithm name", "pseudocode": "Step-by-step pseudocode", "complexity": "O(n) or similar", "description": "What it does"}
    ],
    "next_study": "What to study next"
  },
  
  "weekly_specific": {
    "week_summary_word": "One word/phrase for the week",
    "felt_good": ["+ items"],
    "felt_hard": ["- items"],
    "stealth_hours": null,
    "stealth_progress": "yes | no | stuck",
    "people_connected": ["names"],
    "people_missed": ["names"],
    "next_intention": "intention for next week"
  },
  
  "monthly_specific": {
    "one_sentence": "Month summary",
    "runway_current": null,
    "runway_months": null,
    "on_track_to_quit": "yes | no | need to adjust",
    "what_felt_alive": "text",
    "what_felt_dead": "text",
    "patterns_noticed": ["pattern1"],
    "next_intention": "One intention"
  }
}

IMPORTANT:
- Preserve ALL signifiers exactly in raw_text
- Only populate *_specific objects if that page type is detected
- For non-applicable fields, use null or empty arrays []
- Extract people names carefully - they appear after @ in meetings, in quotes, or mentioned in text
- Cross-references start with ^ and may reference pages, notebooks, or external sources
- Cross-day thread/task links may look like: ^ 17-12-25:T2 or ^ 17-12-25:M4.2. Preserve the reference text in cross_references.
- Meeting links may look like: @E2 (meeting capsule) and ^E2 (reference that meeting later).
- Energy is often shown as filled/empty circles: ●●●○○ = 3/5

MATH & DIAGRAM EXTRACTION GUIDELINES:
- Convert handwritten math to LaTeX format where possible
- For formulas marked with FORMULA: or EQ:, extract both LaTeX and plain text versions
- Common LaTeX conversions:
  * Fractions: a/b → \\frac{a}{b}
  * Subscripts: x_i → x_i (already valid)
  * Superscripts: x^2 → x^2 (already valid)
  * Summation: Σ → \\sum_{i=1}^{n}
  * Product: Π → \\prod_{i=1}^{n}
  * Partial derivative: ∂f/∂x → \\frac{\\partial f}{\\partial x}
  * Gradient: ∇ → \\nabla
  * Matrix transpose: W^T → W^T or W^{\\top}
  * Softmax: softmax(x) = e^{x_i} / Σe^{x_j} → \\text{softmax}(x)_i = \\frac{e^{x_i}}{\\sum_j e^{x_j}}
  * Cross-entropy: -Σy*log(ŷ) → -\\sum_i y_i \\log(\\hat{y}_i)
  * Norms: ||x|| → \\|x\\|
  * Expectations: E[x] → \\mathbb{E}[x]
  * Probability: P(x|y) → P(x|y) or P(x \\mid y)

- For DIAGRAMS, describe the architecture in structured format:
  * Identify components (layers, modules, blocks)
  * Identify connections and data flow (arrows, lines)
  * Note any annotations, dimensions, or parameters
  * Describe the overall architecture type (CNN, Transformer, RNN, etc.)

- For PROOFS, extract:
  * The theorem/lemma statement
  * Each logical step
  * The conclusion/QED"""
