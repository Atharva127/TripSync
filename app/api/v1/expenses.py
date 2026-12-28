from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.orm.attributes import flag_modified

from app.api.deps import DbSession, Limit, Membership, Offset, require_member
from app.core.errors import api_error, version_conflict
from app.models import Expense, ExpenseSplit
from app.schemas.expense import (
    BalanceOut,
    ExpenseCreate,
    ExpenseOut,
    ExpenseUpdate,
    SplitIn,
)
from app.services.balances import trip_balances
from app.services.splits import calculate_shares
from app.services.summary import clear_summary

router = APIRouter(prefix="/trips/{trip_id}", tags=["expenses"])

FOREIGN_KEY_VIOLATION = "23503"  # PostgreSQL error code


def build_splits(
    amount_cents: int, split_type: str, splits: list[SplitIn]
) -> list[ExpenseSplit]:
    try:
        shares = calculate_shares(
            amount_cents, split_type, [split.value for split in splits]
        )
    except ValueError as error:
        raise api_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_SPLIT", str(error)
        ) from None
    # expense_id and trip_id are filled in from the expense they belong to
    return [
        ExpenseSplit(user_id=split.user_id, share_cents=share)
        for split, share in zip(splits, shares, strict=True)
    ]


def save(db: Session, expense: Expense) -> ExpenseOut:
    """Commit the expense and its splits together, or neither."""
    try:
        db.commit()
    except IntegrityError as error:
        if error.orig.pgcode != FOREIGN_KEY_VIOLATION:
            raise
        # The composite foreign keys to trip_members did this check
        raise api_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "NOT_A_MEMBER",
            "The payer and everyone in the split must be members of this trip.",
        ) from None
    clear_summary(expense.trip_id)
    return ExpenseOut.model_validate(expense)


def get_editable_expense(
    db: Session, trip_id: UUID, expense_id: UUID, caller: Membership
) -> Expense:
    """Return the expense if the caller paid for it or owns the trip."""
    # Match the trip too, or a member of one trip could reach another trip's data
    expense = db.scalar(
        select(Expense).where(Expense.id == expense_id, Expense.trip_id == trip_id)
    )
    if expense is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Expense not found")
    if caller.role != "owner" and caller.user_id != expense.paid_by:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Only the payer or the trip owner can do this"
        )
    return expense


@router.get("/expenses", dependencies=[Depends(require_member)])
def list_expenses(
    trip_id: UUID,
    db: DbSession,
    paid_by: UUID | None = None,
    spent_on: date | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> list[ExpenseOut]:
    query = select(Expense).where(Expense.trip_id == trip_id)
    if paid_by:
        query = query.where(Expense.paid_by == paid_by)
    if spent_on:
        query = query.where(Expense.spent_on == spent_on)
    query = (
        query.order_by(Expense.spent_on, Expense.created_at, Expense.id)
        .limit(limit)
        .offset(offset)
        # One extra query for all splits, instead of one per expense
        .options(selectinload(Expense.splits))
    )
    return [ExpenseOut.model_validate(expense) for expense in db.scalars(query)]


@router.post(
    "/expenses",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_member)],
)
def create_expense(trip_id: UUID, data: ExpenseCreate, db: DbSession) -> ExpenseOut:
    expense = Expense(
        trip_id=trip_id,
        splits=build_splits(data.amount_cents, data.split_type, data.splits),
        **data.model_dump(exclude={"splits"}),
    )
    db.add(expense)
    return save(db, expense)


@router.patch("/expenses/{expense_id}")
def update_expense(
    trip_id: UUID,
    expense_id: UUID,
    data: ExpenseUpdate,
    caller: Membership,
    db: DbSession,
) -> ExpenseOut:
    expense = get_editable_expense(db, trip_id, expense_id, caller)
    if data.version != expense.version:
        raise version_conflict()
    changes = data.model_dump(exclude_unset=True, exclude={"version", "splits"})
    for field, value in changes.items():
        setattr(expense, field, value)
    if data.splits is not None:
        expense.splits = build_splits(data.amount_cents, data.split_type, data.splits)
        # Splits are other rows, so changing only them would not raise the version
        # and two people could overwrite each other. This forces an UPDATE.
        flag_modified(expense, "split_type")
    return save(db, expense)


@router.delete("/expenses/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense(
    trip_id: UUID, expense_id: UUID, caller: Membership, db: DbSession
) -> None:
    expense = get_editable_expense(db, trip_id, expense_id, caller)
    # The splits go with it, through ON DELETE CASCADE
    db.execute(delete(Expense).where(Expense.id == expense.id))
    db.commit()
    clear_summary(trip_id)


@router.get("/balances", dependencies=[Depends(require_member)])
def get_balances(trip_id: UUID, db: DbSession) -> list[BalanceOut]:
    return [
        BalanceOut.model_validate(balance) for balance in trip_balances(db, trip_id)
    ]
