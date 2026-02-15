"""
EASY MONEY Casino - X100 Game
Real-time колесо фортуны с множителями до 100x
"""
from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from typing import Dict, List, Set
from datetime import datetime, timezone
import asyncio
import uuid
import logging
import random

from provably_fair import ProvablyFair

logger = logging.getLogger(__name__)

x100_router = APIRouter(prefix="/x100", tags=["X100 Game"])

# ==================== GAME CONFIGURATION ====================

# Секторы колеса X100 (RTP ~95%)
X100_SECTORS = [
    {"id": 1, "multiplier": 1, "weight": 4700, "color": "#6B7280", "name": "1x"},
    {"id": 2, "multiplier": 2, "weight": 2500, "color": "#3B82F6", "name": "2x"},
    {"id": 3, "multiplier": 5, "weight": 1500, "color": "#10B981", "name": "5x"},
    {"id": 4, "multiplier": 10, "weight": 800, "color": "#F59E0B", "name": "10x"},
    {"id": 5, "multiplier": 50, "weight": 350, "color": "#F97316", "name": "50x"},
    {"id": 6, "multiplier": 100, "weight": 150, "color": "#EF4444", "name": "100x"},
]

# Визуальное колесо (36 секторов для анимации)
VISUAL_WHEEL = []
for _ in range(10):
    VISUAL_WHEEL.extend([1, 1, 1, 2, 2])  # Много 1x и 2x
VISUAL_WHEEL.extend([5, 5, 5, 10, 10, 50, 100])  # Редкие
random.shuffle(VISUAL_WHEEL)

# ==================== GAME STATE ====================

class X100GameState:
    """Состояние игры X100"""
    
    PHASE_WAITING = "waiting"
    PHASE_BETTING = "betting"
    PHASE_SPINNING = "spinning"
    PHASE_RESULT = "result"
    
    def __init__(self):
        self.round_id: str = None
        self.phase: str = self.PHASE_WAITING
        self.result_sector: Dict = None
        self.bets: Dict[str, List[Dict]] = {}  # user_id -> [bet_data]
        self.history: List[Dict] = []
        self.connected_clients: Set[WebSocket] = set()
        
        # Provably Fair
        self.server_seed: str = None
        self.server_seed_hash: str = None
        self.client_seed: str = "x100_public_seed"
        self.nonce: int = 0
        
        # Боты
        self.bot_bets: List[Dict] = []
        
        self.running = False
    
    def reset_round(self):
        """Сброс раунда"""
        self.round_id = str(uuid.uuid4())
        self.phase = self.PHASE_WAITING
        self.result_sector = None
        self.bets = {}
        self.bot_bets = []
        
        # Генерация результата
        self.server_seed = ProvablyFair.generate_server_seed()
        self.server_seed_hash = ProvablyFair.hash_server_seed(self.server_seed)
        self.nonce += 1
        
        result = ProvablyFair.generate_x100_result(
            self.server_seed, self.client_seed, self.nonce
        )
        
        # Находим полный сектор
        for sector in X100_SECTORS:
            if sector["multiplier"] == result["multiplier"]:
                self.result_sector = sector.copy()
                self.result_sector["hash"] = result["hash"]
                break
        
        logger.info(f"🎰 New X100 round {self.round_id[:8]} - result: {self.result_sector['multiplier']}x")

# Глобальное состояние
x100_state = X100GameState()

# ==================== CONNECTION MANAGER ====================

class X100ConnectionManager:
    def __init__(self):
        self.active_connections: Set[WebSocket] = set()
        self.user_connections: Dict[str, WebSocket] = {}
    
    async def connect(self, websocket: WebSocket, user_id: str = None):
        await websocket.accept()
        self.active_connections.add(websocket)
        if user_id:
            self.user_connections[user_id] = websocket
    
    def disconnect(self, websocket: WebSocket, user_id: str = None):
        self.active_connections.discard(websocket)
        if user_id:
            self.user_connections.pop(user_id, None)
    
    async def broadcast(self, message: dict):
        disconnected = set()
        for conn in self.active_connections:
            try:
                await conn.send_json(message)
            except:
                disconnected.add(conn)
        for conn in disconnected:
            self.active_connections.discard(conn)
    
    async def send_to_user(self, user_id: str, message: dict):
        if user_id in self.user_connections:
            try:
                await self.user_connections[user_id].send_json(message)
            except:
                pass

x100_manager = X100ConnectionManager()

# ==================== BOT SYSTEM ====================

BOT_NAMES = [
    "Spinner", "WheelKing", "LuckyDice", "X100Master", "GoldenWheel",
    "SpinPro", "WheelWin", "JackpotHunter", "SpinnerX", "WheelStar"
]

async def generate_x100_bots() -> List[Dict]:
    """Генерация ставок ботов"""
    bots = []
    num_bots = random.randint(2, 6)
    
    for _ in range(num_bots):
        bot_name = random.choice(BOT_NAMES) + str(random.randint(1, 99))
        
        # Бот выбирает 1-3 сектора для ставки
        num_bets = random.randint(1, 3)
        selected_sectors = random.sample([1, 2, 5, 10, 50, 100], num_bets)
        
        for sector in selected_sectors:
            bet_amount = random.choice([10, 25, 50, 100, 200])
            bots.append({
                "user_id": f"bot_{uuid.uuid4().hex[:8]}",
                "username": bot_name,
                "sector": sector,
                "bet": bet_amount,
                "is_bot": True
            })
    
    return bots

# ==================== GAME LOOP ====================

async def x100_game_loop(db):
    """Основной игровой цикл X100"""
    global x100_state
    
    x100_state.running = True
    logger.info("🎰 X100 game loop started")
    
    while x100_state.running:
        try:
            # === PHASE 1: WAITING ===
            x100_state.reset_round()
            x100_state.phase = X100GameState.PHASE_WAITING
            
            await x100_manager.broadcast({
                "type": "phase_change",
                "phase": "waiting",
                "round_id": x100_state.round_id,
                "server_seed_hash": x100_state.server_seed_hash,
                "sectors": X100_SECTORS,
                "next_phase_in": 3
            })
            
            await asyncio.sleep(3)
            
            # === PHASE 2: BETTING ===
            x100_state.phase = X100GameState.PHASE_BETTING
            x100_state.bot_bets = await generate_x100_bots()
            
            await x100_manager.broadcast({
                "type": "phase_change",
                "phase": "betting",
                "round_id": x100_state.round_id,
                "betting_time": 15
            })
            
            # Ожидаем 15 секунд
            for i in range(15, 0, -1):
                # Подсчёт ставок по секторам
                sector_totals = {s["multiplier"]: 0 for s in X100_SECTORS}
                
                for user_bets in x100_state.bets.values():
                    for bet in user_bets:
                        sector_totals[bet["sector"]] += bet["bet"]
                
                for bot_bet in x100_state.bot_bets:
                    sector_totals[bot_bet["sector"]] += bot_bet["bet"]
                
                await x100_manager.broadcast({
                    "type": "betting_countdown",
                    "seconds": i,
                    "sector_totals": sector_totals
                })
                await asyncio.sleep(1)
            
            # === PHASE 3: SPINNING ===
            x100_state.phase = X100GameState.PHASE_SPINNING
            
            await x100_manager.broadcast({
                "type": "phase_change",
                "phase": "spinning",
                "round_id": x100_state.round_id,
                "spin_duration": 5000  # 5 секунд анимации
            })
            
            # Ждём окончания анимации
            await asyncio.sleep(5)
            
            # === PHASE 4: RESULT ===
            x100_state.phase = X100GameState.PHASE_RESULT
            
            winning_multiplier = x100_state.result_sector["multiplier"]
            
            # Определяем победителей и проигравших
            winners = []
            losers = []
            
            # Игроки
            for user_id, user_bets in x100_state.bets.items():
                for bet in user_bets:
                    if bet["sector"] == winning_multiplier:
                        win_amount = round(bet["bet"] * winning_multiplier, 2)
                        winners.append({
                            "user_id": user_id,
                            "username": bet.get("username", "Player"),
                            "bet": bet["bet"],
                            "sector": bet["sector"],
                            "win": win_amount,
                            "is_bot": False
                        })
                        
                        # Начисляем выигрыш
                        try:
                            await db.users.update_one(
                                {"id": user_id},
                                {"$inc": {"balance": win_amount, "deposit_balance": win_amount}}
                            )
                        except Exception as e:
                            logger.error(f"Failed to credit X100 win: {e}")
                    else:
                        losers.append({
                            "user_id": user_id,
                            "username": bet.get("username", "Player"),
                            "bet": bet["bet"],
                            "sector": bet["sector"],
                            "is_bot": False
                        })
            
            # Боты
            for bot_bet in x100_state.bot_bets:
                if bot_bet["sector"] == winning_multiplier:
                    winners.append({
                        "user_id": bot_bet["user_id"],
                        "username": bot_bet["username"],
                        "bet": bot_bet["bet"],
                        "sector": bot_bet["sector"],
                        "win": round(bot_bet["bet"] * winning_multiplier, 2),
                        "is_bot": True
                    })
                else:
                    losers.append({
                        "user_id": bot_bet["user_id"],
                        "username": bot_bet["username"],
                        "bet": bot_bet["bet"],
                        "sector": bot_bet["sector"],
                        "is_bot": True
                    })
            
            await x100_manager.broadcast({
                "type": "result",
                "round_id": x100_state.round_id,
                "result": x100_state.result_sector,
                "server_seed": x100_state.server_seed,
                "winners": winners,
                "losers": losers
            })
            
            # Сохраняем в историю
            round_result = {
                "round_id": x100_state.round_id,
                "result_multiplier": winning_multiplier,
                "result_sector": x100_state.result_sector,
                "server_seed": x100_state.server_seed,
                "server_seed_hash": x100_state.server_seed_hash,
                "total_bets": len(x100_state.bets) + len(x100_state.bot_bets),
                "total_winners": len(winners),
                "created_at": datetime.now(timezone.utc).isoformat()
            }
            
            x100_state.history.insert(0, round_result)
            x100_state.history = x100_state.history[:20]
            
            # Сохраняем в MongoDB
            try:
                round_to_save = {k: v for k, v in round_result.items() if k != '_id'}
                await db.x100_rounds.insert_one(round_to_save)
            except Exception as e:
                logger.error(f"Failed to save X100 round: {e}")
            
            # Пауза перед следующим раундом
            await asyncio.sleep(5)
            
        except Exception as e:
            logger.error(f"X100 game loop error: {e}")
            await asyncio.sleep(5)

# ==================== API ENDPOINTS ====================

@x100_router.get("/state")
async def get_x100_state():
    """Получить текущее состояние игры"""
    return {
        "success": True,
        "round_id": x100_state.round_id,
        "phase": x100_state.phase,
        "server_seed_hash": x100_state.server_seed_hash,
        "sectors": X100_SECTORS,
        "history": x100_state.history[:10]
    }

@x100_router.get("/history")
async def get_x100_history(limit: int = 20):
    """История раундов"""
    return {
        "success": True,
        "history": x100_state.history[:limit]
    }

@x100_router.post("/bet")
async def place_x100_bet(request: Request):
    """Разместить ставку на сектор"""
    from server import db
    from game_helpers import place_bet_dual_balance, get_user_balance_dual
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
    
    if x100_state.phase != X100GameState.PHASE_BETTING:
        raise HTTPException(status_code=400, detail="Ставки не принимаются")
    
    data = await request.json()
    sector = int(data.get("sector", 1))
    bet_amount = float(data.get("bet", 10))
    
    # Валидация сектора
    valid_sectors = [s["multiplier"] for s in X100_SECTORS]
    if sector not in valid_sectors:
        raise HTTPException(status_code=400, detail="Неверный сектор")
    
    # Проверяем баланс
    real_bal, bonus_bal, total_bal = await get_user_balance_dual(user_id)
    
    if bet_amount < 1:
        raise HTTPException(status_code=400, detail="Минимальная ставка 1₽")
    if bet_amount > total_bal:
        raise HTTPException(status_code=400, detail="Недостаточно средств")
    if bet_amount > 50000:
        raise HTTPException(status_code=400, detail="Максимальная ставка 50,000₽")
    
    # Списываем ставку
    bet_source = await place_bet_dual_balance(user_id, bet_amount, "x100", db)
    if not bet_source:
        raise HTTPException(status_code=400, detail="Ошибка списания средств")
    
    # Добавляем ставку
    if user_id not in x100_state.bets:
        x100_state.bets[user_id] = []
    
    x100_state.bets[user_id].append({
        "user_id": user_id,
        "username": user.get("name", user.get("username", "Player")),
        "sector": sector,
        "bet": bet_amount,
        "bet_source": bet_source,
        "created_at": datetime.now(timezone.utc).isoformat()
    })
    
    # Уведомляем всех
    await x100_manager.broadcast({
        "type": "new_bet",
        "user_id": user_id,
        "username": user.get("name", "Player")[:10],
        "sector": sector,
        "bet": bet_amount
    })
    
    real_bal, bonus_bal, total_bal = await get_user_balance_dual(user_id)
    
    return {
        "success": True,
        "sector": sector,
        "bet": bet_amount,
        "balance": round(total_bal, 2)
    }

@x100_router.get("/verify/{round_id}")
async def verify_x100_round(round_id: str):
    """Верификация раунда X100"""
    from server import db
    
    round_data = None
    for r in x100_state.history:
        if r["round_id"] == round_id:
            round_data = r
            break
    
    if not round_data:
        round_data = await db.x100_rounds.find_one({"round_id": round_id}, {"_id": 0})
    
    if not round_data:
        raise HTTPException(status_code=404, detail="Раунд не найден")
    
    # Верификация
    result = ProvablyFair.generate_x100_result(
        round_data["server_seed"], 
        x100_state.client_seed,
        x100_state.nonce
    )
    
    return {
        "success": True,
        "round_id": round_id,
        "result_multiplier": round_data["result_multiplier"],
        "server_seed": round_data["server_seed"],
        "server_seed_hash": round_data["server_seed_hash"],
        "client_seed": x100_state.client_seed,
        "calculated_multiplier": result["multiplier"],
        "verified": result["multiplier"] == round_data["result_multiplier"]
    }

# ==================== WEBSOCKET ====================

@x100_router.websocket("/ws")
async def x100_websocket(websocket: WebSocket):
    """WebSocket endpoint для X100"""
    user_id = None
    
    try:
        await x100_manager.connect(websocket, user_id)
        
        await websocket.send_json({
            "type": "init",
            "round_id": x100_state.round_id,
            "phase": x100_state.phase,
            "server_seed_hash": x100_state.server_seed_hash,
            "sectors": X100_SECTORS,
            "history": x100_state.history[:10]
        })
        
        while True:
            try:
                data = await asyncio.wait_for(websocket.receive_json(), timeout=30)
                
                if data.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})
                elif data.get("type") == "auth":
                    user_id = data.get("user_id")
                    x100_manager.user_connections[user_id] = websocket
                    
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "ping"})
                
    except WebSocketDisconnect:
        x100_manager.disconnect(websocket, user_id)
    except Exception as e:
        logger.error(f"X100 WebSocket error: {e}")
        x100_manager.disconnect(websocket, user_id)


async def start_x100_game(db):
    """Запуск игрового цикла X100"""
    asyncio.create_task(x100_game_loop(db))
    logger.info("🎰 X100 game loop task created")
