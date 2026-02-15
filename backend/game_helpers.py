"""
Вспомогательные функции для игр с поддержкой MySQL
Dual Balance система + Wager система
"""
from mysql_service import mysql_service
from motor.motor_asyncio import AsyncIOMotorClient
import logging
from typing import Dict, Optional, Tuple

logger = logging.getLogger(__name__)

async def place_bet_dual_balance(user_id: str, bet_amount: float, game: str, 
                                 db, game_data: Dict = None) -> Optional[Dict]:
    """
    Размещение ставки с dual balance системой
    Возвращает: {"from_real": float, "from_bonus": float, "bet_id": str}
    """
    try:
        # Списываем ставку (сначала real, потом bonus)
        bet_source = await mysql_service.deduct_bet(user_id, bet_amount)
        
        if not bet_source:
            logger.warning(f"Insufficient balance for user {user_id}")
            return None
        
        # Записываем ставку в базу
        bet_id = await mysql_service.record_bet(
            user_id=user_id,
            game=game,
            bet_amount=bet_amount,
            win_amount=0.0,
            multiplier=0.0,
            status='pending',
            from_real=bet_source['from_real'],
            from_bonus=bet_source['from_bonus'],
            game_data=game_data
        )
        
        # Обновляем wager если есть активный
        await mysql_service.update_wager(user_id, bet_amount)
        
        # Обновляем RTP статистику
        await mysql_service.update_rtp_stats(game, bet_amount, 0.0)
        
        return {
            "from_real": bet_source['from_real'],
            "from_bonus": bet_source['from_bonus'],
            "bet_id": bet_id
        }
        
    except Exception as e:
        logger.error(f"Error placing bet: {e}")
        return None

async def settle_win_dual_balance(user_id: str, bet_source: Dict, 
                                  win_amount: float, game: str) -> bool:
    """
    Начисление выигрыша с учетом источника ставки
    """
    try:
        # Добавляем выигрыш пропорционально источнику ставки
        success = await mysql_service.add_win(user_id, win_amount, bet_source)
        
        if not success:
            logger.error(f"Failed to add win for user {user_id}")
            return False
        
        # Обновляем RTP статистику
        bet_amount = bet_source['from_real'] + bet_source['from_bonus']
        await mysql_service.update_rtp_stats(game, 0.0, win_amount)
        
        return True
        
    except Exception as e:
        logger.error(f"Error settling win: {e}")
        return False

async def get_user_balance_dual(user_id: str) -> Tuple[float, float, float]:
    """
    Получение баланса пользователя (real, bonus, total)
    """
    try:
        balance = await mysql_service.get_user_balance(user_id)
        if balance:
            real_bal = float(balance['real_balance'])
            bonus_bal = float(balance['bonus_balance'])
            return (real_bal, bonus_bal, real_bal + bonus_bal)
        return (0.0, 0.0, 0.0)
    except:
        return (0.0, 0.0, 0.0)

async def can_withdraw(user_id: str) -> Tuple[bool, str, float]:
    """
    Проверка возможности вывода средств
    Возвращает: (can_withdraw, reason, max_amount)
    """
    try:
        # Проверяем активный wager
        wager = await mysql_service.get_active_wager(user_id)
        
        if wager:
            wager_left = float(wager['wager_left'])
            if wager_left > 0:
                return (False, f"Необходимо отыграть {wager_left:.2f}₽ бонуса", 0.0)
            
            # Wager отыгран, но есть лимит на вывод
            max_withdraw = float(wager.get('max_withdraw', 300.0))
            return (True, "", max_withdraw)
        
        # Нет активного wager - можно выводить без ограничений
        balance = await mysql_service.get_user_balance(user_id)
        if balance:
            real_balance = float(balance['real_balance'])
            return (True, "", real_balance)
        
        return (False, "Недостаточно средств", 0.0)
        
    except Exception as e:
        logger.error(f"Error checking withdrawal: {e}")
        return (False, "Ошибка проверки", 0.0)

async def add_bonus_with_wager(user_id: str, bonus_amount: float, 
                               bonus_type: str = 'admin',
                               wager_multiplier: int = 30,
                               max_withdraw: float = 300.0) -> bool:
    """
    Добавление бонуса с вейджером
    """
    try:
        # Добавляем бонус на bonus_balance
        async with mysql_service.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("""
                    UPDATE users_finance 
                    SET bonus_balance = bonus_balance + %s
                    WHERE id = %s
                """, (bonus_amount, user_id))
                await conn.commit()
        
        # Создаем вейджер
        wager_id = await mysql_service.create_wager(
            user_id=user_id,
            bonus_amount=bonus_amount,
            multiplier=wager_multiplier,
            max_withdraw=max_withdraw
        )
        
        if not wager_id:
            logger.error(f"Failed to create wager for user {user_id}")
            return False
        
        logger.info(f"✅ Bonus {bonus_amount}₽ added to user {user_id} with wager x{wager_multiplier}")
        return True
        
    except Exception as e:
        logger.error(f"Error adding bonus: {e}")
        return False

async def check_rtp_and_adjust_result(game: str, user_data: Dict, 
                                     potential_win: float) -> bool:
    """
    Проверка RTP и определение результата игры
    Возвращает True если игрок должен выиграть
    """
    try:
        # Получаем настройки RTP для игры
        rtp_settings = await mysql_service.get_rtp_settings(game)
        
        if not rtp_settings:
            return True  # Если настроек нет, игрок выигрывает
        
        target_rtp = float(rtp_settings['target_rtp'])
        current_rtp = float(rtp_settings.get('current_rtp', target_rtp))
        bank_balance = float(rtp_settings['bank_balance'])
        max_win = float(rtp_settings['max_win_per_round'])
        
        # YouTubers всегда выигрывают
        if user_data.get('is_youtuber'):
            return True
        
        # Bank protection - если выигрыш больше max_win
        if potential_win > max_win:
            logger.info(f"Bank protection: win {potential_win} > max {max_win}")
            return False
        
        # Anti-minus система - если банк в минусе и is_drain
        if bank_balance < 0 and user_data.get('is_drain'):
            drain_chance = user_data.get('is_drain_chance', 20)
            import random
            if random.randint(1, 100) <= drain_chance:
                logger.info(f"Anti-minus activated for user {user_data['id']}")
                return False
        
        # RTP control - если current_rtp < target_rtp, повышаем шансы
        if current_rtp < target_rtp:
            # Нужно больше выигрышей
            return True
        elif current_rtp > target_rtp + 2:
            # Нужно меньше выигрышей
            return False
        
        # Нормальная RTP логика
        import random
        return random.random() * 100 < target_rtp
        
    except Exception as e:
        logger.error(f"Error checking RTP: {e}")
        return True  # В случае ошибки игрок выигрывает
