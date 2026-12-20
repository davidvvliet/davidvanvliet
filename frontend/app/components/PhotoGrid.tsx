"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import Image from "next/image";
import type { Photo } from "../photoTypes";
import styles from "./PhotoGrid.module.css";

const GAP_PX = 2;

// Thumbnails filling the whole cell: picks the column count whose tiles come out
// closest to square, then stretches the grid to the cell's edges (no side margins).
// A click opens /photos/<slug>.
export default function PhotoGrid({ photos }: { photos: Photo[] }) {
  const ref = useRef<HTMLDivElement>(null);
  const [layout, setLayout] = useState({ cols: 0, rows: 0, width: 0, height: 0 });
  const [preview, setPreview] = useState<number | null>(null);
  const pathname = usePathname();

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const fit = () => {
      const style = getComputedStyle(el);
      const width = el.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
      const height = el.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom);
      if (width <= 0 || height <= 0 || photos.length === 0) return;
      let best = { cols: 1, rows: photos.length, skew: Infinity };
      for (let cols = 1; cols <= photos.length; cols++) {
        const rows = Math.ceil(photos.length / cols);
        const w = (width - GAP_PX * (cols - 1)) / cols;
        const h = (height - GAP_PX * (rows - 1)) / rows;
        const skew = Math.abs(Math.log(w / h)); // 0 = square
        if (skew < best.skew) best = { cols, rows, skew };
      }
      setLayout({
        cols: best.cols, rows: best.rows,
        width: (width - GAP_PX * (best.cols - 1)) / best.cols,
        height: (height - GAP_PX * (best.rows - 1)) / best.rows,
      });
    };
    fit();
    const ro = new ResizeObserver(fit);
    ro.observe(el);
    return () => ro.disconnect();
  }, [photos.length]);

  // object-fit: cover scales a wide image up to the height of its tile.
  const thumbnailSize = (p: Photo) => {
    const aspect = p.width && p.height ? p.width / p.height : 1;
    return `${Math.ceil(Math.max(layout.width, layout.height * aspect))}px`;
  };

  return (
    <div ref={ref} className={styles.wrap}>
      {layout.cols > 0 && (
        <div
          className={styles.grid}
          style={{ gridTemplateColumns: `repeat(${layout.cols}, 1fr)`, gridTemplateRows: `repeat(${layout.rows}, 1fr)`, gap: GAP_PX }}
        >
          {photos.map((p) => (
            <Link
              key={p.n}
              href={`/photos/${p.slug}`}
              prefetch={false}
              onPointerEnter={(event) => {
                if (p.video && event.pointerType === "mouse") setPreview(p.n);
              }}
              onPointerLeave={() => { if (p.video) setPreview(null); }}
              onFocus={(event) => {
                if (p.video && event.currentTarget.matches(":focus-visible")) setPreview(p.n);
              }}
              onBlur={() => { if (p.video) setPreview(null); }}
              className={`${styles.tile} ${pathname === `/photos/${p.slug}` ? styles.active : ""}`}
              aria-label={p.title ?? `Photo ${p.n}`}
            >
              {p.image && <Image src={p.image} alt="" fill sizes={thumbnailSize(p)} />}
              {/* Touch opens the full photo directly. Only a requested preview
                  (or a clip without a still) needs a second video player. */}
              {p.video && (preview === p.n || !p.image) && (
                <video src={p.video} autoPlay muted loop playsInline style={{ position: "absolute", inset: 0 }} />
              )}
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
