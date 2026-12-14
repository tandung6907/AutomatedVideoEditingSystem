"""Real Email Verification (Disposable check, MX lookup, OTP hashing) & Transactional Notifications."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import smtplib
import socket
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from email.message import EmailMessage
from typing import Any

from config.settings import Settings, get_settings

logger = logging.getLogger(__name__)

DISPOSABLE_EMAIL_DOMAINS: frozenset[str] = frozenset(
    {
        "10minutemail.com",
        "10minutemail.net",
        "dispostable.com",
        "fakeinbox.com",
        "getnada.com",
        "guerrillamail.com",
        "guerrillamail.net",
        "guerrillamail.org",
        "maildrop.cc",
        "mailinator.com",
        "mailnesia.com",
        "mintemail.com",
        "mohmal.com",
        "sharklasers.com",
        "temp-mail.io",
        "temp-mail.org",
        "tempmail.com",
        "tempmail.net",
        "throwawaymail.com",
        "trashmail.com",
        "yopmail.com",
        "yopmail.fr",
    }
)


def is_disposable_email(email: str) -> bool:
    """Return True if the email domain belongs to a known disposable/temporary mailbox service."""
    if "@" not in email:
        return False
    domain = email.rsplit("@", 1)[-1].strip().lower()
    return domain in DISPOSABLE_EMAIL_DOMAINS or any(
        domain.endswith(f".{d}") for d in DISPOSABLE_EMAIL_DOMAINS
    )


def verify_email_domain_mx(email: str, *, timeout_sec: float = 4.0) -> tuple[bool, str]:
    """Verify whether the email's domain has valid MX (or A/AAAA fallback) DNS records."""
    if "@" not in email:
        return False, "Địa chỉ email không hợp lệ."
    domain = email.rsplit("@", 1)[-1].strip().lower()
    if not domain or "." not in domain:
        return False, "Tên miền email không hợp lệ."

    # 1) Prefer dnspython if installed
    try:
        import dns.resolver  # type: ignore[import-not-found]

        resolver = dns.resolver.Resolver()
        resolver.lifetime = timeout_sec
        answers = resolver.resolve(domain, "MX")
        if answers and len(answers) > 0:
            return True, "ok"
    except ImportError:
        pass
    except Exception as exc:
        logger.debug("MX lookup failed for %s: %s", domain, exc)
        return False, f"Tên miền '{domain}' không có bản ghi nhận thư (MX)."

    # 2) Fallback: nslookup -type=mx (cross-platform on Windows/macOS/Linux)
    try:
        proc = subprocess.run(
            ["nslookup", "-type=mx", domain],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
        )
        out = (proc.stdout or "") + "\n" + (proc.stderr or "")
        lowered = out.lower()
        if "mail exchanger" in lowered or "mx preference" in lowered:
            return True, "ok"
        if "non-existent domain" in lowered or "can't find" in lowered or "nxdomain" in lowered:
            return False, f"Tên miền '{domain}' không tồn tại."
    except Exception:
        pass

    # 3) Last fallback: A/AAAA DNS resolution
    try:
        socket.getaddrinfo(domain, None)
        return True, "ok"
    except OSError:
        return False, f"Không phân giải được tên miền email '{domain}'."


def generate_otp_code() -> str:
    """Generate a cryptographically random 6-digit verification code."""
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp_code(code: str, secret: str) -> str:
    """Hash an OTP code using HMAC-SHA256 bound to JWT secret."""
    return hmac.new(
        secret.encode("utf-8"),
        code.strip().encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_otp_code(code: str, expected_hash: str | None, secret: str) -> bool:
    """Constant-time verification of a user-submitted OTP code."""
    if not code or not expected_hash:
        return False
    candidate = hash_otp_code(code, secret)
    return hmac.compare_digest(candidate, expected_hash)


class EmailService:
    """Sends real verification OTPs and job completion notifications via SMTP, Resend, or dev log."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.outbox: list[dict[str, Any]] = []

    def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: str | None = None,
    ) -> dict[str, Any]:
        provider = (self.settings.email_provider or "log").strip().lower()
        if provider == "smtp" and self.settings.smtp_host.strip():
            return self._send_via_smtp(
                to_email=to_email,
                subject=subject,
                text_body=text_body,
                html_body=html_body,
            )
        if provider == "resend" and self.settings.resend_api_key.strip():
            return self._send_via_resend(
                to_email=to_email,
                subject=subject,
                text_body=text_body,
                html_body=html_body,
            )

        record = {
            "provider": "log",
            "to": to_email,
            "subject": subject,
            "text_body": text_body,
        }
        self.outbox.append(record)
        if len(self.outbox) > 50:
            self.outbox = self.outbox[-50:]
        logger.info("Email [dev-log] -> to=%s subject='%s'", to_email, subject)
        return {"status": "logged", "provider": "log"}

    def _send_via_smtp(
        self, *, to_email: str, subject: str, text_body: str, html_body: str | None
    ) -> dict[str, Any]:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self.settings.smtp_from_email
        msg["To"] = to_email
        msg.set_content(text_body)
        if html_body:
            msg.add_alternative(html_body, subtype="html")

        with smtplib.SMTP(self.settings.smtp_host.strip(), int(self.settings.smtp_port), timeout=15) as smtp:
            if self.settings.smtp_use_tls:
                smtp.starttls()
            if self.settings.smtp_username.strip():
                smtp.login(self.settings.smtp_username.strip(), self.settings.smtp_password)
            smtp.send_message(msg)
        return {"status": "sent", "provider": "smtp"}

    def _send_via_resend(
        self, *, to_email: str, subject: str, text_body: str, html_body: str | None
    ) -> dict[str, Any]:
        payload = json.dumps(
            {
                "from": self.settings.smtp_from_email,
                "to": [to_email],
                "subject": subject,
                "text": text_body,
                "html": html_body or f"<pre>{text_body}</pre>",
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            "https://api.resend.com/emails",
            data=payload,
            method="POST",
            headers={
                "Authorization": f"Bearer {self.settings.resend_api_key.strip()}",
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            if resp.status >= 400:
                raise RuntimeError(f"Resend API error status={resp.status}")
        return {"status": "sent", "provider": "resend"}

    def send_verification_email(self, *, to_email: str, full_name: str, otp_code: str) -> dict[str, Any]:
        base = self.settings.public_base_url.rstrip("/")
        verify_url = (
            f"{base}/api/auth/verify-email?"
            f"email={urllib.parse.quote(to_email)}&code={urllib.parse.quote(otp_code)}"
        )
        subject = "[Framemint] Mã xác thực tài khoản của bạn"
        text_body = (
            f"Xin chào {full_name},\n\n"
            f"Mã OTP xác thực email Framemint của bạn là: {otp_code} (hết hạn sau 15 phút).\n"
            f"Hoặc nhấn vào liên kết xác thực nhanh: {verify_url}\n\n"
            "Nếu bạn không thực hiện đăng ký này, vui lòng bỏ qua email."
        )
        html_body = (
            f"<p>Xin chào <strong>{full_name}</strong>,</p>"
            f"<p>Mã OTP xác thực email <strong>Framemint</strong> của bạn là:</p>"
            f"<h2 style='letter-spacing:4px;color:#5b4ee6'>{otp_code}</h2>"
            f"<p>Mã có hiệu lực trong 15 phút. Bạn cũng có thể bấm nút sau để xác thực nhanh:</p>"
            f"<p><a href='{verify_url}'>Xác thực Email ngay</a></p>"
        )
        res = self.send_email(to_email=to_email, subject=subject, text_body=text_body, html_body=html_body)
        if self.outbox:
            self.outbox[-1]["otp_code"] = otp_code
        return res

    def send_job_completed_email(
        self,
        *,
        to_email: str,
        full_name: str,
        job_id: str,
        filename: str,
        qc_score: float | None = None,
    ) -> dict[str, Any]:
        base = self.settings.public_base_url.rstrip("/")
        score_txt = f"{qc_score:.1f}%" if qc_score is not None else "OK"
        subject = f"[Framemint] Video '{filename}' đã dựng xong"
        text_body = (
            f"Xin chào {full_name},\n\n"
            f"Video '{filename}' (Job {job_id}) đã hoàn tất xử lý (QC: {score_txt}).\n"
            f"Hãy mở Framemint tại {base} để xem trước và tải về máy.\n"
        )
        return self.send_email(to_email=to_email, subject=subject, text_body=text_body)
