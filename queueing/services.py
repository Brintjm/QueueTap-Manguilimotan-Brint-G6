"""All queue-entry status changes live here (SDD section 5, BR-15). Views never set status."""
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import User

from .models import QueueEntry, ServiceCounter

S = QueueEntry.Status
CUSTOMER, STAFF = User.Role.CUSTOMER, User.Role.STAFF


class TransitionError(Exception):
    """A rejected transition; str(e) is safe to show the user."""


# key: (from, to, roles allowed, timestamp field set). T1 (join) has no from-state.
TRANSITIONS = {
    'T2': (S.WAITING, S.CALLED, {STAFF}, 'called_at'),
    'T3': (S.CALLED, S.SERVING, {STAFF}, 'serving_at'),
    'T4': (S.SERVING, S.COMPLETED, {STAFF}, 'completed_at'),
    'T5': (S.CALLED, S.MISSED, {STAFF}, 'closed_at'),
    'T6': (S.WAITING, S.CANCELLED, {CUSTOMER, STAFF}, 'closed_at'),  # customer: own entry only
    'T7': (S.CALLED, S.CANCELLED, {STAFF}, 'closed_at'),
    'T8': (S.SERVING, S.CANCELLED, {STAFF}, 'closed_at'),
}
CANCEL_KEY = {S.WAITING: 'T6', S.CALLED: 'T7', S.SERVING: 'T8'}

# Friendly messages for constraint violations raised by a lost race.
_CONFLICT_MSG = {
    'uniq_active_entry_per_user': 'You already have an active ticket for this counter today.',
    'uniq_serving_per_counter': 'Another customer is already being served at this counter.',
    'uniq_called_per_counter': 'Another customer is already called at this counter.',
}


def _conflict(e):
    for name, msg in _CONFLICT_MSG.items():
        if name in str(e):
            return TransitionError(msg)
    return TransitionError('Could not complete that action. Please try again.')


def _need_role(actor, roles):
    if getattr(actor, 'role', None) not in roles:
        raise TransitionError('You are not allowed to do that.')  # BR-03 / BR-17


def join(user, counter):
    """T1: customer joins an active counter's queue for today (BR-04, BR-05, BR-16)."""
    _need_role(user, {CUSTOMER})
    today = timezone.localdate()
    try:
        with transaction.atomic():
            c = ServiceCounter.objects.select_for_update().get(pk=counter.pk)
            if not c.is_active:
                raise TransitionError('This counter is not accepting new customers.')
            if QueueEntry.objects.filter(user=user, counter=c, queue_date=today,
                                         status__in=QueueEntry.ACTIVE).exists():
                raise TransitionError('You already have an active ticket for this counter today.')
            last = (QueueEntry.objects.filter(counter=c, queue_date=today)
                    .order_by('-queue_number').values_list('queue_number', flat=True).first())
            return QueueEntry.objects.create(
                user=user, counter=c, queue_date=today, queue_number=(last or 0) + 1)
    except IntegrityError as e:
        raise _conflict(e)


def _apply(key, entry, actor):
    frm, to, roles, ts_field = TRANSITIONS[key]
    _need_role(actor, roles)
    now = timezone.now()
    fields = {'status': to, ts_field: now}
    if key == 'T2':
        fields['called_by'] = actor
    try:
        with transaction.atomic():
            # Guarded update: only succeeds if status is still the expected one (BR-15).
            if not QueueEntry.objects.filter(pk=entry.pk, status=frm).update(**fields):
                entry.refresh_from_db()
                raise TransitionError(f'Cannot change a {entry.status} ticket that way.')
    except IntegrityError as e:
        raise _conflict(e)
    entry.refresh_from_db()
    return entry


def call_next(counter, staff):
    """T2: call the lowest queue_number still WAITING today (BR-07, BR-08, BR-18)."""
    _need_role(staff, {STAFF})
    today = timezone.localdate()
    with transaction.atomic():
        c = ServiceCounter.objects.select_for_update().get(pk=counter.pk)
        if QueueEntry.objects.filter(counter=c, queue_date=today, status=S.CALLED).exists():
            raise TransitionError('Another customer is already called at this counter.')
        entry = (QueueEntry.objects.filter(counter=c, queue_date=today, status=S.WAITING)
                 .order_by('queue_number').first())
        if entry is None:
            raise TransitionError('No customers are waiting.')
        return _apply('T2', entry, staff)


def _locked(entry):
    # Serialise per counter so condition checks (BR-09) are race-free.
    return ServiceCounter.objects.select_for_update().get(pk=entry.counter_id)


def start_serving(entry, staff):
    """T3 (BR-09)."""
    _need_role(staff, {STAFF})
    with transaction.atomic():
        _locked(entry)
        if QueueEntry.objects.filter(counter=entry.counter_id, queue_date=entry.queue_date,
                                     status=S.SERVING).exists():
            raise TransitionError('Another customer is already being served at this counter.')
        return _apply('T3', entry, staff)


def complete(entry, staff):
    """T4 (BR-10)."""
    return _apply('T4', entry, staff)


def mark_missed(entry, staff):
    """T5."""
    return _apply('T5', entry, staff)


def cancel(entry, actor):
    """T6 (customer own WAITING, or staff), T7, T8 (staff only)."""
    _need_role(actor, {CUSTOMER, STAFF})
    actor_role = actor.role
    if actor_role == CUSTOMER and entry.user_id != actor.pk:
        raise TransitionError('You are not allowed to do that.')
    entry.refresh_from_db()
    key = CANCEL_KEY.get(entry.status)
    if key is None:
        raise TransitionError(f'A {entry.status} ticket cannot be cancelled.')
    if actor_role not in TRANSITIONS[key][2]:
        raise TransitionError('Your ticket has already been called; ask staff to cancel it.')
    return _apply(key, entry, actor)
