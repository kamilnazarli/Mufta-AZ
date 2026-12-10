import { Wrench } from "lucide-react";
import { Link } from "react-router";

import { cn } from "@/lib/utils";

export function Logo({ inverted = false }: { inverted?: boolean }) {
  return (
    <Link to="/" className="inline-flex items-center gap-2 rounded-md">
      <span className="grid size-8 place-items-center rounded-lg bg-sky-500 text-navy-950">
        <Wrench className="size-4.5" aria-hidden="true" />
      </span>
      <span
        className={cn("text-lg font-bold tracking-tight", inverted ? "text-white" : "text-slate-900")}
      >
        Mufta<span className="text-sky-400">.az</span>
      </span>
    </Link>
  );
}
