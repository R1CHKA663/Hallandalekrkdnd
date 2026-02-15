"""
EASY MONEY Casino - Crash Game
Real-time multiplayer игра с WebSocket
"""
from fastapi import APIRouter, HTTPException, Depends, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from typing import Dict, List, Optional, Set
from datetime import datetime, timezone, timedelta
import asyncio
import uuid
import logging
import json
import random

from provably_fair import ProvablyFair, seed_manager

logger = logging.getLogger(__name__)

crash_router = APIRouter(prefix="/crash", tags=["Crash Game"])

# ==================== GAME STATE ====================

class CrashGameState:
    """Состояние текущей игры Crash"""
    
    # Фазы игры
    PHASE_WAITING = "waiting"      # Ожидание игроков (5 сек)
    PHASE_BETTING = "betting"      # Приём ставок (10 сек)
    PHASE_RUNNING = "running"      # Игра идёт
    PHASE_CRASHED = "crashed"      # Краш произошёл
    
    def __init__(self):
        self.round_id: str = None
        self.phase: str = self.PHASE_WAITING
        self.crash_point: float = 0.0
        self.current_multiplier: float = 1.0
        self.start_time: datetime = None
        self.bets: Dict[str, Dict] = {}  # user_id -> bet_data
        self.cashouts: Dict[str, Dict] = {}  # user_id -> cashout_data
        self.history: List[Dict] = []  # Последние 20 раундов
        self.connected_clients: Set[WebSocket] = set()
        
        # Provably Fair
        self.server_seed: str = None
        self.server_seed_hash: str = None
        self.client_seed: str = "crash_public_seed"
        self.nonce: int = 0
        
        # Боты
        self.bot_bets: List[Dict] = []
        
        # Lock для синхронизации
        self.lock = asyncio.Lock()
        
        # Флаг работы игры
        self.running = False
    
    def reset_round(self):
        """Сброс раунда"""
        self.round_id = str(uuid.uuid4())
        self.phase = self.PHASE_WAITING
        self.crash_point = 0.0
        self.current_multiplier = 1.0
        self.start_time = None
        self.bets = {}
        self.cashouts = {}
        self.bot_bets = []
        
        # Генерация нового crash point
        self.server_seed = ProvablyFair.generate_server_seed()
        self.server_seed_hash = ProvablyFair.hash_server_seed(self.server_seed)
        self.nonce += 1
        self.crash_point = ProvablyFair.generate_crash_point(
            self.server_seed, self.client_seed, self.nonce, house_edge=0.05
        )
        
        logger.info(f"🎮 New Crash round {self.round_id[:8]} - crash_point: {self.crash_point}x")

# Глобальное состояние игры
crash_state = CrashGameState()

# ==================== WEBSOCKET MANAGER ====================

class CrashConnectionManager:
    """Менеджер WebSocket соединений"""
    
    def __init__(self):
        self.active_connections: Set[WebSocket] = set()
        self.user_connections: Dict[str, WebSocket] = {}  # user_id -> websocket
    
    async def connect(self, websocket: WebSocket, user_id: str = None):
        await websocket.accept()
        self.active_connections.add(websocket)
        if user_id:
            self.user_connections[user_id] = websocket
        logger.info(f"WebSocket connected. Total: {len(self.active_connections)}")
    
    def disconnect(self, websocket: WebSocket, user_id: str = None):
        self.active_connections.discard(websocket)
        if user_id and user_id in self.user_connections:
            del self.user_connections[user_id]
        logger.info(f"WebSocket disconnected. Total: {len(self.active_connections)}")
    
    async def broadcast(self, message: dict):
        """Отправить сообщение всем подключенным"""
        disconnected = set()
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except:
                disconnected.add(connection)
        
        # Удаляем отключенные соединения
        for conn in disconnected:
            self.active_connections.discard(conn)
    
    async def send_to_user(self, user_id: str, message: dict):
        """Отправить сообщение конкретному пользователю"""
        if user_id in self.user_connections:
            try:
                await self.user_connections[user_id].send_json(message)
            except:
                pass

crash_manager = CrashConnectionManager()

# ==================== BOT SYSTEM ====================

BOT_NAMES = [
    "Lucky777", "WinMaster", "CryptoKing", "FastCash", "GoldRush",
    "DiamondHand", "MoonShot", "RocketMan", "BigWinner", "ProGamer",
    "SilverFox", "NightOwl", "StormRider", "IceQueen", "FireDragon",
]

async def generate_bot_bets(crash_point: float) -> List[Dict]:
    """Генерация ставок ботов"""
    bots = []
    num_bots = random.randint(3, 8)
    
    for _ in range(num_bots):
        bot_name = random.choice(BOT_NAMES) + str(random.randint(1, 99))
        bet_amount = random.choice([10, 25, 50, 100, 200, 500])
        
        # Авто-кэшаут: некоторые боты выходят рано, некоторые поздно
        if random.random() < 0.3:
            # Ранний выход
            auto_cashout = round(random.uniform(1.2, 1.8), 2)
        elif random.random() < 0.5:
            # Средний выход
            auto_cashout = round(random.uniform(1.8, 3.0), 2)
        else:
            # Рискованный выход или без авто-кэшаута
            if random.random() < 0.5:
                auto_cashout = round(random.uniform(3.0, min(crash_point + 2, 10)), 2)
            else:
                auto_cashout = None  # Без авто-кэшаута
        
        bots.append({
            "user_id": f"bot_{uuid.uuid4().hex[:8]}",
            "username": bot_name,
            "bet": bet_amount,
            "auto_cashout": auto_cashout,
            "is_bot": True
        })
    
    return bots

# ==================== GAME LOOP ====================

async def crash_game_loop(db):
    """Основной игровой цикл"""
    global crash_state
    
    crash_state.running = True
    logger.info("🚀 Crash game loop started")
    
    while crash_state.running:
        try:
            # === PHASE 1: WAITING ===
            crash_state.reset_round()
            crash_state.phase = CrashGameState.PHASE_WAITING
            
            await crash_manager.broadcast({
                "type": "phase_change",
                "phase": "waiting",
                "round_id": crash_state.round_id,
                "server_seed_hash": crash_state.server_seed_hash,
                "next_phase_in": 5
            })
            
            await asyncio.sleep(5)
            
            # === PHASE 2: BETTING ===
            crash_state.phase = CrashGameState.PHASE_BETTING
            
            # Генерируем ставки ботов
            crash_state.bot_bets = await generate_bot_bets(crash_state.crash_point)
            
            await crash_manager.broadcast({
                "type": "phase_change",
                "phase": "betting",
                "round_id": crash_state.round_id,
                "bets": list(crash_state.bets.values()) + crash_state.bot_bets,
                "betting_time": 10
            })
            
            # Ожидаем 10 секунд для приёма ставок
            for i in range(10, 0, -1):
                await crash_manager.broadcast({
                    "type": "betting_countdown",
                    "seconds": i,
                    "total_bets": len(crash_state.bets) + len(crash_state.bot_bets)
                })
                await asyncio.sleep(1)
            
            # === PHASE 3: RUNNING ===
            crash_state.phase = CrashGameState.PHASE_RUNNING
            crash_state.start_time = datetime.now(timezone.utc)
            crash_state.current_multiplier = 1.0
            
            await crash_manager.broadcast({
                "type": "phase_change",
                "phase": "running",
                "round_id": crash_state.round_id
            })
            
            # Анимация роста множителя
            start_time = asyncio.get_event_loop().time()
            
            while crash_state.current_multiplier < crash_state.crash_point:
                elapsed = asyncio.get_event_loop().time() - start_time
                
                # Формула роста: exp(elapsed * 0.06) для плавного экспоненциального роста
                crash_state.current_multiplier = round(
                    1.0 * (2.718281828 ** (elapsed * 0.06)), 2
                )
                
                # Проверяем авто-кэшаут ботов
                for bot in crash_state.bot_bets:
                    if (bot.get("auto_cashout") and 
                        crash_state.current_multiplier >= bot["auto_cashout"] and
                        bot["user_id"] not in crash_state.cashouts):
                        
                        crash_state.cashouts[bot["user_id"]] = {
                            "user_id": bot["user_id"],
                            "username": bot["username"],
                            "multiplier": bot["auto_cashout"],
                            "win": round(bot["bet"] * bot["auto_cashout"], 2),
                            "is_bot": True
                        }
                
                # Проверяем авто-кэшаут игроков
                for user_id, bet in crash_state.bets.items():
                    if (bet.get("auto_cashout") and 
                        crash_state.current_multiplier >= bet["auto_cashout"] and
                        user_id not in crash_state.cashouts):
                        
                        win_amount = round(bet["bet"] * bet["auto_cashout"], 2)
                        crash_state.cashouts[user_id] = {
                            "user_id": user_id,
                            "username": bet.get("username", "Player"),
                            "multiplier": bet["auto_cashout"],
                            "win": win_amount
                        }
                        
                        # Начисляем выигрыш
                        try:
                            await db.users.update_one(
                                {"id": user_id},
                                {"$inc": {"balance": win_amount, "deposit_balance": win_amount}}
                            )
                        except Exception as e:
                            logger.error(f"Failed to credit win: {e}")
                        
                        await crash_manager.send_to_user(user_id, {
                            "type": "auto_cashout",
                            "multiplier": bet["auto_cashout"],
                            "win": win_amount
                        })
                
                await crash_manager.broadcast({
                    "type": "multiplier_update",
                    "multiplier": crash_state.current_multiplier,
                    "cashouts": list(crash_state.cashouts.values())
                })
                
                await asyncio.sleep(0.05)  # 20 FPS
                
                if crash_state.current_multiplier >= crash_state.crash_point:
                    break
            
            # === PHASE 4: CRASHED ===
            crash_state.phase = CrashGameState.PHASE_CRASHED
            crash_state.current_multiplier = crash_state.crash_point
            
            # Определяем проигравших
            losers = []
            for user_id, bet in crash_state.bets.items():
                if user_id not in crash_state.cashouts:
                    losers.append({
                        "user_id": user_id,
                        "username": bet.get("username", "Player"),
                        "bet": bet["bet"],
                        "is_bot": False
                    })
            
            for bot in crash_state.bot_bets:
                if bot["user_id"] not in crash_state.cashouts:
                    losers.append({
                        "user_id": bot["user_id"],
                        "username": bot["username"],
                        "bet": bot["bet"],
                        "is_bot": True
                    })
            
            await crash_manager.broadcast({
                "type": "crashed",
                "crash_point": crash_state.crash_point,
                "round_id": crash_state.round_id,
                "server_seed": crash_state.server_seed,
                "winners": list(crash_state.cashouts.values()),
                "losers": losers
            })
            
            # Сохраняем в историю
            round_result = {
                "round_id": crash_state.round_id,
                "crash_point": crash_state.crash_point,
                "server_seed": crash_state.server_seed,
                "server_seed_hash": crash_state.server_seed_hash,
                "total_bets": len(crash_state.bets) + len(crash_state.bot_bets),
                "total_winners": len(crash_state.cashouts),
                "created_at": datetime.now(timezone.utc).isoformat()
            }
            
            crash_state.history.insert(0, round_result)
            crash_state.history = crash_state.history[:20]  # Храним 20 последних
            
            # Сохраняем в MongoDB
            try:
                round_to_save = {k: v for k, v in round_result.items() if k != '_id'}
                await db.crash_rounds.insert_one(round_to_save)
            except Exception as e:
                logger.error(f"Failed to save crash round: {e}")
            
            # Пауза перед следующим раундом
            await asyncio.sleep(3)
            
        except Exception as e:
            logger.error(f"Crash game loop error: {e}")
            await asyncio.sleep(5)

# ==================== API ENDPOINTS ====================

@crash_router.get("/state")
async def get_crash_state():
    """Получить текущее состояние игры"""
    return {
        "success": True,
        "round_id": crash_state.round_id,
        "phase": crash_state.phase,
        "multiplier": crash_state.current_multiplier,
        "server_seed_hash": crash_state.server_seed_hash,
        "bets": list(crash_state.bets.values()),
        "bot_bets": crash_state.bot_bets,
        "cashouts": list(crash_state.cashouts.values()),
        "history": crash_state.history[:10]
    }

@crash_router.get("/history")
async def get_crash_history(limit: int = 20):
    """Получить историю раундов"""
    return {
        "success": True,
        "history": crash_state.history[:limit]
    }

@crash_router.post("/bet")
async def place_crash_bet(request: Request):
    """Разместить ставку в Crash"""
    from server import get_current_user, db
    from fastapi.security import HTTPAuthorizationCredentials
    from game_helpers import place_bet_dual_balance, get_user_balance_dual
    
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    
    token = auth_header.split(" ")[1]
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    
    # Импортируем здесь чтобы избежать circular import
    import jwt
    import os
    SECRET_KEY = os.environ.get('SECRET_KEY')
    
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        user_id = payload.get("sub")
        user = await db.users.find_one({"id": user_id}, {"_id": 0})
        if not user:
            raise HTTPException(status_code=401, detail="Пользователь не найден")
    except:
        raise HTTPException(status_code=401, detail="Неверный токен")
    
    if crash_state.phase != CrashGameState.PHASE_BETTING:
        raise HTTPException(status_code=400, detail="Ставки не принимаются")
    
    if user["id"] in crash_state.bets:
        raise HTTPException(status_code=400, detail="Вы уже сделали ставку")
    
    data = await request.json()
    bet_amount = float(data.get("bet", 10))
    auto_cashout = data.get("auto_cashout")  # Опционально
    
    # Проверяем баланс
    real_bal, bonus_bal, total_bal = await get_user_balance_dual(user["id"])
    
    if bet_amount < 1:
        raise HTTPException(status_code=400, detail="Минимальная ставка 1₽")
    if bet_amount > total_bal:
        raise HTTPException(status_code=400, detail="Недостаточно средств")
    if bet_amount > 100000:
        raise HTTPException(status_code=400, detail="Максимальная ставка 100,000₽")
    
    # Списываем ставку
    bet_source = await place_bet_dual_balance(user["id"], bet_amount, "crash", db)
    if not bet_source:
        raise HTTPException(status_code=400, detail="Ошибка списания средств")
    
    # Добавляем ставку
    crash_state.bets[user["id"]] = {
        "user_id": user["id"],
        "username": user.get("name", user.get("username", "Player")),
        "bet": bet_amount,
        "auto_cashout": float(auto_cashout) if auto_cashout else None,
        "bet_source": bet_source,
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    
    # Уведомляем всех
    await crash_manager.broadcast({
        "type": "new_bet",
        "user_id": user["id"],
        "username": user.get("name", "Player")[:10],
        "bet": bet_amount,
        "total_bets": len(crash_state.bets) + len(crash_state.bot_bets)
    })
    
    real_bal, bonus_bal, total_bal = await get_user_balance_dual(user["id"])
    
    return {
        "success": True,
        "bet": bet_amount,
        "balance": round(total_bal, 2),
        "auto_cashout": auto_cashout
    }

@crash_router.post("/cashout")
async def crash_cashout(request: Request):
    """Кэшаут в Crash"""
    from server import db
    from game_helpers import settle_win_dual_balance, get_user_balance_dual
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
    
    if crash_state.phase != CrashGameState.PHASE_RUNNING:
        raise HTTPException(status_code=400, detail="Игра не запущена")
    
    if user_id not in crash_state.bets:
        raise HTTPException(status_code=400, detail="У вас нет ставки в этом раунде")
    
    if user_id in crash_state.cashouts:
        raise HTTPException(status_code=400, detail="Вы уже сделали кэшаут")
    
    bet_data = crash_state.bets[user_id]
    cashout_multiplier = crash_state.current_multiplier
    win_amount = round(bet_data["bet"] * cashout_multiplier, 2)
    
    # Записываем кэшаут
    crash_state.cashouts[user_id] = {
        "user_id": user_id,
        "username": bet_data.get("username", "Player"),
        "multiplier": cashout_multiplier,
        "win": win_amount
    }
    
    # Начисляем выигрыш
    bet_source = bet_data.get("bet_source", {"from_real": bet_data["bet"], "from_bonus": 0})
    await settle_win_dual_balance(user_id, bet_source, win_amount, "crash")
    
    # Уведомляем всех о кэшауте
    await crash_manager.broadcast({
        "type": "player_cashout",
        "user_id": user_id,
        "username": bet_data.get("username", "Player")[:10],
        "multiplier": cashout_multiplier,
        "win": win_amount
    })
    
    real_bal, bonus_bal, total_bal = await get_user_balance_dual(user_id)
    
    return {
        "success": True,
        "multiplier": cashout_multiplier,
        "win": win_amount,
        "balance": round(total_bal, 2)
    }

@crash_router.get("/verify/{round_id}")
async def verify_crash_round(round_id: str):
    """Верификация раунда Crash"""
    from server import db
    
    # Ищем раунд в истории
    round_data = None
    for r in crash_state.history:
        if r["round_id"] == round_id:
            round_data = r
            break
    
    if not round_data:
        # Ищем в MongoDB
        round_data = await db.crash_rounds.find_one({"round_id": round_id}, {"_id": 0})
    
    if not round_data:
        raise HTTPException(status_code=404, detail="Раунд не найден")
    
    # Верификация
    verification = ProvablyFair.verify_crash_point(
        server_seed=round_data["server_seed"],
        client_seed=crash_state.client_seed,
        nonce=crash_state.nonce,
        expected_crash_point=round_data["crash_point"]
    )
    
    return {
        "success": True,
        "round_id": round_id,
        "crash_point": round_data["crash_point"],
        "server_seed": round_data["server_seed"],
        "server_seed_hash": round_data["server_seed_hash"],
        "client_seed": crash_state.client_seed,
        "verified": verification
    }

# ==================== WEBSOCKET ENDPOINT ====================

@crash_router.websocket("/ws")
async def crash_websocket(websocket: WebSocket):
    """WebSocket endpoint для Crash"""
    user_id = None
    
    try:
        await crash_manager.connect(websocket, user_id)
        
        # Отправляем текущее состояние
        await websocket.send_json({
            "type": "init",
            "round_id": crash_state.round_id,
            "phase": crash_state.phase,
            "multiplier": crash_state.current_multiplier,
            "server_seed_hash": crash_state.server_seed_hash,
            "bets": list(crash_state.bets.values()) + crash_state.bot_bets,
            "history": crash_state.history[:10]
        })
        
        while True:
            try:
                data = await asyncio.wait_for(websocket.receive_json(), timeout=30)
                
                # Обработка сообщений от клиента
                if data.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})
                elif data.get("type") == "auth":
                    user_id = data.get("user_id")
                    crash_manager.user_connections[user_id] = websocket
                    
            except asyncio.TimeoutError:
                # Отправляем ping для поддержания соединения
                await websocket.send_json({"type": "ping"})
                
    except WebSocketDisconnect:
        crash_manager.disconnect(websocket, user_id)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        crash_manager.disconnect(websocket, user_id)


# ==================== START GAME LOOP ====================

async def start_crash_game(db):
    """Запуск игрового цикла Crash"""
    asyncio.create_task(crash_game_loop(db))
    logger.info("🎮 Crash game loop task created")
