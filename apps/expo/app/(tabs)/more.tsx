import { router } from 'expo-router';
import { Pressable, Text } from 'react-native';

import { ArrowRight, BookOpen } from '@/src/components/ui/icons';
import { Container, ScrollScreen } from '@/src/components/ui/Screen';
import { ink, palette } from '@/src/theme/tokens';

/** More tab: links to the screens that are not tabs. Not tied to the selected sport. */
export default function MoreScreen() {
  return (
    <ScrollScreen>
      <Container className="py-8">
        <Pressable
          onPress={() => router.push('/methodology')}
          accessibilityRole="link"
          className="flex-row items-center gap-4 rounded-xl border border-ink-line bg-ink-2 p-5 active:border-brand"
        >
          <BookOpen color={palette.brand2} size={24} strokeWidth={1.5} />
          <Text className="flex-1">
            <Text className="font-sans-semibold text-base text-text-onDark">Methodology{'\n'}</Text>
            <Text className="font-sans text-sm text-ink-fg2">What each metric measures and how it is calculated.</Text>
          </Text>
          <ArrowRight color={ink.fg2} size={20} strokeWidth={1.5} />
        </Pressable>
      </Container>
    </ScrollScreen>
  );
}
