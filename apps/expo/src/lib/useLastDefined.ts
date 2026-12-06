import { useState } from 'react';

/**
 * The latest value that was not undefined. A control that depends on loaded data
 * (the tournament filters) uses it to stay put while the next request is loading.
 * Updates during render, React's pattern for state derived from props.
 */
export function useLastDefined<T>(value: T | undefined, initial: T): T {
  const [last, setLast] = useState(initial);
  if (value !== undefined && value !== last) setLast(value);
  return last;
}
