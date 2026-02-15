# EASY MONEY Casino - Product Requirements Document

## Original Problem Statement
Создание полнофункционального казино-приложения с:
- Архитектурной миграцией на гибридную БД (MongoDB + MySQL)
- Real-time играми (Crash, X100) через WebSocket
- Двойной системой баланса (real + bonus)
- Системой отыгрыша (wager)
- RTP и Risk Management
- Комплексной админ-панелью
- Email регистрацией

## Tech Stack
- **Frontend:** React
- **Backend:** FastAPI (Python)
- **Databases:** MongoDB + MySQL (hybrid)
- **Real-time:** WebSocket
- **Email:** fastapi-mail

---

## ✅ COMPLETED FEATURES

### Phase 1: Infrastructure (Dec 2025)
- [x] MySQL/MariaDB установлен и работает
- [x] База `easymoney_finance` с таблицами
- [x] MySQL Service (`mysql_service.py`)
- [x] Гибридная архитектура MongoDB + MySQL

### Phase 2: Dual Balance System (Dec 2025)
- [x] `real_balance` (депозитный, выводимый)
- [x] `bonus_balance` (бонусный, с вейджером)
- [x] Умное списание ставок (real → bonus)
- [x] Пропорциональное начисление выигрышей
- [x] API: `/api/balance/detailed`, `/api/withdrawal/check`

### Phase 3: Email Auth System (Dec 2025)
- [x] POST `/api/auth/email/register` - регистрация
- [x] POST `/api/auth/email/verify` - верификация кода
- [x] POST `/api/auth/email/login` - вход
- [x] POST `/api/auth/email/resend-code` - повторная отправка
- [x] Email Service с HTML письмами (demo mode)
- [x] Приветственный бонус 100₽ с вейджером x30

### Phase 4: Real-time Games (Dec 2025)
- [x] **Crash Game** (`crash_game.py`)
  - WebSocket real-time
  - Фазы: waiting → betting → running → crashed
  - Provably Fair (HMAC_SHA256)
  - Auto-cashout
  - Боты для симуляции активности
  - RTP 95%
  - API: `/api/crash/state`, `/api/crash/bet`, `/api/crash/cashout`, `/api/crash/history`
  
- [x] **X100 Game** (`x100_game.py`)
  - Колесо с множителями 1x-100x
  - WebSocket real-time
  - Provably Fair
  - Боты
  - API: `/api/x100/state`, `/api/x100/bet`, `/api/x100/history`

### Phase 5: Provably Fair System (Dec 2025)
- [x] `provably_fair.py` - полная реализация
- [x] Server seed + Client seed + Nonce
- [x] HMAC_SHA256 хеширование
- [x] Верификация результатов
- [x] API: `/api/crash/verify/{round_id}`, `/api/x100/verify/{round_id}`

### Phase 6: Bonus System (Dec 2025)
- [x] **Daily Wheel** (`bonus_system.py`)
  - 1 раз в 24 часа
  - Секторы: 100₽, 50₽, 25₽, 10₽, 5₽, Retry
  - Wager x20, max withdraw 500₽
  - API: `/api/bonus/wheel/status`, `/api/bonus/wheel/spin`
  
- [x] **Cashback System**
  - VIP уровни: Bronze → Legend
  - 10-25% от проигрышей
  - Claim при балансе < 1₽
  - API: `/api/bonus/cashback/status`, `/api/bonus/cashback/claim`
  
- [x] **Promo Codes**
  - Public/VIP-only коды
  - Max activations
  - Wager requirements
  - API: `/api/bonus/promo/activate`
  
- [x] **Referral System**
  - Fixed reward 50₽
  - Multi-level комиссии
  - Anti-abuse protection
  - API: `/api/bonus/referral/stats`, `/api/bonus/referral/list`
  
- [x] **Leaderboard**
  - Top wager volume
  - Top profit
  - Top referrals
  - API: `/api/bonus/leaderboard/*`

### Phase 7: Wager Service (Dec 2025)
- [x] `wager_service.py` - полная реализация
- [x] Wager tracking (x30 multiplier)
- [x] Max withdraw limits
- [x] Expiry (72 hours)
- [x] Game contribution rates
- [x] Bonus → Real conversion
- [x] API: `/api/wager/status`, `/api/wager/convert`, `/api/wager/config`

### Phase 8: Risk Management (Dec 2025)
- [x] `risk_manager.py` - полная реализация
- [x] Bank exposure control
- [x] Daily profit/loss tracking
- [x] Dynamic max_bet adjustment
- [x] Big win monitoring
- [x] Fraud detection
- [x] User-specific limits
- [x] API: `/api/risk/stats`, `/api/risk/game/{game}/limits`

### Phase 9: Admin Panel API (Dec 2025)
- [x] `admin_panel.py` - backend API
- [x] User Management (ban/unban, balance adjust)
- [x] RTP Settings
- [x] Dashboard stats
- [x] Transactions viewer
- [x] Wager management
- [x] Withdrawal management (approve/reject)

---

## 🔄 IN PROGRESS / NEXT

### Phase 10: Game Updates
- [ ] Dice - MySQL dual balance integration
- [ ] Tower - MySQL dual balance integration
- [ ] Bubbles - MySQL dual balance integration

### Phase 11: Frontend Updates
- [ ] Email регистрация UI
- [ ] Dual balance display
- [ ] Wager progress bar
- [ ] Crash game UI
- [ ] X100 game UI
- [ ] Daily wheel UI
- [ ] Admin dashboard UI

---

## 📋 BACKLOG

### P1 - High Priority
- [ ] Frontend для Crash/X100 games
- [ ] Frontend для Daily Wheel
- [ ] Deposit Bonus система (match %)

### P2 - Medium Priority
- [ ] Tournament система
- [ ] Daily login streak
- [ ] Sound effects

### P3 - Low Priority
- [ ] Microservices migration
- [ ] Redis caching
- [ ] Database cleanup jobs

---

## File Structure

```
/app/backend/
├── server.py              # Main FastAPI app
├── mysql_service.py       # MySQL operations
├── mysql_schema.sql       # DB schema
├── email_service.py       # Email sending
├── email_auth.py          # Email auth endpoints
├── bonus_system.py        # Bonuses, wheel, cashback
├── crash_game.py          # Crash real-time game
├── x100_game.py           # X100 real-time game
├── provably_fair.py       # Provably Fair system
├── wager_service.py       # Wager tracking
├── risk_manager.py        # Risk management
├── admin_panel.py         # Admin API
└── game_helpers.py        # Game utilities
```

## Key API Endpoints

### Auth
- `POST /api/auth/demo` - Demo login
- `POST /api/auth/email/register` - Email registration
- `POST /api/auth/email/verify` - Email verification
- `POST /api/auth/email/login` - Email login

### Games
- `GET/POST /api/crash/*` - Crash game
- `GET/POST /api/x100/*` - X100 game
- `POST /api/games/dice/play` - Dice
- `POST /api/games/mines/play` - Mines

### Balance
- `GET /api/balance/detailed` - Get balances
- `GET /api/wager/status` - Wager status

### Bonus
- `GET/POST /api/bonus/wheel/*` - Daily wheel
- `GET/POST /api/bonus/cashback/*` - Cashback
- `POST /api/bonus/promo/activate` - Promo codes
- `GET /api/bonus/referral/*` - Referrals
- `GET /api/bonus/leaderboard/*` - Leaderboards

### Admin
- `GET /api/admin/dashboard/stats` - Dashboard
- `POST /api/admin/users/{id}/balance/adjust` - Balance adjust
- `GET/POST /api/admin/rtp/*` - RTP settings
- `GET/POST /api/admin/withdrawals/*` - Withdrawals

### Risk
- `GET /api/risk/stats` - Risk statistics
- `GET /api/risk/game/{game}/limits` - Game limits

---

*Last Updated: December 2025*
