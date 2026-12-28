import pytest

from app.services.splits import allocate, calculate_shares


@pytest.mark.parametrize(
    ("total", "weights", "expected"),
    [
        (10000, [1, 1, 1], [3334, 3333, 3333]),
        (1, [1, 1, 1], [1, 0, 0]),
        (100, [3333, 3333, 3334], [33, 33, 34]),
        (999, [0, 1], [0, 999]),
    ],
)
def test_allocate(total, weights, expected):
    assert allocate(total, weights) == expected


def test_allocate_never_loses_a_cent():
    for total in range(1, 200):
        for weights in ([1] * 7, [1, 2, 3], [9999, 1], [2500, 2500, 5000]):
            shares = allocate(total, weights)
            assert sum(shares) == total
            # Nobody is more than one cent away from their exact share
            for share, weight in zip(shares, weights, strict=True):
                assert abs(share - total * weight / sum(weights)) < 1


def test_allocate_needs_some_weight():
    with pytest.raises(ValueError):
        allocate(100, [0, 0])


@pytest.mark.parametrize(
    ("split_type", "values", "expected"),
    [
        ("equal", [None, None], [501, 500]),
        ("percent", [2500, 7500], [250, 751]),
        ("exact", [1, 1000], [1, 1000]),
    ],
)
def test_calculate_shares(split_type, values, expected):
    assert calculate_shares(1001, split_type, values) == expected


@pytest.mark.parametrize(
    ("split_type", "values"),
    [
        ("equal", [1, None]),
        ("percent", [5000, 4999]),
        ("percent", [10000, None]),
        ("exact", [500, 500]),
        ("exact", [1001, None]),
    ],
)
def test_calculate_shares_refuses(split_type, values):
    with pytest.raises(ValueError):
        calculate_shares(1001, split_type, values)
