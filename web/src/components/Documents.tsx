import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

import type { Dict } from "@/i18n";
import { asset } from "@/lib/config";
import type { RecordedPage } from "@/lib/showcase";
import type { OcrPage } from "@/lib/types";
import { hint, wrap } from "@/lib/ui";
import { versioned } from "./HeroShots";
import { Icon } from "./Icon";
import { RegionLegend, RegionShapes, RegionTags } from "./Regions";
import { ShotLink } from "./ShotLink";

const DIR = join(process.cwd(), "public", "showcase");
const ID = "serc";

/** The notice and its result with page parts (scripts/showcase-results.py), read at build time. */
function notice(): { src: string; page: RecordedPage; result: OcrPage } | null {
  const photo = join(DIR, `${ID}.jpg`);
  const json = join(DIR, `${ID}.json`);
  if (!existsSync(photo) || !existsSync(json)) return null;
  const raw = readFileSync(json);
  const image = versioned(`${ID}.jpg`, readFileSync(photo));
  return {
    src: asset(image),
    page: { json: versioned(`${ID}.json`, raw), image, name: `${ID}.jpg`, type: "image/jpeg" },
    result: JSON.parse(raw.toString("utf8")) as OcrPage,
  };
}

const list = "grid gap-[.6rem] m-0 mb-6 p-0 list-none [&>li]:flex [&>li]:gap-[.6rem] [&_svg]:mt-[.4rem] km:[&_svg]:mt-[.55rem]";

/** Reading whole documents: a real notice with its parts drawn, what was tried and what isn't done yet. */
export function Documents({ t }: { t: Dict }) {
  const n = notice();
  if (!n) return null;
  const d = t.documents;
  return (
    <section className="py-12 border-t border-hairline" data-testid="documents" aria-labelledby="h-documents">
      <div className={`${wrap} grid grid-cols-[minmax(0,24rem)_minmax(0,1fr)] gap-12 items-start max-md:grid-cols-1 max-md:gap-6`}>
        <figure className="m-0 max-md:max-w-[26rem]">
          <div className="relative leading-[0] bg-sheet border border-hairline rounded-md shadow-[0_14px_30px_-16px_rgb(22_35_46/.45)]" data-testid="documents-page">
            {/* eslint-disable-next-line @next/next/no-img-element -- a plain file from public/ */}
            <img className="block w-full h-auto rounded-md" src={n.src} alt={d.alt} width={n.result.width} height={n.result.height} decoding="async" loading="lazy" />
            <RegionShapes page={n.result} />
            <RegionTags page={n.result} words={t.regions} />
          </div>
          <figcaption className={`${hint} mt-3`}>{d.caption}</figcaption>
        </figure>
        <div>
          <h2 id="h-documents">{d.title}</h2>
          <p>{d.lead}</p>
          <div className="mb-6">
            <RegionLegend page={n.result} words={t.regions} />
          </div>
          <h3 className="mb-2 text-[1.05rem]">{d.triedTitle}</h3>
          <ul className={`${list} [&_svg]:text-jade`}>
            {d.tried.map((x) => (
              <li key={x}>
                <Icon name="check" />
                <span>{x}</span>
              </li>
            ))}
          </ul>
          <h3 className="mb-2 text-[1.05rem]">{d.notYetTitle}</h3>
          <ul className={`${list} [&_svg]:text-saffron-ink`}>
            {d.notYet.map((x) => (
              <li key={x}>
                <Icon name="info" />
                <span>{x}</span>
              </li>
            ))}
          </ul>
          <ShotLink page={n.page} label={d.open}>
            <span className="inline-flex items-center gap-[.45rem] min-h-10 px-4 py-[.35rem] border border-jade-deep rounded-lg bg-jade-deep text-white font-bold text-[.95rem]/[1.4] group-hover/link:bg-jade group-focus-visible/link:outline-2 group-focus-visible/link:outline-jade group-focus-visible/link:outline-offset-3">
              <Icon name="scan" />
              {d.open}
            </span>
          </ShotLink>
        </div>
      </div>
    </section>
  );
}
