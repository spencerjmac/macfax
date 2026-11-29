import { TeamSeason } from '@macfax/core/types';

// Charts Tab (placeholder)
export default function ChartsTab({ team }: { team: TeamSeason }) {
  return (
    <div className="space-y-8">
      <h2 className="text-2xl font-bold mb-4">Visualizations</h2>
      <div className="grid md:grid-cols-2 gap-6">
        <div className="p-12 bg-ui-surface border border-ui-border rounded-lg text-center">
          <div className="text-6xl mb-4">📊</div>
          <h3 className="font-bold text-lg mb-2">Trapezoid of Excellence</h3>
          <p className="text-text-muted text-sm">Coming soon</p>
        </div>
        <div className="p-12 bg-ui-surface border border-ui-border rounded-lg text-center">
          <div className="text-6xl mb-4">📈</div>
          <h3 className="font-bold text-lg mb-2">Season Trends</h3>
          <p className="text-text-muted text-sm">Coming soon</p>
        </div>
        <div className="p-12 bg-ui-surface border border-ui-border rounded-lg text-center">
          <div className="text-6xl mb-4">🎯</div>
          <h3 className="font-bold text-lg mb-2">Shot Chart</h3>
          <p className="text-text-muted text-sm">Coming soon</p>
        </div>
        <div className="p-12 bg-ui-surface border border-ui-border rounded-lg text-center">
          <div className="text-6xl mb-4">🏆</div>
          <h3 className="font-bold text-lg mb-2">Championship Probability</h3>
          <p className="text-text-muted text-sm">Coming soon</p>
        </div>
      </div>
    </div>
  );
}
