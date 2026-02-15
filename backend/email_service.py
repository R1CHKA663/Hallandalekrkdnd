"""
Email Service для EASY MONEY Casino
Отправка кодов верификации и уведомлений
"""
import aiosmtplib
import random
import string
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timezone, timedelta
import os

logger = logging.getLogger(__name__)

# Временное хранилище кодов верификации (в продакшене использовать Redis)
verification_codes = {}

class EmailService:
    def __init__(self):
        # Для демо используем Gmail SMTP (нужно настроить)
        self.smtp_host = os.environ.get('SMTP_HOST', 'smtp.gmail.com')
        self.smtp_port = int(os.environ.get('SMTP_PORT', 587))
        self.smtp_user = os.environ.get('SMTP_USER', 'noreply@easymoney.com')
        self.smtp_password = os.environ.get('SMTP_PASSWORD', '')
        self.from_email = os.environ.get('FROM_EMAIL', 'noreply@easymoney.com')
        self.enabled = bool(self.smtp_password)  # Включено если есть пароль
        
    def generate_code(self, length=6) -> str:
        """Генерация кода верификации"""
        return ''.join(random.choices(string.digits, k=length))
    
    async def send_verification_code(self, email: str, username: str) -> str:
        """Отправка кода верификации на email"""
        code = self.generate_code()
        
        # Сохраняем код с временем жизни 10 минут
        verification_codes[email] = {
            'code': code,
            'created_at': datetime.now(timezone.utc),
            'attempts': 0
        }
        
        if not self.enabled:
            logger.warning(f"⚠️ Email not configured, verification code: {code}")
            # В демо режиме просто возвращаем код
            return code
        
        # Формируем письмо
        subject = "🎰 Код верификации EASY MONEY"
        body = f"""
        <html>
        <body style="font-family: Arial, sans-serif; padding: 20px; background-color: #1a1a2e;">
            <div style="max-width: 600px; margin: 0 auto; background: #16213e; padding: 30px; border-radius: 10px;">
                <h1 style="color: #f39c12; text-align: center;">🎰 EASY MONEY</h1>
                <h2 style="color: #ffffff;">Привет, {username}!</h2>
                <p style="color: #e0e0e0; font-size: 16px;">
                    Спасибо за регистрацию на EASY MONEY Casino!
                </p>
                <p style="color: #e0e0e0; font-size: 16px;">
                    Ваш код верификации:
                </p>
                <div style="background: #f39c12; padding: 20px; text-align: center; border-radius: 5px; margin: 20px 0;">
                    <span style="font-size: 32px; font-weight: bold; color: #000000; letter-spacing: 5px;">
                        {code}
                    </span>
                </div>
                <p style="color: #e0e0e0; font-size: 14px;">
                    Код действителен в течение 10 минут.
                </p>
                <p style="color: #888; font-size: 12px; margin-top: 30px;">
                    Если вы не регистрировались на EASY MONEY, проигнорируйте это письмо.
                </p>
            </div>
        </body>
        </html>
        """
        
        try:
            await self._send_email(email, subject, body)
            logger.info(f"✅ Verification email sent to {email}")
            return code
        except Exception as e:
            logger.error(f"❌ Failed to send email: {e}")
            # Всё равно возвращаем код для демо
            return code
    
    async def _send_email(self, to_email: str, subject: str, html_body: str):
        """Отправка email через SMTP"""
        message = MIMEMultipart('alternative')
        message['Subject'] = subject
        message['From'] = self.from_email
        message['To'] = to_email
        
        html_part = MIMEText(html_body, 'html')
        message.attach(html_part)
        
        try:
            await aiosmtplib.send(
                message,
                hostname=self.smtp_host,
                port=self.smtp_port,
                start_tls=True,
                username=self.smtp_user,
                password=self.smtp_password
            )
        except Exception as e:
            logger.error(f"SMTP error: {e}")
            raise
    
    def verify_code(self, email: str, code: str) -> bool:
        """Проверка кода верификации"""
        if email not in verification_codes:
            logger.warning(f"No verification code found for {email}")
            return False
        
        stored = verification_codes[email]
        
        # Проверка времени жизни (10 минут)
        age = datetime.now(timezone.utc) - stored['created_at']
        if age > timedelta(minutes=10):
            logger.warning(f"Verification code expired for {email}")
            del verification_codes[email]
            return False
        
        # Проверка попыток (максимум 5)
        if stored['attempts'] >= 5:
            logger.warning(f"Too many attempts for {email}")
            del verification_codes[email]
            return False
        
        # Проверка кода
        stored['attempts'] += 1
        if stored['code'] == code:
            # НЕ удаляем сразу - registration_data нужна для завершения регистрации
            stored['verified'] = True
            return True
        
        return False
    
    def cleanup_expired_codes(self):
        """Очистка истекших кодов"""
        now = datetime.now(timezone.utc)
        expired = [
            email for email, data in verification_codes.items()
            if now - data['created_at'] > timedelta(minutes=10)
        ]
        for email in expired:
            del verification_codes[email]
        
        if expired:
            logger.info(f"Cleaned up {len(expired)} expired verification codes")

# Глобальный экземпляр
email_service = EmailService()
