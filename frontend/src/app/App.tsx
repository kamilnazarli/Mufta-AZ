import { BrowserRouter, Link, Navigate, Route, Routes } from "react-router";
import { useTranslation } from "react-i18next";

import { AppShell } from "@/app/AppShell";
import { AccountLayout } from "@/features/accounts/AccountLayout";
import { AccountPage } from "@/features/accounts/AccountPage";
import { AuthProvider } from "@/features/accounts/AuthProvider";
import { LoginPage } from "@/features/accounts/LoginPage";
import { ForgotPasswordPage, ResetPasswordPage } from "@/features/accounts/PasswordResetPages";
import { RegisterPage } from "@/features/accounts/RegisterPage";
import { RequireAuth } from "@/features/accounts/RequireAuth";
import { VerifyEmailPage } from "@/features/accounts/VerifyEmailPage";
import { GarageProfilePage } from "@/features/garages/GarageProfilePage";
import { GaragesPage } from "@/features/garages/GaragesPage";
import { OwnProfilePage } from "@/features/garages/OwnProfilePage";
import { LandingPage } from "@/features/landing/LandingPage";
import { AdminArticlesPage } from "@/features/admin/AdminArticlesPage";
import { AdminAuditLogPage } from "@/features/admin/AdminAuditLogPage";
import { AdminCategoriesPage } from "@/features/admin/AdminCategoriesPage";
import { AdminGaragePage, AdminGaragesPage, AdminNewGaragePage } from "@/features/admin/AdminGaragesPage";
import { AdminReportsPage } from "@/features/admin/AdminReportsPage";
import { AdminReviewsPage } from "@/features/admin/AdminReviewsPage";
import { AdminUsersPage } from "@/features/admin/AdminUsersPage";
import { CommunityPage } from "@/features/community/CommunityPage";
import { PostPage } from "@/features/community/PostPage";
import { NotificationsPage } from "@/features/notifications/NotificationsPage";
import { ConversationPage, MessagesPage } from "@/features/messages/MessagesPage";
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
        <Route path="/community" element={<CommunityPage />} />
        <Route path="/community/:postId" element={<PostPage />} />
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
          path="/garage/:garageId/profile"
          element={<RequireAuth>{() => <OwnProfilePage />}</RequireAuth>}
        />
        <Route
          path="/garage/:garageId/requests/:requestId"
          element={<RequireAuth>{() => <GarageRequestPage />}</RequireAuth>}
        />
        <Route
          path="/garage/:garageId/bookings/:bookingId"
          element={<RequireAuth>{() => <GarageBookingPage />}</RequireAuth>}
        />
        <Route path="/messages" element={<RequireAuth>{() => <MessagesPage />}</RequireAuth>} />
        <Route path="/messages/:conversationId" element={<RequireAuth>{() => <ConversationPage />}</RequireAuth>} />
        <Route
          path="/notifications"
          element={<RequireAuth>{(user) => <NotificationsPage user={user} />}</RequireAuth>}
        />
        <Route path="/admin" element={<Navigate to="/admin/disputes" replace />} />
        <Route
          path="/admin/garages"
          element={<RequireAuth>{(user) => <AdminGaragesPage user={user} />}</RequireAuth>}
        />
        <Route
          path="/admin/garages/new"
          element={<RequireAuth>{(user) => <AdminNewGaragePage user={user} />}</RequireAuth>}
        />
        <Route
          path="/admin/garages/:garageId"
          element={<RequireAuth>{(user) => <AdminGaragePage user={user} />}</RequireAuth>}
        />
        <Route
          path="/admin/categories"
          element={<RequireAuth>{(user) => <AdminCategoriesPage user={user} />}</RequireAuth>}
        />
        <Route
          path="/admin/help-articles"
          element={<RequireAuth>{(user) => <AdminArticlesPage user={user} />}</RequireAuth>}
        />
        <Route path="/admin/users" element={<RequireAuth>{(user) => <AdminUsersPage user={user} />}</RequireAuth>} />
        <Route
          path="/admin/audit-log"
          element={<RequireAuth>{(user) => <AdminAuditLogPage user={user} />}</RequireAuth>}
        />
        <Route
          path="/admin/reports"
          element={<RequireAuth>{(user) => <AdminReportsPage user={user} />}</RequireAuth>}
        />
        <Route
          path="/admin/reviews"
          element={<RequireAuth>{(user) => <AdminReviewsPage user={user} />}</RequireAuth>}
        />
        <Route
          path="/admin/disputes"
          element={<RequireAuth>{(user) => <AdminDisputesPage user={user} />}</RequireAuth>}
        />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/verify-email" element={<VerifyEmailPage />} />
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
  const { t } = useTranslation();
  return (
    <AccountLayout title={t("Page not found")} intro={t("This page does not exist.")}>
      <Link to="/" className="text-sm text-sky-700 underline-offset-4 hover:underline">
        {t("Back to home")}
      </Link>
    </AccountLayout>
  );
}
