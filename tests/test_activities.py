import pytest

from tests.factories import make_activity


def body(start: str, end: str, **extra) -> dict:
    """Times on 1 January 2027, UTC, such as "10:00"."""
    return {
        "title": "Museum",
        "starts_at": f"2027-01-01T{start}:00Z",
        "ends_at": f"2027-01-01T{end}:00Z",
    } | extra


@pytest.fixture
def url(world) -> str:
    return f"{world.url}/activities"


@pytest.fixture
def existing(db, world) -> str:
    """The ID of an activity from 10:00 to 12:00."""
    return str(make_activity(db, world.trip, world.owner, 10, 12).id)


@pytest.mark.parametrize(
    ("start", "end"),
    [("11:00", "13:00"), ("09:00", "11:00"), ("10:30", "11:00"), ("09:00", "13:00")],
)
def test_overlap_lists_the_conflicts(world, url, existing, start, end):
    response = world.as_member.post(url, json=body(start, end))
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "ACTIVITY_OVERLAP"
    assert detail["details"] == {"conflicts": [existing]}


@pytest.mark.parametrize(
    "allowed",
    [
        body("12:00", "13:00"),
        body("09:00", "10:00"),
        body("11:00", "13:00", allow_overlap=True),
    ],
    ids=["straight after", "straight before", "overlap requested"],
)
def test_allowed_times(world, url, existing, allowed):
    assert world.as_member.post(url, json=allowed).status_code == 201


@pytest.mark.parametrize(
    "bad",
    [
        body("12:00", "10:00"),
        body("10:00", "10:00"),
        body("10:00", "12:00") | {"starts_at": "2027-01-01T10:00:00"},  # no timezone
        body("10:00", "12:00") | {"starts_at": "0001-01-01T00:00:00+14:00"},
    ],
)
def test_invalid_times_are_refused(world, url, bad):
    assert world.as_member.post(url, json=bad).status_code == 422


def test_edit_does_not_conflict_with_itself(world, url, existing):
    response = world.as_member.patch(
        f"{url}/{existing}", json={"version": 1, "ends_at": "2027-01-01T12:30:00Z"}
    )
    assert response.status_code == 200
    assert response.json()["version"] == 2


@pytest.mark.parametrize(
    ("start", "allow_overlap", "change"),
    [
        (13, False, {"starts_at": "2027-01-01T11:00:00Z"}),
        (11, True, {"allow_overlap": False}),
    ],
    ids=["moved", "no longer allowed"],
)
def test_edit_into_an_overlap(db, world, url, existing, start, allow_overlap, change):
    other = make_activity(
        db, world.trip, world.owner, start, 14, allow_overlap=allow_overlap
    )
    response = world.as_member.patch(f"{url}/{other.id}", json={"version": 1} | change)
    assert response.status_code == 409
    assert response.json()["detail"]["details"] == {"conflicts": [existing]}


def test_stale_version_is_refused(world, url, existing):
    first = world.as_member.patch(
        f"{url}/{existing}", json={"version": 1, "title": "A"}
    )
    second = world.as_owner.patch(
        f"{url}/{existing}", json={"version": 1, "title": "B"}
    )
    assert (first.status_code, second.status_code) == (200, 409)
    assert second.json()["detail"]["code"] == "VERSION_CONFLICT"


def test_day_filter_uses_the_trip_timezone(world, url):
    """The trip is in India, 5:30 ahead of UTC, so its day starts at 18:30 UTC."""
    for start, end in (("18:00", "18:30"), ("18:30", "19:00")):
        world.as_member.post(url, json=body(start, end, title=start))

    def titles(day: str) -> list[str]:
        response = world.as_member.get(url, params={"day": day})
        return [activity["title"] for activity in response.json()]

    assert titles("2027-01-01") == ["18:00"]
    assert titles("2027-01-02") == ["18:30"]


def test_day_filter_with_a_timezone_name_postgresql_does_not_know(world, url, existing):
    world.as_owner.patch(world.url, json={"version": 1, "timezone": "Asia/Calcutta"})
    response = world.as_member.get(url, params={"day": "2027-01-01"})
    assert [activity["id"] for activity in response.json()] == [existing]
