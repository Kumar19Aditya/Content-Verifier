import { Layout } from './components/Layout.jsx';
import { RequireAuth } from './components/RequireAuth.jsx';
import { AuditPage } from './pages/AuditPage.jsx';
import { ConflictsPage } from './pages/ConflictsPage.jsx';
import { DocumentDetailPage } from './pages/DocumentDetailPage.jsx';
import { DocumentsPage } from './pages/DocumentsPage.jsx';
import { LoginPage } from './pages/LoginPage.jsx';
import { LetterDetailPage } from './pages/LetterDetailPage.jsx';
import { LettersPage } from './pages/LettersPage.jsx';
import { QuestionsPage } from './pages/QuestionsPage.jsx';
import { QuestionPage } from './pages/QuestionPage.jsx';
import { NotFoundPage, RouteErrorPage } from './pages/ErrorPages.jsx';
import { SectionPage } from './pages/SectionPage.jsx';
import { StatusPage } from './pages/StatusPage.jsx';

export const routes = [
  { path: '/login', element: <LoginPage />, errorElement: <RouteErrorPage /> },
  {
    element: <RequireAuth />,
    errorElement: <RouteErrorPage />,
    children: [
      {
        path: '/',
        element: <Layout />,
        children: [
          {
            index: true,
            element: (
              <SectionPage
                title="Dashboard"
                description="Questions by status, upcoming deadlines, and topic mix."
                emptyTitle="Nothing to show yet"
                emptyMessage="The dashboard fills in once letters have been uploaded and split into questions."
              />
            ),
          },
          { path: 'letters', element: <LettersPage /> },
          { path: 'letters/:id', element: <LetterDetailPage /> },
          { path: 'questions', element: <QuestionsPage /> },
          { path: 'conflicts', element: <ConflictsPage /> },
          { path: 'questions/:id', element: <QuestionPage /> },
          { path: 'documents', element: <DocumentsPage /> },
          { path: 'documents/:id', element: <DocumentDetailPage /> },
          { path: 'audit', element: <AuditPage /> },
          { path: 'status', element: <StatusPage /> },
          { path: '*', element: <NotFoundPage /> },
        ],
      },
    ],
  },
];
