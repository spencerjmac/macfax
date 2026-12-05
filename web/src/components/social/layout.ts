/** Geometry for the social slides: axis ranges and ticks, tier-label placement, and logo positions. */

export const SLIDE = { width: 1080, height: 1350 };
/** The axes' box on the slide: below the header band, with room for tick numbers and axis titles. */
export const PLOT = { left: 112, top: 224, right: 1040, bottom: 1222 };
export const LOGO_SIZE = 50;

const AXIS_PAD = 0.05;

export interface Point {
  x: number;
  y: number;
}

/** Linear data-to-pixel scale. */
export function scale(d0: number, d1: number, p0: number, p1: number) {
  return (v: number) => p0 + ((v - d0) / (d1 - d0)) * (p1 - p0);
}

/** The values' range with 5% padding on each side. */
export function fit(values: number[]): [number, number] {
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const pad = (hi - lo || 1) * AXIS_PAD;
  return [lo - pad, hi + pad];
}

/** Round tick values (steps of 1, 2 or 5 times a power of ten) inside [lo, hi]. */
export function ticks(lo: number, hi: number, about = 7): number[] {
  const raw = (hi - lo) / about;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * power).find((s) => s >= raw) as number;
  const out: number[] = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) out.push(Number(v.toFixed(6)));
  return out;
}

/** A label written along a line, ending at `anchor`. `dir` points along the line to the right and
 *  `normal` away from it upwards; the text fills [v0, v1] along `normal`. */
export interface Label {
  text: string;
  anchor: Point;
  dir: Point;
  normal: Point;
  v0: number;
  v1: number;
  width: number;
}

/** Where a logo centred at p sits against a label: null when clear, else which way (+1/-1) to push. */
function labelPush(p: Point, label: Label, half: number): number | null {
  const dx = p.x - label.anchor.x;
  const dy = p.y - label.anchor.y;
  const u = -(dx * label.dir.x + dy * label.dir.y);
  const v = dx * label.normal.x + dy * label.normal.y;
  if (u <= -half || u >= label.width + half || v <= label.v0 - half || v >= label.v1 + half) return null;
  return v < (label.v0 + label.v1) / 2 ? -1 : 1;
}

/** The label at the right end of the segment a-b, above the line; moved back along the line, or under
 *  it, only as far as needed to clear the logos. */
export function endLabel(text: string, a: Point, b: Point, logos: Point[]): Label {
  const length = Math.hypot(b.x - a.x, b.y - a.y);
  const dir = { x: (b.x - a.x) / length, y: (b.y - a.y) / length };
  const normal = { x: dir.y, y: -dir.x };
  const width = text.length * 9.5;
  const at = (back: number, above: boolean): Label => ({
    text,
    anchor: { x: b.x - dir.x * back, y: b.y - dir.y * back },
    dir,
    normal,
    v0: above ? 5 : -29,
    v1: above ? 29 : -5,
    width,
  });
  for (let back = 8; back <= Math.max(8, Math.min(320, length - width)); back += 12) {
    for (const above of [true, false]) {
      const label = at(back, above);
      const lowest = Math.max(...[label.v0, label.v1].map((v) => label.anchor.y + label.normal.y * v));
      const inPlot = lowest <= PLOT.bottom;
      if (inPlot && logos.every((p) => labelPush(p, label, LOGO_SIZE / 2) === null)) return label;
    }
  }
  return at(8, true);
}

/**
 * Push overlapping logos apart, and off the labels. A logo moves at most `maxShift` from its true
 * position, stays inside PLOT, and never changes `region` (which side of a line or of the trapezoid
 * it is on).
 */
export function spread(
  truePoints: Point[],
  region: (p: Point) => string,
  labels: Label[] = [],
  maxShift = LOGO_SIZE * 0.75,
  minGap = LOGO_SIZE * 0.92,
): Point[] {
  const points = truePoints.map((p) => ({ ...p }));
  const regions = truePoints.map(region);
  const half = LOGO_SIZE / 2;
  const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

  const move = (i: number, dx: number, dy: number) => {
    const home = truePoints[i];
    let x = points[i].x + dx;
    let y = points[i].y + dy;
    const shift = Math.hypot(x - home.x, y - home.y);
    if (shift > maxShift) {
      x = home.x + ((x - home.x) * maxShift) / shift;
      y = home.y + ((y - home.y) * maxShift) / shift;
    }
    const next = {
      x: clamp(x, PLOT.left + half, PLOT.right - half),
      y: clamp(y, PLOT.top + half, PLOT.bottom - half),
    };
    if (region(next) === regions[i]) points[i] = next;
  };

  for (let pass = 0; pass < 300; pass++) {
    for (let i = 0; i < points.length; i++) {
      for (let j = i + 1; j < points.length; j++) {
        let dx = points[j].x - points[i].x;
        let dy = points[j].y - points[i].y;
        let gap = Math.hypot(dx, dy);
        if (gap >= minGap) continue;
        if (gap < 0.01) {
          dx = Math.cos(i + j);
          dy = Math.sin(i + j);
          gap = 1;
        }
        const push = Math.min(2, (minGap - gap) / 2) / gap;
        move(i, -dx * push, -dy * push);
        move(j, dx * push, dy * push);
      }
      for (const label of labels) {
        const way = labelPush(points[i], label, half);
        if (way !== null) move(i, label.normal.x * way * 2, label.normal.y * way * 2);
      }
    }
  }
  return points;
}
