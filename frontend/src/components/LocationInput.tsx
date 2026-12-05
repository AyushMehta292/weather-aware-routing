import { useEffect, useRef, useState } from "react";
import { MapPin } from "lucide-react";
import { searchLocations } from "../api";
import type { LocationPoint } from "../types";

interface LocationInputProps {
  id: string;
  label: string;
  placeholder: string;
  value: string;
  onChange: (text: string, point: LocationPoint | null) => void;
}

export default function LocationInput({
  id,
  label,
  placeholder,
  value,
  onChange,
}: LocationInputProps) {
  const [suggestions, setSuggestions] = useState<LocationPoint[]>([]);
  const [open, setOpen] = useState(false);
  const [focused, setFocused] = useState(false);
  const wrapperRef = useRef<HTMLDivElement>(null);
  const skipNextFetch = useRef(false);

  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, []);

  useEffect(() => {
    if (!focused) return;
    if (skipNextFetch.current) {
      skipNextFetch.current = false;
      return;
    }

    const q = value.trim();
    if (q.length < 2) {
      setSuggestions([]);
      setOpen(false);
      return;
    }

    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      try {
        const res = await searchLocations(q, controller.signal);
        setSuggestions(res);
        setOpen(res.length > 0);
      } catch {
        // Ignore aborts and transient lookup errors while typing
      }
    }, 280);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [value, focused]);

  const handleSelect = (item: LocationPoint) => {
    skipNextFetch.current = true;
    onChange(item.label, item);
    setSuggestions([]);
    setOpen(false);
  };

  return (
    <div className="field-group" ref={wrapperRef}>
      <label className="field-label" htmlFor={id}>
        {label}
      </label>
      <div className="input-with-icon">
        <MapPin size={15} className="input-icon" />
        <input
          id={id}
          type="text"
          className="text-input"
          placeholder={placeholder}
          value={value}
          autoComplete="off"
          onFocus={() => {
            setFocused(true);
            if (suggestions.length > 0) setOpen(true);
          }}
          onBlur={() => setFocused(false)}
          onChange={(e) => onChange(e.target.value, null)}
        />
      </div>

      {open && suggestions.length > 0 && (
        <ul className="autocomplete-list" role="listbox">
          {suggestions.map((item) => (
            <li key={`${item.lat}-${item.lon}-${item.label}`}>
              <button
                type="button"
                className="autocomplete-item"
                onMouseDown={(e) => {
                  e.preventDefault();
                  handleSelect(item);
                }}
              >
                <MapPin size={13} color="#64748b" />
                <span>{item.label}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
