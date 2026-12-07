from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import User

from .forms import ServiceCounterForm
from . import services
from .models import QueueEntry, ServiceCounter

staff_only = role_required(User.Role.STAFF)


@staff_only
def counter_list(request):
    return render(request, 'queueing/counter_list.html', {'counters': ServiceCounter.objects.all()})


def _save_form(request, instance, title, ok_msg):
    form = ServiceCounterForm(request.POST or None, instance=instance)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, ok_msg)
        return redirect('counter_list')
    return render(request, 'queueing/counter_form.html', {'form': form, 'title': title})


@staff_only
def counter_create(request):
    return _save_form(request, None, 'New counter', 'Counter created.')


@staff_only
def counter_edit(request, pk):
    return _save_form(request, get_object_or_404(ServiceCounter, pk=pk), 'Edit counter', 'Counter updated.')


@staff_only
@require_POST
def counter_toggle(request, pk):
    c = get_object_or_404(ServiceCounter, pk=pk)
    c.is_active = not c.is_active
    c.save(update_fields=['is_active'])
    messages.success(request, f'{c} {"activated" if c.is_active else "deactivated"}.')
    return redirect('counter_list')


@staff_only
@require_POST
def counter_delete(request, pk):
    c = get_object_or_404(ServiceCounter, pk=pk)
    if c.has_entries():
        messages.error(request, f'{c} has queue entries and cannot be deleted. Deactivate it instead.')
    else:
        c.delete()
        messages.success(request, f'{c} deleted.')
    return redirect('counter_list')


# ---- Customer views ----
customer_only = role_required(User.Role.CUSTOMER)


def _serving_number(counter_id, date):
    return (QueueEntry.objects.filter(counter=counter_id, queue_date=date, status=QueueEntry.Status.SERVING)
            .values_list('queue_number', flat=True).first())


def _own_entry(request, pk):
    return get_object_or_404(QueueEntry.objects.select_related('counter'), pk=pk, user=request.user)


@customer_only
def customer_counters(request):
    today = timezone.localdate()
    rows = [
        {'counter': c,
         'serving': _serving_number(c.pk, today),
         'waiting': c.entries.filter(queue_date=today, status=QueueEntry.Status.WAITING).count()}
        for c in ServiceCounter.objects.filter(is_active=True)]
    return render(request, 'queueing/customer_counters.html', {'rows': rows})


@customer_only
@require_POST
def join_queue(request, pk):
    counter = get_object_or_404(ServiceCounter, pk=pk)
    try:
        entry = services.join(request.user, counter)
    except services.TransitionError as e:
        messages.error(request, str(e))
        return redirect('customer_counters')
    messages.success(request, f'You joined the queue. Your number is {entry.queue_number}.')
    return redirect('ticket_detail', pk=entry.pk)


@customer_only
def ticket_detail(request, pk):
    entry = _own_entry(request, pk)
    return render(request, 'queueing/ticket_detail.html', {
        'entry': entry, 'position': entry.position(),
        'serving': _serving_number(entry.counter_id, entry.queue_date)})


@customer_only
@require_POST
def ticket_cancel(request, pk):
    entry = _own_entry(request, pk)
    try:
        services.cancel(entry, request.user)
        messages.success(request, 'Your ticket was cancelled.')
    except services.TransitionError as e:
        messages.error(request, str(e))
    return redirect('ticket_detail', pk=entry.pk)


@login_required
def ticket_status(request, pk):
    """Polling endpoint: own ticket only (404 for anyone else, including staff)."""
    entry = _own_entry(request, pk)
    return JsonResponse({
        'status': entry.status, 'status_display': entry.get_status_display(),
        'queue_number': entry.queue_number, 'position': entry.position(),
        'serving': _serving_number(entry.counter_id, entry.queue_date)})


@customer_only
def queue_history(request):
    entries = QueueEntry.objects.filter(user=request.user).select_related('counter').order_by('-created_at')
    return render(request, 'queueing/queue_history.html', {'entries': entries})
