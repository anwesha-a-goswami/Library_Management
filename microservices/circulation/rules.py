from datetime import datetime, timezone
from decimal import Decimal


def calculate_fine(due_on: datetime, returned_on: datetime,
                   fine_per_day: Decimal) -> tuple[int, Decimal]:
    if due_on.tzinfo is None:
        due_on = due_on.replace(tzinfo=timezone.utc)
    if returned_on.tzinfo is None:
        returned_on = returned_on.replace(tzinfo=timezone.utc)
    late_days = max(0, (returned_on.date() - due_on.date()).days)
    amount = (Decimal(late_days) * fine_per_day).quantize(Decimal("0.01"))
    return late_days, amount
