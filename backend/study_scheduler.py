"""Daily FSRS-6 scheduling, rebuilt from actual chronological recall history.

Pinned py-fsrs provides the memory model. Manual intervals affect due dates,
while every real rating still contributes to the next memory-state estimate.
No reviews are invented when dates are missed. See docs/STUDIES.md for sources.
"""
from datetime import datetime, time, timedelta, timezone
from fsrs import Card, Rating, Scheduler

ALGORITHM = 'FSRS-6'
PACKAGE_VERSION = '6.3.4'
DESIRED_RETENTION = 0.9
MAX_INTERVAL = 3650
RATINGS = {'again': Rating.Again, 'hard': Rating.Hard, 'good': Rating.Good, 'easy': Rating.Easy}


def scheduler():
    # Topics are tracked by calendar day; minute-level learning steps are not
    # represented by the data model. No fuzzing keeps previews and saves identical.
    return Scheduler(desired_retention=DESIRED_RETENTION, learning_steps=(),
                     relearning_steps=(), maximum_interval=MAX_INTERVAL, enable_fuzzing=False)


def review_time(day):
    # Treat local calendar dates as fixed UTC noon anchors, without converting
    # them across time zones. This makes an elapsed calendar day exactly 24h.
    return datetime.combine(day, time(12), timezone.utc)


def history_key(session):
    return session.studied_on, session.created_at, session.id


def apply_review(engine, card, session, recalculate=False):
    when = review_time(session.studied_on)
    card, _ = engine.review_card(card, RATINGS[session.result], review_datetime=when)
    suggested = max(1, min(MAX_INTERVAL, (card.due.date() - session.studied_on).days))
    if recalculate and session.scheduling_mode == 'automatic':
        session.interval_days = suggested
    # An explicit override remains in force without inventing a memory strength.
    card.due = when + timedelta(days=session.interval_days)
    return card


def recalculate_intervals(topic):
    engine = scheduler()
    card = Card(card_id=topic.id, due=review_time(topic.initial_review_date))
    for session in sorted(topic.sessions, key=history_key):
        card = apply_review(engine, card, session, recalculate=True)


def review_options(topic, studied_on, exclude=None):
    """Preview a new/replacement session at its exact position in history."""
    engine = scheduler()
    card = Card(card_id=topic.id, due=review_time(topic.initial_review_date))
    prior = []
    for session in sorted(topic.sessions, key=history_key):
        if exclude and session.id == exclude.id:
            continue
        if session.studied_on > studied_on:
            continue
        if exclude and session.studied_on == studied_on and (session.created_at, session.id) >= (exclude.created_at, exclude.id):
            continue
        card = apply_review(engine, card, session)
        prior.append(session)
    previous_due = card.due.date() if prior else topic.initial_review_date
    options = {}
    for result, rating in RATINGS.items():
        reviewed, _ = engine.review_card(card, rating, review_datetime=review_time(studied_on))
        interval = max(1, min(MAX_INTERVAL, (reviewed.due.date() - studied_on).days))
        options[result] = {'interval_days': interval, 'next_review_date': studied_on + timedelta(days=interval)}
    return {
        'algorithm': ALGORITHM, 'desired_retention': DESIRED_RETENTION,
        'studied_on': studied_on, 'previous_due_date': previous_due,
        'elapsed_days': (studied_on - prior[-1].studied_on).days if prior else None,
        'overdue_days': max(0, (studied_on - previous_due).days) if prior else 0,
        'options': options,
    }
