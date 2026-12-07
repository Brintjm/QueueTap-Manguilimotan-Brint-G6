from django.contrib import messages
from django.contrib.auth import login
from django.shortcuts import redirect, render

from .forms import RegistrationForm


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
