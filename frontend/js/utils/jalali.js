const JALALI_MONTHS_FA = [
  "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
  "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"
];

const JALALI_MONTHS_EN = [
  "Farvardin", "Ordibehesht", "Khordad", "Tir", "Mordad", "Shahrivar",
  "Mehr", "Aban", "Azar", "Dey", "Bahman", "Esfand"
];

export function gregorianToJalali(gy, gm, gd) {
  const gdm = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334];
  const gy2 = gm > 2 ? gy + 1 : gy;
  let days =
    355666 +
    365 * gy +
    Math.floor((gy2 + 3) / 4) -
    Math.floor((gy2 + 99) / 100) +
    Math.floor((gy2 + 399) / 400) +
    gd +
    gdm[gm - 1];
  let jy = -1595 + 33 * Math.floor(days / 12053);
  days %= 12053;
  jy += 4 * Math.floor(days / 1461);
  days %= 1461;
  if (days > 365) {
    jy += Math.floor((days - 1) / 365);
    days = (days - 1) % 365;
  }
  const jm = days < 186 ? 1 + Math.floor(days / 31) : 7 + Math.floor((days - 186) / 30);
  const jd = days < 186 ? 1 + (days % 31) : 1 + ((days - 186) % 30);
  return {
    year: jy,
    month: jm,
    day: jd,
    monthNameFa: JALALI_MONTHS_FA[jm - 1],
    monthNameEn: JALALI_MONTHS_EN[jm - 1],
    slash: `${jy}/${String(jm).padStart(2, "0")}/${String(jd).padStart(2, "0")}`,
  };
}

export function formatUtcForUi(utcIso, { calendar = "jalali", lang = "fa", timezone = "Asia/Tehran" } = {}) {
  if (!utcIso) return "";
  const dt = new Date(utcIso);
  if (Number.isNaN(dt.getTime())) return utcIso;

  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: timezone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(dt);

  const map = Object.fromEntries(parts.map((p) => [p.type, p.value]));
  const gy = Number(map.year);
  const gm = Number(map.month);
  const gd = Number(map.day);
  const timeStr = `${map.hour}:${map.minute}`;

  if (calendar === "gregorian") {
    return `${map.year}-${map.month}-${map.day} ${timeStr}`;
  }
  const j = gregorianToJalali(gy, gm, gd);
  const mName = lang === "fa" ? j.monthNameFa : j.monthNameEn;
  return `${j.day} ${mName} ${j.year} (${j.slash}) — ${timeStr}`;
}

export function utcIsoToLocalInput(utcIso, timezone = "Asia/Tehran") {
  if (!utcIso) return "";
  const dt = new Date(utcIso);
  if (Number.isNaN(dt.getTime())) return "";
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: timezone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(dt);
  const map = Object.fromEntries(parts.map((p) => [p.type, p.value]));
  return `${map.year}-${map.month}-${map.day}T${map.hour}:${map.minute}`;
}

export function localInputToUtcIso(localVal) {
  if (!localVal) return null;
  // Treat local input in Asia/Tehran (+03:30) or system offset cleanly via explicit Date
  const dt = new Date(`${localVal}:00+03:30`);
  if (Number.isNaN(dt.getTime())) return null;
  return dt.toISOString().replace(".000Z", "Z");
}
