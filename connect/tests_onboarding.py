"""
Tests for joining QuadConnect (connect/onboarding.py): setting up a profile
after the first Illinois login, the name and NetID that login gives, and the
profile's photo and headline.

    python manage.py test connect.tests_onboarding
"""

import os
import shutil
import tempfile
from io import BytesIO
from unittest.mock import patch

from allauth.socialaccount.models import SocialAccount
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.html import escape
from PIL import Image

from .models import Interest, InterestCategory, StudentProfile, TimeBlock, Weekday
from .tests_a5 import MICROSOFT, STAFF_LOGIN, graph_profile, illinois_login

PASSWORD = "quad-Connect-2026!"  # noqa: S105 - a test password
NUDGE = "Your profile is not set up yet."


class OnboardingTestCase(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.gaming = Interest.objects.create(name="Gaming", category=InterestCategory.HOBBY)
        cls.gym = Interest.objects.create(name="Gym", category=InterestCategory.HOBBY)
        cls.esports = Interest.objects.create(name="UIUC Esports", category=InterestCategory.RSO)
        Interest.objects.create(name="Coffee", category=InterestCategory.ACTIVITY)
        StudentProfile.objects.create(
            user=User.objects.create_user("jordan4"), net_id="jordan4",
            illinois_email="jordan4@illinois.edu", full_name="Jordan Alvarez",
            college="Grainger College of Engineering")
        cls.maddy = User.objects.create_user("maddy", "maddy1234@gmail.com", PASSWORD)

    def answers(self, **changes):
        """The profile form, filled in as a student would send it."""
        data = {
            "full_name": "Maddy Brooks", "net_id": "mbrooks2",
            "college": "School of Information Sciences", "department": "Information Sciences",
            "preferred_connection": "SQUAD", "group_preference": "SMALL",
            "social_energy": "4", "conversation_style": "DEEP",
            "hobbies": [self.gaming.pk, self.gym.pk], "clubs": [self.esports.pk],
            "saturday": [TimeBlock.AFTERNOON], "sunday": [TimeBlock.MORNING, TimeBlock.EVENING],
        }
        data.update(changes)
        return data


class LoginTests(OnboardingTestCase):

    @override_settings(SOCIALACCOUNT_PROVIDERS=MICROSOFT)
    def test_a_new_student_sets_up_their_profile_first(self):
        response = illinois_login(self.client, graph_profile(
            givenName="Madison", surname="Brooks", mail="mbrooks2@illinois.edu",
            userPrincipalName="MBrooks2@illinois.edu"), next_url="/reports/")
        self.assertRedirects(response, reverse("connect:profile"), fetch_redirect_response=False)
        response = self.client.get(reverse("connect:profile"))
        self.assertContains(response, "<h1 class=\"page\">Set up your profile</h1>", html=True)
        # The name and NetID come from the university's login.
        form = response.context["form"]
        self.assertEqual((form["full_name"].value(), form["net_id"].value()), ("Madison Brooks", "mbrooks2"))
        self.assertNotContains(response, NUDGE)  # not on the form itself
        # Only hobbies and clubs are offered: meeting activities are for matches.
        self.assertContains(response, "UIUC Esports")
        self.assertNotContains(response, "Coffee")

    def test_staff_go_where_they_were_going(self):
        User.objects.create_user("staffer", password=PASSWORD, is_staff=True)
        response = self.client.post(STAFF_LOGIN, {"username": "staffer", "password": PASSWORD,
                                                  "next": "/reports/"})
        self.assertRedirects(response, "/reports/", fetch_redirect_response=False)


class ProfileTests(OnboardingTestCase):

    def setUp(self):
        self.client.force_login(self.maddy)

    def test_until_it_is_set_up_every_page_links_to_the_form(self):
        response = self.client.get(reverse("connect:student-list"))
        self.assertContains(response, NUDGE)
        self.assertContains(response, f'class="me" href="{reverse("connect:profile")}"')
        self.client.force_login(User.objects.create_user("staffer", is_staff=True))
        self.assertNotContains(self.client.get(reverse("connect:student-list")), NUDGE)

    def test_saving_makes_the_profile_and_shows_it(self):
        response = self.client.post(reverse("connect:profile"), self.answers(), follow=True)
        profile = StudentProfile.objects.get(user=self.maddy)
        self.assertRedirects(response, profile.get_absolute_url())
        self.assertContains(response, "Your profile is set up.")
        self.assertContains(response, "Edit your profile")
        self.assertEqual(profile.illinois_email, "mbrooks2@illinois.edu")
        self.assertIsNotNone(profile.onboarding_completed_at)
        self.assertFalse(profile.is_sso_verified)  # a NetID typed into a form proves nothing
        self.assertEqual(set(profile.interests.all()), {self.gaming, self.gym, self.esports})
        self.assertEqual(set(profile.availability_slots.values_list("weekday", "time_block")), {
            (Weekday.SATURDAY, TimeBlock.AFTERNOON),
            (Weekday.SUNDAY, TimeBlock.MORNING), (Weekday.SUNDAY, TimeBlock.EVENING)})
        # The student is on the roster now, and the menu links to the profile.
        roster = self.client.get(reverse("connect:student-list"))
        self.assertContains(roster, "Maddy Brooks")
        self.assertContains(roster, f'class="me" href="{profile.get_absolute_url()}"')
        self.assertNotContains(roster, NUDGE)

    def test_the_illinois_login_gives_the_name_and_netid_and_they_cannot_be_changed(self):
        SocialAccount.objects.create(user=self.maddy, provider="microsoft", uid="m-1", extra_data={
            "givenName": "Madison", "surname": "Brooks", "userPrincipalName": "MBrooks2@illinois.edu"})
        response = self.client.get(reverse("connect:profile"))
        form = response.context["form"]
        for name, value in [("full_name", "Madison Brooks"), ("net_id", "mbrooks2")]:
            self.assertEqual(form[name].value(), value)
            self.assertIn("disabled", str(form[name]))
        self.assertContains(response, "From your Illinois login. It cannot be changed here.", count=2)
        # A changed copy of the form changes neither, on setting up or editing.
        for _ in range(2):
            self.client.post(reverse("connect:profile"), self.answers(full_name="Someone Else",
                                                                      net_id="jordan4"))
            profile = StudentProfile.objects.get(user=self.maddy)
            self.assertEqual((profile.full_name, profile.net_id, profile.illinois_email),
                             ("Madison Brooks", "mbrooks2", "mbrooks2@illinois.edu"))
            self.assertTrue(profile.is_sso_verified)

    def test_each_problem_is_named_and_nothing_is_saved(self):
        problems = {
            "net_id": ("Jordan4 ", 'Another account already has a profile with the NetID "jordan4".'),
            "college": ("", "Choose your college from the list."),
            "hobbies": ([], "Pick at least one interest or club"),
            "saturday": ([], "Pick at least one time on Saturday or Sunday."),
        }
        for field, (value, message) in problems.items():
            with self.subTest(field=field):
                answers = self.answers(**{field: value})
                if field == "hobbies":
                    answers["clubs"] = []
                if field == "saturday":
                    answers["sunday"] = []
                response = self.client.post(reverse("connect:profile"), answers)
                self.assertContains(response, "Your profile was not saved.")
                self.assertContains(response, escape(message))
                self.assertFalse(StudentProfile.objects.filter(user=self.maddy).exists())
        response = self.client.post(reverse("connect:profile"), self.answers(net_id="m.brooks"))
        self.assertContains(response, "A NetID is letters followed by optional digits")

    def test_editing_shows_the_answers_and_replaces_them(self):
        self.client.post(reverse("connect:profile"), self.answers())
        profile = StudentProfile.objects.get(user=self.maddy)
        set_up_at = profile.onboarding_completed_at
        profile.interest_links.filter(interest=self.gym).update(is_primary=True)  # starred in Admin

        form = self.client.get(reverse("connect:profile")).context["form"]
        self.assertEqual(form["net_id"].value(), "mbrooks2")
        self.assertEqual(set(form["hobbies"].value()), {self.gaming.pk, self.gym.pk, self.esports.pk})
        self.assertEqual(form["sunday"].value(), [TimeBlock.MORNING, TimeBlock.EVENING])

        response = self.client.post(reverse("connect:profile"), self.answers(
            hobbies=[self.gym.pk], clubs=[], saturday=[], sunday=[TimeBlock.EVENING]), follow=True)
        self.assertContains(response, "Your profile is saved.")
        profile.refresh_from_db()
        self.assertEqual(list(profile.interests.all()), [self.gym])
        self.assertTrue(profile.interest_links.get().is_primary)  # a kept interest keeps its star
        self.assertEqual(list(profile.availability_slots.values_list("weekday", "time_block")),
                         [(Weekday.SUNDAY, TimeBlock.EVENING)])
        self.assertEqual(profile.onboarding_completed_at, set_up_at)
        self.assertEqual(StudentProfile.objects.filter(user=self.maddy).count(), 1)


def image_upload(name="me.png", fmt="PNG", mode="RGBA", size=(1600, 1200), exif=None):
    """A photo as a browser would send it."""
    buffer = BytesIO()
    extra = {"exif": exif} if exif else {}
    colour = (0, 0, 0, 0) if mode == "RGBA" else "orange"  # RGBA: all see-through
    Image.new(mode, size, colour).save(buffer, fmt, **extra)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type=f"image/{fmt.lower()}")


class PhotoTests(OnboardingTestCase):
    """Every photo goes to a throwaway MEDIA_ROOT."""

    def setUp(self):
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=media)
        override.enable()
        self.addCleanup(override.disable)
        self.client.force_login(self.maddy)
        self.url = reverse("connect:profile")

    def photo(self):
        return StudentProfile.objects.get(user=self.maddy).photo

    def test_a_photo_and_a_headline_show_to_every_signed_in_student(self):
        exif = Image.Exif()
        exif[0x010F] = "PhoneMaker"  # the camera's maker; a phone also stores where
        upload = image_upload("me.jpg", "JPEG", "RGB", exif=exif.tobytes())
        self.client.post(self.url, self.answers(photo=upload, headline="Always up for board games"))
        photo = self.photo()
        self.assertRegex(photo.name, r"^profile_photos/[0-9a-f]{32}\.jpg$")  # never the name sent
        with Image.open(photo.path) as kept:
            self.assertEqual((kept.format, kept.size), ("JPEG", (800, 600)))
            self.assertEqual(dict(kept.getexif()), {})
        profile = StudentProfile.objects.get(user=self.maddy)
        for page in (profile.get_absolute_url(), reverse("connect:student-list")):
            response = self.client.get(page)
            self.assertContains(response, f'src="{photo.url}"')
            self.assertContains(response, "Always up for board games")
        response = self.client.get(photo.url)
        self.assertEqual((response.status_code, response["Content-Type"]), (200, "image/jpeg"))
        self.assertTrue(b"".join(response.streaming_content).startswith(b"\xff\xd8"))
        self.client.logout()  # the file is never public
        self.assertRedirects(self.client.get(photo.url), f"{reverse('account_login')}?next={photo.url}",
                             fetch_redirect_response=False)

    def test_a_new_photo_replaces_the_old_one_and_removing_deletes_it(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(self.url, self.answers(photo=image_upload()))  # see-through PNG
        first = self.photo().path
        with Image.open(first) as kept:
            self.assertGreater(min(kept.getpixel((0, 0))), 250)  # see-through is white, not black
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(self.url, self.answers(photo=image_upload("again.webp", "WEBP", "RGB")))
        second = self.photo().path
        self.assertNotEqual(first, second)
        self.assertFalse(os.path.exists(first))
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(self.url, self.answers(remove_photo="on"), follow=True)
        self.assertContains(response, "Your profile is saved.")
        self.assertFalse(self.photo())
        self.assertFalse(os.path.exists(second))

    def test_what_is_not_a_usable_photo_is_refused(self):
        refused = [
            (SimpleUploadedFile("notes.jpg", b"not a photo", content_type="image/jpeg"),
             "That file is not a photo we can open."),
            (image_upload("me.gif", "GIF", "RGB"), "Choose a JPEG, PNG or WebP image."),
        ]
        for upload, message in refused:
            with self.subTest(file=upload.name):
                self.assertContains(self.client.post(self.url, self.answers(photo=upload)), message)
        with patch("connect.forms.MAX_PHOTO_BYTES", 10):
            self.assertContains(self.client.post(self.url, self.answers(photo=image_upload())),
                                "That photo is over 5 MB.")
        with patch("connect.forms.MAX_PHOTO_PIXELS", 100):
            self.assertContains(self.client.post(self.url, self.answers(photo=image_upload())),
                                "That photo is too big to use.")
        self.assertFalse(StudentProfile.objects.filter(user=self.maddy).exists())

    def test_only_photos_are_served_and_never_from_outside_the_folder(self):
        self.assertEqual(self.client.get("/media/profile_photos/missing.jpg").status_code, 404)
        self.assertEqual(self.client.get("/media/db.sqlite3").status_code, 404)
        self.assertEqual(self.client.get("/media/profile_photos/../../db.sqlite3").status_code, 400)
