import { createContext, useContext } from "react";

export type ToastTone = "success" | "error";

export type ToastInput = {
  title: string;
  description?: string;
  tone?: ToastTone;
};

export const ToastContext = createContext<((input: ToastInput) => void) | null>(null);

export function useToast(): (input: ToastInput) => void {
  const toast = useContext(ToastContext);
  if (!toast) throw new Error("useToast must be used inside <ToastProvider>");
  return toast;
}
