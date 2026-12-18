import { Layout } from './components/Layout.jsx';
import { RequireAuth } from './components/RequireAuth.jsx';
import { AuditPage } from './pages/AuditPage.jsx';
import { ConflictsPage } from './pages/ConflictsPage.jsx';
import { DashboardPage } from './pages/DashboardPage.jsx';
import { DocumentDetailPage } from './pages/DocumentDetailPage.jsx';
import { DocumentsPage } from './pages/DocumentsPage.jsx';
import { LoginPage } from './pages/LoginPage.jsx';
import { RegisterPage } from './pages/RegisterPage.jsx';
import { LandingPage } from './pages/LandingPage.jsx';
import { DemoPage } from './pages/DemoPage.jsx';
import { DocsPage } from './pages/DocsPage.jsx';
import { LetterDetailPage } from './pages/LetterDetailPage.jsx';
import { LettersPage } from './pages/LettersPage.jsx';
import { QuestionsPage } from './pages/QuestionsPage.jsx';
import { QuestionPage } from './pages/QuestionPage.jsx';
import { UsersPage } from './pages/UsersPage.jsx';
import { NotFoundPage, RouteErrorPage } from './pages/ErrorPages.jsx';
import { StatusPage } from './pages/StatusPage.jsx';

export const routes = [
  { path: '/welcome', element: <LandingPage />, errorElement: <RouteErrorPage /> },
  { path: '/docs', element: <DocsPage />, errorElement: <RouteErrorPage /> },
  { path: '/demo', element: <DemoPage />, errorElement: <RouteErrorPage /> },
  { path: '/login', element: <LoginPage />, errorElement: <RouteErrorPage /> },
  { path: '/register', element: <RegisterPage />, errorElement: <RouteErrorPage /> },
  {
    element: <RequireAuth />,
    errorElement: <RouteErrorPage />,
    children: [
      {
        path: '/',
        element: <Layout />,
        children: [
          { index: true, element: <DashboardPage /> },
          { path: 'letters', element: <LettersPage /> },
          { path: 'letters/:id', element: <LetterDetailPage /> },
          { path: 'questions', element: <QuestionsPage /> },
          { path: 'conflicts', element: <ConflictsPage /> },
          { path: 'questions/:id', element: <QuestionPage /> },
          { path: 'documents', element: <DocumentsPage /> },
          { path: 'documents/:id', element: <DocumentDetailPage /> },
          { path: 'audit', element: <AuditPage /> },
          { path: 'users', element: <UsersPage /> },
          { path: 'status', element: <StatusPage /> },
          { path: '*', element: <NotFoundPage /> },
        ],
      },
    ],
  },
];
