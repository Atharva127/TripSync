def allocate(total_cents: int, weights: list[int]) -> list[int]:
    """Split total_cents in proportion to weights without losing a cent."""
    weight_sum = sum(weights)
    if weight_sum <= 0:
        raise ValueError("weights must add up to more than zero")
    # Round every share down first
    shares = [total_cents * w // weight_sum for w in weights]
    leftover = total_cents - sum(shares)
    # Give leftover cents to whoever lost the most to rounding
    order = sorted(
        range(len(weights)),
        key=lambda i: (-(total_cents * weights[i] % weight_sum), i),
    )
    for i in order[:leftover]:
        shares[i] += 1
    return shares


def calculate_shares(
    total_cents: int, split_type: str, values: list[int | None]
) -> list[int]:
    """Turn what the client sent into one share per person, adding up to the total.

    values holds cents for "exact", basis points (100 = 1%) for "percent", and only
    None for "equal". Raises ValueError with a message for the user.
    """
    if split_type == "equal":
        if any(value is not None for value in values):
            raise ValueError("Leave out value when the split is equal.")
        return allocate(total_cents, [1] * len(values))

    if any(value is None for value in values):
        raise ValueError("Everyone in the split needs a value.")

    if split_type == "percent":
        if sum(values) != 10_000:
            raise ValueError("Percentages must add up to 10000 (100%).")
        return allocate(total_cents, values)

    if sum(values) != total_cents:
        raise ValueError("Exact amounts must add up to the total.")
    return values
