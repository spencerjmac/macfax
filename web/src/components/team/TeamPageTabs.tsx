'use client';

import { useState, useEffect, useRef } from 'react';
import { useSearchParams } from 'next/navigation';
import Link from 'next/link';
import clsx from 'clsx';
import { TeamSeason, NCAAPlayerSeasonStats } from '@macfax/core/types';
import { TeamRanks, TeamChecklist, CinderellaIndexResult } from '@macfax/core/lib/rankings';
import type { TeamStatRanks } from '@macfax/core/lib/teamStats';
import { api } from '@/lib/api';
import { isHiddenRoute } from '@macfax/core/lib/hiddenRoutes';
import OverviewTab from './OverviewTab';
import TeamStatsTab from './TeamStatsTab';
import ResumeTab from './ResumeTab';
import ScheduleTab from './ScheduleTab';
import PlayersTab from './PlayersTab';
import { seasonYearFromDisplay } from './format';
import { parseTab, tabQuery, type TabId } from './tabs';

interface TeamPageTabsProps {
  team: TeamSeason;
  ranks: TeamRanks;
  checklist: TeamChecklist | null;
  cinderella: CinderellaIndexResult;
  statRanks: TeamStatRanks;
  /** Set when viewing a past season; current-season-only sections hide. */
  pastSeason?: number;
}

export default function TeamPageTabs({ team, ranks, checklist, cinderella, statRanks, pastSeason }: TeamPageTabsProps) {
  // Roster Outlook projects the next season from the current roster: current season only
  const outlookAvailable = !isHiddenRoute('/ncaa/outlook');
  const showOutlook = outlookAvailable && !pastSeason;

  // The tab lives in ?tab= (with ?season= kept). Switching pushes a history entry, so Back returns to
  // the previous tab. Native pushState: Next keeps useSearchParams in sync without a server round trip,
  // and the page does not scroll.
  const searchParams = useSearchParams();
  const activeTab = parseTab(searchParams.get('tab'));
  // Phones: the tab band scrolls sideways; keep the active tab in view (a ?tab= link, a season switch)
  const activeRef = useRef<HTMLButtonElement | null>(null);
  useEffect(() => {
    activeRef.current?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  }, [activeTab]);
  const selectTab = (tab: TabId) => {
    if (tab === activeTab) return;
    window.history.pushState(null, '', tabQuery(searchParams.toString(), tab));
  };
  const [players, setPlayers] = useState<NCAAPlayerSeasonStats[]>([]);
  const [playersLoading, setPlayersLoading] = useState(false);
  const [playersLoaded, setPlayersLoaded] = useState(false);
  // A failed fetch is not "loaded": it is tried again the next time Overview or Players is opened.
  const [playersFailed, setPlayersFailed] = useState(false);
  const rosterInFlight = useRef(false);

  useEffect(() => {
    // Overview's Top Players and the Players tab share one roster fetch
    if ((activeTab === 'players' || activeTab === 'overview') && !playersLoaded && !rosterInFlight.current) {
      rosterInFlight.current = true;
      setPlayersLoading(true);
      setPlayersFailed(false);
      api.getTeamRoster(team.teamId, seasonYearFromDisplay(team.season))
        .then((data) => { setPlayers(data); setPlayersLoaded(true); })
        .catch(() => { setPlayers([]); setPlayersFailed(true); })
        .finally(() => { rosterInFlight.current = false; setPlayersLoading(false); });
    }
  }, [activeTab, playersLoaded, team.teamId, team.season]);

  const tabs = [
    { id: 'overview' as TabId, label: 'Overview' },
    { id: 'team-stats' as TabId, label: 'Team Stats' },
    { id: 'resume' as TabId, label: 'Resume' },
    { id: 'schedule' as TabId, label: 'Schedule' },
    { id: 'players' as TabId, label: 'Players' },
  ];
  
  return (
    <div>
      {/* Tab nav — dark ink band extending from header, 4px teal separator */}
      <div className="bg-ink border-b-4 border-brand">
        <div className="max-w-[1240px] mx-auto px-4 sm:px-8">
          {/* on a phone the tabs scroll sideways inside the band, never the page */}
          <div className="flex gap-1 overflow-x-auto">
            {tabs.map((tab) => (
              <button
                key={tab.id}
                ref={activeTab === tab.id ? activeRef : undefined}
                onClick={() => selectTab(tab.id)}
                className={clsx(
                  'px-[18px] py-[14px] font-display font-semibold text-[14px] tracking-[0.05em] uppercase border-b-[3px] transition-colors whitespace-nowrap shrink-0',
                  activeTab === tab.id
                    ? 'text-white border-brand'
                    : 'text-ink-fg2 border-transparent hover:text-white',
                )}
              >
                {tab.label}
              </button>
            ))}
            {showOutlook && (
              <Link
                href={`/ncaa/outlook/${team.teamId}`}
                className="px-[18px] py-[14px] font-display font-semibold text-[14px] tracking-[0.05em] uppercase border-b-[3px] border-transparent text-ink-fg2 hover:text-white transition-colors inline-flex items-center gap-1 whitespace-nowrap shrink-0"
              >
                Outlook
                <span className="text-brand text-xs font-semibold">↗</span>
              </Link>
            )}
          </div>
        </div>
      </div>

      {/* Tab Content */}
      <div className="max-w-[1240px] mx-auto px-4 sm:px-8 py-8">
        {pastSeason && outlookAvailable && (
          <p className="mb-6 text-sm text-text-muted">
            Viewing {team.season}. Roster Outlook covers the current season only, so it is hidden here.
          </p>
        )}
        {activeTab === 'overview' && (
          <OverviewTab
            team={team}
            ranks={ranks}
            statRanks={statRanks}
            checklist={checklist}
            cinderella={cinderella}
            players={players}
            playersLoading={playersLoading || (!playersLoaded && !playersFailed)}
            playersFailed={playersFailed}
            onSelectTab={selectTab}
          />
        )}
        {activeTab === 'team-stats' && <TeamStatsTab team={team} statRanks={statRanks} />}
        {activeTab === 'resume' && <ResumeTab team={team} ranks={ranks} />}
        {activeTab === 'schedule' && <ScheduleTab team={team} />}
        {activeTab === 'players' && <PlayersTab players={players} loading={playersLoading || (!playersLoaded && !playersFailed)} failed={playersFailed} seasonDisplay={team.season} season={seasonYearFromDisplay(team.season)} teamSlug={team.teamId} />}
      </div>
    </div>
  );
}
