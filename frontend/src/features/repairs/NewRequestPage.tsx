import { lazy, Suspense, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { LocateFixed, Star } from "lucide-react";
import { useNavigate } from "react-router";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { FormError, FormField } from "@/features/accounts/FormField";
import { garagesApi } from "@/features/garages/api";
import type { ServiceCategory } from "@/features/garages/api";
import { formatDistance, formatRating, localName } from "@/features/garages/format";
import { inAzerbaijan } from "@/shared/map/azerbaijan";
import type { LatLon } from "@/shared/map/azerbaijan";
import { useUserLocation } from "@/shared/map/locationContext";
import { useResource } from "@/shared/api/useResource";
import { useToast } from "@/shared/ui/toastContext";

import { MAX_RECIPIENTS, requestsApi, vehiclesApi } from "./api";
import type { EligibleGarage, Vehicle } from "./api";
import { describeRepairError } from "./errors";
import { ManageCarsLink } from "./MyCarsPage";
import { NewPhotoPicker } from "./photos";
import { uploadPhotos } from "./photoRules";
import { Card, Empty, Loaded, Page, SelectField, TextAreaField } from "./ui";

const GarageMap = lazy(() => import("@/features/garages/GarageMap"));

/** /requests/new: describe the problem, set the location, choose up to 5 garages. */
export function NewRequestPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const toast = useToast();
  const location = useUserLocation();
  const vehicles = useResource("vehicles", (signal) => vehiclesApi.list({ signal }));
  const categories = useResource("categories", (signal) => garagesApi.categories({ signal }));

  const [vehicleId, setVehicleId] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [title, setTitle] = useState("");
  const [symptoms, setSymptoms] = useState("");
  const [point, setPoint] = useState<LatLon | null>(location.origin);
  const [pointError, setPointError] = useState<string | null>(null);
  const [district, setDistrict] = useState("");
  const [address, setAddress] = useState("");
  const [eligible, setEligible] = useState<EligibleGarage[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [chosen, setChosen] = useState<string[]>([]);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [photos, setPhotos] = useState<File[]>([]);

  // The garage list depends on the category and location: search again after a change.
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- The garage list belongs to the previous category and location.
    setEligible(null);
    setChosen([]);
  }, [categoryId, point]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- Starts from the user's location once it is known.
    if (location.origin && !point) setPoint(location.origin);
  // eslint-disable-next-line react-hooks/exhaustive-deps -- Fills the point only when a location arrives; `point` is read, not watched.
  }, [location.origin]);

  function pick(next: LatLon) {
    if (!inAzerbaijan(next)) {
      setPointError(t("Choose a place in Azerbaijan."));
      return;
    }
    setPointError(null);
    setPoint(next);
  }

  async function findGarages() {
    if (!categoryId || !point) return;
    setSearching(true);
    setError(null);
    try {
      setEligible(await requestsApi.eligibleGarages(categoryId, point.lat, point.lon));
    } catch (err) {
      setError(describeRepairError(err));
    } finally {
      setSearching(false);
    }
  }

  function toggle(id: string) {
    setChosen((current) =>
      current.includes(id) ? current.filter((g) => g !== id) : current.length < MAX_RECIPIENTS ? [...current, id] : current,
    );
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!point || pending) return;
    setPending(true);
    setError(null);
    try {
      const created = await requestsApi.create({
        vehicle_id: vehicleId,
        service_category_id: categoryId,
        title,
        symptoms,
        latitude: point.lat,
        longitude: point.lon,
        district,
        address_details: address.trim() || null,
        garage_ids: chosen,
      });
      // The request exists now: a photo that fails is reported, and can be added again on the request page.
      const failed = await uploadPhotos((file) => requestsApi.addPhoto(created.id, file), photos, (message) =>
        toast({ title: t("Photo not added"), description: message, tone: "error" }),
      );
      toast({
        title: t("Request sent"),
        description: failed
          ? t("Some photos were not added. You can add them on the request page.")
          : t("The garages you chose can now send offers."),
      });
      void navigate(`/requests/${created.id}`, { replace: true });
    } catch (err) {
      setError(describeRepairError(err));
      setPending(false);
    }
  }

  const ready =
    vehicleId && categoryId && title.trim().length >= 3 && symptoms.trim().length >= 10 && point &&
    district.trim().length >= 2 && chosen.length > 0;

  return (
    <Page
      title={t("New repair request")}
      intro={t("Garages you choose see the problem, your car and the area. Your phone number and email stay private.")}
      back={{ to: "/requests", label: t("My Requests") }}
    >
      <form onSubmit={(e) => void submit(e)} className="grid gap-6" noValidate>
        <Card title={<span className="flex flex-wrap items-baseline justify-between gap-2">{t("1. Your car")} <ManageCarsLink /></span>}>
          <Loaded resource={vehicles}>
            {(page) => (
              <VehiclePicker
                vehicles={page.items}
                value={vehicleId}
                onChange={setVehicleId}
                onAdded={(vehicle) => {
                  vehicles.set({ ...page, items: [vehicle, ...page.items], total: page.total + 1 });
                  setVehicleId(vehicle.id);
                }}
              />
            )}
          </Loaded>
        </Card>

        <Card title={t("2. What is wrong")}>
          <div className="grid gap-4">
            <Loaded resource={categories}>
              {(list: ServiceCategory[]) => (
                <SelectField
                  label={t("Service")}
                  value={categoryId}
                  onChange={(e) => setCategoryId(e.target.value)}
                  required
                >
                  <option value="">{t("Choose a service…")}</option>
                  {list.map((c) => (
                    <option key={c.id} value={c.id}>
                      {localName(c)}
                    </option>
                  ))}
                </SelectField>
              )}
            </Loaded>
            <FormField
              label={t("Short title")}
              placeholder={t("e.g. Brakes squeal when stopping")}
              value={title}
              maxLength={120}
              onChange={(e) => setTitle(e.target.value)}
              required
            />
            <TextAreaField
              label={t("Describe the problem")}
              hint={t("When it happens, sounds, warning lights, what was already checked (at least 10 characters).")}
              rows={5}
              maxLength={4000}
              value={symptoms}
              onChange={(e) => setSymptoms(e.target.value)}
              required
            />
            <fieldset className="grid gap-2">
              <legend className="mb-1 text-sm font-medium text-slate-900">{t("Photos (optional)")}</legend>
              <NewPhotoPicker files={photos} onChange={setPhotos} />
            </fieldset>
          </div>
        </Card>

        <Card title={t("3. Where is the car")}>
          <div className="grid gap-4">
            <div className="flex flex-wrap items-center gap-3">
              <Button type="button" variant="outline" onClick={location.locate}>
                <LocateFixed aria-hidden="true" /> {t("Use my location")}
              </Button>
              <span className="text-sm text-slate-600">{t("or click the map.")}</span>
              {point ? (
                <span className="text-sm text-slate-700">
                  {t("Location set ({{lat}}, {{lon}})", { lat: point.lat.toFixed(4), lon: point.lon.toFixed(4) })}
                </span>
              ) : null}
            </div>
            {pointError ? <p className="text-sm text-red-700">{pointError}</p> : null}
            <Suspense fallback={<div className="h-72 rounded-xl bg-slate-100" />}>
              <GarageMap
                label={t("Pick where the car is")}
                className="h-72 overflow-hidden rounded-xl"
                origin={point}
                onPick={pick}
                linkToProfiles={false}
                garages={(eligible ?? []).map(({ garage }) => ({
                  ...garage,
                  is_demo: false,
                  starting_price: null,
                }))}
              />
            </Suspense>
            <div className="grid gap-4 sm:grid-cols-2">
              <FormField
                label={t("District")}
                hint={t("Garages see this before you book, e.g. Nəsimi.")}
                value={district}
                maxLength={80}
                onChange={(e) => setDistrict(e.target.value)}
                required
              />
              <FormField
                label={t("Exact address (optional)")}
                hint={t("Only the garage you book sees it.")}
                value={address}
                maxLength={500}
                onChange={(e) => setAddress(e.target.value)}
              />
            </div>
          </div>
        </Card>

        <Card title={t("4. Choose garages (up to {{count}})", { count: MAX_RECIPIENTS })}>
          {!categoryId || !point ? (
            <p className="text-slate-600">{t("Choose a service and a location first.")}</p>
          ) : eligible === null ? (
            <Button type="button" onClick={() => void findGarages()} disabled={searching}>
              {searching ? t("Searching…") : t("Find garages near this location")}
            </Button>
          ) : eligible.length === 0 ? (
            <Empty>
              {t("No verified garage offers this service at this location yet. Try another service or location.")}
            </Empty>
          ) : (
            <fieldset className="grid gap-2">
              <legend className="mb-2 text-sm text-slate-600">
                {t("Verified garages that offer this service and serve this area, nearest first.")}{" "}
                {t("{{chosen}}/{{max}} chosen.", { chosen: chosen.length, max: MAX_RECIPIENTS })}
              </legend>
              {eligible.map(({ garage, distance_km }) => {
                const checked = chosen.includes(garage.id);
                const full = !checked && chosen.length >= MAX_RECIPIENTS;
                return (
                  <label
                    key={garage.id}
                    className={`flex cursor-pointer items-center gap-3 rounded-xl border p-3 ${checked ? "border-sky-400 bg-sky-50" : "border-slate-200"} ${full ? "opacity-60" : ""}`}
                  >
                    <input
                      type="checkbox"
                      className="size-4"
                      checked={checked}
                      disabled={full}
                      onChange={() => toggle(garage.id)}
                    />
                    <span className="flex-1">
                      <span className="font-medium">{garage.name}</span>
                      <span className="block text-sm text-slate-600">
                        {garage.address_line}, {garage.city} · {formatDistance(distance_km)}
                      </span>
                    </span>
                    <span className="flex items-center gap-1 text-sm text-slate-700">
                      <Star className="size-4 text-amber-500" aria-hidden="true" />
                      {garage.rating.average !== null
                        ? `${formatRating(garage.rating.average)} (${garage.rating.count})`
                        : t("No reviews")}
                    </span>
                  </label>
                );
              })}
            </fieldset>
          )}
        </Card>

        <FormError message={error} />
        <div>
          <Button type="submit" size="lg" className="h-11 px-6 text-base" disabled={!ready || pending}>
            {pending ? t("Sending…") : chosen.length ? t("Send request to {{count}} garages", { count: chosen.length }) : t("Send request")}
          </Button>
        </div>
      </form>
    </Page>
  );
}

function VehiclePicker({
  vehicles,
  value,
  onChange,
  onAdded,
}: {
  vehicles: Vehicle[];
  value: string;
  onChange: (id: string) => void;
  onAdded: (vehicle: Vehicle) => void;
}) {
  const { t } = useTranslation();
  const [adding, setAdding] = useState(vehicles.length === 0);
  const [make, setMake] = useState("");
  const [model, setModel] = useState("");
  const [year, setYear] = useState("");
  const [plate, setPlate] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function add() {
    setPending(true);
    setError(null);
    try {
      const vehicle = await vehiclesApi.add({
        make,
        model,
        year: Number(year),
        plate_number: plate.trim() || null,
      });
      onAdded(vehicle);
      setAdding(false);
      setMake("");
      setModel("");
      setYear("");
      setPlate("");
    } catch (err) {
      setError(describeRepairError(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="grid gap-4">
      {vehicles.length > 0 ? (
        <SelectField label={t("Car")} value={value} onChange={(e) => onChange(e.target.value)} required>
          <option value="">{t("Choose your car…")}</option>
          {vehicles.map((v) => (
            <option key={v.id} value={v.id}>
              {v.make} {v.model} ({v.year}){v.plate_number ? ` · ${v.plate_number}` : ""}
            </option>
          ))}
        </SelectField>
      ) : null}
      {adding ? (
        <div className="grid gap-3 rounded-xl border border-slate-200 p-4">
          <p className="font-medium">{t("Add a car")}</p>
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField label={t("Make")} value={make} onChange={(e) => setMake(e.target.value)} maxLength={60} />
            <FormField label={t("Model")} value={model} onChange={(e) => setModel(e.target.value)} maxLength={60} />
            <FormField
              label={t("Year")}
              inputMode="numeric"
              value={year}
              onChange={(e) => setYear(e.target.value.replace(/\D/g, "").slice(0, 4))}
            />
            <FormField
              label={t("Plate number (optional)")}
              hint={t("Only the garage you book sees it.")}
              value={plate}
              onChange={(e) => setPlate(e.target.value)}
              maxLength={15}
            />
          </div>
          <FormError message={error} />
          <div className="flex gap-2">
            <Button
              type="button"
              onClick={() => void add()}
              disabled={pending || !make.trim() || !model.trim() || year.length !== 4}
            >
              {pending ? t("Saving…") : t("Save car")}
            </Button>
            {vehicles.length > 0 ? (
              <Button type="button" variant="ghost" onClick={() => setAdding(false)}>
                {t("Cancel")}
              </Button>
            ) : null}
          </div>
        </div>
      ) : (
        <div>
          <Button type="button" variant="outline" onClick={() => setAdding(true)}>
            {t("Add another car")}
          </Button>
        </div>
      )}
    </div>
  );
}
