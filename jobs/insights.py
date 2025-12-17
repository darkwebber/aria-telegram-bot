"""
Daily insights job for ARIA - generates and sends daily insights to user.
"""

import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Optional
import random

from config import settings

logger = logging.getLogger(__name__)


async def generate_daily_insights() -> List[str]:
    """
    Generate daily insights from recent journal entries.
    
    Returns:
        List of insight strings
    """
    daily_path = settings.obsidian.daily_path
    insights = []
    
    # Get recent notes (last 7 days)
    cutoff = datetime.now() - timedelta(days=7)
    recent_notes = []
    
    for note_path in daily_path.glob("*.md"):
        try:
            date_str = note_path.stem[:10]
            note_date = datetime.strptime(date_str, "%Y-%m-%d")
            if note_date >= cutoff:
                content = note_path.read_text()
                recent_notes.append({
                    "path": note_path,
                    "date": note_date,
                    "content": content
                })
        except ValueError:
            continue
    
    if not recent_notes:
        return []
    
    # Analyze for insights
    
    # 1. Recurring themes (words mentioned 3+ times)
    word_counts = {}
    important_words = set()
    for note in recent_notes:
        words = note["content"].lower().split()
        for word in words:
            if len(word) > 4 and word.isalpha():
                word_counts[word] = word_counts.get(word, 0) + 1
    
    recurring = [(w, c) for w, c in word_counts.items() if c >= 3]
    recurring.sort(key=lambda x: -x[1])
    if recurring[:3]:
        themes = ", ".join(w for w, c in recurring[:3])
        insights.append(f"📊 Recurring themes this week: {themes}")
    
    # 2. Task completion rate
    total_done = sum(note["content"].count("[x]") for note in recent_notes)
    total_open = sum(note["content"].count("[ ]") for note in recent_notes)
    if total_done + total_open > 0:
        rate = (total_done / (total_done + total_open)) * 100
        if rate >= 80:
            insights.append(f"🎯 Great week! {rate:.0f}% task completion rate")
        elif rate >= 50:
            insights.append(f"📈 {rate:.0f}% tasks completed. Keep pushing!")
        else:
            insights.append(f"💪 {rate:.0f}% tasks done. Focus on fewer priorities?")
    
    # 3. People mentioned
    people = set()
    for note in recent_notes:
        import re
        # Prefer explicit people links and ignore meeting IDs like @E2
        aria_links = re.findall(r'\[\[ARIA/People/([^\]|]+)\|[^\]]+\]\]', note["content"])
        legacy_links = re.findall(r'\[\[People/([^\]|]+)\|[^\]]+\]\]', note["content"])
        mentions = re.findall(r'@(\w+)', note["content"])
        mentions = [m for m in mentions if not re.fullmatch(r'E\d+', m)]
        people.update(aria_links)
        people.update(legacy_links)
        people.update(mentions)
    if people:
        insights.append(f"👥 Connected with: {', '.join(list(people)[:5])}")
    
    # 4. Mood patterns
    moods = []
    for note in recent_notes:
        if "mood:" in note["content"].lower():
            for line in note["content"].split("\n"):
                if line.lower().startswith("mood:"):
                    moods.append(line.split(":", 1)[1].strip())
    if moods:
        insights.append(f"💭 Mood trend: {' → '.join(moods[-3:])}")
    
    # 5. Questions still open
    questions = []
    for note in recent_notes:
        for line in note["content"].split("\n"):
            if "[?]" in line or line.strip().startswith("??"):
                q = line.replace("[?]", "").replace("??", "").strip()
                if q and len(q) > 5:
                    questions.append(q[:60])
    if questions:
        insights.append(f"❓ Open question: {questions[0]}")
    
    # 6. Wins/gratitude
    wins = []
    for note in recent_notes:
        for line in note["content"].split("\n"):
            if line.strip().startswith("+"):
                win = line.strip()[1:].strip()
                if win and len(win) > 3:
                    wins.append(win[:60])
    if wins:
        insights.append(f"🏆 Recent win: {random.choice(wins)}")
    
    # 7. On this day last year (if exists)
    today = datetime.now()
    last_year = today.replace(year=today.year - 1)
    last_year_note = daily_path / f"{last_year.strftime('%Y-%m-%d')}.md"
    if last_year_note.exists():
        try:
            content = last_year_note.read_text()
            # Extract summary
            if "## Summary" in content:
                start = content.index("## Summary") + len("## Summary")
                end = content.find("##", start)
                if end == -1:
                    end = start + 200
                summary = content[start:end].strip()[:100]
                insights.append(f"📅 On this day last year: {summary}...")
        except Exception:
            pass
    
    return insights


async def send_daily_insights(bot, chat_id: int):
    """
    Send daily insights to a user.
    
    Args:
        bot: Telegram bot instance
        chat_id: User's chat ID
    """
    try:
        insights = await generate_daily_insights()
        
        if not insights:
            return
        
        message = "🌅 **Daily Insights**\n\n" + "\n".join(insights)
        
        await bot.send_message(
            chat_id=chat_id,
            text=message,
            parse_mode="Markdown"
        )
        
        logger.info(f"Sent daily insights to {chat_id}")
        
    except Exception as e:
        logger.error(f"Error sending daily insights: {e}")


def schedule_daily_insights(scheduler, bot, chat_id: int):
    """
    Schedule daily insights notification.
    
    Args:
        scheduler: APScheduler instance
        bot: Telegram bot instance
        chat_id: User's chat ID
    """
    from apscheduler.triggers.cron import CronTrigger
    
    # Send at 8am daily
    scheduler.add_job(
        send_daily_insights,
        CronTrigger(hour=8, minute=0),
        args=[bot, chat_id],
        id="daily_insights",
        name="Daily Insights",
        replace_existing=True
    )
    
    logger.info(f"Scheduled daily insights for 8:00am")
