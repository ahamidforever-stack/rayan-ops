import logging
from dataclasses import dataclass, field
from typing import Protocol

import httpx

from ..config import Config
from ..models import Message

log = logging.getLogger("rayan.email")


class ProviderError(Exception):
    pass


class EmailProvider(Protocol):
    def send(self, message: Message) -> str: ...


class ConsoleProvider:
    """Default in development: prints instead of sending."""

    def send(self, message: Message) -> str:
        log.info("EMAIL to=%s subject=%s", message.to_addresses, message.subject)
        return f"console-{message.id}"


@dataclass
class MemoryProvider:
    """Used by tests: records what would have been sent."""

    sent: list[Message] = field(default_factory=list)
    fail_next: int = 0

    def send(self, message: Message) -> str:
        if self.fail_next > 0:
            self.fail_next -= 1
            raise ProviderError("simulated provider failure")
        self.sent.append(message)
        return f"memory-{message.id}"


class PostmarkProvider:
    def __init__(self, token: str):
        self.token = token

    def send(self, message: Message) -> str:
        resp = httpx.post(
            "https://api.postmarkapp.com/email",
            headers={"X-Postmark-Server-Token": self.token, "Accept": "application/json"},
            json={
                "From": message.from_address,
                "To": ",".join(message.to_addresses),
                "Subject": message.subject,
                "TextBody": message.body,
                "MessageStream": "outbound",
                **(
                    {
                        "Attachments": [
                            {"Name": a["name"], "Content": a["data_b64"], "ContentType": a["type"]}
                            for a in message.attachments
                        ]
                    }
                    if message.attachments
                    else {}
                ),
            },
            timeout=20,
        )
        if resp.status_code >= 300:
            raise ProviderError(f"postmark {resp.status_code}: {resp.text[:200]}")
        return resp.json().get("MessageID", "")


class SMSDisabled(Exception):
    pass


def get_provider(config: Config) -> EmailProvider:
    if config.email_provider == "memory":
        return MemoryProvider()
    if config.email_provider == "postmark":
        if not config.is_production:
            raise ProviderError("real email providers are disabled outside production")
        if not config.postmark_token:
            raise ProviderError("POSTMARK_TOKEN is not set")
        return PostmarkProvider(config.postmark_token)
    return ConsoleProvider()
