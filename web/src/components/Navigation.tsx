'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import Image from 'next/image';
import { usePathname } from 'next/navigation';
import { ChevronDown, Menu, X } from 'lucide-react';
import clsx from 'clsx';
import { withoutHidden } from '@macfax/core/lib/hiddenRoutes';

type NavLink = { label: string; href: string };
type NavSection = { label: string; href: string; items: NavLink[] };

const NAV_ITEMS: NavSection[] = [
  {
    label: 'NCAA',
    href: '/ncaa',
    items: [
      { label: 'Overview', href: '/ncaa' },
      { label: 'Team Ratings', href: '/ncaa/ratings' },
      { label: 'Player Ratings', href: '/ncaa/players' },
      { label: 'Matchup Tool', href: '/ncaa/matchup' },
      { label: 'Roster Outlook', href: '/ncaa/outlook' },
      { label: 'Visualizations', href: '/ncaa/viz' },
      { label: 'Glossary', href: '/ncaa/glossary' },
      { label: 'Accuracy', href: '/validation' },
    ],
  },
  {
    label: 'NBA',
    href: '/nba',
    items: [
      { label: 'Overview', href: '/nba' },
      { label: 'Team Ratings', href: '/nba/ratings' },
      { label: 'Player Ratings', href: '/nba/players' },
      { label: 'Team Outlooks', href: '/nba/teams' },
      { label: 'Matchup Tool', href: '/nba/matchup' },
      { label: 'Player Value', href: '/nba/player-value' },
      { label: '2026 Draft', href: '/nba/prospects' },
      { label: 'Compare', href: '/nba/compare' },
      { label: 'Visualizations', href: '/nba/viz' },
      { label: 'Model Health', href: '/nba/model-health' },
    ],
  },
  {
    label: 'CFB',
    href: '/cfb',
    items: [
      { label: 'Team Ratings', href: '/cfb/ratings' },
      { label: 'Visualizations', href: '/cfb/bracket' },
    ],
  },
];

const VISIBLE_NAV_ITEMS: NavSection[] = NAV_ITEMS
  .map((section) => ({ ...section, items: withoutHidden(section.items) }))
  .filter((section) => section.items.length > 0);

const GLOBAL_LINKS: NavLink[] = [
  { label: 'Methodology', href: '/methodology' },
  { label: 'About', href: '/about' },
];

const MOBILE_MENU_ID = 'mobile-menu';

function isSectionActive(pathname: string | null, section: NavSection): boolean {
  return !!pathname?.startsWith(section.href);
}

function isSubItemActive(pathname: string | null, item: NavLink): boolean {
  if (pathname === item.href) return true;
  const segments = item.href.split('/').filter(Boolean);
  return segments.length > 1 && !!pathname?.startsWith(item.href);
}

/** The menu below the lg breakpoint: every section's pages, then the global links. It overlays the page. */
function MobileMenu({ pathname, onNavigate }: { pathname: string | null; onNavigate: () => void }) {
  const linkClass = (active: boolean) =>
    clsx(
      'block rounded px-3 py-2.5 text-base transition-colors',
      active ? 'bg-brand text-white' : 'text-gray-300 hover:bg-gray-800 hover:text-white'
    );

  return (
    <>
      {/* Tap outside to close */}
      <div aria-hidden className="lg:hidden absolute inset-x-0 top-full h-screen bg-black/50" onClick={onNavigate} />
      <div
        id={MOBILE_MENU_ID}
        className="lg:hidden absolute inset-x-0 top-full max-h-[calc(100dvh-6rem)] overflow-y-auto overscroll-contain bg-bg border-t border-gray-700 shadow-lg"
      >
        <div className="container mx-auto px-4 py-3">
          <div className="grid grid-cols-2 items-start gap-x-4 gap-y-3 sm:grid-cols-3">
            {VISIBLE_NAV_ITEMS.map((section) => (
              <div key={section.href} role="group" aria-label={section.label}>
                <p className="m-0 px-3 py-1 text-xs font-semibold uppercase tracking-[0.14em] text-brand2">
                  {section.label}
                </p>
                {section.items.map((item) => (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={onNavigate}
                    className={linkClass(isSubItemActive(pathname, item))}
                  >
                    {item.label}
                  </Link>
                ))}
              </div>
            ))}
          </div>
          <div className="mt-3 grid grid-cols-2 gap-x-4 border-t border-gray-700 pt-2 sm:grid-cols-3">
            {GLOBAL_LINKS.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                onClick={onNavigate}
                className={linkClass(isSubItemActive(pathname, item) || pathname?.startsWith(`${item.href}/`) === true)}
              >
                {item.label}
              </Link>
            ))}
          </div>
        </div>
      </div>
    </>
  );
}

export default function Navigation() {
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  const closeMenu = () => setMenuOpen(false);

  // Close on any route change, including back / forward (state adjusted during render, not in an effect)
  const [menuPath, setMenuPath] = useState(pathname);
  if (menuPath !== pathname) {
    setMenuPath(pathname);
    setMenuOpen(false);
  }

  useEffect(() => {
    if (!menuOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMenuOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [menuOpen]);

  return (
    <nav className="bg-bg text-text-onDark sticky top-0 z-50 border-b-4 border-brand">
      <div className="container mx-auto px-4">
        <div className="flex items-center justify-between">
          {/* Logo */}
          <Link href="/" className="flex items-center space-x-2" onClick={closeMenu}>
            {/* Desktop logo - using mark until wide wordmark is added */}
            <div className="hidden md:flex items-center space-x-4">
              <Image
                src="/brand/macfax-logo-v4.png"
                alt="macfax"
                width={220}
                height={220}
                priority
                className="h-20 w-auto object-contain"
              />
              <span className="text-4xl font-bold">macfax</span>
            </div>
            {/* Mobile logo */}
            <div className="md:hidden flex items-center space-x-3">
              <Image
                src="/brand/macfax-logo-v4.png"
                alt="macfax"
                width={160}
                height={160}
                priority
                className="h-14 w-auto object-contain"
              />
              <span className="text-2xl font-bold">macfax</span>
            </div>
          </Link>

          {/* Nav Links */}
          <div className="hidden lg:flex items-center gap-1">
            {VISIBLE_NAV_ITEMS.map((section) => (
              <div key={section.href} className="relative group">
                <Link
                  href={section.href}
                  className={clsx(
                    'flex items-center gap-1 px-4 py-2 rounded transition-colors font-medium text-lg',
                    isSectionActive(pathname, section)
                      ? 'bg-brand text-white'
                      : 'text-gray-300 hover:bg-gray-800 hover:text-white'
                  )}
                >
                  {section.label}
                  <ChevronDown className="w-4 h-4" />
                </Link>

                {/* Flush against trigger (top-full, no gap) to avoid hover dead zone */}
                <div className="absolute left-0 top-full hidden group-hover:block">
                  <div className="bg-bg border border-gray-700 rounded-b-md shadow-lg py-2 min-w-[220px]">
                    {section.items.map((item) => (
                      <Link
                        key={item.href}
                        href={item.href}
                        className={clsx(
                          'block px-4 py-2 text-base transition-colors',
                          isSubItemActive(pathname, item)
                            ? 'bg-brand text-white'
                            : 'text-gray-300 hover:bg-gray-800 hover:text-white'
                        )}
                      >
                        {item.label}
                      </Link>
                    ))}
                  </div>
                </div>
              </div>
            ))}

            {/* Global Links */}
            <div className="w-px h-6 bg-gray-700 mx-6" />
            <Link
              href="/methodology"
              className={clsx(
                'px-4 py-2 rounded transition-colors font-medium text-lg',
                pathname?.startsWith('/methodology')
                  ? 'bg-brand text-white'
                  : 'text-gray-300 hover:bg-gray-800 hover:text-white'
              )}
            >
              Methodology
            </Link>
            <Link
              href="/about"
              className={clsx(
                'px-4 py-2 rounded transition-colors font-medium text-lg',
                pathname === '/about'
                  ? 'bg-brand text-white'
                  : 'text-gray-300 hover:bg-gray-800 hover:text-white'
              )}
            >
              About
            </Link>
          </div>

          {/* Mobile menu button */}
          <button
            type="button"
            className="lg:hidden flex h-11 w-11 items-center justify-center rounded text-white active:bg-gray-800"
            aria-label={menuOpen ? 'Close menu' : 'Open menu'}
            aria-expanded={menuOpen}
            aria-controls={menuOpen ? MOBILE_MENU_ID : undefined}
            onClick={() => setMenuOpen((open) => !open)}
          >
            {menuOpen ? <X className="h-6 w-6" /> : <Menu className="h-6 w-6" />}
          </button>
        </div>
      </div>
      {menuOpen && <MobileMenu pathname={pathname} onNavigate={closeMenu} />}
    </nav>
  );
}
