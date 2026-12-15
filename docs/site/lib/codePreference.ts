export function preferredLanguage(rest = false) {
  try {
    if (rest && localStorage.getItem("rest-lang") === "cURL") return "cURL";
    const lang = localStorage.getItem("code-lang");
    if (lang === "Python" || lang === "TypeScript") return lang;
  } catch {}
  return null;
}

export function rememberLanguage(lang: string) {
  try {
    if (lang === "Python" || lang === "TypeScript") {
      localStorage.setItem("code-lang", lang);
      localStorage.removeItem("rest-lang");
    } else if (lang === "cURL") {
      localStorage.setItem("rest-lang", lang);
    }
  } catch {}
}
