"""Transactional inbox duplicate guard."""

from .guard import InboxMixin, claim_message

__all__ = ["InboxMixin", "claim_message"]
