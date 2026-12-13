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
  header: { box: "stroke-region-header fill-region-header/8", swatch: "bg-region-header", tag: "bg-region-header" },
  footer: { box: "stroke-region-footer fill-region-footer/8", swatch: "bg-region-footer", tag: "bg-region-footer" },
  title: { box: "stroke-region-title fill-region-title/8", swatch: "bg-region-title", tag: "bg-region-title" },
  text: { box: "stroke-region-text fill-region-text/4 [stroke-dasharray:6_4]", swatch: "bg-region-text", tag: "bg-region-text" },
  table: { box: "stroke-region-table fill-region-table/6", swatch: "bg-region-table", tag: "bg-region-table" },
  picture: { box: "stroke-region-picture fill-region-picture/10", swatch: "bg-region-picture", tag: "bg-region-picture" },
  stamp: { box: "stroke-region-stamp fill-region-stamp/10", swatch: "bg-region-stamp", tag: "bg-region-stamp" },
  formula: { box: "stroke-region-formula fill-region-formula/10", swatch: "bg-region-formula", tag: "bg-region-formula" },
};
