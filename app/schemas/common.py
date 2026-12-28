"""Field types shared by several schemas.

Each limit stops input that is valid JSON but that PostgreSQL or Python cannot store,
which would otherwise surface as a 500.
"""

from datetime import UTC, date, datetime
from typing import Annotated

from pydantic import AwareDatetime, Field, StringConstraints

# PostgreSQL text cannot hold the null character
ShortText = Annotated[
    str, StringConstraints(min_length=1, max_length=200, pattern=r"^[^\x00]*$")
]

# Converting between timezones near year 1 or 9999 overflows
Day = Annotated[date, Field(ge=date(1970, 1, 1), lt=date(2200, 1, 1))]
Moment = Annotated[
    AwareDatetime,
    Field(ge=datetime(1970, 1, 1, tzinfo=UTC), lt=datetime(2200, 1, 1, tzinfo=UTC)),
]

# A billion in most currencies, well inside bigint
Cents = Annotated[int, Field(ge=0, le=100_000_000_000)]
