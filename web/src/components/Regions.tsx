import type { Dict } from "@/i18n";
import { REGION_ICON, REGION_STYLE, REGIONS, regionOf } from "@/lib/regions";
import type { OcrBlock, OcrPage, Quad } from "@/lib/types";
import { Icon } from "./Icon";

const pts = (q: Quad) => q.map(([x, y]) => `${x},${y}`).join(" ");

type Words = Dict["regions"];

function tagLabel(b: OcrBlock, words: Words): string {
  const r = regionOf(b);
  return r === "picture" && b.kind ? words.kinds[b.kind] : words.labels[r];
}

/** One box per block, under the line boxes; a block without lines (a logo, a stamp) still shows. */
export function RegionShapes({ page }: { page: OcrPage }) {
  return (
    <svg
      className="absolute inset-0 size-full overflow-visible pointer-events-none"
      viewBox={`0 0 ${page.width} ${page.height}`}
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      {page.results.map((b, i) => {
        const r = regionOf(b);
        return (
          <polygon
            key={i}
            className={`[vector-effect:non-scaling-stroke] [stroke-width:2.5] [stroke-linejoin:round] ${REGION_STYLE[r].box}`}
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
export function RegionTags({ page, words }: { page: OcrPage; words: Words }) {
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
            className={`absolute inline-flex items-center gap-[.25em] max-w-[45%] px-[.35em] rounded-[3px] text-white font-text text-[clamp(.55rem,1.4vw,.72rem)]/[1.55] font-bold whitespace-nowrap overflow-hidden text-ellipsis [&_svg]:size-[1.05em] ${top > 0.03 ? "-translate-y-full" : ""} ${REGION_STYLE[r].tag}`}
            style={{ left: `${(x / page.width) * 100}%`, top: `${top * 100}%` }}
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

function BodyBlock({ block, words, lang }: { block: OcrBlock; words: Words; lang: string }) {
  const r = regionOf(block);
  if (r === "text") return <p className="m-0 mb-3 whitespace-pre-wrap">{block.text}</p>;
  if (r === "title")
    return (
      <div className="mb-3" data-testid="text-title">
        <Chip block={block} words={words} lang={lang} />
        <p className="m-0 whitespace-pre-wrap font-bold text-[1.15rem]">{block.text}</p>
      </div>
    );
  const text = r === "stamp" ? (block.ring_text ?? block.text) : block.text;
  return (
    <div className="mb-3 pl-3 border-l-2 border-hairline" data-testid={`text-${r}`}>
      <Chip block={block} words={words} lang={lang} />
      {r === "formula" ? (
        <p className="m-0 text-[.9rem] text-ink-soft" lang={lang}>
          {words.formulaNote}
        </p>
      ) : text ? (
        <p className="m-0 whitespace-pre-wrap">
          {r === "stamp" ? (
            <span className="text-[.85rem] text-ink-soft" lang={lang}>
              {words.stampText}:{" "}
            </span>
          ) : null}
          {text}
        </p>
      ) : null}
    </div>
  );
}

/**
 * The page's text by its parts: header and footer apart from the body, titles marked, a stamp's
 * text, and a note where a formula was found. Page text in Khmer; the labels in `lang`.
 */
export function RegionText({ page, words, lang }: { page: OcrPage; words: Words; lang: string }) {
  const edge = (r: string) => r === "header" || r === "footer";
  const head = page.results.filter((b) => regionOf(b) === "header");
  const foot = page.results.filter((b) => regionOf(b) === "footer");
  const body = page.results.filter((b) => !edge(regionOf(b)));
  const strip = "m-0 text-[.95rem] text-ink-soft whitespace-pre-wrap";
  return (
    <>
      {head.length ? (
        <div className="mb-4 pb-3 border-b border-dashed border-hairline" data-testid="text-header">
          <Chip block={head[0]!} words={words} lang={lang} />
          {head.map((b, i) => (
            <p key={i} className={strip}>
              {b.text}
            </p>
          ))}
        </div>
      ) : null}
      <div data-testid="text-body">
        {body.map((b, i) => (
          <BodyBlock key={i} block={b} words={words} lang={lang} />
        ))}
      </div>
      {foot.length ? (
        <div className="mt-4 pt-3 border-t border-dashed border-hairline" data-testid="text-footer">
          <Chip block={foot[0]!} words={words} lang={lang} />
          {foot.map((b, i) => (
            <p key={i} className={strip}>
              {b.text}
            </p>
          ))}
        </div>
      ) : null}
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
