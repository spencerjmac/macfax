import { redirect } from 'next/navigation';

// The CFB section has one page so far: /cfb is its nav entry, so send it to the ratings.
export default function CFBHubPage() {
  redirect('/cfb/ratings');
}
