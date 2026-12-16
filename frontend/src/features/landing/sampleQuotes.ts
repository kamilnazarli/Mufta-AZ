import { N_ } from "@/i18n";

/**
 * Illustrative offers from the architecture deck, shown on the landing page
 * to explain itemized quotes. Static example content only: real quotations
 * come from the API, and their totals are calculated by the server.
 */
export type SampleQuote = {
  garage: string;
  labor: string;
  parts: string;
  diagnostic: string;
  total: string;
  /** Hours. */
  duration: number;
  lowestTotal: boolean;
};

export const SAMPLE_QUOTES: readonly SampleQuote[] = [
  { garage: N_("Garage A"), labor: "70", parts: "90", diagnostic: "10", total: "170", duration: 3, lowestTotal: false },
  { garage: N_("Garage B"), labor: "50", parts: "110", diagnostic: "0", total: "160", duration: 4, lowestTotal: true },
  { garage: N_("Garage C"), labor: "90", parts: "85", diagnostic: "15", total: "190", duration: 2, lowestTotal: false },
];
