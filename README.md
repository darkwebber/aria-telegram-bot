# ARIA Telegram Bot

> **A**utomated **R**eflection & **I**nsight **A**ssistant

Transform handwritten journal pages into searchable, structured Obsidian notes using AI vision. Built for analog journalers who want digital superpowers.

![Python](https://img.shields.io/badge/Python-3.11+-blue?style=flat-square)
![Gemini](https://img.shields.io/badge/Gemini-2.5-orange?style=flat-square)
![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)

---

## Features

### 📸 Journal Digitization
- **Vision OCR** — Gemini 2.5 Flash extracts text from handwritten pages
- **Structure Recognition** — Identifies tasks, events, quotes, insights, people
- **Signifier Support** — Bullet journal notation (`[ ]`, `[x]`, `!`, `?`, `~`)
- **Multi-page Support** — Send multiple images as one entry
- **Confidence Scoring** — Flags uncertain extractions for review

### 🧠 Intelligence
- **RAG Queries** — Ask questions about your journal (`/ask`)
- **Connection Finder** — Nightly job discovers links between notes
- **Weekly Summaries** — Auto-generated week reviews
- **Life Profile** — Evolving document of your patterns & priorities

### � Finance & Investments
- **Spending Analysis** — Category breakdown from journal entries
- **Saving Suggestions** — AI-powered recommendations
- **Groww Integration** — Portfolio tracking via API (optional)

### 📚 Learning Mode
- **Math Extraction** — LaTeX from handwritten equations
- **Concept Cards** — WHAT/WHY/HOW structure
- **Q&A Pairs** — Auto-generated flashcards

---

## Quick Start

### Prerequisites
- Python 3.11+
- [Telegram Bot Token](https://t.me/botfather)
- [Google Gemini API Key](https://aistudio.google.com/apikey)
- Obsidian vault (local or iCloud synced)

### Installation

```bash
git clone https://github.com/yourusername/aria-telegram-bot.git
cd aria-telegram-bot

python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Configuration

Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
```

```env
# Required
TELEGRAM_BOT_TOKEN=your_bot_token
GEMINI_API_KEY=your_gemini_api_key
OBSIDIAN_VAULT_PATH=/path/to/your/vault

# Optional (for RAG queries)
OPENAI_API_KEY=your_openai_key

# Optional (for Groww investment tracking)
GROWW_API_KEY=your_groww_key
GROWW_API_SECRET=your_groww_secret
```

### Run

```bash
python -m bot.main
```

---

## Commands

| Command | Description |
|---------|-------------|
| `/start` | Welcome & command list |
| `/help` | Signifiers guide |
| `/method` | ARIA method quick reference |
| `/today` | Today's entries |
| `/week` | Weekly summary |
| `/stats` | Usage stats & streak |
| `/ask <query>` | Query your journal (RAG) |
| `/profile` | Life profile |
| `/review` | Review low-confidence extractions |

**Finance:** `/spend`, `/save`, `/balance`, `/transactions`, `/runway`

**Investments:** `/portfolio`, `/holdings`, `/gainers`, `/losers`

---

## Page Types

| Mode | Types |
|------|-------|
| **Work** | RUNWAY, STREAM, LANDING |
| **Life** | LIFE, WEEKLY, MONTHLY, FINANCE |
| **Learning** | STUDY, CONCEPT, MATH, DIAGRAM |

---

## Signifiers

```
TASKS                 MARKERS              FINANCE
[ ] Open              ! Important          IN  Income
[/] In progress       ? Question           OUT Expense  
[x] Done              ~ Feeling            TFR Transfer
[>] Migrated          * Insight            INV Investment
[-] Dropped           @ Event/Meeting
[@] Delegated         # Tag
[?] Blocked           ^ Reference
```

---

## Project Structure

```
aria-telegram-bot/
├── bot/              # Telegram handlers & commands
├── config/           # Settings & environment
├── digitizer/        # Gemini Vision & parsing
├── intelligence/     # RAG, embeddings, connections
├── jobs/             # Scheduled tasks (nightly, weekly)
├── obsidian/         # Vault writer & templates
└── requirements.txt
```

---

## Vault Structure

```
ARIA/
├── Daily/           # Journal notes
├── People/          # Auto-created person notes
├── Concepts/        # Learning cards
├── Meta/            # Life-Profile, Weekly-Summaries
└── _attachments/    # Scanned images
```

---

## Cost

~**$0.001** per page using Gemini 2.5 Flash. 1000 pages ≈ $1.

---

## License

MIT
