import { Navigate, Route, Routes } from 'react-router-dom';
import ProtectedRoute, { PublicOnlyRoute } from './components/ProtectedRoute';
import MainLayout from './layouts/MainLayout';
import ActivityPage from './pages/ActivityPage';
import AdminPage from './pages/AdminPage';
import AnalyticsPage from './pages/AnalyticsPage';
import ArticleCreatePage from './pages/ArticleCreatePage';
import ArticleDetailPage from './pages/ArticleDetailPage';
import ArticleEditPage from './pages/ArticleEditPage';
import ArticlesPage from './pages/ArticlesPage';
import AssistantPage from './pages/AssistantPage';
import BookmarksPage from './pages/BookmarksPage';
import CategoriesPage from './pages/CategoriesPage';
import CollectionDetailPage from './pages/CollectionDetailPage';
import CollectionsPage from './pages/CollectionsPage';
import DashboardPage from './pages/DashboardPage';
import HomePage from './pages/HomePage';
import ForgotPasswordPage from './pages/ForgotPasswordPage';
import HealthPage from './pages/HealthPage';
import LandingPage from './pages/LandingPage';
import LoginPage from './pages/LoginPage';
import NotFoundPage from './pages/NotFoundPage';
import NotificationsPage from './pages/NotificationsPage';
import ProfilePage from './pages/ProfilePage';
import ResetPasswordPage from './pages/ResetPasswordPage';
import ReviewQueuePage from './pages/ReviewQueuePage';
import SearchPage from './pages/SearchPage';
import TrashPage from './pages/TrashPage';
import UsersPage from './pages/UsersPage';
import VersionHistoryPage from './pages/VersionHistoryPage';
import { ADMIN_ROLES, CONTRIBUTOR_ROLES } from './utils/permissions';

export default function App() {
  return (
    <Routes>
      <Route path="/welcome" element={<LandingPage />} />
      <Route
        path="/login"
        element={
          <PublicOnlyRoute>
            <LoginPage />
          </PublicOnlyRoute>
        }
      />
      <Route
        path="/forgot-password"
        element={
          <PublicOnlyRoute>
            <ForgotPasswordPage />
          </PublicOnlyRoute>
        }
      />
      <Route
        path="/reset-password"
        element={
          <PublicOnlyRoute>
            <ResetPasswordPage />
          </PublicOnlyRoute>
        }
      />
      <Route
        element={
          <ProtectedRoute>
            <MainLayout />
          </ProtectedRoute>
        }
      >
        <Route index element={<HomePage />} />
        <Route path="dashboard" element={<DashboardPage />} />
        <Route path="articles" element={<ArticlesPage />} />
        <Route
          path="articles/new"
          element={
            <ProtectedRoute roles={CONTRIBUTOR_ROLES}>
              <ArticleCreatePage />
            </ProtectedRoute>
          }
        />
        <Route path="articles/:id" element={<ArticleDetailPage />} />
        <Route
          path="articles/:id/edit"
          element={
            <ProtectedRoute roles={CONTRIBUTOR_ROLES}>
              <ArticleEditPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="articles/:id/versions"
          element={
            <ProtectedRoute roles={CONTRIBUTOR_ROLES}>
              <VersionHistoryPage />
            </ProtectedRoute>
          }
        />
        <Route path="search" element={<SearchPage />} />
        <Route path="ask" element={<AssistantPage />} />
        <Route path="assistant" element={<Navigate to="/ask" replace />} />
        <Route path="activity" element={<ActivityPage />} />
        <Route path="notifications" element={<NotificationsPage />} />
        <Route path="bookmarks" element={<BookmarksPage />} />
        <Route
          path="reviews"
          element={
            <ProtectedRoute roles={CONTRIBUTOR_ROLES}>
              <ReviewQueuePage />
            </ProtectedRoute>
          }
        />
        <Route
          path="analytics"
          element={
            <ProtectedRoute roles={CONTRIBUTOR_ROLES}>
              <AnalyticsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="health"
          element={
            <ProtectedRoute roles={CONTRIBUTOR_ROLES}>
              <HealthPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="admin"
          element={
            <ProtectedRoute roles={ADMIN_ROLES}>
              <AdminPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="trash"
          element={
            <ProtectedRoute roles={ADMIN_ROLES}>
              <TrashPage />
            </ProtectedRoute>
          }
        />
        <Route path="categories" element={<CategoriesPage />} />
        <Route path="collections" element={<CollectionsPage />} />
        <Route path="collections/:id" element={<CollectionDetailPage />} />
        <Route path="profile" element={<ProfilePage />} />
        <Route
          path="users"
          element={
            <ProtectedRoute roles={ADMIN_ROLES}>
              <UsersPage />
            </ProtectedRoute>
          }
        />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
