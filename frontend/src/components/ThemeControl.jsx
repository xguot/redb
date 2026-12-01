import React, { useEffect, useState } from "react";
import { Sun, Moon, Monitor } from "lucide-react";
export default function ThemeControl() {
  const [theme, setTheme] = useState(
    () => document.documentElement.dataset.theme || "auto",
  );
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem("rareearth-theme", theme);
    } catch {}
    const refresh = () => {
      const color = getComputedStyle(document.documentElement)
        .getPropertyValue("--bg")
        .trim();
      document
        .querySelector('meta[name="theme-color"]')
        ?.setAttribute("content", color);
      window.dispatchEvent(new Event("themechange"));
    };
    refresh();
    const media = matchMedia("(prefers-color-scheme: dark)");
    media.addEventListener("change", refresh);
    return () => media.removeEventListener("change", refresh);
  }, [theme]);
  const Icon = theme === "auto" ? Monitor : theme === "dark" ? Moon : Sun;
  return (
    <label className="theme-control">
      <Icon size={16} />
      <span className="sr-only">Color theme</span>
      <select
        aria-label="Modus color theme"
        title="Auto follows your system; Modus Operandi for day, Modus Vivendi for night"
        value={theme}
        onChange={(e) => setTheme(e.target.value)}
      >
        <option value="auto">Auto · System</option>
        <option value="light">Modus Operandi · Day</option>
        <option value="dark">Modus Vivendi · Night</option>
      </select>
    </label>
  );
}
