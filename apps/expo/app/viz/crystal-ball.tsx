import { NbaCrystalBall } from '@/src/components/viz/NbaCrystalBall';
import { NcaaCrystalBall } from '@/src/components/viz/NcaaCrystalBall';
import { useSelectedSport } from '@/src/store/hooks';

/** Pushed from the Viz tab and the hub: Crystal Ball for the selected sport. */
export default function CrystalBallScreen() {
  const sport = useSelectedSport();
  return sport.id === 'nba' ? <NbaCrystalBall key="nba" /> : <NcaaCrystalBall key="ncaa" />;
}
