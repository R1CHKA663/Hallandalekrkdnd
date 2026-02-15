"""
MySQL Service для EASY MONEY Casino
Управление финансовыми данными в MySQL
"""
import aiomysql
import logging
from typing import Optional, Dict, Any, List
from decimal import Decimal
import uuid
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

class MySQLService:
    def __init__(self):
        self.pool = None
        
    async def connect(self):
        """Создание пула подключений к MySQL"""
        try:
            self.pool = await aiomysql.create_pool(
                host='localhost',
                port=3306,
                user='root',
                password='',
                db='easymoney_finance',
                charset='utf8mb4',
                autocommit=False,
                maxsize=10
            )
            logger.info("✅ MySQL connection pool created")
        except Exception as e:
            logger.error(f"❌ MySQL connection failed: {e}")
            raise
    
    async def close(self):
        """Закрытие пула подключений"""
        if self.pool:
            self.pool.close()
            await self.pool.wait_closed()
            logger.info("MySQL pool closed")
    
    # ==================== USER FINANCE ====================
    
    async def create_user_finance(self, user_id: str) -> bool:
        """Создание финансового профиля пользователя"""
        async with self.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                try:
                    await cursor.execute("""
                        INSERT INTO users_finance (id) VALUES (%s)
                        ON DUPLICATE KEY UPDATE id=id
                    """, (user_id,))
                    await conn.commit()
                    return True
                except Exception as e:
                    await conn.rollback()
                    logger.error(f"Error creating user finance: {e}")
                    return False
    
    async def get_user_balance(self, user_id: str) -> Optional[Dict]:
        """Получение баланса пользователя"""
        async with self.pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cursor:
                await cursor.execute("""
                    SELECT real_balance, bonus_balance, promo_balance,
                           raceback, income, is_ban, is_youtuber, is_drain
                    FROM users_finance WHERE id = %s
                """, (user_id,))
                return await cursor.fetchone()
    
    async def update_balance(self, user_id: str, amount: float, 
                           balance_type: str = 'real', 
                           description: str = '') -> bool:
        """Обновление баланса с транзакцией"""
        async with self.pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cursor:
                try:
                    # Начало транзакции
                    await conn.begin()
                    
                    # Получаем текущий баланс
                    balance_field = f"{balance_type}_balance"
                    await cursor.execute(f"""
                        SELECT {balance_field} FROM users_finance 
                        WHERE id = %s FOR UPDATE
                    """, (user_id,))
                    result = await cursor.fetchone()
                    
                    if not result:
                        await conn.rollback()
                        return False
                    
                    balance_before = float(result[balance_field])
                    balance_after = balance_before + amount
                    
                    # Проверка на отрицательный баланс
                    if balance_after < 0:
                        await conn.rollback()
                        logger.warning(f"Insufficient balance for user {user_id}")
                        return False
                    
                    # Обновляем баланс
                    await cursor.execute(f"""
                        UPDATE users_finance 
                        SET {balance_field} = %s
                        WHERE id = %s
                    """, (balance_after, user_id))
                    
                    # Записываем транзакцию
                    trans_type = 'bet' if amount < 0 else 'win'
                    await cursor.execute("""
                        INSERT INTO transactions 
                        (id, user_id, type, amount, balance_before, balance_after, 
                         balance_type, description)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """, (str(uuid.uuid4()), user_id, trans_type, abs(amount),
                          balance_before, balance_after, balance_type, description))
                    
                    await conn.commit()
                    return True
                    
                except Exception as e:
                    await conn.rollback()
                    logger.error(f"Error updating balance: {e}")
                    return False
    
    # ==================== DUAL BALANCE SYSTEM ====================
    
    async def deduct_bet(self, user_id: str, bet_amount: float) -> Optional[Dict]:
        """Списание ставки (сначала real, потом bonus)"""
        async with self.pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cursor:
                try:
                    await conn.begin()
                    
                    # Получаем балансы
                    await cursor.execute("""
                        SELECT real_balance, bonus_balance 
                        FROM users_finance WHERE id = %s FOR UPDATE
                    """, (user_id,))
                    result = await cursor.fetchone()
                    
                    if not result:
                        await conn.rollback()
                        return None
                    
                    real_bal = float(result['real_balance'])
                    bonus_bal = float(result['bonus_balance'])
                    total = real_bal + bonus_bal
                    
                    if total < bet_amount:
                        await conn.rollback()
                        return None
                    
                    # Списываем сначала с real
                    from_real = min(bet_amount, real_bal)
                    from_bonus = bet_amount - from_real
                    
                    new_real = real_bal - from_real
                    new_bonus = bonus_bal - from_bonus
                    
                    # Обновляем балансы
                    await cursor.execute("""
                        UPDATE users_finance 
                        SET real_balance = %s, bonus_balance = %s
                        WHERE id = %s
                    """, (new_real, new_bonus, user_id))
                    
                    # Записываем транзакцию
                    if from_real > 0:
                        await cursor.execute("""
                            INSERT INTO transactions 
                            (id, user_id, type, amount, balance_before, balance_after, balance_type)
                            VALUES (%s, %s, 'bet', %s, %s, %s, 'real')
                        """, (str(uuid.uuid4()), user_id, from_real, real_bal, new_real))
                    
                    if from_bonus > 0:
                        await cursor.execute("""
                            INSERT INTO transactions 
                            (id, user_id, type, amount, balance_before, balance_after, balance_type)
                            VALUES (%s, %s, 'bet', %s, %s, %s, 'bonus')
                        """, (str(uuid.uuid4()), user_id, from_bonus, bonus_bal, new_bonus))
                    
                    await conn.commit()
                    
                    return {
                        "from_real": from_real,
                        "from_bonus": from_bonus,
                        "total": bet_amount
                    }
                    
                except Exception as e:
                    await conn.rollback()
                    logger.error(f"Error deducting bet: {e}")
                    return None
    
    async def add_win(self, user_id: str, win_amount: float, 
                     bet_source: Dict) -> bool:
        """Добавление выигрыша (пропорционально источнику ставки)"""
        async with self.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                try:
                    await conn.begin()
                    
                    from_real = bet_source['from_real']
                    from_bonus = bet_source['from_bonus']
                    total_bet = from_real + from_bonus
                    
                    if total_bet == 0:
                        await conn.rollback()
                        return False
                    
                    # Распределяем выигрыш пропорционально
                    win_to_real = win_amount * (from_real / total_bet) if from_real > 0 else 0
                    win_to_bonus = win_amount * (from_bonus / total_bet) if from_bonus > 0 else 0
                    
                    # Обновляем балансы
                    if win_to_real > 0:
                        await cursor.execute("""
                            UPDATE users_finance 
                            SET real_balance = real_balance + %s
                            WHERE id = %s
                        """, (win_to_real, user_id))
                    
                    if win_to_bonus > 0:
                        await cursor.execute("""
                            UPDATE users_finance 
                            SET bonus_balance = bonus_balance + %s
                            WHERE id = %s
                        """, (win_to_bonus, user_id))
                    
                    # Записываем транзакции
                    if win_to_real > 0:
                        await cursor.execute("""
                            INSERT INTO transactions 
                            (id, user_id, type, amount, balance_before, balance_after, balance_type)
                            VALUES (%s, %s, 'win', %s, 0, %s, 'real')
                        """, (str(uuid.uuid4()), user_id, win_to_real, win_to_real))
                    
                    if win_to_bonus > 0:
                        await cursor.execute("""
                            INSERT INTO transactions 
                            (id, user_id, type, amount, balance_before, balance_after, balance_type)
                            VALUES (%s, %s, 'win', %s, 0, %s, 'bonus')
                        """, (str(uuid.uuid4()), user_id, win_to_bonus, win_to_bonus))
                    
                    await conn.commit()
                    return True
                    
                except Exception as e:
                    await conn.rollback()
                    logger.error(f"Error adding win: {e}")
                    return False
    
    # ==================== WAGER SYSTEM ====================
    
    async def create_wager(self, user_id: str, bonus_amount: float, 
                          multiplier: int = 30, max_withdraw: float = 300.0) -> Optional[str]:
        """Создание вейджера"""
        async with self.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                try:
                    wager_id = str(uuid.uuid4())
                    wager_total = bonus_amount * multiplier
                    
                    await cursor.execute("""
                        INSERT INTO wagers 
                        (id, user_id, bonus_amount, wager_multiplier, 
                         wager_total, wager_left, max_withdraw, status)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, 'active')
                    """, (wager_id, user_id, bonus_amount, multiplier, 
                          wager_total, wager_total, max_withdraw))
                    
                    await conn.commit()
                    return wager_id
                    
                except Exception as e:
                    await conn.rollback()
                    logger.error(f"Error creating wager: {e}")
                    return None
    
    async def update_wager(self, user_id: str, bet_amount: float) -> bool:
        """Уменьшение вейджера при ставке"""
        async with self.pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cursor:
                try:
                    await conn.begin()
                    
                    # Получаем активный вейджер
                    await cursor.execute("""
                        SELECT id, wager_left FROM wagers 
                        WHERE user_id = %s AND status = 'active'
                        ORDER BY created_at DESC LIMIT 1
                        FOR UPDATE
                    """, (user_id,))
                    
                    wager = await cursor.fetchone()
                    if not wager:
                        await conn.commit()
                        return True  # Нет активного вейджера
                    
                    new_wager_left = max(0, float(wager['wager_left']) - bet_amount)
                    
                    # Обновляем вейджер
                    await cursor.execute("""
                        UPDATE wagers 
                        SET wager_left = %s,
                            status = CASE 
                                WHEN %s <= 0 THEN 'completed'
                                ELSE 'active'
                            END,
                            completed_at = CASE 
                                WHEN %s <= 0 THEN NOW()
                                ELSE completed_at
                            END
                        WHERE id = %s
                    """, (new_wager_left, new_wager_left, new_wager_left, wager['id']))
                    
                    await conn.commit()
                    return True
                    
                except Exception as e:
                    await conn.rollback()
                    logger.error(f"Error updating wager: {e}")
                    return False
    
    async def get_active_wager(self, user_id: str) -> Optional[Dict]:
        """Получение активного вейджера"""
        async with self.pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cursor:
                await cursor.execute("""
                    SELECT * FROM wagers 
                    WHERE user_id = %s AND status = 'active'
                    ORDER BY created_at DESC LIMIT 1
                """, (user_id,))
                return await cursor.fetchone()
    
    # ==================== RTP & RISK ====================
    
    async def get_rtp_settings(self, game: str) -> Optional[Dict]:
        """Получение настроек RTP для игры"""
        async with self.pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cursor:
                await cursor.execute("""
                    SELECT * FROM rtp_settings WHERE game = %s
                """, (game,))
                return await cursor.fetchone()
    
    async def update_rtp_stats(self, game: str, bet_amount: float, win_amount: float):
        """Обновление статистики RTP"""
        async with self.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                try:
                    await cursor.execute("""
                        UPDATE rtp_settings 
                        SET total_bets = total_bets + %s,
                            total_wins = total_wins + %s,
                            current_rtp = CASE 
                                WHEN (total_bets + %s) > 0 
                                THEN ((total_wins + %s) / (total_bets + %s)) * 100
                                ELSE target_rtp
                            END
                        WHERE game = %s
                    """, (bet_amount, win_amount, bet_amount, win_amount, bet_amount, game))
                    await conn.commit()
                except Exception as e:
                    logger.error(f"Error updating RTP stats: {e}")
    
    # ==================== BETS ====================
    
    async def record_bet(self, user_id: str, game: str, bet_amount: float,
                        win_amount: float, multiplier: float, status: str,
                        from_real: float, from_bonus: float, game_data: Dict = None) -> str:
        """Запись ставки"""
        async with self.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                try:
                    bet_id = str(uuid.uuid4())
                    await cursor.execute("""
                        INSERT INTO bets 
                        (id, user_id, game, bet_amount, win_amount, multiplier, 
                         status, from_real_balance, from_bonus_balance, game_data)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """, (bet_id, user_id, game, bet_amount, win_amount, multiplier,
                          status, from_real, from_bonus, str(game_data) if game_data else None))
                    await conn.commit()
                    return bet_id
                except Exception as e:
                    logger.error(f"Error recording bet: {e}")
                    return ""

# Глобальный экземпляр
mysql_service = MySQLService()
