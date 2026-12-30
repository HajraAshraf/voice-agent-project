"""The store's rules for cancelling and returning orders, in one place.

These follow the sample policies in app/knowledge/samples/ (payments and cancellations,
returns and refunds). They are plain functions of an order and a date, so they are easy to
test, and the backend checks them itself: the language model can ask for a change, but
never decide whether it is allowed. A refusal comes back as a sentence the agent can say.
"""

import re
from datetime import date, timedelta

from app.models import ItemCategory, Order, OrderStatus, PaymentMethod

# Days after delivery an item can be sent back, by the strictest item in the order.
RETURN_DAYS = {
    ItemCategory.ELECTRONICS: 10,
    ItemCategory.GENERAL: 30,
}
# Return pickup is free once a month, then costs this much, taken from the refund.
PICKUP_CHARGE_PAISE = 49 * 100

# When a refund reaches the customer, as words that finish "The refund reaches you …".
REFUND_TIME = {
    PaymentMethod.CARD: "in five to seven business days",
    PaymentMethod.UPI: "in five to seven business days",
    PaymentMethod.WALLET: "instantly",
}
METHOD_WORDS = {
    PaymentMethod.CARD: "your card",
    PaymentMethod.UPI: "your UPI account",
    PaymentMethod.WALLET: "your Meridian Wallet",
    PaymentMethod.COD: "your Meridian Wallet",
}


def spoken_number(order_number: str) -> str:
    """Order numbers are read digit by digit: "4 5 1 7 9 2"."""
    return " ".join(order_number)


def rupees(paise: int) -> str:
    return f"{paise // 100:,} rupees"


def cancel_blocker(order: Order) -> str | None:
    """Why this order can't be cancelled, or None if it can."""
    if order.status is OrderStatus.CANCELLED:
        return "This order is already cancelled."
    if order.status is OrderStatus.RETURN_REQUESTED:
        return "A return is already in progress for this order."
    if order.status is OrderStatus.DELIVERED:
        return (
            "This order has been delivered, so it can't be cancelled. "
            "It may be possible to return it instead."
        )
    if order.status is not OrderStatus.PLACED:
        return (
            "This order has already shipped, so it can't be cancelled. The customer can "
            "refuse it at the door, or return it after delivery under the returns policy."
        )
    return None


def return_deadline(order: Order) -> date | None:
    """The last day this order can be returned on, or None if it can't be returned at all
    (not delivered, or it has an item that can't be returned by phone)."""
    if order.status is not OrderStatus.DELIVERED or order.delivered_at is None:
        return None
    categories = {item.category for item in order.items}
    if not categories or not categories <= RETURN_DAYS.keys():
        return None
    days = min(RETURN_DAYS[category] for category in categories)
    return order.delivered_at.date() + timedelta(days=days)


def return_blocker(order: Order, today: date) -> str | None:
    """Why this order can't be returned today, or None if it can."""
    if order.status is OrderStatus.RETURN_REQUESTED:
        return "A return is already in progress for this order."
    if order.status is OrderStatus.CANCELLED:
        return "This order was cancelled, so there is nothing to return."
    if order.status is not OrderStatus.DELIVERED or order.delivered_at is None:
        return "This order hasn't been delivered yet, so it can't be returned."
    categories = {item.category for item in order.items}
    if ItemCategory.NON_RETURNABLE in categories:
        return (
            "This order has an item that can't be returned unless it arrived damaged or "
            "faulty. Damaged or faulty items are reported from My Orders, with a photo."
        )
    if ItemCategory.LARGE_APPLIANCE in categories:
        return (
            "Large appliances can only be returned within seven days if they arrived "
            "damaged or faulty, and that is reported from My Orders, with a photo."
        )
    deadline = return_deadline(order)
    assert deadline is not None  # delivered, and every category has a window
    if today > deadline:
        days = (deadline - order.delivered_at.date()).days
        return (
            f"The return window for this order was {days} days from delivery, and it "
            f"closed on {deadline.isoformat()}, so it can't be returned now."
        )
    return None


def cancel_refund(order: Order) -> int:
    """Paise to refund when this order is cancelled. Nothing was paid on cash on delivery."""
    return 0 if order.payment_method is PaymentMethod.COD else order.total_paise


def return_refund(order: Order, returns_this_month: int) -> int:
    """Paise to refund when this order is returned, less the pickup charge after the
    first free return of the month."""
    charge = PICKUP_CHARGE_PAISE if returns_this_month >= 1 else 0
    return max(order.total_paise - charge, 0)


def refund_words(paise: int, method: PaymentMethod) -> str:
    """How the refund is described to the customer."""
    if paise == 0:
        return "There is nothing to refund, because it was cash on delivery."
    return f"{rupees(paise)} will be refunded to {METHOD_WORDS[method]}"


# A clear yes, and nothing that takes it back or changes what was read out.
YES_WORDS = {
    "yes", "yeah", "yep", "yup", "yah", "ya", "sure", "ok", "okay", "confirm", "confirmed",
    "correct", "right", "absolutely", "definitely", "please", "haan", "han", "ji", "proceed",
}  # fmt: skip
YES_PHRASES = ("go ahead", "do it", "that's right", "thats right", "sounds good")
NOT_YES_WORDS = {
    "no", "nope", "not", "don't", "dont", "wait", "stop", "hold", "nahi", "mat", "but",
    "actually", "instead", "other", "another", "different", "wrong", "later", "maybe",
    "change", "which", "what", "why", "how",
}  # fmt: skip


def is_clear_yes(words: str | None) -> bool:
    """Whether the customer's reply, as speech-to-text heard it, plainly agrees to what was
    read back. Anything unsure, mixed or changed counts as no: the agent can always ask
    again, but it can't take back a refund."""
    if not words:
        return False
    text = words.lower().replace("’", "'")
    tokens = set(re.findall(r"[a-z']+", text))
    if tokens & NOT_YES_WORDS or "?" in text:
        return False
    return bool(tokens & YES_WORDS) or any(phrase in text for phrase in YES_PHRASES)
