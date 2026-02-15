"""
EASY MONEY Casino - Wager Service
Полная система отыгрыша бонусов
"""
from typing import Dict, Optional, Tuple
from datetime import datetime, timezone, timedelta
import logging
import uuid

logger = logging.getLogger(__name__)

# Wager Configuration
WAGER_CONFIG = {
    "default_multiplier": 30,          # x30 по умолчанию
    "wheel_multiplier": 20,            # x20 для Daily Wheel
    "promo_multiplier": 30,            # x30 для промокодов
    "deposit_multiplier": 30,          # x30 для депозитных бонусов
    "max_withdraw_default": 300,       # Макс вывод 300₽
    "max_withdraw_wheel": 500,         # Макс вывод для колеса 500₽
    "expiry_hours": 72,                # Истечение через 72 часа
    "contribution_rates": {            # Вклад игр в отыгрыш
        "dice": 100,                   # 100% от ставки идёт в отыгрыш
        "mines": 100,
        "tower": 100,
        "bubbles": 100,
        "crash": 50,                   # 50% для Crash
        "x100": 50,                    # 50% для X100
    }
}


class WagerService:
    """
    Сервис управления вейджерами
    """
    
    def __init__(self, db=None):
        self.db = db
    
    async def create_wager(self, user_id: str, bonus_amount: float,
                          source: str, multiplier: int = None,
                          max_withdraw: float = None,
                          expiry_hours: int = None) -> dict:
        """
        Создать новый вейджер
        
        Args:
            user_id: ID пользователя
            bonus_amount: Сумма бонуса
            source: Источник (deposit_bonus, daily_wheel, promo_code)
            multiplier: Множитель отыгрыша (x30 = 30)
            max_withdraw: Максимальная сумма вывода
            expiry_hours: Часы до истечения
        """
        if multiplier is None:
            multiplier = WAGER_CONFIG.get(f"{source}_multiplier", 
                                          WAGER_CONFIG["default_multiplier"])
        
        if max_withdraw is None:
            max_withdraw = WAGER_CONFIG.get(f"max_withdraw_{source.replace('_bonus', '')}", 
                                            WAGER_CONFIG["max_withdraw_default"])
        
        if expiry_hours is None:
            expiry_hours = WAGER_CONFIG["expiry_hours"]
        
        wager_total = bonus_amount * multiplier
        expires_at = datetime.now(timezone.utc) + timedelta(hours=expiry_hours)
        
        wager = {
            "id": str(uuid.uuid4()),
            "user_id": user_id,
            "source": source,
            "bonus_amount": bonus_amount,
            "multiplier": multiplier,
            "wager_total": wager_total,
            "wager_left": wager_total,
            "wager_completed": 0,
            "max_withdraw": max_withdraw,
            "status": "active",  # active, completed, expired, cancelled
            "created_at": datetime.now(timezone.utc).isoformat(),
            "expires_at": expires_at.isoformat()
        }
        
        # Сохраняем в MongoDB
        if self.db:
            await self.db.wagers.insert_one(wager)
        
        logger.info(f"📝 Wager created: {user_id} - {bonus_amount}₽ x{multiplier} = {wager_total}₽")
        
        return wager
    
    async def process_bet(self, user_id: str, bet_amount: float, 
                         game: str) -> Dict:
        """
        Обработать ставку для отыгрыша
        
        Returns:
            {
                "wager_progress": float,  # Прогресс добавленный к отыгрышу
                "wager_left": float,      # Осталось отыграть
                "wager_completed": bool,  # Отыгрыш выполнен?
                "max_withdraw": float     # Максимальный вывод
            }
        """
        if self.db is None:
            return {"wager_progress": 0, "wager_left": 0, "wager_completed": False}
        
        # Получаем активные вейджеры пользователя
        active_wager = await self.db.wagers.find_one({
            "user_id": user_id,
            "status": "active"
        })
        
        if not active_wager:
            return {"wager_progress": 0, "wager_left": 0, "wager_completed": True}
        
        # Проверяем истечение
        expires_at = datetime.fromisoformat(active_wager["expires_at"].replace("Z", "+00:00"))
        if datetime.now(timezone.utc) > expires_at:
            await self.expire_wager(active_wager["id"])
            return {"wager_progress": 0, "wager_left": 0, "wager_completed": False, "expired": True}
        
        # Рассчитываем вклад в отыгрыш
        contribution_rate = WAGER_CONFIG["contribution_rates"].get(game, 100) / 100
        wager_progress = bet_amount * contribution_rate
        
        new_wager_left = max(0, active_wager["wager_left"] - wager_progress)
        new_wager_completed = active_wager["wager_completed"] + wager_progress
        
        # Обновляем вейджер
        update_data = {
            "wager_left": new_wager_left,
            "wager_completed": new_wager_completed
        }
        
        wager_done = False
        if new_wager_left <= 0:
            update_data["status"] = "completed"
            update_data["completed_at"] = datetime.now(timezone.utc).isoformat()
            wager_done = True
            logger.info(f"✅ Wager completed: {user_id}")
        
        await self.db.wagers.update_one(
            {"id": active_wager["id"]},
            {"$set": update_data}
        )
        
        return {
            "wager_progress": wager_progress,
            "wager_left": new_wager_left,
            "wager_completed": wager_done,
            "max_withdraw": active_wager["max_withdraw"]
        }
    
    async def get_user_wager_status(self, user_id: str) -> Dict:
        """Получить статус отыгрыша пользователя"""
        if self.db is None:
            return {"has_active_wager": False}
        
        active_wager = await self.db.wagers.find_one({
            "user_id": user_id,
            "status": "active"
        }, {"_id": 0})
        
        if not active_wager:
            return {"has_active_wager": False}
        
        # Проверяем истечение
        expires_at = datetime.fromisoformat(active_wager["expires_at"].replace("Z", "+00:00"))
        now = datetime.now(timezone.utc)
        
        if now > expires_at:
            await self.expire_wager(active_wager["id"])
            return {"has_active_wager": False, "expired": True}
        
        time_left = expires_at - now
        progress_percent = (active_wager["wager_completed"] / 
                          active_wager["wager_total"] * 100) if active_wager["wager_total"] > 0 else 0
        
        return {
            "has_active_wager": True,
            "wager_id": active_wager["id"],
            "source": active_wager["source"],
            "bonus_amount": active_wager["bonus_amount"],
            "multiplier": active_wager["multiplier"],
            "wager_total": active_wager["wager_total"],
            "wager_left": active_wager["wager_left"],
            "wager_completed": active_wager["wager_completed"],
            "progress_percent": round(progress_percent, 1),
            "max_withdraw": active_wager["max_withdraw"],
            "hours_left": int(time_left.total_seconds() / 3600),
            "expires_at": active_wager["expires_at"]
        }
    
    async def expire_wager(self, wager_id: str):
        """Пометить вейджер как истёкший"""
        if self.db is None:
            return
        
        await self.db.wagers.update_one(
            {"id": wager_id},
            {"$set": {
                "status": "expired",
                "expired_at": datetime.now(timezone.utc).isoformat()
            }}
        )
        logger.info(f"⏰ Wager expired: {wager_id}")
    
    async def cancel_wager(self, wager_id: str, reason: str = "Admin cancelled"):
        """Отменить вейджер"""
        if self.db is None:
            return
        
        await self.db.wagers.update_one(
            {"id": wager_id},
            {"$set": {
                "status": "cancelled",
                "cancelled_at": datetime.now(timezone.utc).isoformat(),
                "cancel_reason": reason
            }}
        )
        logger.info(f"❌ Wager cancelled: {wager_id} - {reason}")
    
    async def check_withdrawal_allowed(self, user_id: str, 
                                       amount: float) -> Tuple[bool, str, float]:
        """
        Проверить возможность вывода
        
        Returns:
            (allowed, reason, max_amount)
        """
        if self.db is None:
            return True, "OK", amount
        
        wager_status = await self.get_user_wager_status(user_id)
        
        if wager_status.get("has_active_wager"):
            wager_left = wager_status.get("wager_left", 0)
            if wager_left > 0:
                return False, f"Необходимо отыграть ещё {wager_left:.0f}₽", 0
        
        # Получаем пользователя
        user = await self.db.users.find_one({"id": user_id}, {"_id": 0})
        if not user:
            return False, "Пользователь не найден", 0
        
        real_balance = user.get("deposit_balance", user.get("balance", 0))
        bonus_balance = user.get("bonus_balance", 0)
        
        # Если есть бонусный баланс, проверяем max_withdraw
        if bonus_balance > 0:
            # Находим последний завершённый вейджер
            last_wager = await self.db.wagers.find_one(
                {"user_id": user_id, "status": "completed"},
                sort=[("completed_at", -1)]
            )
            
            if last_wager:
                max_withdraw = last_wager.get("max_withdraw", WAGER_CONFIG["max_withdraw_default"])
                max_allowed = min(amount, real_balance + max_withdraw)
                
                if amount > max_allowed:
                    return True, f"Ограничение по бонусу: максимум {max_allowed:.0f}₽", max_allowed
        
        return True, "OK", min(amount, real_balance)
    
    async def convert_bonus_to_real(self, user_id: str) -> Dict:
        """
        Конвертация бонусного баланса в реальный после отыгрыша
        С учётом max_withdraw
        """
        if self.db is None:
            return {"success": False, "error": "DB not available"}
        
        wager_status = await self.get_user_wager_status(user_id)
        
        if wager_status.get("has_active_wager"):
            return {"success": False, "error": "Wager not completed"}
        
        user = await self.db.users.find_one({"id": user_id}, {"_id": 0})
        if not user:
            return {"success": False, "error": "User not found"}
        
        bonus_balance = user.get("bonus_balance", 0)
        if bonus_balance <= 0:
            return {"success": True, "converted": 0, "message": "No bonus balance"}
        
        # Находим max_withdraw из последнего вейджера
        last_wager = await self.db.wagers.find_one(
            {"user_id": user_id, "status": "completed"},
            sort=[("completed_at", -1)]
        )
        
        max_withdraw = WAGER_CONFIG["max_withdraw_default"]
        if last_wager:
            max_withdraw = last_wager.get("max_withdraw", max_withdraw)
        
        # Конвертируем с учётом лимита
        amount_to_convert = min(bonus_balance, max_withdraw)
        excess = max(0, bonus_balance - max_withdraw)
        
        # Обновляем балансы
        await self.db.users.update_one(
            {"id": user_id},
            {
                "$inc": {
                    "deposit_balance": amount_to_convert,
                    "balance": -excess  # Сгораем excess
                },
                "$set": {
                    "bonus_balance": 0
                }
            }
        )
        
        logger.info(f"💱 Bonus converted: {user_id} - {amount_to_convert}₽ (excess burned: {excess}₽)")
        
        return {
            "success": True,
            "converted": amount_to_convert,
            "burned": excess,
            "message": f"Converted {amount_to_convert:.0f}₽ to real balance"
        }


# Глобальный экземпляр
wager_service = WagerService()


# API Endpoints
from fastapi import APIRouter, HTTPException, Request

wager_router = APIRouter(prefix="/wager", tags=["Wager System"])


@wager_router.get("/status")
async def get_wager_status(request: Request):
    """Получить статус отыгрыша"""
    import jwt
    import os
    
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    
    token = auth_header.split(" ")[1]
    SECRET_KEY = os.environ.get('SECRET_KEY')
    
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        user_id = payload.get("sub")
    except:
        raise HTTPException(status_code=401, detail="Неверный токен")
    
    status = await wager_service.get_user_wager_status(user_id)
    return {"success": True, **status}


@wager_router.post("/convert")
async def convert_bonus(request: Request):
    """Конвертировать бонусный баланс в реальный"""
    import jwt
    import os
    
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    
    token = auth_header.split(" ")[1]
    SECRET_KEY = os.environ.get('SECRET_KEY')
    
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        user_id = payload.get("sub")
    except:
        raise HTTPException(status_code=401, detail="Неверный токен")
    
    result = await wager_service.convert_bonus_to_real(user_id)
    
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result.get("error", "Failed"))
    
    return result


@wager_router.get("/config")
async def get_wager_config():
    """Получить конфигурацию вейджеров"""
    return {
        "success": True,
        "config": {
            "default_multiplier": WAGER_CONFIG["default_multiplier"],
            "max_withdraw_default": WAGER_CONFIG["max_withdraw_default"],
            "expiry_hours": WAGER_CONFIG["expiry_hours"],
            "contribution_rates": WAGER_CONFIG["contribution_rates"]
        }
    }
