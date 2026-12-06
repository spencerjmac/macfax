import type { SportScreen } from '@macfax/core/config/sports';
import { Text, View } from 'react-native';

import { Clock } from '@/src/components/ui/icons';
import { useSelectedSport } from '@/src/store/hooks';
import { ink } from '@/src/theme/tokens';

/** Shown where the selected sport has no screen in the app yet. */
export function ComingSoon({ label }: { label: string }) {
  const sport = useSelectedSport();
  return (
    <View className="flex-1 items-center justify-center gap-2 bg-bg p-8">
      <Clock color={ink.fg2} size={28} strokeWidth={1.5} />
      <Text className="text-center font-sans-semibold text-base text-text-onDark">
        {sport.label} {label} is coming soon
      </Text>
      <Text className="max-w-[420px] text-center font-sans text-sm text-ink-fg2">
        This screen has not been built for {sport.label} yet. Use the sport picker in the header to switch sports.
      </Text>
    </View>
  );
}

interface SportGateProps {
  /** The registry flag (`screens[screen]` in sports.ts) that says whether the selected sport has this screen. */
  screen: SportScreen;
  /** Screen name for the ComingSoon message, e.g. "Viz". */
  label: string;
  /** The real screen. Leave out for a placeholder tab: ComingSoon shows either way. */
  children?: React.ReactNode;
}

/**
 * Wrap a tab screen's content: shows it when the selected sport supports the
 * screen, otherwise ComingSoon. The children's hooks only run when they are shown.
 */
export function SportGate({ screen, label, children }: SportGateProps) {
  const sport = useSelectedSport();
  if (!sport.screens[screen] || !children) return <ComingSoon label={label} />;
  return <>{children}</>;
}
