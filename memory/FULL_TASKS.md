# EASY MONEY Casino - Полный Список Задач (из 5 документов)

## АРХИТЕКТУРА - Разделение по Файлам

### Backend (Python - FastAPI)
```
/app/backend/
├── server.py           # Главный файл
├── mysql_service.py    # MySQL операции  
├── game_helpers.py     # Хелперы для игр
├── email_service.py    # Email сервис
├── email_auth.py       # Email авторизация
├── bonus_system.py     # Бонусная система
├── admin_panel.py      # Админ панель API
├── crash_game.py       # NEW: Crash игра (WebSocket)
├── x100_game.py        # NEW: X100 игра (WebSocket)
├── provably_fair.py    # NEW: Provably Fair система
├── risk_manager.py     # NEW: Anti-minus и risk control
├── bot_service.py      # NEW: Боты для игр
├── wager_service.py    # NEW: Wager система
└── models/
    ├── user.py
    ├── balance.py
    └── transaction.py
```

## КРИТИЧЕСКИЕ ЗАДАЧИ (P0)

### 1. Crash Game - Real-time
- [ ] WebSocket подключение
- [ ] Фазы: Betting (10 сек) → Running → Crashed
- [ ] Формула: `crash_point = hash_to_int * 0.95` (экспоненциальное распределение)
- [ ] Provably Fair: server_seed + client_seed + nonce + HMAC_SHA256
- [ ] Auto-cashout
- [ ] Автоматические выплаты
- [ ] RTP 95%
- [ ] Боты (симуляция активности)

### 2. X100 Game - Real-time  
- [ ] Колесо с множителями: 1x, 2x, 5x, 10x, 50x, 100x
- [ ] Вероятности: 1x=42%, 2x=25%, 5x=15%, 10x=9%, 50x=6%, 100x=3%
- [ ] Формула RTP: Σ(P × M) = 0.95
- [ ] Фаза ставок → анимация колеса → результат
- [ ] Provably Fair
- [ ] Боты

### 3. Provably Fair система
- [ ] Генерация server_seed (HMAC_SHA256)
- [ ] Client seed от пользователя
- [ ] Nonce инкремент
- [ ] Раскрытие seed после раунда
- [ ] API верификации

### 4. Wager система (полная)
- [ ] Wager Requirement (x20-x30)
- [ ] Отслеживание wager_left
- [ ] Блокировка bonus_balance до отыгрыша
- [ ] Max withdraw из бонуса (300₽)
- [ ] Сгорание excess после отыгрыша
- [ ] Expiry (48-72 часа)

## ВЫСОКИЙ ПРИОРИТЕТ (P1)

### 5. Daily Wheel (Колесо Фортуны)
- [ ] 1 раз в 24 часа
- [ ] Секторы: 100₽(5%), 50₽(10%), 25₽(20%), 10₽(30%), 5₽(25%), Retry(10%)
- [ ] Wager x20
- [ ] Max withdraw 500₽
- [ ] Expiry 48 часов

### 6. Deposit Bonus система
- [ ] Фиксированный бонус 100₽
- [ ] Match 100% от депозита
- [ ] Tier-based бонусы
- [ ] First deposit special

### 7. Cashback система
- [ ] Daily: 5-10% от проигрыша
- [ ] Weekly VIP: 10-25%
- [ ] Claim manually (при балансе < 1₽)
- [ ] Уровни: Bronze→Silver→Gold→Platinum→Diamond→Legend

### 8. Referral система (улучшенная)
- [ ] Fixed reward: 50₽ за депозит реферала
- [ ] Multi-level: L1=10%, L2=20%, L3=30%, L4=40%
- [ ] Anti-abuse: max_refs = deposits × 3
- [ ] Min own deposit: 150₽
- [ ] IP/device fingerprint checks

### 9. Promo Codes система
- [ ] Public / VIP-only / Time-limited
- [ ] Max activations
- [ ] Min deposit required
- [ ] Wager required
- [ ] CRUD в админке

### 10. Level система
- [ ] XP от объема ставок
- [ ] Уровни 1-50
- [ ] Unlock perks при повышении
- [ ] Higher level = higher cashback

## СРЕДНИЙ ПРИОРИТЕТ (P2)

### 11. Admin Panel (полная)
- [ ] Dashboard: банкролл, P/L, активные пользователи, депозиты, выводы
- [ ] User Management: поиск, блок, freeze, balance edit, wager reset
- [ ] Finance: депозиты, выводы, manual adjust, 2FA confirm
- [ ] Game Monitoring: live rounds, big wins, force stop
- [ ] RTP Control: target RTP, min/max RTP per game
- [ ] Risk Dashboard: exposure, top winners, anti-minus thresholds
- [ ] Bonus Control: create wheel rewards, set probabilities
- [ ] Promo Management: generate codes, set limits
- [ ] Security: admin logs, login history, IP tracking, fraud alerts
- [ ] Roles: Super Admin, Finance Manager, Support Manager, Risk Manager, Moderator

### 12. Leaderboard система
- [ ] Top wager volume
- [ ] Top profit
- [ ] Top referrals
- [ ] Monthly prize pools

### 13. Tournament система
- [ ] Weekly competitions
- [ ] Entry via wager volume
- [ ] Prize distribution

### 14. Bot система
- [ ] Simulated bets в Crash/X100
- [ ] Random timing
- [ ] Visual only (no real bankroll impact)

### 15. Anti-minus / Risk Management
- [ ] Exposure limits per round
- [ ] Max win cap
- [ ] Max bet dynamic adjustment
- [ ] Daily loss threshold monitoring
- [ ] Триггер: if daily_profit < threshold → lower max_bet

## НИЗКИЙ ПРИОРИТЕТ (P3)

### 16. Retention Mechanics
- [ ] Daily login streak
- [ ] Random surprise drops
- [ ] Mystery bonus events
- [ ] Seasonal events

### 17. Regback система
- [ ] % от house edge возвращается игроку
- [ ] Level-based increase
- [ ] Weekly calculation

### 18. VIP Levels (названия)
- [ ] Bronze, Silver, Gold, Platinum, Diamond
- [ ] Perks для каждого уровня

### 19. Database Cleanup
- [ ] Delete chat > 30 days
- [ ] Archive logs > 14 days
- [ ] Keep financial data forever
- [ ] Weekly cron jobs

### 20. Security
- [ ] JWT + refresh tokens
- [ ] Rate limiting
- [ ] WAF protection
- [ ] Encrypted balances
- [ ] DDoS: CDN + Cloudflare + IP throttling

## FRONTEND ТРЕБОВАНИЯ

### Дизайн
- [ ] Профессиональный casino-style UI
- [ ] 3D depth, shadows
- [ ] Micro-animations
- [ ] Sound effects
- [ ] Non-generic design
- [ ] Тёмный фон, насыщенные акценты
- [ ] Градиенты, glow, glass эффекты

### Компоненты
- [ ] Balance display (real + bonus)
- [ ] Wager progress bar
- [ ] Crash graph в реальном времени
- [ ] X100 wheel animation
- [ ] Daily wheel UI
- [ ] Leaderboard tables
- [ ] Admin dashboard

## ФОРМУЛЫ ИГР

### Dice
```python
multiplier = 0.95 / chance
# Пример: 49% → 0.95 / 0.49 = 1.938x
```

### Mines
```python
multiplier = (1 / cumulative_safe_probability) * 0.95
# Seed fixed before first click
```

### Tower
```python
multiplier = 0.95 / cumulative_probability
# Levels predefined
```

### Bubbles
```python
# Same math as Mines
multiplier = (1 / cumulative_probability) * 0.95
```

### Crash
```python
# Экспоненциальное распределение: F(x) = 1 - (1/x)
crash_point = hash_to_float(HMAC_SHA256(server_seed, client_seed + nonce)) * 0.95
# Expected value = 0.95
```

### X100
```python
# Веса секторов для RTP = 0.95:
sectors = {1: 0.42, 2: 0.25, 5: 0.15, 10: 0.09, 50: 0.06, 100: 0.03}
# RTP = Σ(P × M) = 0.42*1 + 0.25*2 + 0.15*5 + 0.09*10 + 0.06*50 + 0.03*100 = 0.95
```

## MySQL СХЕМА (дополнительные таблицы)

### crash_rounds
- id, server_seed, client_seed, nonce, crash_point, start_time, end_time, status

### crash_bets  
- id, user_id, round_id, bet_amount, auto_cashout, cashout_at, win_amount, status

### x100_rounds
- id, server_seed, client_seed, nonce, result_sector, start_time, end_time

### x100_bets
- id, user_id, round_id, bet_amount, selected_sector, win_amount, status

### daily_wheel_spins
- id, user_id, sector_id, amount, created_at

### promo_codes
- id, code, bonus_amount, wager_multiplier, max_withdraw, max_activations, activations, is_active, expires_at

### leaderboard_prizes
- id, period, type, user_id, position, prize_amount, awarded_at

---

**Статус: ИЗУЧЕНО ПОЛНОСТЬЮ**
**Дата: Декабрь 2025**
