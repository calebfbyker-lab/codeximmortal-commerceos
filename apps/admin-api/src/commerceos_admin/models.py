from dataclasses import dataclass
from enum import Enum
from datetime import datetime
from sqlalchemy import Column, String, Integer, Float, Text, DateTime, Boolean
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()

class Policy(Base):
    __tablename__ = 'policy'
    version = Column(Integer, primary_key=True)
    automation_enabled = Column(Boolean, default=False)
    per_transaction_minor = Column(Integer, default=10000)
    daily_minor = Column(Integer, default=50000)
    reserve_minor = Column(Integer, default=100000)
    recipients = Column(Text, default='[]')
    assets = Column(Text, default='["USDC"]')
    chains = Column(Text, default='[84532]')
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
