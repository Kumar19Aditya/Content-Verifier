import { useState } from 'react';
import { Link } from 'react-router';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  createProduct,
  fetchDocumentTypes,
  fetchDocuments,
  fetchProducts,
  uploadDocument,
} from '../lib/api.js';
import { hasPermission, useMe } from '../lib/auth.js';
import { formatBytes, formatUtc } from '../lib/format.js';
import { PageHeader } from '../components/PageHeader.jsx';
import { EmptyState, ErrorState, LoadingState } from '../components/States.jsx';
import { JobProgress, StatusBadge } from '../components/StatusBadge.jsx';
import { Button } from '../components/ui/Button.jsx';
import { Card } from '../components/ui/Card.jsx';
import { inputClass } from '../components/ui/Field.jsx';
import { FileUp } from 'lucide-react';

const ACTIVE = new Set(['queued', 'processing']);

function CreateProductForm() {
  const queryClient = useQueryClient();
  const [name, setName] = useState('');
  const create = useMutation({
    mutationFn: () => createProduct({ name, description: '' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['products'] }),
  });
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        create.mutate();
      }}
      className="mt-4 flex items-end justify-center gap-2"
    >
      <label className="text-left text-sm">
        Product name
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          required
          className="mt-1 block rounded-md border border-slate-300 px-2 py-1.5 text-sm"
        />
      </label>
      <button
        type="submit"
        disabled={create.isPending}
        className="rounded-md bg-blue-700 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
      >
        Create product
      </button>
      {create.isError && <p className="text-sm text-red-700">{create.error.message}</p>}
    </form>
  );
}

function UploadPanel({ productId }) {
  const queryClient = useQueryClient();
  const types = useQuery({ queryKey: ['documentTypes'], queryFn: fetchDocumentTypes });
  const [file, setFile] = useState(null);
  const [title, setTitle] = useState('');
  const [docType, setDocType] = useState('clinical');
  const [inputKey, setInputKey] = useState(0);
  const upload = useMutation({
    mutationFn: () => uploadDocument({ file, productId, docType, title: title.trim() }),
    onSuccess: () => {
      setFile(null);
      setTitle('');
      setInputKey((k) => k + 1);
      queryClient.invalidateQueries({ queryKey: ['documents'] });
    },
  });
  const duplicate = upload.error?.code === 'duplicate_document' ? upload.error.details : null;

  return (
    <Card aria-label="Upload a document" className="mb-6 p-5">
      <div className="flex items-center gap-3">
        <span className="grid h-9 w-9 place-items-center rounded-xl bg-brand-50 text-brand-700">
          <FileUp className="h-4 w-4" aria-hidden="true" />
        </span>
        <h2 className="font-semibold">Upload a document</h2>
      </div>
      <p className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900 ring-1 ring-amber-100">
        Upload only public or synthetic documents. Their text is later sent to the Groq API on its
        free plan. PDF or DOCX, up to 25 MB; files with macros, scripts, or encryption are refused.
      </p>
      <form
        className="mt-3 grid gap-3 md:grid-cols-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (file) upload.mutate();
        }}
      >
        <label className="text-sm md:col-span-2">
          File
          <input
            key={inputKey}
            type="file"
            accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            className="mt-1.5 block w-full text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-brand-50 file:px-3 file:py-2 file:font-medium file:text-brand-700"
          />
        </label>
        <label className="text-sm">
          Title <span className="text-slate-500">(optional)</span>
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="From the file name"
            className={inputClass}
          />
        </label>
        <label className="text-sm">
          Type
          <select
            value={docType}
            onChange={(e) => setDocType(e.target.value)}
            className={inputClass}
          >
            {(types.data?.doc_types ?? ['clinical']).map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </label>
        <div className="md:col-span-4">
          <Button type="submit" icon={FileUp} disabled={!file} loading={upload.isPending}>
            {upload.isPending ? 'Uploading…' : 'Upload'}
          </Button>
          <span className="ml-3 text-xs text-slate-500">
            Same title as an existing document = a new version.
          </span>
        </div>
      </form>
      {upload.isSuccess && (
        <p role="status" className="mt-3 text-sm text-green-800">
          Uploaded “{upload.data.document.title}” (version {upload.data.document.version}). It is
          queued for processing.
        </p>
      )}
      {upload.isError && (
        <p role="alert" className="mt-3 text-sm text-red-700">
          {upload.error.message}{' '}
          {duplicate && (
            <Link to={`/documents/${duplicate.document_id}`} className="underline">
              Open the existing document
            </Link>
          )}
        </p>
      )}
    </Card>
  );
}

function DocumentsTable({ documents }) {
  return (
    <div className="card overflow-x-auto">
      <table className="min-w-full divide-y divide-slate-100 text-sm">
        <thead className="bg-slate-50/80 text-left text-xs font-semibold text-slate-500">
          <tr>
            <th className="px-3 py-2">Title</th>
            <th className="px-3 py-2">Version</th>
            <th className="px-3 py-2">Type</th>
            <th className="px-3 py-2">Status</th>
            <th className="px-3 py-2">Pages</th>
            <th className="px-3 py-2">Passages</th>
            <th className="px-3 py-2">Size</th>
            <th className="px-3 py-2">Uploaded</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 align-top">
          {documents.map((d) => (
            <tr
              key={d.id}
              className={`align-top transition hover:bg-slate-50/70 ${d.is_current || d.status !== 'ready' ? '' : 'text-slate-500'}`}
            >
              <td className="px-3 py-2">
                <Link
                  to={`/documents/${d.id}`}
                  className="font-medium text-slate-900 hover:text-brand-700"
                >
                  {d.title}
                </Link>
                <span className="block text-xs text-slate-500">{d.filename}</span>
                {d.warnings.length > 0 && (
                  <span className="mt-1 block text-xs text-amber-800">
                    ⚠ {d.warnings.length} warning{d.warnings.length > 1 ? 's' : ''}
                  </span>
                )}
              </td>
              <td className="px-3 py-2 text-xs">
                v{d.version}{' '}
                {d.is_current ? (
                  <span className="rounded bg-green-50 px-1.5 py-0.5 font-semibold text-green-800">
                    current
                  </span>
                ) : (
                  d.superseded_by && <span className="text-slate-500">superseded</span>
                )}
              </td>
              <td className="px-3 py-2 text-xs">{d.doc_type}</td>
              <td className="px-3 py-2">
                <StatusBadge status={d.status} />
                <JobProgress job={d.job} />
                {d.status === 'failed' && (
                  <span className="mt-1 block max-w-xs text-xs text-red-700">{d.error}</span>
                )}
              </td>
              <td className="px-3 py-2 text-xs">
                {d.page_count ?? '—'}
                {d.pages_without_text.length > 0 && (
                  <span className="block text-amber-800">
                    no text: p. {d.pages_without_text.join(', ')}
                  </span>
                )}
              </td>
              <td className="px-3 py-2 text-xs">{d.chunk_count ?? '—'}</td>
              <td className="px-3 py-2 text-xs">{formatBytes(d.size)}</td>
              <td className="px-3 py-2 text-xs whitespace-nowrap">{formatUtc(d.uploaded_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function DocumentsPage() {
  const { data: user } = useMe();
  const [chosen, setChosen] = useState('');
  const [currentOnly, setCurrentOnly] = useState(false);
  const products = useQuery({ queryKey: ['products'], queryFn: fetchProducts });
  const productId = chosen || products.data?.products?.[0]?.id || '';
  const documents = useQuery({
    queryKey: ['documents', productId, currentOnly],
    queryFn: ({ signal }) => fetchDocuments({ productId, currentOnly, signal }),
    enabled: Boolean(productId),
    refetchInterval: (query) =>
      query.state.data?.documents?.some((d) => ACTIVE.has(d.status)) ? 2000 : false,
  });
  const canUpload = hasPermission(user, 'document.upload');

  if (products.isPending) return <LoadingState label="Loading products…" />;
  if (products.isError)
    return (
      <ErrorState
        title="Could not load products"
        error={products.error}
        onRetry={() => products.refetch()}
      />
    );
  if (products.data.products.length === 0) {
    return (
      <>
        <PageHeader title="Documents" />
        <EmptyState
          title="No products yet"
          message={
            hasPermission(user, 'product.manage')
              ? 'Create the product these documents belong to.'
              : 'A coordinator needs to create a product first.'
          }
          action={hasPermission(user, 'product.manage') ? <CreateProductForm /> : null}
        />
      </>
    );
  }

  const list = documents.data?.documents ?? [];
  return (
    <>
      <PageHeader
        eyebrow="Dossier"
        title="Documents"
        description="The dossier documents that answers cite. Status updates live."
        actions={
          <div className="flex items-center gap-3 text-sm">
            <label>
              Product{' '}
              <select
                value={productId}
                onChange={(e) => setChosen(e.target.value)}
                className="ml-1 rounded-md border border-slate-300 bg-white px-2 py-1"
              >
                {products.data.products.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex items-center gap-1">
              <input
                type="checkbox"
                checked={currentOnly}
                onChange={(e) => setCurrentOnly(e.target.checked)}
              />
              Current versions only
            </label>
          </div>
        }
      />
      {canUpload && <UploadPanel productId={productId} />}
      {documents.isPending ? (
        <LoadingState label="Loading documents…" />
      ) : documents.isError ? (
        <ErrorState
          title="Could not load documents"
          error={documents.error}
          onRetry={() => documents.refetch()}
        />
      ) : list.length === 0 ? (
        <EmptyState
          title="No documents yet"
          message={
            canUpload
              ? 'Upload the first PDF or DOCX above.'
              : 'A coordinator uploads the dossier documents.'
          }
        />
      ) : (
        <DocumentsTable documents={list} />
      )}
    </>
  );
}
