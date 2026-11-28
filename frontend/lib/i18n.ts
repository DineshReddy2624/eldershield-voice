import en from "@/messages/en.json";
import hi from "@/messages/hi.json";
import ta from "@/messages/ta.json";
import te from "@/messages/te.json";
import type { LanguageCode } from "./api-types";

export type Messages = typeof en;

const DICTIONARIES: Record<LanguageCode, Messages> = {
  en,
  te,
  hi,
  ta,
};

export function getMessages(lang: LanguageCode = "te"): Messages {
  return DICTIONARIES[lang] ?? DICTIONARIES.en;
}
