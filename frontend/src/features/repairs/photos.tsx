import { useEffect, useId, useMemo, useRef, useState } from "react";
import { ImagePlus, X } from "lucide-react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { N_ } from "@/i18n";
import { useToast } from "@/shared/ui/toastContext";

import { requestsApi } from "./api";
import type { Photo, RepairRequest } from "./api";
import { describeRepairError } from "./errors";
import { MAX_PHOTOS, PHOTO_ACCEPT, photoProblem, uploadPhotos } from "./photoRules";
import { Card } from "./ui";

/** Thumbnails that open the full photo. Images load through the API, which checks access. */
export function PhotoGallery({
  photos,
  onRemove,
  busy = false,
  wide = false,
}: {
  photos: Photo[];
  onRemove?: (photo: Photo) => void;
  busy?: boolean;
  /** 3:2 tiles, the shape garage photos are stored in; square otherwise. */
  wide?: boolean;
}) {
  const { t } = useTranslation();
  return (
    <ul className="grid grid-cols-3 gap-2 sm:grid-cols-5" aria-label={t("Photos")}>
      {photos.map((photo, index) => (
        <li key={photo.id} className="relative">
          <a
            href={photo.url}
            target="_blank"
            rel="noopener noreferrer"
            className={`block ${wide ? "aspect-[3/2]" : "aspect-square"} overflow-hidden rounded-lg border border-slate-200 bg-slate-100`}
          >
            <img
              src={photo.url}
              alt={t("Photo {{number}}", { number: index + 1 })}
              loading="lazy"
              className="size-full object-cover"
            />
          </a>
          {onRemove ? (
            <button
              type="button"
              onClick={() => onRemove(photo)}
              disabled={busy}
              aria-label={t("Remove photo {{number}}", { number: index + 1 })}
              className="absolute top-1 right-1 rounded-full bg-white/90 p-1 text-slate-700 shadow hover:bg-white disabled:opacity-50"
            >
              <X className="size-4" aria-hidden="true" />
            </button>
          ) : null}
        </li>
      ))}
    </ul>
  );
}

/** "Add photos" button around a hidden file input. */
function AddPhotosButton({ onFiles, disabled }: { onFiles: (files: File[]) => void; disabled: boolean }) {
  const { t } = useTranslation();
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  return (
    <div className="grid gap-1">
      <input
        ref={input}
        id={id}
        type="file"
        accept={PHOTO_ACCEPT}
        multiple
        className="sr-only"
        disabled={disabled}
        onChange={(event) => {
          const files = Array.from(event.target.files ?? []);
          event.target.value = ""; // choosing the same file again still fires
          if (files.length) onFiles(files);
        }}
      />
      <Button type="button" variant="outline" className="w-fit" disabled={disabled} onClick={() => input.current?.click()}>
        <ImagePlus className="size-4" aria-hidden="true" />
        {t("Add photos")}
      </Button>
      <p className="text-xs text-slate-500">
        {t("JPEG, PNG or WebP, up to 10 MB each, at most {{max}} photos. Location data is removed from photos.", {
          max: MAX_PHOTOS,
        })}
      </p>
    </div>
  );
}

const REQUEST_LIMIT = N_("A request can have at most 10 photos.");

/** Keeps the files that pass the quick checks, and says why the others were left out. */
function useFilePicker(room: number, limitMessage: string = REQUEST_LIMIT): (files: File[]) => File[] {
  const { t } = useTranslation();
  const toast = useToast();
  return (files) => {
    const accepted: File[] = [];
    for (const file of files) {
      const problem = photoProblem(file);
      if (problem) {
        toast({ title: file.name, description: t(problem), tone: "error" });
      } else if (accepted.length < room) {
        accepted.push(file);
      }
    }
    if (accepted.length < files.filter((f) => !photoProblem(f)).length) {
      toast({ title: t(limitMessage), tone: "error" });
    }
    return accepted;
  };
}

/**
 * Photos chosen on a form, uploaded once the record they belong to is created.
 * `limitMessage` is an untranslated key shown when more than 10 are chosen.
 */
export function NewPhotoPicker({
  files,
  onChange,
  limitMessage,
}: {
  files: File[];
  onChange: (files: File[]) => void;
  limitMessage?: string;
}) {
  const { t } = useTranslation();
  const pick = useFilePicker(MAX_PHOTOS - files.length, limitMessage);
  const previews = useMemo(
    () => files.map((file) => (typeof URL.createObjectURL === "function" ? URL.createObjectURL(file) : "")),
    [files],
  );
  useEffect(() => () => previews.forEach((url) => url && URL.revokeObjectURL(url)), [previews]);

  return (
    <div className="grid gap-3">
      {files.length ? (
        <ul className="grid grid-cols-3 gap-2 sm:grid-cols-5" aria-label={t("Chosen photos")}>
          {files.map((file, index) => (
            <li key={`${file.name}-${index}`} className="relative">
              <div className="aspect-square overflow-hidden rounded-lg border border-slate-200 bg-slate-100">
                {previews[index] ? (
                  <img src={previews[index]} alt={file.name} className="size-full object-cover" />
                ) : (
                  <span className="block p-2 text-xs break-all text-slate-600">{file.name}</span>
                )}
              </div>
              <button
                type="button"
                onClick={() => onChange(files.filter((_, i) => i !== index))}
                aria-label={t("Remove photo {{number}}", { number: index + 1 })}
                className="absolute top-1 right-1 rounded-full bg-white/90 p-1 text-slate-700 shadow hover:bg-white"
              >
                <X className="size-4" aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      <AddPhotosButton disabled={files.length >= MAX_PHOTOS} onFiles={(chosen) => onChange([...files, ...pick(chosen)])} />
    </div>
  );
}

/**
 * A card of photos that are saved at once: added and removed while `editable`.
 * `refresh` reloads the record the photos belong to. `limitMessage` is an
 * untranslated key shown when more than 10 are chosen.
 */
export function PhotosCard({
  photos,
  editable,
  emptyText,
  note,
  limitMessage,
  upload,
  onRemove,
  refresh,
  wide = false,
}: {
  photos: Photo[];
  wide?: boolean;
  editable: boolean;
  emptyText: string;
  note?: string;
  limitMessage?: string;
  upload: (file: File) => Promise<unknown>;
  onRemove: (photo: Photo) => Promise<unknown>;
  refresh: () => Promise<void>;
}) {
  const { t } = useTranslation();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const pick = useFilePicker(MAX_PHOTOS - photos.length, limitMessage);

  async function add(files: File[]) {
    const accepted = pick(files);
    if (!accepted.length) return;
    setBusy(true);
    const failed = await uploadPhotos(upload, accepted, (message) =>
      toast({ title: t("Photo not added"), description: message, tone: "error" }),
    );
    if (failed < accepted.length) {
      toast({ title: t("{{count}} photos added", { count: accepted.length - failed }) });
    }
    await refresh().catch(() => undefined);
    setBusy(false);
  }

  async function remove(photo: Photo) {
    setBusy(true);
    try {
      await onRemove(photo);
      await refresh();
    } catch (err) {
      toast({ title: t("Photo not removed"), description: describeRepairError(err), tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title={t("Photos")}>
      <div className="grid gap-4">
        {photos.length ? (
          <PhotoGallery photos={photos} onRemove={editable ? (p) => void remove(p) : undefined} busy={busy} wide={wide} />
        ) : (
          <p className="text-sm text-slate-600">{emptyText}</p>
        )}
        {note ? <p className="text-xs text-slate-500">{note}</p> : null}
        {editable ? (
          busy ? (
            <p role="status" className="text-sm text-slate-600">
              {t("Saving photos…")}
            </p>
          ) : (
            <AddPhotosButton disabled={photos.length >= MAX_PHOTOS} onFiles={(files) => void add(files)} />
          )
        ) : null}
      </div>
    </Card>
  );
}

/**
 * The customer's photos on their request. They can be added and removed
 * only while the request is open and no garage has sent an offer (the
 * server enforces the same rule).
 */
export function RequestPhotos({ request, onChange }: { request: RepairRequest; onChange: (r: RepairRequest) => void }) {
  const { t } = useTranslation();
  const editable = request.status === "OPEN" && request.live_quote_count === 0;
  if (!editable && request.photos.length === 0) return null;
  return (
    <PhotosCard
      photos={request.photos}
      editable={editable}
      emptyText={t("Photos of the problem help garages give a more accurate offer.")}
      note={editable ? undefined : t("Photos are fixed once a garage sends an offer.")}
      upload={(file) => requestsApi.addPhoto(request.id, file)}
      onRemove={(photo) => requestsApi.removePhoto(request.id, photo.id)}
      refresh={async () => onChange(await requestsApi.get(request.id))}
    />
  );
}
