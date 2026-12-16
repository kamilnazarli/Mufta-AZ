import { useState } from "react";
import type { ComponentType, FormEvent, ReactNode, SVGProps } from "react";
import {
  ArrowRight,
  Camera,
  CircleCheck,
  ClipboardList,
  MapPin,
  Receipt,
  Search,
  ShieldCheck,
  Wrench,
} from "lucide-react";
import { Link, useNavigate } from "react-router";
import { useTranslation } from "react-i18next";

import { N_ } from "@/i18n";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

import { HeroIllustration } from "./HeroIllustration";
import { SAMPLE_QUOTES } from "./sampleQuotes";

type Icon = ComponentType<SVGProps<SVGSVGElement>>;

const BENEFITS: readonly { title: string; body: string; icon: Icon }[] = [
  {
    title: N_("Find a suitable garage"),
    body: N_("See garages that handle your kind of repair, close to where you are."),
    icon: MapPin,
  },
  {
    title: N_("Compare the real cost"),
    body: N_("Every quote breaks down labor, parts and diagnostic charges, with a total and an estimated duration."),
    icon: Receipt,
  },
  {
    title: N_("No surprise charges"),
    body: N_("If the garage finds extra work, it has to ask you first. Nothing extra starts until you approve it."),
    icon: ShieldCheck,
  },
  {
    title: N_("Follow the repair"),
    body: N_("Status updates and progress photos from the garage, kept in one place instead of scattered phone chats."),
    icon: Camera,
  },
];

const STEPS: readonly { title: string; body: string }[] = [
  { title: N_("Requested"), body: N_("Describe your car and the issue. Add photos if you like.") },
  { title: N_("Quoted"), body: N_("Relevant garages send itemized quotes.") },
  { title: N_("Booked"), body: N_("Accept the quote that suits you and confirm the booking.") },
  { title: N_("In Repair"), body: N_("Follow status updates and progress photos.") },
  { title: N_("Completed"), body: N_("Pick up your car and review the garage.") },
];

const GARAGE_POINTS: readonly { text: string; icon: Icon }[] = [
  { text: N_("See repair requests that match your services and area."), icon: ClipboardList },
  { text: N_("Send itemized quotes with your own prices and timing."), icon: Receipt },
  { text: N_("Manage bookings and move each repair through clear statuses."), icon: Wrench },
  { text: N_("Upload progress photos so customers can see the work."), icon: Camera },
];

/** The home page. Header, navigation and footer come from the app shell. */
export function LandingPage() {
  return (
    <>
      <Hero />
      <WhySection />
      <HowItWorksSection />
      <CompareSection />
      <GaragesSection />
    </>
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
  const { t } = useTranslation();
  return (
    <section className="relative overflow-hidden bg-navy-950 text-white">
      <div className="mx-auto grid max-w-6xl items-center gap-12 px-5 pt-14 pb-20 md:grid-cols-[1fr_1.05fr] md:pt-20 md:pb-28">
        <div>
          <Eyebrow className="text-sky-400">{t("Car repair marketplace · Baku")}</Eyebrow>
          <h1 className="mt-4 text-4xl leading-[1.08] font-bold tracking-tight text-balance md:text-5xl lg:text-[3.4rem]">
            {t("Compare itemized repair quotes before you book a garage.")}
          </h1>
          <p className="mt-5 max-w-xl text-lg leading-relaxed text-slate-300">
            {t("Describe what's wrong with your car, get itemized quotes from independent garages, and follow the repair with photo updates. No more calling around for vague estimates.")}
          </p>
          <HeroSearch />
          <div className="mt-5 flex flex-wrap gap-x-6 gap-y-2 text-sm">
            <Link to="/garages" className="font-medium text-sky-300 hover:text-sky-200">
              {t("Browse all garages")}
              <ArrowRight className="ml-1 inline size-4" aria-hidden="true" />
            </Link>
            <a href="#how-it-works" className="text-slate-300 hover:text-white">
              {t("See how it works")}
            </a>
            <a href="#compare" className="text-slate-300 hover:text-white">
              {t("View a sample quote")}
            </a>
          </div>
        </div>

        <HeroVisual />
      </div>
    </section>
  );
}

/** Garage name search; opens the Garages page with the search filled in. */
function HeroSearch() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [query, setQuery] = useState("");

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const q = query.trim();
    void navigate(q ? `/garages?${new URLSearchParams({ q }).toString()}` : "/garages");
  }

  return (
    <form
      role="search"
      aria-label={t("Find a garage")}
      onSubmit={handleSubmit}
      className="mt-8 flex max-w-xl flex-col gap-2 rounded-2xl bg-white/5 p-2 ring-1 ring-white/10 sm:flex-row"
    >
      <label htmlFor="hero-garage-search" className="sr-only">
        {t("Garage name")}
      </label>
      <div className="relative flex-1">
        <Search
          className="pointer-events-none absolute top-1/2 left-3 size-4.5 -translate-y-1/2 text-slate-400"
          aria-hidden="true"
        />
        <Input
          id="hero-garage-search"
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder={t("Search garages by name")}
          maxLength={100}
          className="h-11 border-0 bg-white pl-10 text-base text-slate-900 placeholder:text-slate-400"
        />
      </div>
      <Button
        type="submit"
        size="lg"
        className="h-11 bg-sky-400 px-5 text-base text-navy-950 hover:bg-sky-300"
      >
        {t("Find a garage")}
      </Button>
    </form>
  );
}

/** Illustration plus example status cards; decorative, so hidden from screen readers. */
function HeroVisual() {
  const { t } = useTranslation();
  return (
    <div aria-hidden="true" className="relative">
      <div className="rounded-3xl border border-white/10 bg-navy-900 p-4 shadow-2xl shadow-sky-950/50">
        <HeroIllustration />
      </div>

      <div className="absolute -bottom-8 -left-3 w-56 rounded-2xl border border-white/10 bg-navy-800/95 p-4 shadow-xl backdrop-blur sm:-left-6 sm:w-64">
        <p className="text-[0.7rem] font-semibold tracking-[0.12em] text-slate-400 uppercase">
          {t("Quote · Garage B")}
        </p>
        <div className="mt-1 flex items-center justify-between">
          <p className="text-3xl font-bold">{t("160 AZN")}</p>
          <CircleCheck className="size-7 fill-emerald-500 text-navy-800" />
        </div>
        <p className="mt-1 text-xs text-slate-400">{t("Labor 50 · Parts 110 · Diag 0")}</p>
      </div>

      <div className="absolute -right-2 -bottom-10 hidden w-60 items-center gap-3 rounded-2xl border border-white/10 bg-navy-800/95 p-4 shadow-xl backdrop-blur sm:flex sm:-right-5">
        <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-sky-400 text-navy-950">
          <Camera className="size-5" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-[0.7rem] font-semibold tracking-[0.12em] text-slate-400 uppercase">
            {t("In repair")}
          </p>
          <p className="font-semibold">{t("Photo-verified")}</p>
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
  const { t } = useTranslation();
  return (
    <section id="why" className="scroll-mt-16 py-20 md:py-28">
      <div className="mx-auto max-w-6xl px-5">
        <SectionHeading
          eyebrow={t("Why Mufta.az")}
          title={t("Car repair without the guesswork")}
          intro={t("Finding a reliable mechanic and understanding what you will pay shouldn't take a dozen phone calls.")}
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
                  {t(benefit.title)}
                  <benefit.icon className="size-4 text-sky-600" aria-hidden="true" />
                </h3>
                <p className="mt-1.5 leading-relaxed text-slate-600">{t(benefit.body)}</p>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

function HowItWorksSection() {
  const { t } = useTranslation();
  return (
    <section id="how-it-works" className="scroll-mt-16 bg-slate-50 py-20 md:py-28">
      <div className="mx-auto max-w-6xl px-5">
        <SectionHeading
          eyebrow={t("How it works")}
          title={t("One request connects you with relevant garages")}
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
                  {t("Step {{number}}", { number: index + 1 })}
                </p>
                <h3
                  className={cn(
                    "mt-2 text-lg font-semibold",
                    last ? "text-emerald-900" : "text-slate-900",
                  )}
                >
                  {t(step.title)}
                </h3>
                <p className={cn("mt-1 text-sm leading-relaxed", last ? "text-emerald-800" : "text-slate-600")}>
                  {t(step.body)}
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
  const { t } = useTranslation();
  return (
    <section id="compare" className="scroll-mt-16 py-20 md:py-28">
      <div className="mx-auto max-w-6xl px-5">
        <SectionHeading
          eyebrow={t("Comparable offers")}
          title={t("See exactly what you're paying for")}
          intro={t("Garages quote the same repair line by line, so you can compare labor, parts, diagnostics and timing side by side.")}
        />

        <div className="mt-12 overflow-hidden rounded-2xl border border-slate-200">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-5 py-4">
            <p id="sample-quotes-title" className="font-semibold">
              {t("Example offers for the same repair (AZN)")}
            </p>
            <span className="rounded-full bg-slate-200 px-2.5 py-0.5 text-xs font-medium text-slate-700">
              {t("Illustrative example")}
            </span>
          </div>
          <div className="overflow-x-auto">
            <table aria-labelledby="sample-quotes-title" className="w-full min-w-[640px] text-left text-sm">
              <thead className="bg-slate-50 text-slate-700">
                <tr className="border-b border-slate-200">
                  <th scope="col" className="px-5 py-3 font-semibold">{t("Garage")}</th>
                  <th scope="col" className="px-5 py-3 text-right font-semibold">{t("Labor")}</th>
                  <th scope="col" className="px-5 py-3 text-right font-semibold">{t("Parts")}</th>
                  <th scope="col" className="px-5 py-3 text-right font-semibold">{t("Diagnostic")}</th>
                  <th scope="col" className="px-5 py-3 text-right font-semibold">{t("Total")}</th>
                  <th scope="col" className="px-5 py-3 font-semibold">{t("Estimated duration")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {SAMPLE_QUOTES.map((quote) => (
                  <tr key={quote.garage} className={quote.lowestTotal ? "bg-emerald-50/60" : undefined}>
                    <th scope="row" className="px-5 py-4 font-semibold">{t(quote.garage)}</th>
                    <td className="px-5 py-4 text-right tabular-nums text-slate-600">{quote.labor}</td>
                    <td className="px-5 py-4 text-right tabular-nums text-slate-600">{quote.parts}</td>
                    <td className="px-5 py-4 text-right tabular-nums text-slate-600">{quote.diagnostic}</td>
                    <td className="px-5 py-4 text-right tabular-nums">
                      <span className={cn("font-bold", quote.lowestTotal && "text-emerald-700")}>
                        {quote.total}
                      </span>
                      {quote.lowestTotal ? (
                        <span className="ml-2 rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-800">
                          {t("Lowest")}
                        </span>
                      ) : null}
                    </td>
                    <td className="px-5 py-4 text-slate-600">{t("{{count}} hours", { count: quote.duration })}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="mt-6 flex gap-3 rounded-xl border-l-4 border-sky-600 bg-slate-50 px-5 py-4">
          <ShieldCheck className="mt-0.5 size-5 shrink-0 text-sky-700" aria-hidden="true" />
          <p className="text-slate-700">
            <span className="font-semibold text-slate-900">{t("Your approval comes first.")}</span> {t("If a garage finds extra work, it sends you the itemized cost and waits for your decision before it begins.")}
          </p>
        </div>
      </div>
    </section>
  );
}

function GaragesSection() {
  const { t } = useTranslation();
  return (
    <section id="garages" className="scroll-mt-16 bg-navy-950 py-20 text-white md:py-28">
      <div className="mx-auto grid max-w-6xl gap-12 px-5 md:grid-cols-2 md:items-center">
        <div>
          <Eyebrow className="text-sky-400">{t("For garages")}</Eyebrow>
          <h2 className="mt-3 text-3xl font-bold tracking-tight text-balance md:text-4xl">
            {t("Relevant requests and structured bookings")}
          </h2>
          <p className="mt-4 text-lg leading-relaxed text-slate-300">
            {t("Mufta.az sends independent garages repair requests that fit their specialization, and gives them simple tools to quote, schedule and show their work.")}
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
              <p className="pt-2 text-slate-200">{t(point.text)}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
