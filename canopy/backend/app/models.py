from datetime import UTC, datetime

from sqlmodel import JSON, Column, Field, SQLModel


class Device(SQLModel, table=True):
    device_id: str = Field(primary_key=True)
    name: str
    config: dict = Field(default_factory=dict, sa_column=Column(JSON))


class Reading(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    device_id: str = Field(index=True, foreign_key="device.device_id")
    ts: datetime = Field(default_factory=lambda: datetime.now(UTC))
    payload: dict = Field(default_factory=dict, sa_column=Column(JSON))
