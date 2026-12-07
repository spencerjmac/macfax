"""
Team Name Mapping Utilities
Maps external team names/IDs to canonical Team records
Supports fuzzy matching and manual overrides
"""

import re
import yaml
import logging
from typing import Dict, List, Optional, Tuple
from pathlib import Path
from rapidfuzz import fuzz, process
from django.conf import settings
from django.db import transaction

from ncaa.models import Team, TeamExternalId

logger = logging.getLogger(__name__)


class TeamMapper:
    """
    Maps external team names/IDs to canonical Team records
    Handles fuzzy matching, aliases, and manual overrides
    """
    
    def __init__(self, source: str, override_file: Optional[str] = None):
        """
        Args:
            source: Data source name ('ncaa', 'espn', etc.)
            override_file: Path to YAML override file (default: backend/mappings/team_alias_overrides.yml)
        """
        self.source = source
        self.teams = {t.id: t for t in Team.objects.all()}
        self.overrides = {}
        self.unmatched = []
        # Names that matched only after stripping college/university/state/the, or whose key hits
        # several teams. Never mapped with confidence; see _match_by_name.
        self.ambiguous = []

        # NCAA source: load comprehensive D1 name mappings (ncaa_name -> canonical name)
        self.ncaa_mappings = {}
        if source == 'ncaa':
            ncaa_path = Path(settings.BASE_DIR) / 'mappings' / 'ncaa_team_name_mappings.yml'
            if ncaa_path.exists():
                try:
                    with open(ncaa_path, 'r') as f:
                        data = yaml.safe_load(f) or {}
                        self.ncaa_mappings = data.get('ncaa', {})
                    logger.info(f"Loaded {len(self.ncaa_mappings)} NCAA name mappings")
                except Exception as e:
                    logger.warning(f"Could not load NCAA mappings from {ncaa_path}: {e}")

        # Load overrides (fallback for other sources or special cases)
        if override_file is None:
            override_file = Path(settings.BASE_DIR) / 'mappings' / 'team_alias_overrides.yml'

        self.override_file = Path(override_file)
        if self.override_file.exists():
            self._load_overrides()

        # Build search index from team names and aliases (now includes NCAA names from migration)
        self._build_search_index()
    
    def _load_overrides(self):
        """Load manual team name mappings from YAML file"""
        try:
            with open(self.override_file, 'r') as f:
                data = yaml.safe_load(f) or {}
                self.overrides = data.get(self.source, {})
            logger.info(f"Loaded {len(self.overrides)} team overrides for {self.source}")
        except Exception as e:
            logger.warning(f"Could not load overrides from {self.override_file}: {e}")
    
    def _build_search_index(self):
        """Build searchable indexes of team names and aliases.

        literal_index: _literal(name) -> set of team ids (case and punctuation ignored only)
        stripped_index: _normalize(name) -> set of team ids (also drops college/university/state/the)
        search_index: unambiguous keys only -> team id. A key that several teams share
            (e.g. 'boston' for Boston College and Boston University, 'georgia' for Georgia and
            Georgia College) is left out instead of resolving to whichever team was added last.
        """
        self.literal_index: Dict[str, set] = {}
        self.stripped_index: Dict[str, set] = {}
        for team_id, team in self.teams.items():
            for name in [team.name, *(team.aliases or [])]:
                if not name:
                    continue
                self.literal_index.setdefault(self._literal(name), set()).add(team_id)
                self.stripped_index.setdefault(self._normalize(name), set()).add(team_id)
        self.search_index = {k: next(iter(v)) for k, v in self.stripped_index.items() if len(v) == 1}
        self.ambiguous_keys = {k: sorted(v) for k, v in self.stripped_index.items() if len(v) > 1}

    def _index_team(self, team: Team):
        """Add a team created during this run to the name indexes, so later games reuse it."""
        self.teams[team.id] = team
        for name in [team.name, *(team.aliases or [])]:
            if name:
                self.literal_index.setdefault(self._literal(name), set()).add(team.id)
                self.stripped_index.setdefault(self._normalize(name), set()).add(team.id)

    def _espn_name_index(self) -> Dict[str, set]:
        """_literal(ESPN external_name) -> team ids, built once on first use."""
        if not hasattr(self, '_espn_names'):
            self._espn_names: Dict[str, set] = {}
            for team_id, name in TeamExternalId.objects.filter(source='espn').values_list('team_id', 'external_name'):
                if name:
                    self._espn_names.setdefault(self._literal(name), set()).add(team_id)
        return self._espn_names

    def _existing_team_for_ncaa_name(self, external_name: str) -> Optional[Team]:
        """
        An existing team for an NCAA name that is not in the D1 mappings, before creating a non-D1 one.

        The NCAA ingest used to create non-D1 opponents with get_or_create(name=...), which never saw a
        team that already had that name as an alias or that the ESPN side had created under its own
        name: five non-D1 schools got a second row (2026-11-27, e.g. "Mt. St. Mary (NY)" beside ESPN's
        "Mount St Mary"), and their games then could not be matched to ESPN. Reuse a team whose name or
        alias, or whose ESPN mapping's name, equals this name (case and punctuation ignored). Several
        candidates: ambiguous, logged, and the old exact-name lookup decides.
        """
        literal = self._literal(external_name)
        if not literal:
            return None
        ids = set(self.literal_index.get(literal, set())) | set(self._espn_name_index().get(literal, set()))
        ids &= set(self.teams)
        if len(ids) == 1:
            team = self.teams[next(iter(ids))]
            logger.info(f"Reusing existing team '{team.name}' (id {team.id}) for NCAA name '{external_name}'")
            return team
        if len(ids) > 1:
            names = sorted(self.teams[t].name for t in ids)
            logger.warning(f"AMBIGUOUS existing teams for NCAA name '{external_name}': {names}; "
                           f"falling back to the exact name")
            self.ambiguous.append({'external_name': external_name, 'reason': 'several existing teams',
                                   'candidates': names})
        return None

    @staticmethod
    def _literal(name: str) -> str:
        """Lowercase, '&' -> 'and', drop other punctuation, collapse spaces. Keeps every word.

        '&' is spelled out so 'Missouri S&T' ('missouri s and t') stays apart from 'Missouri St.'.
        """
        if not name:
            return ""
        name = re.sub(r'[^\w\s]', '', name.lower().replace('&', ' and '))
        return re.sub(r'\s+', ' ', name).strip()

    @staticmethod
    def _normalize(name: str) -> str:
        """Normalize team name for matching (also strips college/university/state/the).

        Lossy: 'Boston College' and 'Boston University' both become 'boston'. Use it only to
        detect possible matches; a match on this key alone is ambiguous (see _match_by_name).
        """
        if not name:
            return ""

        # Lowercase; spell out '&' (else 'Missouri S&T' collapses to 'missouri st')
        name = name.lower().replace('&', ' and ')

        # Remove common suffixes/prefixes
        name = re.sub(r'\b(university|state|college|the)\b', '', name)

        # Remove special chars, extra spaces
        name = re.sub(r'[^\w\s]', '', name)
        name = re.sub(r'\s+', ' ', name)

        return name.strip()

    def _match_by_name(self, external_name: str) -> Tuple[Optional[Team], str]:
        """Exact name match. Returns (team, 'exact'), (None, 'ambiguous') or (None, 'none').

        'exact': the name equals exactly one team's name or alias, ignoring case and punctuation.
        'ambiguous': the literal name hits several teams, or the name only matches after
            stripping college/university/state/the. Logged and recorded in self.ambiguous;
            callers must not save a mapping from it.
        """
        literal = self._literal(external_name)
        hits = self.literal_index.get(literal, set())
        if len(hits) == 1:
            return self.teams[next(iter(hits))], 'exact'
        stripped = self._normalize(external_name)
        candidates = hits or self.stripped_index.get(stripped, set())
        if candidates:
            names = sorted(self.teams[t].name for t in candidates)
            reason = 'several teams share the name' if len(candidates) > 1 else \
                'matches only after stripping college/university/state/the'
            logger.warning(f"AMBIGUOUS team name '{external_name}' ({reason}): candidates {names}; not mapped")
            self.ambiguous.append({'external_name': external_name, 'reason': reason, 'candidates': names})
            return None, 'ambiguous'
        return None, 'none'
    
    def find_team(
        self,
        external_name: str,
        external_id: Optional[str] = None,
        min_confidence: float = 0.98,
    ) -> Tuple[Optional[Team], float, bool]:
        """
        Find matching Team for external name/ID
        
        Args:
            external_name: Team name from external source
            external_id: Optional external ID
            min_confidence: Minimum fuzzy match score (0.0-1.0)
        
        Returns:
            (Team, confidence, is_manual_override)
            Returns (None, 0.0, False) if no good match found
        """
        # Sources pad names: the NCAA scoreboard sends "LSU New Orleans " (2026-27), which missed
        # the mapping and became a separate non-D1 team. Every lookup below uses the trimmed name.
        external_name = (external_name or '').strip()

        # PRIORITY 1: Check comprehensive NCAA mappings (for NCAA source)
        if self.source == 'ncaa':
            if external_name in self.ncaa_mappings:
                canonical_name = self.ncaa_mappings[external_name]
                team = Team.objects.filter(name=canonical_name).first()
                if team:
                    logger.debug(f"NCAA exact match: '{external_name}' -> '{canonical_name}'")
                    return (team, 1.0, True)
                else:
                    logger.warning(f"NCAA mapping '{canonical_name}' not found in Team table for '{external_name}'")
            else:
                # For NCAA source, if not in comprehensive mappings, reject it
                # This prevents non-D1 teams from being fuzzy matched
                logger.info(f"NCAA team '{external_name}' not in comprehensive D1 mappings - skipping")
                return (None, 0.0, False)
        
        # PRIORITY 2: Check manual overrides (try both ID and name)
        if external_id and external_id in self.overrides:
            canonical_name = self.overrides[external_id]
            team = Team.objects.filter(name=canonical_name).first()
            if team:
                logger.debug(f"Override match (by ID): '{external_id}' -> '{canonical_name}'")
                return (team, 1.0, True)
        
        if external_name in self.overrides:
            canonical_name = self.overrides[external_name]
            team = Team.objects.filter(name=canonical_name).first()
            if team:
                logger.debug(f"Override match (by name): '{external_name}' -> '{canonical_name}'")
                return (team, 1.0, True)
            else:
                logger.warning(f"Override '{canonical_name}' not found in Team table")
        
        # PRIORITY 3: Exact name match (case/punctuation-insensitive). A match that needs
        # college/university/state/the stripped, or hits several teams, is ambiguous: no team.
        team, status = self._match_by_name(external_name)
        if status == 'exact':
            logger.debug(f"Exact name match: '{external_name}' -> '{team.name}'")
            return (team, 1.0, False)
        if status == 'ambiguous':
            return (None, 0.0, False)

        # PRIORITY 4: Fuzzy match against all team names (LAST RESORT), on literal names so the
        # stripped words still count. A best score shared by several teams is not a match.
        literal = self._literal(external_name)
        all_names = [(self._literal(t.name), t.id) for t in self.teams.values()]

        # Use rapidfuzz to find best match
        result = process.extractOne(
            literal,
            [name for name, _ in all_names],
            scorer=fuzz.ratio
        )

        if result:
            match_name, score, _ = result
            confidence = score / 100.0  # Convert to 0.0-1.0

            if confidence >= min_confidence:
                # Find the team ID
                tied = {tid for name, tid in all_names if name == match_name}
                if len(tied) > 1:
                    names = sorted(self.teams[t].name for t in tied)
                    logger.warning(f"AMBIGUOUS fuzzy match for '{external_name}': {names}; not mapped")
                    self.ambiguous.append({'external_name': external_name,
                                           'reason': 'fuzzy tie', 'candidates': names})
                    return (None, 0.0, False)
                team_id = next(iter(tied))
                logger.warning(
                    f"FUZZY MATCH (last resort): '{external_name}' -> '{self.teams[team_id].name}' "
                    f"(confidence={confidence:.2f})"
                )
                return (self.teams[team_id], confidence, False)
        
        # No good match
        logger.warning(f"No match found for '{external_name}' (confidence < {min_confidence})")
        return (None, 0.0, False)
    
    def resolve_ncaa_name(self, external_name: str) -> Optional[Team]:
        """The existing team the NCAA ingest would use for this name, or None when it would create a
        team or refuse an ambiguous name. Writes nothing."""
        name = (external_name or '').strip()
        if not name:
            return None
        n_ambiguous = len(self.ambiguous)
        team = self.find_team(name)[0]
        if team is None and len(self.ambiguous) == n_ambiguous:
            team = self._existing_team_for_ncaa_name(name) or Team.objects.filter(name=name).first()
        return team

    def map_and_save(
        self,
        external_name: str,
        external_id: str,
        min_confidence: float = 0.98,
        dry_run: bool = False,
        allow_non_d1: bool = True,
    ) -> Optional[TeamExternalId]:
        """
        Find team and save TeamExternalId mapping
        
        Args:
            external_name: Team name from source
            external_id: Team ID from source
            min_confidence: Minimum confidence threshold
            dry_run: If True, don't save to DB
            allow_non_d1: If True, create non-D1 teams for NCAA source when not in D1 list
        
        Returns:
            TeamExternalId object or None if no match
        """
        n_ambiguous = len(self.ambiguous)
        team, confidence, is_override = self.find_team(
            external_name, external_id, min_confidence
        )

        if team is None and len(self.ambiguous) > n_ambiguous:
            # Ambiguous name: never save a mapping or create a team from it.
            self.unmatched.append({
                'external_id': external_id,
                'external_name': external_name,
                'reason': 'ambiguous',
            })
            return None

        if team is None:
            # For NCAA source, create non-D1 team if allowed
            if self.source == 'ncaa' and allow_non_d1 and not dry_run:
                team = self._existing_team_for_ncaa_name(external_name)
                if team is None:
                    logger.info(f"Creating non-D1 team for '{external_name}'")
                    team, created = Team.objects.get_or_create(
                        name=external_name.strip(),
                        defaults={'is_d1': False}
                    )
                    if created:
                        logger.info(f"Created non-D1 team: {external_name}")
                        self._index_team(team)
                confidence = 1.0
                is_override = False
            else:
                # Track unmatched
                self.unmatched.append({
                    'external_id': external_id,
                    'external_name': external_name,
                    'reason': 'no match',
                })
                return None
        
        if dry_run:
            logger.info(
                f"[DRY RUN] Would map {external_name} -> {team.name} "
                f"(confidence={confidence:.2f}, override={is_override})"
            )
            return None
        
        # Create or update mapping
        mapping, created = TeamExternalId.objects.update_or_create(
            team=team,
            source=self.source,
            defaults={
                'external_id': external_id,
                'external_name': external_name,
                'confidence': confidence,
                'is_manual_override': is_override,
            }
        )
        
        action = "Created" if created else "Updated"
        logger.info(
            f"{action} mapping: {external_name} -> {team.name} "
            f"(confidence={confidence:.2f}, override={is_override}, is_d1={team.is_d1})"
        )
        
        return mapping
    
    def bulk_map(
        self,
        teams_data: List[Dict[str, str]],
        min_confidence: float = 0.98,
        dry_run: bool = False,
    ) -> Dict[str, any]:
        """
        Map multiple teams at once
        
        Args:
            teams_data: List of dicts with 'external_id' and 'external_name'
            min_confidence: Minimum confidence threshold
            dry_run: If True, don't save to DB
        
        Returns:
            Summary dict with stats
        """
        results = {
            'total': len(teams_data),
            'mapped': 0,
            'unmatched': 0,
            'unmatched_teams': [],
        }
        
        with transaction.atomic():
            for team_data in teams_data:
                mapping = self.map_and_save(
                    external_name=team_data['external_name'],
                    external_id=team_data['external_id'],
                    min_confidence=min_confidence,
                    dry_run=dry_run,
                )
                
                if mapping:
                    results['mapped'] += 1
                else:
                    results['unmatched'] += 1
                    results['unmatched_teams'].append(team_data)
        
        logger.info(
            f"Bulk mapping complete: {results['mapped']} mapped, "
            f"{results['unmatched']} unmatched"
        )
        
        return results
    
    def get_team_by_external_id(self, external_id: str) -> Optional[Team]:
        """
        Retrieve Team from cached TeamExternalId mapping
        
        Args:
            external_id: External source ID
        
        Returns:
            Team object or None
        """
        try:
            mapping = TeamExternalId.objects.select_related('team').get(
                source=self.source,
                external_id=external_id
            )
            return mapping.team
        except TeamExternalId.DoesNotExist:
            return None
    
    def export_unmatched(self, output_file: str):
        """
        Export unmatched teams to CSV/JSON for manual review
        
        Args:
            output_file: Path to output file (.csv or .json)
        """
        import json
        import csv
        
        output_path = Path(output_file)
        
        if output_path.suffix == '.json':
            with open(output_path, 'w') as f:
                json.dump(self.unmatched, f, indent=2)
        elif output_path.suffix == '.csv':
            with open(output_path, 'w', newline='') as f:
                if self.unmatched:
                    writer = csv.DictWriter(f, fieldnames=self.unmatched[0].keys())
                    writer.writeheader()
                    writer.writerows(self.unmatched)
        else:
            raise ValueError("Output file must be .csv or .json")
        
        logger.info(f"Exported {len(self.unmatched)} unmatched teams to {output_path}")


def get_or_create_mapper(source: str) -> TeamMapper:
    """
    Factory function to get a TeamMapper instance
    
    Args:
        source: Data source ('ncaa', 'espn', etc.)
    
    Returns:
        TeamMapper instance
    """
    return TeamMapper(source=source)
