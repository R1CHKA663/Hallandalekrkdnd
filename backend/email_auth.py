"""
Email Authentication Routes
Регистрация и авторизация по email + password
"""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, EmailStr, validator
from email_service import email_service
from mysql_service import mysql_service
import hashlib
import uuid
import secrets
import jwt
import logging
from datetime import datetime, timezone, timedelta
import re

logger = logging.getLogger(__name__)

email_auth_router = APIRouter(prefix="/auth/email", tags=["Email Auth"])

# Pydantic модели
class RegisterRequest(BaseModel):
    username: str
    email: EmailStr
    password: str
    password_confirm: str
    ref_code: str = None
    
    @validator('username')
    def validate_username(cls, v):
        if len(v) < 3 or len(v) > 20:
            raise ValueError('Имя должно быть от 3 до 20 символов')
        if not re.match(r'^[a-zA-Z0-9_]+$', v):
            raise ValueError('Имя может содержать только буквы, цифры и _')
        return v
    
    @validator('password')
    def validate_password(cls, v):
        if len(v) < 6:
            raise ValueError('Пароль должен быть минимум 6 символов')
        return v
    
    @validator('password_confirm')
    def passwords_match(cls, v, values):
        if 'password' in values and v != values['password']:
            raise ValueError('Пароли не совпадают')
        return v

class VerifyEmailRequest(BaseModel):
    email: EmailStr
    code: str

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

def hash_password(password: str) -> str:
    """Хеширование пароля"""
    return hashlib.sha256(password.encode()).hexdigest()

def create_jwt_token(user_id: str, secret_key: str) -> str:
    """Создание JWT токена"""
    payload = {
        "sub": user_id,
        "exp": datetime.now(timezone.utc) + timedelta(days=30)
    }
    return jwt.encode(payload, secret_key, algorithm="HS256")

# ==================== REGISTRATION ====================

@email_auth_router.post("/register")
async def register_with_email(request: RegisterRequest, req: Request):
    """Шаг 1: Регистрация - отправка кода на email"""
    try:
        # Импортируем db из основного модуля
        from server import db
        
        # Проверка существования email
        existing_email = await db.users.find_one({"email": request.email})
        if existing_email:
            raise HTTPException(status_code=400, detail="Email уже зарегистрирован")
        
        # Проверка существования username
        existing_user = await db.users.find_one({"username": request.username})
        if existing_user:
            raise HTTPException(status_code=400, detail="Имя пользователя занято")
        
        # Отправляем код верификации
        code = await email_service.send_verification_code(request.email, request.username)
        
        # Временно сохраняем данные регистрации
        from email_service import verification_codes
        if request.email in verification_codes:
            verification_codes[request.email]['registration_data'] = {
                'username': request.username,
                'email': request.email,
                'password_hash': hash_password(request.password),
                'ref_code': request.ref_code
            }
        
        # В демо режиме возвращаем код (в продакшене не делать!)
        demo_mode = not email_service.enabled
        
        return {
            "success": True,
            "message": "Код верификации отправлен на email",
            "demo_code": code if demo_mode else None,
            "demo_mode": demo_mode
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Registration error: {e}")
        raise HTTPException(status_code=500, detail="Ошибка регистрации")

@email_auth_router.post("/verify")
async def verify_email(request: VerifyEmailRequest, req: Request):
    """Шаг 2: Верификация email и завершение регистрации"""
    try:
        from server import db, SECRET_KEY
        from email_service import verification_codes
        
        # Проверяем код
        if not email_service.verify_code(request.email, request.code):
            raise HTTPException(status_code=400, detail="Неверный или истекший код")
        
        # Получаем данные регистрации
        if request.email not in verification_codes:
            raise HTTPException(status_code=400, detail="Данные регистрации не найдены")
        
        reg_data = verification_codes[request.email].get('registration_data')
        if not reg_data:
            raise HTTPException(status_code=400, detail="Данные регистрации не найдены")
        
        # Создаём пользователя
        user_id = str(uuid.uuid4())
        ref_link = secrets.token_hex(5)
        
        # Получаем номер регистрации
        counter_result = await db.counters.find_one_and_update(
            {"_id": "registration_number"},
            {"$inc": {"seq": 1}},
            return_document=True,
            upsert=True
        )
        registration_number = counter_result["seq"]
        
        # Обработка реферального кода
        invited_by = None
        if reg_data.get('ref_code'):
            inviter = await db.users.find_one({"ref_link": reg_data['ref_code']})
            if inviter:
                invited_by = reg_data['ref_code']
                await db.users.update_one({"id": inviter["id"]}, {"$inc": {"referalov": 1}})
        
        # Создаём пользователя в MongoDB
        user = {
            "id": user_id,
            "telegram_id": None,
            "username": reg_data['username'],
            "email": reg_data['email'],
            "email_verified": True,
            "password_hash": reg_data['password_hash'],
            "name": reg_data['username'],
            "img": "/logo.png",
            "balance": 100.0,  # Приветственный бонус
            "deposit": 0.0,
            "raceback": 0.0,
            "referalov": 0,
            "deposit_balance": 0.0,
            "bonus_balance": 100.0,  # Начальный бонус
            "promo_balance": 0.0,
            "deposited_refs": 0,
            "total_deposited": 0.0,
            "income": 0.0,
            "income_all": 0.0,
            "ref_link": ref_link,
            "invited_by": invited_by,
            "is_admin": False,
            "is_ban": False,
            "is_ban_comment": None,
            "is_youtuber": False,
            "is_drain": False,
            "is_drain_chance": 20.0,
            "wager": 0.0,
            "is_demo": False,
            "registration_number": registration_number,
            "api_token": secrets.token_hex(32),
            "game_token": secrets.token_hex(32),
            "register_ip": req.client.host,
            "last_ip": req.client.host,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "last_login": datetime.now(timezone.utc).isoformat()
        }
        
        await db.users.insert_one(user)
        
        # Создаём финансовый профиль в MySQL
        try:
            await mysql_service.create_user_finance(user_id)
            async with mysql_service.pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute("""
                        UPDATE users_finance 
                        SET bonus_balance = 100.0
                        WHERE id = %s
                    """, (user_id,))
                    await conn.commit()
            
            # Добавляем вейджер для начального бонуса (x30, max 300₽)
            from game_helpers import add_bonus_with_wager
            await add_bonus_with_wager(user_id, 100.0, 'registration', 30, 300.0)
            
        except Exception as e:
            logger.error(f"MySQL profile creation error: {e}")
        
        # Создаём JWT токен
        token = create_jwt_token(user_id, SECRET_KEY)
        
        # Получаем полные данные пользователя
        user_data = await db.users.find_one({"id": user_id}, {"_id": 0, "password_hash": 0})
        
        # Удаляем использованные данные верификации
        if request.email in verification_codes:
            del verification_codes[request.email]
        
        logger.info(f"✅ User registered via email: {reg_data['email']}")
        
        return {
            "success": True,
            "message": "Регистрация успешно завершена!",
            "token": token,
            "user": user_data
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Verification error: {e}")
        raise HTTPException(status_code=500, detail="Ошибка верификации")

# ==================== LOGIN ====================

@email_auth_router.post("/login")
async def login_with_email(request: LoginRequest, req: Request):
    """Вход по email и паролю"""
    try:
        from server import db, SECRET_KEY
        
        # Находим пользователя по email
        user = await db.users.find_one({"email": request.email})
        
        if not user:
            raise HTTPException(status_code=401, detail="Неверный email или пароль")
        
        # Проверяем пароль
        password_hash = hash_password(request.password)
        if user.get('password_hash') != password_hash:
            raise HTTPException(status_code=401, detail="Неверный email или пароль")
        
        # Проверяем бан
        if user.get('is_ban'):
            raise HTTPException(status_code=403, detail="Аккаунт заблокирован")
        
        # Обновляем last_login и last_ip
        await db.users.update_one(
            {"id": user["id"]},
            {
                "$set": {
                    "last_login": datetime.now(timezone.utc).isoformat(),
                    "last_ip": req.client.host
                }
            }
        )
        
        # Создаём JWT токен
        token = create_jwt_token(user["id"], SECRET_KEY)
        
        # Получаем обновлённые данные пользователя
        user_data = await db.users.find_one({"id": user["id"]}, {"_id": 0, "password_hash": 0})
        
        logger.info(f"✅ User logged in via email: {request.email}")
        
        return {
            "success": True,
            "token": token,
            "user": user_data
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Login error: {e}")
        raise HTTPException(status_code=500, detail="Ошибка входа")

# ==================== RESEND CODE ====================

@email_auth_router.post("/resend-code")
async def resend_verification_code(email: EmailStr):
    """Повторная отправка кода верификации"""
    try:
        from email_service import verification_codes
        
        if email not in verification_codes:
            raise HTTPException(status_code=400, detail="Сначала начните регистрацию")
        
        reg_data = verification_codes[email].get('registration_data')
        if not reg_data:
            raise HTTPException(status_code=400, detail="Данные регистрации не найдены")
        
        # Отправляем новый код
        code = await email_service.send_verification_code(email, reg_data['username'])
        
        demo_mode = not email_service.enabled
        
        return {
            "success": True,
            "message": "Код отправлен повторно",
            "demo_code": code if demo_mode else None
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Resend code error: {e}")
        raise HTTPException(status_code=500, detail="Ошибка отправки кода")
