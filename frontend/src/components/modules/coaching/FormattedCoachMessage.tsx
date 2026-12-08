/** Shared safe Markdown-to-JSX renderer for Job360 Coach messages. */
import React from "react";
import Link from "next/link";

const TABLE_SEP_RE = /^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?$/;
const ALLOWED_INTERNAL_ROUTES = new Set([
  "/resumes",
  "/customizer",
  "/explore",
  "/tracker",
  "/interview",
  "/assessments",
  "/agent",
  "/coaching",
  "/billing",
]);

function resolveInternalRoute(href: string): string | null {
  let clean = href.trim();
  if (/^https?:\/\//i.test(clean)) {
    try {
      const parsed = new URL(clean);
      const isLocalOrigin =
        parsed.hostname === "localhost" || parsed.hostname === "127.0.0.1";
      const isSameOrigin =
        typeof window !== "undefined" && parsed.origin === window.location.origin;
      if (!isLocalOrigin && !isSameOrigin) return null;
      clean = `${parsed.pathname}${parsed.search}${parsed.hash}`;
    } catch {
      return null;
    }
  }
  if (!clean.startsWith("/") || clean.startsWith("//")) return null;
  const basePath = clean.split(/[?#]/)[0];
  return ALLOWED_INTERNAL_ROUTES.has(basePath) ? clean : null;
}

function splitTableRow(line: string): string[] {
  let trimmed = line.trim();
  if (trimmed.startsWith("|")) trimmed = trimmed.slice(1);
  if (trimmed.endsWith("|") && !trimmed.endsWith("\\|")) trimmed = trimmed.slice(0, -1);
  const sentinel = "\u0000PIPE\u0000";
  return trimmed
    .replace(/\\\|/g, sentinel)
    .split("|")
    .map((cell) => cell.replaceAll(sentinel, "|").trim());
}

function isTableStart(lines: string[], index: number): boolean {
  if (index + 1 >= lines.length) return false;
  const header = lines[index].trim();
  const separator = lines[index + 1].trim();
  return header.includes("|") && TABLE_SEP_RE.test(separator);
}

function renderInlineSegment(segment: string, segIdx: number): React.ReactNode[] {
  const tokens = segment.split(/(\[[^\]]+\]\([^)]+\)|\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g);
  const nodes: React.ReactNode[] = [];

  tokens.forEach((part, idx) => {
    const key = `${segIdx}-${idx}`;
    if (part.startsWith("[") && part.includes("](") && part.endsWith(")")) {
      const m = part.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
      if (m) {
        const label = m[1];
        const internalHref = resolveInternalRoute(m[2]);
        if (internalHref) {
          nodes.push(
            <Link
              key={key}
              href={internalHref}
              className="inline-flex items-center px-2 py-0.5 mx-0.5 rounded-md bg-indigo-50 border border-indigo-200 text-brand-indigo font-semibold hover:bg-indigo-100 hover:text-indigo-700 transition underline-offset-2"
            >
              {label}
            </Link>
          );
        } else {
          nodes.push(<React.Fragment key={key}>{label}</React.Fragment>);
        }
        return;
      }
    }
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      nodes.push(
        <strong key={key} className="font-semibold text-slate-900">
          {renderInlineSegment(part.slice(2, -2), idx)}
        </strong>
      );
    } else if (part.startsWith("*") && part.endsWith("*") && part.length > 2) {
      nodes.push(
        <em key={key} className="italic text-slate-700">
          {renderInlineSegment(part.slice(1, -1), idx)}
        </em>
      );
    } else if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      nodes.push(
        <code
          key={key}
          className="px-1.5 py-0.5 rounded bg-slate-100 text-brand-indigo font-mono text-[12px]"
        >
          {part.slice(1, -1)}
        </code>
      );
    } else if (part) {
      nodes.push(<React.Fragment key={key}>{part}</React.Fragment>);
    }
  });

  return nodes;
}

function renderInlineMarkdown(text: string): React.ReactNode[] {
  const segments = text.split(/<br\s*\/?>/gi);
  const nodes: React.ReactNode[] = [];

  segments.forEach((segment, segIdx) => {
    if (segIdx > 0) {
      nodes.push(<br key={`br-${segIdx}`} />);
    }
    nodes.push(...renderInlineSegment(segment, segIdx));
  });

  return nodes;
}

export function FormattedCoachMessage({ content }: { content: string }) {
  const normalized = (content || "").replace(/\r\n/g, "\n");
  const lines = normalized.split("\n");
  const blocks: React.ReactNode[] = [];

  let i = 0;
  while (i < lines.length) {
    const trimmed = lines[i].trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    // Fenced code block (e.g., email/script template)
    if (trimmed.startsWith("```")) {
      const codeLines: string[] = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        codeLines.push(lines[i]);
        i += 1;
      }
      if (i < lines.length) i += 1;
      blocks.push(
        <pre
          key={`code-${i}`}
          className="bg-slate-900 text-slate-100 rounded-xl p-3 text-xs font-mono overflow-x-auto whitespace-pre-wrap my-1"
        >
          {codeLines.join("\n")}
        </pre>
      );
      continue;
    }

    // Markdown table
    if (isTableStart(lines, i)) {
      const headers = splitTableRow(lines[i]);
      i += 2; // skip header + separator
      const rows: string[][] = [];
      while (i < lines.length) {
        const rowLine = lines[i].trim();
        if (!rowLine || !rowLine.includes("|")) break;
        rows.push(splitTableRow(rowLine));
        i += 1;
      }
      blocks.push(
        <div
          key={`tbl-${i}`}
          className="overflow-x-auto my-1.5 rounded-xl border border-slate-200 bg-white"
        >
          <table className="w-full text-left text-xs border-collapse">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-900">
              <tr>
                {headers.map((h, hIdx) => (
                  <th key={hIdx} className="px-3 py-2 font-semibold align-top">
                    {renderInlineMarkdown(h)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-slate-700">
              {rows.map((row, rIdx) => (
                <tr key={rIdx} className="hover:bg-slate-50/60">
                  {headers.map((_, cIdx) => (
                    <td key={cIdx} className="px-3 py-2 align-top leading-relaxed">
                      {renderInlineMarkdown(row[cIdx] || "")}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    // Blockquote (> ...)
    if (trimmed.startsWith(">")) {
      const quoteLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith(">")) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ""));
        i += 1;
      }
      blocks.push(
        <blockquote
          key={`bq-${i}`}
          className="border-l-2 border-brand-indigo/60 bg-indigo-50/40 pl-3 pr-2 py-1.5 rounded-r-lg text-slate-700 text-xs leading-relaxed"
        >
          {renderInlineMarkdown(quoteLines.join(" "))}
        </blockquote>
      );
      continue;
    }

    // Horizontal rule
    if (/^(-{3,}|\*{3,})$/.test(trimmed)) {
      blocks.push(<hr key={`hr-${i}`} className="border-slate-200 my-1.5" />);
      i += 1;
      continue;
    }

    // Headings (#, ##, ###)
    const headingMatch = trimmed.match(/^(#{1,3})\s+(.+)$/);
    if (headingMatch) {
      blocks.push(
        <p key={`h-${i}`} className="font-bold text-slate-900 text-sm pt-1">
          {renderInlineMarkdown(headingMatch[2])}
        </p>
      );
      i += 1;
      continue;
    }

    // Unordered list (-, *, •)
    if (/^([-*•])\s+/.test(trimmed)) {
      const items: string[] = [];
      while (i < lines.length) {
        const cur = lines[i].trim();
        const m = cur.match(/^([-*•])\s+(.+)$/);
        if (!m) break;
        items.push(m[2]);
        i += 1;
      }
      blocks.push(
        <ul key={`ul-${i}`} className="list-disc pl-5 space-y-1.5">
          {items.map((item, idx) => (
            <li key={idx} className="leading-relaxed">
              {renderInlineMarkdown(item)}
            </li>
          ))}
        </ul>
      );
      continue;
    }

    // Ordered list (1. or 1)) preserving start number and nested sub-bullets
    const olStartMatch = trimmed.match(/^(\d+)[.)]\s+(.+)$/);
    if (olStartMatch) {
      const startNum = Number(olStartMatch[1]) || 1;
      const items: Array<{ text: string; subBullets: string[] }> = [];
      while (i < lines.length) {
        const cur = lines[i].trim();
        const m = cur.match(/^(\d+)[.)]\s+(.+)$/);
        if (!m) break;
        const subBullets: string[] = [];
        i += 1;
        while (i < lines.length) {
          const subCur = lines[i].trim();
          const subMatch = subCur.match(/^([-*•])\s+(.+)$/);
          if (!subMatch) break;
          subBullets.push(subMatch[2]);
          i += 1;
        }
        items.push({ text: m[2], subBullets });
      }
      blocks.push(
        <ol
          key={`ol-${i}`}
          start={startNum}
          className="list-decimal pl-5 space-y-2"
        >
          {items.map((item, idx) => (
            <li key={idx} className="leading-relaxed">
              <span>{renderInlineMarkdown(item.text)}</span>
              {item.subBullets.length > 0 && (
                <ul className="list-disc pl-5 mt-1 space-y-1">
                  {item.subBullets.map((sb, sIdx) => (
                    <li key={sIdx} className="leading-relaxed">
                      {renderInlineMarkdown(sb)}
                    </li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ol>
      );
      continue;
    }

    // Paragraph (group consecutive plain lines)
    const paraLines: string[] = [];
    while (i < lines.length) {
      const cur = lines[i].trim();
      if (
        !cur ||
        cur.startsWith("```") ||
        cur.startsWith(">") ||
        isTableStart(lines, i) ||
        /^(#{1,3})\s+/.test(cur) ||
        /^([-*•])\s+/.test(cur) ||
        /^\d+[.)]\s+/.test(cur) ||
        /^(-{3,}|\*{3,})$/.test(cur)
      ) {
        break;
      }
      paraLines.push(cur);
      i += 1;
    }
    blocks.push(
      <p key={`p-${i}`} className="leading-relaxed">
        {renderInlineMarkdown(paraLines.join(" "))}
      </p>
    );
  }

  return <div className="space-y-2">{blocks}</div>;
}
