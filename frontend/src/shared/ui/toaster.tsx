import { createContext, useCallback, useContext, useState } from "react";
import type { ReactNode } from "react";
import { CircleAlert, CircleCheck, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Toast } from "radix-ui";

import { cn } from "@/lib/utils";

export type ToastTone = "success" | "error";

export type ToastInput = {
  title: string;
  description?: string;
  tone?: ToastTone;
};

type ToastItem = ToastInput & { id: number };

const ToastContext = createContext<((input: ToastInput) => void) | null>(null);

let nextId = 1;

/**
 * Short success and error notifications ("Garage saved"). Announced to screen
 * readers by Radix; errors stay longer. Use for feedback on actions, not for
 * errors that need a fix in a form (show those next to the field).
 */
export function ToastProvider({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const show = useCallback((input: ToastInput) => {
    const id = nextId++;
    // Keep at most three on screen.
    setToasts((current) => [...current.slice(-2), { ...input, id }]);
  }, []);

  const remove = useCallback((id: number) => {
    setToasts((current) => current.filter((item) => item.id !== id));
  }, []);

  return (
    <ToastContext value={show}>
      <Toast.Provider swipeDirection="right" label={t("Notification")}>
        {children}
        {toasts.map((item) => (
          <ToastCard key={item.id} toast={item} onClose={() => remove(item.id)} />
        ))}
        <Toast.Viewport className="fixed right-0 bottom-0 z-[100] flex w-full max-w-sm flex-col gap-2 p-4 outline-none" />
      </Toast.Provider>
    </ToastContext>
  );
}

function ToastCard({ toast, onClose }: { toast: ToastItem; onClose: () => void }) {
  const { t } = useTranslation();
  const tone = toast.tone ?? "success";
  const Icon = tone === "success" ? CircleCheck : CircleAlert;
  return (
    <Toast.Root
      type={tone === "error" ? "foreground" : "background"}
      duration={tone === "error" ? 8000 : 4000}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
      className={cn(
        "flex items-start gap-3 rounded-xl border bg-white p-4 shadow-lg",
        "data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:animate-in data-[state=open]:slide-in-from-right-4",
        tone === "success" ? "border-emerald-200" : "border-red-200",
      )}
    >
      <Icon
        aria-hidden="true"
        className={cn("mt-0.5 size-5 shrink-0", tone === "success" ? "text-emerald-600" : "text-red-600")}
      />
      <div className="min-w-0 flex-1">
        <Toast.Title className="font-semibold text-slate-900">{toast.title}</Toast.Title>
        {toast.description ? (
          <Toast.Description className="mt-0.5 text-sm text-slate-600">
            {toast.description}
          </Toast.Description>
        ) : null}
      </div>
      <Toast.Close
        aria-label={t("Dismiss")}
        className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
      >
        <X className="size-4" aria-hidden="true" />
      </Toast.Close>
    </Toast.Root>
  );
}

export function useToast(): (input: ToastInput) => void {
  const toast = useContext(ToastContext);
  if (!toast) throw new Error("useToast must be used inside <ToastProvider>");
  return toast;
}
