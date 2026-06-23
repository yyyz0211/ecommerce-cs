import pytest

from app.evaluation.database import (
    evaluation_seed_spec,
    validate_eval_database_url,
)


def test_eval_database_url_is_required():
    with pytest.raises(ValueError, match="EVAL_DATABASE_URL"):
        validate_eval_database_url(None, "mysql+aiomysql://root@localhost/app")


def test_eval_database_rejects_same_normalized_target():
    with pytest.raises(ValueError, match="不能指向应用数据库"):
        validate_eval_database_url(
            "mysql+aiomysql://eval:secret@localhost:3306/app?charset=utf8mb4",
            "mysql+pymysql://root@localhost/app",
        )


def test_eval_database_accepts_distinct_database_name():
    validate_eval_database_url(
        "mysql+aiomysql://eval:secret@localhost:3306/app_eval",
        "mysql+pymysql://root@localhost/app",
    )


def test_seed_spec_contains_reproducible_user_orders_and_logistics():
    seed = evaluation_seed_spec()

    assert seed["user"]["username"] == "rag_eval_user"
    assert [order["order_no"] for order in seed["orders"]] == [
        "EVAL20260001",
        "EVAL20260002",
        "EVAL20260003",
        "EVAL20260004",
    ]
    assert {order["status"] for order in seed["orders"]} == {
        "delivered",
        "shipped",
        "paid",
        "pending",
    }
    assert all("logistics" in order for order in seed["orders"])
