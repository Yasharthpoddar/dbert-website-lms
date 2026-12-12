'use client';

import React, { useCallback, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import styles from './MegaMenu.module.css';
import navConfigJson from '@/data/nav.config.json';
import NavDrawer, { type DrawerGroup, type DrawerLink } from './NavDrawer';
import { trackEvent } from '@/lib/analytics';

type NavColumn = { title: string; links: DrawerLink[] };

type NavFeatured = {
  badge: string;
  title: string;
  desc: string;
  ctaLabel: string;
  href: string;
};

type NavItem =
  | { label: string; type: 'mega'; columns: NavColumn[]; featured?: NavFeatured }
  | { label: string; type: 'dropdown'; links: DrawerLink[] }
  | { label: string; type: 'link'; href: string };

type NavConfig = {
  items: NavItem[];
  cta?: DrawerLink;
  signIn?: DrawerLink;
};

const navConfig = navConfigJson as unknown as NavConfig;

/** Flattens the nav config into the drawer's grouped shape. */
function buildDrawerGroups(items: NavItem[]): DrawerGroup[] {
  const groups: DrawerGroup[] = [];
  const standalone: DrawerLink[] = [];

  items.forEach((item) => {
    if (item.type === 'mega') {
      groups.push({
        title: item.label,
        links: item.columns.flatMap((column) => column.links),
      });
    } else if (item.type === 'dropdown') {
      groups.push({ title: item.label, links: item.links });
    } else {
      standalone.push({ label: item.label, href: item.href });
    }
  });

  if (standalone.length > 0) {
    groups.push({ title: 'More', links: standalone });
  }

  return groups;
}

function renderNavLink(link: DrawerLink, pathname: string) {
  const className = `${styles.navItemLink}${link.highlight ? ` ${styles.highlightLink}` : ''}`;

  if (link.external) {
    return (
      <a
        href={link.href}
        className={className}
        target="_blank"
        rel="noopener noreferrer"
        onClick={() => trackEvent('nav_link_click', { label: link.label, href: link.href, external: true })}
      >
        <span>{link.label}</span>
        <span className={styles.externalMark} aria-hidden="true">↗</span>
      </a>
    );
  }

  return (
    <Link
      href={link.href}
      prefetch={false}
      aria-current={pathname === link.href ? 'page' : undefined}
      className={className}
      onClick={() => trackEvent('nav_link_click', { label: link.label, href: link.href, external: false })}
    >
      {link.label}
    </Link>
  );
}

function isItemActive(item: NavItem, pathname: string): boolean {
  if (item.type === 'link') {
    return pathname === item.href;
  }
  if (item.label === 'For Startups') {
    return pathname.startsWith('/startups') || pathname.startsWith('/hire');
  }
  if (item.label === 'Products') {
    return pathname.startsWith('/ai-solutions/products');
  }
  if (item.label === 'Enterprise AI') {
    return (
      (pathname.startsWith('/ai-solutions') && !pathname.startsWith('/ai-solutions/products')) ||
      pathname.startsWith('/ai-consultant')
    );
  }
  if (item.label === 'For Learners') {
    return pathname.startsWith('/learners') || pathname.startsWith('/cohorts') || pathname.startsWith('/internships');
  }
  if (item.label === 'DBERT Labs') {
    return pathname.startsWith('/labs');
  }
  if (item.label === 'About') {
    return pathname.startsWith('/about');
  }
  return false;
}

export default function MegaMenu() {
  const pathname = usePathname();
  const [openIndex, setOpenIndex] = useState<number | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const navRef = useRef<HTMLDivElement>(null);
  const hambRef = useRef<HTMLButtonElement>(null);
  const disclosureRefs = useRef<(HTMLButtonElement | null)[]>([]);

  // Close everything on route change.
  const [lastPathname, setLastPathname] = useState(pathname);
  if (pathname !== lastPathname) {
    setLastPathname(pathname);
    setOpenIndex(null);
    setDrawerOpen(false);
  }

  const closeDrawer = useCallback(() => setDrawerOpen(false), []);

  useEffect(() => {
    const desktop = window.matchMedia('(min-width: 1180px)');
    const closeMenus = () => {
      setOpenIndex(null);
      setDrawerOpen(false);
    };
    desktop.addEventListener('change', closeMenus);
    return () => desktop.removeEventListener('change', closeMenus);
  }, []);

  useEffect(() => {
    if (openIndex === null) return;
    const trigger = disclosureRefs.current[openIndex];

    const onPointerDown = (event: PointerEvent) => {
      if (!navRef.current?.contains(event.target as Node)) {
        setOpenIndex(null);
      }
    };

    const onFocusIn = (event: FocusEvent) => {
      if (!trigger?.parentElement?.contains(event.target as Node)) setOpenIndex(null);
    };

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      event.preventDefault();
      trigger?.focus();
      setOpenIndex(null);
    };

    document.addEventListener('pointerdown', onPointerDown);
    document.addEventListener('focusin', onFocusIn);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('pointerdown', onPointerDown);
      document.removeEventListener('focusin', onFocusIn);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [openIndex]);

  const drawerGroups = buildDrawerGroups(navConfig.items);

  return (
    <>
      <header className={styles.navbar}>
        <div className={styles.navContainer} ref={navRef}>
          <Link href="/" className={styles.navLogo} onClick={() => trackEvent('nav_logo_click')}>
            <span className={styles.logoMark} aria-hidden="true">
              D
            </span>
            <span className={styles.brandContainer}>
              DBERT
            </span>
            <span className={styles.statusChip}>Delhi NCR</span>
          </Link>

          <nav className={styles.navLinks} aria-label="Primary">
            {navConfig.items.map((item, index) => {
              const isActive = isItemActive(item, pathname);

              if (item.type === 'link') {
                return (
                  <Link
                    key={item.label}
                    href={item.href}
                    aria-current={pathname === item.href ? 'page' : undefined}
                    className={`${styles.navLink}${isActive ? ` ${styles.activeLink}` : ''}`}
                  >
                    {item.label}
                  </Link>
                );
              }

              const isOpen = openIndex === index;
              const panelId = `nav-panel-${index}`;
              const isLast = index === navConfig.items.length - 1;

              return (
                <div
                  key={item.label}
                  className={`${styles.navItem}${item.type === 'mega' ? ` ${styles.navItemMega}` : ''}`}
                >
                  <button
                    type="button"
                    ref={(button) => { disclosureRefs.current[index] = button; }}
                    className={`${styles.navTrigger}${isOpen ? ` ${styles.navTriggerOpen}` : ''}${isActive ? ` ${styles.activeLink}` : ''}`}
                    aria-expanded={isOpen}
                    aria-controls={isOpen ? panelId : undefined}
                    onClick={() => setOpenIndex(isOpen ? null : index)}
                  >
                    {item.label}
                    <svg
                      className={styles.caret}
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2.5"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      aria-hidden="true"
                    >
                      <path d="M6 9l6 6 6-6" />
                    </svg>
                  </button>

                  {isOpen && item.type === 'mega' && (
                    <div id={panelId} className={`${styles.panel} ${styles.panelMega}`}>
                      <div className={styles.megaContainer}>
                        {item.featured && (
                          <div className={styles.megaFeatured}>
                            <div className={styles.featuredBadge}>{item.featured.badge}</div>
                            <h3 className={styles.featuredTitle}>{item.featured.title}</h3>
                            <p className={styles.featuredDesc}>{item.featured.desc}</p>
                            <Link
                              href={item.featured.href}
                              prefetch={false}
                              aria-current={pathname === item.featured.href ? 'page' : undefined}
                              className={styles.featuredCta}
                              onClick={() => setOpenIndex(null)}
                            >
                              <span>{item.featured.ctaLabel}</span>
                              <span aria-hidden="true">&rarr;</span>
                            </Link>
                          </div>
                        )}
                        <div className={styles.megaGrid}>
                          {item.columns.map((column) => (
                            <div key={column.title} className={styles.megaColumn}>
                              <h2 className={styles.megaColTitle}>{column.title}</h2>
                              <ul className={styles.linkList}>
                                {column.links.map((link) => (
                                  <li key={`${link.href}-${link.label}`}>{renderNavLink(link, pathname)}</li>
                                ))}
                              </ul>
                            </div>
                          ))}
                        </div>
                      </div>
                    </div>
                  )}

                  {isOpen && item.type === 'dropdown' && (
                    <div
                      id={panelId}
                      className={`${styles.panel} ${styles.panelDropdown}${isLast ? ` ${styles.panelAlignRight}` : ''}`}
                    >
                      <ul className={styles.linkList}>
                        {item.links.map((link) => (
                          <li key={`${link.href}-${link.label}`}>{renderNavLink(link, pathname)}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              );
            })}
          </nav>

          <div className={styles.navActions}>
            <Link
              href="/search"
              prefetch={false}
              aria-label="Search website"
              aria-current={pathname === '/search' ? 'page' : undefined}
              className={styles.searchLink}
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                <circle cx="11" cy="11" r="6.5" />
                <path d="m16 16 4 4" />
              </svg>
            </Link>
            {navConfig.signIn && (
              <a
                href={navConfig.signIn.href}
                className={`btn btn-ghost btn-sm ${styles.ghostAction}`}
                target={navConfig.signIn.external ? '_blank' : undefined}
                rel={navConfig.signIn.external ? 'noopener noreferrer' : undefined}
              >
                {navConfig.signIn.label}
              </a>
            )}

            {navConfig.cta && (
              <a
                href={navConfig.cta.href}
                className={`btn btn-primary btn-sm ${styles.navCtaPill}`}
                target={navConfig.cta.external ? '_blank' : undefined}
                rel={navConfig.cta.external ? 'noopener noreferrer' : undefined}
                onClick={() => trackEvent('incubation_apply_click', { location: 'navbar_cta' })}
              >
                <span className={styles.ctaPulseDot} aria-hidden="true" />
                <span>{navConfig.cta.label}</span>
                <span className={styles.ctaArrow} aria-hidden="true">↗</span>
              </a>
            )}

            <button
              ref={hambRef}
              type="button"
              className={styles.hamb}
              aria-label="Open menu"
              aria-expanded={drawerOpen}
              aria-controls="nav-drawer"
              onClick={() => setDrawerOpen(true)}
            >
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                aria-hidden="true"
              >
                <path d="M4 7h16M4 12h16M4 17h16" />
              </svg>
            </button>
          </div>
        </div>
      </header>

      <div id="nav-drawer">
        <NavDrawer
          open={drawerOpen}
          groups={drawerGroups}
          cta={navConfig.cta}
          signIn={navConfig.signIn}
          pathname={pathname}
          onClose={closeDrawer}
          returnFocusRef={hambRef}
        />
      </div>
    </>
  );
}
