"""
django-allauth adapters: the visitor's IP address on PythonAnywhere (P1-A5),
the University of Illinois login, and the first stop after a login.

allauth rate-limits failed logins per IP address (the staff password login,
forms.StaffLoginForm). Behind a load balancer such as PythonAnywhere's,
REMOTE_ADDR can be the balancer itself, shared by every visitor, so one
person's failed logins would lock everyone out. The balancer passes the
visitor's address in X-Real-IP; use it when it is there, and allauth's own
answer (REMOTE_ADDR) when it is not, as locally.

A visitor can send their own X-Real-IP, which only dodges the per-IP limit:
the per-account limit (5 failed logins in 5 minutes) still applies.

Students log in only with their University of Illinois account (Microsoft
Entra ID; settings/base.py). The first login creates the account, named after
the NetID. The name and NetID on a profile come from that login
(illinois_identity), never from what a student types.

After a login, a student who has no profile yet goes to set one up first
(connect/onboarding.py).
"""

from allauth.account.adapter import DefaultAccountAdapter
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.contrib import messages
from django.shortcuts import redirect

from .models import StudentProfile

# What is kept of the Microsoft Graph profile (/me). allauth also asks for
# phone numbers, job title and office; those are dropped before anything is
# saved (privacy.html says what is kept).
KEPT = ("id", "displayName", "givenName", "surname", "mail", "userPrincipalName")


def identity(graph):
    """(full name, NetID) from a Microsoft Graph profile, or None when it is
    not a University of Illinois account. The NetID is the first part of the
    userPrincipalName, NetID@illinois.edu; a guest from elsewhere has another."""
    net_id, _, domain = (graph.get("userPrincipalName") or "").lower().partition("@")
    if domain != "illinois.edu" or not net_id:
        return None
    name = " ".join(filter(None, (graph.get("givenName"), graph.get("surname"))))
    return name or graph.get("displayName") or net_id, net_id


def illinois_identity(user):
    """The user's (full name, NetID) as of their last Illinois login, or None
    for an account that has never had one (staff)."""
    account = user.socialaccount_set.filter(provider="microsoft").first()
    return identity(account.extra_data) if account else None


class AccountAdapter(DefaultAccountAdapter):

    def get_client_ip(self, request):
        return request.headers.get("X-Real-IP") or super().get_client_ip(request)

    def post_login(self, request, user, **kwargs):
        """Profile first, wherever the login was headed: until a student has
        one, nobody can find them. Staff are not students, so they go on to
        where they were going. A profile takes the name the university has
        now, so a name changed there, or a seeded account's made-up one, is
        replaced at the next login."""
        response = super().post_login(request, user, **kwargs)
        if found := illinois_identity(user):
            StudentProfile.objects.filter(user=user).update(full_name=found[0], is_sso_verified=True)
        if not user.is_staff and not StudentProfile.objects.filter(user=user).exists():
            return redirect("connect:profile")
        return response


class SocialAccountAdapter(DefaultSocialAccountAdapter):

    def populate_user(self, request, sociallogin, data):
        """Runs at every login, before anything is saved: keep only KEPT, and
        name a new account after the NetID (allauth picks another username if
        that one is taken)."""
        graph = sociallogin.account.extra_data
        sociallogin.account.extra_data = {key: graph.get(key) for key in KEPT}
        user = super().populate_user(request, sociallogin, data)
        if found := identity(graph):
            user.username = found[1]
        return user

    def pre_social_login(self, request, sociallogin):
        """University of Illinois accounts only."""
        if identity(sociallogin.account.extra_data) is None:
            messages.error(request, "QuadConnect is for University of Illinois students. "
                                    "Log in with your NetID@illinois.edu account.")
            raise ImmediateHttpResponse(redirect("account_login"))

    def on_authentication_error(self, request, provider, error=None, exception=None,
                                extra_context=None):
        """Cancelled or failed at Microsoft: back to the login page, saying so."""
        messages.error(request, "You are not logged in: the Illinois login did not finish. "
                                "Try again.")
        raise ImmediateHttpResponse(redirect("account_login"))
