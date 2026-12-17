import { Layout } from './components/Layout.jsx';
import { RequireAuth } from './components/RequireAuth.jsx';
import { AuditPage } from './pages/AuditPage.jsx';
import { LoginPage } from './pages/LoginPage.jsx';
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
          {
            path: 'letters',
            element: (
              <SectionPage
                title="Letters"
                description="Letters from health authorities, split into questions."
                emptyTitle="No letters yet"
                emptyMessage="Uploaded regulator letters will appear here."
              />
            ),
          },
          {
            path: 'questions',
            element: (
              <SectionPage
                title="Questions"
                description="Questions to answer, with assignee, status, and deadline."
                emptyTitle="No questions yet"
                emptyMessage="Questions appear after a letter has been split."
              />
            ),
          },
          {
            path: 'documents',
            element: (
              <SectionPage
                title="Documents"
                description="The dossier documents that answers cite."
                emptyTitle="No documents yet"
                emptyMessage="Uploaded PDF and DOCX documents will appear here with their processing status."
              />
            ),
          },
          { path: 'audit', element: <AuditPage /> },
          { path: 'status', element: <StatusPage /> },
          { path: '*', element: <NotFoundPage /> },
        ],
      },
    ],
  },
];
