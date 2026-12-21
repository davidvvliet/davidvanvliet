export type Still = {
  src: string; alt: string; credit: string;
  link?: string; label?: string; video?: string;
};
export type Shot = 'orbiter' | 'voyager' | 'saturn' | 'columbia' | 'eagle' | 'orion' | 'sls';
export type Chapter = {
  at: number; name: string; text: string;
  shot?: Shot; guest?: Shot; photo?: Still;
};
export type Film = {
  title: string;
  duration: number;
  chapters: readonly Chapter[];
  clock: ReturnType<typeof clockFrom>;
  pathSource?: string;
};
export const utc = (iso: string) => Date.parse(iso + 'Z') / 86400000 + 2440587.5;

// Film seconds and Julian dates are both strictly increasing. The inverse also
// powers the terminal's date command. Additional anchors keep a shot on its
// actual day, even if the next cut skips years.
export function clockFrom(anchors: [number, number][]) {
  const times = anchors.map(a => a[0]);
  const dates = anchors.map(a => a[1]);
  function convert(x: number, from: number[], to: number[]) {
    if (x <= from[0]) return to[0];
    for (let i = 1; i < from.length; i++) {
      if (x <= from[i]) return to[i - 1] + (to[i] - to[i - 1]) * ((x - from[i - 1]) / (from[i] - from[i - 1]));
    }
    return to[to.length - 1];
  }
  return {
    date: (seconds: number) => convert(seconds, times, dates),
    seconds: (jd: number) => convert(jd, dates, times),
  };
}

export function chapterAt(chapters: readonly Chapter[], t: number) {
  for (let i = chapters.length - 1; i >= 0; i--) if (t >= chapters[i].at) return chapters[i];
  return chapters[0];
}
