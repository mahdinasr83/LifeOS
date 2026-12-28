export const JALALI_MONTHS_FA = [
  "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
  "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"
];

export const JALALI_MONTHS_EN = [
  "Farvardin", "Ordibehesht", "Khordad", "Tir", "Mordad", "Shahrivar",
  "Mehr", "Aban", "Azar", "Dey", "Bahman", "Esfand"
];

const JALALI_LEAP_REMAINDERS = new Set([1, 5, 9, 13, 17, 22, 26, 30]);

export function isJalaliLeap(jy) {
  return JALALI_LEAP_REMAINDERS.has(((jy % 33) + 33) % 33);
}

export function jalaliMonthDays(jy, jm) {
  if (jm <= 6) return 31;
  if (jm <= 11) return 30;
  return isJalaliLeap(jy) ? 30 : 29;
}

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

export function jalaliToGregorian(jy, jm, jd) {
  const jyAdj = jy + 1595;
  let days =
    -355668 +
    365 * jyAdj +
    Math.floor(jyAdj / 33) * 8 +
    Math.floor(((jyAdj % 33) + 3) / 4) +
    jd +
    (jm < 7 ? (jm - 1) * 31 : (jm - 7) * 30 + 186);

  let gy = 400 * Math.floor(days / 146097);
  days %= 146097;
  if (days > 36524) {
    days -= 1;
    gy += 100 * Math.floor(days / 36524);
    days %= 36524;
    if (days >= 365) days += 1;
  }
  gy += 4 * Math.floor(days / 1461);
  days %= 1461;
  if (days > 365) {
    gy += Math.floor((days - 1) / 365);
    days = (days - 1) % 365;
  }
  let gd = days + 1;
  const isLeap = (gy % 4 === 0 && gy % 100 !== 0) || gy % 400 === 0;
  const salA = [0, 31, isLeap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  let gm = 0;
  while (gm < 13 && gd > salA[gm]) {
    gd -= salA[gm];
    gm += 1;
  }
  return {
    year: gy,
    month: gm,
    day: gd,
    iso: `${gy}-${String(gm).padStart(2, "0")}-${String(gd).padStart(2, "0")}`,
  };
}

export function getZonedParts(utcIsoOrNow = new Date(), timezone = "Asia/Tehran") {
  const dt = utcIsoOrNow instanceof Date ? utcIsoOrNow : new Date(utcIsoOrNow);
  if (Number.isNaN(dt.getTime())) return null;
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
  const hour = map.hour === "24" ? "00" : map.hour;
  const minute = map.minute;
  const j = gregorianToJalali(gy, gm, gd);
  return {
    gy,
    gm,
    gd,
    gIso: `${map.year}-${map.month}-${map.day}`,
    hour,
    minute,
    timeStr: `${hour}:${minute}`,
    jalali: j,
  };
}

export function formatUtcForUi(utcIso, { calendar = "jalali", lang = "fa", timezone = "Asia/Tehran" } = {}) {
  if (!utcIso) return "";
  const p = getZonedParts(utcIso, timezone);
  if (!p) return utcIso;
  if (calendar === "gregorian") {
    return `${p.gIso} ${p.timeStr}`;
  }
  const j = p.jalali;
  const mName = lang === "fa" ? j.monthNameFa : j.monthNameEn;
  return `${j.day} ${mName} ${j.year} (${j.slash}) — ${p.timeStr}`;
}

export function utcIsoToLocalInput(utcIso, timezone = "Asia/Tehran") {
  if (!utcIso) return "";
  const p = getZonedParts(utcIso, timezone);
  if (!p) return "";
  return `${p.gIso}T${p.timeStr}`;
}

export function localInputToUtcIso(localVal) {
  if (!localVal) return null;
  const dt = new Date(`${localVal}:00+03:30`);
  if (Number.isNaN(dt.getTime())) return null;
  return dt.toISOString().replace(".000Z", "Z");
}

export function gregorianPartsToUtcIso(gIsoDate, timeHHMM = "18:00") {
  if (!gIsoDate) return null;
  return localInputToUtcIso(`${gIsoDate}T${timeHHMM || "18:00"}`);
}
