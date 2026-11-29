'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import clsx from 'clsx';
import { TeamSeason, NCAAPlayerSeasonStats } from '@macfax/core/types';
import { TeamRanks, TeamChecklist, CinderellaIndexResult } from '@macfax/core/lib/rankings';
import { api } from '@/lib/api';
import { isHiddenRoute } from '@macfax/core/lib/hiddenRoutes';
import OverviewTab from './OverviewTab';
import FourFactorsTab from './FourFactorsTab';
import OffenseDefenseTab from './OffenseDefenseTab';
import ResumeTab from './ResumeTab';
import ChartsTab from './ChartsTab';
import GameLogTab from './GameLogTab';
import PlayersTab from './PlayersTab';
import { seasonYearFromDisplay } from './format';

interface TeamPageTabsProps {
  team: TeamSeason;
  ranks: TeamRanks;
  checklist: TeamChecklist | null;
  cinderella: CinderellaIndexResult;
  /** Set when viewing a past season; current-season-only sections hide. */
  pastSeason?: number;
}

type TabId = 'overview' | 'four-factors' | 'offense-defense' | 'resume' | 'charts' | 'game-log' | 'players';

export default function TeamPageTabs({ team, ranks, checklist, cinderella, pastSeason }: TeamPageTabsProps) {
  // Roster Outlook projects the next season from the current roster: current season only
  const outlookAvailable = !isHiddenRoute('/ncaa/outlook');
  const showOutlook = outlookAvailable && !pastSeason;

  const [activeTab, setActiveTab] = useState<TabId>('overview');
  const [players, setPlayers] = useState<NCAAPlayerSeasonStats[]>([]);
  const [playersLoading, setPlayersLoading] = useState(false);
  const [playersLoaded, setPlayersLoaded] = useState(false);

  useEffect(() => {
    if (activeTab === 'players' && !playersLoaded) {
      setPlayersLoading(true);
      api.getTeamRoster(team.teamId, seasonYearFromDisplay(team.season))
        .then((data) => { setPlayers(data); setPlayersLoaded(true); })
        .catch(() => setPlayers([]))
        .finally(() => setPlayersLoading(false));
    }
  }, [activeTab, playersLoaded, team.teamId, team.season]);
  
  const tabs = [
    { id: 'overview' as TabId, label: 'Overview' },
    { id: 'four-factors' as TabId, label: 'Four Factors' },
    { id: 'offense-defense' as TabId, label: 'Off/Def' },
    { id: 'resume' as TabId, label: 'Resume' },
    { id: 'charts' as TabId, label: 'Charts' },
    { id: 'game-log' as TabId, label: 'Game Log' },
    { id: 'players' as TabId, label: 'Players' },
  ];
  
  return (
    <div>
      {/* Tab nav — dark ink band extending from header, 4px teal separator */}
      <div className="bg-ink border-b-4 border-brand">
        <div className="max-w-[1240px] mx-auto px-8">
          <div className="flex gap-1">
            {tabs.map((tab) => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={clsx(
                  'px-[18px] py-[14px] font-display font-semibold text-[14px] tracking-[0.05em] uppercase border-b-[3px] transition-colors',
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
                className="px-[18px] py-[14px] font-display font-semibold text-[14px] tracking-[0.05em] uppercase border-b-[3px] border-transparent text-ink-fg2 hover:text-white transition-colors inline-flex items-center gap-1"
              >
                Outlook
                <span className="text-brand text-xs font-semibold">↗</span>
              </Link>
            )}
          </div>
        </div>
      </div>

      {/* Tab Content */}
      <div className="max-w-[1240px] mx-auto px-8 py-8">
        {pastSeason && outlookAvailable && (
          <p className="mb-6 text-sm text-text-muted">
            Viewing {team.season}. Roster Outlook covers the current season only, so it is hidden here.
          </p>
        )}
        {activeTab === 'overview' && <OverviewTab team={team} ranks={ranks} checklist={checklist} cinderella={cinderella} />}
        {activeTab === 'four-factors' && <FourFactorsTab team={team} ranks={ranks} />}
        {activeTab === 'offense-defense' && <OffenseDefenseTab team={team} ranks={ranks} />}
        {activeTab === 'resume' && <ResumeTab team={team} ranks={ranks} />}
        {activeTab === 'charts' && <ChartsTab team={team} />}
        {activeTab === 'game-log' && <GameLogTab team={team} />}
        {activeTab === 'players' && <PlayersTab players={players} loading={playersLoading} seasonDisplay={team.season} />}
      </div>
    </div>
  );
}
