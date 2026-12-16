import { Component } from "react";
import type { ErrorInfo, ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { i18n } from "@/i18n";

type Props = { children: ReactNode };
type State = { failed: boolean };

/**
 * Catches a page that crashes while rendering (for example on an API response
 * it did not expect), so the header and footer stay usable and the visitor
 * sees what happened instead of a blank page. AppShell keys it by path, so
 * moving to another page starts it afresh.
 */
export class PageErrorBoundary extends Component<Props, State> {
  state: State = { failed: false };

  static getDerivedStateFromError(): State {
    return { failed: true };
  }

  componentDidCatch(error: unknown, info: ErrorInfo): void {
    // No error-tracking tool is chosen yet (DESIGN.md §14); the console keeps it for developers.
    console.error("Page crashed", error, info.componentStack);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="mx-auto w-full max-w-xl px-5 py-16">
        <div role="alert" className="rounded-2xl border border-red-200 bg-red-50 p-6 text-red-900">
          <h1 className="text-xl font-semibold">{i18n.t("This page could not be shown")}</h1>
          <p className="mt-2">{i18n.t("Something unexpected went wrong. Reload the page, or try again later.")}</p>
          <Button variant="outline" className="mt-4" onClick={() => window.location.reload()}>
            {i18n.t("Reload")}
          </Button>
        </div>
      </div>
    );
  }
}
