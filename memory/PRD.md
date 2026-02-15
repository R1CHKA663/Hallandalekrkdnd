# EasyMoney Casino - Product Requirements Document

## Original Problem Statement
Создание полнофункционального казино-приложения с архитектурной миграцией на микросервисы, двойной системой баланса, real-time играми и комплексной админ-панелью.

## User Personas
- **Игроки:** Пользователи казино, делающие ставки и получающие бонусы
- **Администраторы:** Управление пользователями, балансами, RTP и системой рисков

## Core Requirements
1. Гибридная БД: MongoDB (профили, логи) + MySQL (финансы, игры)
2. Dual Balance: real_balance (выводимый) + bonus_balance (с вейджером)
3. Email регистрация с верификацией
4. Real-time игры (Crash, X100) через WebSocket
5. Wager система (X30 отыгрыш)
6. RTP & Risk Management
7. Комплексная админ-панель

---

## Implementation Status

### ✅ COMPLETED (Этапы 1-4)

#### Этап 1: MySQL Integration (Dec 2025)
- [x] Установка MySQL/MariaDB
- [x] База `easymoney_finance` с 10 таблицами
- [x] MySQL Service (`/app/backend/mysql_service.py`)

#### Этап 2-3: Dual Balance & Wager System (Dec 2025)
- [x] real_balance + bonus_balance
- [x] Умное списание (real → bonus)
- [x] Пропорциональное начисление выигрышей
- [x] Wager tracking (x30, max 300₽)
- [x] Endpoints: `/api/balance/detailed`, `/api/withdrawal/check`, `/api/admin/bonus/add`

#### Этап 4: Email Auth System (Dec 2025)
- [x] POST `/api/auth/email/register` - регистрация
- [x] POST `/api/auth/email/verify` - верификация кода
- [x] POST `/api/auth/email/login` - вход
- [x] POST `/api/auth/email/resend-code` - повторная отправка
- [x] Email Service с HTML письмами (demo mode)
- [x] Приветственный бонус 100₽ с вейджером x30

#### Этап 4b: Mines Game Update (Dec 2025)
- [x] `/api/games/mines/play` - ставка через dual balance
- [x] `/api/games/mines/take` - выигрыш с пропорциональным начислением
- [x] RTP tracking

---

### 🔄 IN PROGRESS

#### Этап 5: Update Remaining Games (P0)
- [ ] Dice - интеграция с MySQL dual balance
- [ ] Tower - интеграция с MySQL dual balance
- [ ] Bubbles - интеграция с MySQL dual balance
- [ ] RTP control во все игры
- [ ] Anti-minus система

---

### 📋 BACKLOG

#### Этап 6: Crash & X100 Online Mode (P1)
- [ ] WebSocket интеграция
- [ ] Real-time раунды с таймером
- [ ] Provably Fair алгоритм
- [ ] Боты для активности

#### Этап 7: Bonus Systems (P2)
- [ ] Daily Wheel
- [ ] Cashback система
- [ ] Enhanced Referral
- [ ] Promo codes

#### Этап 8: Frontend Updates (P2)
- [ ] Email регистрация UI
- [ ] Dual balance отображение
- [ ] Wager progress bar
- [ ] Admin dashboard UI

#### Этап 9: Admin Panel Integration (P3)
- [ ] Интеграция admin_panel.py в server.py
- [ ] Frontend для админки
- [ ] User management UI
- [ ] RTP control UI

#### Этап 10: Microservices Migration (P4)
- [ ] Auth Service
- [ ] Game Engine Service
- [ ] Finance Service
- [ ] Bonus/Wager Service
- [ ] Admin API

---

## Tech Stack
- **Frontend:** React
- **Backend:** FastAPI (Python)
- **Databases:** MongoDB + MySQL (hybrid)
- **Email:** fastapi-mail (demo mode)

## Key Files
```
/app/backend/
├── server.py           # Main FastAPI app
├── mysql_service.py    # MySQL database operations
├── mysql_schema.sql    # Database schema
├── email_service.py    # Email sending service
├── email_auth.py       # Email auth endpoints
├── game_helpers.py     # Game utility functions
├── admin_panel.py      # Admin API endpoints
└── src/games/
    ├── mines.py        # ✅ Updated for MySQL
    ├── dice.py         # ⏳ Needs update
    ├── tower.py        # ⏳ Needs update
    └── bubbles.py      # ⏳ Needs update
```

## API Endpoints

### Auth
- POST `/api/auth/email/register` - регистрация
- POST `/api/auth/email/verify` - верификация
- POST `/api/auth/email/login` - вход
- POST `/api/auth/email/resend-code` - повторная отправка

### Balance
- GET `/api/balance/detailed` - детальный баланс
- GET `/api/withdrawal/check` - проверка вывода

### Admin
- POST `/api/admin/bonus/add` - добавление бонуса

### Games
- POST `/api/games/mines/play` - ставка Mines
- POST `/api/games/mines/take` - выигрыш Mines

---

## Testing Credentials
- Email: `testuser123@example.com`
- Password: `password123`
- Verification codes отображаются в ответе API (demo mode)

---

*Last Updated: December 2025*
