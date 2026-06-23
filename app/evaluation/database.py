"""答案级评测专用数据库的隔离、建表和种子数据。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.models.after_sale import AfterSale
from app.models.base import Base
from app.models.order import Logistics, Order, OrderItem
from app.models.user import User


@dataclass(frozen=True)
class EvalSeedIdentity:
    user_id: int
    username: str
    order_numbers: tuple[str, ...]


def _database_target(raw_url: str) -> tuple[str, int, str]:
    url = make_url(raw_url)
    host = (url.host or "localhost").lower()
    port = int(url.port or 3306)
    database = (url.database or "").strip("/").lower()
    return host, port, database


def validate_eval_database_url(
    eval_url: Optional[str],
    application_url: str,
) -> None:
    """拒绝缺失或指向应用库的评测数据库配置。"""
    if not eval_url:
        raise ValueError("必须显式配置 EVAL_DATABASE_URL")
    if _database_target(eval_url) == _database_target(application_url):
        raise ValueError("EVAL_DATABASE_URL 不能指向应用数据库")


def create_eval_session_factory(
    eval_url: str,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(eval_url, pool_pre_ping=True)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


def evaluation_seed_spec() -> dict[str, Any]:
    """返回固定种子定义，既供建库也供测试和报告复现。"""
    return {
        "user": {
            "username": "rag_eval_user",
            "password_hash": "eval-only-password-hash",
            "phone": "13800009999",
            "default_address": "上海市浦东新区评测路 1 号",
        },
        "orders": [
            {
                "order_no": "EVAL20260001",
                "status": "delivered",
                "total_amount": 299.0,
                "items": [("手机壳", 2, 49.0), ("数据线", 1, 29.0)],
                "logistics": ("顺丰快递", "EVALSF0001", "已签收"),
            },
            {
                "order_no": "EVAL20260002",
                "status": "shipped",
                "total_amount": 1599.0,
                "items": [("蓝牙耳机", 1, 1599.0)],
                "logistics": ("中通快递", "EVALZT0002", "运输中"),
            },
            {
                "order_no": "EVAL20260003",
                "status": "paid",
                "total_amount": 88.5,
                "items": [("保温杯", 1, 88.5)],
                "logistics": (None, None, "待发货"),
            },
            {
                "order_no": "EVAL20260004",
                "status": "pending",
                "total_amount": 4999.0,
                "items": [("机械键盘", 1, 4999.0)],
                "logistics": (None, None, "待发货"),
            },
        ],
    }


async def reset_and_seed_eval_database(
    engine: AsyncEngine,
    session_factory: async_sessionmaker[AsyncSession],
) -> EvalSeedIdentity:
    """重建已通过 URL guard 的评测库，并写入固定业务数据。"""
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)

    seed = evaluation_seed_spec()
    async with session_factory() as session:
        user = User(**seed["user"])
        session.add(user)
        await session.flush()

        order_numbers: list[str] = []
        first_order_id: Optional[int] = None
        for item in seed["orders"]:
            order = Order(
                user_id=user.id,
                order_no=item["order_no"],
                status=item["status"],
                total_amount=item["total_amount"],
                shipping_address=user.default_address,
            )
            session.add(order)
            await session.flush()
            order_numbers.append(order.order_no)
            if first_order_id is None:
                first_order_id = order.id

            for product_name, quantity, price in item["items"]:
                session.add(
                    OrderItem(
                        order_id=order.id,
                        product_name=product_name,
                        quantity=quantity,
                        price=price,
                    )
                )
            company, tracking_no, status = item["logistics"]
            session.add(
                Logistics(
                    order_id=order.id,
                    company=company,
                    tracking_no=tracking_no,
                    status=status,
                )
            )

        if first_order_id is not None:
            session.add(
                AfterSale(
                    order_id=first_order_id,
                    user_id=user.id,
                    type="return",
                    reason="评测固定售后记录",
                    status="pending",
                )
            )
        await session.commit()
        return EvalSeedIdentity(
            user_id=user.id,
            username=user.username,
            order_numbers=tuple(order_numbers),
        )
