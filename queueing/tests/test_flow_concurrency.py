import threading

from django.db import connection
from django.test import Client, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from queueing import services
from queueing.models import QueueEntry, ServiceCounter
from queueing.services import TransitionError
from queueing.tests.test_queue_entries import PW, S, make_user


class ConcurrentJoinTests(TransactionTestCase):
    """BR-05/06: simultaneous joins get distinct sequential numbers, no error shown."""

    def test_parallel_joins_get_unique_sequential_numbers(self):
        counter = ServiceCounter.objects.create(counter_name='A')
        users = [make_user(f'u{i}') for i in range(8)]
        barrier, results, errors = threading.Barrier(len(users)), [], []

        def go(user):
            try:
                barrier.wait()
                results.append(services.join(user, counter).queue_number)
            except Exception as e:  # noqa: BLE001 - any failure is a test failure
                errors.append(e)
            finally:
                connection.close()

        threads = [threading.Thread(target=go, args=(u,)) for u in users]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(errors, [])
        self.assertEqual(sorted(results), list(range(1, 9)))


class EndToEndFlowTests(TransactionTestCase):
    """Real HTTP-level flow: customer joins, staff calls/serves/completes, customer rejoins."""

    def test_join_call_serve_complete_then_rejoin(self):
        counter = ServiceCounter.objects.create(counter_name='A')
        make_user('cust')
        make_user('staff1', User.Role.STAFF)
        cust, staff = Client(), Client()
        self.assertTrue(cust.login(username='cust@x.test', password=PW))
        self.assertTrue(staff.login(username='staff1@x.test', password=PW))
        join = reverse('join_queue', args=[counter.pk])

        cust.post(join)
        e = QueueEntry.objects.get()
        self.assertEqual((e.queue_number, e.status), (1, S.WAITING))
        again = cust.post(join, follow=True)  # BR-04
        self.assertEqual(QueueEntry.objects.count(), 1)
        self.assertContains(again, 'already have an active ticket')

        staff.post(reverse('console_call_next', args=[counter.pk]))
        e.refresh_from_db()
        self.assertEqual(e.status, S.CALLED)
        staff.post(reverse('console_entry_action', args=[e.pk, 'serve']))
        staff.post(reverse('console_entry_action', args=[e.pk, 'complete']))
        e.refresh_from_db()
        self.assertEqual(e.status, S.COMPLETED)
        self.assertIsNotNone(e.completed_at)

        cust.post(join)  # BR-04: allowed after COMPLETED
        self.assertEqual(QueueEntry.objects.filter(status=S.WAITING).get().queue_number, 2)


class MissedIsFinalTests(TransactionTestCase):
    """BR-11: no service or console action moves MISSED back to WAITING."""

    def test_missed_cannot_return_to_waiting(self):
        counter = ServiceCounter.objects.create(counter_name='A')
        staff = make_user('s', User.Role.STAFF)
        e = QueueEntry.objects.create(user=make_user('c'), counter=counter,
                                      queue_date=timezone.localdate(),
                                      queue_number=1, status=S.MISSED)
        for fn in (services.start_serving, services.complete,
                   services.mark_missed, services.cancel):
            with self.assertRaises(TransitionError):
                fn(e, staff)
        c = Client()
        c.force_login(staff)
        for action in ('call', 'wait', 'waiting', 'requeue'):
            c.post(reverse('console_entry_action', args=[e.pk, action]))
        e.refresh_from_db()
        self.assertEqual(e.status, S.MISSED)
