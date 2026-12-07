from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth import login
from django.shortcuts import redirect, render
from django.utils import timezone

from .decorators import role_required
from .forms import ProfileForm, RegistrationForm
from queueing.models import QueueEntry
from queueing.views import counter_rows

from .models import User


def home(request):
    """Send users to their role dashboard, anonymous users to login."""
    if not request.user.is_authenticated:
        return redirect('login')
    return redirect('staff_dashboard' if request.user.is_staff_role else 'customer_dashboard')


def register(request):
    if request.user.is_authenticated:
        return redirect('home')
    form = RegistrationForm(request.POST or None)
    if request.method == 'POST':
        if form.is_valid():
            user = form.save()
            login(request, user, backend='django.contrib.auth.backends.ModelBackend')
            messages.success(request, 'Welcome to QueueTap! Your account has been created.')
            return redirect('home')
        messages.error(request, 'Please correct the errors below.')
    return render(request, 'accounts/register.html', {'form': form})


@role_required(User.Role.CUSTOMER)
def customer_dashboard(request):
    active = QueueEntry.objects.filter(
        user=request.user, queue_date=timezone.localdate(),
        status__in=QueueEntry.ACTIVE).select_related('counter')
    return render(request, 'accounts/customer_dashboard.html', {'active': active})


@role_required(User.Role.STAFF)
def staff_dashboard(request):
    return render(request, 'accounts/staff_dashboard.html', {'rows': counter_rows()})


@login_required
def profile(request):
    return render(request, 'accounts/profile.html')


@login_required
def profile_edit(request):
    form = ProfileForm(request.POST or None, request.FILES or None, instance=request.user)
    if request.method == 'POST':
        if form.is_valid():
            form.save()
            messages.success(request, 'Profile updated.')
            return redirect('profile')
        messages.error(request, 'Please correct the errors below.')
    return render(request, 'accounts/profile_edit.html', {'form': form})
