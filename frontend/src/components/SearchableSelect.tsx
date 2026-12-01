import { useEffect, useMemo, useState } from "react";

export type SelectOption = { value: string; label: string };

export default function SearchableSelect({ label, options, value, onChange, placeholder = "Search or select..." }: {
  label: string;
  options: SelectOption[];
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
}) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const selected = options.find((option) => option.value === value);
  useEffect(() => {
    if (!open) setQuery(selected?.label ?? "");
  }, [open, selected?.label]);
  const filtered = useMemo(() => {
    const term = query.trim().toLowerCase();
    return term ? options.filter((option) => option.label.toLowerCase().includes(term)) : options;
  }, [options, query]);

  return (
    <label className="searchable-select">
      {label}
      <input
        role="combobox"
        aria-expanded={open}
        aria-autocomplete="list"
        placeholder={placeholder}
        value={open ? query : selected?.label ?? ""}
        onFocus={() => { setQuery(selected?.label ?? ""); setOpen(true); }}
        onChange={(event) => { setQuery(event.target.value); setOpen(true); }}
        onBlur={() => window.setTimeout(() => setOpen(false), 100)}
      />
      {open && <div className="select-options" role="listbox">
        {filtered.length ? filtered.map((option) => (
          <button key={option.value} type="button" role="option" aria-selected={value === option.value}
            onMouseDown={(event) => event.preventDefault()}
            onClick={() => { onChange(option.value); setQuery(option.label); setOpen(false); }}>
            {option.label}
          </button>
        )) : <span className="select-empty">No matches</span>}
      </div>}
    </label>
  );
}
