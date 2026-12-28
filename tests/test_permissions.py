"""Every trip endpoint, called by each kind of person."""

from uuid import uuid4

import pytest

from tests.factories import (
    error_of,
    make_activity,
    make_expense,
    make_invitation,
)

ACTIVITY = {
    "title": "Walk",
    "starts_at": "2027-01-02T08:00:00Z",
    "ends_at": "2027-01-02T09:00:00Z",
}


def expense_body(world) -> dict:
    return {
        "description": "Taxi",
        "amount_cents": 500,
        "paid_by": str(world.owner.id),
        "spent_on": "2027-01-02",
        "split_type": "equal",
        "splits": [{"user_id": str(world.owner.id)}],
    }


# method, path, body, expected status for owner, member and outsider.
# The expense was paid by the owner, so the member may not change it.
CASES = [
    ("GET", "", None, 200, 200, 404),
    ("PATCH", "", {"version": 1, "name": "New"}, 200, 403, 404),
    ("DELETE", "", None, 204, 403, 404),
    ("GET", "/summary", None, 200, 200, 404),
    ("GET", "/members", None, 200, 200, 404),
    ("DELETE", "/members/{member}", None, 204, 204, 404),
    ("DELETE", "/members/{owner}", None, 409, 403, 404),
    ("POST", "/invitations", {"email": "new@example.com"}, 201, 403, 404),
    ("POST", "/invitations/{invite}/resend", None, 200, 403, 404),
    ("GET", "/activities", None, 200, 200, 404),
    ("POST", "/activities", ACTIVITY, 201, 201, 404),
    ("PATCH", "/activities/{activity}", {"version": 1, "title": "A"}, 200, 200, 404),
    ("DELETE", "/activities/{activity}", None, 204, 204, 404),
    ("GET", "/expenses", None, 200, 200, 404),
    ("POST", "/expenses", expense_body, 201, 201, 404),
    (
        "PATCH",
        "/expenses/{expense}",
        {"version": 1, "description": "D"},
        200,
        403,
        404,
    ),
    ("DELETE", "/expenses/{expense}", None, 204, 403, 404),
    ("GET", "/balances", None, 200, 200, 404),
]


@pytest.mark.parametrize("person", ["owner", "member", "outsider", "nobody"])
@pytest.mark.parametrize(
    ("method", "path", "body", "owner", "member", "outsider"),
    CASES,
    ids=[f"{case[0]} {case[1] or '/'}" for case in CASES],
)
def test_access(db, client, world, person, method, path, body, owner, member, outsider):
    path = path.format(
        owner=world.owner.id,
        member=world.member.id,
        activity=make_activity(db, world.trip, world.owner, 10, 12).id,
        expense=make_expense(db, world.trip, world.owner).id,
        invite=make_invitation(db, world.trip, world.owner).id,
    )
    if callable(body):
        body = body(world)
    caller, expected = {
        "owner": (world.as_owner, owner),
        "member": (world.as_member, member),
        "outsider": (world.as_outsider, outsider),
        "nobody": (client, 401),
    }[person]

    response = caller.request(method, world.url + path, json=body)

    assert response.status_code == expected, response.text


def test_outsider_cannot_tell_real_trips_from_missing_ones(world):
    real = world.as_outsider.get(world.url)
    missing = world.as_outsider.get(f"/api/v1/trips/{uuid4()}")
    assert real.status_code == missing.status_code == 404
    assert error_of(real) == error_of(missing)


@pytest.mark.parametrize("kind", ["activities", "expenses"])
@pytest.mark.parametrize("method", ["PATCH", "DELETE"])
def test_items_cannot_be_reached_through_another_trip(db, world, kind, method):
    """The outsider owns a trip, and uses its URL with IDs from this one."""
    make = make_activity if kind == "activities" else make_expense
    args = (10, 12) if kind == "activities" else ()
    item = make(db, world.trip, world.owner, *args)
    own_trip = world.as_outsider.post(
        "/api/v1/trips",
        json={
            "name": "Mine",
            "start_date": "2027-01-01",
            "end_date": "2027-01-02",
            "timezone": "UTC",
            "currency": "USD",
        },
    ).json()
    response = world.as_outsider.request(
        method,
        f"/api/v1/trips/{own_trip['id']}/{kind}/{item.id}",
        json={"version": 1} if method == "PATCH" else None,
    )
    assert response.status_code == 404
