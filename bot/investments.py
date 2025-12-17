"""
Groww API integration for investment tracking.
Uses TOTP authentication for secure access.
"""

import logging
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field
from datetime import datetime

import pyotp

from config import settings

logger = logging.getLogger(__name__)


@dataclass
class Holding:
    """A single stock holding."""
    symbol: str
    isin: str
    quantity: int
    average_price: float
    current_price: float = 0.0
    
    @property
    def invested_value(self) -> float:
        return self.quantity * self.average_price
    
    @property
    def current_value(self) -> float:
        return self.quantity * self.current_price if self.current_price else self.invested_value
    
    @property
    def pnl(self) -> float:
        return self.current_value - self.invested_value
    
    @property
    def pnl_percent(self) -> float:
        if self.invested_value == 0:
            return 0
        return (self.pnl / self.invested_value) * 100


@dataclass
class Position:
    """A trading position (intraday or F&O)."""
    symbol: str
    segment: str
    quantity: int
    net_price: float
    realised_pnl: float
    exchange: str


class GrowwInvestments:
    """Interface to Groww API for investment tracking."""

    def __init__(self):
        self.api_key = settings.groww.api_key
        self.api_secret = settings.groww.api_secret
        self._groww_api = None
        self._access_token = None
        self._token_time = None

    def _get_totp(self) -> str:
        """Generate TOTP code from secret."""
        totp_gen = pyotp.TOTP(self.api_secret)
        return totp_gen.now()

    def _authenticate(self) -> bool:
        """Authenticate with Groww API using TOTP."""
        try:
            from growwapi import GrowwAPI
            
            totp = self._get_totp()
            self._access_token = GrowwAPI.get_access_token(
                api_key=self.api_key,
                totp=totp
            )
            self._groww_api = GrowwAPI(self._access_token)
            self._token_time = datetime.now()
            logger.info("Successfully authenticated with Groww API")
            return True
        except Exception as e:
            logger.error(f"Groww authentication failed: {e}")
            return False

    def _ensure_authenticated(self) -> bool:
        """Ensure we have a valid API connection."""
        # Re-authenticate if no token or token is old (> 1 hour)
        if self._groww_api is None or self._token_time is None:
            return self._authenticate()
        
        age = (datetime.now() - self._token_time).total_seconds()
        if age > 3600:  # Re-auth after 1 hour
            return self._authenticate()
        
        return True

    def is_configured(self) -> bool:
        """Check if Groww API is configured."""
        return bool(self.api_key and self.api_secret)

    async def get_holdings(self) -> List[Holding]:
        """Fetch all holdings from Groww."""
        if not self.is_configured():
            logger.warning("Groww API not configured")
            return []

        if not self._ensure_authenticated():
            return []

        try:
            response = self._groww_api.get_holdings_for_user(timeout=10)
            holdings = []
            
            for h in response.get("holdings", []):
                holdings.append(Holding(
                    symbol=h.get("trading_symbol", ""),
                    isin=h.get("isin", ""),
                    quantity=int(h.get("quantity", 0)),
                    average_price=float(h.get("average_price", 0)),
                ))
            
            logger.info(f"Fetched {len(holdings)} holdings from Groww")
            return holdings
            
        except Exception as e:
            logger.error(f"Error fetching holdings: {e}")
            return []

    async def get_positions(self, segment: str = None) -> List[Position]:
        """Fetch trading positions from Groww."""
        if not self.is_configured():
            return []

        if not self._ensure_authenticated():
            return []

        try:
            if segment:
                response = self._groww_api.get_positions_for_user(segment=segment)
            else:
                response = self._groww_api.get_positions_for_user()
            
            positions = []
            for p in response.get("positions", []):
                positions.append(Position(
                    symbol=p.get("trading_symbol", ""),
                    segment=p.get("segment", ""),
                    quantity=int(p.get("quantity", 0)),
                    net_price=float(p.get("net_price", 0)),
                    realised_pnl=float(p.get("realised_pnl", 0)),
                    exchange=p.get("exchange", ""),
                ))
            
            logger.info(f"Fetched {len(positions)} positions from Groww")
            return positions
            
        except Exception as e:
            logger.error(f"Error fetching positions: {e}")
            return []

    async def get_portfolio_summary(self) -> Dict[str, Any]:
        """Get a summary of the entire portfolio."""
        holdings = await self.get_holdings()
        positions = await self.get_positions()

        total_invested = sum(h.invested_value for h in holdings)
        total_current = sum(h.current_value for h in holdings)
        total_pnl = total_current - total_invested
        pnl_percent = (total_pnl / total_invested * 100) if total_invested > 0 else 0

        # Positions P&L
        positions_pnl = sum(p.realised_pnl for p in positions)

        return {
            "holdings_count": len(holdings),
            "positions_count": len(positions),
            "total_invested": total_invested,
            "total_current": total_current,
            "holdings_pnl": total_pnl,
            "holdings_pnl_percent": pnl_percent,
            "positions_pnl": positions_pnl,
            "total_pnl": total_pnl + positions_pnl,
            "holdings": holdings,
            "positions": positions,
        }

    async def get_top_holdings(self, limit: int = 5) -> List[Holding]:
        """Get top holdings by invested value."""
        holdings = await self.get_holdings()
        holdings.sort(key=lambda h: h.invested_value, reverse=True)
        return holdings[:limit]

    async def get_top_gainers(self, limit: int = 5) -> List[Holding]:
        """Get top gainers by P&L percent."""
        holdings = await self.get_holdings()
        # Only include those with positive P&L
        gainers = [h for h in holdings if h.pnl > 0]
        gainers.sort(key=lambda h: h.pnl_percent, reverse=True)
        return gainers[:limit]

    async def get_top_losers(self, limit: int = 5) -> List[Holding]:
        """Get top losers by P&L percent."""
        holdings = await self.get_holdings()
        # Only include those with negative P&L
        losers = [h for h in holdings if h.pnl < 0]
        losers.sort(key=lambda h: h.pnl_percent)
        return losers[:limit]

    async def get_portfolio_analysis(self) -> Dict[str, Any]:
        """Analyze portfolio for diversification and suggestions."""
        holdings = await self.get_holdings()
        
        if not holdings:
            return {"error": "No holdings found"}
        
        # Sector analysis (simplified - based on common stock patterns)
        analysis = {
            "total_stocks": len(holdings),
            "total_invested": sum(h.invested_value for h in holdings),
            "concentration_risk": [],
            "suggestions": [],
            "diversification_score": 0,
        }
        
        total_value = analysis["total_invested"]
        
        # Check concentration risk (any stock > 20% of portfolio)
        for h in holdings:
            weight = (h.invested_value / total_value * 100) if total_value > 0 else 0
            if weight > 20:
                analysis["concentration_risk"].append({
                    "symbol": h.symbol,
                    "weight": weight,
                    "suggestion": f"Consider reducing {h.symbol} position (currently {weight:.1f}% of portfolio)"
                })
        
        # Check for underperformers to consider selling
        losers = [h for h in holdings if h.pnl_percent < -15]
        for h in losers:
            analysis["suggestions"].append({
                "type": "review",
                "symbol": h.symbol,
                "reason": f"{h.symbol} is down {abs(h.pnl_percent):.1f}%. Review if fundamentals still hold."
            })
        
        # Diversification score (more stocks = better, up to a point)
        if len(holdings) >= 15:
            analysis["diversification_score"] = 90
        elif len(holdings) >= 10:
            analysis["diversification_score"] = 75
        elif len(holdings) >= 5:
            analysis["diversification_score"] = 50
        else:
            analysis["diversification_score"] = 25
            analysis["suggestions"].append({
                "type": "diversify",
                "reason": f"Only {len(holdings)} stocks. Consider adding more for diversification."
            })
        
        # Reduce score for concentration
        if analysis["concentration_risk"]:
            analysis["diversification_score"] -= len(analysis["concentration_risk"]) * 10
        
        return analysis

    async def get_stock_suggestions(self) -> List[Dict[str, str]]:
        """Get stock suggestions based on portfolio gaps and market trends."""
        holdings = await self.get_holdings()
        current_symbols = {h.symbol for h in holdings}
        
        # Popular quality stocks by sector (curated list)
        sector_stocks = {
            "IT": ["TCS", "INFY", "WIPRO", "HCLTECH", "TECHM"],
            "Banking": ["HDFCBANK", "ICICIBANK", "KOTAKBANK", "SBIN", "AXISBANK"],
            "FMCG": ["HINDUNILVR", "ITC", "NESTLEIND", "BRITANNIA", "DABUR"],
            "Pharma": ["SUNPHARMA", "DRREDDY", "CIPLA", "DIVISLAB", "APOLLOHOSP"],
            "Auto": ["MARUTI", "TATAMOTORS", "M&M", "BAJAJ-AUTO", "HEROMOTOCO"],
            "Energy": ["RELIANCE", "ONGC", "NTPC", "POWERGRID", "ADANIGREEN"],
            "Finance": ["BAJFINANCE", "BAJAJFINSV", "HDFC", "SBILIFE", "HDFCLIFE"],
            "Metals": ["TATASTEEL", "HINDALCO", "JSWSTEEL", "VEDL", "COALINDIA"],
        }
        
        suggestions = []
        
        # Find sectors where user has no exposure
        for sector, stocks in sector_stocks.items():
            has_exposure = any(s in current_symbols for s in stocks)
            if not has_exposure:
                # Suggest top stock from this sector
                suggestions.append({
                    "symbol": stocks[0],
                    "sector": sector,
                    "reason": f"No {sector} exposure. {stocks[0]} is a market leader.",
                    "type": "sector_gap"
                })
        
        # Limit suggestions
        return suggestions[:5]


# Global instance
groww_investments = GrowwInvestments()
