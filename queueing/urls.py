from django.urls import path

from . import views

urlpatterns = [
    path('staff/counters/', views.counter_list, name='counter_list'),
    path('staff/counters/new/', views.counter_create, name='counter_create'),
    path('staff/counters/<int:pk>/edit/', views.counter_edit, name='counter_edit'),
    path('staff/counters/<int:pk>/toggle/', views.counter_toggle, name='counter_toggle'),
    path('staff/counters/<int:pk>/delete/', views.counter_delete, name='counter_delete'),
    path('staff/console/', views.console_index, name='console_index'),
    path('staff/console/<int:pk>/', views.console, name='console'),
    path('staff/console/<int:pk>/status/', views.console_status, name='console_status'),
    path('staff/console/<int:pk>/call-next/', views.console_call_next, name='console_call_next'),
    path('staff/entries/<int:pk>/<slug:action>/', views.console_entry_action, name='console_entry_action'),
    path('counters/', views.customer_counters, name='customer_counters'),
    path('counters/<int:pk>/join/', views.join_queue, name='join_queue'),
    path('tickets/<int:pk>/', views.ticket_detail, name='ticket_detail'),
    path('tickets/<int:pk>/cancel/', views.ticket_cancel, name='ticket_cancel'),
    path('tickets/<int:pk>/status/', views.ticket_status, name='ticket_status'),
    path('history/', views.queue_history, name='queue_history'),
]
