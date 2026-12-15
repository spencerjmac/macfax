import { Metadata } from 'next';
import CFBBracket from '@/components/CFBBracket';
import { getCfpBracket } from '@/lib/cfb';
import { formatAsOf } from '@/lib/cfbRatings';

// Force dynamic rendering - never cache this page
export const dynamic = 'force-dynamic';
export const revalidate = 0;

/** The playoff of the 2026 season (January 2027). */
const CFP_SEASON = 2026;

export const metadata: Metadata = {
  title: 'College Football Playoff Bracket | macfax',
  description:
    'The 12-team College Football Playoff with MacFax projected scores. Pick your own winners and see the projected score of every matchup. MacFax CFB v0.',
};

export default async function CFBBracketPage() {
  const data = await getCfpBracket(CFP_SEASON);

  return (
    <div>
      <div className="bg-surface border-b border-ui-border">
        <div className="max-w-[1240px] mx-auto px-4 sm:px-8 py-8 sm:py-10">
          <h1 className="font-display font-bold text-[clamp(32px,4vw,48px)] leading-none uppercase tracking-[0.005em] m-0 mb-[14px]">
            The MacFax Bracket
          </h1>
          <div className="flex items-center gap-[14px] flex-wrap">
            <p className="text-[15px] text-muted m-0">
              {data ? data.title : 'College Football Playoff'} · tap a team to advance it.
            </p>
            {data && (
              <span className="font-mono text-[12px] text-muted-2 inline-flex items-center gap-[7px] px-[10px] py-[5px] bg-ui-surface border border-ui-border rounded-md">
                <span className="w-1.5 h-1.5 rounded-full bg-brand2" />
                Ratings through {formatAsOf(data.ratings_as_of)}
              </span>
            )}
          </div>
          {data && (
            <div className="mt-5 max-w-[760px] border-l-4 border-brand pl-4">
              <p className="font-display font-semibold text-[17px] tracking-[0.03em] text-text-primary m-0">
                {data.label}
              </p>
              <p className="text-[14px] text-muted m-0 mt-1">
                Scores are projections until a game is played; played games show the final and are locked.
              </p>
            </div>
          )}
        </div>
      </div>

      <div className="max-w-[1240px] mx-auto px-4 sm:px-8 py-6 sm:py-8">
        {data ? (
          <CFBBracket data={data} />
        ) : (
          <div className="text-center py-12 text-text-muted">The playoff bracket isn&apos;t available yet.</div>
        )}
      </div>
    </div>
  );
}
