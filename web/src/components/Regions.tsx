import type { CSSProperties } from "react";

import type { Dict } from "@/i18n";
import { boundsOf, REGION_EDGE, REGION_ICON, REGION_STYLE, REGIONS, regionOf } from "@/lib/regions";
import type { OcrBlock, OcrPage, Quad } from "@/lib/types";
import { Icon } from "./Icon";

const pts = (q: Quad) => q.map(([x, y]) => `${x},${y}`).join(" ");

type Words = Dict["regions"];

function tagLabel(b: OcrBlock, words: Words): string {
  const r = regionOf(b);
  return r === "picture" && b.kind ? words.kinds[b.kind] : words.labels[r];
}

const REVEAL = "motion-safe:opacity-0 motion-safe:animate-part";

/**
 * One tinted box per block, laid over the page like a highlighter so the print shows through; a
 * block without lines (a logo, a stamp) still shows. `fresh` fades the parts in, one after another.
 */
export function RegionShapes({ page, fresh = false }: { page: OcrPage; fresh?: boolean }) {
  return (
    <svg
      className="absolute inset-0 size-full overflow-visible pointer-events-none mix-blend-multiply"
      viewBox={`0 0 ${page.width} ${page.height}`}
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      {page.results.map((b, i) => {
        const r = regionOf(b);
        return (
          <polygon
            key={i}
            className={`[vector-effect:non-scaling-stroke] [stroke-width:2.5] [stroke-linejoin:round] ${REGION_STYLE[r].box} ${fresh ? REVEAL : ""}`}
            style={{ "--i": i } as CSSProperties}
            points={pts(b.box)}
            data-testid="region"
            data-region={r}
            data-lines={b.lines.length}
          />
        );
      })}
    </svg>
  );
}

/**
 * A small label at the top left corner of each block that isn't plain text. Consecutive blocks of
 * one kind (a footer of two lines) share the first one's label, so labels don't pile up.
 */
export function RegionTags({ page, words, fresh = false }: { page: OcrPage; words: Words; fresh?: boolean }) {
  return (
    <div className="absolute inset-0 pointer-events-none leading-normal" aria-hidden="true">
      {page.results.map((b, i) => {
        const r = regionOf(b);
        const prev = page.results[i - 1];
        if (r === "text" || (prev && regionOf(prev) === r)) return null;
        const [x, y] = b.box[0];
        const top = y / page.height;
        return (
          <span
            key={i}
            className={`absolute inline-flex items-center gap-[.25em] max-w-[45%] px-[.35em] rounded-[3px] text-white font-text text-[clamp(.55rem,1.4vw,.72rem)]/[1.55] font-bold whitespace-nowrap overflow-hidden text-ellipsis [&_svg]:size-[1.05em] ${top > 0.03 ? "-translate-y-full" : ""} ${REGION_STYLE[r].tag} ${fresh ? REVEAL : ""}`}
            style={{ left: `${(x / page.width) * 100}%`, top: `${top * 100}%`, "--i": i } as CSSProperties}
            data-testid="region-tag"
          >
            <Icon name={REGION_ICON[r]} />
            {tagLabel(b, words)}
          </span>
        );
      })}
    </div>
  );
}

function Chip({ block, words, lang }: { block: OcrBlock; words: Words; lang: string }) {
  const r = regionOf(block);
  return (
    <span
      className={`inline-flex items-center gap-[.3em] mb-[.2rem] px-[.45em] rounded-[4px] text-white text-[.75rem]/[1.6] font-bold [&_svg]:size-[1em] ${REGION_STYLE[r].tag}`}
      lang={lang}
      data-testid="text-chip"
      data-region={r}
    >
      <Icon name={REGION_ICON[r]} />
      {tagLabel(block, words)}
    </span>
  );
}

type Shown = { page: OcrPage; src: string; words: Words; lang: string };

/**
 * The block cut out of the page image, at about the size it has on the page, for the parts whose
 * text says little: a logo, a stamp, a formula.
 */
function Crop({ block, page, src, alt, lang }: { block: OcrBlock; page: OcrPage; src: string; alt: string; lang: string }) {
  const pad = Math.max(page.width, page.height) * 0.006;
  const b = boundsOf(block);
  const x = Math.max(0, b.x - pad);
  const y = Math.max(0, b.y - pad);
  const w = Math.min(page.width - x, b.w + 2 * pad);
  const h = Math.min(page.height - y, b.h + 2 * pad);
  if (!src || w <= 0 || h <= 0) return null;
  return (
    <div
      className="relative flex-none overflow-hidden rounded-md border border-hairline bg-white"
      style={{ aspectRatio: `${w} / ${h}`, width: `clamp(5.5rem, ${Math.min(100, (w / page.width) * 160)}%, 100%)` }}
      lang={lang}
      data-testid="crop"
    >
      {/* eslint-disable-next-line @next/next/no-img-element -- a part of the page image, data: URLs, static export */}
      <img
        className="absolute max-w-none h-auto"
        src={src}
        alt={alt}
        style={{ width: `${(page.width / w) * 100}%`, left: `${(-x / w) * 100}%`, top: `${(-y / h) * 100}%` }}
      />
    </div>
  );
}

function Strip({ blocks, words, lang, edge }: { blocks: OcrBlock[]; words: Words; lang: string; edge: "header" | "footer" }) {
  return (
    <div
      className={`flex flex-wrap items-start gap-x-3 gap-y-1 py-2 px-3 rounded-md border-l-4 bg-paper-deep text-[.9rem]/[1.75] text-ink-soft ${REGION_EDGE[edge]} ${edge === "header" ? "mb-5" : "mt-5"}`}
      data-testid={`text-${edge}`}
    >
      <Chip block={blocks[0]!} words={words} lang={lang} />
      <div className="flex-1 min-w-[12rem] text-center">
        {blocks.map((b, i) => (
          <p key={i} className="m-0 whitespace-pre-wrap">
            {b.text}
          </p>
        ))}
      </div>
    </div>
  );
}

function BodyBlock({ block, page, src, words, lang }: Shown & { block: OcrBlock }) {
  const r = regionOf(block);
  if (r === "text")
    return <p className={`m-0 mb-3 pl-3 border-l-2 whitespace-pre-wrap ${REGION_EDGE.text}`}>{block.text}</p>;
  if (r === "title")
    return (
      <p
        className="m-0 mt-5 mb-4 text-center font-bold text-[1.25rem]/[1.8] whitespace-pre-wrap after:block after:w-12 after:h-[3px] after:mx-auto after:mt-1 after:rounded-full after:bg-region-title"
        data-testid="text-title"
      >
        {block.text}
      </p>
    );
  const label = tagLabel(block, words);
  const crop = r === "table" ? null : <Crop block={block} page={page} src={src} alt={label} lang={lang} />;
  return (
    <div className={`mb-4 pl-3 border-l-[3px] ${REGION_EDGE[r]}`} data-testid={`text-${r}`}>
      <Chip block={block} words={words} lang={lang} />
      {r === "table" ? (
        <p className="m-0 text-[.95rem]/[1.85] whitespace-pre-wrap">{block.text}</p>
      ) : r === "stamp" ? (
        <div className="flex flex-wrap items-center gap-3">
          {crop}
          {block.ring_text || block.text ? (
            <p className="m-0 flex-1 min-w-[10rem]">
              <span className="block text-[.8rem]/[1.5] text-ink-soft" lang={lang}>
                {words.stampText}
              </span>
              {block.ring_text || block.text}
            </p>
          ) : null}
        </div>
      ) : (
        <>
          {crop}
          {r === "formula" ? (
            <p className="m-0 mt-1 text-[.85rem]/[1.6] text-ink-soft" lang={lang}>
              {words.formulaNote}
            </p>
          ) : null}
        </>
      )}
    </div>
  );
}

/**
 * The page's text laid out like the page: header and footer in strips at the top and bottom, titles
 * large and centred, and every part edged in its colour. A logo, a stamp or a formula shows as the
 * piece of the page it is, with the stamp's ring text and a note that formulas aren't read yet.
 * Page text in Khmer; the labels in `lang`.
 */
export function RegionText({ page, src, words, lang }: Shown) {
  const head = page.results.filter((b) => regionOf(b) === "header");
  const foot = page.results.filter((b) => regionOf(b) === "footer");
  const body = page.results.filter((b) => regionOf(b) !== "header" && regionOf(b) !== "footer");
  return (
    <>
      {head.length ? <Strip blocks={head} words={words} lang={lang} edge="header" /> : null}
      <div data-testid="text-body">
        {body.map((b, i) => (
          <BodyBlock key={i} block={b} page={page} src={src} words={words} lang={lang} />
        ))}
      </div>
      {foot.length ? <Strip blocks={foot} words={words} lang={lang} edge="footer" /> : null}
    </>
  );
}

/** What each colour means, for the kinds of block on this page. */
export function RegionLegend({ page, words }: { page: OcrPage; words: Words }) {
  const present = new Set(page.results.map(regionOf));
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-[.85rem] text-ink-soft" data-testid="legend">
      <span className="font-bold text-ink" aria-hidden="true">
        {words.legend}
      </span>
      <ul className="flex flex-wrap gap-x-4 gap-y-2 m-0 p-0 list-none" aria-label={words.legend}>
        {REGIONS.filter((r) => present.has(r)).map((r) => (
          <li key={r} className="inline-flex items-center gap-[.4rem]" data-testid="legend-item" data-region={r}>
            <span className={`grid place-items-center size-5 rounded-[4px] text-white [&_svg]:size-[.85rem] ${REGION_STYLE[r].swatch}`}>
              <Icon name={REGION_ICON[r]} />
            </span>
            {words.labels[r]}
          </li>
        ))}
      </ul>
    </div>
  );
}
