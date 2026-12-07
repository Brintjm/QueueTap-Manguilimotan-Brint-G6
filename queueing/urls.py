from django.urls import path

from . import views

urlpatterns = [
    path('staff/counters/', views.counter_list, name='counter_list'),
    path('staff/counters/new/', views.counter_create, name='counter_create'),
    path('staff/counters/<int:pk>/edit/', views.counter_edit, name='counter_edit'),
    path('staff/counters/<int:pk>/toggle/', views.counter_toggle, name='counter_toggle'),
    path('staff/counters/<int:pk>/delete/', views.counter_delete, name='counter_delete'),
]
