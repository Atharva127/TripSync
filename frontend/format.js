// Converts between what the API stores and what people read and type.

// Money: the API stores whole cents, or whatever the currency's smallest unit is

export function decimalsOf(currency) {
  // 2 for INR, 0 for JPY, 3 for KWD
  const format = new Intl.NumberFormat("en", { style: "currency", currency });
  return format.resolvedOptions().maximumFractionDigits;
}

// "12.5" with 2 decimals becomes 1250. Works on the text, because 1.15 * 100 is
// 114.99999999999999.
export function parseDecimal(text, decimals) {
  const match = /^(\d+)(?:\.(\d+))?$/.exec(text.trim());
  const fraction = match?.[2] ?? "";
  if (!match || fraction.length > decimals) {
    const example = decimals ? `12.${"50".padEnd(decimals, "0").slice(0, decimals)}` : "12";
    throw new Error(`"${text}" is not a valid number here. Write it like ${example}.`);
  }
  return Number(match[1] + fraction.padEnd(decimals, "0"));
}

// The opposite of parseDecimal: 1250 becomes "12.50"
export function toDecimal(units, decimals) {
  const digits = String(units).padStart(decimals + 1, "0");
  const point = digits.length - decimals;
  return decimals ? `${digits.slice(0, point)}.${digits.slice(point)}` : digits;
}

export function formatMoney(cents, currency) {
  const format = new Intl.NumberFormat(undefined, { style: "currency", currency });
  return format.format(cents / 10 ** decimalsOf(currency));
}

// Time: the API stores exact moments, people think in the trip's local time

// What a clock in that timezone shows, such as "2027-01-05T09:00".
// This is also the format of <input type="datetime-local">.
export function toWallClock(moment, timeZone) {
  const format = new Intl.DateTimeFormat("en", {
    timeZone,
    hourCycle: "h23",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
  const parts = format.formatToParts(new Date(moment));
  const part = Object.fromEntries(parts.map(({ type, value }) => [type, value]));
  return `${part.year}-${part.month}-${part.day}T${part.hour}:${part.minute}`;
}

// The opposite of toWallClock. JavaScript can only convert to a timezone, not from one.
// So: read the text as if it were UTC, then correct by the timezone's offset.
export function fromWallClock(text, timeZone) {
  const asUtc = Date.parse(`${text}Z`);
  const offsetAt = (time) => Date.parse(`${toWallClock(time, timeZone)}Z`) - time;
  // The offset can differ between asUtc and the real moment when the clocks change
  // close by. Looking it up again at the first estimate corrects that.
  const estimate = asUtc - offsetAt(asUtc);
  return new Date(asUtc - offsetAt(estimate)).toISOString();
}

// "2027-01-05" becomes "Tue, 5 Jan 2027", or how the user's language writes it
export function formatDay(day) {
  const format = new Intl.DateTimeFormat(undefined, {
    timeZone: "UTC", // a date has no timezone, so read and write it in the same one
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
  });
  return format.format(new Date(`${day}T00:00Z`));
}
