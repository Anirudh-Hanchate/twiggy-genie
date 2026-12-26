"use client";

import { useState } from "react";
import { CheckCircle2, ChevronDown, ChevronRight, Loader2, Wrench, XCircle } from "lucide-react";
import type { ToolExecutionEvent } from "@/lib/types";

export function ToolTimeline({ tools }: { tools: ToolExecutionEvent[] }) {
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  if (!tools.length) return null;

  return (
    <div className="mb-3 space-y-1.5 rounded-xl border border-zinc-200/80 bg-zinc-50/90 p-2.5">
      <div className="flex items-center gap-1.5 px-1 text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
        <Wrench className="h-3 w-3 text-brand-500" />
        MCP Tool Execution ({tools.length})
      </div>

      {tools.map((tool) => {
        const isOpen = !!expanded[tool.id];
        return (
          <div
            key={tool.id}
            className="overflow-hidden rounded-lg border border-zinc-200 bg-white text-xs"
          >
            <button
              type="button"
              onClick={() =>
                setExpanded((prev) => ({ ...prev, [tool.id]: !prev[tool.id] }))
              }
              className="flex w-full items-center justify-between gap-2 px-2.5 py-1.5 text-left transition hover:bg-zinc-50"
            >
              <div className="flex min-w-0 items-center gap-2">
                {tool.status === "running" && (
                  <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-brand-500" />
                )}
                {tool.status === "success" && (
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-600" />
                )}
                {tool.status === "error" && (
                  <XCircle className="h-3.5 w-3.5 shrink-0 text-rose-600" />
                )}
                <code className="truncate font-mono text-[11px] font-semibold text-zinc-800">
                  {tool.name}
                </code>
              </div>

              <div className="flex shrink-0 items-center gap-2 text-[10px] text-zinc-500">
                {tool.duration_ms !== undefined && <span>{tool.duration_ms} ms</span>}
                {isOpen ? (
                  <ChevronDown className="h-3.5 w-3.5" />
                ) : (
                  <ChevronRight className="h-3.5 w-3.5" />
                )}
              </div>
            </button>

            {isOpen && (
              <div className="space-y-2 border-t border-zinc-100 bg-zinc-50/70 p-2.5">
                <div>
                  <p className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-zinc-500">
                    Arguments
                  </p>
                  <pre className="scrollbar-thin max-h-36 overflow-auto rounded bg-zinc-900 p-2 font-mono text-[10px] text-zinc-100">
                    {JSON.stringify(tool.arguments, null, 2)}
                  </pre>
                </div>
                {tool.result !== undefined && (
                  <div>
                    <p className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-zinc-500">
                      Result
                    </p>
                    <pre className="scrollbar-thin max-h-48 overflow-auto rounded bg-zinc-900 p-2 font-mono text-[10px] text-emerald-200">
                      {JSON.stringify(tool.result, null, 2)}
                    </pre>
                  </div>
                )}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
