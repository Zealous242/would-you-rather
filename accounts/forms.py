from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordChangeForm, UserCreationForm, UsernameField

from .models import Preferences


class RegisterForm(UserCreationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].help_text = (
            "Letters, digits and @ . + - _ are allowed."
        )
        self.fields["password2"].label = "Confirm password"
        self.fields["password2"].help_text = ""


class UsernameForm(forms.ModelForm):
    class Meta:
        model = get_user_model()
        fields = ["username"]
        field_classes = {"username": UsernameField}
        help_texts = {"username": "Letters, digits and @ . + - _ are allowed."}

    def clean_username(self):
        username = self.cleaned_data["username"]
        taken = get_user_model().objects.filter(username__iexact=username)
        if taken.exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("A user with that username already exists.")
        return username


class ChangePasswordForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].label = "Current password"
        self.fields["new_password2"].label = "Confirm new password"
        self.fields["new_password2"].help_text = ""


class DisplayForm(forms.Form):
    """Either setting can be left out, which keeps it as it was."""

    theme = forms.TypedChoiceField(
        label="Theme",
        choices=Preferences.Theme.choices,
        widget=forms.RadioSelect,
        required=False,
        empty_value=None,
    )
    alert_seconds = forms.TypedChoiceField(
        label="Keep alerts on screen for",
        choices=Preferences.AlertSeconds.choices,
        coerce=int,
        widget=forms.RadioSelect,
        required=False,
        empty_value=None,
    )
