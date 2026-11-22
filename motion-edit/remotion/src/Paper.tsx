import React from 'react';
import {AbsoluteFill, Audio, Img, interpolate, OffthreadVideo, Sequence, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';

// Ametab "paper" look: cream paper, the speaker as a tilted polaroid, captions on torn paper strips,
// red rubber stamps, words on masking tape, numbered steps, a drawn phone for screen recordings,
// sticky notes, and a paper-tear between scenes. General purpose - not tied to any product or code.

type Word = {w: string; s: number; e: number; brk?: boolean};
type Pos = {x: number; y: number; rot?: number};

export type PaperItem =
  | ({type: 'title'; text: string; highlight?: string; boxed?: boolean; icon?: string; size?: number; at?: number} & Pos)
  | ({type: 'step'; n: number | string; title: string; sub?: string; at?: number} & Pos)
  | ({type: 'tape'; text: string; accent?: string; size?: number; at?: number} & Pos)
  | ({type: 'note'; text: string; w?: number; at?: number} & Pos)
  | ({type: 'stamp'; text: string; size?: number; at?: number} & Pos)
  | ({type: 'phone'; src: string; from?: number; w?: number; zoom?: number; at?: number} & Pos)
  | ({type: 'photo'; src: string; w?: number; h?: number; caption?: string; at?: number} & Pos);

export type PaperScene = {
  start: number;
  end: number;
  speaker?: {x: number; y: number; w: number; h: number; rot?: number} | null; // null = no polaroid
  captionY?: number;
  items?: PaperItem[];
  tear?: boolean;
};

export type PaperProps = {
  duration: number;
  video: string;
  audio?: string;
  faceY?: number;
  words?: Word[];
  keywords?: string[];
  scenes: PaperScene[];
  accent?: string;
  sfx?: {src: string; at: number; vol: number}[];
  music?: string;
  musicVol?: number;
};

const PAPER = '#E9E2D4';
const INK = '#1b1b1b';
const GREY = '#9b958c';
const RED = '#E2382B';
const TAPE = 'rgba(244, 214, 120, 0.92)';
const FONT = "'Tajawal', 'Tajawal Black', 'Cairo', sans-serif";
const W = 1080;

const AccentCtx = React.createContext(RED);

const T: React.FC<{size: number; color?: string; weight?: number; children: React.ReactNode; style?: React.CSSProperties}> = ({
  size,
  color = INK,
  weight = 900,
  children,
  style,
}) => <div style={{fontFamily: FONT, fontWeight: weight, fontSize: size, color, direction: 'rtl', lineHeight: 1.3, ...style}}>{children}</div>;

// jagged edge polygon for torn paper (deterministic)
const torn = (seed: number, teeth = 26, depth = 7) => {
  const r = (i: number) => {
    const v = Math.sin(seed * 999 + i * 12.9898) * 43758.5453;
    return v - Math.floor(v);
  };
  const top: string[] = [];
  const bot: string[] = [];
  for (let i = 0; i <= teeth; i++) {
    const x = (i / teeth) * 100;
    top.push(`${x}% ${r(i) * depth}px`);
    bot.push(`${100 - x}% calc(100% - ${r(i + 50) * depth}px)`);
  }
  return `polygon(${[...top, ...bot].join(',')})`;
};

const usePop = (at = 0, delay = 0) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  return spring({frame: f - Math.round(at * fps) - delay, fps, config: {damping: 13, stiffness: 170}});
};

// ---------------- paper pieces ----------------
const Polaroid: React.FC<{video: string; from: number; faceY: number; x: number; y: number; w: number; h: number; rot?: number}> = ({
  video,
  from,
  faceY,
  x,
  y,
  w,
  h,
  rot = -2,
}) => {
  const {fps} = useVideoConfig();
  const a = usePop();
  return (
    <div
      style={{
        position: 'absolute',
        left: x,
        top: y,
        width: w,
        height: h,
        background: '#fff',
        padding: 14,
        boxSizing: 'border-box',
        boxShadow: '0 18px 40px rgba(60,45,25,0.28), 0 2px 4px rgba(0,0,0,0.12)',
        transform: `rotate(${rot}deg) scale(${0.94 + 0.06 * a})`,
        opacity: a,
      }}
    >
      <div style={{width: '100%', height: '100%', overflow: 'hidden', background: '#000'}}>
        <OffthreadVideo src={staticFile(video)} trimBefore={Math.round(from * fps)} muted style={{width: '100%', height: '100%', objectFit: 'cover', objectPosition: `50% ${faceY * 100}%`}} />
      </div>
    </div>
  );
};

const Title: React.FC<Extract<PaperItem, {type: 'title'}>> = ({text, highlight, boxed, icon, size = 96, x, y, rot = 0, at = 0}) => {
  const accent = React.useContext(AccentCtx);
  const a = usePop(at);
  return (
    <div style={{position: 'absolute', left: x, top: y, transform: `translate(-50%, -50%) rotate(${rot}deg) scale(${0.7 + 0.3 * a})`, opacity: a, whiteSpace: 'nowrap'}}>
      <div
        style={
          boxed
            ? {background: '#fff', border: `${size / 16}px solid ${INK}`, padding: `${size * 0.05}px ${size * 0.25}px`, boxShadow: '0 6px 14px rgba(0,0,0,0.12)'}
            : {}
        }
      >
        <T size={size}>
          {icon ? <span style={{color: accent, marginLeft: size * 0.15}}>{icon}</span> : null}
          {text}{' '}
          {highlight ? <span style={{background: accent, color: '#fff', padding: `0 ${size * 0.12}px`}}>{highlight}</span> : null}
        </T>
      </div>
    </div>
  );
};

const Step: React.FC<Extract<PaperItem, {type: 'step'}>> = ({n, title, sub, x, y, at = 0}) => {
  const accent = React.useContext(AccentCtx);
  const a = usePop(at);
  return (
    <div style={{position: 'absolute', left: x, top: y, transform: `translate(-100%, -50%) translateX(${(1 - a) * 40}px)`, opacity: a, display: 'flex', direction: 'rtl', alignItems: 'center', gap: 18}}>
      <div style={{width: 64, height: 64, borderRadius: 32, background: accent, display: 'flex', alignItems: 'center', justifyContent: 'center', flex: '0 0 64px'}}>
        <T size={38} color="#fff">{n}</T>
      </div>
      <div style={{whiteSpace: 'nowrap'}}>
        <T size={50}>{title}</T>
        {sub ? <T size={34} weight={700} color={GREY}>{sub}</T> : null}
      </div>
    </div>
  );
};

const Tape: React.FC<Extract<PaperItem, {type: 'tape'}>> = ({text, accent: acc, size = 64, x, y, rot = -2, at = 0}) => {
  const accent = React.useContext(AccentCtx);
  const a = usePop(at);
  return (
    <div
      style={{
        position: 'absolute',
        left: x,
        top: y,
        transform: `translate(-50%, -50%) rotate(${rot}deg) scaleX(${0.3 + 0.7 * a})`,
        opacity: a,
        background: TAPE,
        padding: `${size * 0.16}px ${size * 0.38}px`,
        clipPath: torn(text.length + 3, 18, 4),
        boxShadow: '0 4px 10px rgba(0,0,0,0.08)',
        whiteSpace: 'nowrap',
      }}
    >
      <T size={size} style={{direction: 'ltr'}}>
        {acc ? <span style={{color: accent}}>{acc}</span> : null}
        {text}
      </T>
    </div>
  );
};

const Note: React.FC<Extract<PaperItem, {type: 'note'}>> = ({text, w = 600, x, y, rot = 2, at = 0}) => {
  const a = usePop(at);
  return (
    <div style={{position: 'absolute', left: x, top: y, width: w, transform: `translate(-50%, -50%) rotate(${rot}deg)`, opacity: a, background: '#F7EBA8', padding: '18px 26px', boxShadow: '0 8px 16px rgba(0,0,0,0.12)'}}>
      <T size={34} weight={700} color="#4a4433" style={{textAlign: 'center'}}>{text}</T>
    </div>
  );
};

const Stamp: React.FC<Extract<PaperItem, {type: 'stamp'}>> = ({text, size = 210, x, y, rot = -14, at = 0}) => {
  const accent = React.useContext(AccentCtx);
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const local = f - Math.round(at * fps);
  const k = spring({frame: local, fps, config: {damping: 9, stiffness: 260}});
  const scale = interpolate(k, [0, 1], [1.9, 1]);
  return (
    <div
      style={{
        position: 'absolute',
        left: x,
        top: y,
        width: size,
        height: size,
        marginLeft: -size / 2,
        marginTop: -size / 2,
        borderRadius: '50%',
        border: `${size / 26}px solid ${accent}`,
        boxShadow: `inset 0 0 0 ${size / 30}px rgba(255,255,255,0.0), 0 0 0 ${size / 40}px ${accent}33`,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        transform: `rotate(${rot}deg) scale(${scale})`,
        opacity: local < 0 ? 0 : Math.min(1, k * 1.4),
        mixBlendMode: 'multiply',
        filter: 'url(#stampnoise)',
      }}
    >
      <T size={size * 0.3} color={accent} style={{direction: 'ltr', whiteSpace: 'nowrap'}}>{text}</T>
    </div>
  );
};

const Phone: React.FC<Extract<PaperItem, {type: 'phone'}>> = ({src, from = 0, w = 520, zoom = 1, x, y, rot = 0, at = 0}) => {
  const {fps} = useVideoConfig();
  const a = usePop(at);
  const h = w * 2.06;
  const isImg = /\.(png|jpe?g|webp)$/i.test(src);
  return (
    <div
      style={{
        position: 'absolute',
        left: x,
        top: y,
        width: w,
        height: h,
        marginLeft: -w / 2,
        marginTop: -h / 2,
        borderRadius: w * 0.14,
        background: '#111',
        padding: w * 0.035,
        boxSizing: 'border-box',
        boxShadow: '0 24px 50px rgba(60,45,25,0.35)',
        transform: `rotate(${rot}deg) translateY(${(1 - a) * 80}px)`,
        opacity: a,
      }}
    >
      <div style={{width: '100%', height: '100%', borderRadius: w * 0.11, overflow: 'hidden', background: '#fff', position: 'relative'}}>
        {isImg ? (
          <Img src={staticFile(src)} style={{width: '100%', height: '100%', objectFit: 'cover'}} />
        ) : (
          <OffthreadVideo src={staticFile(src)} trimBefore={Math.round(from * fps)} muted style={{width: '100%', height: '100%', objectFit: 'cover', transform: `scale(${zoom})`}} />
        )}
        <div style={{position: 'absolute', top: w * 0.03, left: '50%', marginLeft: -w * 0.14, width: w * 0.28, height: w * 0.07, borderRadius: w * 0.04, background: '#000'}} />
      </div>
    </div>
  );
};

const Photo: React.FC<Extract<PaperItem, {type: 'photo'}>> = ({src, w = 420, h, caption, x, y, rot = 3, at = 0}) => {
  const a = usePop(at);
  const hh = h ?? w;
  return (
    <div style={{position: 'absolute', left: x, top: y, width: w, marginLeft: -w / 2, marginTop: -hh / 2, background: '#fff', padding: '14px 14px 18px', boxShadow: '0 16px 34px rgba(60,45,25,0.28)', transform: `rotate(${rot}deg) scale(${0.9 + 0.1 * a})`, opacity: a}}>
      <Img src={staticFile(src)} style={{width: '100%', height: hh - 32, objectFit: 'cover', display: 'block'}} />
      {caption ? <T size={30} weight={700} color={GREY} style={{textAlign: 'center', marginTop: 8}}>{caption}</T> : null}
      <div style={{position: 'absolute', top: -18, left: '50%', marginLeft: -60, width: 120, height: 36, background: TAPE, transform: 'rotate(-4deg)'}} />
    </div>
  );
};

const ItemView: React.FC<{it: PaperItem}> = ({it}) => {
  switch (it.type) {
    case 'title':
      return <Title {...it} />;
    case 'step':
      return <Step {...it} />;
    case 'tape':
      return <Tape {...it} />;
    case 'note':
      return <Note {...it} />;
    case 'stamp':
      return <Stamp {...it} />;
    case 'phone':
      return <Phone {...it} />;
    case 'photo':
      return <Photo {...it} />;
  }
};

// paper tear: the old page rips upward with a jagged bottom edge
const Tear: React.FC = () => {
  const f = useCurrentFrame();
  const p = interpolate(f, [0, 9], [0, 1], {extrapolateRight: 'clamp'});
  if (p >= 1) return null;
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <div
        style={{
          position: 'absolute',
          left: -20,
          right: -20,
          top: 0,
          height: 1960,
          background: PAPER,
          transform: `translateY(${-p * 105}%) rotate(${p * -3}deg)`,
          clipPath: torn(7, 40, 34),
          boxShadow: '0 20px 40px rgba(0,0,0,0.25)',
        }}
      />
    </AbsoluteFill>
  );
};

// ---------------- captions on a torn paper strip ----------------
const chunkWords = (words: Word[], max = 7, maxSec = 2.8) => {
  const out: Word[][] = [];
  let cur: Word[] = [];
  words.forEach((w, i) => {
    const prev = words[i - 1];
    if (cur.length && (w.brk || cur.length >= max || w.e - cur[0].s > maxSec || (prev && w.s - prev.e > 0.5) || /[.!?؟،,]$/.test(prev?.w ?? ''))) {
      out.push(cur);
      cur = [];
    }
    cur.push(w);
  });
  if (cur.length) out.push(cur);
  return out;
};

const Captions: React.FC<{words: Word[]; keywords: string[]; y: number}> = ({words, keywords, y}) => {
  const accent = React.useContext(AccentCtx);
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const t = f / fps;
  const chunks = React.useMemo(() => chunkWords(words), [words]);
  const idx = chunks.findIndex((c, i) => t >= c[0].s - 0.05 && t < Math.min(c[c.length - 1].e + 0.35, chunks[i + 1]?.[0].s ?? 1e9));
  if (idx < 0) return null;
  const c = chunks[idx];
  const clean = (s: string) => s.replace(/[.,،!?؟]/g, '');
  const rot = idx % 2 ? 1.2 : -1.2;
  return (
    <div style={{position: 'absolute', left: 0, right: 0, top: y, display: 'flex', justifyContent: 'center'}}>
      <div
        style={{
          maxWidth: 860,
          background: '#FCFBF7',
          padding: '22px 38px 26px',
          clipPath: torn(idx + 11),
          transform: `translateY(-50%) rotate(${rot}deg)`,
          filter: 'drop-shadow(0 10px 18px rgba(60,45,25,0.18))',
          direction: 'rtl',
          textAlign: 'center',
          fontFamily: FONT,
          fontWeight: 900,
          fontSize: 52,
          lineHeight: 1.5,
        }}
      >
        {c.map((w, i) => {
          const said = t >= w.s;
          const key = keywords.includes(clean(w.w));
          return (
            <React.Fragment key={i}>
              <span style={key && said ? {background: accent, color: '#fff', padding: '0 10px'} : {color: said ? INK : GREY, transition: 'none'}}>{w.w}</span>
              {i < c.length - 1 ? ' ' : ''}
            </React.Fragment>
          );
        })}
      </div>
    </div>
  );
};

export const Paper: React.FC<PaperProps> = ({video, audio, faceY = 0.35, words = [], keywords = [], scenes, accent = RED, sfx = [], music, musicVol = 0.08}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const t = f / fps;
  const cur = scenes.find((s) => t >= s.start && t < s.end);
  return (
    <AccentCtx.Provider value={accent}>
      <AbsoluteFill style={{background: PAPER}}>
        <svg width="0" height="0" style={{position: 'absolute'}}>
          <filter id="stampnoise">
            <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" result="n" />
            <feColorMatrix in="n" type="matrix" values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 -0.7 1.25" result="m" />
            <feComposite in="SourceGraphic" in2="m" operator="in" />
          </filter>
          <filter id="papergrain">
            <feTurbulence type="fractalNoise" baseFrequency="0.65" numOctaves="3" stitchTiles="stitch" />
            <feColorMatrix type="saturate" values="0" />
            <feComponentTransfer>
              <feFuncA type="linear" slope="0.06" />
            </feComponentTransfer>
          </filter>
        </svg>
        <AbsoluteFill style={{filter: 'url(#papergrain)', background: '#000', opacity: 1, mixBlendMode: 'multiply'}} />
        {scenes.map((s, i) => (
          <Sequence key={i} from={Math.round(s.start * fps)} durationInFrames={Math.max(1, Math.round((s.end - s.start) * fps))}>
            <AbsoluteFill>
              {s.speaker ? <Polaroid video={video} from={s.start} faceY={faceY} {...s.speaker} /> : null}
              {(s.items ?? []).map((it, k) => (
                <ItemView key={k} it={it} />
              ))}
              {i > 0 && s.tear !== false ? <Tear /> : null}
            </AbsoluteFill>
          </Sequence>
        ))}
        {words.length ? <Captions words={words} keywords={keywords} y={cur?.captionY ?? 1500} /> : null}
        {audio ? <Audio src={staticFile(audio)} /> : null}
        {music ? <Audio src={staticFile(music)} volume={musicVol} /> : null}
        {sfx.map((s, i) => (
          <Sequence key={`s${i}`} from={Math.round(s.at * fps)}>
            <Audio src={staticFile(s.src)} volume={s.vol} />
          </Sequence>
        ))}
      </AbsoluteFill>
    </AccentCtx.Provider>
  );
};

// ---------------- matching cover ----------------
export type PaperCoverProps = {image: string; title: string; highlight?: string; stamp?: string; tag?: string; faceY?: number; accent?: string};

export const PaperCover: React.FC<PaperCoverProps> = ({image, title, highlight, stamp, tag, faceY = 0.3, accent = RED}) => (
  <AccentCtx.Provider value={accent}>
    <AbsoluteFill style={{background: PAPER}}>
      {tag ? (
        <div style={{position: 'absolute', top: 300, left: 0, right: 0, display: 'flex', justifyContent: 'center'}}>
          <div style={{background: '#fff', border: `8px solid ${INK}`, padding: '6px 34px', transform: 'rotate(-3deg)'}}>
            <T size={70}>{tag}</T>
          </div>
        </div>
      ) : null}
      <div style={{position: 'absolute', top: 440, left: 0, right: 0, display: 'flex', justifyContent: 'center'}}>
        <div style={{background: '#FCFBF7', padding: '26px 48px 34px', clipPath: torn(5), transform: 'rotate(-1.5deg)', filter: 'drop-shadow(0 12px 20px rgba(60,45,25,0.2))', maxWidth: 960}}>
          <T size={118} style={{textAlign: 'center', lineHeight: 1.25}}>
            {title} {highlight ? <span style={{background: accent, color: '#fff', padding: '0 16px'}}>{highlight}</span> : null}
          </T>
        </div>
      </div>
      <div style={{position: 'absolute', left: 150, top: 820, width: 780, height: 880, background: '#fff', padding: 18, boxSizing: 'border-box', transform: 'rotate(2.5deg)', boxShadow: '0 24px 50px rgba(60,45,25,0.3)'}}>
        <Img src={staticFile(image)} style={{width: '100%', height: '100%', objectFit: 'cover', objectPosition: `50% ${faceY * 100}%`}} />
        <div style={{position: 'absolute', top: -22, left: 300, width: 180, height: 46, background: TAPE, transform: 'rotate(-5deg)'}} />
      </div>
      {stamp ? (
        <div style={{position: 'absolute', left: 860, top: 900}}>
          <svg width="0" height="0" style={{position: 'absolute'}}>
            <filter id="stampnoise">
              <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" result="n" />
              <feColorMatrix in="n" type="matrix" values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 -0.7 1.25" result="m" />
              <feComposite in="SourceGraphic" in2="m" operator="in" />
            </filter>
          </svg>
          <Stamp type="stamp" text={stamp} x={0} y={0} size={280} rot={-14} />
        </div>
      ) : null}
    </AbsoluteFill>
  </AccentCtx.Provider>
);
