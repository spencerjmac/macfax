import { ScrollScreen } from '@/src/components/ui/Screen';
import { SportGate } from '@/src/components/ui/ComingSoon';
import { VizList } from '@/src/components/viz/VizList';
import { NBA_VIZ_CARDS, NCAA_VIZ_CARDS } from '@/src/config/vizCards';
import { useSelectedSport } from '@/src/store/hooks';

/** Viz tab: visualization cards for the selected sport (the website's /ncaa/viz and /nba/viz lists). */
export default function VizScreen() {
  const sport = useSelectedSport();
  const cards = sport.id === 'nba' ? NBA_VIZ_CARDS : NCAA_VIZ_CARDS;
  return (
    <SportGate screen="viz" label="Viz">
      <ScrollScreen>
        <VizList
          cards={cards}
          title="Visualizations"
          intro={`Charts that tell a story beyond the box score — read the ${sport.label} season at a glance.`}
        />
      </ScrollScreen>
    </SportGate>
  );
}
