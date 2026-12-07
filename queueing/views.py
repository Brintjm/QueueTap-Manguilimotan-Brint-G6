from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import User

from .forms import ServiceCounterForm
from .models import ServiceCounter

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
