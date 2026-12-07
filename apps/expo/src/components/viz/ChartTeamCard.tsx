import { Pressable, Text, View } from 'react-native';

import { ExternalLink, X } from '@/src/components/ui/icons';
import { TeamLogo } from '@/src/components/ui/TeamLogo';
import { ink } from '@/src/theme/tokens';

export interface TeamCardData {
  slug: string;
  name: string;
  logoUrl: string | null;
  /** Small line under the name: conference, record. */
  subtitle: string;
  /** Label and value pairs: rank, AdjEM, AdjO, AdjD. */
  stats: { label: string; value: string }[];
}

interface ChartTeamCardProps {
  team: TeamCardData;
  /** "Open team" for an app screen; the website link shows an external-link icon. */
  opensWebsite: boolean;
  onOpen: () => void;
  onClose: () => void;
}

/** The native card under a chart for the team picked by tap or search. Replaces the in-chart tooltips. */
export function ChartTeamCard({ team, opensWebsite, onOpen, onClose }: ChartTeamCardProps) {
  return (
    <View className="gap-3 rounded-lg border border-ink-line bg-ink-2 p-4">
      <View className="flex-row items-center gap-3">
        <TeamLogo uri={team.logoUrl} name={team.name} size={40} />
        <View className="flex-1">
          <Text numberOfLines={1} className="font-display text-lg uppercase text-text-onDark">
            {team.name}
          </Text>
          <Text numberOfLines={1} className="font-sans text-xs text-ink-fg2">
            {team.subtitle}
          </Text>
        </View>
        <Pressable onPress={onClose} accessibilityRole="button" accessibilityLabel="Close" hitSlop={8} className="p-1">
          <X color={ink.fg2} size={18} strokeWidth={1.5} />
        </Pressable>
      </View>
      <View className="flex-row">
        {team.stats.map((stat) => (
          <View key={stat.label} className="flex-1 items-center">
            <Text className="font-sans-semibold text-[10px] uppercase tracking-wider text-ink-fg2">{stat.label}</Text>
            <Text className="font-mono text-base text-text-onDark">{stat.value}</Text>
          </View>
        ))}
      </View>
      <Pressable
        onPress={onOpen}
        accessibilityRole="link"
        className="h-10 flex-row items-center justify-center gap-2 rounded-lg bg-brand active:opacity-80"
      >
        <Text className="font-sans-semibold text-sm text-white">Open team</Text>
        {opensWebsite ? <ExternalLink color={'#ffffff'} size={14} strokeWidth={1.75} /> : null}
      </Pressable>
    </View>
  );
}
