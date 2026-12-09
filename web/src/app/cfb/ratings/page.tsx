import { Metadata } from 'next';
import CFBRatingsTable from '@/components/CFBRatingsTable';
import { getCfbRatings } from '@/lib/cfb';
import { CFB_CLAIM, CFB_LABEL, formatAsOf } from '@/lib/cfbRatings';

// Force dynamic rendering - never cache this page
export const dynamic = 'force-dynamic';
export const revalidate = 0;

export const metadata: Metadata = {
  title: 'College Football Team Ratings | macfax',
  description:
    'FBS team ratings from game margins adjusted for opponent and home field, with adjusted points for and against and strength of schedule. MacFax CFB v0.',
};

interface CFBRatingsPageProps {
  searchParams: Promise<{ season?: string }>;
}

export default async function CFBRatingsPage({ searchParams }: CFBRatingsPageProps) {
  const params = await searchParams;
  const season = params.season ? parseInt(params.season, 10) : undefined;
  const ratings = await getCfbRatings(Number.isNaN(season) ? undefined : season);

  return (
    <div>
      <div className="bg-surface border-b border-ui-border">
        <div className="max-w-[1240px] mx-auto px-8 py-10 pb-[34px]">
          <h1 className="font-display font-bold text-[clamp(32px,4vw,48px)] leading-none uppercase tracking-[0.005em] m-0 mb-[14px]">
            College Football Team Ratings
          </h1>
          <div className="flex items-center gap-[14px] flex-wrap">
            <p className="text-[15px] text-muted m-0">
              FBS teams rated from game margins, adjusted for opponent and home field.
            </p>
            {ratings && (
              <span className="font-mono text-[12px] text-muted-2 inline-flex items-center gap-[7px] px-[10px] py-[5px] bg-ui-surface border border-ui-border rounded-md">
                <span className="w-1.5 h-1.5 rounded-full bg-brand2" />
                {ratings.season_display} season · through {formatAsOf(ratings.as_of)}
              </span>
            )}
          </div>
          <div className="mt-5 max-w-[760px] border-l-4 border-brand pl-4">
            <p className="font-display font-semibold text-[17px] tracking-[0.03em] text-text-primary m-0">
              {CFB_LABEL}
            </p>
            <p className="text-[14px] text-muted m-0 mt-1">{CFB_CLAIM}</p>
          </div>
        </div>
      </div>

      <div className="max-w-[1240px] mx-auto px-8 py-8">
        {ratings ? (
          <CFBRatingsTable data={ratings.teams} />
        ) : (
          <div className="text-center py-12 text-text-muted">No college football ratings are available yet.</div>
        )}
      </div>
    </div>
  );
}
