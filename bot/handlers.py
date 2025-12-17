"""
Telegram bot command and message handlers.
"""

import logging
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    CallbackQueryHandler,
    filters,
)

from config import settings
from digitizer import VisionDigitizer
from obsidian import ObsidianWriter
from bot.finance import finance_analyzer
from bot.investments import groww_investments

logger = logging.getLogger(__name__)


def _is_user_allowed(user_id: int) -> bool:
    """Check if user is in the allowed list (empty list = allow all for dev)."""
    allowed = settings.telegram.allowed_users
    if not allowed:  # Empty list = allow all (dev mode)
        return True
    return user_id in allowed


async def _check_user_access(update, context) -> bool:
    """Check user access and send rejection message if not allowed."""
    user = update.effective_user
    if not _is_user_allowed(user.id):
        logger.warning(f"Unauthorized access attempt from user {user.id} ({user.username})")
        await update.message.reply_text(
            "⛔ Sorry, this bot is private. Contact the owner for access."
        )
        return False
    return True

# Initialize components
digitizer = VisionDigitizer()
writer = ObsidianWriter()


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start command."""
    user = update.effective_user
    welcome_message = f"""👋 Welcome to ARIA, {user.first_name}!

I'm your journal digitization assistant. Here's how to use me:

📸 **Send a photo** of your handwritten journal page, and I'll:
- Extract the text and structure
- Identify tasks, insights, and people
- Create a searchable note in your Obsidian vault

**Commands:**
/start - This welcome message
/help - Detailed help & signifiers
/tip - Random journaling tip
/method - ARIA method quick reference
/today - Show today's entries
/week - Weekly summary
/stats - Usage statistics & streak
/ask - Ask about your journal
/profile - View your life profile

**💰 Finance:**
/spend - Spending breakdown
/save - Saving suggestions
/balance - Balance & runway
/transactions - Transaction log
/runway - Path to freedom

**📈 Investments:**
/portfolio - Portfolio summary
/holdings - All holdings
/gainers - Top performers
/losers - Underperformers
/analyze - Portfolio analysis
/suggest - Stock suggestions

**🧠 Intelligence:**
/insights - Daily insights
/review - Items needing review

**🔧 Dev:**
/reset - Clear all user content (dev mode)

Ready to digitize your thoughts! 📝"""
    
    await update.message.reply_text(welcome_message, parse_mode="Markdown")
    
    # Ensure meta files exist
    await writer.ensure_meta_files()


async def today_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /today command - show today's entries."""
    today_str = datetime.now().strftime("%Y-%m-%d")
    daily_path = settings.obsidian.daily_path
    
    # Find today's notes
    today_notes = list(daily_path.glob(f"{today_str}*.md"))
    
    if not today_notes:
        await update.message.reply_text(
            f"📭 No entries for today ({today_str}) yet.\n\nSend a photo of your journal page to create one!"
        )
        return
    
    # Read and summarize today's notes
    summaries = []
    for note_path in today_notes:
        try:
            content = note_path.read_text()
            # Extract summary from the note
            if "## Summary" in content:
                summary_start = content.index("## Summary") + len("## Summary")
                # Find next section header after summary_start
                next_section = content.find("##", summary_start)
                summary_end = next_section if next_section != -1 else len(content)
                summary = content[summary_start:summary_end].strip()
                summaries.append(f"📝 **{note_path.stem}**\n{summary[:200]}...")
        except Exception as e:
            logger.error(f"Error reading note {note_path}: {e}")
    
    response = f"📅 **Today's Entries ({today_str})**\n\n" + "\n\n".join(summaries)
    await update.message.reply_text(response, parse_mode="Markdown")


async def week_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /week command - show weekly summary."""
    await update.message.reply_text("📊 Generating your weekly summary...")
    
    try:
        from jobs.weekly import generate_weekly_summary
        
        summary = await generate_weekly_summary()
        
        if summary.get("status") == "no_notes":
            await update.message.reply_text(
                "📭 No journal entries found for this week yet.\n\n"
                "Send some photos of your journal pages to get started!"
            )
            return
        
        # Build response
        response_parts = [
            f"📊 **Weekly Summary ({summary['date_range']})**\n",
            f"**Entries:** {summary['entries_count']}",
            f"**Tasks:** ✓ {summary['tasks']['done']} done | ○ {summary['tasks']['open']} open | → {summary['tasks']['migrated']} migrated",
        ]
        
        if summary['domains']:
            top_domains = sorted(summary['domains'].items(), key=lambda x: -x[1])[:4]
            domains_str = " ".join(f"#{k}({v})" for k, v in top_domains)
            response_parts.append(f"**Focus:** {domains_str}")
        
        if summary['people']:
            response_parts.append(f"**People:** {', '.join(summary['people'][:5])}")
        
        if summary['moods']:
            response_parts.append(f"**Mood:** {' → '.join(summary['moods'][:3])}")
        
        if summary['highlights']:
            response_parts.append("\n**Highlights:**")
            for h in summary['highlights'][:3]:
                response_parts.append(f"• {h}")
        
        if summary['carry_forward']:
            response_parts.append("\n**Carry Forward:**")
            for cf in summary['carry_forward'][:3]:
                response_parts.append(f"• [ ] {cf}")
        
        response_parts.append(f"\n*View full summary in Obsidian: [[Meta/Weekly-Summaries]]*")
        
        await update.message.reply_text("\n".join(response_parts), parse_mode="Markdown")
        
    except Exception as e:
        logger.error(f"Error in week_command: {e}", exc_info=True)
        await update.message.reply_text("❌ Error generating weekly summary. Please try again.")


async def ask_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /ask command - RAG query."""
    query = " ".join(context.args) if context.args else None
    
    if not query:
        await update.message.reply_text(
            "🔍 **Ask me anything about your journal!**\n\n"
            "Usage: `/ask When did I last talk to Raj?`\n\n"
            "Examples:\n"
            "- `/ask What patterns do you notice in my energy?`\n"
            "- `/ask How has my Stealth project progressed?`\n"
            "- `/ask What was I feeling last week?`",
            parse_mode="Markdown"
        )
        return
    
    await update.message.reply_text(f"🔍 Searching for: *{query}*...", parse_mode="Markdown")
    
    try:
        from intelligence.embeddings import EmbeddingStore
        from intelligence.rag import RAGQueryEngine
        
        # Initialize RAG
        embedding_store = EmbeddingStore()
        rag = RAGQueryEngine(embedding_store)
        
        # Check if we have embeddings
        stats = embedding_store.get_stats()
        if stats["chunk_count"] == 0:
            # Index notes first
            await update.message.reply_text("📚 First time query - indexing your notes...")
            await embedding_store.index_all_notes()
        
        # Run query
        response = await rag.query(query)
        
        # Build response
        response_parts = [
            f"🔍 **Query:** {query}\n",
            response.answer,
        ]
        
        if response.sources:
            response_parts.append("\n**Sources:**")
            for src in response.sources[:5]:
                response_parts.append(f"• [[{src['note']}]]")
        
        await update.message.reply_text("\n".join(response_parts), parse_mode="Markdown")
        
    except Exception as e:
        logger.error(f"Error in ask_command: {e}", exc_info=True)
        await update.message.reply_text(
            f"❌ Error processing query: {str(e)[:100]}\n\n"
            "Make sure OpenAI API key is configured for RAG queries."
        )


async def profile_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /profile command - show life profile."""
    profile_path = settings.obsidian.meta_path / "Life-Profile.md"
    
    if not profile_path.exists():
        await update.message.reply_text(
            "📋 Your Life Profile hasn't been created yet.\n\n"
            "Send some journal pages first, and I'll start building your profile!"
        )
        return
    
    try:
        content = profile_path.read_text()
        # Extract key sections
        await update.message.reply_text(
            f"📋 **Your Life Profile**\n\n"
            f"View the full profile in Obsidian: `[[Meta/Life-Profile]]`\n\n"
            f"Profile updates weekly based on your journal entries.",
            parse_mode="Markdown"
        )
    except Exception as e:
        logger.error(f"Error reading profile: {e}")
        await update.message.reply_text("Error reading profile. Please try again.")


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /stats command - show usage statistics."""
    daily_path = settings.obsidian.daily_path
    
    # Count notes
    note_count = len(list(daily_path.glob("*.md"))) if daily_path.exists() else 0
    
    # Count images
    attachments_path = settings.obsidian.attachments_path
    image_count = len(list(attachments_path.glob("*.*"))) if attachments_path.exists() else 0
    
    # Calculate streak
    streak = _calculate_streak(daily_path)
    streak_emoji = "🔥" if streak > 0 else "❄️"
    
    # Get this week's entries
    week_count = _count_this_week(daily_path)
    
    await update.message.reply_text(
        f"📊 **ARIA Statistics**\n\n"
        f"📝 Total entries: {note_count}\n"
        f"📸 Images processed: {image_count}\n"
        f"📅 This week: {week_count} entries\n"
        f"{streak_emoji} Current streak: {streak} days\n"
        f"💰 Estimated cost: ~${note_count * 0.0006:.4f}\n\n"
        f"*Using Gemini 2.5 Flash for cost-efficient processing*",
        parse_mode="Markdown"
    )


def _calculate_streak(daily_path: Path) -> int:
    """Calculate consecutive days of journaling."""
    if not daily_path.exists():
        return 0
    
    dates = set()
    for note in daily_path.glob("*.md"):
        try:
            date_str = note.stem[:10]
            dates.add(datetime.strptime(date_str, "%Y-%m-%d").date())
        except ValueError:
            continue
    
    if not dates:
        return 0
    
    streak = 0
    current = datetime.now().date()
    
    while current in dates:
        streak += 1
        current = current - timedelta(days=1)
    
    return streak


def _count_this_week(daily_path: Path) -> int:
    """Count entries from this week."""
    if not daily_path.exists():
        return 0
    
    today = datetime.now().date()
    week_start = today - timedelta(days=today.weekday())
    
    count = 0
    for note in daily_path.glob("*.md"):
        try:
            date_str = note.stem[:10]
            note_date = datetime.strptime(date_str, "%Y-%m-%d").date()
            if note_date >= week_start:
                count += 1
        except ValueError:
            continue
    
    return count


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /help command - show detailed help."""
    help_text = """📚 **ARIA Help**

**Getting Started:**
1. Take a photo of your handwritten journal page
2. Send it to me via Telegram
3. I'll extract text, tasks, insights, and create an Obsidian note

**Journal Page Types I Understand:**

*Work Mode:*
• RUNWAY - Start of work session (energy, anchor, MUSTs)
• STREAM - During work (timestamps, meetings, notes)
• LANDING - End of work (done, carrying, tomorrow)

*Life Mode:*
• LIFE - Daily freeform capture
• WEEKLY - Weekly check-in
• MONTHLY - Monthly reflection
• FINANCE - Money tracking (IN/OUT/INV)

*Learning Mode:*
• STUDY - Study sessions with Q&A
• CONCEPT - Concept cards
• MATH - Equations and proofs
• DIAGRAM - ML architectures

**Signifiers I Recognize:**
`[ ]` Task  `[x]` Done  `[>]` Migrated
`!` Important  `?` Question  `~` Feeling
`@` Event  `*` Insight  `•` Idea
`#` Tag  `+` Win  `""` Quote

**Tips:**
• Write dates clearly (YYYY-MM-DD works best)
• Use consistent signifiers for better extraction
• Tag domains: #Work #Stealth #ML #Music #Finance

Use /start to see all commands."""

    await update.message.reply_text(help_text, parse_mode="Markdown")


async def tip_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /tip command - show a random journaling tip."""
    import random
    
    tips = [
        "💡 **Anchor your day**: Write your ONE most important task at the top of your RUNWAY page.",
        "💡 **Energy tracking**: Rate your energy (●●●○○) to spot patterns over time.",
        "💡 **Capture quotes**: Use `\"\"` to mark exact words someone said - great for meetings!",
        "💡 **Parking lot**: Use `•` for ideas you want to revisit but not now.",
        "💡 **Weekly check-in**: Every Sunday, ask yourself: What felt good? What felt hard?",
        "💡 **Tag consistently**: #Stealth for your side project, #Work for day job.",
        "💡 **Question everything**: Mark confusions with `??` - they become learning opportunities.",
        "💡 **Celebrate wins**: Use `+` to mark wins and gratitude. Review them when you're down.",
        "💡 **Connect concepts**: Use `->` to link ideas across pages and topics.",
        "💡 **Track your runway**: Monthly, check your savings ÷ monthly burn = months of freedom.",
        "💡 **LANDING ritual**: End each work session by noting what's done and what carries forward.",
        "💡 **Study sessions**: Start with `SRC:` to note what you're learning from.",
        "💡 **Concept cards**: Write WHAT/WHY/HOW for key concepts - makes them searchable!",
        "💡 **People matter**: Names get auto-linked. Mention people to build your relationship graph.",
    ]
    
    tip = random.choice(tips)
    await update.message.reply_text(tip, parse_mode="Markdown")


# =============================================================================
# FINANCIAL COMMANDS
# =============================================================================

async def spend_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /spend command - show spending breakdown and top expenses."""
    days = 30
    if context.args:
        try:
            days = int(context.args[0])
        except ValueError:
            pass

    await update.message.reply_text("💰 Analyzing your spending...")

    try:
        by_category = finance_analyzer.get_spending_by_category(days)
        top_expenses = finance_analyzer.get_top_expenses(days, 5)
        totals = finance_analyzer.get_totals(days)

        if not by_category and totals["expenses"] == 0:
            await update.message.reply_text(
                f"📭 No spending data found in the last {days} days.\n\n"
                "Send photos of your finance journal pages to track expenses!"
            )
            return

        # Build response
        response_parts = [
            f"💸 **Spending Analysis (Last {days} Days)**\n",
            f"**Total Spent:** ₹{totals['expenses']:,.0f}",
            f"**Total Income:** ₹{totals['income']:,.0f}",
            f"**Net:** ₹{totals['net']:,.0f}",
            "",
            "**By Category:**"
        ]

        for category, amount in list(by_category.items())[:8]:
            pct = (amount / totals['expenses'] * 100) if totals['expenses'] > 0 else 0
            bar = "█" * int(pct / 10) + "░" * (10 - int(pct / 10))
            response_parts.append(f"`{bar}` {category}: ₹{amount:,.0f} ({pct:.0f}%)")

        if top_expenses:
            response_parts.append("\n**Top Expenses:**")
            for i, tx in enumerate(top_expenses[:5], 1):
                response_parts.append(f"{i}. ₹{tx.amount:,.0f} - {tx.category} ({tx.note[:30]})")

        # Add inline keyboard for period selection
        keyboard = [
            [
                InlineKeyboardButton("📅 This Week", callback_data="spend_week"),
                InlineKeyboardButton("📆 This Month", callback_data="spend_month"),
                InlineKeyboardButton("📊 3 Months", callback_data="spend_3months"),
            ],
            [
                InlineKeyboardButton("💡 Suggestions", callback_data="spend_suggestions"),
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await update.message.reply_text("\n".join(response_parts), parse_mode="Markdown", reply_markup=reply_markup)

    except Exception as e:
        logger.error(f"Error in spend_command: {e}", exc_info=True)
        await update.message.reply_text("❌ Error analyzing spending. Please try again.")


async def save_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /save command - show saving suggestions and opportunities."""
    days = 30
    if context.args:
        try:
            days = int(context.args[0])
        except ValueError:
            pass

    await update.message.reply_text("🔍 Analyzing where you can save...")

    try:
        suggestions = finance_analyzer.get_saving_suggestions(days)
        totals = finance_analyzer.get_totals(days)

        response_parts = [
            f"💡 **Saving Opportunities (Last {days} Days)**\n",
            f"**Current Savings Rate:** {totals['savings_rate']:.0f}%",
            f"**Monthly Expenses:** ₹{totals['expenses']:,.0f}",
            "",
            "**Suggestions:**"
        ]

        for suggestion in suggestions:
            response_parts.append(f"• {suggestion}")

        # Add actionable tips
        response_parts.extend([
            "",
            "**Quick Wins:**",
            "• Review subscriptions you don't use",
            "• Set category budgets in your journal",
            "• Track daily with `/transactions`"
        ])

        await update.message.reply_text("\n".join(response_parts), parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Error in save_command: {e}", exc_info=True)
        await update.message.reply_text("❌ Error analyzing savings. Please try again.")


async def balance_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /balance command - show current balance and runway."""
    await update.message.reply_text("📊 Calculating your runway...")

    try:
        totals = finance_analyzer.get_totals(30)
        runway = finance_analyzer.get_runway_estimate()

        response_parts = [
            "💰 **Financial Overview**\n",
            "**Last 30 Days:**",
            f"• Income: ₹{totals['income']:,.0f}",
            f"• Expenses: ₹{totals['expenses']:,.0f}",
            f"• Invested: ₹{totals['investments']:,.0f}",
            f"• Net: ₹{totals['net']:,.0f}",
            f"• Savings Rate: {totals['savings_rate']:.0f}%",
        ]

        if runway:
            response_parts.append("\n**Runway Estimate:**")
            response_parts.append(f"• Monthly Burn: ₹{runway['monthly_burn']:,.0f}")
            if runway['current_savings']:
                response_parts.append(f"• Current Savings: ₹{runway['current_savings']:,.0f}")
                response_parts.append(f"• Runway: **{runway['runway_months']:.1f} months**")
            else:
                response_parts.append("• *Update your Life Profile with current savings for runway calc*")

        # Add context
        if totals['savings_rate'] >= 30:
            response_parts.append("\n✅ You're saving well! Keep building that runway.")
        elif totals['savings_rate'] >= 15:
            response_parts.append("\n🟡 Decent savings. Look for ways to increase.")
        else:
            response_parts.append("\n🔴 Low savings rate. Check `/save` for suggestions.")

        await update.message.reply_text("\n".join(response_parts), parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Error in balance_command: {e}", exc_info=True)
        await update.message.reply_text("❌ Error calculating balance. Please try again.")


async def transactions_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /transactions command - show recent transaction log."""
    days = 7
    limit = 20
    
    if context.args:
        try:
            days = int(context.args[0])
        except ValueError:
            pass

    try:
        transactions = finance_analyzer.get_all_transactions(days)

        if not transactions:
            await update.message.reply_text(
                f"📭 No transactions found in the last {days} days.\n\n"
                "Send photos of your finance journal pages to track transactions!"
            )
            return

        response_parts = [
            f"📋 **Transaction Log (Last {days} Days)**\n",
            f"*{len(transactions)} transactions found*\n"
        ]

        # Group by date
        current_date = None
        for tx in transactions[:limit]:
            if tx.date != current_date:
                current_date = tx.date
                response_parts.append(f"\n**{tx.date}**")
            
            emoji = {"IN": "💵", "OUT": "💸", "INV": "📈", "TFR": "🔄"}.get(tx.type, "•")
            sign = "+" if tx.type == "IN" else "-" if tx.type == "OUT" else ""
            response_parts.append(
                f"{emoji} {sign}₹{tx.amount:,.0f} | {tx.category} | {tx.note[:25]}"
            )

        if len(transactions) > limit:
            response_parts.append(f"\n*...and {len(transactions) - limit} more*")

        # Summary
        totals = finance_analyzer.get_totals(days)
        response_parts.extend([
            "",
            f"**Period Total:** ₹{totals['income']:,.0f} in, ₹{totals['expenses']:,.0f} out"
        ])

        await update.message.reply_text("\n".join(response_parts), parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Error in transactions_command: {e}", exc_info=True)
        await update.message.reply_text("❌ Error fetching transactions. Please try again.")


async def runway_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /runway command - detailed runway analysis for quitting job."""
    try:
        totals = finance_analyzer.get_totals(30)
        runway = finance_analyzer.get_runway_estimate()

        response_parts = [
            "🛫 **Runway to Freedom**\n",
            "*Your path to quitting the day job*\n",
        ]

        if runway and runway['monthly_burn'] > 0:
            monthly_burn = runway['monthly_burn']
            response_parts.append(f"**Monthly Burn Rate:** ₹{monthly_burn:,.0f}")

            if runway['current_savings']:
                current = runway['current_savings']
                months = runway['runway_months']
                response_parts.append(f"**Current Savings:** ₹{current:,.0f}")
                response_parts.append(f"**Current Runway:** {months:.1f} months")

                # Target analysis (6 months runway)
                target_months = 6
                target_savings = monthly_burn * target_months
                gap = target_savings - current

                response_parts.append(f"\n**Target (6 months):** ₹{target_savings:,.0f}")
                
                if gap > 0:
                    response_parts.append(f"**Gap:** ₹{gap:,.0f}")
                    # Estimate time to reach target
                    monthly_savings = totals['net']
                    if monthly_savings > 0:
                        months_to_target = gap / monthly_savings
                        target_date = datetime.now() + timedelta(days=months_to_target * 30)
                        response_parts.append(f"**ETA to Target:** {target_date.strftime('%B %Y')} ({months_to_target:.1f} months)")
                    else:
                        response_parts.append("⚠️ *Not saving enough to reach target*")
                else:
                    response_parts.append("✅ **You've hit your 6-month runway target!**")
            else:
                response_parts.append("\n*Add your current savings to Life Profile for full analysis*")
                response_parts.append(f"\nTo have 6 months runway, you need: ₹{monthly_burn * 6:,.0f}")

        else:
            response_parts.append("📭 Not enough data yet. Track more expenses to calculate runway.")

        response_parts.extend([
            "",
            "**Commands:**",
            "• `/spend` - See where money goes",
            "• `/save` - Find saving opportunities",
            "• `/balance` - Current financial state"
        ])

        await update.message.reply_text("\n".join(response_parts), parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Error in runway_command: {e}", exc_info=True)
        await update.message.reply_text("❌ Error calculating runway. Please try again.")


# =============================================================================
# INVESTMENT COMMANDS (Groww API)
# =============================================================================

async def portfolio_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /portfolio command - show complete portfolio summary."""
    if not groww_investments.is_configured():
        await update.message.reply_text(
            "📊 Groww API not configured.\n\n"
            "Add GROWW_API_KEY and GROWW_API_SECRET to your .env.local file."
        )
        return

    await update.message.reply_text("📊 Fetching your portfolio from Groww...")

    try:
        summary = await groww_investments.get_portfolio_summary()

        if summary["holdings_count"] == 0 and summary["positions_count"] == 0:
            await update.message.reply_text(
                "📭 No holdings or positions found in your Groww account."
            )
            return

        # Build response
        pnl_emoji = "📈" if summary["holdings_pnl"] >= 0 else "📉"
        
        response_parts = [
            "📊 **Your Investment Portfolio**\n",
            f"**Holdings:** {summary['holdings_count']} stocks",
            f"**Positions:** {summary['positions_count']} active",
            "",
            "**Portfolio Value:**",
            f"• Invested: ₹{summary['total_invested']:,.0f}",
            f"• Current: ₹{summary['total_current']:,.0f}",
            f"• {pnl_emoji} P&L: ₹{summary['holdings_pnl']:,.0f} ({summary['holdings_pnl_percent']:+.1f}%)",
        ]

        if summary["positions_pnl"] != 0:
            response_parts.append(f"• Positions P&L: ₹{summary['positions_pnl']:,.0f}")

        # Top holdings
        if summary["holdings"]:
            response_parts.append("\n**Top Holdings:**")
            for h in sorted(summary["holdings"], key=lambda x: x.invested_value, reverse=True)[:5]:
                pnl_sign = "+" if h.pnl >= 0 else ""
                response_parts.append(
                    f"• {h.symbol}: ₹{h.invested_value:,.0f} ({pnl_sign}{h.pnl_percent:.1f}%)"
                )

        response_parts.extend([
            "",
            "**Commands:**",
            "• `/holdings` - Detailed holdings list",
            "• `/gainers` - Top performing stocks",
            "• `/losers` - Underperforming stocks"
        ])

        await update.message.reply_text("\n".join(response_parts), parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Error in portfolio_command: {e}", exc_info=True)
        await update.message.reply_text("❌ Error fetching portfolio. Please try again.")


async def holdings_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /holdings command - show all stock holdings."""
    if not groww_investments.is_configured():
        await update.message.reply_text(
            "📊 Groww API not configured. Add credentials to .env.local"
        )
        return

    await update.message.reply_text("📈 Fetching your holdings...")

    try:
        holdings = await groww_investments.get_holdings()

        if not holdings:
            await update.message.reply_text("📭 No holdings found in your Groww account.")
            return

        # Calculate totals
        total_invested = sum(h.invested_value for h in holdings)
        total_current = sum(h.current_value for h in holdings)
        total_pnl = total_current - total_invested

        response_parts = [
            f"📈 **Your Holdings ({len(holdings)} stocks)**\n",
            f"**Total Invested:** ₹{total_invested:,.0f}",
            f"**Current Value:** ₹{total_current:,.0f}",
            f"**Total P&L:** ₹{total_pnl:,.0f}",
            "",
            "**All Holdings:**"
        ]

        # Sort by invested value
        for h in sorted(holdings, key=lambda x: x.invested_value, reverse=True):
            pnl_emoji = "🟢" if h.pnl >= 0 else "🔴"
            response_parts.append(
                f"{pnl_emoji} **{h.symbol}**\n"
                f"   {h.quantity} @ ₹{h.average_price:.2f} = ₹{h.invested_value:,.0f}"
            )

        # Truncate if too long
        response = "\n".join(response_parts)
        if len(response) > 4000:
            response = response[:3900] + "\n\n*...truncated. Use /portfolio for summary.*"

        await update.message.reply_text(response, parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Error in holdings_command: {e}", exc_info=True)
        await update.message.reply_text("❌ Error fetching holdings. Please try again.")


async def gainers_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /gainers command - show top gaining stocks."""
    if not groww_investments.is_configured():
        await update.message.reply_text("📊 Groww API not configured.")
        return

    await update.message.reply_text("📈 Finding your top gainers...")

    try:
        gainers = await groww_investments.get_top_gainers(10)

        if not gainers:
            await update.message.reply_text("📭 No gaining stocks found.")
            return

        response_parts = [
            f"📈 **Top Gainers ({len(gainers)} stocks)**\n"
        ]

        for i, h in enumerate(gainers, 1):
            response_parts.append(
                f"{i}. **{h.symbol}** +{h.pnl_percent:.1f}%\n"
                f"   P&L: +₹{h.pnl:,.0f} | Value: ₹{h.current_value:,.0f}"
            )

        await update.message.reply_text("\n".join(response_parts), parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Error in gainers_command: {e}", exc_info=True)
        await update.message.reply_text("❌ Error fetching gainers. Please try again.")


async def losers_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /losers command - show underperforming stocks."""
    if not groww_investments.is_configured():
        await update.message.reply_text("📊 Groww API not configured.")
        return

    await update.message.reply_text("📉 Finding underperformers...")

    try:
        losers = await groww_investments.get_top_losers(10)

        if not losers:
            await update.message.reply_text("✅ No losing stocks! All your investments are in profit.")
            return

        response_parts = [
            f"📉 **Underperformers ({len(losers)} stocks)**\n"
        ]

        for i, h in enumerate(losers, 1):
            response_parts.append(
                f"{i}. **{h.symbol}** {h.pnl_percent:.1f}%\n"
                f"   P&L: ₹{h.pnl:,.0f} | Value: ₹{h.current_value:,.0f}"
            )

        response_parts.extend([
            "",
            "*Consider reviewing these positions for potential action.*"
        ])

        await update.message.reply_text("\n".join(response_parts), parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Error in losers_command: {e}", exc_info=True)
        await update.message.reply_text("❌ Error fetching losers. Please try again.")


async def analyze_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /analyze command - portfolio analysis and suggestions."""
    if not groww_investments.is_configured():
        await update.message.reply_text("📊 Groww API not configured.")
        return

    await update.message.reply_text("🔍 Analyzing your portfolio...")

    try:
        analysis = await groww_investments.get_portfolio_analysis()

        if "error" in analysis:
            await update.message.reply_text(f"📭 {analysis['error']}")
            return

        # Diversification score emoji
        score = analysis["diversification_score"]
        if score >= 75:
            score_emoji = "🟢"
        elif score >= 50:
            score_emoji = "🟡"
        else:
            score_emoji = "🔴"

        response_parts = [
            "🔍 **Portfolio Analysis**\n",
            f"**Stocks:** {analysis['total_stocks']}",
            f"**Total Invested:** ₹{analysis['total_invested']:,.0f}",
            f"**Diversification:** {score_emoji} {score}/100",
        ]

        # Concentration risks
        if analysis["concentration_risk"]:
            response_parts.append("\n⚠️ **Concentration Risk:**")
            for risk in analysis["concentration_risk"]:
                response_parts.append(f"• {risk['symbol']}: {risk['weight']:.1f}% of portfolio")

        # Suggestions
        if analysis["suggestions"]:
            response_parts.append("\n💡 **Suggestions:**")
            for s in analysis["suggestions"][:5]:
                response_parts.append(f"• {s['reason']}")

        response_parts.extend([
            "",
            "Use `/suggest` for stock recommendations based on gaps."
        ])

        await update.message.reply_text("\n".join(response_parts), parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Error in analyze_command: {e}", exc_info=True)
        await update.message.reply_text("❌ Error analyzing portfolio. Please try again.")


async def insights_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /insights command - show daily insights."""
    await update.message.reply_text("🧠 Generating insights from your journal...")
    
    try:
        from jobs.insights import generate_daily_insights
        
        insights = await generate_daily_insights()
        
        if not insights:
            await update.message.reply_text(
                "📭 Not enough journal data yet for insights.\n\n"
                "Send more journal pages to build up your knowledge base!"
            )
            return
        
        response = "🌅 **Your Insights**\n\n" + "\n\n".join(insights)
        await update.message.reply_text(response, parse_mode="Markdown")
        
    except Exception as e:
        logger.error(f"Error in insights_command: {e}", exc_info=True)
        await update.message.reply_text("❌ Error generating insights. Please try again.")


async def method_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /method command - ARIA method quick reference."""
    # Check for subcommand
    subcommand = context.args[0].lower() if context.args else None
    
    if subcommand == "signifiers":
        response = """✏️ **ARIA Signifiers**

**Actions:**
`→` Started / Currently doing
`✓` Completed
`!` Urgent / Important
`?` Question / Blocker
`~` Feeling / Energy / Mood

**Tasks:**
`[ ]` Open (not started)
`[/]` In progress
`[x]` Done
`[>]` Migrated (moved forward)
`[-]` Dropped (intentionally)
`[@]` Delegated (note who)
`[?]` Blocked (waiting)

**Organization:**
`@` Event / Meeting
`""` Quote (exact words)
`#` Tag (domain, project)
`^` Cross-reference
`*` Key insight / Decision
`•` Parking lot / Idea
`+` Gratitude / Win"""

    elif subcommand == "work":
        response = """💼 **Work Mode**

**RUNWAY** (Start of session, 5 min)
```
Energy: ●●●○○
ANCHOR: [ONE most important thing]
MUST: (max 3 tasks)
FIXED: @ meetings
```

**STREAM** (During work)
```
10:30  → Started #Project
11:00  @ Standup
       "" Boss: "Friday deadline"
       * Decision: Deprioritize X
12:15  ? Blocker - need access
```

**LANDING** (End of session, 5-10 min)
```
ANCHOR: [✓/◐/✗] [note]
DONE: [x] what shipped
CARRYING: [/] in progress
TOMORROW'S ANCHOR: [seed]
```"""

    elif subcommand == "life":
        response = """🌱 **Life Mode**

**Daily:** Just capture (no template)
```
~ Tired today
→ 30 min piano
+ Mom called, good chat
? Should reach out to Raj?
• Idea: voice input for ARIA
! Check runway this week

#Stealth 2hrs on landing page
[x] Fixed auth bug
```

**Weekly Check-in** (Sunday, 10 min)
- How was this week? (one word)
- What felt good? (+)
- What felt hard? (-)
- Stealth check: Hours? Moving forward?
- People: Who connected? Who missed?
- Next week intention (not goal)

**Monthly** (Last day, 20 min)
- One sentence summary
- Runway check: savings ÷ burn = months
- Patterns noticed
- One intention"""

    elif subcommand == "learning":
        response = """📚 **Learning Mode**

**Study Session:**
```
SRC: [source material]

>> Key insight
-> Connection to other concept
?? Confusion (unresolved)

Q: Question
A: Answer

CONCEPT: [name]
WHAT: [definition]
WHY: [importance]
HOW: [application]

FORMULA: [name]
$$ LaTeX equation $$

SUMMARY: [key takeaways]
```

**Extras:**
`SRC:` Source material
`>>` Key insight
`->` Connection
`??` Confusion
`Q:/A:` Question/Answer pairs"""

    elif subcommand == "tags":
        response = """🏷️ **Domain Tags**

```
#Work     Day job (Work Journal only)
#Stealth  Startup work
#ML       Machine learning study
#Music    Piano / Guitar
#Finance  Money, runway
#Social   Relationships, people
#Health   Exercise, sleep, energy
#Ideas    Random thoughts
```

**Work-specific:**
`PR:` Pull request
`SHIP:` Deployment
`SPEC:` Specification"""

    else:
        response = """📖 **ARIA Method Reference**

*Work needs structure. Life needs space.*

**Quick Reference:**
`/method signifiers` - All signifiers
`/method work` - Work mode (RUNWAY/STREAM/LANDING)
`/method life` - Life mode (daily/weekly/monthly)
`/method learning` - Learning mode (study sessions)
`/method tags` - Domain tags

**Core Principles:**
• Work ≠ Life (different notebooks)
• Capture > Plan (write now, organize later)
• Energy-Aware (work with your brain)
• Messy Works (crooked lines are fine)
• LLM-Ready (consistent markers)

**Modes:**
| Mode | Structure | Vibe |
|------|-----------|------|
| Work | Session-based | Productive |
| Life | Freeform | Reflective |
| Learning | Concept-based | Curious |

**Zombie Rule:** Task migrated 3+ times? Do it this week or drop it. No guilt."""

    await update.message.reply_text(response, parse_mode="Markdown")


async def review_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /review command - show items needing manual review."""
    from digitizer.vision import VisionDigitizer
    
    review_deck = VisionDigitizer.get_review_deck()
    
    if not review_deck:
        await update.message.reply_text(
            "✅ **Review Deck Empty**\n\n"
            "No items need review. All extractions had high confidence!"
        )
        return
    
    # Filter to unreviewed items
    unreviewed = [item for item in review_deck if not item.get("reviewed", False)]
    
    if not unreviewed:
        await update.message.reply_text(
            "✅ **All Items Reviewed**\n\n"
            "You've reviewed all flagged items. Great job!"
        )
        return
    
    response_parts = [
        f"📋 **Review Deck ({len(unreviewed)} items)**\n",
        "*These extractions had low confidence and may need correction:*\n"
    ]
    
    for i, item in enumerate(unreviewed[:5]):
        confidence_pct = item['confidence'] * 100
        response_parts.append(
            f"**{i+1}. {item['date']}** ({confidence_pct:.0f}% confidence)\n"
            f"   {item['summary'][:60]}...\n"
            f"   Issues: {', '.join(item['issues'][:2])}"
        )
    
    if len(unreviewed) > 5:
        response_parts.append(f"\n*...and {len(unreviewed) - 5} more*")
    
    response_parts.extend([
        "",
        "**To review:**",
        "1. Open the note in Obsidian",
        "2. Compare with the original image",
        "3. Make corrections as needed",
        "4. Use `/review done <number>` to mark as reviewed"
    ])
    
    await update.message.reply_text("\n".join(response_parts), parse_mode="Markdown")


async def reset_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /reset command - clear all user content for fresh testing."""
    if not await _check_user_access(update, context):
        return
    
    import shutil
    
    await update.message.reply_text("🔄 Resetting ARIA folder...")
    
    try:
        # Folders to clear (remove all files but keep folder structure)
        folders_to_clear = [
            settings.obsidian.daily_path,
            settings.obsidian.people_path,
            settings.obsidian.projects_path,
            settings.obsidian.concepts_path,
            settings.obsidian.attachments_path,
        ]
        
        files_deleted = 0
        
        for folder in folders_to_clear:
            if folder.exists():
                for item in folder.iterdir():
                    if item.is_file() and not item.name.startswith('.'):
                        item.unlink()
                        files_deleted += 1
                    elif item.is_dir():
                        shutil.rmtree(item)
                        files_deleted += 1
        
        # Clear review deck
        from digitizer.vision import VisionDigitizer
        VisionDigitizer.clear_reviewed()
        
        # Recreate meta files with fresh content
        await writer.ensure_meta_files(force_recreate=True)
        
        await update.message.reply_text(
            f"✅ **Reset Complete!**\n\n"
            f"• Deleted {files_deleted} files\n"
            f"• Cleared Daily, People, Projects, Concepts, Attachments\n"
            f"• Recreated Meta scaffolding\n\n"
            f"Ready for fresh testing! 📝",
            parse_mode="Markdown"
        )
        logger.info(f"Reset complete: {files_deleted} files deleted")
        
    except Exception as e:
        logger.error(f"Error in reset: {e}", exc_info=True)
        await update.message.reply_text(f"❌ Error during reset: {str(e)[:200]}")


async def review_done_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /review done <number> - mark item as reviewed."""
    from digitizer.vision import VisionDigitizer
    
    if not context.args or len(context.args) < 2:
        await update.message.reply_text(
            "Usage: `/review done <number>`\n"
            "Example: `/review done 1`",
            parse_mode="Markdown"
        )
        return
    
    try:
        index = int(context.args[1]) - 1  # Convert to 0-indexed
        
        if VisionDigitizer.mark_reviewed(index):
            await update.message.reply_text(f"✅ Item {index + 1} marked as reviewed!")
            VisionDigitizer.clear_reviewed()
        else:
            await update.message.reply_text("❌ Invalid item number.")
            
    except ValueError:
        await update.message.reply_text("❌ Please provide a valid number.")


async def suggest_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /suggest command - stock suggestions based on portfolio gaps."""
    if not groww_investments.is_configured():
        await update.message.reply_text("📊 Groww API not configured.")
        return

    await update.message.reply_text("💡 Finding stocks to consider...")

    try:
        suggestions = await groww_investments.get_stock_suggestions()

        if not suggestions:
            await update.message.reply_text(
                "✅ Your portfolio looks well-diversified across major sectors!"
            )
            return

        response_parts = [
            "💡 **Stock Suggestions**\n",
            "*Based on sector gaps in your portfolio:*\n"
        ]

        for s in suggestions:
            response_parts.append(
                f"📌 **{s['symbol']}** ({s['sector']})\n"
                f"   {s['reason']}"
            )

        response_parts.extend([
            "",
            "⚠️ *This is not financial advice. Do your own research.*",
            "",
            "**Note:** Groww API only tracks stocks/F&O.",
            "Mutual funds are not available via API."
        ])

        await update.message.reply_text("\n".join(response_parts), parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Error in suggest_command: {e}", exc_info=True)
        await update.message.reply_text("❌ Error getting suggestions. Please try again.")


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle incoming photos - main digitization flow with multi-image support."""
    if not await _check_user_access(update, context):
        return
    
    user = update.effective_user
    logger.info(f"Received photo from {user.username or user.id}")
    
    # Check if this is part of a media group (multiple images sent together)
    media_group_id = update.message.media_group_id
    
    if media_group_id:
        # Initialize or get the pending images for this media group
        if "pending_media_groups" not in context.bot_data:
            context.bot_data["pending_media_groups"] = {}
        
        pending = context.bot_data["pending_media_groups"]
        
        if media_group_id not in pending:
            pending[media_group_id] = {
                "photos": [],
                "message": None,
                "user_id": user.id,
                "chat_id": update.effective_chat.id
            }
            # Send acknowledgment only for first image in group
            pending[media_group_id]["message"] = await update.message.reply_text(
                "✓ Received multiple images! Waiting for all pages..."
            )
        
        # Download this photo
        photo = update.message.photo[-1]
        file = await context.bot.get_file(photo.file_id)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        temp_filename = f"journal_{timestamp}.jpg"
        temp_path = Path(tempfile.gettempdir()) / temp_filename
        await file.download_to_drive(temp_path)
        
        pending[media_group_id]["photos"].append(temp_path)
        logger.info(f"Added photo {len(pending[media_group_id]['photos'])} to media group {media_group_id}")
        
        # Schedule processing after a short delay to collect all images
        # Use job queue if available, otherwise process after small delay
        import asyncio
        
        async def process_media_group():
            await asyncio.sleep(2)  # Wait for all images in group
            
            if media_group_id not in pending:
                return  # Already processed
            
            group_data = pending.pop(media_group_id)
            image_paths = group_data["photos"]
            processing_msg = group_data["message"]
            
            if not image_paths:
                return
            
            try:
                await processing_msg.edit_text(
                    f"📚 Processing {len(image_paths)} pages together..."
                )
                
                # Digitize all images together
                entry, complexity, confidence, issues = await digitizer.digitize_multiple(image_paths)
                logger.info(f"Multi-page digitized: {entry.date_str}, pages: {len(image_paths)}, confidence: {confidence:.2f}")
                
                # Save to Obsidian (pass all images for multi-page)
                additional_images = image_paths[1:] if len(image_paths) > 1 else None
                note_path = await writer.save_journal_entry(entry, image_paths[0], additional_images=additional_images)
                
                # Build response
                tags_str = " ".join(f"#{tag}" for tag in entry.domain_tags) if entry.domain_tags else "No tags"
                mode_emoji = {"work": "💼", "life": "🌱", "learning": "📚"}.get(entry.mode, "📝")
                
                if confidence >= 0.9:
                    confidence_indicator = "🟢"
                elif confidence >= 0.7:
                    confidence_indicator = "🟡"
                else:
                    confidence_indicator = "🔴"
                
                response_parts = [
                    f"{mode_emoji} **Digitized: {entry.date_str} ({entry.page_type})**",
                    f"📄 *{len(image_paths)} pages combined*",
                    f"",
                    f"**Summary:** {entry.summary}",
                    f"",
                    f"**Tags:** {tags_str}",
                    f"**Confidence:** {confidence_indicator} {confidence*100:.0f}%",
                ]
                
                if entry.mode == "work":
                    if entry.anchor:
                        response_parts.append(f"**Anchor:** {entry.anchor}")
                    response_parts.append(f"**Tasks:** {entry.task_summary()}")
                elif entry.mode == "life":
                    response_parts.append(f"**Mood:** {entry.mood.capitalize()}")
                elif entry.mode == "learning":
                    if entry.concepts:
                        response_parts.append(f"**Concepts:** {len(entry.concepts)}")
                
                response_parts.append(f"")
                response_parts.append(f"View in Obsidian: `[[{entry.date_str}]]`")
                
                await processing_msg.edit_text("\n".join(response_parts), parse_mode="Markdown")
                
                # Clean up temp files
                for path in image_paths:
                    path.unlink(missing_ok=True)
                    
            except Exception as e:
                logger.error(f"Error processing media group: {e}", exc_info=True)
                await processing_msg.edit_text(
                    f"❌ Error processing pages:\n`{str(e)[:200]}`",
                    parse_mode="Markdown"
                )
        
        # Start the delayed processing (only once per group)
        if len(pending[media_group_id]["photos"]) == 1:
            asyncio.create_task(process_media_group())
        
        return  # Don't process individually
    
    # Single image flow (original logic)
    processing_msg = await update.message.reply_text(
        "✓ Received! Processing your journal page..."
    )
    
    try:
        # Get the largest photo
        photo = update.message.photo[-1]
        
        # Download photo
        file = await context.bot.get_file(photo.file_id)
        
        # Create temp file
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        temp_filename = f"journal_{timestamp}.jpg"
        temp_path = Path(tempfile.gettempdir()) / temp_filename
        
        await file.download_to_drive(temp_path)
        logger.info(f"Downloaded photo to {temp_path}")
        
        # Digitize the image (now returns confidence and issues)
        entry, complexity, confidence, issues = await digitizer.digitize(temp_path)
        logger.info(f"Digitized entry: {entry.date_str}, complexity: {complexity}, confidence: {confidence:.2f}")
        
        # Save to Obsidian
        note_path = await writer.save_journal_entry(entry, temp_path)
        
        # Format response based on mode and page type
        tags_str = " ".join(f"#{tag}" for tag in entry.domain_tags) if entry.domain_tags else "No tags"
        
        # Mode-specific emoji
        mode_emoji = {"work": "💼", "life": "🌱", "learning": "📚"}.get(entry.mode, "📝")
        
        # Confidence indicator
        if confidence >= 0.9:
            confidence_indicator = "🟢"
        elif confidence >= 0.7:
            confidence_indicator = "🟡"
        else:
            confidence_indicator = "🔴"
        
        # Build response
        response_parts = [
            f"{mode_emoji} **Digitized: {entry.date_str} ({entry.page_type})**",
            f"",
            f"**Summary:** {entry.summary}",
            f"",
            f"**Tags:** {tags_str}",
            f"**Confidence:** {confidence_indicator} {confidence*100:.0f}%",
        ]
        
        # Add issues if low confidence
        if confidence < 0.7 and issues:
            response_parts.append("")
            response_parts.append("⚠️ **Needs Review:**")
            for issue in issues[:3]:
                response_parts.append(f"• {issue}")
            response_parts.append("")
            response_parts.append("Use `/review` to see items needing attention.")
        
        # Add mode-specific info
        if entry.mode == "work":
            if entry.anchor:
                response_parts.append(f"**Anchor:** {entry.anchor}")
            response_parts.append(f"**Tasks:** {entry.task_summary()}")
            if entry.events:
                response_parts.append(f"**Meetings:** {len(entry.events)}")
        
        elif entry.mode == "life":
            if entry.wins:
                response_parts.append(f"**Wins:** {len(entry.wins)}")
            if entry.feelings:
                response_parts.append(f"**Feelings logged:** {len(entry.feelings)}")
            if entry.transactions:
                response_parts.append(f"**Transactions:** {entry.finance_summary()}")
            response_parts.append(f"**Mood:** {entry.mood.capitalize()}")
        
        elif entry.mode == "learning":
            if entry.study_source:
                response_parts.append(f"**Source:** {entry.study_source}")
            if entry.concepts:
                response_parts.append(f"**Concepts:** {len(entry.concepts)}")
            if entry.qa_pairs:
                response_parts.append(f"**Q&A pairs:** {len(entry.qa_pairs)}")
            # Math/ML content summary
            math_summary = entry.math_summary()
            if math_summary:
                response_parts.append(f"**Math/ML:** {math_summary}")
            if entry.confusions:
                response_parts.append(f"**Confusions:** {len(entry.confusions)}")
        
        else:
            response_parts.append(f"**Tasks:** {entry.task_summary()}")
            response_parts.append(f"**Mood:** {entry.mood.capitalize()}")
        
        # Add people if mentioned
        if entry.people_mentioned:
            response_parts.append(f"**People:** {', '.join(entry.people_mentioned)}")
        
        response_parts.append(f"")
        response_parts.append(f"View in Obsidian: `[[{entry.date_str}]]`")
        
        response = "\n".join(response_parts)
        
        # Create inline keyboard for quick actions
        keyboard = [
            [
                InlineKeyboardButton("✓ Looks good", callback_data="confirm_entry"),
                InlineKeyboardButton("🔧 Fix something", callback_data="fix_entry"),
            ],
            [
                InlineKeyboardButton("📎 Add page", callback_data="add_page"),
                InlineKeyboardButton("📊 Stats", callback_data="show_stats"),
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        # Update the processing message with inline keyboard
        await processing_msg.edit_text(response, parse_mode="Markdown", reply_markup=reply_markup)
        
        # Clean up temp file
        temp_path.unlink(missing_ok=True)
        
    except Exception as e:
        logger.error(f"Error processing photo: {e}", exc_info=True)
        await processing_msg.edit_text(
            f"❌ Error processing your journal page:\n`{str(e)[:200]}`\n\n"
            "Please try again or send a clearer photo.",
            parse_mode="Markdown"
        )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle text messages."""
    text = update.message.text
    
    # Check if it looks like a question
    if text.endswith("?") or text.lower().startswith(("what", "when", "where", "who", "how", "why")):
        await update.message.reply_text(
            f"🔍 To search your journal, use:\n`/ask {text}`",
            parse_mode="Markdown"
        )
    else:
        await update.message.reply_text(
            "📸 Send me a photo of your journal page to digitize it!\n\n"
            "Or use /ask to search your journal."
        )


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle inline keyboard button presses."""
    query = update.callback_query
    await query.answer()  # Acknowledge the callback
    
    data = query.data
    
    if data == "confirm_entry":
        # Remove keyboard and add confirmation
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text("✅ Entry confirmed! Keep journaling 📓")
        
    elif data == "fix_entry":
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text(
            "🔧 **To fix an entry:**\n\n"
            "1. Open the note in Obsidian\n"
            "2. Make your corrections directly\n"
            "3. Use `/review` to see all items needing attention\n\n"
            "Or send the photo again for re-processing.",
            parse_mode="Markdown"
        )
        
    elif data == "add_page":
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text(
            "📎 **Adding more pages:**\n\n"
            "Send multiple photos at once (select multiple in your gallery) "
            "and I'll combine them into a single entry.",
            parse_mode="Markdown"
        )
        
    elif data == "show_stats":
        # Show quick stats
        daily_path = settings.obsidian.daily_path
        note_count = len(list(daily_path.glob("*.md"))) if daily_path.exists() else 0
        streak = _calculate_streak(daily_path)
        streak_emoji = "🔥" if streak > 0 else "❄️"
        
        await query.message.reply_text(
            f"📊 **Quick Stats**\n\n"
            f"📝 Total entries: {note_count}\n"
            f"{streak_emoji} Current streak: {streak} days\n\n"
            f"Use /stats for full statistics.",
            parse_mode="Markdown"
        )
    
    # Finance callbacks
    elif data == "spend_suggestions":
        suggestions = finance_analyzer.get_saving_suggestions(30)
        lines = ["💡 **Saving Suggestions**\n"]
        for suggestion in suggestions[:5]:
            lines.append(suggestion)
        await query.message.reply_text("\n".join(lines), parse_mode="Markdown")
        
    elif data.startswith("spend_"):
        period = data.replace("spend_", "")
        days = {"week": 7, "month": 30, "3months": 90}.get(period, 30)
        totals = finance_analyzer.get_totals(days)
        by_category = finance_analyzer.get_spending_by_category(days)
        
        # Build visual spending breakdown
        total_out = totals["expenses"]
        period_label = {"week": "This Week", "month": "This Month", "3months": "3 Months"}.get(period, period)
        lines = [f"💰 **Spending ({period_label})**\n"]
        
        if total_out > 0:
            for category, amount in list(by_category.items())[:6]:
                pct = (amount / total_out * 100)
                bar_filled = int(pct / 10)
                bar = "█" * bar_filled + "░" * (10 - bar_filled)
                lines.append(f"`{bar}` {category}: ₹{amount:,.0f} ({pct:.0f}%)")
            lines.append(f"\n**Total:** ₹{total_out:,.0f}")
        else:
            lines.append("No spending data for this period.")
        
        await query.message.reply_text("\n".join(lines), parse_mode="Markdown")


def setup_handlers(application: Application):
    """Register all handlers with the application."""
    # Command handlers
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("tip", tip_command))
    application.add_handler(CommandHandler("today", today_command))
    application.add_handler(CommandHandler("week", week_command))
    application.add_handler(CommandHandler("ask", ask_command))
    application.add_handler(CommandHandler("profile", profile_command))
    application.add_handler(CommandHandler("stats", stats_command))
    application.add_handler(CommandHandler("method", method_command))
    
    # Financial commands
    application.add_handler(CommandHandler("spend", spend_command))
    application.add_handler(CommandHandler("save", save_command))
    application.add_handler(CommandHandler("balance", balance_command))
    application.add_handler(CommandHandler("transactions", transactions_command))
    application.add_handler(CommandHandler("runway", runway_command))
    
    # Investment commands (Groww API)
    application.add_handler(CommandHandler("portfolio", portfolio_command))
    application.add_handler(CommandHandler("holdings", holdings_command))
    application.add_handler(CommandHandler("gainers", gainers_command))
    application.add_handler(CommandHandler("losers", losers_command))
    application.add_handler(CommandHandler("analyze", analyze_command))
    application.add_handler(CommandHandler("suggest", suggest_command))
    
    # Intelligence commands
    application.add_handler(CommandHandler("insights", insights_command))
    application.add_handler(CommandHandler("review", review_command))
    
    # Dev commands
    application.add_handler(CommandHandler("reset", reset_command))
    
    # Photo handler
    application.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    
    # Text handler (catch-all)
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    
    # Callback handler for inline keyboards
    application.add_handler(CallbackQueryHandler(handle_callback))
    
    # Error handler for network issues
    async def error_handler(update, context):
        """Handle errors gracefully."""
        import telegram.error
        error = context.error
        
        # Ignore network errors (transient)
        if isinstance(error, telegram.error.NetworkError):
            logger.warning(f"Network error (will retry): {error}")
            return
        
        # Log other errors
        logger.error(f"Update {update} caused error: {error}", exc_info=context.error)
    
    application.add_error_handler(error_handler)
    
    logger.info("Handlers registered successfully")
