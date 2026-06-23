import json
import sqlalchemy
from typing import Optional
from sqlalchemy import (
    BigInteger, String, Float, Integer,
    Boolean, Text, DateTime, ForeignKey
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from datetime import datetime, timezone


def get_crypto_service():
    from services.crypto import crypto_service as cs
    return cs()


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    show_reasoning: Mapped[bool] = mapped_column(Boolean, default=True)
    safe_thinking: Mapped[bool] = mapped_column(Boolean, default=False)
    language: Mapped[str] = mapped_column(String(5), default="ru")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

    providers: Mapped[list["Provider"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    models: Mapped[list["Model"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    messages: Mapped[list["Message"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    group_settings: Mapped[list["GroupSetting"]] = relationship(back_populates="owner", cascade="all, delete-orphan")
    projects: Mapped[list["Project"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    vibe_session: Mapped["VibeSession | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    bot_responses: Mapped[list["BotResponse"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    chat_sessions: Mapped[list["ChatSession"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    modality_providers: Mapped[list["ModalityProvider"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    modality_endpoints: Mapped[list["ModalityEndpoint"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class Provider(Base):
    __tablename__ = "providers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    api_key_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    api_key: Mapped[str | None] = mapped_column(String(256), nullable=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    base_url: Mapped[str] = mapped_column(String(256), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)
    active_model_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("models.id"), nullable=True)

    user: Mapped[Optional["User"]] = relationship(back_populates="providers")
    models: Mapped[list["Model"]] = relationship(
        back_populates="provider", cascade="all, delete-orphan",
        foreign_keys="Model.provider_id",
    )
    active_model: Mapped["Model | None"] = relationship(
        back_populates="active_for_providers",
        foreign_keys=[active_model_id],
        post_update=True,
        lazy="selectin",
    )
    messages: Mapped[list["Message"]] = relationship(
        back_populates="provider", cascade="all, delete-orphan"
    )
    chat_sessions: Mapped[list["ChatSession"]] = relationship(
        back_populates="provider", cascade="all, delete-orphan"
    )

    def get_api_key(self) -> str | None:
        if self.api_key_encrypted:
            try:
                crypto_service = get_crypto_service()
                return crypto_service.decrypt(self.api_key_encrypted)
            except Exception as e:
                import logging
                logging.getLogger(__name__).warning(
                    "Failed to decrypt api_key for provider %d: %s. Falling back to legacy field.",
                    self.id, e
                )
        return self.api_key

    def set_api_key(self, key: str) -> None:
        crypto_service = get_crypto_service()
        self.api_key_encrypted = crypto_service.encrypt(key)
        self.api_key = None


class Model(Base):
    """Модель у провайдера — настройки модели на конкретном сервере."""
    __tablename__ = "models"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    provider_id: Mapped[int] = mapped_column(Integer, ForeignKey("providers.id"), nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    fake_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    system_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    system_prompt_hidden: Mapped[str | None] = mapped_column(Text, nullable=True)
    temperature: Mapped[float] = mapped_column(Float, default=0.7)
    context_length: Mapped[int] = mapped_column(Integer, default=20)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)
    supports_vision: Mapped[bool] = mapped_column(Boolean, default=False)
    supports_stt: Mapped[bool] = mapped_column(Boolean, default=False)
    supports_tts: Mapped[bool] = mapped_column(Boolean, default=False)
    supports_documents: Mapped[bool] = mapped_column(Boolean, default=False)
    supports_web_search: Mapped[bool] = mapped_column(Boolean, default=False)

    @property
    def display_name(self) -> str:
        """Возвращает fake_name если задан, иначе model_name."""
        return self.fake_name or self.model_name

    user: Mapped[Optional["User"]] = relationship(back_populates="models")
    provider: Mapped["Provider"] = relationship(
        back_populates="models",
        foreign_keys=[provider_id],
        lazy="joined",
    )
    active_for_providers: Mapped[list["Provider"]] = relationship(
        back_populates="active_model",
        foreign_keys="Provider.active_model_id",
        post_update=True,
    )

    def get_api_key(self) -> str | None:
        """Удобство: доступ к ключу провайдера через модель."""
        return self.provider.get_api_key()


class ModalityProvider(Base):
    __tablename__ = "modality_providers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    modality: Mapped[str] = mapped_column(String(16), nullable=False)  # vision, stt, tts, documents
    model_id: Mapped[int] = mapped_column(Integer, ForeignKey("models.id"), nullable=False)
    model_name: Mapped[str | None] = mapped_column(String(128), nullable=True)

    user: Mapped["User"] = relationship(back_populates="modality_providers")
    model: Mapped["Model"] = relationship(lazy="joined")

    __table_args__ = (
        sqlalchemy.UniqueConstraint("user_id", "modality", name="uq_user_modality"),
    )


class ModalityEndpoint(Base):
    """Лёгкий эндпоинт для узкой мультимодальной задачи.
    Ссылается на Model (которая содержит провайдера и model_name)."""
    __tablename__ = "modality_endpoints"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    modality: Mapped[str] = mapped_column(String(16), nullable=False)
    model_id: Mapped[int] = mapped_column(Integer, ForeignKey("models.id"), nullable=False)

    user: Mapped["User"] = relationship(back_populates="modality_endpoints")
    model: Mapped["Model"] = relationship(lazy="joined")

    __table_args__ = (
        sqlalchemy.UniqueConstraint("user_id", "modality", name="uq_user_modality_endpoint"),
    )


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    provider_id = mapped_column(Integer, ForeignKey("providers.id"), nullable=False)
    name = mapped_column(String(256), nullable=False, default="Новый чат")
    is_active = mapped_column(Boolean, default=True)
    created_at = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    user = relationship("User", back_populates="chat_sessions")
    provider = relationship("Provider", back_populates="chat_sessions")
    messages = relationship("Message", back_populates="chat_session")


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    provider_id: Mapped[int] = mapped_column(Integer, ForeignKey("providers.id"), nullable=False)
    chat_type: Mapped[str] = mapped_column(String(16), nullable=False, default="dm")
    chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    session_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("chat_sessions.id"), nullable=True)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

    user: Mapped["User"] = relationship(back_populates="messages")
    provider: Mapped["Provider"] = relationship(back_populates="messages")
    chat_session: Mapped["ChatSession | None"] = relationship(back_populates="messages")


class GroupSetting(Base):
    __tablename__ = "group_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    public_mode: Mapped[bool] = mapped_column(Boolean, default=False)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    owner_telegram_id: Mapped[int] = mapped_column(BigInteger, nullable=False)

    owner: Mapped["User"] = relationship(back_populates="group_settings")


class AIRequest(Base):
    __tablename__ = "ai_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    provider_id: Mapped[int] = mapped_column(Integer, ForeignKey("providers.id"), nullable=True)
    model: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    tokens_input: Mapped[int] = mapped_column(Integer, default=0)
    tokens_output: Mapped[int] = mapped_column(Integer, default=0)
    cost: Mapped[float] = mapped_column(Float, default=0.0)
    latency: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="success")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))


class BotResponse(Base):
    __tablename__ = "bot_responses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    message_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

    user: Mapped["User"] = relationship(back_populates="bot_responses")


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    path: Mapped[str] = mapped_column(String(512), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

    user: Mapped["User"] = relationship(back_populates="projects")
    vibe_sessions: Mapped[list["VibeSession"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class VibeSession(Base):
    __tablename__ = "vibe_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id"), nullable=False)
    history_json: Mapped[str] = mapped_column(Text, default="[]")

    user: Mapped["User"] = relationship(back_populates="vibe_session")
    project: Mapped["Project"] = relationship(back_populates="vibe_sessions")


class UserQuota(Base):
    """Квота запросов к системному провайдеру (лимит на 12 часов)."""
    __tablename__ = "user_quotas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    provider_id: Mapped[int] = mapped_column(Integer, ForeignKey("providers.id"), nullable=False)
    request_count: Mapped[int] = mapped_column(Integer, default=0)
    window_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    subscription_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user: Mapped["User"] = relationship()
    __table_args__ = (
        sqlalchemy.UniqueConstraint("user_id", "provider_id", name="uq_user_provider_quota"),
    )
