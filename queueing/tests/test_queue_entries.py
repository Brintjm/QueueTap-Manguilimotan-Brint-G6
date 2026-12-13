import datetime
from unittest import mock

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from queueing import services
from queueing.models import QueueEntry, ServiceCounter
from queueing.services import TransitionError

PW = 'Zx-9271-qwerty-test'
S = QueueEntry.Status


def make_user(name, role=User.Role.CUSTOMER):
    return User.objects.create_user(
        username=name, email=f'{name}@x.test', password=PW, full_name=name, role=role)


class Base(TestCase):
    def setUp(self):
        self.counter = ServiceCounter.objects.create(counter_name='A')
        self.other = ServiceCounter.objects.create(counter_name='B')
        self.cust = make_user('c1')
        self.cust2 = make_user('c2')
        self.staff = make_user('st', User.Role.STAFF)

    def entry(self, user=None, counter=None, status=S.WAITING, number=None, date=None):
        counter = counter or self.counter
        date = date or timezone.localdate()
        number = number or (QueueEntry.objects.filter(counter=counter, queue_date=date).count() + 1)
        return QueueEntry.objects.create(
            user=user or make_user(f'u{QueueEntry.objects.count()}'), counter=counter,
            queue_date=date, queue_number=number, status=status)


class JoinTests(Base):
    def test_actor_without_role_is_rejected(self):
        for actor in (None, object()):
            with self.assertRaises(TransitionError):
                services.join(actor, self.counter)

    def test_join_assigns_sequential_numbers(self):
        a = services.join(self.cust, self.counter)
        b = services.join(self.cust2, self.counter)
        self.assertEqual((a.queue_number, b.queue_number), (1, 2))
        self.assertEqual((a.status, a.queue_date), (S.WAITING, timezone.localdate()))

    def test_numbers_per_counter_and_per_date(self):
        services.join(self.cust, self.counter)
        self.assertEqual(services.join(self.cust, self.other).queue_number, 1)
        tomorrow = timezone.localdate() + datetime.timedelta(days=1)
        with mock.patch('queueing.services.timezone.localdate', return_value=tomorrow):
            self.assertEqual(services.join(self.cust2, self.counter).queue_number, 1)

    def test_number_not_reused_after_cancel(self):
        a = services.join(self.cust, self.counter)
        services.cancel(a, self.cust)
        self.assertEqual(services.join(self.cust, self.counter).queue_number, 2)

    def test_duplicate_active_rejected(self):
        services.join(self.cust, self.counter)
        with self.assertRaisesMessage(TransitionError, 'already have an active ticket'):
            services.join(self.cust, self.counter)
        self.assertEqual(QueueEntry.objects.count(), 1)

    def test_rejoin_after_final_status_and_other_counter_ok(self):
        a = services.join(self.cust, self.counter)
        services.join(self.cust, self.other)
        services.cancel(a, self.cust)
        self.assertEqual(services.join(self.cust, self.counter).queue_number, 2)

    def test_inactive_counter_rejected(self):
        self.counter.is_active = False
        self.counter.save()
        with self.assertRaises(TransitionError):
            services.join(self.cust, self.counter)
        self.assertFalse(QueueEntry.objects.exists())

    def test_staff_cannot_join(self):
        with self.assertRaises(TransitionError):
            services.join(self.staff, self.counter)


class ValidTransitionTests(Base):
    def test_full_happy_path_t2_t3_t4(self):
        e = services.join(self.cust, self.counter)
        e = services.call_next(self.counter, self.staff)
        self.assertEqual((e.status, e.called_by), (S.CALLED, self.staff))
        self.assertIsNotNone(e.called_at)
        e = services.start_serving(e, self.staff)
        self.assertEqual(e.status, S.SERVING)
        self.assertIsNotNone(e.serving_at)
        e = services.complete(e, self.staff)
        self.assertEqual(e.status, S.COMPLETED)
        self.assertIsNotNone(e.completed_at)

    def test_t5_missed(self):
        e = self.entry(status=S.CALLED)
        e = services.mark_missed(e, self.staff)
        self.assertEqual(e.status, S.MISSED)
        self.assertIsNotNone(e.closed_at)

    def test_t6_customer_cancel_own_waiting(self):
        e = services.cancel(services.join(self.cust, self.counter), self.cust)
        self.assertEqual(e.status, S.CANCELLED)
        self.assertIsNotNone(e.closed_at)

    def test_t6_staff_cancel_waiting(self):
        e = services.cancel(self.entry(), self.staff)
        self.assertEqual(e.status, S.CANCELLED)

    def test_t7_t8_staff_cancel(self):
        for st in (S.CALLED, S.SERVING):
            e = services.cancel(self.entry(status=st), self.staff)
            self.assertEqual(e.status, S.CANCELLED)
            self.assertIsNotNone(e.closed_at)

    def test_call_next_is_lowest_waiting_number(self):
        e1 = self.entry(number=1)
        e2 = self.entry(number=2)
        e3 = self.entry(number=3)
        services.cancel(e1, self.staff)
        self.assertEqual(services.call_next(self.counter, self.staff).pk, e2.pk)
        e3.refresh_from_db()
        self.assertEqual(e3.status, S.WAITING)


class ForbiddenTransitionTests(Base):
    def assertRejected(self, fn, entry, actor):
        before = QueueEntry.objects.get(pk=entry.pk)
        with self.assertRaises(TransitionError):
            fn(entry, actor)
        after = QueueEntry.objects.get(pk=entry.pk)
        for f in ('status', 'called_at', 'serving_at', 'completed_at', 'closed_at', 'called_by_id'):
            self.assertEqual(getattr(before, f), getattr(after, f), f)

    def test_start_serving_only_from_called(self):
        for st in (S.WAITING, S.SERVING, S.COMPLETED, S.MISSED, S.CANCELLED):
            self.assertRejected(services.start_serving, self.entry(status=st), self.staff)

    def test_complete_only_from_serving(self):
        for st in (S.WAITING, S.CALLED, S.COMPLETED, S.MISSED, S.CANCELLED):
            self.assertRejected(services.complete, self.entry(status=st), self.staff)

    def test_missed_only_from_called(self):
        for st in (S.WAITING, S.SERVING, S.COMPLETED, S.MISSED, S.CANCELLED):
            self.assertRejected(services.mark_missed, self.entry(status=st), self.staff)

    def test_cancel_from_final_rejected(self):
        for st in (S.COMPLETED, S.MISSED, S.CANCELLED):
            self.assertRejected(services.cancel, self.entry(status=st), self.staff)

    def test_customer_cannot_cancel_called_or_serving(self):
        for st in (S.CALLED, S.SERVING):
            e = self.entry(user=self.cust, status=st)
            self.assertRejected(services.cancel, e, self.cust)
            e.delete()

    def test_customer_cannot_cancel_others_ticket(self):
        self.assertRejected(services.cancel, self.entry(user=self.cust2), self.cust)

    def test_customer_cannot_use_staff_transitions(self):
        e = self.entry(user=self.cust)
        self.assertRejected(services.start_serving, e, self.cust)
        self.assertRejected(services.complete, e, self.cust)
        self.assertRejected(services.mark_missed, e, self.cust)
        with self.assertRaises(TransitionError):
            services.call_next(self.counter, self.cust)
        e.refresh_from_db()
        self.assertEqual(e.status, S.WAITING)

    def test_call_next_blocked_when_one_already_called(self):
        self.entry(status=S.CALLED)
        w = self.entry()
        with self.assertRaises(TransitionError):
            services.call_next(self.counter, self.staff)
        w.refresh_from_db()
        self.assertEqual(w.status, S.WAITING)

    def test_call_next_nothing_waiting(self):
        with self.assertRaises(TransitionError):
            services.call_next(self.counter, self.staff)

    def test_start_serving_blocked_when_another_serving(self):
        self.entry(status=S.SERVING)
        c = self.entry(status=S.CALLED)
        self.assertRejected(services.start_serving, c, self.staff)

    def test_stale_object_cannot_override_status(self):
        e = self.entry(status=S.CALLED)
        stale = QueueEntry.objects.get(pk=e.pk)
        services.mark_missed(e, self.staff)
        with self.assertRaises(TransitionError):
            services.start_serving(stale, self.staff)
        e.refresh_from_db()
        self.assertEqual(e.status, S.MISSED)


class ConstraintTests(Base):
    def assertDbRejects(self, **kw):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.entry(**kw)

    def test_br04_one_active_per_user_counter_date(self):
        self.entry(user=self.cust)
        self.assertDbRejects(user=self.cust, number=2)

    def test_br04_allows_after_final_and_other_counter(self):
        self.entry(user=self.cust, status=S.CANCELLED)
        self.entry(user=self.cust, number=2)
        self.entry(user=self.cust, counter=self.other)

    def test_br09_one_serving(self):
        self.entry(status=S.SERVING)
        self.assertDbRejects(status=S.SERVING, number=2)

    def test_br18_one_called(self):
        self.entry(status=S.CALLED)
        self.assertDbRejects(status=S.CALLED, number=2)

    def test_br06_unique_number(self):
        self.entry(number=1)
        self.assertDbRejects(number=1, status=S.COMPLETED)

    def test_queue_number_positive(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            QueueEntry.objects.create(user=self.cust, counter=self.counter,
                                      queue_date=timezone.localdate(), queue_number=0)

    def test_status_check(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.entry(status='BOGUS')

    def test_called_by_staff_null_default(self):
        self.assertIsNone(self.entry().called_by)


class PositionTests(Base):
    def test_position_counts_only_earlier_waiting(self):
        e1, e2, e3 = self.entry(), self.entry(), self.entry()
        self.entry(counter=self.other)
        self.assertEqual([e.position() for e in (e1, e2, e3)], [1, 2, 3])
        services.cancel(e1, self.staff)
        self.assertEqual(e3.position(), 2)
        e2.status = S.CALLED
        e2.save()
        self.assertEqual(e3.position(), 1)
        self.assertIsNone(e2.position())

    def test_position_ignores_other_dates(self):
        yesterday = timezone.localdate() - datetime.timedelta(days=1)
        self.entry(date=yesterday)
        self.assertEqual(self.entry().position(), 1)


class CustomerViewTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.cust)

    def test_counters_list_shows_active_with_stats(self):
        self.other.is_active = False
        self.other.save()
        self.entry(number=1, status=S.SERVING)
        self.entry()
        r = self.client.get(reverse('customer_counters'))
        self.assertContains(r, 'A')
        row = r.context['rows'][0]
        self.assertEqual((row['serving'], row['waiting']), (1, 1))
        self.assertEqual(len(r.context['rows']), 1)

    def test_join_post_creates_ticket_and_shows_it(self):
        r = self.client.post(reverse('join_queue', args=[self.counter.pk]), follow=True)
        e = QueueEntry.objects.get()
        self.assertRedirects(r, reverse('ticket_detail', args=[e.pk]))
        self.assertContains(r, 'Your number is 1')
        self.assertEqual(r.context['position'], 1)

    def test_join_get_not_allowed(self):
        self.assertEqual(self.client.get(reverse('join_queue', args=[self.counter.pk])).status_code, 405)

    def test_join_duplicate_and_inactive_show_error(self):
        url = reverse('join_queue', args=[self.counter.pk])
        self.client.post(url)
        r = self.client.post(url, follow=True)
        self.assertContains(r, 'already have an active ticket')
        self.assertEqual(QueueEntry.objects.count(), 1)
        self.other.is_active = False
        self.other.save()
        r = self.client.post(reverse('join_queue', args=[self.other.pk]), follow=True)
        self.assertContains(r, 'not accepting new customers')

    def test_cancel_own_and_post_only(self):
        e = services.join(self.cust, self.counter)
        url = reverse('ticket_cancel', args=[e.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        r = self.client.post(url, follow=True)
        self.assertContains(r, 'cancelled')
        e.refresh_from_db()
        self.assertEqual(e.status, S.CANCELLED)

    def test_cancel_after_called_shows_error(self):
        e = self.entry(user=self.cust, status=S.CALLED)
        r = self.client.post(reverse('ticket_cancel', args=[e.pk]), follow=True)
        self.assertContains(r, 'already been called')
        e.refresh_from_db()
        self.assertEqual(e.status, S.CALLED)

    def test_other_customers_ticket_404(self):
        e = self.entry(user=self.cust2)
        self.assertEqual(self.client.get(reverse('ticket_detail', args=[e.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('ticket_cancel', args=[e.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('ticket_status', args=[e.pk])).status_code, 404)
        e.refresh_from_db()
        self.assertEqual(e.status, S.WAITING)

    def test_history_lists_only_own(self):
        mine = self.entry(user=self.cust, status=S.COMPLETED)
        theirs = self.entry(user=self.cust2)
        r = self.client.get(reverse('queue_history'))
        self.assertEqual(list(r.context['entries']), [mine])
        self.assertNotIn(theirs, r.context['entries'])

    def test_dashboard_shows_active_ticket_and_nav(self):
        e = services.join(self.cust, self.counter)
        r = self.client.get(reverse('customer_dashboard'))
        self.assertContains(r, reverse('ticket_detail', args=[e.pk]))
        self.assertContains(r, reverse('customer_counters'))
        self.assertContains(r, reverse('queue_history'))

    def test_dashboard_without_ticket(self):
        self.assertContains(self.client.get(reverse('customer_dashboard')), 'no active ticket')


class PollingTests(Base):
    def test_json_for_owner(self):
        self.entry(number=1, status=S.SERVING)
        e = self.entry(user=self.cust)
        self.client.force_login(self.cust)
        d = self.client.get(reverse('ticket_status', args=[e.pk])).json()
        self.assertEqual((d['status'], d['queue_number'], d['position'], d['serving']),
                         ('WAITING', 2, 1, 1))

    def test_position_null_when_not_waiting(self):
        e = self.entry(user=self.cust, status=S.CALLED)
        self.client.force_login(self.cust)
        d = self.client.get(reverse('ticket_status', args=[e.pk])).json()
        self.assertIsNone(d['position'])
        self.assertIsNone(d['serving'])

    def test_anonymous_redirected(self):
        e = self.entry(user=self.cust)
        r = self.client.get(reverse('ticket_status', args=[e.pk]))
        self.assertEqual(r.status_code, 302)
        self.assertIn('/login/', r['Location'])

    def test_staff_gets_404(self):
        e = self.entry(user=self.cust)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse('ticket_status', args=[e.pk])).status_code, 404)

    def test_staff_role_cannot_poll_a_staff_owned_ticket(self):
        e = self.entry(user=self.staff)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse('ticket_status', args=[e.pk])).status_code, 404)


class AccessTests(Base):
    CUSTOMER_URLS = [('customer_counters', []), ('queue_history', []), ('customer_dashboard', [])]

    def test_anonymous_redirected_to_login(self):
        for name, args in self.CUSTOMER_URLS + [('ticket_detail', [1])]:
            r = self.client.get(reverse(name, args=args))
            self.assertEqual(r.status_code, 302, name)
            self.assertIn('/login/', r['Location'])
        self.assertEqual(self.client.post(reverse('join_queue', args=[1])).status_code, 302)

    def test_staff_blocked_from_customer_urls(self):
        self.client.force_login(self.staff)
        e = self.entry(user=self.cust)
        for name, args in self.CUSTOMER_URLS + [('ticket_detail', [e.pk])]:
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 403, name)
        self.assertEqual(self.client.post(reverse('join_queue', args=[self.counter.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse('ticket_cancel', args=[e.pk])).status_code, 403)

    def test_customer_blocked_from_staff_urls(self):
        self.client.force_login(self.cust)
        self.assertEqual(self.client.get(reverse('counter_list')).status_code, 403)
        self.assertEqual(self.client.get(reverse('staff_dashboard')).status_code, 403)
