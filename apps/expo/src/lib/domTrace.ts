import { useNavigation } from 'expo-router';
import { useEffect, useRef } from 'react';

/**
 * Dev-only tracer for `DomWebView.injectJavaScript … unable to find view with
 * tag`. Expo's DOM wrapper calls injectJavaScript once per render of the DOM
 * component's wrapper (and for native-action results), and the native side
 * looks the view up by tag when it runs the call, later. This logs, with
 * timestamps, each such render (and which props changed), mounts and
 * unmounts, and the screen's focus / blur / beforeRemove / transition events,
 * so an error in the console can be matched to what happened just before it.
 * Off unless EXPO_PUBLIC_DOM_TRACE=1 in a development build; a no-op otherwise.
 */
export const DOM_TRACE = __DEV__ && process.env.EXPO_PUBLIC_DOM_TRACE === '1';

const t0 = Date.now();
const log = (label: string, message: string) => console.log(`[dom-trace +${Date.now() - t0}ms] ${label}: ${message}`);

function useRealTrace(label: string, props: Record<string, unknown>) {
  const navigation = useNavigation();
  const previous = useRef<Record<string, unknown> | null>(null);

  // Runs after every render of the traced wrapper, which is when Expo injects the new props.
  useEffect(() => {
    const before = previous.current;
    const changed = before ? Object.keys(props).filter((key) => !Object.is(before[key], props[key])) : ['(first render)'];
    log(label, `render -> injectJavaScript; changed: ${changed.length ? changed.join(', ') : 'nothing (wasted render)'}`);
    previous.current = props;
  });

  useEffect(() => {
    log(label, 'mounted');
    return () => log(label, 'unmounted');
  }, [label]);

  useEffect(() => {
    const events = ['focus', 'blur', 'beforeRemove', 'transitionStart', 'transitionEnd'] as const;
    // The stack navigator's events are not all in the base navigation type.
    const nav = navigation as unknown as { addListener: (event: string, cb: (e?: unknown) => void) => () => void };
    const unsubscribers = events.map((event) => nav.addListener(event, () => log(label, `navigation ${event}`)));
    return () => unsubscribers.forEach((off) => off());
  }, [label, navigation]);
}

export const useDomTrace: (label: string, props: Record<string, unknown>) => void = DOM_TRACE ? useRealTrace : () => {};
