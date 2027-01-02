from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ==========================================
# USERS
# ==========================================

class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    telegram_id: Mapped[int] = mapped_column(
        BigInteger,
        unique=True,
        index=True,
    )

    username: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    first_name: Mapped[str] = mapped_column(
        String(128),
        default="Telegram user",
    )

    balance_uzs: Mapped[int] = mapped_column(
        BigInteger,
        default=0,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )


# ==========================================
# ORDERS
# ==========================================

class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    user_id: Mapped[int] = mapped_column(
        Integer,
        index=True,
    )

    product: Mapped[str] = mapped_column(
        String(32),
        index=True,
    )

    target: Mapped[str] = mapped_column(
        String(128),
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        default=1,
    )

    amount_uzs: Mapped[int] = mapped_column(
        BigInteger,
    )

    status: Mapped[str] = mapped_column(
        String(24),
        default="pending",
        index=True,
    )

    note: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )


# ==========================================
# TRANSACTIONS
# ==========================================

class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    user_id: Mapped[int] = mapped_column(
        Integer,
        index=True,
    )

    kind: Mapped[str] = mapped_column(
        String(24),
    )

    amount_uzs: Mapped[int] = mapped_column(
        BigInteger,
    )

    status: Mapped[str] = mapped_column(
        String(24),
        default="pending",
    )

    external_id: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )


# ==========================================
# USER ADMIN STATE
# ==========================================

class UserAdminState(Base):
    __tablename__ = "user_admin_states"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    telegram_id: Mapped[int] = mapped_column(
        BigInteger,
        unique=True,
        index=True,
    )

    is_blocked: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
    )

    reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
    )


# ==========================================
# PROMO CODES
# ==========================================

class PromoCode(Base):
    __tablename__ = "promo_codes"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    code: Mapped[str] = mapped_column(
        String(40),
        unique=True,
        index=True,
    )

    discount_percent: Mapped[int] = mapped_column(
        Integer,
    )

    max_uses: Mapped[int] = mapped_column(
        Integer,
        default=1,
    )

    used_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
    )

    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )


# ==========================================
# ADMIN AUDIT LOG
# ==========================================

class AdminAuditLog(Base):
    __tablename__ = "admin_audit_logs"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    admin_id: Mapped[int] = mapped_column(
        BigInteger,
        index=True,
    )

    action: Mapped[str] = mapped_column(
        String(80),
    )

    entity: Mapped[str] = mapped_column(
        String(80),
        default="system",
    )

    details: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        index=True,
    )


# ==========================================
# BROADCAST HISTORY
# ==========================================

class BroadcastLog(Base):
    __tablename__ = "broadcast_logs"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    admin_id: Mapped[int] = mapped_column(
        BigInteger,
        index=True,
    )

    message: Mapped[str] = mapped_column(
        Text,
    )

    audience: Mapped[str] = mapped_column(
        String(32),
        default="all",
    )

    total: Mapped[int] = mapped_column(
        Integer,
        default=0,
    )

    sent: Mapped[int] = mapped_column(
        Integer,
        default=0,
    )

    failed: Mapped[int] = mapped_column(
        Integer,
        default=0,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        index=True,
    )


# ==========================================
# ADMIN PANEL SETTINGS
# ==========================================

class AdminSetting(Base):
    __tablename__ = "admin_settings"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    key: Mapped[str] = mapped_column(
        String(80),
        unique=True,
        index=True,
    )

    value: Mapped[str] = mapped_column(
        Text,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
    )


# ==========================================
# GIFT YETKAZISH
# ==========================================

class GiftDelivery(Base):
    __tablename__ = "gift_deliveries"

    order_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=False,
    )

    # "<user_id>:<request_id>": bitta so'rov ikki marta yechilmaydi.
    request_key: Mapped[str | None] = mapped_column(
        String(96),
        unique=True,
        nullable=True,
    )

    recipient_telegram_id: Mapped[int] = mapped_column(
        BigInteger,
        index=True,
    )

    gift_telegram_id: Mapped[str] = mapped_column(
        String(128),
    )

    star_count: Mapped[int] = mapped_column(
        Integer,
    )

    # sending | unknown | delivered | refunded
    state: Mapped[str] = mapped_column(
        String(16),
        default="sending",
        index=True,
    )

    star_transaction_id: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
    )

    error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )


# ==========================================
# BALANS TO'LDIRISH
# ==========================================

class Topup(Base):
    __tablename__ = "topups"

    # Provayderning bitta to'lovi ikki marta hisoblanmaydi.
    __table_args__ = (
        UniqueConstraint("provider", "external_id"),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    user_id: Mapped[int] = mapped_column(
        Integer,
        index=True,
    )

    amount_uzs: Mapped[int] = mapped_column(
        BigInteger,
    )

    # pending | paid
    status: Mapped[str] = mapped_column(
        String(16),
        default="pending",
        index=True,
    )

    provider: Mapped[str] = mapped_column(
        String(32),
    )

    external_id: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )

    paid_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


# ==========================================
# PREMIUM TO'LOVI
# ==========================================

class OrderPayment(Base):
    """Balansdan to'langan buyurtma. Yozuv yo'q bo'lsa, pul olinmagan."""

    __tablename__ = "order_payments"

    order_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=False,
    )

    # "<user_id>:<request_id>": bitta so'rov ikki marta yechilmaydi.
    request_key: Mapped[str | None] = mapped_column(
        String(96),
        unique=True,
        nullable=True,
    )

    # paid | refunded
    state: Mapped[str] = mapped_column(
        String(16),
        default="paid",
    )


# ==========================================
# PREMIUM'NI AVTO YUBORISH
# ==========================================

class PremiumDelivery(Base):
    __tablename__ = "premium_deliveries"

    order_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=False,
    )

    recipient_telegram_id: Mapped[int] = mapped_column(
        BigInteger,
        index=True,
    )

    months: Mapped[int] = mapped_column(
        Integer,
    )

    star_count: Mapped[int] = mapped_column(
        Integer,
    )

    # sending | unknown | delivered | manual
    state: Mapped[str] = mapped_column(
        String(16),
        default="sending",
        index=True,
    )

    star_transaction_id: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
    )

    error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )


# ==========================================
# YORDAM CHATI
# ==========================================

class SupportMessage(Base):
    """Adminga borgan har bir xabar qaysi mijozniki ekani."""

    __tablename__ = "support_messages"

    __table_args__ = (
        UniqueConstraint("admin_chat_id", "message_id"),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    admin_chat_id: Mapped[int] = mapped_column(
        BigInteger,
    )

    message_id: Mapped[int] = mapped_column(
        BigInteger,
    )

    customer_id: Mapped[int] = mapped_column(
        BigInteger,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
    )
