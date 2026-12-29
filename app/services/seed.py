"""Fill the mock order database. Safe to run many times."""
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.database import SessionLocal
from app.models.enums import OrderStatus as O
from app.models.tables import Customer, Order

CUSTOMERS = [
    ("C001", "Amira Test", "amira@example.com"),
    ("C002", "Youssef Test", "youssef@example.com"),
    ("C003", "Lina Test", "lina@example.com"),
]

# order_id, customer_id, status, total, days since order
ORDERS = [
    ("12345", "C001", O.PROCESSING, "199.99", 2),
    ("12346", "C001", O.SHIPPED, "1299.00", 4),
    ("12347", "C002", O.DELIVERED, "59.90", 10),
    ("12348", "C002", O.CANCELLED, "25.00", 7),
    ("12349", "C003", O.REFUNDED, "310.50", 20),
    ("12350", "C003", O.PROCESSING, "89.00", 1),
    ("12351", "C003", O.DELIVERED, "749.00", 45),
]


def seed() -> None:
    now = datetime.now(UTC)
    with SessionLocal() as db:
        for cid, name, email in CUSTOMERS:
            if db.get(Customer, cid) is None:
                db.add(Customer(id=cid, name=name, email=email))
        db.flush()

        for oid, cid, status, total, age in ORDERS:
            if db.get(Order, oid) is not None:
                continue
            created = now - timedelta(days=age)
            shipped = status in (O.SHIPPED, O.DELIVERED, O.REFUNDED)
            delivered = status in (O.DELIVERED, O.REFUNDED)
            db.add(
                Order(
                    id=oid,
                    customer_id=cid,
                    status=status,
                    total_amount=Decimal(total),
                    shipping_address=f"{oid} Example Street, Tunis",
                    created_at=created,
                    shipped_at=created + timedelta(hours=12) if shipped else None,
                    delivered_at=created + timedelta(days=1) if delivered else None,
                )
            )
        db.commit()
    print("Seed complete.")


if __name__ == "__main__":
    seed()