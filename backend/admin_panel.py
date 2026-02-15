"""
Admin Panel для EASY MONEY Casino
Полный контроль над системой
"""
from fastapi import APIRouter, HTTPException, Depends, Request
from mysql_service import mysql_service
from typing import List, Dict, Optional
import logging
from datetime import datetime, timezone, timedelta
import uuid

logger = logging.getLogger(__name__)

admin_router = APIRouter(prefix="/admin", tags=["Admin"])

# Эти функции будут импортированы из server.py
# verify_admin_token и db

# ==================== USER MANAGEMENT ====================

@admin_router.get("/users/list")
async def admin_get_users(
    skip: int = 0,
    limit: int = 50,
    search: str = None,
    _=None  # verify_admin_token dependency
):
    """Получить список пользователей с фильтрацией"""
    # Будет реализовано в server.py с доступом к db
    pass

@admin_router.post("/users/{user_id}/balance/adjust")
async def admin_adjust_balance(
    user_id: str,
    request: Request,
    _=None  # verify_admin_token
):
    """Изменить баланс пользователя (добавить/убавить)"""
    data = await request.json()
    amount = float(data.get("amount", 0))
    balance_type = data.get("balance_type", "real")  # real, bonus, promo
    reason = data.get("reason", "Admin adjustment")
    
    if amount == 0:
        raise HTTPException(status_code=400, detail="Amount cannot be zero")
    
    try:
        async with mysql_service.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                # Обновляем баланс
                balance_field = f"{balance_type}_balance"
                await cursor.execute(f"""
                    UPDATE users_finance 
                    SET {balance_field} = {balance_field} + %s
                    WHERE id = %s
                """, (amount, user_id))
                
                # Записываем транзакцию
                trans_type = 'admin_adjustment'
                await cursor.execute("""
                    INSERT INTO transactions 
                    (id, user_id, type, amount, balance_before, balance_after, 
                     balance_type, description)
                    VALUES (%s, %s, %s, %s, 0, %s, %s, %s)
                """, (str(uuid.uuid4()), user_id, trans_type, abs(amount),
                      amount, balance_type, reason))
                
                await conn.commit()
        
        return {"success": True, "message": f"Balance adjusted: {amount:+.2f}₽"}
        
    except Exception as e:
        logger.error(f"Error adjusting balance: {e}")
        raise HTTPException(status_code=500, detail="Failed to adjust balance")

@admin_router.post("/users/{user_id}/ban")
async def admin_ban_user(user_id: str, request: Request, _=None):
    """Забанить пользователя"""
    data = await request.json()
    reason = data.get("reason", "No reason provided")
    
    try:
        async with mysql_service.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("""
                    UPDATE users_finance 
                    SET is_ban = TRUE
                    WHERE id = %s
                """, (user_id,))
                await conn.commit()
        
        return {"success": True, "message": f"User {user_id} banned"}
    except Exception as e:
        logger.error(f"Error banning user: {e}")
        raise HTTPException(status_code=500, detail="Failed to ban user")

@admin_router.post("/users/{user_id}/unban")
async def admin_unban_user(user_id: str, _=None):
    """Разбанить пользователя"""
    try:
        async with mysql_service.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("""
                    UPDATE users_finance 
                    SET is_ban = FALSE
                    WHERE id = %s
                """, (user_id,))
                await conn.commit()
        
        return {"success": True, "message": f"User {user_id} unbanned"}
    except Exception as e:
        logger.error(f"Error unbanning user: {e}")
        raise HTTPException(status_code=500, detail="Failed to unban user")

# ==================== RTP CONTROL ====================

@admin_router.get("/rtp/settings")
async def admin_get_rtp_settings(_=None):
    """Получить настройки RTP всех игр"""
    try:
        async with mysql_service.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("SELECT * FROM rtp_settings")
                settings = []
                async for row in cursor:
                    settings.append(dict(row))
                return {"settings": settings}
    except Exception as e:
        logger.error(f"Error getting RTP settings: {e}")
        raise HTTPException(status_code=500, detail="Failed to get RTP settings")

@admin_router.post("/rtp/{game}/update")
async def admin_update_rtp(game: str, request: Request, _=None):
    """Обновить настройки RTP для игры"""
    data = await request.json()
    target_rtp = float(data.get("target_rtp"))
    min_rtp = float(data.get("min_rtp"))
    max_rtp = float(data.get("max_rtp"))
    bank_balance = float(data.get("bank_balance"))
    max_bet = float(data.get("max_bet"))
    
    try:
        async with mysql_service.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("""
                    UPDATE rtp_settings 
                    SET target_rtp = %s, min_rtp = %s, max_rtp = %s,
                        bank_balance = %s, max_bet = %s
                    WHERE game = %s
                """, (target_rtp, min_rtp, max_rtp, bank_balance, max_bet, game))
                await conn.commit()
        
        return {"success": True, "message": f"RTP settings updated for {game}"}
    except Exception as e:
        logger.error(f"Error updating RTP: {e}")
        raise HTTPException(status_code=500, detail="Failed to update RTP")

# ==================== STATISTICS & DASHBOARD ====================

@admin_router.get("/dashboard/stats")
async def admin_get_dashboard_stats(_=None):
    """Получить основную статистику для дашборда"""
    try:
        async with mysql_service.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                # Общее количество пользователей
                await cursor.execute("SELECT COUNT(*) as total FROM users_finance")
                row = await cursor.fetchone()
                total_users = row[0] if row else 0
                
                # Общий баланс в системе
                await cursor.execute("""
                    SELECT 
                        SUM(real_balance) as total_real,
                        SUM(bonus_balance) as total_bonus,
                        SUM(total_deposited) as total_deposited,
                        SUM(total_withdrawn) as total_withdrawn
                    FROM users_finance
                """)
                row = await cursor.fetchone()
                
                # Статистика за сегодня
                await cursor.execute("""
                    SELECT 
                        COUNT(*) as bets_today,
                        SUM(bet_amount) as bets_amount,
                        SUM(win_amount) as wins_amount
                    FROM bets 
                    WHERE DATE(created_at) = CURDATE()
                """)
                today_stats = await cursor.fetchone()
                
                return {
                    "total_users": total_users,
                    "total_real_balance": float(row[0] or 0),
                    "total_bonus_balance": float(row[1] or 0),
                    "total_deposited": float(row[2] or 0),
                    "total_withdrawn": float(row[3] or 0),
                    "today_bets": today_stats[0] if today_stats else 0,
                    "today_bets_amount": float(today_stats[1] or 0) if today_stats else 0,
                    "today_wins_amount": float(today_stats[2] or 0) if today_stats else 0,
                    "today_profit": float((today_stats[1] or 0) - (today_stats[2] or 0)) if today_stats else 0
                }
    except Exception as e:
        logger.error(f"Error getting dashboard stats: {e}")
        raise HTTPException(status_code=500, detail="Failed to get stats")

@admin_router.get("/transactions/recent")
async def admin_get_recent_transactions(
    limit: int = 50,
    transaction_type: str = None,
    _=None
):
    """Получить последние транзакции"""
    try:
        async with mysql_service.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                if transaction_type:
                    await cursor.execute("""
                        SELECT * FROM transactions 
                        WHERE type = %s
                        ORDER BY created_at DESC 
                        LIMIT %s
                    """, (transaction_type, limit))
                else:
                    await cursor.execute("""
                        SELECT * FROM transactions 
                        ORDER BY created_at DESC 
                        LIMIT %s
                    """, (limit,))
                
                transactions = []
                async for row in cursor:
                    transactions.append(dict(row))
                
                return {"transactions": transactions}
    except Exception as e:
        logger.error(f"Error getting transactions: {e}")
        raise HTTPException(status_code=500, detail="Failed to get transactions")

# ==================== WAGER MANAGEMENT ====================

@admin_router.get("/wagers/active")
async def admin_get_active_wagers(limit: int = 50, _=None):
    """Получить активные вейджеры"""
    try:
        async with mysql_service.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("""
                    SELECT w.*, 
                           (SELECT real_balance FROM users_finance WHERE id = w.user_id) as user_balance
                    FROM wagers w
                    WHERE w.status = 'active'
                    ORDER BY w.created_at DESC
                    LIMIT %s
                """, (limit,))
                
                wagers = []
                async for row in cursor:
                    wagers.append(dict(row))
                
                return {"wagers": wagers}
    except Exception as e:
        logger.error(f"Error getting wagers: {e}")
        raise HTTPException(status_code=500, detail="Failed to get wagers")

@admin_router.post("/wagers/{wager_id}/cancel")
async def admin_cancel_wager(wager_id: str, _=None):
    """Отменить вейджер"""
    try:
        async with mysql_service.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("""
                    UPDATE wagers 
                    SET status = 'cancelled'
                    WHERE id = %s
                """, (wager_id,))
                await conn.commit()
        
        return {"success": True, "message": f"Wager {wager_id} cancelled"}
    except Exception as e:
        logger.error(f"Error cancelling wager: {e}")
        raise HTTPException(status_code=500, detail="Failed to cancel wager")

# ==================== WITHDRAWALS MANAGEMENT ====================

@admin_router.get("/withdrawals/pending")
async def admin_get_pending_withdrawals(_=None):
    """Получить заявки на вывод"""
    try:
        async with mysql_service.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("""
                    SELECT w.*,
                           u.real_balance, u.bonus_balance
                    FROM withdrawals w
                    LEFT JOIN users_finance u ON u.id = w.user_id
                    WHERE w.status IN ('pending', 'processing')
                    ORDER BY w.created_at ASC
                """)
                
                withdrawals = []
                async for row in cursor:
                    withdrawals.append(dict(row))
                
                return {"withdrawals": withdrawals}
    except Exception as e:
        logger.error(f"Error getting withdrawals: {e}")
        raise HTTPException(status_code=500, detail="Failed to get withdrawals")

@admin_router.post("/withdrawals/{withdrawal_id}/approve")
async def admin_approve_withdrawal(withdrawal_id: str, request: Request, _=None):
    """Одобрить вывод"""
    data = await request.json()
    admin_comment = data.get("comment", "")
    
    try:
        async with mysql_service.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("""
                    UPDATE withdrawals 
                    SET status = 'completed',
                        admin_comment = %s,
                        completed_at = NOW()
                    WHERE id = %s
                """, (admin_comment, withdrawal_id))
                await conn.commit()
        
        return {"success": True, "message": "Withdrawal approved"}
    except Exception as e:
        logger.error(f"Error approving withdrawal: {e}")
        raise HTTPException(status_code=500, detail="Failed to approve withdrawal")

@admin_router.post("/withdrawals/{withdrawal_id}/reject")
async def admin_reject_withdrawal(withdrawal_id: str, request: Request, _=None):
    """Отклонить вывод"""
    data = await request.json()
    admin_comment = data.get("comment", "No reason provided")
    
    try:
        async with mysql_service.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                # Получаем данные о выводе
                await cursor.execute("""
                    SELECT user_id, amount FROM withdrawals WHERE id = %s
                """, (withdrawal_id,))
                row = await cursor.fetchone()
                
                if row:
                    user_id, amount = row[0], row[1]
                    
                    # Возвращаем средства пользователю
                    await cursor.execute("""
                        UPDATE users_finance 
                        SET real_balance = real_balance + %s
                        WHERE id = %s
                    """, (amount, user_id))
                    
                    # Обновляем статус вывода
                    await cursor.execute("""
                        UPDATE withdrawals 
                        SET status = 'rejected',
                            admin_comment = %s
                        WHERE id = %s
                    """, (admin_comment, withdrawal_id))
                    
                    await conn.commit()
        
        return {"success": True, "message": "Withdrawal rejected, funds returned"}
    except Exception as e:
        logger.error(f"Error rejecting withdrawal: {e}")
        raise HTTPException(status_code=500, detail="Failed to reject withdrawal")
