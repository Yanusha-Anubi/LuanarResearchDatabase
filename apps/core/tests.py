"""Tests for the public landing page."""

from django.test import TestCase


class LandingPageTests(TestCase):
    def test_home_page_loads(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "LUANAR")
        self.assertContains(response, 'class="masthead"')

    def test_demo_links_are_present(self):
        response = self.client.get("/")
        self.assertContains(response, 'href="#about"')
        self.assertContains(response, 'href="#inspiration"')

    def test_landing_page_does_not_require_javascript(self):
        response = self.client.get("/")
        self.assertNotContains(response, "<script")

    def test_inspiration_copy_is_present(self):
        response = self.client.get("/")
        self.assertContains(response, "Inspiration")
        self.assertContains(response, "Contribute to a future driven by knowledge")
