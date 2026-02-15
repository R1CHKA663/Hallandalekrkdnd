"""
EASY MONEY Casino - Risk Manager
Anti-minus система и контроль рисков
"""
from typing import Dict, Optional, Tuple
from datetime import datetime, timezone, timedelta
import logging
import asyncio

logger = logging.getLogger(__name__)

class RiskManager:
    """
    Система управления рисками казино
    - Контроль bank exposure
    - Anti-minus protection
    - Dynamic max_bet adjustment
    - Big win monitoring
    """
    
    def __init__(self):
        # Глобальные настройки
        self.bank_total = 100000.0  # Общий банкролл казино
        self.max_exposure_percent = 5  # Макс % от банка на одну ставку
        self.daily_loss_threshold = 10000  # Порог дневного убытка
        
        # Статистика за день
        self.daily_stats = {
            "bets_total": 0,
            "wins_total": 0,
            "losses_total": 0,
            "profit": 0,
            "big_wins": [],  # Большие выигрыши
            "reset_time": datetime.now(timezone.utc)
        }
        
        # Игровые банки
        self.game_banks = {
            "dice": 10000,
            "mines": 10000,
            "tower": 10000,
            "bubbles": 10000,
            "crash": 20000,
            "x100": 20000,
        }
        
        # Dynamic limits per user
        self.user_limits: Dict[str, Dict] = {}  # user_id -> limits
        
        # Fraud indicators
        self.suspicious_users: set = set()
    
    def reset_daily_stats(self):
        """Сброс дневной статистики в полночь"""
        now = datetime.now(timezone.utc)
        if now.date() > self.daily_stats["reset_time"].date():
            self.daily_stats = {
                "bets_total": 0,
                "wins_total": 0,
                "losses_total": 0,
                "profit": 0,
                "big_wins": [],
                "reset_time": now
            }
            logger.info("📊 Daily stats reset")
    
    def get_max_bet(self, game: str, user_id: str = None) -> float:
        """
        Получить максимальную ставку для игры
        Учитывает:
        - Банк игры
        - Дневной убыток
        - User-specific limits
        """
        base_max = self.game_banks.get(game, 10000) * 0.05  # 5% от банка
        
        # Если день в минусе - уменьшаем лимиты
        if self.daily_stats["profit"] < -self.daily_loss_threshold:
            base_max *= 0.5  # Снижаем на 50%
            logger.warning(f"⚠️ Daily loss threshold reached, reducing max bet to {base_max}")
        
        # User-specific limits
        if user_id and user_id in self.user_limits:
            user_max = self.user_limits[user_id].get("max_bet", base_max)
            base_max = min(base_max, user_max)
        
        return max(1, base_max)
    
    def check_bet_allowed(self, game: str, bet_amount: float, 
                         potential_win: float, user_id: str) -> Tuple[bool, str]:
        """
        Проверка разрешена ли ставка
        Returns: (allowed, reason)
        """
        self.reset_daily_stats()
        
        # Проверка на подозрительного пользователя
        if user_id in self.suspicious_users:
            return False, "Account under review"
        
        # Проверка max bet
        max_bet = self.get_max_bet(game, user_id)
        if bet_amount > max_bet:
            return False, f"Maximum bet is {max_bet:.0f}₽"
        
        # Проверка exposure (потенциальный выигрыш vs банк)
        game_bank = self.game_banks.get(game, 10000)
        max_exposure = game_bank * (self.max_exposure_percent / 100)
        
        if potential_win > max_exposure:
            return False, f"Win exceeds maximum exposure"
        
        # Проверка общего дневного exposure
        total_daily_exposure = self.daily_stats["wins_total"] + potential_win
        if total_daily_exposure > self.bank_total * 0.2:  # 20% от общего банка
            logger.warning(f"⚠️ Daily exposure limit approaching: {total_daily_exposure}")
        
        return True, "OK"
    
    def should_player_win(self, base_rtp: float, user_id: str, 
                          multiplier: float, game: str, 
                          bet_amount: float) -> Tuple[bool, float]:
        """
        Определение выигрыша с учётом risk management
        Returns: (should_win, adjusted_rtp)
        """
        import random
        
        adjusted_rtp = base_rtp
        
        # Anti-minus: если день в минусе - снижаем RTP
        if self.daily_stats["profit"] < -self.daily_loss_threshold:
            adjustment = min(0.1, abs(self.daily_stats["profit"]) / self.daily_loss_threshold * 0.1)
            adjusted_rtp -= adjustment * 100
            logger.info(f"📉 RTP adjusted due to daily loss: {base_rtp}% -> {adjusted_rtp}%")
        
        # Anti-plus: если день в плюсе - немного увеличиваем RTP
        elif self.daily_stats["profit"] > self.daily_loss_threshold:
            adjusted_rtp += 2  # +2% к RTP
        
        # User-specific modifiers
        if user_id in self.user_limits:
            user_rtp_mod = self.user_limits[user_id].get("rtp_modifier", 0)
            adjusted_rtp += user_rtp_mod
        
        # Высокий множитель = меньше шанс
        if multiplier > 10:
            adjusted_rtp -= (multiplier - 10) * 0.5
        
        # Не допускаем RTP ниже минимального
        adjusted_rtp = max(adjusted_rtp, 70)
        
        should_win = random.random() * 100 < adjusted_rtp
        
        return should_win, adjusted_rtp
    
    def record_bet_result(self, game: str, bet_amount: float, 
                          win_amount: float, user_id: str):
        """Записать результат ставки в статистику"""
        self.reset_daily_stats()
        
        self.daily_stats["bets_total"] += bet_amount
        
        if win_amount > 0:
            self.daily_stats["wins_total"] += win_amount
            profit = bet_amount - win_amount  # Для казино: ставка - выигрыш
            
            # Большой выигрыш
            if win_amount >= 5000:
                self.daily_stats["big_wins"].append({
                    "user_id": user_id,
                    "game": game,
                    "bet": bet_amount,
                    "win": win_amount,
                    "time": datetime.now(timezone.utc).isoformat()
                })
                logger.warning(f"🏆 Big win: {user_id} won {win_amount}₽ in {game}")
        else:
            self.daily_stats["losses_total"] += bet_amount
            profit = bet_amount
        
        self.daily_stats["profit"] += profit
        
        # Обновляем банк игры
        if game in self.game_banks:
            self.game_banks[game] += profit
    
    def set_user_limit(self, user_id: str, max_bet: float = None, 
                       rtp_modifier: float = None):
        """Установить лимиты для пользователя"""
        if user_id not in self.user_limits:
            self.user_limits[user_id] = {}
        
        if max_bet is not None:
            self.user_limits[user_id]["max_bet"] = max_bet
        if rtp_modifier is not None:
            self.user_limits[user_id]["rtp_modifier"] = rtp_modifier
    
    def flag_suspicious_user(self, user_id: str, reason: str):
        """Пометить пользователя как подозрительного"""
        self.suspicious_users.add(user_id)
        logger.warning(f"🚨 User flagged as suspicious: {user_id} - {reason}")
    
    def unflag_user(self, user_id: str):
        """Снять флаг подозрительности"""
        self.suspicious_users.discard(user_id)
    
    def get_stats(self) -> dict:
        """Получить текущую статистику"""
        self.reset_daily_stats()
        return {
            "daily_bets": self.daily_stats["bets_total"],
            "daily_wins": self.daily_stats["wins_total"],
            "daily_losses": self.daily_stats["losses_total"],
            "daily_profit": self.daily_stats["profit"],
            "big_wins_count": len(self.daily_stats["big_wins"]),
            "game_banks": self.game_banks.copy(),
            "suspicious_users": len(self.suspicious_users),
            "bank_total": self.bank_total
        }
    
    def check_fraud_indicators(self, user_id: str, bet_pattern: list) -> list:
        """
        Проверка на признаки мошенничества
        bet_pattern: список последних ставок [(bet, win, game, time), ...]
        """
        indicators = []
        
        if not bet_pattern:
            return indicators
        
        # Проверка: слишком много выигрышей подряд
        wins_in_row = sum(1 for _, win, _, _ in bet_pattern[-10:] if win > 0)
        if wins_in_row >= 8:
            indicators.append("HIGH_WIN_STREAK")
        
        # Проверка: слишком быстрые ставки
        times = [t for _, _, _, t in bet_pattern[-5:]]
        if len(times) >= 5:
            time_diffs = []
            for i in range(1, len(times)):
                try:
                    t1 = datetime.fromisoformat(times[i-1].replace("Z", "+00:00"))
                    t2 = datetime.fromisoformat(times[i].replace("Z", "+00:00"))
                    time_diffs.append((t2 - t1).total_seconds())
                except:
                    pass
            
            if time_diffs and sum(time_diffs) / len(time_diffs) < 1:
                indicators.append("SUSPICIOUS_SPEED")
        
        # Проверка: только большие множители
        high_mult_wins = sum(1 for bet, win, _, _ in bet_pattern[-20:] 
                            if win > 0 and win / max(bet, 1) > 5)
        if high_mult_wins >= 5:
            indicators.append("HIGH_MULTIPLIER_PATTERN")
        
        return indicators


# Глобальный экземпляр Risk Manager
risk_manager = RiskManager()


# API Endpoints для Risk Manager
from fastapi import APIRouter

risk_router = APIRouter(prefix="/risk", tags=["Risk Management"])

@risk_router.get("/stats")
async def get_risk_stats():
    """Получить статистику рисков"""
    return {
        "success": True,
        "stats": risk_manager.get_stats()
    }

@risk_router.get("/game/{game}/limits")
async def get_game_limits(game: str):
    """Получить лимиты для игры"""
    return {
        "success": True,
        "game": game,
        "max_bet": risk_manager.get_max_bet(game),
        "bank": risk_manager.game_banks.get(game, 0)
    }

@risk_router.post("/user/{user_id}/limit")
async def set_user_limits(user_id: str, max_bet: float = None, rtp_mod: float = None):
    """Установить лимиты для пользователя (Admin only)"""
    risk_manager.set_user_limit(user_id, max_bet, rtp_mod)
    return {"success": True, "message": f"Limits set for {user_id}"}

@risk_router.post("/user/{user_id}/flag")
async def flag_user(user_id: str, reason: str = "Manual flag"):
    """Пометить пользователя как подозрительного (Admin only)"""
    risk_manager.flag_suspicious_user(user_id, reason)
    return {"success": True, "message": f"User {user_id} flagged"}

@risk_router.post("/user/{user_id}/unflag")
async def unflag_user(user_id: str):
    """Снять флаг с пользователя (Admin only)"""
    risk_manager.unflag_user(user_id)
    return {"success": True, "message": f"User {user_id} unflagged"}
