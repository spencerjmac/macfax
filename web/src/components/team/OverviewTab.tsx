import { TeamSeason } from '@macfax/core/types';
import { TeamRanks, TeamChecklist, CinderellaIndexResult } from '@macfax/core/lib/rankings';
import { StatCard, MetricCard } from '../StatCards';
import ChampionChecklistCard from '../ChampionChecklistCard';
import CinderellaCard from './CinderellaCard';
import { formatPercent } from './format';

// Overview Tab
export default function OverviewTab({ 
  team, 
  ranks, 
  checklist,
  cinderella,
}: { 
  team: TeamSeason; 
  ranks: TeamRanks;
  checklist: TeamChecklist | null;
  cinderella: CinderellaIndexResult;
}) {
  return (
    <div className="space-y-8">
      {/* Core Metrics - 4 cards in a row */}
      <div>
        <h2 className="text-2xl font-bold mb-4">Core Metrics</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          <MetricCard
            label="Adjusted Efficiency Margin"
            value={team.adjEM.toFixed(2)}
            rank={ranks.adjEM}
            color="text-brand"
          />
          <MetricCard
            label="Adjusted Offensive Efficiency"
            value={team.adjO.toFixed(1)}
            rank={ranks.adjO}
            color="text-success"
          />
          <MetricCard
            label="Adjusted Defensive Efficiency"
            value={team.adjD.toFixed(1)}
            rank={ranks.adjD}
            color="text-secondary"
          />
          <MetricCard
            label="Adjusted Tempo"
            value={team.adjTempo.toFixed(1)}
            rank={ranks.adjT}
            color="text-text-primary"
          />
        </div>
      </div>
      
      {/* Two-column layout: Four Factor Index + Champion Checklist */}
      <div className="grid md:grid-cols-2 gap-6">
        {/* Left: Four Factor Index & Quick Stats */}
        <div className="space-y-6">
          <div>
            <h2 className="text-2xl font-bold mb-4">Four Factor Performance</h2>
            
            {/* Four Factor Index */}
            {team.four_factor_index_100 != null && (
              <div className="p-6 bg-gradient-to-br from-brand/10 to-brand/5 border border-brand/20 rounded-lg mb-4">
                <div className="flex items-start justify-between gap-2 mb-2">
                  <div className="text-text-muted text-sm">Four Factor Index (WZ100)</div>
                  {ranks.fourFactorIndex && (
                    <div className="text-xs font-mono px-2 py-0.5 rounded bg-brand/20 text-brand font-semibold">
                      #{ranks.fourFactorIndex}
                    </div>
                  )}
                </div>
                <div className="text-5xl font-bold font-mono text-brand mb-2">
                  {team.four_factor_index_100.toFixed(1)}
                </div>
                <p className="text-xs text-text-muted">
                  Overall four-factor dominance score
                </p>
              </div>
            )}
            
            {/* Four Factors Snapshot */}
            <div className="grid grid-cols-2 gap-3">
              <StatCard 
                label="eFG%" 
                value={formatPercent(team.eFG)}
                rank={ranks.eFG}
              />
              <StatCard 
                label="TOV%" 
                value={formatPercent(team.tov)}
                rank={ranks.tov}
              />
              <StatCard 
                label="ORB%" 
                value={formatPercent(team.orb)}
                rank={ranks.orb}
              />
              <StatCard 
                label="FTR" 
                value={formatPercent(team.ftr)}
                rank={ranks.ftr}
              />
            </div>
          </div>
        </div>
        
        {/* Right: Champion Checklist */}
        {checklist && (
          <ChampionChecklistCard
            passedCount={checklist.passedCount}
            total={checklist.total}
            items={checklist.items}
            basis={checklist.basis}
            titleProfile={checklist.titleProfile}
            inactive={checklist.inactive}
          />
        )}
      </div>

      {/* Cinderella Index — only shown for seeds 9+ after bracket is set */}
      {team.tournament_seed != null && team.tournament_seed >= 9 && (
        <CinderellaCard team={team} cin={cinderella} />
      )}
    </div>
  );
}
