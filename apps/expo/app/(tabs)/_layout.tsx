import { Tabs } from 'expo-router';
import { Ellipsis, House, ScatterChart, Swords, Trophy } from '@/src/components/ui/icons';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { AppHeader } from '@/src/components/ui/AppHeader';
import { fontFamily, ink, palette } from '@/src/theme/tokens';

const TAB_BAR_HEIGHT = 60;

/** The five bottom tabs. Each tab screen gets the shared header with the wordmark and the sport chip. */
export default function TabsLayout() {
  const insets = useSafeAreaInsets();

  return (
    <Tabs
      screenOptions={{
        header: ({ options }) => <AppHeader title={options.title} showSportChip />,
        sceneStyle: { backgroundColor: palette.bg },
        // The default 49px bar clips the label under the icon with this font, so set the height explicitly.
        tabBarStyle: {
          backgroundColor: ink[2],
          borderTopColor: ink.line,
          height: TAB_BAR_HEIGHT + insets.bottom,
          paddingTop: 4,
        },
        tabBarActiveTintColor: palette.brand2,
        tabBarInactiveTintColor: ink.fg2,
        tabBarLabelStyle: { fontFamily: fontFamily['sans-medium'], fontSize: 11 },
      }}
    >
      <Tabs.Screen
        name="index"
        options={{ title: 'Home', tabBarIcon: ({ color, size }) => <House color={color} size={size} strokeWidth={1.5} /> }}
      />
      <Tabs.Screen
        name="ratings"
        options={{ title: 'Rankings', tabBarIcon: ({ color, size }) => <Trophy color={color} size={size} strokeWidth={1.5} /> }}
      />
      <Tabs.Screen
        name="viz"
        options={{ title: 'Viz', tabBarIcon: ({ color, size }) => <ScatterChart color={color} size={size} strokeWidth={1.5} /> }}
      />
      <Tabs.Screen
        name="matchup"
        options={{ title: 'Matchup', tabBarIcon: ({ color, size }) => <Swords color={color} size={size} strokeWidth={1.5} /> }}
      />
      <Tabs.Screen
        name="more"
        options={{ title: 'More', tabBarIcon: ({ color, size }) => <Ellipsis color={color} size={size} strokeWidth={1.5} /> }}
      />
    </Tabs>
  );
}
