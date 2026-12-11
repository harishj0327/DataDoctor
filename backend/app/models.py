from sqlalchemy import Column, Integer, String, DateTime, Float, ForeignKey, Text, func, text
from sqlalchemy.orm import relationship
from .database import Base

class Dataset(Base):
    __tablename__ = "datasets"
    id = Column(String(36), primary_key=True)
    filename = Column(String(255), nullable=False)
    original_file_path = Column(Text, nullable=False)
    cleaned_file_path = Column(Text)
    upload_date = Column(DateTime, server_default=func.now())
    row_count = Column(Integer, default=0)
    column_count = Column(Integer, default=0)
    file_size = Column(Integer, default=0)
    analysis = relationship("AnalysisResult", back_populates="dataset", cascade="all, delete-orphan", order_by="AnalysisResult.analysis_date")
    cleanings = relationship("CleaningHistory", back_populates="dataset", cascade="all, delete-orphan")

class AnalysisResult(Base):
    __tablename__ = "analysis_results"
    id = Column(Integer, primary_key=True, index=True)
    dataset_id = Column(String(36), ForeignKey("datasets.id", ondelete="CASCADE"), index=True)
    quality_score = Column(Float, nullable=False)
    missing_values = Column(Integer, default=0)
    duplicate_count = Column(Integer, default=0)
    outlier_count = Column(Integer, default=0)
    result_json = Column(Text, nullable=False)
    analysis_date = Column(DateTime, server_default=func.now())
    dataset = relationship("Dataset", back_populates="analysis")

class CleaningHistory(Base):
    __tablename__ = "cleaning_history"
    id = Column(Integer, primary_key=True, index=True)
    dataset_id = Column(String(36), ForeignKey("datasets.id", ondelete="CASCADE"), index=True)
    operations = Column(Text, nullable=False)
    rows_removed = Column(Integer, default=0)
    values_filled = Column(Integer, default=0)
    invalid_values_changed = Column(Integer, nullable=False, default=0, server_default=text("0"))
    cleaning_date = Column(DateTime, server_default=func.now())
    dataset = relationship("Dataset", back_populates="cleanings")
