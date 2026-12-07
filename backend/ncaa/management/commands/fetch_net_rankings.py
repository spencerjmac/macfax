"""
Management command: fetch_net_rankings
Fetches actual NCAA NET rankings from ncaa-api and updates database

Usage:
    python manage.py fetch_net_rankings --season 2026

Date guard: the payload's "updated" string (e.g. "Through Games Apr. 06 2026") must fall inside
the season (Nov 1 of year-1 through Apr 30 of year). Otherwise -- including an unparseable or
missing date -- nothing is written. Off-season the API still serves last season's final NET,
which would otherwise be stamped onto the new season.
"""

import re
from datetime import date

import requests
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from ncaa.models import Season, Team, TeamSeasonRatings
from ncaa.seasons import resolve_season_year


_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
_UPDATED_RE = re.compile(r"([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})")


def parse_net_updated(updated):
    """Date from the NET payload's "updated" string, e.g. "Through Games Apr. 06 2026"; None if absent."""
    if not updated:
        return None
    m = _UPDATED_RE.search(str(updated))
    if not m:
        return None
    month = _MONTHS.get(m.group(1)[:3].lower())
    if month is None:
        return None
    try:
        return date(int(m.group(3)), month, int(m.group(2)))
    except ValueError:
        return None


def net_date_in_season(d, season_year):
    """True when d is inside the season: Nov 1 of season_year-1 through Apr 30 of season_year."""
    return d is not None and date(season_year - 1, 11, 1) <= d <= date(season_year, 4, 30)


class Command(BaseCommand):
    help = 'Fetch and populate actual NCAA NET rankings from ncaa-api'
    
    def add_arguments(self, parser):
        parser.add_argument(
            '--season', type=int, default=None,
            help='Season year (e.g., 2026) (default: the season in play)',
        )
    
    def find_team(self, ncaa_school_name):
        """Find team in database by NCAA school name (searches aliases and name)"""
        # Try exact match on name
        try:
            return Team.objects.get(name=ncaa_school_name)
        except Team.DoesNotExist:
            pass
        
        # Try case-insensitive match on name
        try:
            return Team.objects.get(name__iexact=ncaa_school_name)
        except Team.DoesNotExist:
            pass
        
        # Try matching NCAA name in aliases (loaded from ncaa_team_name_mappings.yml during migration)
        teams = Team.objects.all()
        for team in teams:
            if team.aliases and ncaa_school_name in team.aliases:
                return team
        
        return None
    
    def handle(self, *args, **options):
        season_year = resolve_season_year(options['season'])
        
        try:
            season = Season.objects.get(year=season_year)
        except Season.DoesNotExist:
            self.stderr.write(f"❌ Season {season_year} not found")
            return
        
        self.stdout.write(f"\n{'='*80}")
        self.stdout.write(f"Fetching NCAA NET Rankings for {season.display_name}")
        base_url = getattr(settings, "NCAA_API_BASE_URL", "https://ncaa-api.henrygd.me").rstrip("/")
        self.stdout.write(f"Source: {base_url}")
        self.stdout.write(f"{'='*80}\n")
        
        # Fetch NET rankings from API
        api_url = f"{base_url}/rankings/basketball-men/d1/ncaa-mens-basketball-net-rankings"
        
        try:
            self.stdout.write(f"🌐 Fetching from {api_url}...")
            response = requests.get(api_url, timeout=30)
            response.raise_for_status()
            data = response.json()
        except requests.RequestException as e:
            self.stderr.write(f"❌ Failed to fetch NET rankings: {e}")
            return
        
        # Check if data has rankings
        if 'data' not in data:
            self.stderr.write("❌ No ranking data found in API response")
            return
        
        rankings = data['data']
        self.stdout.write(f"✅ Fetched {len(rankings)} teams")
        self.stdout.write(f"📅 Updated: {data.get('updated', 'Unknown')}\n")

        updated_raw = data.get('updated')
        updated_date = parse_net_updated(updated_raw)
        if not net_date_in_season(updated_date, season_year):
            why = "unparseable" if updated_date is None else f"{updated_date.isoformat()} outside"
            self.stdout.write(
                f"⚠️  NET skipped: updated {updated_raw!r} ({why}; season {season_year} = "
                f"{season_year - 1}-11-01..{season_year}-04-30); nothing written"
            )
            return
        
        # Process rankings. Only a rating row that already exists gets a NET rank: this command never
        # creates one (a NET-feed team the ratings step does not rate, such as a team that was not D1 that
        # season, would otherwise get an all-zero row, as Saint Francis did for 2026-27).
        updated = 0
        not_found = []
        no_rating_row = []

        with transaction.atomic():
            for entry in rankings:
                rank = int(entry['Rank'])
                school_name = entry['School']
                
                # Find team in database (uses aliases loaded from migration)
                team = self.find_team(school_name)
                
                if team is None:
                    not_found.append((rank, school_name))
                    continue
                
                team_rating = TeamSeasonRatings.objects.filter(team=team, season=season).first()
                if team_rating is None:
                    no_rating_row.append((rank, team.name))
                    continue
                
                # net_rank only: computed_at (auto_now) keeps the time the ratings were computed
                team_rating.net_rank = rank
                team_rating.save(update_fields=['net_rank'])
                
                updated += 1
                
                if updated <= 10 or updated % 50 == 0:
                    self.stdout.write(f"  #{rank:3d} {team.name:30s}")
        
        # Summary
        self.stdout.write(f"\n{'='*80}")
        self.stdout.write(f"✅ Updated NET rankings for {updated} teams")
        
        if no_rating_row:
            self.stdout.write(
                f"\n⚠️  {len(no_rating_row)} NET teams have no {season_year} rating row (skipped, none created): "
                + ", ".join(f"#{rank} {name}" for rank, name in no_rating_row[:20])
                + (f" ... and {len(no_rating_row) - 20} more" if len(no_rating_row) > 20 else "")
            )

        if not_found:
            self.stdout.write(f"\n⚠️  {len(not_found)} teams not found in database:")
            for rank, school in not_found[:20]:  # Show first 20
                self.stdout.write(f"  #{rank:3d} {school}")
            if len(not_found) > 20:
                self.stdout.write(f"  ... and {len(not_found) - 20} more")
        
        self.stdout.write(f"{'='*80}\n")
