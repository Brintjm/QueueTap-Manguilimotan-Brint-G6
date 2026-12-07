from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.password_validation import validate_password

from .models import User


class RegistrationForm(forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput, strip=False)
    password_confirm = forms.CharField(label='Confirm password', widget=forms.PasswordInput, strip=False)

    class Meta:
        model = User
        fields = ('full_name', 'email', 'username')  # role is never a form field (BR-19)

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email

    def clean(self):
        data = super().clean()
        pw = data.get('password')
        if pw and pw != data.get('password_confirm'):
            self.add_error('password_confirm', 'Passwords do not match.')
        elif pw:
            validate_password(pw, User(username=data.get('username', ''), email=data.get('email', '')))
        return data

    def save(self):
        d = self.cleaned_data
        return User.objects.create_user(
            username=d['username'], email=d['email'], password=d['password'],
            full_name=d['full_name'], role=User.Role.CUSTOMER, is_active=True,
        )


class EmailLoginForm(AuthenticationForm):
    username = forms.EmailField(label='Email', widget=forms.EmailInput(attrs={'autofocus': True}))

    def clean_username(self):
        return self.cleaned_data['username'].strip().lower()


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ('full_name', 'email', 'contact_number', 'profile_photo')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email
