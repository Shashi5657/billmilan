const RUPEES = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });

/** "123456.40" becomes ₹1,23,456 */
export function rupees(amount: string | number): string {
  return "₹" + RUPEES.format(Number(amount));
}

/** Adds in paise (whole numbers), because 0.1 + 0.2 is not exactly 0.3 in JavaScript. */
export function sum(amounts: string[]): number {
  return amounts.reduce((total, amount) => total + Math.round(Number(amount) * 100), 0) / 100;
}

const MONTHS = ["January", "February", "March", "April", "May", "June", "July",
  "August", "September", "October", "November", "December"];

/** "2026-11-05" becomes 05-11-2026. Cut as text, so no time zone can change the day. */
export function day(iso: string): string {
  return iso.split("-").reverse().join("-");
}

export function month(iso: string): string {
  const [year, number] = iso.split("-");
  return `${MONTHS[Number(number) - 1]} ${year}`;
}

export function count(number: number, word: string): string {
  return `${number} ${word}${number === 1 ? "" : "s"}`;
}
