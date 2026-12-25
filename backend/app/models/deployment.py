
"""SQLAlchemy models for deployment automation (Slice 9)."""

from datetime import datetime
import uuid
from sqlalchemy import Column, String, DateTime, Boolean, JSON, Enum, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()

class DeploymentRun(Base):
    __tablename__ = "deployment_runs"

    id = Column(String, primary_key=True, default=lambda: uuid.uuid4().hex)
    project_id = Column(String, nullable=False, index=True)
    provider = Column(String, nullable=False)  # e.g., "docker"
    plan = Column(JSON, nullable=False)  # serialized plan dict
    status = Column(String, nullable=False, default="queued")  # queued, running, success, failed, cancelled
    logs = Column(Text, nullable=True)  # accumulated stdout/stderr
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    can_rollback = Column(Boolean, default=False)

    def append_log(self, text: str):
        if self.logs:
            self.logs += "\n" + text
        else:
            self.logs = text
