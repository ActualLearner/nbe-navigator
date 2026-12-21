from django.urls import path

from . import auth_views
from .views import AccountView

urlpatterns = [
    path("account/", AccountView.as_view(), name="account"),
    path("auth/guest/", auth_views.GuestView.as_view(), name="auth-guest"),
    path("auth/code/", auth_views.RequestCodeView.as_view(), name="auth-code"),
    path("auth/code/verify/", auth_views.VerifyCodeView.as_view(), name="auth-verify"),
    path("auth/login/", auth_views.LoginView.as_view(), name="auth-login"),
    path("auth/refresh/", auth_views.RefreshView.as_view(), name="auth-refresh"),
    path("auth/logout/", auth_views.LogoutView.as_view(), name="auth-logout"),
    path(
        "auth/password/forgot/",
        auth_views.ForgotPasswordView.as_view(),
        name="auth-password-forgot",
    ),
    path(
        "auth/password/reset/",
        auth_views.ResetPasswordView.as_view(),
        name="auth-password-reset",
    ),
    path(
        "auth/password/change/",
        auth_views.ChangePasswordView.as_view(),
        name="auth-password-change",
    ),
    path("auth/email/", auth_views.ChangeEmailView.as_view(), name="auth-email"),
    path(
        "auth/email/confirm/",
        auth_views.ConfirmEmailView.as_view(),
        name="auth-email-confirm",
    ),
]
