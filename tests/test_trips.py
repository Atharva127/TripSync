import pytest

from tests.factories import make_expense, make_split

TRIPS = "/api/v1/trips"
GOA = {
    "name": "New year",
    "destination": "Goa, India",
    "start_date": "2027-01-01",
    "end_date": "2027-01-05",
    "timezone": "Asia/Kolkata",
    "currency": "INR",
}


def names(response) -> list[str]:
    assert response.status_code == 200, response.text
    return [trip["name"] for trip in response.json()]


def test_creator_becomes_the_owner(world):
    trip = world.as_outsider.post(TRIPS, json=GOA)
    assert trip.status_code == 201
    assert trip.json()["version"] == 1
    members = world.as_outsider.get(f"{TRIPS}/{trip.json()['id']}/members").json()
    assert [(m["email"], m["role"]) for m in members] == [
        ("outsider@example.com", "owner")
    ]


@pytest.mark.parametrize(
    "change",
    [
        {"end_date": "2026-12-31"},
        {"timezone": "Mars/Base"},
        {"currency": "rupees"},
        {"name": ""},
        {"start_date": "0001-01-01"},
    ],
)
def test_invalid_trips_are_refused(world, change):
    assert world.as_owner.post(TRIPS, json=GOA | change).status_code == 422


def test_list_shows_only_own_trips(world):
    world.as_outsider.post(TRIPS, json=GOA)
    assert names(world.as_outsider.get(TRIPS)) == ["New year"]
    assert names(world.as_member.get(TRIPS)) == [world.trip.name]


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({}, ["Jan", "March", "May"]),
        ({"from_date": "2027-03-05"}, ["March", "May"]),
        ({"to_date": "2027-03-01"}, ["Jan", "March"]),
        ({"from_date": "2027-02-01", "to_date": "2027-02-20"}, []),
        ({"destination": "goa"}, ["Jan"]),
        ({"destination": "100%"}, ["May"]),
        ({"destination": "%"}, ["May"]),
        ({"limit": 2}, ["Jan", "March"]),
        ({"limit": 2, "offset": 2}, ["May"]),
    ],
)
def test_filters_and_pages(world, params, expected):
    for name, month, destination in (
        ("May", "05", "100% Paris"),
        ("Jan", "01", "Goa"),
        ("March", "03", "Rome"),
    ):
        dates = {"start_date": f"2027-{month}-01", "end_date": f"2027-{month}-05"}
        body = GOA | dates | {"name": name, "destination": destination}
        world.as_outsider.post(TRIPS, json=body)
    assert names(world.as_outsider.get(TRIPS, params=params)) == expected


@pytest.mark.parametrize("params", [{"limit": 101}, {"limit": 0}, {"offset": -1}])
def test_page_limits(world, params):
    assert world.as_owner.get(TRIPS, params=params).status_code == 422


def test_update_changes_only_what_was_sent(world):
    before = world.as_owner.get(world.url).json()
    response = world.as_owner.patch(world.url, json={"version": 1, "name": "Beach"})
    assert response.status_code == 200
    assert response.json() == before | {"name": "Beach", "version": 2}


def test_stale_version_is_refused(world):
    world.as_owner.patch(world.url, json={"version": 1, "name": "First"})
    response = world.as_owner.patch(world.url, json={"version": 1, "name": "Second"})
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "VERSION_CONFLICT"
    assert world.as_owner.get(world.url).json()["name"] == "First"


@pytest.mark.parametrize(
    "change",
    [
        {"name": None},
        {"currency": "USD"},
        {"end_date": "2026-01-01"},  # before the existing start date
    ],
)
def test_invalid_updates_are_refused(world, change):
    response = world.as_owner.patch(world.url, json={"version": 1} | change)
    assert response.status_code == 422


def test_delete_trip_with_expenses(db, world):
    make_split(db, make_expense(db, world.trip, world.member), world.owner)
    assert world.as_owner.delete(world.url).status_code == 204
    assert world.as_owner.get(world.url).status_code == 404


@pytest.mark.parametrize("involvement", ["payer", "sharer"])
def test_member_with_expenses_cannot_be_removed(db, world, involvement):
    payer = world.member if involvement == "payer" else world.owner
    make_split(db, make_expense(db, world.trip, payer), world.member)
    response = world.as_owner.delete(f"{world.url}/members/{world.member.id}")
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "MEMBER_HAS_EXPENSES"


def test_removed_member_loses_access(world):
    world.as_owner.delete(f"{world.url}/members/{world.member.id}")
    assert world.as_member.get(world.url).status_code == 404


def test_removing_someone_who_is_not_a_member(world):
    response = world.as_owner.delete(f"{world.url}/members/{world.outsider.id}")
    assert response.status_code == 404
