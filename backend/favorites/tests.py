"""
Tests for /api/favorites/ (GET, PUT, POST) and /api/favorites/<team_slug>/ (DELETE).

Throttling counts requests in the cache. The real cache is Redis (shared with
the dev server), so these tests use a private in-memory cache, emptied before
every test.
"""

import uuid

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from ncaa.models import Team

from .models import FavoriteTeam

URL = "/api/favorites/"
LOCMEM_CACHE = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


@override_settings(CACHES=LOCMEM_CACHE)
class FavoritesAPITest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.slugs = [f"team-{i}" for i in range(60)]
        Team.objects.bulk_create(Team(slug=s, name=s.title()) for s in cls.slugs)

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.device = str(uuid.uuid4())

    def get(self, device_id):
        return self.client.get(URL, {"device_id": device_id})

    def put(self, device_id, team_slugs):
        return self.client.put(
            URL, {"device_id": device_id, "team_slugs": team_slugs}, format="json"
        )

    def add(self, device_id, team_slug):
        return self.client.post(
            URL, {"device_id": device_id, "team_slug": team_slug}, format="json"
        )

    def remove(self, device_id, team_slug):
        url = f"{URL}{team_slug}/"
        if device_id is not None:
            url += f"?device_id={device_id}"
        return self.client.delete(url)

    def positions(self, device_id):
        return list(
            FavoriteTeam.objects.filter(device_id=device_id)
            .order_by("position")
            .values_list("team_slug", "position")
        )

    def test_get_unknown_device_returns_empty_list(self):
        resp = self.get(self.device)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"device_id": self.device, "team_slugs": []})

    def test_put_then_get_returns_same_list_in_same_order(self):
        slugs = ["team-5", "team-1", "team-9"]
        resp = self.put(self.device, slugs)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"device_id": self.device, "team_slugs": slugs})

        resp = self.get(self.device)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["team_slugs"], slugs)
        positions = list(
            FavoriteTeam.objects.filter(device_id=self.device).values_list(
                "team_slug", "position"
            )
        )
        self.assertEqual(positions, [("team-5", 0), ("team-1", 1), ("team-9", 2)])

    def test_second_put_replaces_list(self):
        self.put(self.device, ["team-1", "team-2", "team-3"])
        resp = self.put(self.device, ["team-3", "team-4"])
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.get(self.device).json()["team_slugs"], ["team-3", "team-4"])
        self.assertEqual(FavoriteTeam.objects.filter(device_id=self.device).count(), 2)

    def test_put_empty_list_clears(self):
        self.put(self.device, ["team-1", "team-2"])
        resp = self.put(self.device, [])
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["team_slugs"], [])
        self.assertFalse(FavoriteTeam.objects.filter(device_id=self.device).exists())

    def test_bad_uuid_returns_400(self):
        for resp in (
            self.get("not-a-uuid"),
            self.client.get(URL),
            self.put("not-a-uuid", ["team-1"]),
            self.client.put(URL, {"team_slugs": ["team-1"]}, format="json"),
            self.add("not-a-uuid", "team-1"),
            self.client.post(URL, {"team_slug": "team-1"}, format="json"),
            self.remove("not-a-uuid", "team-1"),
            self.remove(None, "team-1"),
        ):
            self.assertEqual(resp.status_code, 400)
            self.assertIn("device_id", resp.json()["error"])
        self.assertEqual(FavoriteTeam.objects.count(), 0)

    def test_team_slugs_not_list_of_strings_returns_400(self):
        for bad in ("team-1", ["team-1", 7], None):
            resp = self.put(self.device, bad)
            self.assertEqual(resp.status_code, 400)
            self.assertIn("list of strings", resp.json()["error"])

    def test_unknown_slug_returns_400_and_lists_it(self):
        self.put(self.device, ["team-1"])
        resp = self.put(self.device, ["team-2", "no-such-team", "also-fake"])
        self.assertEqual(resp.status_code, 400)
        error = resp.json()["error"]
        self.assertIn("no-such-team", error)
        self.assertIn("also-fake", error)
        self.assertNotIn("team-2", error)
        # Rejected PUT leaves the saved list alone.
        self.assertEqual(self.get(self.device).json()["team_slugs"], ["team-1"])

    def test_more_than_50_returns_400(self):
        resp = self.put(self.device, self.slugs[:51])
        self.assertEqual(resp.status_code, 400)
        self.assertIn("50", resp.json()["error"])
        self.assertEqual(self.put(self.device, self.slugs[:50]).status_code, 200)

    def test_duplicates_return_400(self):
        resp = self.put(self.device, ["team-1", "team-2", "team-1"])
        self.assertEqual(resp.status_code, 400)
        self.assertIn("duplicates", resp.json()["error"])
        self.assertIn("team-1", resp.json()["error"])

    def test_put_for_one_device_leaves_other_device_alone(self):
        device_b = str(uuid.uuid4())
        self.put(device_b, ["team-7", "team-8"])
        self.put(self.device, ["team-1"])
        self.put(self.device, [])
        self.assertEqual(self.get(device_b).json()["team_slugs"], ["team-7", "team-8"])

    def test_put_body_not_json_object_returns_400(self):
        resp = self.client.put(URL, ["team-1"], format="json")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("JSON object", resp.json()["error"])
        resp = self.client.put(URL, "{not json", content_type="application/json")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("valid JSON", resp.json()["error"])

    # POST: add one team

    def test_post_adds_team_as_newest_and_returns_201(self):
        self.put(self.device, ["team-1", "team-2"])
        resp = self.add(self.device, "team-3")
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(
            resp.json(),
            {"device_id": self.device, "team_slugs": ["team-3", "team-1", "team-2"]},
        )
        self.assertEqual(
            self.positions(self.device), [("team-3", 0), ("team-1", 1), ("team-2", 2)]
        )

    def test_post_to_new_device_creates_list(self):
        resp = self.add(self.device, "team-4")
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(self.get(self.device).json()["team_slugs"], ["team-4"])

    def test_post_already_starred_returns_200_and_keeps_order(self):
        self.put(self.device, ["team-1", "team-2", "team-3"])
        resp = self.add(self.device, "team-2")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["team_slugs"], ["team-1", "team-2", "team-3"])
        self.assertEqual(
            self.positions(self.device), [("team-1", 0), ("team-2", 1), ("team-3", 2)]
        )

    def test_post_team_slug_missing_or_not_string_returns_400(self):
        for bad in (None, "", 7, ["team-1"]):
            resp = self.add(self.device, bad)
            self.assertEqual(resp.status_code, 400)
            self.assertIn("team_slug", resp.json()["error"])
        # The old full-list body is not accepted by POST.
        resp = self.client.post(
            URL, {"device_id": self.device, "team_slugs": ["team-1"]}, format="json"
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("team_slug is required", resp.json()["error"])
        self.assertFalse(FavoriteTeam.objects.filter(device_id=self.device).exists())

    def test_post_unknown_slug_returns_400(self):
        self.put(self.device, ["team-1"])
        resp = self.add(self.device, "no-such-team")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("no-such-team", resp.json()["error"])
        self.assertEqual(self.get(self.device).json()["team_slugs"], ["team-1"])

    def test_post_past_50_returns_400(self):
        self.put(self.device, self.slugs[:49])
        self.assertEqual(self.add(self.device, self.slugs[49]).status_code, 201)
        resp = self.add(self.device, self.slugs[50])
        self.assertEqual(resp.status_code, 400)
        self.assertIn("50", resp.json()["error"])
        self.assertEqual(FavoriteTeam.objects.filter(device_id=self.device).count(), 50)
        # At the cap, re-adding a starred team is still a no-op 200.
        self.assertEqual(self.add(self.device, self.slugs[0]).status_code, 200)

    def test_post_body_not_json_object_returns_400(self):
        resp = self.client.post(URL, ["team-1"], format="json")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("JSON object", resp.json()["error"])

    def test_post_for_one_device_leaves_other_device_alone(self):
        device_b = str(uuid.uuid4())
        self.put(device_b, ["team-7", "team-8"])
        self.add(self.device, "team-7")
        self.assertEqual(self.get(device_b).json()["team_slugs"], ["team-7", "team-8"])
        self.assertEqual(self.positions(device_b), [("team-7", 0), ("team-8", 1)])

    # DELETE: remove one team

    def test_delete_removes_team_and_closes_gap(self):
        self.put(self.device, ["team-1", "team-2", "team-3"])
        resp = self.remove(self.device, "team-2")
        self.assertEqual(resp.status_code, 204)
        self.assertEqual(resp.content, b"")
        self.assertEqual(self.positions(self.device), [("team-1", 0), ("team-3", 1)])
        # Adding afterwards still keeps positions 0..n-1.
        self.add(self.device, "team-4")
        self.assertEqual(
            self.positions(self.device), [("team-4", 0), ("team-1", 1), ("team-3", 2)]
        )

    def test_delete_not_starred_returns_404(self):
        self.put(self.device, ["team-1"])
        for slug in ("team-2", "no-such-team"):
            resp = self.remove(self.device, slug)
            self.assertEqual(resp.status_code, 404)
            self.assertIn(slug, resp.json()["error"])
        self.assertEqual(self.remove(str(uuid.uuid4()), "team-1").status_code, 404)
        self.assertEqual(self.get(self.device).json()["team_slugs"], ["team-1"])

    def test_delete_twice_returns_404_second_time(self):
        self.put(self.device, ["team-1"])
        self.assertEqual(self.remove(self.device, "team-1").status_code, 204)
        self.assertEqual(self.remove(self.device, "team-1").status_code, 404)

    def test_delete_for_one_device_leaves_other_device_alone(self):
        device_b = str(uuid.uuid4())
        self.put(device_b, ["team-1", "team-2"])
        self.put(self.device, ["team-1"])
        self.assertEqual(self.remove(self.device, "team-1").status_code, 204)
        self.assertEqual(self.get(device_b).json()["team_slugs"], ["team-1", "team-2"])

    def test_throttled_after_60_requests_per_minute(self):
        for _ in range(60):
            self.assertEqual(self.get(self.device).status_code, 200)
        self.assertEqual(self.get(self.device).status_code, 429)
