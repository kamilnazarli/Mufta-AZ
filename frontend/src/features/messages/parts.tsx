import { Wrench } from "lucide-react";

import { cn } from "@/lib/utils";

import type { Conversation } from "./api";
import { avatarColor, initials } from "./chatFormat";

/** A round avatar with initials; garages carry a small wrench badge. */
export function Avatar({ name, kind, size = "md" }: { name: string; kind: Conversation["counterpart"]["kind"]; size?: "sm" | "md" }) {
  return (
    <span aria-hidden="true" className="relative shrink-0">
      <span
        className={cn(
          "flex items-center justify-center rounded-full font-semibold",
          size === "md" ? "size-11 text-sm" : "size-9 text-xs",
          avatarColor(name),
        )}
      >
        {initials(name)}
      </span>
      {kind === "GARAGE" ? (
        <span className="absolute -right-0.5 -bottom-0.5 flex size-4.5 items-center justify-center rounded-full border-2 border-white bg-navy-950 text-white">
          <Wrench className="size-2.5" />
        </span>
      ) : null}
    </span>
  );
}
