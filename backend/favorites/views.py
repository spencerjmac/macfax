"""
/api/favorites/ - save and load a device's starred teams.

GET    /api/favorites/?device_id=<uuid>
       -> 200 {"device_id", "team_slugs"}
PUT    /api/favorites/  {"device_id": <uuid>, "team_slugs": [...]}
       -> 200 {"device_id", "team_slugs"}; replaces the whole list
POST   /api/favorites/  {"device_id": <uuid>, "team_slug": "..."}
       -> 201 {"device_id", "team_slugs"}; stars one team as the newest,
          or 200 with the list unchanged if it is already starred
DELETE /api/favorites/<team_slug>/?device_id=<uuid>
       -> 204; 404 if that team is not starred on this device

team_slugs are newest first (index 0 = newest). A device can star at most
MAX_TEAMS teams. Bad input gets 400 {"error": "..."}.
"""

import uuid

from django.db import IntegrityError, transaction
from django.db.models import F
from rest_framework import status
from rest_framework.exceptions import ParseError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from ncaa.models import Team

from .models import FavoriteTeam

MAX_TEAMS = 50


class FavoritesError(Exception):
    """Bad request input; the message is returned to the client."""


def _parse_device_id(value):
    if value is None or value == "":
        raise FavoritesError("device_id is required.")
    if not isinstance(value, str):
        raise FavoritesError("device_id must be a UUID string.")
    try:
        return uuid.UUID(value)
    except ValueError:
        raise FavoritesError(f"device_id is not a valid UUID: {value!r}.")


def _parse_team_slugs(value):
    if not isinstance(value, list) or not all(isinstance(s, str) for s in value):
        raise FavoritesError("team_slugs must be a list of strings.")
    if len(value) > MAX_TEAMS:
        raise FavoritesError(f"team_slugs has {len(value)} teams; the limit is {MAX_TEAMS}.")

    seen, dupes = set(), []
    for slug in value:
        if slug in seen and slug not in dupes:
            dupes.append(slug)
        seen.add(slug)
    if dupes:
        raise FavoritesError(f"team_slugs has duplicates: {', '.join(dupes)}.")

    known = set(Team.objects.filter(slug__in=value).values_list("slug", flat=True))
    unknown = [slug for slug in value if slug not in known]
    if unknown:
        raise FavoritesError(f"Unknown team slugs: {', '.join(unknown)}.")
    return value


def _parse_team_slug(value):
    if value is None or value == "":
        raise FavoritesError("team_slug is required.")
    if not isinstance(value, str):
        raise FavoritesError("team_slug must be a string.")
    if not Team.objects.filter(slug=value).exists():
        raise FavoritesError(f"Unknown team slug: {value}.")
    return value


def _json_body(request):
    """The request body as a dict, or FavoritesError."""
    try:
        data = request.data
    except ParseError:
        raise FavoritesError("Request body must be valid JSON.")
    if not isinstance(data, dict):
        raise FavoritesError("Request body must be a JSON object.")
    return data


def _payload(device_id):
    slugs = FavoriteTeam.objects.filter(device_id=device_id).order_by("position")
    return {
        "device_id": str(device_id),
        "team_slugs": list(slugs.values_list("team_slug", flat=True)),
    }


def _bad_request(message):
    return Response({"error": message}, status=status.HTTP_400_BAD_REQUEST)


class _BaseFavoritesView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "favorites"


class FavoritesView(_BaseFavoritesView):
    """/api/favorites/: GET the list, PUT the whole list, POST one team."""

    def get(self, request):
        try:
            device_id = _parse_device_id(request.query_params.get("device_id"))
        except FavoritesError as exc:
            return _bad_request(str(exc))
        return Response(_payload(device_id))

    def put(self, request):
        """Replace the device's whole list with team_slugs (newest first)."""
        try:
            data = _json_body(request)
            device_id = _parse_device_id(data.get("device_id"))
            if "team_slugs" not in data:
                raise FavoritesError("team_slugs is required.")
            slugs = _parse_team_slugs(data["team_slugs"])
        except FavoritesError as exc:
            return _bad_request(str(exc))

        with transaction.atomic():
            FavoriteTeam.objects.filter(device_id=device_id).delete()
            FavoriteTeam.objects.bulk_create(
                FavoriteTeam(device_id=device_id, team_slug=slug, position=i)
                for i, slug in enumerate(slugs)
            )
        return Response(_payload(device_id))

    def post(self, request):
        """
        Star one team as the device's newest (position 0): 201. Already
        starred: 200, list unchanged. Refused with 400 when the device
        already has MAX_TEAMS teams.
        """
        try:
            data = _json_body(request)
            device_id = _parse_device_id(data.get("device_id"))
            slug = _parse_team_slug(data.get("team_slug"))
        except FavoritesError as exc:
            return _bad_request(str(exc))

        try:
            with transaction.atomic():
                # Lock the device's rows so concurrent adds shift positions one at a time.
                starred = list(
                    FavoriteTeam.objects.select_for_update()
                    .filter(device_id=device_id)
                    .values_list("team_slug", flat=True)
                )
                if slug in starred:
                    return Response(_payload(device_id))
                if len(starred) >= MAX_TEAMS:
                    return _bad_request(
                        f"This device already has {len(starred)} teams; the limit is {MAX_TEAMS}."
                    )
                FavoriteTeam.objects.filter(device_id=device_id).update(position=F("position") + 1)
                FavoriteTeam.objects.create(device_id=device_id, team_slug=slug, position=0)
        except IntegrityError:
            # A concurrent request starred the same team first.
            return Response(_payload(device_id))
        return Response(_payload(device_id), status=status.HTTP_201_CREATED)


class FavoriteTeamView(_BaseFavoritesView):
    """/api/favorites/<team_slug>/: DELETE un-stars one team."""

    def delete(self, request, team_slug):
        try:
            device_id = _parse_device_id(request.query_params.get("device_id"))
        except FavoritesError as exc:
            return _bad_request(str(exc))

        with transaction.atomic():
            row = (
                FavoriteTeam.objects.select_for_update()
                .filter(device_id=device_id, team_slug=team_slug)
                .first()
            )
            if row is None:
                return Response(
                    {"error": f"{team_slug} is not starred on this device."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            row.delete()
            # Close the gap so positions stay 0..n-1.
            FavoriteTeam.objects.filter(device_id=device_id, position__gt=row.position).update(
                position=F("position") - 1
            )
        return Response(status=status.HTTP_204_NO_CONTENT)
