import { useMemo, useState } from 'react';
import { Keyboard, Pressable, Text, TextInput, View } from 'react-native';

import { Search } from '@/src/components/ui/icons';
import { TeamLogo } from '@/src/components/ui/TeamLogo';
import { ink } from '@/src/theme/tokens';

export interface SearchableTeam {
  slug: string;
  name: string;
  subtitle: string;
  logoUrl: string | null;
}

const MAX_RESULTS = 6;

/**
 * A search box over a chart's teams. Picking a result calls onSelect with the
 * team's slug; the screen highlights it on the chart and shows its card.
 */
export function TeamSearch({ teams, onSelect }: { teams: SearchableTeam[]; onSelect: (slug: string) => void }) {
  const [query, setQuery] = useState('');
  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return [];
    // Names that start with the query first, then any that contain it.
    const starts = teams.filter((t) => t.name.toLowerCase().startsWith(q));
    const contains = teams.filter((t) => !t.name.toLowerCase().startsWith(q) && t.name.toLowerCase().includes(q));
    return [...starts, ...contains].slice(0, MAX_RESULTS);
  }, [query, teams]);

  const pick = (slug: string) => {
    setQuery('');
    Keyboard.dismiss();
    onSelect(slug);
  };

  return (
    <View className="gap-1">
      <View className="h-10 flex-row items-center gap-2 rounded-lg border border-ink-line bg-ink-2 px-3">
        <Search color={ink.fg2} size={16} strokeWidth={1.5} />
        <TextInput
          value={query}
          onChangeText={setQuery}
          placeholder="Find a team on the chart"
          placeholderTextColor={ink.fg2}
          autoCapitalize="none"
          autoCorrect={false}
          clearButtonMode="while-editing"
          returnKeyType="search"
          onSubmitEditing={() => results[0] && pick(results[0].slug)}
          className="h-10 flex-1 font-sans text-base text-text-onDark outline-none"
        />
      </View>
      {results.length > 0 ? (
        <View className="overflow-hidden rounded-lg border border-ink-line bg-ink-2">
          {results.map((team, i) => (
            <Pressable
              key={team.slug}
              onPress={() => pick(team.slug)}
              accessibilityRole="button"
              className={`flex-row items-center gap-2 px-3 py-2 active:bg-ink-3 ${i > 0 ? 'border-t border-ink-line' : ''}`}
            >
              <TeamLogo uri={team.logoUrl} name={team.name} size={22} />
              <Text numberOfLines={1} className="flex-1 font-sans-medium text-sm text-text-onDark">
                {team.name}
              </Text>
              <Text className="font-sans text-xs text-ink-fg2">{team.subtitle}</Text>
            </Pressable>
          ))}
        </View>
      ) : query.trim() ? (
        <Text className="px-1 font-sans text-xs text-ink-fg2">No team matches “{query.trim()}”.</Text>
      ) : null}
    </View>
  );
}
