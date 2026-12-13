"""Web source: HTML to text and robots.txt, without real network."""

import unittest
from unittest import mock

from engine import StepError
from knowledge import web


class WebTest(unittest.TestCase):
    def test_html_to_text_drops_scripts_and_menus(self):
        html = "<nav>Menu</nav><h1>Bando</h1><script>x=1</script><p>Deadline 2027-01-31</p>"
        self.assertEqual(web.html_to_text(html), "Bando\nDeadline 2027-01-31")

    def test_robots_disallow_stops_the_fetch(self):
        def fake_get(url, timeout):
            if url.endswith("/robots.txt"):
                return "User-agent: *\nDisallow: /private/"
            return "<p>secret</p>"

        with mock.patch.object(web, "_get", side_effect=fake_get):
            with self.assertRaisesRegex(StepError, "robots.txt"):
                web.fetch_text("https://example.org/private/page")
            self.assertEqual(web.fetch_text("https://example.org/public"), "secret")


if __name__ == "__main__":
    unittest.main()
