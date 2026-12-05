/** Placement for the social slides: logos at their true positions, nudged apart where they pile up. */

export const SLIDE = { width: 1080, height: 1350 };
/** Chart box on the slide, below the title block and above the bottom credit. */
export const PLOT = { left: 30, top: 200, right: 1050, bottom: 1290 };

export interface Point {
  x: number;
  y: number;
}

/** Linear data-to-pixel scale. */
export function scale(d0: number, d1: number, p0: number, p1: number) {
  return (v: number) => p0 + ((v - d0) / (d1 - d0)) * (p1 - p0);
}

/**
 * Push overlapping logos apart. A logo moves at most `maxShift` from its true position, stays inside
 * PLOT, and never changes `region` (which side of a line or of the trapezoid it is on).
 */
export function spread(
  truePoints: Point[],
  size: number,
  region: (p: Point) => string,
  maxShift = size * 0.75,
  minGap = size * 0.92,
): Point[] {
  const points = truePoints.map((p) => ({ ...p }));
  const regions = truePoints.map(region);
  const half = size / 2;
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
    }
  }
  return points;
}
