import asyncio
import math

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.database import SessionLocal
from app.db.models import Order
from app.services.commerce import ORDER_PROGRESS, advance_order_status


def advance_pending_orders(session: Session) -> int:
    orders = session.scalars(
        select(Order)
        .where(Order.status.in_(ORDER_PROGRESS[:-1]))
        .order_by(Order.created_at, Order.id)
    ).all()
    for order in orders:
        advance_order_status(session, order.user_id, order.id)
    return len(orders)


async def run_order_status_simulator(
    *,
    interval_seconds: float,
    session_factory: sessionmaker[Session] = SessionLocal,
) -> None:
    if not math.isfinite(interval_seconds) or interval_seconds <= 0:
        raise ValueError("Order simulator interval must be a positive finite number")

    while True:
        await asyncio.sleep(interval_seconds)
        with session_factory.begin() as session:
            advance_pending_orders(session)
