"""
Tests for P1-A5: logins, protected pages and APIs, and the public API.
Students log in only with their University of Illinois account (Microsoft
Entra ID); course staff with a password on /admin/login/.

    python manage.py test connect

Microsoft itself is never called. The tests configure a dummy client, then
check that the button sends the browser to the university's login with that
client and our callback address, and play Microsoft's side of the login
(illinois_login).
"""

from io import StringIO
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

import requests
from allauth.account.adapter import get_adapter
from allauth.socialaccount.models import SocialAccount
from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.test import RequestFactory, TestCase, override_settings
from django.urls import get_resolver, reverse
from django.utils.html import escape

from .management.commands.seed_demo_data import STAFF_PASSWORD
from .models import StudentProfile

PUBLIC_ROUTES = {"home", "privacy", "api-summary"}
STAFF_ROUTES = {"analytics"}  # P1-A10: shows what other students searched for
# A value for each URL parameter, so every route can be requested.
SAMPLE_KWARGS = {"pk": 1, "chart": "chart1", "fmt": "png", "path": "profile_photos/none.jpg"}

# The provider as settings/base.py configures it, without the developer's own
# client from .env, so the tests run the same everywhere.
PROVIDER = {key: value for key, value in settings.SOCIALACCOUNT_PROVIDERS["microsoft"].items()
            if key != "APPS"}
NO_MICROSOFT = {"microsoft": PROVIDER}
MICROSOFT = {"microsoft": {**PROVIDER, "APPS": [{"client_id": "test-client",
                                                 "secret": "test-secret", "key": ""}]}}
UIUC_TENANT = "44467e6f-462c-4ea2-823f-7800de5434e3"
STAFF_LOGIN = "/admin/login/"


def graph_profile(**changes):
    """Microsoft Graph's /me for a University of Illinois student, as allauth
    asks for it: with phone numbers and job title, which are not kept."""
    return {"id": "6f1c2b9e-0000-4000-8000-000000000001", "displayName": "Lovelace, Ada",
            "givenName": "Ada", "surname": "Lovelace", "mail": "alovela2@illinois.edu",
            "userPrincipalName": "alovela2@illinois.edu", "mailNickname": "alovela2",
            "mobilePhone": "+1 217 555 0100", "businessPhones": ["+1 217 555 0101"],
            "jobTitle": "Student", "officeLocation": None, "preferredLanguage": "en-US",
            "companyName": None, **changes}


def illinois_login(client, graph, next_url=None):
    """The whole Illinois login with Microsoft played by the test: the button,
    then Microsoft's redirect back with a code, which the site trades for a
    token, and the token for the student's Graph profile."""
    login = reverse("microsoft_login") + (f"?next={next_url}" if next_url else "")
    state = parse_qs(urlsplit(client.post(login)["Location"]).query)["state"][0]
    token = {"access_token": "test-token", "token_type": "Bearer", "expires_in": 3600}
    me = Mock(**{"json.return_value": graph})
    with (patch("allauth.socialaccount.providers.oauth2.client.OAuth2Client.get_access_token",
                return_value=token),
          patch("requests.Session.get", return_value=me)):
        return client.get(reverse("microsoft_callback"), {"code": "test-code", "state": state})


def connect_routes():
    """(name, path) for every route of the connect app, from the URLconf
    itself, so a route added later is covered without editing this file."""
    app = next(p for p in get_resolver().url_patterns if getattr(p, "namespace", None) == "connect")
    for route in app.url_patterns:
        kwargs = {name: SAMPLE_KWARGS[name] for name in route.pattern.converters}
        yield route.name, reverse("connect:" + route.name, kwargs=kwargs)


@override_settings(SOCIALACCOUNT_PROVIDERS=MICROSOFT)
class AuthTestCase(TestCase):

    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo_data", stdout=StringIO())
        cls.member = User.objects.create_user("member")


# --- Part 1.4: everything private except the landing page, privacy and the public API


class AccessTests(AuthTestCase):

    def test_only_the_public_routes_open_without_a_login(self):
        login = reverse("account_login")
        for name, path in connect_routes():
            with self.subTest(path=path):
                response = self.client.get(path)
                if name in PUBLIC_ROUTES:
                    self.assertEqual(response.status_code, 200)
                elif path.startswith("/api/") and name != "api-docs":
                    self.assertEqual(response.status_code, 401)
                    self.assertIn("error", response.json())
                    self.assertNotIn("Access-Control-Allow-Origin", response)
                else:  # staff pages: the staff login, as students have no password
                    expected = STAFF_LOGIN if name in STAFF_ROUTES else login
                    self.assertRedirects(response, f"{expected}?next={path}",
                                         fetch_redirect_response=False)

    def test_a_signed_in_member_can_open_every_route(self):
        self.client.force_login(self.member)
        with patch("connect.icebreakers.requests.get", side_effect=requests.ConnectionError):
            for name, path in connect_routes():
                with self.subTest(path=path):
                    if name not in STAFF_ROUTES:
                        self.assertNotIn(self.client.get(path).status_code, (302, 401))

    def test_the_public_api_needs_no_login(self):
        response = self.client.get(reverse("connect:api-summary"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertEqual(response["Access-Control-Allow-Origin"], "*")
        self.assertEqual(response.json()[0], {"category": "Food", "count": 13, "type": "Hobby / Interest"})

    def test_the_api_docs_label_access_and_show_the_real_401(self):
        body = self.client.get(reverse("connect:api-matches")).content.decode()
        self.client.force_login(self.member)
        response = self.client.get(reverse("connect:api-docs"))
        self.assertContains(response, escape(body))
        self.assertContains(response, '<span class="badge badge-ok">Public</span>', count=1)
        self.assertContains(response, '<span class="badge">Login required</span>', count=5)

    def test_the_landing_page_is_public_and_shows_no_student_data(self):
        response = self.client.get(reverse("connect:home"))
        self.assertContains(response, '<form class="sso" method="post" action="/accounts/microsoft/login/">')
        self.assertNotContains(response, "Recent matches")
        self.assertNotContains(response, "QC-")  # no check-in codes
        self.assertContains(response, f'href="{reverse("connect:privacy")}"')  # footer

    def test_pages_seen_logged_in_are_never_cached(self):
        self.assertNotIn("no-store", self.client.get(reverse("connect:home")).get("Cache-Control", ""))
        self.client.force_login(self.member)
        self.assertIn("no-store", self.client.get(reverse("connect:student-list"))["Cache-Control"])

    def test_log_out_with_an_expired_session_goes_home(self):
        response = self.client.post(reverse("account_logout"))
        self.assertRedirects(response, reverse("connect:home"), fetch_redirect_response=False)

    def test_rate_limits_use_the_visitor_ip_behind_the_proxy(self):
        request = RequestFactory().get("/", HTTP_X_REAL_IP="203.0.113.7", REMOTE_ADDR="10.0.0.1")
        self.assertEqual(get_adapter(request).get_client_ip(request), "203.0.113.7")
        request = RequestFactory().get("/", REMOTE_ADDR="10.0.0.1")
        self.assertEqual(get_adapter(request).get_client_ip(request), "10.0.0.1")


# --- Part 1.5: navigation --------------------------------------------------------


class NavigationTests(AuthTestCase):

    def test_protected_links_are_hidden_before_login(self):
        response = self.client.get(reverse("connect:home"))
        self.assertContains(response, f'href="{reverse("account_login")}"')
        for name in ["student-list", "match-list", "insights", "reports", "api-docs"]:
            self.assertNotContains(response, f'href="{reverse("connect:" + name)}"')

    def test_protected_links_and_log_out_appear_after_login(self):
        self.client.force_login(self.member)
        response = self.client.get(reverse("connect:home"))
        for name in ["student-list", "match-list", "insights", "reports", "api-docs"]:
            self.assertContains(response, f'href="{reverse("connect:" + name)}"')
        self.assertContains(response, "Signed in as <strong>member</strong>")
        self.assertContains(response, f'<form method="post" action="{reverse("account_logout")}">')
        self.assertNotContains(response, f'href="{reverse("account_login")}"')

    def test_the_admin_link_is_for_staff_only(self):
        admin = f'href="{reverse("admin:index")}"'
        self.assertNotContains(self.client.get(reverse("connect:home")), admin)
        self.client.force_login(self.member)
        self.assertNotContains(self.client.get(reverse("connect:home")), admin)
        self.client.force_login(User.objects.get(username="tester"))
        self.assertContains(self.client.get(reverse("connect:home")), admin)


# --- Part 1.1-1.2: the login page, the staff login and logout --------------------


class AccountTests(AuthTestCase):

    def test_the_login_page_offers_only_the_illinois_login(self):
        response = self.client.get(reverse("account_login"))
        self.assertContains(response, "Log in with your Illinois NetID")
        self.assertContains(response, '<form class="sso" method="post" action="/accounts/microsoft/login/">')
        self.assertContains(response, f'href="{STAFF_LOGIN}"')
        self.assertNotContains(response, 'type="password"')
        self.assertNotContains(response, "Sign up")
        # No password login, sign-up or password reset behind the page either.
        response = self.client.post(reverse("account_login"), {"login": "tester", "password": STAFF_PASSWORD})
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("_auth_user_id", self.client.session)
        for path in ["/accounts/signup/", "/accounts/password/reset/"]:
            self.assertEqual(self.client.get(path).status_code, 404, path)

    def test_staff_log_in_with_a_password_on_the_admin_page(self):
        response = self.client.post(STAFF_LOGIN, {"username": "tester", "password": STAFF_PASSWORD,
                                                  "next": "/reports/"})
        self.assertRedirects(response, "/reports/", fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)

    def test_a_student_cannot_use_the_staff_login(self):
        User.objects.create_user("ada", password=STAFF_PASSWORD)
        response = self.client.post(STAFF_LOGIN, {"username": "ada", "password": STAFF_PASSWORD})
        self.assertContains(response, "staff account")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_wrong_staff_passwords_are_rate_limited(self):
        cache.clear()  # the limit is counted in the cache
        self.addCleanup(cache.clear)
        for _ in range(5):
            self.assertContains(self.client.post(STAFF_LOGIN, {"username": "tester", "password": "wrong"}),
                                "Please enter the correct username and password")
        # The sixth try in five minutes is refused, even with the right password.
        response = self.client.post(STAFF_LOGIN, {"username": "tester", "password": STAFF_PASSWORD})
        self.assertContains(response, "Too many failed login attempts")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_log_out_takes_a_post(self):
        self.client.force_login(self.member)
        self.assertContains(self.client.get(reverse("account_logout")), "Do you want to log out")
        self.assertIn("_auth_user_id", self.client.session)  # a GET changes nothing
        response = self.client.post(reverse("account_logout"))
        self.assertRedirects(response, reverse("connect:home"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)


# --- Part 2: the University of Illinois login (Microsoft Entra ID) -----------------


class IllinoisLoginTests(AuthTestCase):

    @override_settings(SOCIALACCOUNT_PROVIDERS=NO_MICROSOFT)
    def test_without_a_client_the_page_says_login_is_not_set_up(self):
        response = self.client.get(reverse("account_login"))
        self.assertContains(response, "Login is not set up")
        self.assertNotContains(response, "Log in with your Illinois NetID")

    def test_the_button_sends_the_browser_to_the_university_login(self):
        response = self.client.post(reverse("microsoft_login"))
        url = urlsplit(response["Location"])
        query = parse_qs(url.query)
        # The university's own directory: no personal Microsoft accounts.
        self.assertEqual((url.netloc, url.path),
                         ("login.microsoftonline.com", f"/{UIUC_TENANT}/oauth2/v2.0/authorize"))
        self.assertEqual(query["client_id"], ["test-client"])
        self.assertEqual(query["redirect_uri"], ["http://testserver/accounts/microsoft/login/callback/"])
        self.assertEqual(query["scope"], ["User.Read"])
        self.assertIn("code_challenge", query)  # PKCE
        self.assertEqual(query["prompt"], ["select_account"])

    @override_settings(SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"))
    def test_behind_the_https_proxy_microsoft_calls_back_over_https(self):
        # As PythonAnywhere's proxy sends it: the browser's Host, and the scheme it used.
        response = self.client.post(reverse("microsoft_login"), HTTP_HOST="testserver",
                                    HTTP_X_FORWARDED_PROTO="https")
        query = parse_qs(urlsplit(response["Location"]).query)
        self.assertEqual(query["redirect_uri"], ["https://testserver/accounts/microsoft/login/callback/"])

    def test_the_first_login_creates_the_account_then_the_profile_comes_first(self):
        response = illinois_login(self.client, graph_profile(), next_url="/reports/")
        # A new account has no profile yet, so it is set up first, wherever
        # the student was going.
        self.assertRedirects(response, reverse("connect:profile"), fetch_redirect_response=False)
        user = User.objects.get(pk=self.client.session["_auth_user_id"])
        self.assertEqual((user.username, user.email, user.get_full_name()),
                         ("alovela2", "alovela2@illinois.edu", "Ada Lovelace"))
        self.assertFalse(user.has_usable_password())
        account = user.socialaccount_set.get(provider="microsoft")
        self.assertEqual(account.uid, "6f1c2b9e-0000-4000-8000-000000000001")
        # Only what privacy.html says is kept: no phone numbers or job title.
        self.assertEqual(set(account.extra_data), {"id", "displayName", "givenName", "surname",
                                                   "mail", "userPrincipalName"})
        # The name and NetID are on the profile form, and cannot be changed.
        form = self.client.get(reverse("connect:profile")).context["form"]
        for name, value in [("full_name", "Ada Lovelace"), ("net_id", "alovela2")]:
            self.assertEqual(form[name].value(), value)
            self.assertTrue(form.fields[name].disabled)

    def test_a_seeded_student_logs_in_to_their_own_account(self):
        # jordan4 is a seeded student with a profile: the university vouches
        # for jordan4@illinois.edu, so this is their account, under the name
        # the university has for them.
        seeded = User.objects.get(email="jordan4@illinois.edu")
        response = illinois_login(self.client, graph_profile(
            id="jordan-uid", givenName="Jordan", surname="Alvarez-Reyes",
            mail="jordan4@illinois.edu", userPrincipalName="jordan4@illinois.edu"), next_url="/reports/")
        self.assertRedirects(response, "/reports/", fetch_redirect_response=False)
        self.assertEqual(int(self.client.session["_auth_user_id"]), seeded.pk)
        self.assertTrue(SocialAccount.objects.filter(user=seeded, uid="jordan-uid").exists())
        profile = StudentProfile.objects.get(user=seeded)
        self.assertEqual(profile.full_name, "Jordan Alvarez-Reyes")
        self.assertTrue(profile.is_sso_verified)

    def test_only_university_of_illinois_accounts_get_in(self):
        # A guest in the university's directory, from another school.
        guest = graph_profile(id="guest-uid", mail="someone@gmail.com",
                              userPrincipalName="someone_gmail.com#EXT#@uillinois.onmicrosoft.com")
        users = User.objects.count()
        response = illinois_login(self.client, guest)
        self.assertRedirects(response, reverse("account_login"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual((User.objects.count(), SocialAccount.objects.count()), (users, 0))
        self.assertContains(self.client.get(reverse("account_login")),
                            "QuadConnect is for University of Illinois students.")

    def test_a_cancelled_login_goes_back_to_the_login_page(self):
        location = self.client.post(reverse("microsoft_login"))["Location"]
        state = parse_qs(urlsplit(location).query)["state"][0]
        response = self.client.get(reverse("microsoft_callback"), {
            "error": "access_denied", "error_description": "The user cancelled.", "state": state})
        self.assertRedirects(response, reverse("account_login"), fetch_redirect_response=False)
        self.assertContains(self.client.get(reverse("account_login")),
                            "the Illinois login did not finish")
