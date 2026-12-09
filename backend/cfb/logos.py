"""
Self-hosted CFB team logos, like the NCAA site's: files under backend/static/logos/cfb/<ESPN id>.png, served by
the backend at /static/logos/cfb/<id>.png (the web app proxies /static/*). cfb_sync_logos writes them from
render_power30's logo cache (tools/assets/logos). The API sends a URL only when the file exists, so a page
never points at a missing image and never at a third-party CDN.
"""

from pathlib import Path

from django.conf import settings

URL_PREFIX = "/static/logos/cfb/"
LOGO_DIR = Path(settings.BASE_DIR) / "static" / "logos" / "cfb"
LOGO_SIZE = 128   # px, longest side: the table shows 24px, so this is sharp at 4-5x


def logo_path(espn_id: int) -> Path:
    return LOGO_DIR / f"{espn_id}.png"


def logo_url(espn_id: int) -> str:
    """The self-hosted logo's URL, or "" when there is no file for the team."""
    return f"{URL_PREFIX}{espn_id}.png" if logo_path(espn_id).exists() else ""
