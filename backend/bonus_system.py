"""
EASY MONEY Casino - Bonus System
Система бонусов: Daily Wheel, Cashback, Promo Codes, Referral
"""
from fastapi import APIRouter, HTTPException, Depends, Request
from pydantic import BaseModel
from typing import Optional, Dict, List
from datetime import datetime, timezone, timedelta
import random
import secrets
import logging
import uuid

logger = logging.getLogger(__name__)

bonus_router = APIRouter(prefix="/bonus", tags=["Bonus System"])

# ==================== DAILY WHEEL CONFIG ====================
# Колесо фортуны - ежедневная раскрутка
# Probabilities must sum to 100%

WHEEL_SECTORS = [
    {"id": 1, "name": "100 RUB", "amount": 100, "probability": 5, "type": "bonus", "color": "#FFD700"},
    {"id": 2, "name": "50 RUB", "amount": 50, "probability": 10, "type": "bonus", "color": "#C0C0C0"},
    {"id": 3, "name": "25 RUB", "amount": 25, "probability": 20, "type": "bonus", "color": "#CD7F32"},
    {"id": 4, "name": "10 RUB", "amount": 10, "probability": 30, "type": "bonus", "color": "#4169E1"},
    {"id": 5, "name": "5 RUB", "amount": 5, "probability": 25, "type": "bonus", "color": "#32CD32"},
    {"id": 6, "name": "Try Again", "amount": 0, "probability": 10, "type": "retry", "color": "#FF4500"},
]

# Wheel rules
WHEEL_WAGER_MULTIPLIER = 20  # x20 отыгрыш
WHEEL_MAX_WITHDRAW = 500     # Макс вывод с колеса
WHEEL_EXPIRY_HOURS = 48      # Истечение бонуса через 48 часов
WHEEL_COOLDOWN_HOURS = 24    # Раз в 24 часа

# ==================== CASHBACK CONFIG ====================
# Кэшбэк от проигрышей

CASHBACK_CONFIG = {
    "daily": {
        "min_percent": 5,
        "max_percent": 10,
        "min_losses": 100,  # Мин проигрыш для кэшбэка
    },
    "weekly_vip": {
        "bronze": 10,
        "silver": 12,
        "gold": 15,
        "platinum": 18,
        "diamond": 20,
        "legend": 25,
    }
}

VIP_LEVELS = {
    "bronze": {"min_deposit": 0, "cashback": 10},
    "silver": {"min_deposit": 5000, "cashback": 12},
    "gold": {"min_deposit": 20000, "cashback": 15},
    "platinum": {"min_deposit": 50000, "cashback": 18},
    "diamond": {"min_deposit": 100000, "cashback": 20},
    "legend": {"min_deposit": 200000, "cashback": 25},
}

# ==================== REFERRAL CONFIG ====================
# Реферальная система с многоуровневой комиссией

REFERRAL_CONFIG = {
    "fixed_reward": 50,  # 50₽ за депозит реферала
    "levels": {
        1: {"percent": 10, "name": "Новичок", "min_refs": 0},
        2: {"percent": 20, "name": "Партнёр", "min_refs": 10},
        3: {"percent": 30, "name": "Мастер", "min_refs": 25},
        4: {"percent": 40, "name": "Легенда", "min_refs": 50},
    },
    "anti_abuse": {
        "max_refs_per_deposit_ratio": 3,  # Макс рефералов на 1 депозит
        "min_own_deposit": 150,           # Мин свой депозит
    }
}

# ==================== PROMO CODES CONFIG ====================
# Промокоды

class PromoCodeCreate(BaseModel):
    code: str
    bonus_amount: float
    wager_multiplier: int = 30
    max_withdraw: float = 300
    max_activations: int = 100
    min_deposit: float = 0
    vip_only: bool = False
    min_level: int = 0
    expires_at: Optional[str] = None

# ==================== WHEEL ENDPOINTS ====================

@bonus_router.get("/wheel/status")
async def get_wheel_status(request: Request):
    """Проверка статуса колеса для пользователя"""
    from server import db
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
        user = await db.users.find_one({"id": user_id}, {"_id": 0})
        if not user:
            raise HTTPException(status_code=401, detail="Пользователь не найден")
    except:
        raise HTTPException(status_code=401, detail="Неверный токен")
    
    # Проверяем последнюю раскрутку
    last_spin = await db.wheel_spins.find_one(
        {"user_id": user["id"]},
        sort=[("created_at", -1)]
    )
    
    can_spin = True
    next_spin_at = None
    
    if last_spin:
        last_spin_time = datetime.fromisoformat(last_spin["created_at"].replace("Z", "+00:00"))
        cooldown_end = last_spin_time + timedelta(hours=WHEEL_COOLDOWN_HOURS)
        now = datetime.now(timezone.utc)
        
        if now < cooldown_end:
            can_spin = False
            next_spin_at = cooldown_end.isoformat()
    
    return {
        "success": True,
        "can_spin": can_spin,
        "next_spin_at": next_spin_at,
        "cooldown_hours": WHEEL_COOLDOWN_HOURS,
        "sectors": WHEEL_SECTORS
    }

@bonus_router.post("/wheel/spin")
async def spin_wheel(request: Request):
    """Раскрутка колеса фортуны"""
    from server import db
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
        user = await db.users.find_one({"id": user_id}, {"_id": 0})
        if not user:
            raise HTTPException(status_code=401, detail="Пользователь не найден")
    except:
        raise HTTPException(status_code=401, detail="Неверный токен")
    
    if user.get("is_ban"):
        raise HTTPException(status_code=403, detail="Ваш аккаунт заблокирован")
    
    # Проверяем кулдаун
    last_spin = await db.wheel_spins.find_one(
        {"user_id": user["id"]},
        sort=[("created_at", -1)]
    )
    
    if last_spin:
        last_spin_time = datetime.fromisoformat(last_spin["created_at"].replace("Z", "+00:00"))
        cooldown_end = last_spin_time + timedelta(hours=WHEEL_COOLDOWN_HOURS)
        now = datetime.now(timezone.utc)
        
        if now < cooldown_end:
            remaining = (cooldown_end - now).total_seconds()
            hours = int(remaining // 3600)
            minutes = int((remaining % 3600) // 60)
            raise HTTPException(
                status_code=400, 
                detail=f"Колесо доступно через {hours}ч {minutes}м"
            )
    
    # Выбираем сектор по вероятности
    rand = random.randint(1, 100)
    cumulative = 0
    selected_sector = WHEEL_SECTORS[-1]  # Fallback
    
    for sector in WHEEL_SECTORS:
        cumulative += sector["probability"]
        if rand <= cumulative:
            selected_sector = sector
            break
    
    # Записываем спин
    spin_id = str(uuid.uuid4())
    spin_record = {
        "id": spin_id,
        "user_id": user["id"],
        "sector_id": selected_sector["id"],
        "sector_name": selected_sector["name"],
        "amount": selected_sector["amount"],
        "type": selected_sector["type"],
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    await db.wheel_spins.insert_one(spin_record)
    
    # Начисляем бонус если выигрыш
    if selected_sector["type"] == "bonus" and selected_sector["amount"] > 0:
        amount = selected_sector["amount"]
        
        # Добавляем на bonus_balance
        await db.users.update_one(
            {"id": user["id"]},
            {"$inc": {"bonus_balance": amount, "balance": amount}}
        )
        
        # Создаём wager
        wager_total = amount * WHEEL_WAGER_MULTIPLIER
        await db.users.update_one(
            {"id": user["id"]},
            {"$inc": {"wager": wager_total}}
        )
        
        # Пишем в MySQL если доступен
        try:
            from mysql_service import mysql_service
            from game_helpers import add_bonus_with_wager
            await add_bonus_with_wager(
                user["id"], 
                amount, 
                'daily_wheel',
                WHEEL_WAGER_MULTIPLIER,
                WHEEL_MAX_WITHDRAW
            )
        except Exception as e:
            logger.error(f"MySQL wheel bonus error: {e}")
        
        logger.info(f"🎰 Wheel win: User {user['id']} won {amount}₽")
    
    # Получаем обновлённый баланс
    updated_user = await db.users.find_one({"id": user["id"]}, {"_id": 0})
    
    return {
        "success": True,
        "sector": selected_sector,
        "balance": updated_user.get("balance", 0),
        "bonus_balance": updated_user.get("bonus_balance", 0),
        "wager": updated_user.get("wager", 0),
        "message": f"Вы выиграли: {selected_sector['name']}!" if selected_sector["amount"] > 0 else "Попробуйте снова завтра!"
    }

# ==================== CASHBACK ENDPOINTS ====================

@bonus_router.get("/cashback/status")
async def get_cashback_status(request: Request):
    """Получить статус кэшбэка пользователя"""
    from server import get_current_user, db
    from fastapi.security import HTTPAuthorizationCredentials
    
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    
    token = auth_header.split(" ")[1]
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    user = await get_current_user(credentials)
    
    # Определяем VIP уровень
    total_deposited = user.get("total_deposited", 0)
    vip_level = "bronze"
    for level, config in VIP_LEVELS.items():
        if total_deposited >= config["min_deposit"]:
            vip_level = level
    
    cashback_percent = VIP_LEVELS[vip_level]["cashback"]
    available_cashback = user.get("raceback", 0)
    
    # Проверяем можно ли забрать кэшбэк
    can_claim = available_cashback >= 1 and user.get("balance", 0) < 1
    
    return {
        "success": True,
        "vip_level": vip_level,
        "cashback_percent": cashback_percent,
        "available_cashback": available_cashback,
        "can_claim": can_claim,
        "claim_condition": "Баланс должен быть меньше 1₽",
        "total_deposited": total_deposited,
        "next_level": _get_next_vip_level(vip_level)
    }

def _get_next_vip_level(current_level: str) -> dict:
    """Получить инфо о следующем VIP уровне"""
    levels = list(VIP_LEVELS.keys())
    current_idx = levels.index(current_level)
    
    if current_idx >= len(levels) - 1:
        return {"level": current_level, "deposit_needed": 0, "cashback": VIP_LEVELS[current_level]["cashback"]}
    
    next_level = levels[current_idx + 1]
    return {
        "level": next_level,
        "deposit_needed": VIP_LEVELS[next_level]["min_deposit"],
        "cashback": VIP_LEVELS[next_level]["cashback"]
    }

@bonus_router.post("/cashback/claim")
async def claim_cashback(request: Request):
    """Забрать накопленный кэшбэк"""
    from server import get_current_user, db
    from fastapi.security import HTTPAuthorizationCredentials
    
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    
    token = auth_header.split(" ")[1]
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    user = await get_current_user(credentials)
    
    available = user.get("raceback", 0)
    current_balance = user.get("balance", 0)
    
    if available < 1:
        raise HTTPException(status_code=400, detail="Недостаточно кэшбэка для получения")
    
    if current_balance >= 1:
        raise HTTPException(status_code=400, detail="Кэшбэк доступен только при балансе меньше 1₽")
    
    # Начисляем кэшбэк на депозитный баланс
    await db.users.update_one(
        {"id": user["id"]},
        {
            "$inc": {
                "deposit_balance": available,
                "balance": available
            },
            "$set": {"raceback": 0}
        }
    )
    
    # Записываем в историю
    await db.cashback_claims.insert_one({
        "id": str(uuid.uuid4()),
        "user_id": user["id"],
        "amount": available,
        "created_at": datetime.now(timezone.utc).isoformat()
    })
    
    logger.info(f"💰 Cashback claimed: User {user['id']} claimed {available}₽")
    
    updated_user = await db.users.find_one({"id": user["id"]}, {"_id": 0})
    
    return {
        "success": True,
        "claimed_amount": available,
        "balance": updated_user.get("balance", 0),
        "message": f"Вы получили {available:.2f}₽ кэшбэка!"
    }

# ==================== PROMO CODES ENDPOINTS ====================

@bonus_router.post("/promo/activate")
async def activate_promo_code(request: Request):
    """Активировать промокод"""
    from server import get_current_user, db
    from fastapi.security import HTTPAuthorizationCredentials
    
    data = await request.json()
    code = data.get("code", "").upper().strip()
    
    if not code:
        raise HTTPException(status_code=400, detail="Введите промокод")
    
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    
    token = auth_header.split(" ")[1]
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    user = await get_current_user(credentials)
    
    # Ищем промокод
    promo = await db.promo_codes.find_one({"code": code, "is_active": True})
    
    if not promo:
        raise HTTPException(status_code=404, detail="Промокод не найден или неактивен")
    
    # Проверяем срок действия
    if promo.get("expires_at"):
        expires = datetime.fromisoformat(promo["expires_at"].replace("Z", "+00:00"))
        if datetime.now(timezone.utc) > expires:
            raise HTTPException(status_code=400, detail="Промокод истёк")
    
    # Проверяем лимит активаций
    if promo.get("activations", 0) >= promo.get("max_activations", 100):
        raise HTTPException(status_code=400, detail="Промокод исчерпан")
    
    # Проверяем не активировал ли уже пользователь
    existing = await db.promo_activations.find_one({
        "user_id": user["id"],
        "promo_code": code
    })
    if existing:
        raise HTTPException(status_code=400, detail="Вы уже использовали этот промокод")
    
    # Проверяем минимальный депозит
    if promo.get("min_deposit", 0) > user.get("total_deposited", 0):
        raise HTTPException(
            status_code=400, 
            detail=f"Требуется депозит от {promo['min_deposit']}₽"
        )
    
    # Проверяем VIP уровень
    if promo.get("vip_only"):
        total_deposited = user.get("total_deposited", 0)
        if total_deposited < 5000:  # Минимум Silver
            raise HTTPException(status_code=400, detail="Промокод только для VIP игроков")
    
    # Активируем промокод
    bonus_amount = promo.get("bonus_amount", 0)
    wager_mult = promo.get("wager_multiplier", 30)
    max_withdraw = promo.get("max_withdraw", 300)
    
    # Добавляем бонус
    await db.users.update_one(
        {"id": user["id"]},
        {
            "$inc": {
                "bonus_balance": bonus_amount,
                "balance": bonus_amount,
                "wager": bonus_amount * wager_mult
            }
        }
    )
    
    # Увеличиваем счётчик активаций
    await db.promo_codes.update_one(
        {"code": code},
        {"$inc": {"activations": 1}}
    )
    
    # Записываем активацию
    await db.promo_activations.insert_one({
        "id": str(uuid.uuid4()),
        "user_id": user["id"],
        "promo_code": code,
        "bonus_amount": bonus_amount,
        "created_at": datetime.now(timezone.utc).isoformat()
    })
    
    # MySQL
    try:
        from game_helpers import add_bonus_with_wager
        await add_bonus_with_wager(user["id"], bonus_amount, 'promo_code', wager_mult, max_withdraw)
    except Exception as e:
        logger.error(f"MySQL promo error: {e}")
    
    logger.info(f"🎁 Promo activated: User {user['id']} used {code} for {bonus_amount}₽")
    
    updated_user = await db.users.find_one({"id": user["id"]}, {"_id": 0})
    
    return {
        "success": True,
        "bonus_amount": bonus_amount,
        "wager": bonus_amount * wager_mult,
        "max_withdraw": max_withdraw,
        "balance": updated_user.get("balance", 0),
        "message": f"Промокод активирован! Получено {bonus_amount}₽ бонуса"
    }

@bonus_router.get("/promo/list")
async def get_available_promos():
    """Получить список доступных публичных промокодов"""
    from server import db
    
    promos = []
    async for promo in db.promo_codes.find({
        "is_active": True,
        "is_public": True,
        "$expr": {"$lt": ["$activations", "$max_activations"]}
    }, {"_id": 0, "code": 1, "bonus_amount": 1, "wager_multiplier": 1, "expires_at": 1}):
        promos.append(promo)
    
    return {"success": True, "promos": promos}

# ==================== REFERRAL ENDPOINTS ====================

@bonus_router.get("/referral/stats")
async def get_referral_stats(request: Request):
    """Получить статистику рефералов"""
    from server import get_current_user, db
    from fastapi.security import HTTPAuthorizationCredentials
    
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    
    token = auth_header.split(" ")[1]
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    user = await get_current_user(credentials)
    
    # Подсчёт рефералов
    total_refs = user.get("referalov", 0)
    deposited_refs = user.get("deposited_refs", 0)
    
    # Определяем уровень
    level_info = REFERRAL_CONFIG["levels"][1]
    for lvl, info in REFERRAL_CONFIG["levels"].items():
        if deposited_refs >= info["min_refs"]:
            level_info = info
    
    # Общий доход от рефералов
    total_income = user.get("income_all", 0)
    available_income = user.get("income", 0)
    
    # Anti-abuse проверка
    own_deposits = user.get("total_deposited", 0)
    max_allowed_refs = own_deposits * REFERRAL_CONFIG["anti_abuse"]["max_refs_per_deposit_ratio"]
    is_locked = total_refs > max_allowed_refs and own_deposits < REFERRAL_CONFIG["anti_abuse"]["min_own_deposit"]
    
    return {
        "success": True,
        "ref_link": user.get("ref_link"),
        "total_referrals": total_refs,
        "deposited_referrals": deposited_refs,
        "level": level_info,
        "total_income": total_income,
        "available_income": available_income,
        "fixed_reward": REFERRAL_CONFIG["fixed_reward"],
        "is_locked": is_locked,
        "lock_reason": "Требуется минимальный депозит" if is_locked else None
    }

@bonus_router.get("/referral/list")
async def get_referral_list(request: Request):
    """Получить список рефералов"""
    from server import get_current_user, db
    from fastapi.security import HTTPAuthorizationCredentials
    
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    
    token = auth_header.split(" ")[1]
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    user = await get_current_user(credentials)
    
    # Ищем рефералов по invited_by = ref_link пользователя
    referrals = []
    async for ref in db.users.find(
        {"invited_by": user.get("ref_link")},
        {"_id": 0, "username": 1, "total_deposited": 1, "created_at": 1}
    ).sort("created_at", -1).limit(50):
        referrals.append({
            "username": ref.get("username", "Anonymous")[:3] + "***",
            "deposited": ref.get("total_deposited", 0) > 0,
            "date": ref.get("created_at", "")[:10]
        })
    
    return {"success": True, "referrals": referrals}

# ==================== LEADERBOARD ENDPOINTS ====================

@bonus_router.get("/leaderboard/wager")
async def get_wager_leaderboard():
    """Топ игроков по объёму ставок"""
    from server import db
    
    leaders = []
    # Получаем из бэтов за последний месяц
    month_ago = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    
    pipeline = [
        {"$match": {"created_at": {"$gte": month_ago}}},
        {"$group": {"_id": "$user_id", "total_wager": {"$sum": "$bet"}}},
        {"$sort": {"total_wager": -1}},
        {"$limit": 10}
    ]
    
    async for doc in db.bets.aggregate(pipeline):
        user = await db.users.find_one({"id": doc["_id"]}, {"_id": 0, "username": 1, "name": 1})
        if user:
            name = user.get("name", user.get("username", "Anonymous"))
            leaders.append({
                "name": name[:3] + "***" if len(name) > 3 else name,
                "wager": round(doc["total_wager"], 2)
            })
    
    return {"success": True, "leaderboard": leaders, "period": "month"}

@bonus_router.get("/leaderboard/profit")
async def get_profit_leaderboard():
    """Топ игроков по профиту"""
    from server import db
    
    leaders = []
    month_ago = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    
    # Считаем профит как (выигрыши - ставки)
    pipeline = [
        {"$match": {"created_at": {"$gte": month_ago}}},
        {"$group": {
            "_id": "$user_id", 
            "total_wins": {"$sum": "$win"},
            "total_bets": {"$sum": "$bet"}
        }},
        {"$addFields": {"profit": {"$subtract": ["$total_wins", "$total_bets"]}}},
        {"$sort": {"profit": -1}},
        {"$limit": 10}
    ]
    
    async for doc in db.bets.aggregate(pipeline):
        user = await db.users.find_one({"id": doc["_id"]}, {"_id": 0, "username": 1, "name": 1})
        if user:
            name = user.get("name", user.get("username", "Anonymous"))
            leaders.append({
                "name": name[:3] + "***" if len(name) > 3 else name,
                "profit": round(doc["profit"], 2)
            })
    
    return {"success": True, "leaderboard": leaders, "period": "month"}

@bonus_router.get("/leaderboard/referrals")
async def get_referral_leaderboard():
    """Топ по количеству рефералов"""
    from server import db
    
    leaders = []
    async for user in db.users.find(
        {"deposited_refs": {"$gt": 0}},
        {"_id": 0, "username": 1, "name": 1, "deposited_refs": 1, "income_all": 1}
    ).sort("deposited_refs", -1).limit(10):
        name = user.get("name", user.get("username", "Anonymous"))
        leaders.append({
            "name": name[:3] + "***" if len(name) > 3 else name,
            "referrals": user.get("deposited_refs", 0),
            "income": round(user.get("income_all", 0), 2)
        })
    
    return {"success": True, "leaderboard": leaders}

# ==================== BALANCE INFO ENDPOINT ====================

@bonus_router.get("/balance/detailed")
async def get_detailed_balance(request: Request):
    """Получить детальную информацию о балансе"""
    from server import get_current_user, db
    from fastapi.security import HTTPAuthorizationCredentials
    from game_helpers import can_withdraw, get_user_balance_dual
    
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    
    token = auth_header.split(" ")[1]
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    user = await get_current_user(credentials)
    
    # Получаем баланс из MySQL
    try:
        real_bal, bonus_bal, total = await get_user_balance_dual(user["id"])
    except:
        real_bal = user.get("deposit_balance", user.get("balance", 0))
        bonus_bal = user.get("bonus_balance", 0)
        total = real_bal + bonus_bal
    
    # Проверяем возможность вывода
    can_withdraw_flag, reason, max_amount = await can_withdraw(user["id"])
    
    # Получаем wager
    wager = user.get("wager", 0)
    
    # VIP уровень
    total_deposited = user.get("total_deposited", 0)
    vip_level = "bronze"
    for level, config in VIP_LEVELS.items():
        if total_deposited >= config["min_deposit"]:
            vip_level = level
    
    return {
        "success": True,
        "balance": {
            "total": round(total, 2),
            "real_balance": round(real_bal, 2),
            "bonus_balance": round(bonus_bal, 2),
            "promo_balance": round(user.get("promo_balance", 0), 2)
        },
        "wager": {
            "current": round(wager, 2),
            "multiplier": 30
        },
        "withdrawal": {
            "can_withdraw": can_withdraw_flag,
            "reason": reason,
            "max_amount": round(max_amount, 2)
        },
        "vip": {
            "level": vip_level,
            "cashback_percent": VIP_LEVELS[vip_level]["cashback"],
            "total_deposited": round(total_deposited, 2)
        },
        "cashback": {
            "available": round(user.get("raceback", 0), 2)
        }
    }
