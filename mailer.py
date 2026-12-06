"""
Email delivery helper for NeighborGrid OTP verification & password reset.
Supports:
1. Resend HTTPS API (RESEND_API_KEY) - works on Render Free Tier where SMTP ports are blocked.
2. Standard SMTP (MAIL_SERVER, MAIL_PORT, MAIL_USERNAME, MAIL_PASSWORD, MAIL_FROM).
3. Dev/test console logging when neither is configured.
Never logs OTPs when an email provider is configured.
"""

import json
import os
import smtplib
import urllib.error
import urllib.request
from email.message import EmailMessage


def send_otp_email(to_email, otp_code, purpose="verify_email"):
    """
    Send a 6-digit OTP to `to_email`.
    Returns True on success (or dev console fallback), False on failure.
    """
    resend_api_key = os.environ.get("RESEND_API_KEY", "").strip()
    mail_server = os.environ.get("MAIL_SERVER", "").strip()
    mail_port = int(os.environ.get("MAIL_PORT", "587"))
    mail_username = os.environ.get("MAIL_USERNAME", "").strip()
    mail_password = os.environ.get("MAIL_PASSWORD", "")
    mail_from = os.environ.get("MAIL_FROM", mail_username or "onboarding@resend.dev").strip()

    if purpose == "reset_password":
        subject = "NeighborGrid - Password Reset Code"
        body = (
            f"Namaste,\n\n"
            f"Your NeighborGrid password reset code is: {otp_code}\n\n"
            f"This code expires in 10 minutes. If you did not request a password reset, "
            f"please ignore this email.\n\n"
            f"- NeighborGrid (Davangere Mohalla)"
        )
    else:
        subject = "NeighborGrid - Verify Your Email"
        body = (
            f"Swagat hai!\n\n"
            f"Your NeighborGrid email verification code is: {otp_code}\n\n"
            f"This code expires in 10 minutes.\n\n"
            f"- NeighborGrid (Davangere Mohalla)"
        )

    # 1. HTTPS Email API (Resend) - works on Render Free Tier
    if resend_api_key:
        payload = json.dumps({
            "from": mail_from,
            "to": [to_email],
            "subject": subject,
            "text": body,
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://api.resend.com/emails",
            data=payload,
            headers={
                "Authorization": f"Bearer {resend_api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                resp_body = resp.read().decode("utf-8", errors="ignore")
                if 200 <= resp.status < 300:
                    return True
                print(f"[MAILER ERROR] Resend API HTTP {resp.status} for {purpose} to {to_email}: {resp_body}")
                return False
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="ignore")
            print(f"[MAILER ERROR] Resend API HTTP {exc.code} for {purpose} to {to_email}: {err_body}")
            return False
        except Exception as exc:
            print(f"[MAILER ERROR] Resend API failed for {purpose} to {to_email}: {exc}")
            return False

    # 2. Console fallback for dev/tests
    if not mail_server:
        print(f"[DEV MAILER] To: {to_email} | Purpose: {purpose} | OTP: {otp_code}")
        return True

    # 3. Standard SMTP
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = mail_from
    msg["To"] = to_email
    msg.set_content(body)

    try:
        with smtplib.SMTP(mail_server, mail_port, timeout=10) as server:
            server.starttls()
            if mail_username and mail_password:
                server.login(mail_username, mail_password)
            server.send_message(msg)
        return True
    except Exception as exc:
        print(f"[MAILER ERROR] Failed to send {purpose} email to {to_email}: {exc}")
        return False
