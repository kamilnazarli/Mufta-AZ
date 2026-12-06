import type { ComponentType, ReactNode, SVGProps } from "react";
import {
  ArrowRight,
  Camera,
  CircleCheck,
  ClipboardList,
  MapPin,
  Receipt,
  ShieldCheck,
  Wrench,
} from "lucide-react";

import { ApiStatus } from "@/app/ApiStatus";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { HeroIllustration } from "./HeroIllustration";
import { SAMPLE_QUOTES } from "./sampleQuotes";

type Icon = ComponentType<SVGProps<SVGSVGElement>>;

const NAV_LINKS = [
  { href: "#why", label: "Why Mufta.az" },
  { href: "#how-it-works", label: "How it works" },
  { href: "#compare", label: "Compare quotes" },
  { href: "#garages", label: "For garages" },
] as const;

const BENEFITS: readonly { title: string; body: string; icon: Icon }[] = [
  {
    title: "Find a suitable garage",
    body: "See garages that handle your kind of repair, close to where you are.",
    icon: MapPin,
  },
  {
    title: "Compare the real cost",
    body: "Every quote breaks down labor, parts and diagnostic charges, with a total and an estimated duration.",
    icon: Receipt,
  },
  {
    title: "No surprise charges",
    body: "If the garage finds extra work, it has to ask you first. Nothing extra starts until you approve it.",
    icon: ShieldCheck,
  },
  {
    title: "Follow the repair",
    body: "Status updates and progress photos from the garage, kept in one place instead of scattered phone chats.",
    icon: Camera,
  },
];

const STEPS: readonly { title: string; body: string }[] = [
  { title: "Requested", body: "Describe your car and the issue. Add photos if you like." },
  { title: "Quoted", body: "Relevant garages send itemized quotes." },
  { title: "Booked", body: "Accept the quote that suits you and confirm the booking." },
  { title: "In Repair", body: "Follow status updates and progress photos." },
  { title: "Completed", body: "Pick up your car and review the garage." },
];

const GARAGE_POINTS: readonly { text: string; icon: Icon }[] = [
  { text: "See repair requests that match your services and area.", icon: ClipboardList },
  { text: "Send itemized quotes with your own prices and timing.", icon: Receipt },
  { text: "Manage bookings and move each repair through clear statuses.", icon: Wrench },
  { text: "Upload progress photos so customers can see the work.", icon: Camera },
];

export function LandingPage() {
  return (
    // Copy is English until i18n is approved; without lang="en" the document's
    // lang="az" makes CSS uppercase render "i" as the Azerbaijani dotted "İ".
    <div lang="en" className="min-h-screen bg-white text-slate-900">
      <a
        href="#main"
        className="sr-only z-50 rounded-md bg-white px-3 py-2 text-sm font-medium text-slate-900 focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
      >
        Skip to content
      </a>

      <SiteHeader />

      <main id="main">
        <Hero />
        <WhySection />
        <HowItWorksSection />
        <CompareSection />
        <GaragesSection />
      </main>

      <SiteFooter />
    </div>
  );
}

function Logo({ inverted = false }: { inverted?: boolean }) {
  return (
    <a href="#top" className="inline-flex items-center gap-2 rounded-md">
      <span className="grid size-8 place-items-center rounded-lg bg-sky-500 text-navy-950">
        <Wrench className="size-4.5" aria-hidden="true" />
      </span>
      <span
        className={cn("text-lg font-bold tracking-tight", inverted ? "text-white" : "text-slate-900")}
      >
        Mufta<span className="text-sky-400">.az</span>
      </span>
    </a>
  );
}

function SiteHeader() {
  return (
    <header id="top" className="sticky top-0 z-40 border-b border-white/10 bg-navy-950/90 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-6 px-5">
        <Logo inverted />
        <nav aria-label="Main" className="hidden md:block">
          <ul className="flex items-center gap-7 text-sm text-slate-300">
            {NAV_LINKS.map((link) => (
              <li key={link.href}>
                <a href={link.href} className="rounded-sm transition-colors hover:text-white">
                  {link.label}
                </a>
              </li>
            ))}
          </ul>
        </nav>
        <AccountButtons />
      </div>
    </header>
  );
}

/** Accounts are not built yet, so these are shown but disabled. */
function AccountButtons() {
  return (
    <div className="flex items-center gap-2" title="Accounts are coming soon">
      <Button
        variant="ghost"
        size="lg"
        disabled
        className="text-slate-200 hover:bg-white/10 hover:text-white"
      >
        Log in
      </Button>
      <Button size="lg" disabled className="bg-sky-400 px-3.5 text-navy-950 hover:bg-sky-300">
        Sign up
      </Button>
      <span className="sr-only">Accounts are coming soon.</span>
    </div>
  );
}

function Eyebrow({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <p className={cn("text-xs font-semibold tracking-[0.14em] text-sky-700 uppercase", className)}>
      {children}
    </p>
  );
}

function Hero() {
  return (
    <section className="relative overflow-hidden bg-navy-950 text-white">
      <div className="mx-auto grid max-w-6xl items-center gap-12 px-5 pt-14 pb-20 md:grid-cols-[1fr_1.05fr] md:pt-20 md:pb-28">
        <div>
          <Eyebrow className="text-sky-400">Car repair marketplace · Baku</Eyebrow>
          <h1 className="mt-4 text-4xl leading-[1.08] font-bold tracking-tight text-balance md:text-5xl lg:text-[3.4rem]">
            Compare itemized repair quotes before you book a garage.
          </h1>
          <p className="mt-5 max-w-xl text-lg leading-relaxed text-slate-300">
            Describe what&apos;s wrong with your car, get itemized quotes from independent garages,
            and follow the repair with photo updates. No more calling around for vague estimates.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Button
              asChild
              size="lg"
              className="h-11 bg-sky-400 px-5 text-base text-navy-950 hover:bg-sky-300"
            >
              <a href="#how-it-works">
                See how it works
                <ArrowRight data-icon="inline-end" aria-hidden="true" />
              </a>
            </Button>
            <Button
              asChild
              size="lg"
              variant="outline"
              className="h-11 border-white/20 bg-transparent px-5 text-base text-white hover:bg-white/10 hover:text-white"
            >
              <a href="#compare">View a sample quote</a>
            </Button>
          </div>
        </div>

        <HeroVisual />
      </div>
    </section>
  );
}

/** Illustration plus example status cards; decorative, so hidden from screen readers. */
function HeroVisual() {
  return (
    <div aria-hidden="true" className="relative">
      <div className="rounded-3xl border border-white/10 bg-navy-900 p-4 shadow-2xl shadow-sky-950/50">
        <HeroIllustration />
      </div>

      <div className="absolute -bottom-8 -left-3 w-56 rounded-2xl border border-white/10 bg-navy-800/95 p-4 shadow-xl backdrop-blur sm:-left-6 sm:w-64">
        <p className="text-[0.7rem] font-semibold tracking-[0.12em] text-slate-400 uppercase">
          Quote · Garage B
        </p>
        <div className="mt-1 flex items-center justify-between">
          <p className="text-3xl font-bold">160 AZN</p>
          <CircleCheck className="size-7 fill-emerald-500 text-navy-800" />
        </div>
        <p className="mt-1 text-xs text-slate-400">Labor 50 · Parts 110 · Diag 0</p>
      </div>

      <div className="absolute -right-2 -bottom-10 hidden w-60 items-center gap-3 rounded-2xl border border-white/10 bg-navy-800/95 p-4 shadow-xl backdrop-blur sm:flex sm:-right-5">
        <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-sky-400 text-navy-950">
          <Camera className="size-5" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-[0.7rem] font-semibold tracking-[0.12em] text-slate-400 uppercase">
            In repair
          </p>
          <p className="font-semibold">Photo-verified</p>
          <div className="mt-2 h-1.5 rounded-full bg-navy-700">
            <div className="h-full w-3/5 rounded-full bg-sky-400" />
          </div>
        </div>
      </div>
    </div>
  );
}

function SectionHeading({
  eyebrow,
  title,
  intro,
}: {
  eyebrow: string;
  title: string;
  intro?: string;
}) {
  return (
    <div className="max-w-2xl">
      <Eyebrow>{eyebrow}</Eyebrow>
      <h2 className="mt-3 text-3xl font-bold tracking-tight text-balance md:text-4xl">{title}</h2>
      {intro ? <p className="mt-4 text-lg leading-relaxed text-slate-600">{intro}</p> : null}
    </div>
  );
}

function WhySection() {
  return (
    <section id="why" className="scroll-mt-16 py-20 md:py-28">
      <div className="mx-auto max-w-6xl px-5">
        <SectionHeading
          eyebrow="Why Mufta.az"
          title="Car repair without the guesswork"
          intro="Finding a reliable mechanic and understanding what you will pay shouldn't take a dozen phone calls."
        />
        <ul className="mt-12 grid gap-5 sm:grid-cols-2">
          {BENEFITS.map((benefit, index) => (
            <li
              key={benefit.title}
              className="flex gap-4 rounded-2xl border border-slate-200 bg-slate-50 p-6"
            >
              <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-sky-100 font-mono text-sm font-semibold text-sky-700">
                {String(index + 1).padStart(2, "0")}
              </span>
              <div>
                <h3 className="flex items-center gap-2 text-lg font-semibold">
                  {benefit.title}
                  <benefit.icon className="size-4 text-sky-600" aria-hidden="true" />
                </h3>
                <p className="mt-1.5 leading-relaxed text-slate-600">{benefit.body}</p>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

function HowItWorksSection() {
  return (
    <section id="how-it-works" className="scroll-mt-16 bg-slate-50 py-20 md:py-28">
      <div className="mx-auto max-w-6xl px-5">
        <SectionHeading
          eyebrow="How it works"
          title="One request connects you with relevant garages"
        />
        <ol className="mt-12 grid gap-4 md:grid-cols-5">
          {STEPS.map((step, index) => {
            const last = index === STEPS.length - 1;
            return (
              <li
                key={step.title}
                className={cn(
                  "relative rounded-2xl border p-5",
                  last ? "border-emerald-200 bg-emerald-50" : "border-slate-200 bg-white",
                )}
              >
                <p
                  className={cn(
                    "text-xs font-semibold tracking-[0.12em] uppercase",
                    last ? "text-emerald-700" : "text-sky-700",
                  )}
                >
                  Step {index + 1}
                </p>
                <h3
                  className={cn(
                    "mt-2 text-lg font-semibold",
                    last ? "text-emerald-900" : "text-slate-900",
                  )}
                >
                  {step.title}
                </h3>
                <p className={cn("mt-1 text-sm leading-relaxed", last ? "text-emerald-800" : "text-slate-600")}>
                  {step.body}
                </p>
                {last ? null : (
                  <ArrowRight
                    className="absolute top-1/2 -right-3.5 hidden size-4 -translate-y-1/2 text-slate-400 md:block"
                    aria-hidden="true"
                  />
                )}
              </li>
            );
          })}
        </ol>
      </div>
    </section>
  );
}

function CompareSection() {
  return (
    <section id="compare" className="scroll-mt-16 py-20 md:py-28">
      <div className="mx-auto max-w-6xl px-5">
        <SectionHeading
          eyebrow="Comparable offers"
          title="See exactly what you're paying for"
          intro="Garages quote the same repair line by line, so you can compare labor, parts, diagnostics and timing side by side."
        />

        <div className="mt-12 overflow-hidden rounded-2xl border border-slate-200">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-5 py-4">
            <p id="sample-quotes-title" className="font-semibold">
              Example offers for the same repair (AZN)
            </p>
            <span className="rounded-full bg-slate-200 px-2.5 py-0.5 text-xs font-medium text-slate-700">
              Illustrative example
            </span>
          </div>
          <div className="overflow-x-auto">
            <table aria-labelledby="sample-quotes-title" className="w-full min-w-[640px] text-left text-sm">
              <thead className="bg-slate-50 text-slate-700">
                <tr className="border-b border-slate-200">
                  <th scope="col" className="px-5 py-3 font-semibold">Garage</th>
                  <th scope="col" className="px-5 py-3 text-right font-semibold">Labor</th>
                  <th scope="col" className="px-5 py-3 text-right font-semibold">Parts</th>
                  <th scope="col" className="px-5 py-3 text-right font-semibold">Diagnostic</th>
                  <th scope="col" className="px-5 py-3 text-right font-semibold">Total</th>
                  <th scope="col" className="px-5 py-3 font-semibold">Estimated duration</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {SAMPLE_QUOTES.map((quote) => (
                  <tr key={quote.garage} className={quote.lowestTotal ? "bg-emerald-50/60" : undefined}>
                    <th scope="row" className="px-5 py-4 font-semibold">{quote.garage}</th>
                    <td className="px-5 py-4 text-right tabular-nums text-slate-600">{quote.labor}</td>
                    <td className="px-5 py-4 text-right tabular-nums text-slate-600">{quote.parts}</td>
                    <td className="px-5 py-4 text-right tabular-nums text-slate-600">{quote.diagnostic}</td>
                    <td className="px-5 py-4 text-right tabular-nums">
                      <span className={cn("font-bold", quote.lowestTotal && "text-emerald-700")}>
                        {quote.total}
                      </span>
                      {quote.lowestTotal ? (
                        <span className="ml-2 rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-800">
                          Lowest
                        </span>
                      ) : null}
                    </td>
                    <td className="px-5 py-4 text-slate-600">{quote.duration}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="mt-6 flex gap-3 rounded-xl border-l-4 border-sky-600 bg-slate-50 px-5 py-4">
          <ShieldCheck className="mt-0.5 size-5 shrink-0 text-sky-700" aria-hidden="true" />
          <p className="text-slate-700">
            <span className="font-semibold text-slate-900">Your approval comes first.</span> If a
            garage finds extra work, it sends you the itemized cost and waits for your decision
            before it begins.
          </p>
        </div>
      </div>
    </section>
  );
}

function GaragesSection() {
  return (
    <section id="garages" className="scroll-mt-16 bg-navy-950 py-20 text-white md:py-28">
      <div className="mx-auto grid max-w-6xl gap-12 px-5 md:grid-cols-2 md:items-center">
        <div>
          <Eyebrow className="text-sky-400">For garages</Eyebrow>
          <h2 className="mt-3 text-3xl font-bold tracking-tight text-balance md:text-4xl">
            Relevant requests and structured bookings
          </h2>
          <p className="mt-4 text-lg leading-relaxed text-slate-300">
            Mufta.az sends independent garages repair requests that fit their specialization, and
            gives them simple tools to quote, schedule and show their work.
          </p>
        </div>
        <ul className="grid gap-3">
          {GARAGE_POINTS.map((point) => (
            <li
              key={point.text}
              className="flex items-start gap-4 rounded-2xl border border-white/10 bg-navy-900 p-5"
            >
              <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-sky-400/15 text-sky-400">
                <point.icon className="size-5" aria-hidden="true" />
              </span>
              <p className="pt-2 text-slate-200">{point.text}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

function SiteFooter() {
  return (
    <footer className="border-t border-white/10 bg-navy-950 text-slate-400">
      <div className="mx-auto flex max-w-6xl flex-col gap-6 px-5 py-10 md:flex-row md:items-center md:justify-between">
        <div>
          <Logo inverted />
          <p className="mt-3 text-sm">Car repair quotes from independent garages in Baku.</p>
        </div>
        <div className="flex flex-col gap-2 text-sm md:items-end">
          <p>© {new Date().getFullYear()} Mufta.az</p>
          <ApiStatus />
        </div>
      </div>
    </footer>
  );
}
