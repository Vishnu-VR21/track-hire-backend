
import logging

import resend
from django.conf import settings


logger = logging.getLogger(__name__)


def send_email(to_email, subject, html_content, text_content=None):
    """
    Send a transactional email using Resend.

    Returns the Resend response on success.
    Returns None if email delivery fails.
    """

    if not settings.RESEND_API_KEY:
        logger.error("Resend API key is not configured.")
        return None

    if not to_email or not subject or not html_content:
        logger.error("Email recipient, subject, and HTML content are required.")
        return None

    resend.api_key = settings.RESEND_API_KEY

    email_data = {
        "from": settings.DEFAULT_FROM_EMAIL,
        "to": [to_email],
        "subject": subject,
        "html": html_content,
    }

    if text_content:
        email_data["text"] = text_content

    try:
        response = resend.Emails.send(email_data)

        logger.info(
            "Email successfully submitted to Resend. Recipient: %s",
            to_email,
        )

        return response

    except Exception:
        logger.exception(
            "Failed to send email through Resend. Recipient: %s",
            to_email,
        )
        return None
