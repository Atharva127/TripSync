import pytest
from sqlalchemy import func, select

from app.models import Expense, ExpenseSplit
from tests.factories import make_expense, make_split, make_trip


@pytest.fixture
def url(world) -> str:
    return f"{world.url}/expenses"


@pytest.fixture
def body(world):
    """Build a request: 100.01 paid by the member, split equally with the owner."""

    def _body(split_type="equal", values=(None, None), **changes) -> dict:
        people = (world.owner, world.member)
        return {
            "description": "Dinner",
            "amount_cents": 10001,
            "paid_by": str(world.member.id),
            "spent_on": "2027-01-01",
            "split_type": split_type,
            "splits": [
                {"user_id": str(person.id), "value": value}
                for person, value in zip(people, values, strict=True)
            ],
        } | changes

    return _body


def shares(expense: dict, *people) -> list[int]:
    by_user = {split["user_id"]: split["share_cents"] for split in expense["splits"]}
    return [by_user[str(person.id)] for person in people]


def balances(world) -> dict[str, tuple[int, int, int]]:
    rows = world.as_member.get(f"{world.url}/balances").json()
    return {
        row["user_id"]: (row["paid_cents"], row["share_cents"], row["balance_cents"])
        for row in rows
    }


@pytest.mark.parametrize(
    ("split_type", "values", "expected"),
    [
        ("equal", (None, None), [5001, 5000]),
        ("percent", (2500, 7500), [2500, 7501]),
        ("exact", (1, 10000), [1, 10000]),
    ],
)
def test_split_types(world, url, body, split_type, values, expected):
    response = world.as_member.post(url, json=body(split_type, values))
    assert response.status_code == 201, response.text
    assert shares(response.json(), world.owner, world.member) == expected


@pytest.mark.parametrize(
    ("split_type", "values", "changes"),
    [
        ("exact", (1, 1), {}),
        ("percent", (1, 1), {}),
        ("equal", (None, None), {"amount_cents": 0}),
        ("equal", (None, None), {"amount_cents": 10**30}),
        ("equal", (None, None), {"splits": []}),
    ],
)
def test_bad_totals_are_refused(world, url, body, split_type, values, changes):
    response = world.as_member.post(url, json=body(split_type, values, **changes))
    assert response.status_code == 422


def test_same_person_twice_is_refused(world, url, body):
    twice = [{"user_id": str(world.owner.id)}] * 2
    assert world.as_member.post(url, json=body(splits=twice)).status_code == 422


def test_non_member_in_a_split_saves_nothing(db, world, url, body):
    splits = [{"user_id": str(world.owner.id)}, {"user_id": str(world.outsider.id)}]
    response = world.as_member.post(url, json=body(splits=splits))
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "NOT_A_MEMBER"
    for model in (Expense, ExpenseSplit):
        assert db.scalar(select(func.count()).select_from(model)) == 0


def test_non_member_as_payer(world, url, body):
    response = world.as_member.post(url, json=body(paid_by=str(world.outsider.id)))
    assert response.status_code == 422


def test_payer_can_edit_and_delete(world, url, body):
    expense = world.as_member.post(url, json=body()).json()
    item = f"{url}/{expense['id']}"
    edited = world.as_member.patch(item, json={"version": 1, "description": "Lunch"})
    assert edited.json() == expense | {"description": "Lunch", "version": 2}
    assert world.as_member.delete(item).status_code == 204
    assert world.as_member.get(url).json() == []


def test_changing_the_split_replaces_shares_and_raises_the_version(world, url, body):
    expense = world.as_member.post(url, json=body("exact", (1, 10000))).json()
    new_split = {
        key: value
        for key, value in body("exact", (10000, 1)).items()
        if key in ("amount_cents", "split_type", "splits")
    }
    # Only the splits differ, which are rows in another table
    first = world.as_member.patch(
        f"{url}/{expense['id']}", json={"version": 1} | new_split
    )
    assert first.status_code == 200
    assert shares(first.json(), world.owner, world.member) == [10000, 1]
    assert first.json()["version"] == 2

    second = world.as_owner.patch(
        f"{url}/{expense['id']}", json={"version": 1} | new_split
    )
    assert second.status_code == 409


def test_removing_someone_from_a_split(world, url, body):
    expense = world.as_member.post(url, json=body()).json()
    response = world.as_member.patch(
        f"{url}/{expense['id']}",
        json={
            "version": 1,
            "amount_cents": 700,
            "split_type": "equal",
            "splits": [{"user_id": str(world.owner.id)}],
        },
    )
    assert response.json()["splits"] == [
        {"user_id": str(world.owner.id), "share_cents": 700}
    ]


def test_amount_cannot_change_without_the_split(world, url, body):
    expense = world.as_member.post(url, json=body()).json()
    response = world.as_member.patch(
        f"{url}/{expense['id']}", json={"version": 1, "amount_cents": 5}
    )
    assert response.status_code == 422


def test_filters(world, url, body):
    world.as_member.post(url, json=body(description="A"))
    world.as_member.post(url, json=body(description="B", spent_on="2027-01-02"))
    world.as_member.post(url, json=body(description="C", paid_by=str(world.owner.id)))

    def found(**params) -> list[str]:
        response = world.as_member.get(url, params=params)
        return sorted(expense["description"] for expense in response.json())

    assert found() == ["A", "B", "C"]
    assert found(spent_on="2027-01-02") == ["B"]
    assert found(paid_by=str(world.owner.id)) == ["C"]
    assert found(limit=1, offset=2) == ["B"]


def test_balances(world, url, body):
    owner, member = str(world.owner.id), str(world.member.id)
    assert balances(world) == {owner: (0, 0, 0), member: (0, 0, 0)}

    world.as_member.post(url, json=body())  # owner 5001, member 5000
    world.as_member.post(url, json=body("exact", (1, 10000)))
    world.as_member.post(url, json=body("percent", (0, 10000), paid_by=owner))

    assert balances(world) == {
        owner: (10001, 5002, 4999),
        member: (20002, 25001, -4999),
    }
    assert sum(balance for _, _, balance in balances(world).values()) == 0


def test_balances_ignore_other_trips(db, world, url, body):
    other_trip = make_trip(db, world.owner)
    make_split(db, make_expense(db, other_trip, world.owner), world.owner)
    assert set(balances(world).values()) == {(0, 0, 0)}
