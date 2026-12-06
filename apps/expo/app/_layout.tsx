import '../global.css';

import { IBMPlexMono_400Regular } from '@expo-google-fonts/ibm-plex-mono/400Regular';
import { IBMPlexMono_500Medium } from '@expo-google-fonts/ibm-plex-mono/500Medium';
import { IBMPlexMono_600SemiBold } from '@expo-google-fonts/ibm-plex-mono/600SemiBold';
import { Inter_400Regular } from '@expo-google-fonts/inter/400Regular';
import { Inter_500Medium } from '@expo-google-fonts/inter/500Medium';
import { Inter_600SemiBold } from '@expo-google-fonts/inter/600SemiBold';
import { Inter_700Bold } from '@expo-google-fonts/inter/700Bold';
import { Oswald_400Regular } from '@expo-google-fonts/oswald/400Regular';
import { Oswald_500Medium } from '@expo-google-fonts/oswald/500Medium';
import { Oswald_600SemiBold } from '@expo-google-fonts/oswald/600SemiBold';
import { Oswald_700Bold } from '@expo-google-fonts/oswald/700Bold';
import { useFonts } from 'expo-font';
import { Stack } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import { useEffect } from 'react';
import { Provider } from 'react-redux';

import { AppHeader } from '@/src/components/ui/AppHeader';
import { store } from '@/src/store';
import { useAppSelector } from '@/src/store/hooks';
import { palette } from '@/src/theme/tokens';

// Keep the splash screen up until the fonts and the saved sport choice are ready (see AppShell).
SplashScreen.preventAutoHideAsync();

export default function RootLayout() {
  const [loaded, error] = useFonts({
    Inter_400Regular,
    Inter_500Medium,
    Inter_600SemiBold,
    Inter_700Bold,
    IBMPlexMono_400Regular,
    IBMPlexMono_500Medium,
    IBMPlexMono_600SemiBold,
    Oswald_400Regular,
    Oswald_500Medium,
    Oswald_600SemiBold,
    Oswald_700Bold,
  });

  return (
    // The Redux store is available to every screen below this Provider.
    <Provider store={store}>
      <AppShell fontsReady={loaded || Boolean(error)} />
    </Provider>
  );
}

/**
 * The navigation stack. Waits (splash screen up) for the fonts and for the
 * saved sport choice, so an NBA user never sees an NCAA screen flash first.
 */
function AppShell({ fontsReady }: { fontsReady: boolean }) {
  const sportLoaded = useAppSelector((state) => state.sport.hasLoaded);
  const ready = fontsReady && sportLoaded;

  useEffect(() => {
    if (ready) SplashScreen.hideAsync();
  }, [ready]);

  if (!ready) return null;

  return (
    <>
      {/* Tabs are the root screen; detail screens push on top of them with a back button. */}
      <Stack
        screenOptions={{
          header: ({ options }) => <AppHeader title={options.title} showBack />,
          contentStyle: { backgroundColor: palette.bg },
        }}
      >
        <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
        <Stack.Screen name="team/[slug]" options={{ title: 'Team' }} />
        <Stack.Screen name="viz/landscape" options={{ title: 'Efficiency Landscape' }} />
        <Stack.Screen name="viz/trapezoid" options={{ title: 'Trapezoid of Excellence' }} />
        <Stack.Screen name="viz/luck-chart" options={{ title: 'Luck Chart' }} />
        <Stack.Screen name="viz/crystal-ball" options={{ title: 'Crystal Ball' }} />
        <Stack.Screen name="viz/cinderella" options={{ title: 'Cinderella Index' }} />
        <Stack.Screen name="methodology/index" options={{ title: 'Methodology' }} />
        <Stack.Screen name="methodology/[slug]" options={{ title: 'Methodology' }} />
        <Stack.Screen name="gate" options={{ title: 'Dev gate' }} />
      </Stack>
      <StatusBar style="light" />
    </>
  );
}
