from datetime import datetime, timezone
from decimal import Decimal

from microservices.circulation.rules import calculate_fine


def test_fine_uses_overdue_calendar_days_and_fixed_return_time():
    due_on = datetime(2026, 5, 1, 23, 30, tzinfo=timezone.utc)
    returned_on = datetime(2026, 5, 4, 0, 15, tzinfo=timezone.utc)

    late_days, amount = calculate_fine(due_on, returned_on, Decimal("5.00"))

    assert late_days == 3
    assert amount == Decimal("15.00")


def test_fine_is_zero_when_returned_on_the_due_date():
    due_on = datetime(2026, 5, 1, 23, 30, tzinfo=timezone.utc)
    returned_on = datetime(2026, 5, 1, 8, 0, tzinfo=timezone.utc)

    late_days, amount = calculate_fine(due_on, returned_on, Decimal("5.00"))

    assert late_days == 0
    assert amount == Decimal("0.00")


def test_fine_treats_naive_datetimes_as_utc():
    due_on = datetime(2026, 5, 1)
    returned_on = datetime(2026, 5, 2)

    late_days, amount = calculate_fine(due_on, returned_on, Decimal("2.50"))

    assert late_days == 1
    assert amount == Decimal("2.50")
