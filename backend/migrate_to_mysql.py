"""
Скрипт миграции данных из MongoDB в MySQL
Переносит пользователей и их балансы
"""
import asyncio
from motor.motor_asyncio import AsyncIOMotorClient
from mysql_service import mysql_service
import os
from dotenv import load_dotenv
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

load_dotenv()

async def migrate_users():
    """Миграция пользователей из MongoDB в MySQL"""
    
    # Подключение к MongoDB
    mongo_url = os.environ.get('MONGO_URL', 'mongodb://localhost:27017')
    mongo_client = AsyncIOMotorClient(mongo_url)
    mongo_db = mongo_client[os.environ.get('DB_NAME', 'easymoney')]
    
    # Подключение к MySQL
    await mysql_service.connect()
    
    try:
        logger.info("🔄 Начало миграции пользователей...")
        
        # Получаем всех пользователей из MongoDB
        users = await mongo_db.users.find({}).to_list(length=10000)
        
        migrated = 0
        skipped = 0
        
        for user in users:
            try:
                user_id = user.get('id')
                
                # Создаем пользователя в MySQL
                success = await mysql_service.create_user_finance(user_id)
                
                if success:
                    # Получаем баланс из MongoDB
                    old_balance = user.get('balance', 0)
                    deposit_balance = user.get('deposit_balance', old_balance)
                    bonus_balance = user.get('bonus_balance', 0)
                    promo_balance = user.get('promo_balance', 0)
                    
                    # Обновляем балансы в MySQL
                    async with mysql_service.pool.acquire() as conn:
                        async with conn.cursor() as cursor:
                            await cursor.execute("""
                                UPDATE users_finance 
                                SET real_balance = %s,
                                    bonus_balance = %s,
                                    promo_balance = %s,
                                    total_deposited = %s,
                                    raceback = %s,
                                    income = %s,
                                    income_all = %s,
                                    is_ban = %s,
                                    is_youtuber = %s,
                                    is_drain = %s,
                                    is_drain_chance = %s
                                WHERE id = %s
                            """, (
                                deposit_balance,
                                bonus_balance,
                                promo_balance,
                                user.get('total_deposited', 0),
                                user.get('raceback', 0),
                                user.get('income', 0),
                                user.get('income_all', 0),
                                user.get('is_ban', False),
                                user.get('is_youtuber', False),
                                user.get('is_drain', False),
                                user.get('is_drain_chance', 20),
                                user_id
                            ))
                            await conn.commit()
                    
                    migrated += 1
                    if migrated % 100 == 0:
                        logger.info(f"✅ Мигрировано {migrated} пользователей...")
                        
                else:
                    skipped += 1
                    
            except Exception as e:
                logger.error(f"❌ Ошибка миграции пользователя {user.get('id')}: {e}")
                skipped += 1
        
        logger.info(f"""
        ✅ Миграция завершена!
        - Мигрировано: {migrated}
        - Пропущено: {skipped}
        - Всего: {len(users)}
        """)
        
    finally:
        await mysql_service.close()
        mongo_client.close()

if __name__ == "__main__":
    asyncio.run(migrate_users())
