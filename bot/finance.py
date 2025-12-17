"""
Financial analysis and commands for ARIA bot.
Reads transaction data from Obsidian notes and provides insights.
"""

import logging
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass, field
from collections import defaultdict

from config import settings

logger = logging.getLogger(__name__)


@dataclass
class TransactionRecord:
    """A single transaction extracted from notes."""
    date: str
    type: str  # IN, OUT, TFR, INV
    amount: float
    category: str
    note: str
    source_file: str


class FinanceAnalyzer:
    """Analyze financial data from Obsidian notes."""

    def __init__(self):
        self.daily_path = settings.obsidian.daily_path

    def _parse_transactions_from_note(self, note_path: Path) -> List[TransactionRecord]:
        """Extract transactions from a single note."""
        transactions = []
        try:
            content = note_path.read_text()
            date_match = re.search(r'date:\s*(\d{4}-\d{2}-\d{2})', content)
            note_date = date_match.group(1) if date_match else note_path.stem[:10]

            # Look for transaction patterns
            # Pattern 1: Markdown list format from our templates
            # - **OUT** ₹1,000 | Food | Lunch
            pattern1 = re.findall(
                r'-\s*\*\*(\w+)\*\*\s*₹?([\d,]+(?:\.\d+)?)\s*\|\s*([^|]+)\s*\|\s*(.+)',
                content
            )
            for match in pattern1:
                tx_type, amount, category, note = match
                transactions.append(TransactionRecord(
                    date=note_date,
                    type=tx_type.upper(),
                    amount=float(amount.replace(',', '')),
                    category=category.strip(),
                    note=note.strip(),
                    source_file=note_path.name
                ))

            # Pattern 2: Simple format from raw transcription
            # OUT 250 Food Lunch with Raj
            pattern2 = re.findall(
                r'(IN|OUT|TFR|INV)\s+([\d,]+(?:\.\d+)?)\s+(\w+)\s+(.+?)(?:\n|$)',
                content,
                re.IGNORECASE
            )
            for match in pattern2:
                tx_type, amount, category, note = match
                # Avoid duplicates from pattern1
                amt = float(amount.replace(',', ''))
                if not any(t.amount == amt and t.type == tx_type.upper() for t in transactions):
                    transactions.append(TransactionRecord(
                        date=note_date,
                        type=tx_type.upper(),
                        amount=amt,
                        category=category.strip(),
                        note=note.strip(),
                        source_file=note_path.name
                    ))

        except Exception as e:
            logger.error(f"Error parsing transactions from {note_path}: {e}")

        return transactions

    def get_all_transactions(self, days: int = 30) -> List[TransactionRecord]:
        """Get all transactions from the last N days."""
        all_transactions = []
        cutoff_date = datetime.now() - timedelta(days=days)

        if not self.daily_path.exists():
            return []

        for note_path in self.daily_path.glob("*.md"):
            try:
                # Parse date from filename
                date_str = note_path.stem[:10]
                note_date = datetime.strptime(date_str, "%Y-%m-%d")
                if note_date >= cutoff_date:
                    transactions = self._parse_transactions_from_note(note_path)
                    all_transactions.extend(transactions)
            except ValueError:
                continue

        # Sort by date descending
        all_transactions.sort(key=lambda t: t.date, reverse=True)
        return all_transactions

    def get_spending_by_category(self, days: int = 30) -> Dict[str, float]:
        """Get total spending grouped by category."""
        transactions = self.get_all_transactions(days)
        by_category = defaultdict(float)

        for tx in transactions:
            if tx.type == "OUT":
                by_category[tx.category] += tx.amount

        return dict(sorted(by_category.items(), key=lambda x: -x[1]))

    def get_top_expenses(self, days: int = 30, limit: int = 10) -> List[TransactionRecord]:
        """Get the largest individual expenses."""
        transactions = self.get_all_transactions(days)
        expenses = [tx for tx in transactions if tx.type == "OUT"]
        expenses.sort(key=lambda t: -t.amount)
        return expenses[:limit]

    def get_totals(self, days: int = 30) -> Dict[str, float]:
        """Get total income, expenses, investments, transfers."""
        transactions = self.get_all_transactions(days)

        totals = {
            "income": sum(tx.amount for tx in transactions if tx.type == "IN"),
            "expenses": sum(tx.amount for tx in transactions if tx.type == "OUT"),
            "investments": sum(tx.amount for tx in transactions if tx.type == "INV"),
            "transfers": sum(tx.amount for tx in transactions if tx.type == "TFR"),
        }
        totals["net"] = totals["income"] - totals["expenses"]
        totals["savings_rate"] = (
            (totals["income"] - totals["expenses"]) / totals["income"] * 100
            if totals["income"] > 0 else 0
        )

        return totals

    def get_saving_suggestions(self, days: int = 30) -> List[str]:
        """Analyze spending patterns and suggest where to save."""
        transactions = self.get_all_transactions(days)
        by_category = {}
        for tx in transactions:
            if tx.type == "OUT":
                by_category[tx.category] = by_category.get(tx.category, 0) + tx.amount
        by_category = dict(sorted(by_category.items(), key=lambda x: -x[1]))
        
        top_expenses = sorted([tx for tx in transactions if tx.type == "OUT"], key=lambda t: -t.amount)[:5]
        
        total_in = sum(tx.amount for tx in transactions if tx.type == "IN")
        total_out = sum(tx.amount for tx in transactions if tx.type == "OUT")
        
        suggestions = []

        # High spending categories
        if total_out > 0:
            for category, amount in by_category.items():
                pct = (amount / total_out) * 100
                if pct > 30:
                    suggestions.append(
                        f"🔴 **{category}** is {pct:.0f}% of spending (₹{amount:,.0f}). Consider setting a budget."
                    )
                elif pct > 20:
                    suggestions.append(
                        f"🟡 **{category}** is {pct:.0f}% of spending (₹{amount:,.0f}). Monitor this category."
                    )

        # Large individual expenses
        expense_count = len([tx for tx in transactions if tx.type == "OUT"])
        if top_expenses and expense_count > 0:
            avg_expense = total_out / expense_count
            for tx in top_expenses[:3]:
                if tx.amount > avg_expense * 5:
                    suggestions.append(
                        f"💸 Large expense: ₹{tx.amount:,.0f} on {tx.category} ({tx.note})"
                    )

        # Savings rate
        savings_rate = ((total_in - total_out) / total_in * 100) if total_in > 0 else 0
        if savings_rate < 20:
            suggestions.append(
                f"📉 Savings rate is only {savings_rate:.0f}%. Aim for 20%+ to build runway."
            )
        elif savings_rate > 40:
            suggestions.append(
                f"✅ Great savings rate of {savings_rate:.0f}%! Keep it up."
            )

        # Recurring patterns (simplified)
        if "Subscriptions" in by_category and by_category["Subscriptions"] > 2000:
            suggestions.append(
                f"🔄 Subscriptions total ₹{by_category['Subscriptions']:,.0f}. Review if all are needed."
            )

        if not suggestions:
            suggestions.append("✅ Spending looks healthy! No major concerns detected.")

        return suggestions

    def get_runway_estimate(self) -> Optional[Dict[str, float]]:
        """Estimate runway based on spending patterns."""
        totals = self.get_totals(30)

        if totals["expenses"] == 0:
            return None

        monthly_burn = totals["expenses"]

        # Try to read current savings from Life Profile
        profile_path = settings.obsidian.meta_path / "Life-Profile.md"
        current_savings = None

        if profile_path.exists():
            try:
                content = profile_path.read_text()
                # Look for runway/savings info
                match = re.search(r'Current.*?₹\s*([\d,]+)', content)
                if match:
                    current_savings = float(match.group(1).replace(',', ''))
            except Exception:
                pass

        return {
            "monthly_burn": monthly_burn,
            "current_savings": current_savings,
            "runway_months": current_savings / monthly_burn if current_savings else None,
        }


# Global analyzer instance
finance_analyzer = FinanceAnalyzer()
