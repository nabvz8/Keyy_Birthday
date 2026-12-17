"""SQLAlchemy database models for Dearly."""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Birthday(db.Model):
    """Represents a personal birthday greeting page accessed via a unique slug."""

    __tablename__ = "birthdays"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    recipient_name: Mapped[str] = mapped_column(String(100), nullable=False)
    sender_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    birthday_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    greeting_title: Mapped[str | None] = mapped_column(String(150), nullable=True)
    greeting_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    letter_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    cover_image: Mapped[str | None] = mapped_column(String(255), nullable=True)
    music_file: Mapped[str | None] = mapped_column(String(255), nullable=True)
    music_start_sec: Mapped[float | None] = mapped_column(Float, nullable=True)
    music_end_sec: Mapped[float | None] = mapped_column(Float, nullable=True)
    theme: Mapped[str] = mapped_column(String(50), default="romantic", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    photos: Mapped[list["Photo"]] = relationship(
        "Photo",
        back_populates="birthday",
        order_by="Photo.sort_order, Photo.id",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @property
    def display_title(self) -> str:
        """Return custom greeting title or a romantic default."""
        if self.greeting_title and self.greeting_title.strip():
            return self.greeting_title.strip()
        return f"Happy Birthday, {self.recipient_name}!"

    @property
    def letter_paragraphs(self) -> list[str]:
        """Split letter content into clean paragraphs for safe autoescaped rendering."""
        if not self.letter_content:
            return []
        normalized = self.letter_content.replace("\r\n", "\n").strip()
        if not normalized:
            return []
        raw_blocks = normalized.split("\n\n")
        paragraphs = [block.strip() for block in raw_blocks if block.strip()]
        return paragraphs

    @property
    def formatted_date(self) -> str | None:
        """Format birthday_date for subtle display on Hero and Letter headers."""
        if not self.birthday_date:
            return None
        return self.birthday_date.strftime("%B %d, %Y")

    def __repr__(self) -> str:
        return f"<Birthday id={self.id} slug={self.slug!r} recipient={self.recipient_name!r}>"


class Photo(db.Model):
    """Represents a memory photo belonging to a Birthday page."""

    __tablename__ = "photos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    birthday_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("birthdays.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    image_path: Mapped[str] = mapped_column(String(255), nullable=False)
    caption: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    birthday: Mapped["Birthday"] = relationship("Birthday", back_populates="photos")

    def __repr__(self) -> str:
        return f"<Photo id={self.id} birthday_id={self.birthday_id} order={self.sort_order}>"
