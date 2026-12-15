import { useState } from "react";
import type { FormEvent } from "react";
import { Star } from "lucide-react";

import { Button } from "@/components/ui/button";
import { FormError } from "@/features/accounts/FormField";
import { cn } from "@/lib/utils";
import { useToast } from "@/shared/ui/toaster";

import { bookingsApi } from "./api";
import type { Booking, BookingReview } from "./api";
import { describeRepairError } from "./errors";
import { Card, formatDateTime, TextAreaField } from "./ui";

const LABELS = ["Poor", "Fair", "Good", "Very good", "Excellent"] as const;

/** Stars as text too, so the rating is never conveyed by colour alone. */
export function Stars({ rating }: { rating: number }) {
  return (
    <span className="inline-flex items-center gap-0.5" aria-label={`${rating} out of 5 stars`} role="img">
      {[1, 2, 3, 4, 5].map((n) => (
        <Star
          key={n}
          aria-hidden="true"
          className={cn("size-5", n <= rating ? "fill-amber-400 text-amber-500" : "text-slate-300")}
        />
      ))}
    </span>
  );
}

function ShownReview({ review, title }: { review: BookingReview; title: string }) {
  return (
    <Card title={title}>
      <p className="flex flex-wrap items-center gap-2">
        <Stars rating={review.rating} />
        <span className="font-medium">{LABELS[review.rating - 1]}</span>
        <span className="text-sm text-slate-500">· {formatDateTime(review.created_at)}</span>
      </p>
      {review.comment ? <p className="mt-2 whitespace-pre-line">{review.comment}</p> : null}
      {review.hidden ? (
        <p className="mt-3 text-sm text-slate-600">
          An admin hid this review: it is not shown on the garage page or counted in its rating.
        </p>
      ) : null}
    </Card>
  );
}

/** The customer's review: a form once the repair is completed, then the review itself. */
export function CustomerReview({ booking, onChange }: { booking: Booking; onChange: (b: Booking) => void }) {
  const toast = useToast();
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (booking.review) return <ShownReview review={booking.review} title="Your review" />;
  if (booking.status !== "COMPLETED") return null;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (rating < 1 || pending) return;
    setPending(true);
    setError(null);
    try {
      onChange(await bookingsApi.review(booking.id, rating, comment.trim() || null));
      toast({ title: "Thank you for your review" });
    } catch (err) {
      setError(describeRepairError(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <Card title={`How was ${booking.garage?.name ?? "the garage"}?`} tone="attention">
      <form onSubmit={(e) => void submit(e)} className="grid gap-4" noValidate>
        <fieldset>
          <legend className="mb-2 text-sm font-medium">Your rating</legend>
          <div className="flex flex-wrap gap-2">
            {LABELS.map((label, i) => {
              const value = i + 1;
              return (
                <label
                  key={label}
                  className={cn(
                    "flex cursor-pointer items-center gap-1.5 rounded-lg border px-3 py-2 text-sm has-[:focus-visible]:ring-3 has-[:focus-visible]:ring-ring/50",
                    rating === value ? "border-amber-400 bg-amber-50" : "border-slate-200",
                  )}
                >
                  <input
                    type="radio"
                    name="rating"
                    value={value}
                    className="sr-only"
                    checked={rating === value}
                    onChange={() => setRating(value)}
                  />
                  <span aria-hidden="true">{"★".repeat(value)}</span>
                  {label}
                </label>
              );
            })}
          </div>
        </fieldset>
        <TextAreaField
          label="Comment (optional)"
          hint="Shown publicly on the garage's profile with your first name and initial."
          rows={3}
          maxLength={2000}
          value={comment}
          onChange={(e) => setComment(e.target.value)}
        />
        <p className="text-sm text-slate-600">You can review each repair once, and reviews cannot be edited.</p>
        <FormError message={error} />
        <div>
          <Button type="submit" disabled={rating < 1 || pending}>
            {pending ? "Sending…" : "Post review"}
          </Button>
        </div>
      </form>
    </Card>
  );
}

/** Garage and admin view: the customer's review, if any. */
export function ReceivedReview({ booking }: { booking: Booking }) {
  return booking.review ? <ShownReview review={booking.review} title="Customer review" /> : null;
}
