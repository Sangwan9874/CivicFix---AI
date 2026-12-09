import React, { Suspense, lazy, useEffect } from 'react';
import { Capacitor } from '@capacitor/core';
import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';

import ProtectedRoute from './components/ProtectedRoute';
import ErrorBoundary from './components/common/ErrorBoundary';
import { ROLES } from './constants/roles';
import ThemeProvider from './context/ThemeProvider';
import ToastProvider from './components/feedback/ToastProvider';
import { pageTransition, getReducedMotionVariants } from './lib/motion';
import { useMobileKeyboardStability } from './hooks/useMobileKeyboardStability';

const LandingPage = lazy(() => import('./pages/landing/LandingPage'));
const DemoLanding2Page = lazy(() => import('./pages/demolanding2/DemoLanding2Page'));
const SmoothCursorDemo = lazy(() => import('./components/ui/smooth-cursor-demo'));
const LoginPage = lazy(() => import('./pages/LoginPage'));
const SignUpPage = lazy(() => import('./pages/SignUpPage'));
const NotFoundPage = lazy(() => import('./pages/NotFoundPage'));
const ReportDetailPage = lazy(() => import('./pages/ReportDetailPage'));
const CitizenDashboardPage = lazy(() => import('./pages/citizen/CitizenDashboardPage'));
const CitizenReportPage = lazy(() => import('./pages/citizen/CitizenReportPage'));
const VerificationsPage = lazy(() => import('./pages/citizen/VerificationsPage'));
const NearbyPage = lazy(() => import('./pages/citizen/NearbyPage'));
const OfficialDashboardPage = lazy(() => import('./pages/official/OfficialDashboardPage'));
const HumanReviewPage = lazy(() => import('./pages/official/HumanReviewPage'));
const PendingApprovalPage = lazy(() => import('./pages/account/PendingApprovalPage'));
const ForcePasswordChangePage = lazy(() => import('./pages/account/ForcePasswordChangePage'));
const AdminPage = lazy(() => import('./pages/admin/AdminPage'));
const ProfilePage = lazy(() => import('./pages/account/ProfilePage'));

function RouteLoadingFallback() {
  return (
    <div
      role="status"
      aria-label="Loading page"
      className="min-h-screen flex items-center justify-center bg-surface-canvas text-muted"
    >
      <div className="w-6 h-6 rounded-full border-2 border-border border-t-primary animate-spin" />
    </div>
  );
}

/**
 * PageTransitionWrapper
 * Fades pages in and out on route changes (less motion if the OS asks for it).
 */
function PageTransitionWrapper({ children }) {
  const shouldReduce = useReducedMotion();
  const variants = getReducedMotionVariants(pageTransition, shouldReduce);
  return (
    <motion.div variants={variants} initial="hidden" animate="visible" exit="exit" className="w-full flex-1 flex flex-col">
      {children}
    </motion.div>
  );
}

// Shorthand: wrap a page in the transition.
const page = (element) => <PageTransitionWrapper>{element}</PageTransitionWrapper>;

/**
 * AnimatedRoutes
 * Public pages, citizen pages (/citizen/...) and official pages (/official/...).
 * ProtectedRoute sends logged-out users to /login and the wrong role to its own home.
 */
function PageCrashed() {
  // Shown instead of a blank screen when a page throws while drawing.
  return (
    <div role="alert" className="min-h-screen flex items-center justify-center p-6 bg-surface-canvas text-navy">
      <div className="max-w-md w-full bg-surface border border-border rounded-2xl p-6 text-center space-y-3 shadow-2xs">
        <h1 className="text-lg font-bold">Something went wrong on this page</h1>
        <p className="text-sm text-muted">
          Reloading usually fixes it. If it keeps happening, the details are in the browser console.
        </p>
        <div className="flex justify-center gap-2 pt-1">
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="px-4 py-2 rounded-xl bg-primary text-white text-sm font-bold"
          >
            Reload
          </button>
          <a href="/" className="px-4 py-2 rounded-xl border border-border text-sm font-bold">
            Home
          </a>
        </div>
      </div>
    </div>
  );
}

function AnimatedRoutes() {
  const location = useLocation();

  return (
    // resetKey: going to another page tries again after a crash.
    <ErrorBoundary resetKey={location.pathname} fallback={<PageCrashed />}>
      <Suspense fallback={<RouteLoadingFallback />}>
        <AnimatePresence mode="wait">
          <Routes location={location} key={location.pathname}>
        <Route path="/" element={page(<LandingPage />)} />
        <Route path="/landing" element={<Navigate to="/" replace />} />
        <Route path="/demolanding2" element={page(<DemoLanding2Page />)} />
        <Route path="/smooth-cursor-demo" element={page(<SmoothCursorDemo />)} />
        <Route path="/login" element={page(<LoginPage />)} />
        <Route path="/signup" element={page(<SignUpPage />)} />

        <Route path="/citizen" element={<ProtectedRoute allowedRoles={[ROLES.CITIZEN]} />}>
          <Route index element={<Navigate to="dashboard" replace />} />
          <Route path="dashboard" element={page(<CitizenDashboardPage />)} />
          <Route path="report" element={page(<CitizenReportPage />)} />
          <Route path="reports/:id" element={page(<ReportDetailPage />)} />
          <Route path="nearby" element={page(<NearbyPage />)} />
          <Route path="verifications" element={page(<VerificationsPage />)} />
        </Route>

        <Route path="/official" element={<ProtectedRoute allowedRoles={[ROLES.OFFICIAL]} />}>
          <Route index element={<Navigate to="dashboard" replace />} />
          <Route path="dashboard" element={page(<OfficialDashboardPage />)} />
          <Route path="human-review" element={page(<HumanReviewPage />)} />
          <Route path="reports/:id" element={page(<ReportDetailPage />)} />
        </Route>

        {/* Every signed-in, approved account: their own name, password (and home). */}
        <Route
          path="/profile"
          element={
            <ProtectedRoute>
              {page(<ProfilePage />)}
            </ProtectedRoute>
          }
        />

        {/* Admins: approve and reject officials (the backend allows them nothing else). */}
        <Route
          path="/admin"
          element={
            <ProtectedRoute allowedRoles={[ROLES.ADMIN]}>
              {page(<AdminPage />)}
            </ProtectedRoute>
          }
        />

        {/* Pending or rejected officials: their application, nothing else. */}
        <Route
          path="/account/pending"
          element={
            <ProtectedRoute allowedRoles={[ROLES.OFFICIAL]} allowUnapproved>
              {page(<PendingApprovalPage />)}
            </ProtectedRoute>
          }
        />

        <Route
          path="/account/change-password"
          element={
            <ProtectedRoute allowPasswordChange>
              {page(<ForcePasswordChangePage />)}
            </ProtectedRoute>
          }
        />

            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        </AnimatePresence>
      </Suspense>
    </ErrorBoundary>
  );
}

export default function App() {
  useMobileKeyboardStability();

  useEffect(() => {
    if (!Capacitor.isNativePlatform()) return undefined;
    document.documentElement.classList.add('cf-capacitor-app');
    return () => {
      document.documentElement.classList.remove('cf-capacitor-app');
    };
  }, []);

  return (
    <ThemeProvider>
      <ToastProvider>
        <BrowserRouter>
          <AnimatedRoutes />
        </BrowserRouter>
      </ToastProvider>
    </ThemeProvider>
  );
}
