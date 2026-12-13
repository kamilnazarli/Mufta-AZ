import { useState } from "react";
import type { FormEvent } from "react";
import { Car, Pencil, Plus, Trash2 } from "lucide-react";
import { Link, Navigate } from "react-router";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import type { User } from "@/features/accounts/api";
import { FormError, FormField } from "@/features/accounts/FormField";
import { useResource } from "@/shared/api/useResource";
import { useToast } from "@/shared/ui/toaster";

import { vehiclesApi } from "./api";
import type { FuelType, Transmission, Vehicle, VehicleChanges, VehicleInput } from "./api";
import { describeRepairError } from "./errors";
import { Detail, Empty, Loaded, Page, SelectField } from "./ui";

const FUEL: Record<FuelType, string> = {
  PETROL: "Petrol",
  DIESEL: "Diesel",
  HYBRID: "Hybrid",
  ELECTRIC: "Electric",
  LPG: "LPG (gas)",
  OTHER: "Other",
};

const GEARBOX: Record<Transmission, string> = {
  MANUAL: "Manual",
  AUTOMATIC: "Automatic",
  OTHER: "Other",
};

/** Rules mirrored from the backend for quick feedback; the server checks them again. */
const YEAR_MIN = 1950;
const yearMax = () => new Date().getFullYear() + 1;
const VIN = /^[A-HJ-NPR-Z0-9]{17}$/;

/** /cars: the customer's cars. */
export function MyCarsPage({ user }: { user: User }) {
  if (user.role !== "CUSTOMER") return <Navigate to="/" replace />;
  return <CustomerCars />;
}

function CustomerCars() {
  const cars = useResource("my-cars", (signal) => vehiclesApi.list({ signal }));
  const [editing, setEditing] = useState<Vehicle | "new" | null>(null);
  const [removing, setRemoving] = useState<Vehicle | null>(null);

  return (
    <Page
      title="My cars"
      intro="Your cars, ready to pick when you send a repair request."
      back={{ to: "/requests", label: "My Requests" }}
      actions={
        <Button size="lg" className="h-10 px-4" onClick={() => setEditing("new")}>
          <Plus aria-hidden="true" /> Add a car
        </Button>
      }
    >
      <Loaded resource={cars}>
        {(page) =>
          page.items.length === 0 ? (
            <Empty>
              You have not added a car yet.{" "}
              <button type="button" className="text-sky-700 underline" onClick={() => setEditing("new")}>
                Add your first car
              </button>
              .
            </Empty>
          ) : (
            <ul className="grid gap-4 md:grid-cols-2">
              {page.items.map((car) => (
                <li key={car.id}>
                  <CarCard car={car} onEdit={() => setEditing(car)} onRemove={() => setRemoving(car)} />
                </li>
              ))}
            </ul>
          )
        }
      </Loaded>

      {editing !== null ? (
        <CarDialog
          car={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            cars.reload();
          }}
        />
      ) : null}
      {removing ? (
        <RemoveDialog
          car={removing}
          onClose={() => setRemoving(null)}
          onRemoved={() => {
            setRemoving(null);
            cars.reload();
          }}
        />
      ) : null}
    </Page>
  );
}

export function carName(car: Pick<Vehicle, "make" | "model" | "year">): string {
  return `${car.make} ${car.model} (${car.year})`;
}

function CarCard({ car, onEdit, onRemove }: { car: Vehicle; onEdit: () => void; onRemove: () => void }) {
  return (
    <article aria-label={carName(car)} className="rounded-2xl border border-slate-200 bg-white p-5">
      <header className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <span className="grid size-10 place-items-center rounded-xl bg-sky-100 text-sky-700">
            <Car className="size-5" aria-hidden="true" />
          </span>
          <h2 className="font-semibold">{carName(car)}</h2>
        </div>
        <div className="flex gap-1">
          <Button variant="ghost" size="icon" aria-label={`Edit ${carName(car)}`} onClick={onEdit}>
            <Pencil />
          </Button>
          <Button variant="ghost" size="icon" aria-label={`Remove ${carName(car)}`} onClick={onRemove}>
            <Trash2 />
          </Button>
        </div>
      </header>
      <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
        <Detail term="Fuel">{car.fuel_type ? FUEL[car.fuel_type] : "—"}</Detail>
        <Detail term="Gearbox">{car.transmission ? GEARBOX[car.transmission] : "—"}</Detail>
        <Detail term="Plate">{car.plate_number ?? "—"}</Detail>
        <Detail term="VIN">
          <span className="break-all">{car.vin ?? "—"}</span>
        </Detail>
      </dl>
    </article>
  );
}

type Draft = {
  make: string;
  model: string;
  year: string;
  fuel_type: FuelType | "";
  transmission: Transmission | "";
  plate_number: string;
  vin: string;
};

function toDraft(car: Vehicle | null): Draft {
  return {
    make: car?.make ?? "",
    model: car?.model ?? "",
    year: car ? String(car.year) : "",
    fuel_type: car?.fuel_type ?? "",
    transmission: car?.transmission ?? "",
    plate_number: car?.plate_number ?? "",
    vin: car?.vin ?? "",
  };
}

function toInput(d: Draft): VehicleInput {
  return {
    make: d.make.trim(),
    model: d.model.trim(),
    year: Number(d.year),
    fuel_type: d.fuel_type || null,
    transmission: d.transmission || null,
    plate_number: d.plate_number.trim() || null,
    vin: d.vin.trim().toUpperCase() || null,
  };
}

/** Only what changed, so an edit never overwrites fields the user did not touch. */
export function changedFields(before: VehicleInput, after: VehicleInput): VehicleChanges {
  const changes: VehicleChanges = {};
  for (const key of Object.keys(after) as (keyof VehicleInput)[]) {
    if (after[key] !== before[key]) Object.assign(changes, { [key]: after[key] });
  }
  return changes;
}

function problems(d: Draft): Partial<Record<keyof Draft, string>> {
  const found: Partial<Record<keyof Draft, string>> = {};
  if (!d.make.trim()) found.make = "Enter the make, e.g. Toyota.";
  if (!d.model.trim()) found.model = "Enter the model, e.g. Corolla.";
  const year = Number(d.year);
  if (!/^\d{4}$/.test(d.year) || year < YEAR_MIN || year > yearMax()) {
    found.year = `Enter a year between ${YEAR_MIN} and ${yearMax()}.`;
  }
  const vin = d.vin.trim().toUpperCase();
  if (vin && !VIN.test(vin)) found.vin = "A VIN is 17 letters and digits, without I, O or Q.";
  return found;
}

function CarDialog({ car, onClose, onSaved }: { car: Vehicle | null; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const [draft, setDraft] = useState<Draft>(() => toDraft(car));
  const [touched, setTouched] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const issues = problems(draft);
  const shown = touched ? issues : {};
  const set = (change: Partial<Draft>) => setDraft((d) => ({ ...d, ...change }));

  async function submit(event: FormEvent) {
    event.preventDefault();
    setTouched(true);
    if (Object.keys(issues).length > 0 || pending) return;
    setPending(true);
    setError(null);
    try {
      const input = toInput(draft);
      if (car) {
        const changes = changedFields(toInput(toDraft(car)), input);
        if (Object.keys(changes).length > 0) await vehiclesApi.update(car.id, changes);
      } else {
        await vehiclesApi.add(input);
      }
      toast({ title: car ? "Car updated" : "Car added" });
      onSaved();
    } catch (err) {
      setError(describeRepairError(err));
      setPending(false);
    }
  }

  return (
    <Dialog open onOpenChange={(open) => (open ? null : onClose())}>
      <DialogContent className="max-w-xl">
        <DialogTitle>{car ? `Edit ${carName(car)}` : "Add a car"}</DialogTitle>
        <DialogDescription>
          Make, model and year are required. The plate number is shown only to a garage you book; the VIN is
          never shared with garages.
        </DialogDescription>
        <form onSubmit={(e) => void submit(e)} className="grid gap-4" noValidate>
          <div className="grid gap-4 sm:grid-cols-2">
            <FormField label="Make" value={draft.make} maxLength={60} error={shown.make} onChange={(e) => set({ make: e.target.value })} />
            <FormField label="Model" value={draft.model} maxLength={60} error={shown.model} onChange={(e) => set({ model: e.target.value })} />
            <FormField
              label="Year"
              inputMode="numeric"
              value={draft.year}
              error={shown.year}
              onChange={(e) => set({ year: e.target.value.replace(/\D/g, "").slice(0, 4) })}
            />
            <SelectField label="Fuel (optional)" value={draft.fuel_type} onChange={(e) => set({ fuel_type: e.target.value as FuelType | "" })}>
              <option value="">Not specified</option>
              {Object.entries(FUEL).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </SelectField>
            <SelectField
              label="Gearbox (optional)"
              value={draft.transmission}
              onChange={(e) => set({ transmission: e.target.value as Transmission | "" })}
            >
              <option value="">Not specified</option>
              {Object.entries(GEARBOX).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </SelectField>
            <FormField
              label="Plate number (optional)"
              value={draft.plate_number}
              maxLength={15}
              onChange={(e) => set({ plate_number: e.target.value })}
            />
          </div>
          <FormField
            label="VIN (optional)"
            value={draft.vin}
            maxLength={17}
            error={shown.vin}
            autoCapitalize="characters"
            onChange={(e) => set({ vin: e.target.value })}
          />
          <FormError message={error} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={pending}>
              {pending ? "Saving…" : car ? "Save changes" : "Add car"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function RemoveDialog({ car, onClose, onRemoved }: { car: Vehicle; onClose: () => void; onRemoved: () => void }) {
  const toast = useToast();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function remove() {
    setPending(true);
    setError(null);
    try {
      await vehiclesApi.remove(car.id);
      toast({ title: "Car removed" });
      onRemoved();
    } catch (err) {
      setError(describeRepairError(err));
      setPending(false);
    }
  }

  return (
    <Dialog open onOpenChange={(open) => (open ? null : onClose())}>
      <DialogContent>
        <DialogTitle>Remove {carName(car)}?</DialogTitle>
        <DialogDescription>
          It disappears from your list and from new requests. Requests and bookings you already made with it keep
          showing it.
        </DialogDescription>
        <FormError message={error} />
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>
            Keep it
          </Button>
          <Button variant="destructive" onClick={() => void remove()} disabled={pending}>
            {pending ? "Removing…" : "Remove car"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/** A small link used by other pages ("Manage your cars"). */
export function ManageCarsLink() {
  return (
    <Link to="/cars" className="text-sm text-sky-700 underline-offset-4 hover:underline">
      Manage your cars
    </Link>
  );
}
