from sqlalchemy import Column, Integer, String, Date, Float, ForeignKey, DateTime, Boolean, UniqueConstraint
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime

Base = declarative_base()


class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class Movie(Base):
    __tablename__ = "movies"
    
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False, index=True)
    year = Column(Integer)
    watched_date = Column(Date, nullable=True, index=True)
    status = Column(String, default="watched", index=True)  # "currently_watching", "want_to_watch", "watched", "dropped"
    rating = Column(Float)
    notes = Column(String)
    thumbnail_url = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)


class TVShow(Base):
    __tablename__ = "tv_shows"
    
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False, index=True)
    year = Column(Integer)  # Overall show year
    genres = Column(String)  # Comma-separated genres
    overall_rating = Column(Float)  # Overall show rating
    show_thumbnail_url = Column(String)  # Overall show poster
    status = Column(String, default="watched", index=True)  # "currently_watching", "want_to_watch", "watched", "dropped"
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationship to seasons
    seasons = relationship("TVShowSeason", back_populates="show", cascade="all, delete-orphan")


class TVShowSeason(Base):
    __tablename__ = "tv_show_seasons"
    
    id = Column(Integer, primary_key=True, index=True)
    show_id = Column(Integer, ForeignKey("tv_shows.id"), nullable=False, index=True)
    season_number = Column(Integer, nullable=False)
    watched_date = Column(Date, nullable=True, index=True)  # Nullable to support in-progress status
    rating = Column(Float)
    notes = Column(String)
    season_thumbnail_url = Column(String)  # Individual season poster
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationship back to show
    show = relationship("TVShow", back_populates="seasons")


class Book(Base):
    __tablename__ = "books"
    
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False, index=True)
    author = Column(String, index=True)
    finished_date = Column(Date, nullable=True, index=True)
    status = Column(String, default="finished", index=True)  # "currently_reading", "want_to_read", "finished", "dropped"
    rating = Column(Float)
    notes = Column(String)
    thumbnail_url = Column(String)
    pages = Column(Integer)  # Number of pages
    created_at = Column(DateTime, default=datetime.utcnow)


class Music(Base):
    __tablename__ = "music"
    
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False, index=True)
    artist = Column(String, index=True)
    album = Column(String)
    listened_date = Column(Date, nullable=True, index=True)
    status = Column(String, default="listened", index=True)  # "currently_listening", "want_to_listen", "listened", "dropped"
    rating = Column(Float)
    notes = Column(String)
    thumbnail_url = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)


class HabitLog(Base):
    __tablename__ = "habit_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    date = Column(Date, nullable=False, index=True)
    habit_type = Column(String, nullable=False, index=True)  # e.g., "exercise_workout", "mindfulness_meditation"
    metric_name = Column(String, nullable=False)  # e.g., "minutes", "distance", "elevation"
    value = Column(Float, nullable=False)  # The numeric value
    unit = Column(String, nullable=False)  # e.g., "min", "mi", "ft"
    created_at = Column(DateTime, default=datetime.utcnow)


class PortfolioTransaction(Base):
    __tablename__ = "portfolio_transactions"
    __table_args__ = (
        UniqueConstraint(
            'ticker', 'transaction_type', 'transaction_date', 'quantity', 
            'price_per_unit', 'total_amount', 'fees', 'asset_type',
            name='uq_portfolio_transaction'
        ),
    )
    
    id = Column(Integer, primary_key=True, index=True)
    ticker = Column(String, nullable=False, index=True)  # Stock ticker symbol (e.g., "AAPL", "VTI")
    transaction_type = Column(String, nullable=False)  # "BUY" or "SELL"
    transaction_date = Column(Date, nullable=False, index=True)
    quantity = Column(Float, nullable=False)  # Number of shares/units
    price_per_unit = Column(Float, nullable=False)  # Price per share at transaction
    total_amount = Column(Float, nullable=False)  # Total transaction amount
    fees = Column(Float, default=0.0)  # Transaction fees
    notes = Column(String)  # Optional notes
    asset_type = Column(String, nullable=False)  # "STOCK", "ETF", or "MUTUAL_FUND"
    created_at = Column(DateTime, default=datetime.utcnow)


class AssetAllocationTarget(Base):
    __tablename__ = "asset_allocation_targets"
    
    id = Column(Integer, primary_key=True, index=True)
    category = Column(String, nullable=False, unique=True, index=True)  # "US Stocks", "International Stocks", "Bonds", "Cash"
    target_percentage = Column(Float, nullable=False)  # Target allocation percentage (0-100)
    threshold_percentage = Column(Float, nullable=False, default=5.0)  # Acceptable deviation threshold
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class TickerCategory(Base):
    __tablename__ = "ticker_categories"
    
    id = Column(Integer, primary_key=True, index=True)
    ticker = Column(String, nullable=False, unique=True, index=True)  # Stock ticker symbol
    category = Column(String, nullable=False, index=True)  # "US Stocks", "International Stocks", "Bonds", "Cash"
    is_auto_categorized = Column(Boolean, default=True)  # Whether this was auto-detected or manually set
    notes = Column(String)  # Optional notes about the categorization
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# FIRE Journey Tracker Models

class InvestmentAccount(Base):
    __tablename__ = "investment_accounts"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    account_type = Column(String, nullable=False, index=True)  # "401K", "IRA", "ROTH_IRA", "HSA", "BROKERAGE", "STOCK_PLAN", "OTHER"
    owner = Column(String, nullable=False, index=True)
    institution = Column(String)
    last_four = Column(String)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    snapshots = relationship("AccountSnapshot", back_populates="account", cascade="all, delete-orphan", order_by="AccountSnapshot.snapshot_date.desc()")


class AccountSnapshot(Base):
    __tablename__ = "account_snapshots"
    
    id = Column(Integer, primary_key=True, index=True)
    account_id = Column(Integer, ForeignKey("investment_accounts.id"), nullable=False, index=True)
    snapshot_date = Column(Date, nullable=False, index=True)
    balance = Column(Float, nullable=False)
    contributions_since_last = Column(Float, default=0.0)
    notes = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    account = relationship("InvestmentAccount", back_populates="snapshots")


class PortfolioAggregateSnapshot(Base):
    __tablename__ = "portfolio_aggregate_snapshots"
    
    id = Column(Integer, primary_key=True, index=True)
    snapshot_date = Column(Date, nullable=False, unique=True, index=True)
    total_value = Column(Float, nullable=False)
    contributions_since_last = Column(Float, default=0.0)
    notes = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)


# Workout Tracking Models

class Exercise(Base):
    __tablename__ = "exercises"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, unique=True, index=True)
    primary_muscle = Column(String, index=True)  # e.g., "Glutes", "Chest", "Upper Back"
    secondary_muscles = Column(String)  # JSON or comma-separated list
    notes = Column(String)  # Form cues, instructions, etc.
    image_url = Column(String)  # URL or path to exercise image/GIF
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    exercise_records = relationship("ExerciseRecord", back_populates="exercise")
    workout_exercises = relationship("WorkoutExercise", back_populates="exercise", cascade="all, delete-orphan")


class Workout(Base):
    __tablename__ = "workouts"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, unique=True, index=True)
    description = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    exercises = relationship("WorkoutExercise", back_populates="workout", cascade="all, delete-orphan")
    workout_records = relationship("WorkoutRecord", back_populates="workout")


class WorkoutExercise(Base):
    """Junction table to maintain exercise order in workouts"""
    __tablename__ = "workout_exercises"
    
    id = Column(Integer, primary_key=True, index=True)
    workout_id = Column(Integer, ForeignKey("workouts.id"), nullable=False, index=True)
    exercise_id = Column(Integer, ForeignKey("exercises.id"), nullable=False, index=True)
    order_index = Column(Integer, nullable=False)  # To maintain exercise order
    notes = Column(String)  # Specific notes for this exercise in this workout
    
    # Relationships
    workout = relationship("Workout", back_populates="exercises")
    exercise = relationship("Exercise", back_populates="workout_exercises")


class WorkoutRecord(Base):
    __tablename__ = "workout_records"
    
    id = Column(Integer, primary_key=True, index=True)
    workout_id = Column(Integer, ForeignKey("workouts.id"), nullable=True, index=True)  # Nullable for ad-hoc workouts
    workout_name = Column(String, index=True)  # Store name for reference (even if ad-hoc)
    workout_date = Column(DateTime, nullable=False, index=True)
    duration_minutes = Column(Integer)  # Optional workout duration
    notes = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    workout = relationship("Workout", back_populates="workout_records")
    exercise_records = relationship("ExerciseRecord", back_populates="workout_record", cascade="all, delete-orphan")


class ExerciseRecord(Base):
    __tablename__ = "exercise_records"
    
    id = Column(Integer, primary_key=True, index=True)
    workout_record_id = Column(Integer, ForeignKey("workout_records.id"), nullable=False, index=True)
    exercise_id = Column(Integer, ForeignKey("exercises.id"), nullable=False, index=True)
    exercise_name = Column(String, index=True)  # Store name for reference
    
    # Performance metrics (kept for backward compatibility, calculated from set_records)
    sets = Column(Integer)  # Total number of sets (calculated from set_records)
    reps = Column(Integer)  # Average or total reps (for backward compatibility)
    weight = Column(Float)  # Weight used (for backward compatibility, typically same across sets)
    weight_unit = Column(String, default="lbs")  # "lbs" or "kg"
    
    # For cardio exercises
    time_seconds = Column(Integer)  # Duration in seconds
    distance = Column(Float)  # Distance covered
    distance_unit = Column(String)  # "mi", "km", "m"
    
    notes = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    workout_record = relationship("WorkoutRecord", back_populates="exercise_records")
    exercise = relationship("Exercise", back_populates="exercise_records")
    set_records = relationship("SetRecord", back_populates="exercise_record", cascade="all, delete-orphan", order_by="SetRecord.set_number")


class HomeInternetUsageMonth(Base):
    """One row per calendar month of home internet usage (e.g. from eero or manual entry)."""

    __tablename__ = "home_internet_usage_months"
    __table_args__ = (
        UniqueConstraint("year", "month", name="uq_home_internet_usage_year_month"),
    )

    id = Column(Integer, primary_key=True, index=True)
    year = Column(Integer, nullable=False, index=True)
    month = Column(Integer, nullable=False)  # 1–12
    total_gb = Column(Float, nullable=False)
    download_gb = Column(Float, nullable=True)
    upload_gb = Column(Float, nullable=True)
    source = Column(String, default="manual")  # "manual" | "eero_snapshot"
    notes = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SetRecord(Base):
    """Individual set record with reps and weight"""
    __tablename__ = "set_records"
    
    id = Column(Integer, primary_key=True, index=True)
    exercise_record_id = Column(Integer, ForeignKey("exercise_records.id"), nullable=False, index=True)
    set_number = Column(Integer, nullable=False)  # 1, 2, 3, etc.
    reps = Column(Integer, nullable=False)
    weight = Column(Float, nullable=False)
    weight_unit = Column(String, default="lbs")  # "lbs" or "kg"
    notes = Column(String)  # Optional notes for this specific set
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    exercise_record = relationship("ExerciseRecord", back_populates="set_records")



# Studies are owned by a user and independent of the daily habit replacement flow.
class StudyTopic(Base):
    __tablename__ = "study_topics"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    subject = Column(String(100), nullable=False, default="")
    source = Column(String(2000), nullable=False, default="")
    notes = Column(String, nullable=False, default="")
    archived = Column(Boolean, nullable=False, default=False)
    initial_review_date = Column(Date, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    sessions = relationship("StudySession", cascade="all, delete-orphan", back_populates="topic")
    attachments = relationship("StudyAttachment", cascade="all, delete-orphan", back_populates="topic")


class StudySession(Base):
    __tablename__ = "study_sessions"

    id = Column(Integer, primary_key=True)
    topic_id = Column(Integer, ForeignKey("study_topics.id"), nullable=False, index=True)
    studied_on = Column(Date, nullable=False, index=True)
    duration_minutes = Column(Integer, nullable=False)
    result = Column(String(10), nullable=False)
    interval_days = Column(Integer, nullable=False)
    notes = Column(String, nullable=False, default="")
    knowledge_gaps = Column(String, nullable=False, default="")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    topic = relationship("StudyTopic", back_populates="sessions")
    review_schedule = relationship("StudyReviewSchedule", back_populates="session", uselist=False,
                                   cascade="all, delete-orphan")

    @property
    def scheduling_mode(self):
        # Existing sessions retain their manually chosen intervals.
        return self.review_schedule.mode if self.review_schedule else "manual"



class StudyAttachment(Base):
    __tablename__ = "study_attachments"

    id = Column(Integer, primary_key=True)
    topic_id = Column(Integer, ForeignKey("study_topics.id"), nullable=False, index=True)
    session_id = Column(Integer, ForeignKey("study_sessions.id"), nullable=True, index=True)
    filename = Column(String(255), nullable=False)
    storage_name = Column(String(80), nullable=False, unique=True)
    content_type = Column(String(50), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    topic = relationship("StudyTopic", back_populates="attachments")


class StudyReviewSchedule(Base):
    __tablename__ = "study_review_schedules"

    session_id = Column(Integer, ForeignKey("study_sessions.id"), primary_key=True)
    mode = Column(String(16), nullable=False)
    algorithm_version = Column(String(32), nullable=False, default="fsrs-6/6.3.4")
    session = relationship("StudySession", back_populates="review_schedule")
