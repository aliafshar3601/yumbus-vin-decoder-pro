import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import logging

logger = logging.getLogger(__name__)

class EmailService:
    """Send emails via Gmail SMTP."""
    
    def __init__(self):
        self.smtp_server = "smtp.gmail.com"
        self.smtp_port = 587
        self.sender_email = os.getenv("GMAIL_EMAIL", "").strip()
        self.sender_password = os.getenv("GMAIL_PASSWORD", "").strip()
        self.app_name = os.getenv("APP_NAME", "Yumbus VIN Decoder Pro")
        self.app_url = os.getenv("APP_URL", "http://localhost:5000").rstrip('/')
        self.enabled = bool(self.sender_email and self.sender_password)
    
    def send_verification_email(self, to_email: str, verification_token: str) -> bool:
        """Send email verification link."""
        if not self.enabled:
            logger.warning(f"Email service disabled. Verification email not sent to {to_email}")
            return False
        
        verification_url = f"{self.app_url}/verify-email/{verification_token}"
        
        subject = f"Verify your {self.app_name} account"
        html_body = f"""
        <html>
            <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                    <h2>Welcome to {self.app_name}!</h2>
                    <p>Thank you for registering. Please verify your email address to activate your account.</p>
                    <p>
                        <a href="{verification_url}" 
                           style="display: inline-block; padding: 12px 24px; background-color: #007bff; color: white; text-decoration: none; border-radius: 5px;">
                            Verify Email Address
                        </a>
                    </p>
                    <p>Or copy this link: <code>{verification_url}</code></p>
                    <p style="color: #666; font-size: 12px;">
                        This link expires in 24 hours.
                    </p>
                    <hr style="border: none; border-top: 1px solid #ddd; margin: 20px 0;">
                    <p style="font-size: 12px; color: #999;">
                        If you didn't create this account, please ignore this email.
                    </p>
                </div>
            </body>
        </html>
        """
        
        text_body = f"""
Welcome to {self.app_name}!

Thank you for registering. Please verify your email address to activate your account.

Verification link: {verification_url}

This link expires in 24 hours.

If you didn't create this account, please ignore this email.
        """
        
        return self._send_email(to_email, subject, text_body, html_body)
    
    def _send_email(self, to_email: str, subject: str, text_body: str, html_body: str) -> bool:
        """Send email via Gmail SMTP."""
        try:
            message = MIMEMultipart("alternative")
            message["Subject"] = subject
            message["From"] = self.sender_email
            message["To"] = to_email
            
            part1 = MIMEText(text_body, "plain")
            part2 = MIMEText(html_body, "html")
            
            message.attach(part1)
            message.attach(part2)
            
            with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
                server.starttls()
                server.login(self.sender_email, self.sender_password)
                server.send_message(message)
            
            logger.info(f"Email sent to {to_email}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to send email to {to_email}: {str(e)}")
            return False

# Global instance
email_service = EmailService()
