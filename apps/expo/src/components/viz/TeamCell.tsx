import { Text, View } from 'react-native';

import { TeamLogo } from '@/src/components/ui/TeamLogo';

/** Finish badges, as the website's viz tables show them. */
const FINISH_BADGE: Record<string, string> = {
  Champ: '🏆',
  Champion: '🏆',
  'Runner-Up': '🥈',
  'Final Four': '🥉',
  'Conf Finals': '🥉',
};

interface TeamCellProps {
  logoUrl: string | null;
  name: string;
  /** Tournament seed (NCAA) or conference seed (NBA), shown before the name. */
  seed?: number | null;
  /** "#" before an NBA conference seed, as the website writes it. */
  seedPrefix?: string;
  finish?: string | null;
  /** The small line under the name: conference, and the region when there is one. */
  subtitle: string;
}

/** The Team cell of the Crystal Ball and Cinderella tables: logo, seed, name, finish badge, and conference. */
export function TeamCell({ logoUrl, name, seed, seedPrefix = '', finish, subtitle }: TeamCellProps) {
  return (
    <View className="flex-row items-center gap-2">
      <TeamLogo uri={logoUrl} name={name} size={26} />
      <View className="flex-1">
        <Text numberOfLines={1} className="font-sans-medium text-sm text-text-onDark">
          {seed != null ? <Text className="font-sans-bold text-[11px] text-brand2">{seedPrefix}{seed} </Text> : null}
          {name}
          {finish && FINISH_BADGE[finish] ? ` ${FINISH_BADGE[finish]}` : ''}
        </Text>
        <Text numberOfLines={1} className="font-sans text-[11px] text-ink-fg2">
          {subtitle}
        </Text>
      </View>
    </View>
  );
}
