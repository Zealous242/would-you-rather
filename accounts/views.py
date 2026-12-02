from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView as DjangoLoginView
from django.contrib.auth.views import PasswordChangeView, RedirectURLMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.http import HttpResponseRedirect
from django.urls import reverse, reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.generic import FormView, UpdateView

from .forms import AlertsForm, ChangePasswordForm, RegisterForm, UsernameForm
from .models import SESSION_KEY, Preferences, alert_seconds


class LoginView(DjangoLoginView):
    template_name = "accounts/login.html"
    redirect_authenticated_user = True


@method_decorator(sensitive_post_parameters(), name="dispatch")
@method_decorator(never_cache, name="dispatch")
class RegisterView(RedirectURLMixin, FormView):
    """Create an account, log straight in, and return to the game."""

    template_name = "accounts/register.html"
    form_class = RegisterForm
    next_page = settings.LOGIN_REDIRECT_URL

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return HttpResponseRedirect(self.get_success_url())
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        login(self.request, form.save())
        return HttpResponseRedirect(self.get_success_url())

    def get_context_data(self, **kwargs):
        # `next` is only echoed back once checked to be a safe local address.
        return super().get_context_data(next=self.get_redirect_url(), **kwargs)


@method_decorator(never_cache, name="dispatch")
class SettingsView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    template_name = "accounts/settings.html"
    form_class = UsernameForm
    success_url = reverse_lazy("accounts:settings")
    success_message = "Username changed."
    # The default name, "user", would hide the logged-in user from the navbar.
    context_object_name = "account"

    def get_object(self, queryset=None):
        # A separate copy, so a rejected name never shows in the navbar.
        return get_user_model().objects.get(pk=self.request.user.pk)

    def get_context_data(self, **kwargs):
        alerts_form = AlertsForm(
            initial={"alert_seconds": alert_seconds(self.request)}, auto_id="alerts_%s"
        )
        return super().get_context_data(alerts_form=alerts_form, **kwargs)


@method_decorator(never_cache, name="dispatch")
class ChangePasswordView(SuccessMessageMixin, PasswordChangeView):
    template_name = "accounts/password.html"
    form_class = ChangePasswordForm
    success_url = reverse_lazy("accounts:settings")
    success_message = "Password changed."


@method_decorator(never_cache, name="dispatch")
class AlertsView(RedirectURLMixin, FormView):
    """Choose how long alerts stay on screen. Guests can too, in their session."""

    form_class = AlertsForm
    template_name = "accounts/alerts.html"

    def get_default_redirect_url(self):
        if self.request.user.is_authenticated:
            return reverse("accounts:settings")
        return self.request.path

    def get_form_kwargs(self):
        initial = {"alert_seconds": alert_seconds(self.request)}
        return {**super().get_form_kwargs(), "auto_id": "alerts_%s", "initial": initial}

    def form_valid(self, form):
        seconds = form.cleaned_data["alert_seconds"]
        if self.request.user.is_authenticated:
            Preferences.objects.update_or_create(
                user=self.request.user, defaults={"alert_seconds": seconds}
            )
        else:
            self.request.session[SESSION_KEY] = seconds
        messages.success(self.request, "Alert setting saved.")
        return HttpResponseRedirect(self.get_success_url())

    def get_context_data(self, **kwargs):
        return super().get_context_data(next=self.get_redirect_url(), **kwargs)
