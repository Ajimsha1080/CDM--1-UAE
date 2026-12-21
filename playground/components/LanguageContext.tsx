"use client";

import React, { createContext, useCallback, useContext, useEffect, useSyncExternalStore } from "react";

/** The screens' language: English, or formal (UAE government) Arabic, read right to left. */
export type Lang = "en" | "ar";

const STORAGE_KEY = "cdm-lang";

type LanguageValue = {
  lang: Lang;
  setLang: (lang: Lang) => void;
  /** The text in the chosen language: t("Save", "حفظ"). */
  t: (en: string, ar: string) => string;
};

const LanguageContext = createContext<LanguageValue>({ lang: "en", setLang: () => {}, t: (en) => en });

// The choice is kept in this browser only; the server never sees it, and pages it renders start in English
const CHANGED = "cdm-lang-changed";
function subscribe(onChange: () => void) {
  window.addEventListener("storage", onChange);
  window.addEventListener(CHANGED, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(CHANGED, onChange);
  };
}
const savedLang = (): Lang => (window.localStorage.getItem(STORAGE_KEY) === "ar" ? "ar" : "en");
const serverLang = (): Lang => "en";

export function LanguageProvider({ children }: { children: React.ReactNode }) {
  const lang = useSyncExternalStore(subscribe, savedLang, serverLang);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  }, [lang]);

  const setLang = useCallback((next: Lang) => {
    window.localStorage.setItem(STORAGE_KEY, next);
    window.dispatchEvent(new Event(CHANGED));
  }, []);

  const t = useCallback((en: string, ar: string) => (lang === "ar" ? ar : en), [lang]);

  return <LanguageContext.Provider value={{ lang, setLang, t }}>{children}</LanguageContext.Provider>;
}

export function useLanguage(): LanguageValue {
  return useContext(LanguageContext);
}

/** Switches the screens between English and Arabic. */
export function LanguageToggle() {
  const { lang, setLang } = useLanguage();
  return (
    <button
      type="button"
      onClick={() => setLang(lang === "ar" ? "en" : "ar")}
      lang={lang === "ar" ? "en" : "ar"}
      className="text-xs px-3 py-1 rounded-full bg-[#F5F2EB] hover:bg-[#EFECE3] border border-[#E5E1D6] text-[#1C1917] font-medium transition cursor-pointer"
      aria-label={lang === "ar" ? "Switch to English" : "التبديل إلى العربية"}
    >
      {lang === "ar" ? "English" : "العربية"}
    </button>
  );
}
