from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth import login
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .decorators import role_required
from .forms import ProfileForm, RegistrationForm
from queueing.models import QueueEntry
from queueing.views import counter_rows

from .models import User


@require_GET
def home(request):
    """Send users to their role dashboard, anonymous users to login."""
    if not request.user.is_authenticated:
        return redirect('login')
    return redirect('staff_dashboard' if request.user.is_staff_role else 'customer_dashboard')


@require_http_methods(['GET', 'POST'])
def register(request):
    if request.user.is_authenticated:
        return redirect('home')
    form = RegistrationForm(request.POST or None)
    if request.method == 'POST':
        if form.is_valid():
            try:
                with transaction.atomic():
                    user = form.save()
            except IntegrityError:
                email_exists = User.objects.filter(email=form.cleaned_data['email']).exists()
                username_exists = User.objects.filter(username=form.cleaned_data['username']).exists()
                if email_exists:
                    form.add_error('email', 'An account with this email already exists.')
                elif username_exists:
                    form.add_error('username', 'This username is already taken.')
                else:
                    raise
                messages.error(request, 'Please correct the errors below.')
                return render(request, 'accounts/register.html', {'form': form})
            login(request, user, backend='django.contrib.auth.backends.ModelBackend')
            messages.success(request, 'Welcome to QueueTap! Your account has been created.')
            return redirect('home')
        messages.error(request, 'Please correct the errors below.')
    return render(request, 'accounts/register.html', {'form': form})


@role_required(User.Role.CUSTOMER)
@require_GET
def customer_dashboard(request):
    active = QueueEntry.objects.filter(
        user=request.user, queue_date=timezone.localdate(),
        status__in=QueueEntry.ACTIVE).select_related('counter')
    return render(request, 'accounts/customer_dashboard.html', {'active': active})


@role_required(User.Role.STAFF)
@require_GET
def staff_dashboard(request):
    return render(request, 'accounts/staff_dashboard.html', {'rows': counter_rows()})


@login_required
@require_GET
def profile(request):
    return render(request, 'accounts/profile.html')


@require_http_methods(['GET', 'POST'])
@login_required
def profile_edit(request):
    form = ProfileForm(request.POST or None, request.FILES or None, instance=request.user)
    if request.method == 'POST':
        if form.is_valid():
            try:
                with transaction.atomic():
                    form.save()
            except IntegrityError:
                if User.objects.filter(email=form.cleaned_data['email']).exclude(
                    pk=request.user.pk
                ).exists():
                    form.add_error('email', 'An account with this email already exists.')
                    messages.error(request, 'Please correct the errors below.')
                    return render(request, 'accounts/profile_edit.html', {'form': form})
                raise
            messages.success(request, 'Profile updated.')
            return redirect('profile')
        messages.error(request, 'Please correct the errors below.')
    return render(request, 'accounts/profile_edit.html', {'form': form})


@login_required
@require_POST
def logout_view(request):
    logout(request)
    messages.success(request, 'You have been logged out.')
    return redirect('login')
