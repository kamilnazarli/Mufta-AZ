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
  duration: string;
  lowestTotal: boolean;
};

export const SAMPLE_QUOTES: readonly SampleQuote[] = [
  { garage: "Garage A", labor: "70", parts: "90", diagnostic: "10", total: "170", duration: "3 hours", lowestTotal: false },
  { garage: "Garage B", labor: "50", parts: "110", diagnostic: "0", total: "160", duration: "4 hours", lowestTotal: true },
  { garage: "Garage C", labor: "90", parts: "85", diagnostic: "15", total: "190", duration: "2 hours", lowestTotal: false },
];
