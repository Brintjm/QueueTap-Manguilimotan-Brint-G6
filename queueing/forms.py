from django import forms

from .models import ServiceCounter


class ServiceCounterForm(forms.ModelForm):
    class Meta:
        model = ServiceCounter
        fields = ['counter_name', 'description', 'is_active']
        error_messages = {'counter_name': {'unique': 'A counter with this name already exists.'}}

    def clean_counter_name(self):
        return self.cleaned_data['counter_name'].strip()
