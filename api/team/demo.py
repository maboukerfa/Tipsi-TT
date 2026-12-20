"""Sample data, so the dashboard is not empty on first start."""

import random
from datetime import date, datetime, time, timedelta
from uuid import uuid4

from django.contrib.auth.models import User
from django.utils import timezone
from django.utils.text import slugify

from team.models import Attendance, Member
from team.services import add_member, add_team, mark_present
from tips.day import DAY_START, Shift, business_day, shift_at, shifts, today
from tips.models import EventKind, Tip, TipEvent, TipStatus

USERNAME = "gerant"

TEAMS = {
    "Serveurs": [("Ana", "Martin"), ("Bob", "Petit"), ("Chloé", "Durand")],
    "Cuisine": [("David", "Leroy")],
}
START_DATE = date(2026, 1, 5)

# Accounts of a bank that does not exist. The simulator refuses Chloé's, and
# David has not given any, so a payout shows every case.
IBANS = {
    "Ana": "FR7699999000010000000018933",
    "Bob": "FR7699999000010000000024559",
    "Chloé": "FR7699999000010000000099928",
}

# Ana works both shifts.
PRESENT = {
    Shift.MORNING: ["Ana", "Chloé"],
    Shift.EVENING: ["Ana", "Bob", "David"],
}

# The last one is after midnight, and still belongs to that evening.
TIPS_YESTERDAY = [
    (time(12, 40), 500, TipStatus.CONFIRMED),
    (time(13, 5), 1250, TipStatus.CONFIRMED),
    (time(20, 15), 2000, TipStatus.REFUSED),
    (time(0, 30), 850, TipStatus.CONFIRMED),
]

# (minutes ago, cents, status)
TIPS_TODAY = [
    (25, 1000, TipStatus.CONFIRMED),
    (17, 350, TipStatus.CONFIRMED),
    (8, 500, TipStatus.REFUSED),
    (1, 1500, TipStatus.PENDING),
]

# Older days, drawn at random but the same at every install.
HISTORY_DAYS = 90
PLANNED_DAYS = 14
HISTORY_SEED = 2026
HISTORY_CENTS = [200, 350, 500, 500, 1000, 1000, 1250, 2000]
MONDAY = 0

# Each tip's history, like the simulator makes it: the result a few seconds
# later, some sent twice, a few webhooks lost for good and found by the
# reconciler.
EVENTS_SEED = 2027
WEBHOOK_DELAY = timedelta(seconds=3)
DUPLICATE_DELAY = timedelta(milliseconds=40)
RECONCILE_DELAY = timedelta(seconds=75)
DUPLICATE_SHARE = 0.1
RECONCILED_SHARE = 0.05


def create_manager(password):
    """Once only: a restart must not bring back an old password."""
    if User.objects.filter(username=USERNAME).exists():
        return

    User.objects.create_user(USERNAME, password=password)


def load_sample():
    """Only into an empty team, so it never mixes with real data."""
    if Member.objects.exists():
        return

    members = {}
    for team_name, people in TEAMS.items():
        team = add_team(team_name)
        for first_name, last_name in people:
            member = add_member(
                first_name=first_name,
                last_name=last_name,
                email=f"{slugify(first_name)}@example.com",
                start_date=START_DATE,
                team=team,
                iban=IBANS.get(first_name, ""),
            )
            members[first_name] = member.id

    for shift in shifts():
        for name in PRESENT[shift]:
            mark_present(members[name], today() - timedelta(days=1), shift)
            mark_present(members[name], today(), shift)

    rng = random.Random(EVENTS_SEED)
    yesterday = _day_start(today() - timedelta(days=1))
    for clock, cents, status in TIPS_YESTERDAY:
        _add_tip(_next_time(yesterday, clock), cents, status, rng)

    # Started at 05:10, "25 minutes ago" would be yesterday.
    now = timezone.now()
    for minutes, cents, status in TIPS_TODAY:
        _add_tip(max(now - timedelta(minutes=minutes), _day_start(today())), cents, status, rng)

    _add_history(list(members.values()))


def _add_history(member_ids):
    rng = random.Random(HISTORY_SEED)
    events_rng = random.Random(EVENTS_SEED)
    tips, attendance, events = [], [], []

    for days_ago in range(-PLANNED_DAYS, HISTORY_DAYS):
        day = today() - timedelta(days=days_ago)
        if day.weekday() == MONDAY or days_ago in (0, 1):
            continue  # closed, or filled above

        for shift in shifts():
            for member_id in rng.sample(member_ids, rng.randint(1, 3)):
                attendance.append(Attendance(member_id=member_id, day=day, shift=shift))

        if days_ago < 0:
            continue  # planned only

        # From 12:00 to midnight. One tip in ten is refused.
        for _ in range(rng.randint(2, 8)):
            moment = _day_start(day) + timedelta(minutes=rng.randint(7 * 60, 19 * 60))
            status = TipStatus.REFUSED if rng.randint(1, 10) == 1 else TipStatus.CONFIRMED
            tip = _tip(moment, rng.choice(HISTORY_CENTS), status)
            tips.append(tip)
            events += _events(tip, events_rng)

    Attendance.objects.bulk_create(attendance)
    Tip.objects.bulk_create(tips)
    TipEvent.objects.bulk_create(events)


def _day_start(day):
    return datetime.combine(day, time(), timezone.get_default_timezone()) + DAY_START


def _next_time(start, clock):
    """The first time the clock shows this after the day starts."""
    moment = datetime.combine(start.date(), clock, start.tzinfo)
    return moment if moment >= start else moment + timedelta(days=1)


def _add_tip(created_at, cents, status, rng):
    tip = _tip(created_at, cents, status)
    events = _events(tip, rng)
    tip.save()
    TipEvent.objects.bulk_create(events)


def _tip(created_at, cents, status):
    return Tip(
        id=uuid4(),
        amount_cents=cents,
        status=status,
        day=business_day(created_at),
        shift=shift_at(created_at),
        created_at=created_at,
        settled_at=None if status == TipStatus.PENDING else created_at,
        requested_at=created_at,
    )


def _events(tip, rng):
    """The tip's history. Moves settled_at to the moment the result came."""
    requested = TipEvent(tip=tip, kind=EventKind.REQUESTED, at=tip.created_at)
    if tip.status == TipStatus.PENDING:
        return [requested]

    if rng.random() < RECONCILED_SHARE:
        tip.settled_at = tip.created_at + RECONCILE_DELAY
        return [requested, _event(tip, EventKind.RECONCILED, tip.settled_at)]

    tip.settled_at = tip.created_at + WEBHOOK_DELAY
    events = [requested, _event(tip, EventKind.WEBHOOK, tip.settled_at)]
    if rng.random() < DUPLICATE_SHARE:
        events.append(_event(tip, EventKind.DUPLICATE, tip.settled_at + DUPLICATE_DELAY))

    return events


def _event(tip, kind, at):
    return TipEvent(tip=tip, kind=kind, outcome=tip.status, at=at)
