import { NCAAPlayerSeasonStats } from '@macfax/core/types';
import NCAAPlayerRankingsTable from '../NCAAPlayerRankingsTable';

/**
 * The roster as the /ncaa/players table, filtered to this team: Impact, Traditional, Advanced and Four Factors.
 * The page's own season select drives `season` (TeamPageTabs is keyed by season, so a new season remounts this).
 */
export default function PlayersTab({
  players,
  loading,
  failed = false,
  seasonDisplay,
  season,
  teamSlug,
}: {
  players: NCAAPlayerSeasonStats[];
  loading: boolean;
  /** The roster request failed (it is tried again when the tab is next opened). */
  failed?: boolean;
  seasonDisplay?: string;
  /** Season ending year (2027 for 2026-27); lets the table apply the lineup-data notes of that season. */
  season?: number;
  /** For the On/Off view (2024-25 on). */
  teamSlug?: string;
}) {
  if (loading) {
    return <div className="text-text-muted py-8 text-center">Loading roster...</div>;
  }

  if (failed) {
    return <div className="text-center py-12 text-red-500">Could not load the roster.</div>;
  }

  if (players.length === 0) {
    return (
      <div className="text-center py-12 text-text-muted">
        No player data for {seasonDisplay || 'this season'} yet.
      </div>
    );
  }

  return <NCAAPlayerRankingsTable teamMode data={players} selectedSeason={season} teamSlug={teamSlug} />;
}
