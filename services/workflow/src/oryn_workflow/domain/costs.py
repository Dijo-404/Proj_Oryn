"""Integer-only run budget arithmetic."""


def remaining_budget(maximum_microusd: int, reserved_microusd: int, actual_microusd: int) -> int:
    if min(maximum_microusd, reserved_microusd, actual_microusd) < 0:
        raise ValueError("costs cannot be negative")
    return max(0, maximum_microusd - max(reserved_microusd, actual_microusd))


def can_reserve(
    maximum_microusd: int,
    reserved_microusd: int,
    actual_microusd: int,
    requested_microusd: int,
) -> bool:
    if requested_microusd < 0:
        raise ValueError("requested cost cannot be negative")
    return (
        remaining_budget(maximum_microusd, reserved_microusd, actual_microusd) >= requested_microusd
    )
