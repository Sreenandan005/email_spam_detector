"""
gmail_fetch.py
Handles all Gmail API interactions:
- Fetch last 50 emails from inbox
- Parse sender, subject, body, date
- Clean HTML content
"""

import base64
import logging
import re
from datetime import datetime
from email import message_from_bytes
from html.parser import HTMLParser

from googleapiclient.discovery import build

logger = logging.getLogger(__name__)


# ─── HTML Stripper ────────────────────────────────────────────────────────────
class _HTMLStripper(HTMLParser):
    """Simple HTML tag stripper."""

    def __init__(self):
        super().__init__()
        self.reset()
        self.fed = []

    def handle_data(self, d):
        self.fed.append(d)

    def get_data(self):
        return " ".join(self.fed)


def strip_html(html: str) -> str:
    """Remove HTML tags and return plain text."""
    s = _HTMLStripper()
    try:
        s.feed(html)
        text = s.get_data()
        # Collapse whitespace
        text = re.sub(r"\s+", " ", text).strip()
        return text
    except Exception:
        return re.sub(r"<[^>]+>", " ", html)


# ─── Email Parser ─────────────────────────────────────────────────────────────
def _decode_payload(payload_part) -> str:
    """Decode a base64url-encoded email body part."""
    data = payload_part.get("body", {}).get("data", "")
    if not data:
        return ""
    try:
        decoded = base64.urlsafe_b64decode(data + "==").decode("utf-8", errors="replace")
        return decoded
    except Exception as e:
        logger.warning(f"Payload decode error: {e}")
        return ""


def _extract_body(payload: dict) -> str:
    """
    Recursively extract text body from an email payload.
    Prefers text/plain over text/html.
    """
    mime_type = payload.get("mimeType", "")

    # Direct text content
    if mime_type == "text/plain":
        return _decode_payload(payload)

    if mime_type == "text/html":
        html = _decode_payload(payload)
        return strip_html(html)

    # Multipart — recurse through parts
    if mime_type.startswith("multipart/"):
        parts = payload.get("parts", [])
        # Try plain text first
        for part in parts:
            if part.get("mimeType") == "text/plain":
                text = _decode_payload(part)
                if text.strip():
                    return text
        # Fallback to HTML
        for part in parts:
            if part.get("mimeType") == "text/html":
                html = _decode_payload(part)
                return strip_html(html)
        # Recurse deeper
        for part in parts:
            text = _extract_body(part)
            if text.strip():
                return text

    return ""


def _parse_header(headers: list, name: str) -> str:
    """Extract a header value by name (case-insensitive)."""
    for h in headers:
        if h.get("name", "").lower() == name.lower():
            return h.get("value", "")
    return ""


def _format_date(raw_date: str) -> str:
    """Attempt to parse and reformat the Date header."""
    if not raw_date:
        return ""
    # Try common email date formats
    formats = [
        "%a, %d %b %Y %H:%M:%S %z",
        "%a, %d %b %Y %H:%M:%S %Z",
        "%d %b %Y %H:%M:%S %z",
        "%a, %d %b %Y %H:%M:%S",
    ]
    for fmt in formats:
        try:
            dt = datetime.strptime(raw_date[:31].strip(), fmt)
            return dt.strftime("%b %d, %Y %H:%M")
        except ValueError:
            continue
    # Return raw if parsing fails
    return raw_date[:30]


# ─── Main Fetch Function ──────────────────────────────────────────────────────
def fetch_emails(credentials, max_results: int = 50) -> list[dict]:
    """
    Fetch the last `max_results` emails from the authenticated user's inbox.

    Args:
        credentials: Google OAuth2 Credentials object
        max_results: Number of emails to fetch (default 50)

    Returns:
        List of dicts with keys: id, sender, subject, body, date, snippet
    """
    service = build("gmail", "v1", credentials=credentials)
    emails = []

    try:
        # Step 1: List message IDs
        result = (
            service.users()
            .messages()
            .list(userId="me", maxResults=max_results, labelIds=["INBOX"])
            .execute()
        )

        messages = result.get("messages", [])
        if not messages:
            logger.info("No messages found in inbox.")
            return []

        logger.info(f"Fetching {len(messages)} emails...")

        # Step 2: Fetch each message in full
        for msg_meta in messages:
            try:
                msg = (
                    service.users()
                    .messages()
                    .get(userId="me", id=msg_meta["id"], format="full")
                    .execute()
                )

                payload = msg.get("payload", {})
                headers = payload.get("headers", [])

                sender = _parse_header(headers, "From")
                subject = _parse_header(headers, "Subject") or "(No Subject)"
                date_raw = _parse_header(headers, "Date")
                date = _format_date(date_raw)
                snippet = msg.get("snippet", "")

                # Extract body text
                body = _extract_body(payload)
                if not body.strip():
                    body = snippet  # Fallback to snippet

                # Truncate very long bodies for ML performance
                body_truncated = body[:2000] if len(body) > 2000 else body

                emails.append({
                    "id": msg_meta["id"],
                    "sender": sender,
                    "subject": subject,
                    "body": body_truncated,
                    "snippet": snippet[:200],
                    "date": date,
                })

            except Exception as e:
                logger.warning(f"Skipping message {msg_meta['id']}: {e}")
                continue

    except Exception as e:
        logger.error(f"Gmail API error: {e}")
        raise

    logger.info(f"Successfully fetched {len(emails)} emails.")
    return emails
