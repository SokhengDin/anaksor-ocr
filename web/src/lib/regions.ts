import type { IconName } from "@/components/Icon";
import type { OcrBlock, OcrPage } from "./types";

/** What a block is, as the page shows it: one colour, icon and label each. */
export type Region = "header" | "footer" | "title" | "text" | "table" | "picture" | "stamp" | "formula";

export const REGIONS: Region[] = ["header", "title", "text", "table", "picture", "stamp", "formula", "footer"];

export function regionOf(b: OcrBlock): Region {
  switch (b.type) {
    case "table":
      return "table";
    case "figure":
      return "picture";
    case "seal":
      return "stamp";
    case "formula":
      return "formula";
  }
  switch (b.role) {
    case "header":
      return "header";
    case "footer":
    case "page_number":
      return "footer";
    case "doc_title":
    case "title":
      return "title";
    case "formula_number":
      return "formula";
    default:
      return "text";
  }
}

/** Results recorded before the page parts were added carry no block types: show only their lines. */
export function hasRegions(page: OcrPage): boolean {
  return page.results.some((b) => b.type !== undefined);
}

export const REGION_ICON: Record<Region, IconName> = {
  header: "header",
  footer: "footer",
  title: "title",
  text: "text",
  table: "table",
  picture: "image",
  stamp: "stamp",
  formula: "formula",
};

/** Literal class names, so Tailwind sees them. */
export const REGION_STYLE: Record<Region, { box: string; swatch: string; tag: string }> = {
  header: { box: "stroke-region-header fill-region-header/20", swatch: "bg-region-header", tag: "bg-region-header" },
  footer: { box: "stroke-region-footer fill-region-footer/20", swatch: "bg-region-footer", tag: "bg-region-footer" },
  title: { box: "stroke-region-title fill-region-title/20", swatch: "bg-region-title", tag: "bg-region-title" },
  text: { box: "stroke-region-text fill-region-text/10 [stroke-dasharray:6_4]", swatch: "bg-region-text", tag: "bg-region-text" },
  table: { box: "stroke-region-table fill-region-table/12", swatch: "bg-region-table", tag: "bg-region-table" },
  picture: { box: "stroke-region-picture fill-region-picture/24", swatch: "bg-region-picture", tag: "bg-region-picture" },
  stamp: { box: "stroke-region-stamp fill-region-stamp/24", swatch: "bg-region-stamp", tag: "bg-region-stamp" },
  formula: { box: "stroke-region-formula fill-region-formula/24", swatch: "bg-region-formula", tag: "bg-region-formula" },
};

/** The four sides of a block's box, in page pixels. */
export function boundsOf(b: OcrBlock): { x: number; y: number; w: number; h: number } {
  const xs = b.box.map(([x]) => x);
  const ys = b.box.map(([, y]) => y);
  const x = Math.min(...xs);
  const y = Math.min(...ys);
  return { x, y, w: Math.max(...xs) - x, h: Math.max(...ys) - y };
}

/** Literal class names for a coloured left edge per part, for the text by parts. */
export const REGION_EDGE: Record<Region, string> = {
  header: "border-region-header",
  footer: "border-region-footer",
  title: "border-region-title",
  text: "border-region-text/35",
  table: "border-region-table",
  picture: "border-region-picture",
  stamp: "border-region-stamp",
  formula: "border-region-formula",
};
