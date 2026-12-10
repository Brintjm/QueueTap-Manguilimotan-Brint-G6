from django.urls import reverse

from accounts.models import User
from queueing.models import QueueEntry
from queueing.tests.test_queue_entries import Base, S


class ConsoleBase(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.staff)

    def post(self, name, *args):
        return self.client.post(reverse(name, args=args), follow=True)

    def act(self, e, action):
        return self.post('console_entry_action', e.pk, action)

    def status(self, e):
        e.refresh_from_db()
        return e.status

    def msgs(self, r):
        return [str(m) for m in r.context['messages']]


class ButtonTests(ConsoleBase):
    def test_call_next_picks_lowest_waiting_fifo(self):
        a, b = self.entry(number=1), self.entry(number=2)
        self.entry(number=3)
        r = self.post('console_call_next', self.counter.pk)
        self.assertEqual((self.status(a), self.status(b)), (S.CALLED, S.WAITING))
        self.assertRedirects(r, reverse('console', args=[self.counter.pk]))
        self.assertIn('Called number 1.', self.msgs(r))

    def test_call_next_skips_cancelled_head(self):
        self.entry(number=1, status=S.CANCELLED)
        b = self.entry(number=2)
        self.post('console_call_next', self.counter.pk)
        self.assertEqual(self.status(b), S.CALLED)

    def test_second_call_rejected_while_called(self):
        a, b = self.entry(number=1), self.entry(number=2)
        self.post('console_call_next', self.counter.pk)
        r = self.post('console_call_next', self.counter.pk)
        self.assertEqual((self.status(a), self.status(b)), (S.CALLED, S.WAITING))
        self.assertIn('Another customer is already called at this counter.', self.msgs(r))

    def test_call_next_empty_queue(self):
        self.assertIn('No customers are waiting.', self.msgs(self.post('console_call_next', self.counter.pk)))

    def test_full_flow_call_serve_complete(self):
        e = self.entry()
        self.post('console_call_next', self.counter.pk)
        self.assertIn('Started serving.', self.msgs(self.act(e, 'serve')))
        self.assertEqual(self.status(e), S.SERVING)
        self.assertIn('Marked completed.', self.msgs(self.act(e, 'complete')))
        self.assertEqual(self.status(e), S.COMPLETED)

    def test_miss(self):
        e = self.entry(status=S.CALLED)
        self.assertIn('Marked missed.', self.msgs(self.act(e, 'miss')))
        self.assertEqual(self.status(e), S.MISSED)

    def test_cancel_from_waiting_called_serving(self):
        for st, n in ((S.WAITING, 1), (S.CALLED, 2), (S.SERVING, 3)):
            e = self.entry(status=st, number=n)
            self.assertIn('Ticket cancelled.', self.msgs(self.act(e, 'cancel')))
            self.assertEqual(self.status(e), S.CANCELLED)

    def test_serve_rejected_while_another_serving(self):
        self.entry(status=S.SERVING, number=1)
        b = self.entry(status=S.CALLED, number=2)
        r = self.act(b, 'serve')
        self.assertEqual(self.status(b), S.CALLED)
        self.assertIn('Another customer is already being served at this counter.', self.msgs(r))

    def test_wrong_state_rejected_entry_unchanged(self):
        w = self.entry(number=1)
        c = self.entry(status=S.CALLED, number=2)
        s = self.entry(status=S.SERVING, number=3)
        d = self.entry(status=S.COMPLETED, number=4)
        for e, action, st in ((w, 'serve', S.WAITING), (w, 'complete', S.WAITING), (w, 'miss', S.WAITING),
                              (c, 'complete', S.CALLED), (s, 'miss', S.SERVING),
                              (d, 'cancel', S.COMPLETED), (d, 'serve', S.COMPLETED)):
            r = self.act(e, action)
            self.assertEqual(self.status(e), st)
            self.assertTrue(self.msgs(r))
            self.assertTrue(all('error' in m.tags for m in r.context['messages']))

    def test_any_staff_manages_any_counter(self):
        e = self.entry(counter=self.other)
        other_staff = User.objects.create_user(
            username='st2', email='st2@x.test', password='x', full_name='s2', role=User.Role.STAFF)
        self.client.force_login(other_staff)
        self.post('console_call_next', self.other.pk)
        self.assertEqual(self.status(e), S.CALLED)

    def test_inactive_counter_still_processable(self):
        self.counter.is_active = False
        self.counter.save()
        e = self.entry()
        self.assertEqual(self.client.get(reverse('console', args=[self.counter.pk])).status_code, 200)
        self.post('console_call_next', self.counter.pk)
        self.assertEqual(self.status(e), S.CALLED)

    def test_unknown_action_404(self):
        e = self.entry()
        self.assertEqual(self.client.post(reverse('console_entry_action', args=[e.pk, 'nope'])).status_code, 404)

    def test_get_on_post_only_is_405(self):
        e = self.entry()
        urls = [reverse('console_call_next', args=[self.counter.pk])] + [
            reverse('console_entry_action', args=[e.pk, a]) for a in ('serve', 'complete', 'miss', 'cancel')]
        for u in urls:
            self.assertEqual(self.client.get(u).status_code, 405)
        self.assertEqual(self.status(e), S.WAITING)


class ConsolePageTests(ConsoleBase):
    def test_groups_today_only_and_counts(self):
        import datetime
        from django.utils import timezone
        self.entry(number=1)
        self.entry(number=2, status=S.SERVING)
        self.entry(number=3, date=timezone.localdate() - datetime.timedelta(days=1))
        r = self.client.get(reverse('console', args=[self.counter.pk]))
        self.assertEqual((r.context['waiting'], r.context['serving']), (1, 2))
        self.assertEqual(sum(len(es) for _, es in r.context['groups']), 2)

    def test_index_redirects_to_dashboard(self):
        self.assertRedirects(self.client.get(reverse('console_index')), reverse('staff_dashboard'))

    def test_dashboard_overview(self):
        self.other.is_active = False
        self.other.save()
        self.entry(number=1)
        self.entry(number=2, status=S.SERVING)
        r = self.client.get(reverse('staff_dashboard'))
        rows = {x['counter'].pk: x for x in r.context['rows']}
        self.assertEqual((rows[self.counter.pk]['waiting'], rows[self.counter.pk]['serving']), (1, 2))
        self.assertContains(r, 'Inactive')
        self.assertContains(r, reverse('console', args=[self.counter.pk]))
        self.assertContains(r, reverse('counter_list'))

    def test_polling_json(self):
        self.entry(number=1)
        self.entry(number=2, status=S.SERVING)
        r = self.client.get(reverse('console_status', args=[self.counter.pk]))
        self.assertEqual(r.json(), {'serving': 2, 'waiting': 1, 'counts': {'WAITING': 1, 'SERVING': 1}})
        self.assertEqual(self.client.get(reverse('console_status', args=[999])).status_code, 404)


class AccessTests(Base):
    def urls(self):
        e = self.entry()
        return [reverse('console_index'), reverse('console', args=[self.counter.pk]),
                reverse('console_status', args=[self.counter.pk])], [
            reverse('console_call_next', args=[self.counter.pk]),
            reverse('console_entry_action', args=[e.pk, 'cancel'])], e

    def test_customer_gets_403(self):
        gets, posts, e = self.urls()
        self.client.force_login(self.cust)
        for u in gets:
            self.assertEqual(self.client.get(u).status_code, 403)
        for u in posts:
            self.assertEqual(self.client.post(u).status_code, 403)
        self.assertEqual(QueueEntry.objects.get(pk=e.pk).status, S.WAITING)

    def test_anonymous_redirected_to_login(self):
        gets, posts, _ = self.urls()
        for u in gets:
            self.assertRedirects(self.client.get(u), f'{reverse("login")}?next={u}')
        for u in posts:
            self.assertEqual(self.client.post(u).status_code, 302)

    def test_staff_blocked_from_customer_pages(self):
        e = self.entry()
        self.client.force_login(self.staff)
        for u in (reverse('customer_counters'), reverse('queue_history'), reverse('ticket_detail', args=[e.pk])):
            self.assertEqual(self.client.get(u).status_code, 403)
        self.assertEqual(self.client.post(reverse('join_queue', args=[self.counter.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse('ticket_cancel', args=[e.pk])).status_code, 403)
