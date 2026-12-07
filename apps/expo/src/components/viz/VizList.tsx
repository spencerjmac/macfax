import { Pressable, Text, View } from 'react-native';

import { VizArt } from '@/src/components/hub/VizArt';
import { ExternalLink, ScatterChart } from '@/src/components/ui/icons';
import { Container } from '@/src/components/ui/Screen';
import type { VizCard } from '@/src/config/vizCards';
import { openLink } from '@/src/lib/links';
import { palette } from '@/src/theme/tokens';

function CardArt({ art }: { art: VizCard['art'] }) {
  if (art === 'generic') return <ScatterChart color={palette.brand2} size={40} strokeWidth={1.25} />;
  return <VizArt kind={art} />;
}

/** One visualization card. Cards for charts in the app open the screen; others open the website. */
function VizCardView({ card }: { card: VizCard }) {
  const inApp = card.target.kind === 'app';
  return (
    <Pressable
      onPress={() => openLink(card.target)}
      accessibilityRole="link"
      className="w-full overflow-hidden rounded-2xl border border-ink-line bg-ink-2 active:border-brand md:w-[48%]"
    >
      <View className="h-[150px] items-center justify-center border-b border-ink-line bg-ink">
        <CardArt art={card.art} />
      </View>
      <View className="gap-2 p-5">
        <Text className="font-sans-semibold text-[11px] uppercase tracking-wider text-ink-fg2">{card.kicker}</Text>
        <Text className="font-display text-[19px] uppercase text-text-onDark">{card.title}</Text>
        <Text className="font-sans text-[13.5px] leading-5 text-ink-fg2">{card.body}</Text>
        <View className="flex-row items-center justify-between pt-1">
          <View className="flex-row items-center gap-1.5">
            <Text className="font-display-semibold text-[13px] uppercase tracking-wider text-brand">
              {inApp ? 'Open' : 'Open on web'}
            </Text>
            {inApp ? null : <ExternalLink color={palette.brand} size={13} strokeWidth={1.5} />}
          </View>
          <Text className="font-mono text-[11px] text-ink-fg2">{card.date}</Text>
        </View>
      </View>
    </Pressable>
  );
}

/** The Viz tab's list of cards for the selected sport. */
export function VizList({ cards, title, intro }: { cards: VizCard[]; title: string; intro: string }) {
  return (
    <View className="flex-1 bg-bg">
      <View className="border-b border-ink-line bg-ink">
        <Container className="gap-2 py-5 md:py-8">
          <Text className="font-display text-3xl uppercase text-text-onDark md:text-5xl">{title}</Text>
          <Text className="font-sans text-[15px] text-ink-fg2">{intro}</Text>
        </Container>
      </View>
      <Container className="flex-row flex-wrap gap-4 py-8">
        {cards.map((card) => (
          <VizCardView key={card.title} card={card} />
        ))}
      </Container>
    </View>
  );
}
