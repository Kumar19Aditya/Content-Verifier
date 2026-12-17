import { PageHeader } from '../components/PageHeader.jsx';
import { EmptyState } from '../components/States.jsx';

/** A section whose data does not exist yet: shows its purpose and an empty state. */
export function SectionPage({ title, description, emptyTitle, emptyMessage }) {
  return (
    <>
      <PageHeader title={title} description={description} />
      <EmptyState title={emptyTitle} message={emptyMessage} />
    </>
  );
}
