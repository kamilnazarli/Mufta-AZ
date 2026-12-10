import type { ComponentType, SVGProps } from "react";
import { ArrowRight } from "lucide-react";
import { Link } from "react-router";

import { Button } from "@/components/ui/button";

type Icon = ComponentType<SVGProps<SVGSVGElement>>;

/**
 * An honest placeholder for a section that is not built yet: it says so,
 * lists what is planned, and offers something that already works.
 */
export function ComingSoonPage({
  icon: PageIcon,
  title,
  intro,
  planned,
}: {
  icon: Icon;
  title: string;
  intro: string;
  planned: readonly string[];
}) {
  return (
    <div className="flex-1 bg-slate-50">
      <div className="mx-auto max-w-3xl px-5 py-14 md:py-20">
        <span className="grid size-12 place-items-center rounded-xl bg-sky-100 text-sky-700">
          <PageIcon className="size-6" aria-hidden="true" />
        </span>
        <h1 className="mt-5 text-3xl font-bold tracking-tight md:text-4xl">{title}</h1>
        <p className="mt-3 text-lg leading-relaxed text-slate-600">{intro}</p>

        <div className="mt-8 rounded-2xl border border-slate-200 bg-white p-6">
          <p className="flex items-center gap-2 font-semibold">
            <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-800">
              Coming in a later release
            </span>
          </p>
          <p className="mt-3 text-slate-600">This section is not available yet. It is planned to include:</p>
          <ul className="mt-3 grid gap-2 text-slate-700">
            {planned.map((item) => (
              <li key={item} className="flex gap-2">
                <span aria-hidden="true" className="mt-2 size-1.5 shrink-0 rounded-full bg-sky-500" />
                {item}
              </li>
            ))}
          </ul>
        </div>

        <Button asChild size="lg" className="mt-8 h-11 px-5 text-base">
          <Link to="/garages">
            Browse garages now
            <ArrowRight data-icon="inline-end" aria-hidden="true" />
          </Link>
        </Button>
      </div>
    </div>
  );
}
