import { N_ } from "@/i18n";

export const KIND_LABEL: Record<"LABOR" | "PART" | "DIAGNOSTIC", string> = {
  LABOR: N_("Labor"),
  PART: N_("Part"),
  DIAGNOSTIC: N_("Diagnostic"),
};

/** "1.00" -> "1", "1.50" -> "1.5". */
export function trimQty(quantity: string): string {
  return quantity.replace(/\.?0+$/, "");
}

export const PRICE = /^\d{1,7}(\.\d{1,2})?$/;
export const QTY = /^\d{1,4}(\.\d{1,2})?$/;

/** Sum of lines in qəpik using integer maths: a preview only; the server computes the real total. */
export function previewTotal(lines: { quantity: string; unit_price: string }[]): string | null {
  let total = 0n;
  for (const line of lines) {
    if (!PRICE.test(line.unit_price) || !QTY.test(line.quantity)) return null;
    const cents = (s: string) => {
      const [w = "0", f = ""] = s.split(".");
      return BigInt(w) * 100n + BigInt((f + "00").slice(0, 2));
    };
    // quantity (×100) × price (×100) / 100, rounded half up
    total += (cents(line.quantity) * cents(line.unit_price) + 50n) / 100n;
  }
  const whole = total / 100n;
  const frac = (total % 100n).toString().padStart(2, "0");
  return `${whole}.${frac}`;
}
