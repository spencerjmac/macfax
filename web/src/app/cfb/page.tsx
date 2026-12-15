import { redirect } from 'next/navigation';

// The CFB section has no hub page yet: /cfb is its nav entry, so send it to the ratings.
export default function CFBHubPage() {
  redirect('/cfb/ratings');
}
