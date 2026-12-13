import { UsersRound } from "lucide-react";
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
import { AdminDisputesPage } from "@/features/repairs/AdminDisputesPage";
import { BookingPage, MyBookingsPage } from "@/features/repairs/BookingPage";
import {
  GarageBookingPage,
  GarageDashboardPage,
  GarageHomePage,
  GarageRequestPage,
} from "@/features/repairs/GarageWorkspace";
import { MyCarsPage } from "@/features/repairs/MyCarsPage";
import { MyRequestsPage } from "@/features/repairs/MyRequestsPage";
import { NewRequestPage } from "@/features/repairs/NewRequestPage";
import { RequestDetailPage } from "@/features/repairs/RequestDetailPage";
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
          element={<RequireAuth>{(user) => <MyRequestsPage user={user} />}</RequireAuth>}
        />
        <Route
          path="/requests/new"
          element={<RequireAuth>{() => <NewRequestPage />}</RequireAuth>}
        />
        <Route
          path="/requests/:requestId"
          element={<RequireAuth>{() => <RequestDetailPage />}</RequireAuth>}
        />
        <Route path="/cars" element={<RequireAuth>{(user) => <MyCarsPage user={user} />}</RequireAuth>} />
        <Route path="/bookings" element={<RequireAuth>{() => <MyBookingsPage />}</RequireAuth>} />
        <Route
          path="/bookings/:bookingId"
          element={<RequireAuth>{() => <BookingPage />}</RequireAuth>}
        />
        <Route path="/garage" element={<RequireAuth>{(user) => <GarageHomePage user={user} />}</RequireAuth>} />
        <Route
          path="/garage/:garageId"
          element={<RequireAuth>{() => <GarageDashboardPage />}</RequireAuth>}
        />
        <Route
          path="/garage/:garageId/requests/:requestId"
          element={<RequireAuth>{() => <GarageRequestPage />}</RequireAuth>}
        />
        <Route
          path="/garage/:garageId/bookings/:bookingId"
          element={<RequireAuth>{() => <GarageBookingPage />}</RequireAuth>}
        />
        <Route
          path="/admin/disputes"
          element={<RequireAuth>{(user) => <AdminDisputesPage user={user} />}</RequireAuth>}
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
