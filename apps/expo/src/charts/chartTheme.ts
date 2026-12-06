/** Colours and axis pieces shared by the DOM charts. */
export const AXIS_TEXT = '#8d9bb5';
export const GRID_LINE = '#1f2b43';
export const AXIS_LINE = '#3a4760';
export const MUTED_DOT = '#8d9bb5';
/** Ring drawn round the team picked by tap or search. */
export const HIGHLIGHT = '#f8fafc';
const HIGHLIGHT_EXTRA = 8;

/** The grid every chart uses, so corner labels can be placed by offset. */
export const GRID = { left: 52, right: 16, top: 30, bottom: 48 };

/** Axis shared by the charts: dark theme, edge labels hidden (they collide with the regular ones). */
export function valueAxis(
  name: string,
  min: number,
  max: number,
  options: { gap: number; inverse?: boolean; decimals?: number; hideZeroGridline?: boolean },
) {
  return {
    type: 'value' as const,
    min,
    max,
    inverse: options.inverse ?? false,
    name,
    nameLocation: 'middle' as const,
    nameGap: options.gap,
    nameTextStyle: { color: AXIS_TEXT, fontSize: 11 },
    axisLabel: {
      color: AXIS_TEXT,
      fontSize: 10,
      formatter: (v: number) => v.toFixed(options.decimals ?? 0),
      showMinLabel: false,
      showMaxLabel: false,
    },
    axisLine: { lineStyle: { color: AXIS_LINE } },
    splitLine: {
      lineStyle: {
        // Optionally no gridline at 0: it would sit right next to a reference line that is not at 0 (Luck's league average).
        color: options.hideZeroGridline ? (value?: number | string) => (Number(value) === 0 ? 'transparent' : GRID_LINE) : GRID_LINE,
        type: 'dashed' as const,
      },
    },
  };
}

/**
 * Axis bounds that fit the values with padding on both sides: a fraction of
 * the range, but at least `minPad`, so a handful of close teams still get room.
 * With no values, a fallback range.
 */
export function fitRange(values: number[], fallback: [number, number], fraction = 0.08, minPad = 1): [number, number] {
  if (values.length === 0) return fallback;
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const pad = Math.max((hi - lo) * fraction, minPad);
  return [lo - pad, hi + pad];
}

/** A reference-line label drawn inside the plot (the default 'end' position is outside it and gets clipped). */
export function refLineLabel(text: string) {
  return {
    show: true,
    formatter: text,
    position: 'insideEndTop' as const,
    color: AXIS_TEXT,
    fontSize: 10,
    backgroundColor: 'rgba(11,18,32,0.75)',
    padding: [1, 4],
    borderRadius: 3,
  };
}

// ---- Logos -----------------------------------------------------------------

const BASE_LOGO = 26;
/** A light disc behind every logo, so dark logos stay visible on the navy background. */
export const LOGO_DISC = 'rgba(241,245,249,0.92)';
const DISC_EXTRA = 4;
const POINT_DOT = 4;
const POINT_DOT_COLOR = '#c2cde0';
const RING_EXTRA = 6;

/**
 * Logo size for the number of logos drawn: full size up to 25, easing to about
 * 70% by 68, and staying there (68 to 100 and beyond).
 */
export function logoSize(count: number): number {
  const scale = count <= 25 ? 1 : count >= 68 ? 0.7 : 1 - (0.3 * (count - 25)) / (68 - 25);
  return Math.round(BASE_LOGO * scale);
}

/** How far a logo sits above its data point (negative y), so the exact-point dot shows beneath it. */
function pinOffset(size: number): [number, number] {
  return [0, -(size / 2 + DISC_EXTRA / 2 + POINT_DOT / 2 + 1)];
}

export interface LogoItem {
  value: [number, number];
  slug: string;
  logoUrl: string | null;
  starred: boolean;
  /** Colour of the plain circle drawn for a team without a logo. */
  fallbackColor: string;
}

/**
 * The layers for the teams drawn as logos, bottom to top: a small dot at each
 * exact data point, the brand ring of starred teams, a light disc, and the
 * logo itself, lifted just above its dot. A team without a logo is a plain
 * circle on its point. Only the logo layer takes taps.
 */
export function logoLayers(items: LogoItem[], ringColor: string, size: number) {
  const offset = pinOffset(size);
  const withLogo = items.filter((i) => i.logoUrl);
  const discSize = size + DISC_EXTRA;
  return [
    {
      type: 'scatter' as const,
      silent: true,
      z: 3,
      data: withLogo.map((i) => ({ value: i.value, symbol: 'circle', symbolSize: POINT_DOT, itemStyle: { color: POINT_DOT_COLOR } })),
    },
    {
      type: 'scatter' as const,
      silent: true,
      z: 4,
      data: withLogo
        .filter((i) => i.starred)
        .map((i) => ({ value: i.value, symbol: 'circle', symbolSize: discSize + RING_EXTRA, symbolOffset: offset, itemStyle: { color: ringColor } })),
    },
    {
      type: 'scatter' as const,
      silent: true,
      z: 5,
      data: withLogo.map((i) => ({ value: i.value, symbol: 'circle', symbolSize: discSize, symbolOffset: offset, itemStyle: { color: LOGO_DISC } })),
    },
    {
      type: 'scatter' as const,
      z: 6,
      data: items.map((i) =>
        i.logoUrl
          ? { value: i.value, slug: i.slug, symbol: `image://${i.logoUrl}`, symbolSize: size, symbolOffset: offset }
          : { value: i.value, slug: i.slug, symbol: 'circle', symbolSize: 10, itemStyle: { color: i.fallbackColor } },
      ),
    },
  ];
}

/**
 * A highlight ring and name label round one point's logo. Silent, so taps
 * reach the logo underneath. `size` is the logo's size; the ring follows the
 * logo's lift above the point.
 */
export function highlightSeries(value: [number, number] | null, name: string, size: number, hasLogo = true) {
  return {
    type: 'scatter' as const,
    silent: true,
    z: 8,
    data: value
      ? [
          {
            value,
            symbol: 'circle',
            symbolSize: size + DISC_EXTRA + HIGHLIGHT_EXTRA,
            symbolOffset: hasLogo ? pinOffset(size) : [0, 0],
            itemStyle: { color: 'rgba(248,250,252,0.08)', borderColor: HIGHLIGHT, borderWidth: 2 },
            label: {
              show: true,
              position: 'top' as const,
              formatter: name,
              color: HIGHLIGHT,
              fontSize: 11,
              fontWeight: 'bold' as const,
              backgroundColor: 'rgba(11,18,32,0.85)',
              padding: [2, 5],
              borderRadius: 4,
            },
          },
        ]
      : [],
  };
}
