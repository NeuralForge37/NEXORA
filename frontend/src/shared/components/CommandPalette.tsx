import { useEffect, useMemo, useRef, useState } from "react";
import { Search } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useLocale } from "../i18n/LocaleContext";

export interface CommandPaletteItem {
  id: string;
  label: string;
  group: string;
  path?: string;
  action?: () => void;
  keywords?: string;
}

export function CommandPalette({
  open,
  onClose,
  items,
}: {
  open: boolean;
  onClose: () => void;
  items: CommandPaletteItem[];
}) {
  const { tx } = useLocale();
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (open) {
      setQuery("");
      setSelectedIndex(0);
      setTimeout(() => inputRef.current?.focus(), 0);
    }
  }, [open]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        item.group.toLowerCase().includes(q) ||
        (item.keywords ?? "").toLowerCase().includes(q)
    );
  }, [items, query]);

  useEffect(() => {
    setSelectedIndex(0);
  }, [query]);

  if (!open) return null;

  function runItem(item: CommandPaletteItem) {
    onClose();
    if (item.action) {
      item.action();
    } else if (item.path) {
      navigate(item.path);
    }
  }

  return (
    <div
      className="cmd-overlay"
      role="dialog"
      aria-modal="true"
      aria-label={tx("NEXORA Command Palette", "NEXORA Komut Paleti")}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="cmd-dialog">
        <div className="cmd-input-row">
          <Search size={16} style={{ color: "var(--nx-primary)" }} aria-hidden="true" />
          <input
            ref={inputRef}
            className="cmd-input"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={tx(
              "Jump to module, run action, or switch language...",
              "Modüle git, işlem başlat veya dil değiştir..."
            )}
            onKeyDown={(e) => {
              if (e.key === "Escape") {
                e.preventDefault();
                onClose();
              } else if (e.key === "ArrowDown") {
                e.preventDefault();
                setSelectedIndex((prev) => (filtered.length ? (prev + 1) % filtered.length : 0));
              } else if (e.key === "ArrowUp") {
                e.preventDefault();
                setSelectedIndex((prev) =>
                  filtered.length ? (prev - 1 + filtered.length) % filtered.length : 0
                );
              } else if (e.key === "Enter" && filtered[selectedIndex]) {
                e.preventDefault();
                runItem(filtered[selectedIndex]);
              }
            }}
          />
          <button type="button" className="kbd-chip" onClick={onClose}>
            ESC
          </button>
        </div>

        <div className="cmd-list" role="listbox">
          {filtered.length === 0 ? (
            <div style={{ padding: "18px 12px", textAlign: "center", color: "var(--nx-on-surface-subtle)", fontSize: 13 }}>
              {tx("No matching routes or actions.", "Eşleşen ekran veya komut bulunamadı.")}
            </div>
          ) : (
            filtered.map((item, idx) => (
              <button
                key={item.id}
                type="button"
                role="option"
                aria-selected={idx === selectedIndex}
                className={`cmd-item ${idx === selectedIndex ? "selected" : ""}`}
                onMouseEnter={() => setSelectedIndex(idx)}
                onClick={() => runItem(item)}
              >
                <span>{item.label}</span>
                <span className="kbd-chip">{item.group}</span>
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
