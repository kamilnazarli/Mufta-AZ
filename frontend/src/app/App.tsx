import { ClipboardList, UsersRound } from "lucide-react";
import { BrowserRouter, Link, Route, Routes } from "react-router";

import { AppShell } from "@/app/AppShell";
import { ComingSoonPage } from "@/app/ComingSoonPage";
import { AccountLayout } from "@/features/accounts/AccountLayout";
import { AccountPage } from "@/features/accounts/AccountPage";
import { AuthProvider } from "@/features/accounts/AuthProvider";
import { LoginPage } from "@/features/accounts/LoginPage";
import { RegisterPage } from "@/features/accounts/RegisterPage";
import { RequireAuth } from "@/features/accounts/RequireAuth";
import { GarageProfilePage } from "@/features/garages/GarageProfilePage";
import { GaragesPage } from "@/features/garages/GaragesPage";
import { LandingPage } from "@/features/landing/LandingPage";
import { LocationProvider } from "@/shared/map/LocationProvider";
import { ToastProvider } from "@/shared/ui/toaster";

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route path="/" element={<LandingPage />} />
        <Route path="/garages" element={<GaragesPage />} />
        <Route path="/garages/:slug" element={<GarageProfilePage />} />
        <Route
          path="/community"
          element={
            <ComingSoonPage
              icon={UsersRound}
              title="Community"
              intro="Ask car questions and get advice from other drivers and from garages."
              planned={[
                "Posts about car problems, with your car's make, model and year",
                "Comments, replies and likes",
                "Professional answers from garages",
                "Search and filtering by problem category",
              ]}
            />
          }
        />
        <Route
          path="/requests"
          element={
            <RequireAuth>
              {() => (
                <ComingSoonPage
                  icon={ClipboardList}
                  title="My Requests"
                  intro="Describe a repair once and receive itemized offers from garages you choose."
                  planned={[
                    "Repair requests with your car, the problem, location and budget",
                    "Nearby garages on a map, and choosing who receives your request",
                    "Comparing garage offers side by side, and accepting one",
                    "Following each request from open to completed",
                  ]}
                />
              )}
            </RequireAuth>
          }
        />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route
          path="/account"
          element={<RequireAuth>{(user) => <AccountPage user={user} />}</RequireAuth>}
        />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <ToastProvider>
          <LocationProvider>
            <AppRoutes />
          </LocationProvider>
        </ToastProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}

function NotFoundPage() {
  return (
    <AccountLayout title="Page not found" intro="This page does not exist.">
      <Link to="/" className="text-sm text-sky-700 underline-offset-4 hover:underline">
        Back to home
      </Link>
    </AccountLayout>
  );
}
