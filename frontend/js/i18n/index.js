import fa from "./fa.js";
import en from "./en.js";

const DICTIONARIES = { fa, en };

export function getDict(lang) {
  return DICTIONARIES[lang] || DICTIONARIES.fa;
}

export function t(lang, path) {
  const dict = getDict(lang);
  return path.split(".").reduce((acc, part) => (acc && acc[part] !== undefined ? acc[part] : undefined), dict) ?? path;
}
