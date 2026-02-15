-- ===================================
-- EASY MONEY Casino - MySQL Schema
-- Production-ready financial database
-- ===================================

CREATE DATABASE IF NOT EXISTS easymoney_finance CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE easymoney_finance;

-- ===================================
-- USERS TABLE (финансовая информация)
-- ===================================
CREATE TABLE IF NOT EXISTS users_finance (
    id VARCHAR(36) PRIMARY KEY,
    real_balance DECIMAL(10, 2) DEFAULT 0.00 NOT NULL,
    bonus_balance DECIMAL(10, 2) DEFAULT 0.00 NOT NULL,
    promo_balance DECIMAL(10, 2) DEFAULT 0.00 NOT NULL,
    total_deposited DECIMAL(10, 2) DEFAULT 0.00 NOT NULL,
    total_withdrawn DECIMAL(10, 2) DEFAULT 0.00 NOT NULL,
    total_wagered DECIMAL(10, 2) DEFAULT 0.00 NOT NULL,
    raceback DECIMAL(10, 2) DEFAULT 0.00 NOT NULL,
    income DECIMAL(10, 2) DEFAULT 0.00 NOT NULL,
    income_all DECIMAL(10, 2) DEFAULT 0.00 NOT NULL,
    is_ban BOOLEAN DEFAULT FALSE,
    is_youtuber BOOLEAN DEFAULT FALSE,
    is_drain BOOLEAN DEFAULT FALSE,
    is_drain_chance INT DEFAULT 20,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_balance (real_balance, bonus_balance),
    INDEX idx_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ===================================
-- TRANSACTIONS TABLE (все транзакции)
-- ===================================
CREATE TABLE IF NOT EXISTS transactions (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL,
    type ENUM('deposit', 'withdrawal', 'bet', 'win', 'bonus_add', 'bonus_remove', 'cashback', 'referral', 'admin_adjustment') NOT NULL,
    amount DECIMAL(10, 2) NOT NULL,
    balance_before DECIMAL(10, 2) NOT NULL,
    balance_after DECIMAL(10, 2) NOT NULL,
    balance_type ENUM('real', 'bonus', 'promo') DEFAULT 'real',
    description TEXT,
    metadata JSON,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_user (user_id, created_at DESC),
    INDEX idx_type (type, created_at DESC),
    INDEX idx_created (created_at DESC),
    FOREIGN KEY (user_id) REFERENCES users_finance(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ===================================
-- BETS TABLE (все ставки)
-- ===================================
CREATE TABLE IF NOT EXISTS bets (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL,
    game ENUM('mines', 'dice', 'bubbles', 'tower', 'crash', 'x100', 'keno') NOT NULL,
    bet_amount DECIMAL(10, 2) NOT NULL,
    win_amount DECIMAL(10, 2) DEFAULT 0.00,
    multiplier DECIMAL(10, 4) DEFAULT 1.0000,
    status ENUM('pending', 'win', 'lose', 'cashout') NOT NULL,
    from_real_balance DECIMAL(10, 2) DEFAULT 0.00,
    from_bonus_balance DECIMAL(10, 2) DEFAULT 0.00,
    game_data JSON,
    provably_fair_data JSON,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_user_game (user_id, game, created_at DESC),
    INDEX idx_game_status (game, status, created_at DESC),
    INDEX idx_created (created_at DESC),
    FOREIGN KEY (user_id) REFERENCES users_finance(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ===================================
-- WAGERS TABLE (система отыгрыша бонусов)
-- ===================================
CREATE TABLE IF NOT EXISTS wagers (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL,
    bonus_id VARCHAR(36),
    bonus_amount DECIMAL(10, 2) NOT NULL,
    wager_multiplier INT NOT NULL DEFAULT 30,
    wager_total DECIMAL(10, 2) NOT NULL,
    wager_left DECIMAL(10, 2) NOT NULL,
    max_withdraw DECIMAL(10, 2) DEFAULT 300.00,
    status ENUM('active', 'completed', 'expired', 'cancelled') DEFAULT 'active',
    expires_at TIMESTAMP NULL,
    completed_at TIMESTAMP NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_user_status (user_id, status),
    INDEX idx_status (status, expires_at),
    FOREIGN KEY (user_id) REFERENCES users_finance(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ===================================
-- BONUSES TABLE (история всех бонусов)
-- ===================================
CREATE TABLE IF NOT EXISTS bonuses (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL,
    type ENUM('deposit', 'no_deposit', 'cashback', 'daily_wheel', 'promo_code', 'referral', 'admin') NOT NULL,
    amount DECIMAL(10, 2) NOT NULL,
    wager_requirement INT DEFAULT 30,
    max_withdraw DECIMAL(10, 2) DEFAULT 300.00,
    promo_code VARCHAR(50),
    status ENUM('pending', 'active', 'completed', 'expired', 'cancelled') DEFAULT 'pending',
    expires_at TIMESTAMP NULL,
    activated_at TIMESTAMP NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_user (user_id, created_at DESC),
    INDEX idx_status (status, expires_at),
    INDEX idx_promo (promo_code),
    FOREIGN KEY (user_id) REFERENCES users_finance(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ===================================
-- DEPOSITS TABLE (депозиты)
-- ===================================
CREATE TABLE IF NOT EXISTS deposits (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL,
    amount DECIMAL(10, 2) NOT NULL,
    payment_system ENUM('oneplatpay', 'cryptocloud', 'cryptobot', 'nicepay', 'manual') NOT NULL,
    payment_id VARCHAR(255),
    status ENUM('pending', 'completed', 'failed', 'expired', 'cancelled') DEFAULT 'pending',
    metadata JSON,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP NULL,
    INDEX idx_user (user_id, created_at DESC),
    INDEX idx_status (status, created_at DESC),
    INDEX idx_payment (payment_id),
    FOREIGN KEY (user_id) REFERENCES users_finance(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ===================================
-- WITHDRAWALS TABLE (выводы)
-- ===================================
CREATE TABLE IF NOT EXISTS withdrawals (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL,
    amount DECIMAL(10, 2) NOT NULL,
    from_real_balance DECIMAL(10, 2) NOT NULL,
    from_bonus_balance DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    payment_system ENUM('oneplatpay', 'cryptocloud', 'cryptobot', 'nicepay', 'manual') NOT NULL,
    payment_details JSON NOT NULL,
    status ENUM('pending', 'processing', 'completed', 'rejected', 'cancelled') DEFAULT 'pending',
    admin_comment TEXT,
    metadata JSON,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    processed_at TIMESTAMP NULL,
    completed_at TIMESTAMP NULL,
    INDEX idx_user (user_id, created_at DESC),
    INDEX idx_status (status, created_at DESC),
    FOREIGN KEY (user_id) REFERENCES users_finance(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ===================================
-- RTP_SETTINGS TABLE (настройки RTP для игр)
-- ===================================
CREATE TABLE IF NOT EXISTS rtp_settings (
    id INT AUTO_INCREMENT PRIMARY KEY,
    game ENUM('mines', 'dice', 'bubbles', 'tower', 'crash', 'x100', 'keno') NOT NULL UNIQUE,
    target_rtp DECIMAL(5, 2) DEFAULT 95.00 NOT NULL,
    min_rtp DECIMAL(5, 2) DEFAULT 94.00 NOT NULL,
    max_rtp DECIMAL(5, 2) DEFAULT 98.00 NOT NULL,
    current_rtp DECIMAL(5, 2) DEFAULT 95.00,
    total_bets DECIMAL(15, 2) DEFAULT 0.00,
    total_wins DECIMAL(15, 2) DEFAULT 0.00,
    bank_balance DECIMAL(10, 2) DEFAULT 10000.00,
    max_bet DECIMAL(10, 2) DEFAULT 10000.00,
    max_win_per_round DECIMAL(10, 2) DEFAULT 100000.00,
    is_active BOOLEAN DEFAULT TRUE,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ===================================
-- RISK_POOL TABLE (управление рисками)
-- ===================================
CREATE TABLE IF NOT EXISTS risk_pool (
    id INT AUTO_INCREMENT PRIMARY KEY,
    total_bank DECIMAL(15, 2) DEFAULT 100000.00,
    daily_profit DECIMAL(15, 2) DEFAULT 0.00,
    daily_loss DECIMAL(15, 2) DEFAULT 0.00,
    locked_exposure DECIMAL(15, 2) DEFAULT 0.00,
    max_single_win_percent DECIMAL(5, 2) DEFAULT 10.00,
    max_round_exposure_percent DECIMAL(5, 2) DEFAULT 20.00,
    anti_minus_active BOOLEAN DEFAULT FALSE,
    date DATE NOT NULL UNIQUE,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_date (date DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ===================================
-- ADMIN_LOGS TABLE (логи действий админов)
-- ===================================
CREATE TABLE IF NOT EXISTS admin_logs (
    id VARCHAR(36) PRIMARY KEY,
    admin_user_id VARCHAR(36) NOT NULL,
    action ENUM('balance_add', 'balance_remove', 'bonus_add', 'bonus_remove', 'ban_user', 'unban_user', 'approve_withdrawal', 'reject_withdrawal', 'rtp_change', 'other') NOT NULL,
    target_user_id VARCHAR(36),
    description TEXT,
    data_before JSON,
    data_after JSON,
    ip_address VARCHAR(45),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_admin (admin_user_id, created_at DESC),
    INDEX idx_target (target_user_id, created_at DESC),
    INDEX idx_created (created_at DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ===================================
-- Инициализация данных по умолчанию
-- ===================================

-- RTP settings для всех игр
INSERT INTO rtp_settings (game, target_rtp, min_rtp, max_rtp, bank_balance, max_bet) VALUES
('mines', 95.00, 94.00, 97.00, 10000.00, 10000.00),
('dice', 95.00, 94.00, 97.00, 10000.00, 10000.00),
('bubbles', 95.00, 94.00, 97.00, 10000.00, 10000.00),
('tower', 95.00, 94.00, 97.00, 10000.00, 10000.00),
('crash', 95.00, 94.00, 97.00, 10000.00, 10000.00),
('x100', 95.00, 94.00, 97.00, 10000.00, 10000.00),
('keno', 95.00, 94.00, 97.00, 10000.00, 10000.00)
ON DUPLICATE KEY UPDATE target_rtp=target_rtp;

-- Risk pool для текущей даты
INSERT INTO risk_pool (total_bank, date) VALUES (100000.00, CURDATE())
ON DUPLICATE KEY UPDATE total_bank=total_bank;

-- ===================================
-- COMPLETION
-- ===================================
SELECT 'MySQL Schema created successfully!' AS status;
