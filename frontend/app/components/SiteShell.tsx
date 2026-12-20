"use client";

import dynamic from 'next/dynamic';
import React, { useEffect, useRef, useState } from 'react';
import Image from 'next/image';
import { usePathname, useRouter } from 'next/navigation';
import ChessBoard from './ChessBoard';
import Navbar from './Navbar';
import { HomeScene } from './SceneBoundary';
import GoldenRecordLink from './GoldenRecordLink';
import MobilePage from './MobilePage';
import Terminal from './Terminal';
import ViewPanel from './ViewPanel';
import PhotoGrid from './PhotoGrid';
import type { Photo } from '../photoTypes';
import { useIsMobile } from './useIsMobile';
import styles from '../page.module.css';
import { usePageStore } from '../store/pageStore';
import { BODY_FACTS } from './solarSystemData';
import { flightId } from '../missions/guided/ids';
import { MISSIONS } from '../missions';
import { getCommand } from '../terminal';

const AetherScene = dynamic(() => import('../models/aether/AetherScene'), { ssr: false });

const SolarSystem = dynamic(() => import('./SolarSystem').then(mod => mod.SolarSystem), {
  ssr: false,
});

// The home grid. The URL decides the left panel: "/" is the solar system,
// any other route (a post, a photo) is that page, with a way back to explore.
export default function SiteShell({ children, photos }: { children: React.ReactNode; photos: Photo[] }) {
  const isMobile = useIsMobile();
  const pathname = usePathname();
  const router = useRouter();
  const isExplore = pathname === '/';

  // Terminal commands ask for a route through the store; the store also mirrors
  // the current one so commands can tell where they are.
  useEffect(() => { usePageStore.getState().setView(pathname); }, [pathname]);
  useEffect(() => { usePageStore.getState().setPhotoSlugs(photos.map((p) => p.slug)); }, [photos]);
  // A direct link starts the same flight as the terminal. Allow only named
  // flights, and consume the link once so Exit and Back stay put.
  useEffect(() => {
    if (!isExplore) return;
    const url = new URL(window.location.href);
    const id = flightId(url.searchParams.get('launch') ?? '');
    if (!id) return;
    const command = getCommand('launch');
    if (!command) return;
    url.searchParams.delete('launch');
    window.history.replaceState(null, '', url);
    const lines = command.execute([id]);
    usePageStore.getState().pushTerminalLines(['__IN__launch ' + id, ...lines]);
  }, [isExplore]);
  const navRequest = usePageStore((s) => s.navRequest);
  const handledNavSeq = useRef(0);
  useEffect(() => {
    if (!navRequest || navRequest.seq === handledNavSeq.current) return;
    handledNavSeq.current = navRequest.seq;
    if (navRequest.path !== pathname) router.push(navRequest.path);
  }, [navRequest, pathname, router]);

  const [selectedDot, setSelectedDot] = useState<any>(null);
  const [hoveredDot, setHoveredDot] = useState<any>(null);
  const [hoveredBody, setHoveredBody] = useState<string | null>(null);
  const [hoveredStar, setHoveredStar] = useState<{ name: string; lightYears: number; spectral?: string; fact?: string } | null>(null);
  const [focusedBody, setFocusedBody] = useState<string | null>("Sun");
  // Mission date readout: shown while a mission is launched, as month and year.
  const missionId = usePageStore((s) => s.trackRequest?.id ?? null);
  const aetherLaunch = usePageStore((s) => s.aetherLaunch);
  const simJD = usePageStore((s) => missionId && !s.trackRequest?.guided ? s.simJD : 0);
  const missionFormat = MISSIONS.find((m) => m.id === missionId)?.dateFormat ?? 'month';
  const missionDate = missionId && simJD
    ? new Date((simJD - 2440587.5) * 86400000).toLocaleDateString('en-US',
        missionFormat === 'day'
          ? { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }
          : { month: 'long', year: 'numeric', timeZone: 'UTC' })
    : null;

  const dots = [
    { id: 1, lat: 52.3676, lon: 4.9041, color: '#00ff00', size: 4, label: 'Amsterdam', subtitle: '2004-2022', description: 'Born here' },
    { id: 3, lat: 29.7604, lon: -95.3698, color: '#00ff00', size: 4, label: 'Houston', subtitle: '2022-2025', description: 'Rice University' },
    { id: 4, lat: 37.4419, lon: -122.1430, color: '#00ff00', size: 4, label: 'San Francisco', subtitle: '2025', description: 'Worked on Radar Corp' },
    { id: 5, lat: 40.7128, lon: -74.0060, color: '#00ff00', size: 4, label: 'New York City', subtitle: '2026-present', description: 'Based here' },
  ];

  if (isMobile) return <MobilePage panel={isExplore ? null : <ViewPanel>{children}</ViewPanel>} photos={photos} />;

  return (
    <>
      <Navbar />
      <div className={styles.gridContainer}>
      {/* Two identical cells - each half width */}
      <div className={styles.cell2}>
          {!isExplore ? (
            <ViewPanel>{children}</ViewPanel>
          ) : (
            <HomeScene className={styles.globeWrapper} aether={aetherLaunch}>
              <div className={styles.globeLabel}>
                {/* The solar system's labels are stale during the Aether launch (its scene is unmounted). */}
                {hoveredDot && !aetherLaunch ? (
                  <div className={styles.globeLabelRow}><span className={styles.globeLabelLocation}>{hoveredDot.label}</span><span className={styles.globeLabelSubtitle}>{hoveredDot.subtitle}</span><span className={styles.globeLabelDescription}>{hoveredDot.description}</span></div>
                ) : hoveredBody === 'Sun' && !aetherLaunch ? (
                  <>
                    <div className={styles.globeLabelRow}><span className={styles.globeLabelLocation}>Sun</span><span className={styles.globeLabelDescription}>8.3 light-minutes</span><span className={styles.globeLabelSubtitle}>Type G</span></div>
                    <span className={styles.globeLabelFact}>Click to focus</span>
                  </>
                ) : hoveredBody && !aetherLaunch ? (
                  <div className={styles.globeLabelRow}><span className={styles.globeLabelLocation}>{hoveredBody}</span><span className={styles.globeLabelDescription}>Click to focus</span></div>
                ) : hoveredStar ? (
                  <>
                    <div className={styles.globeLabelRow}><span className={styles.globeLabelLocation}>{hoveredStar.name}</span><span className={styles.globeLabelDescription}>{hoveredStar.lightYears > 0 ? hoveredStar.lightYears.toLocaleString() + ' light-years' : 'Distance uncertain'}</span>{hoveredStar.spectral && <span className={styles.globeLabelSubtitle}>Type {hoveredStar.spectral}</span>}</div>
                    {hoveredStar.fact && <span className={styles.globeLabelFact}>{hoveredStar.fact}</span>}
                  </>
                ) : focusedBody && !aetherLaunch ? (
                  <>
                    <span className={styles.globeLabelLocation}>{focusedBody}</span>
                    {BODY_FACTS[focusedBody] && <span className={styles.globeLabelFact}>{BODY_FACTS[focusedBody]}</span>}
                  </>
                ) : null}
                {missionDate && <span className={styles.missionDate}>{missionDate}</span>}
              </div>
              <div className={styles.globeCanvas}>
                {aetherLaunch
                  ? <AetherScene onStarHover={setHoveredStar} />
                  : <SolarSystem dots={dots} onDotClick={setSelectedDot} onDotHover={setHoveredDot} onBodyHover={setHoveredBody} onStarHover={setHoveredStar} onFocusChange={setFocusedBody} dotSizeMultiplier={0.3} />}
              </div>
            </HomeScene>
          )}
      </div>
      
      <div className={styles.rightCell}>
        <div className={styles.cell3}>
          <Terminal />
        </div>
        <div className={styles.linksSection}>
          <div className={styles.linksContainer}>
            <div className={styles.linksTop}>
              <div className={styles.cell6}>
                <GoldenRecordLink />
              </div>
              <div className={styles.linksTopRight}>
                <div className={styles.cell7}>
                  <a href="https://github.com/davidvvliet" target="_blank" rel="noopener noreferrer" className={styles.link}>
                    github
                  </a>
                  <a href="https://www.linkedin.com/in/davidvvliet/" target="_blank" rel="noopener noreferrer" className={styles.link}>
                    linkedin
                  </a>
                  <a href="https://x.com/deepfieldnorth" target="_blank" rel="noopener noreferrer" className={styles.link}>
                    X
                  </a>
                </div>
                <div className={styles.linksTopRightBottom}>
                  <div className={styles.cell8}>
                    <Image 
                      src="/orbital-2-1-0.png" 
                      alt="Orbital Visualization" 
                      width={1000} 
                      height={1000}
                      className={styles.orbitalImage}
                    />
                  </div>
                  <div className={styles.cell9}>
                    <Image 
                      src="/monolith.jpg" 
                      alt="2001: A Space Odyssey Monolith" 
                      width={1200} 
                      height={545}
                      className={styles.monolithImage}
                    />
                  </div>
                </div>
              </div>
            </div>
            <div className={styles.cell5}>
              <PhotoGrid photos={photos} />
            </div>
          </div>
          <div className={styles.cell4}>
            <ChessBoard />
          </div>
        </div>
      </div>
    </div>
    </>
  );
}

