"use client";

import React, { useState } from "react";
import { Check, Pencil, Plus, Trash2, X } from "lucide-react";

interface EditableQuestionListProps {
  items: string[];
  placeholder: string;
  emptyHint: string;
  onChange: (next: string[]) => void;
  addLabel?: string;
}

export function EditableQuestionList({
  items,
  placeholder,
  emptyHint,
  onChange,
  addLabel = "Add",
}: EditableQuestionListProps) {
  const [draft, setDraft] = useState("");
  const [editingIdx, setEditingIdx] = useState<number | null>(null);
  const [editValue, setEditValue] = useState("");

  const handleAdd = () => {
    const clean = draft.trim();
    if (!clean) return;
    onChange([...items, clean]);
    setDraft("");
  };

  const handleSaveEdit = (idx: number) => {
    const clean = editValue.trim();
    if (!clean) {
      onChange(items.filter((_, i) => i !== idx));
    } else {
      onChange(items.map((item, i) => (i === idx ? clean : item)));
    }
    setEditingIdx(null);
    setEditValue("");
  };

  return (
    <div className="space-y-2.5">
      <div className="flex items-center gap-2">
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              handleAdd();
            }
          }}
          placeholder={placeholder}
          className="flex-1 px-3.5 py-2 rounded-xl border border-slate-200 bg-white text-xs sm:text-sm text-brand-slate focus:outline-none focus:ring-2 focus:ring-brand-indigo/25 focus:border-brand-indigo"
        />
        <button
          type="button"
          onClick={handleAdd}
          disabled={!draft.trim()}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-indigo-50 hover:bg-indigo-100 disabled:opacity-50 border border-indigo-200 text-brand-indigo text-xs font-bold transition cursor-pointer shrink-0"
        >
          <Plus className="w-3.5 h-3.5" />
          {addLabel}
        </button>
      </div>

      {items.length === 0 ? (
        <p className="text-[11px] text-brand-muted">{emptyHint}</p>
      ) : (
        <ul className="space-y-1.5">
          {items.map((item, idx) => (
            <li
              key={`${idx}-${item.slice(0, 16)}`}
              className="flex items-start justify-between gap-2 px-3 py-2 rounded-xl bg-slate-50/90 border border-slate-200/80 text-xs text-brand-slate"
            >
              {editingIdx === idx ? (
                <div className="flex-1 flex items-center gap-1.5">
                  <input
                    autoFocus
                    value={editValue}
                    onChange={(e) => setEditValue(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        handleSaveEdit(idx);
                      } else if (e.key === "Escape") {
                        setEditingIdx(null);
                      }
                    }}
                    className="flex-1 px-2.5 py-1 rounded-lg border border-brand-indigo bg-white text-xs focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => handleSaveEdit(idx)}
                    className="p-1 rounded-lg text-emerald-700 hover:bg-emerald-50 cursor-pointer"
                    aria-label="Save edit"
                  >
                    <Check className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setEditingIdx(null)}
                    className="p-1 rounded-lg text-slate-400 hover:bg-slate-100 cursor-pointer"
                    aria-label="Cancel edit"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              ) : (
                <>
                  <span className="leading-relaxed flex-1">{item}</span>
                  <div className="flex items-center gap-1 shrink-0">
                    <button
                      type="button"
                      onClick={() => {
                        setEditingIdx(idx);
                        setEditValue(item);
                      }}
                      className="p-1 rounded-lg text-slate-400 hover:text-brand-indigo hover:bg-indigo-50 cursor-pointer"
                      aria-label="Edit item"
                    >
                      <Pencil className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => onChange(items.filter((_, i) => i !== idx))}
                      className="p-1 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 cursor-pointer"
                      aria-label="Delete item"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
