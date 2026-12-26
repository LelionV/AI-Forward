"""Email backend that uses the SMTP server saved in the management portal.

Every email the site sends goes through here, including password resets and
employee invitations. With no server saved, the server's own settings apply.
"""
from email.utils import formataddr

from django.conf import settings
from django.core.mail import get_connection
from django.core.mail.backends.base import BaseEmailBackend

SMTP = "django.core.mail.backends.smtp.EmailBackend"


class PortalEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        from .models import NotificationConfig

        config = NotificationConfig.load()
        if not config.smtp_host:
            fallback = get_connection(settings.EMAIL_FALLBACK_BACKEND, fail_silently=self.fail_silently)
            return fallback.send_messages(email_messages)

        for message in email_messages:
            if config.from_email and message.from_email == settings.DEFAULT_FROM_EMAIL:
                message.from_email = formataddr((config.from_name, config.from_email))
        connection = get_connection(
            SMTP, fail_silently=self.fail_silently, host=config.smtp_host, port=config.smtp_port,
            username=config.username, password=config.password,
            use_tls=config.security == config.Security.TLS, use_ssl=config.security == config.Security.SSL,
            timeout=15,
        )
        return connection.send_messages(email_messages)
