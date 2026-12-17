import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it } from 'vitest';
import { USERS, jsonResponse, renderAt, signedInAs } from './render.jsx';

const PRODUCTS = { products: [{ id: 'p1', name: 'Examplinib', description: '' }] };
const TYPES = { doc_types: ['clinical', 'safety', 'labeling'] };

const doc = (extra = {}) => ({
  id: 'd1',
  product_id: 'p1',
  title: 'EXM-301 Clinical Study Report Synopsis',
  doc_type: 'clinical',
  version: 1,
  is_current: true,
  supersedes: null,
  superseded_by: null,
  filename: 'EXM-301.pdf',
  file_kind: 'pdf',
  size: 6619,
  file_hash: 'a'.repeat(64),
  status: 'ready',
  error: null,
  warnings: [],
  page_count: 3,
  pages_without_text: [],
  page_numbers_estimated: false,
  chunk_count: 9,
  uploaded_by: 'coordinator@example.test',
  uploaded_at: '2026-12-17T10:00:00.000Z',
  processed_at: '2026-12-17T10:00:05.000Z',
  job_id: 'j1',
  ...extra,
});

afterEach(() => {
  document.cookie = 'ha_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/';
});

describe('documents library', () => {
  it('lists documents with version, status, live progress, and scanned-page warnings', async () => {
    signedInAs(USERS.expert, {
      'GET /api/products': () => jsonResponse(PRODUCTS),
      'GET /api/documents': () =>
        jsonResponse({
          documents: [
            doc(),
            doc({
              id: 'd2',
              title: 'Certificate of Analysis',
              pages_without_text: [2],
              warnings: ['No extractable text on page(s) 2'],
            }),
            doc({
              id: 'd3',
              title: 'Risk Management Plan',
              status: 'processing',
              chunk_count: null,
              job: {
                status: 'running',
                attempts: 2,
                progress: { stage: 'indexing', done: 32, total: 64 },
              },
            }),
          ],
        }),
    });
    renderAt('/documents');
    const table = await screen.findByRole('table');
    expect(within(table).getByText('EXM-301 Clinical Study Report Synopsis')).toBeInTheDocument();
    expect(within(table).getAllByText('current')).toHaveLength(3);
    expect(within(table).getByText('no text: p. 2')).toBeInTheDocument();
    expect(within(table).getByText(/Indexing · 32\/64 · attempt 2/)).toBeInTheDocument();
    // Experts can read but not upload.
    expect(screen.queryByRole('region', { name: 'Upload a document' })).not.toBeInTheDocument();
  });

  it('uploads a file as multipart with the CSRF token', async () => {
    document.cookie = 'ha_csrf=tok-9; path=/';
    let uploaded = null;
    const fetchMock = signedInAs(USERS.coordinator, {
      'GET /api/products': () => jsonResponse(PRODUCTS),
      'GET /api/documents/types': () => jsonResponse(TYPES),
      'GET /api/documents': () => jsonResponse({ documents: [] }),
      'POST /api/documents': (_url, init) => {
        uploaded = init;
        return jsonResponse({ document: doc({ status: 'queued' }) }, 201);
      },
    });
    renderAt('/documents');
    const panel = await screen.findByRole('region', { name: 'Upload a document' });
    expect(within(panel).getByText(/only public or synthetic documents/i)).toBeInTheDocument();
    const file = new File(['%PDF-1.4'], 'study.pdf', { type: 'application/pdf' });
    await userEvent.upload(within(panel).getByLabelText('File'), file);
    await userEvent.selectOptions(within(panel).getByLabelText('Type'), 'safety');
    await userEvent.click(within(panel).getByRole('button', { name: 'Upload' }));
    expect(await within(panel).findByRole('status')).toHaveTextContent('queued for processing');
    expect(uploaded.headers['X-CSRF-Token']).toBe('tok-9');
    expect(uploaded.body.get('file').name).toBe('study.pdf');
    expect(uploaded.body.get('product_id')).toBe('p1');
    expect(uploaded.body.get('doc_type')).toBe('safety');
    expect(fetchMock).toHaveBeenCalled();
  });

  it('explains a duplicate upload and links to the existing document', async () => {
    signedInAs(USERS.coordinator, {
      'GET /api/products': () => jsonResponse(PRODUCTS),
      'GET /api/documents/types': () => jsonResponse(TYPES),
      'GET /api/documents': () => jsonResponse({ documents: [doc()] }),
      'POST /api/documents': () =>
        jsonResponse(
          {
            error: {
              code: 'duplicate_document',
              message: "This exact file was already uploaded as 'EXM-301' version 1.",
              details: { document_id: 'd1', title: 'EXM-301', version: 1 },
              request_id: 'r',
            },
          },
          409,
        ),
    });
    renderAt('/documents');
    const panel = await screen.findByRole('region', { name: 'Upload a document' });
    await userEvent.upload(
      within(panel).getByLabelText('File'),
      new File(['x'], 'again.pdf', { type: 'application/pdf' }),
    );
    await userEvent.click(within(panel).getByRole('button', { name: 'Upload' }));
    const alert = await within(panel).findByRole('alert');
    expect(alert).toHaveTextContent('already uploaded');
    expect(within(alert).getByRole('link', { name: 'Open the existing document' })).toHaveAttribute(
      'href',
      '/documents/d1',
    );
  });

  it('offers coordinators a product form when there are no products', async () => {
    signedInAs(USERS.coordinator, {
      'GET /api/products': () => jsonResponse({ products: [] }),
    });
    renderAt('/documents');
    expect(await screen.findByText('No products yet')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Create product' })).toBeInTheDocument();
  });

  it('shows an empty state when the product has no documents', async () => {
    signedInAs(USERS.expert, {
      'GET /api/products': () => jsonResponse(PRODUCTS),
      'GET /api/documents': () => jsonResponse({ documents: [] }),
    });
    renderAt('/documents');
    expect(await screen.findByText('No documents yet')).toBeInTheDocument();
  });
});

describe('document detail', () => {
  it('shows warnings, versions, and indexed passages', async () => {
    signedInAs(USERS.coordinator, {
      'GET /api/documents/d2': () =>
        jsonResponse({
          document: doc({
            id: 'd2',
            version: 2,
            warnings: ['No extractable text on page(s) 2 (likely scanned).'],
            pages_without_text: [2],
          }),
          versions: [
            { id: 'd2', version: 2, status: 'ready', is_current: true },
            { id: 'd1', version: 1, status: 'ready', is_current: false },
          ],
        }),
      'GET /api/documents/d2/chunks': () =>
        jsonResponse({
          chunks: [
            {
              _id: 'd2:00000',
              position: 0,
              kind: 'table',
              page_start: 1,
              page_end: 1,
              token_count: 40,
              section_path: ['Report', '3. Efficacy'],
              text: '3. Efficacy\n| ORR | 42.0% |',
            },
          ],
        }),
    });
    renderAt('/documents/d2');
    expect(await screen.findByText(/likely scanned/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'v1' })).toHaveAttribute('href', '/documents/d1');
    expect(await screen.findByText(/\| ORR \| 42.0% \|/)).toBeInTheDocument();
    expect(screen.getByText(/Report › 3. Efficacy/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Reprocess' })).toBeInTheDocument();
  });

  it('shows why processing failed', async () => {
    signedInAs(USERS.expert, {
      'GET /api/documents/d9': () =>
        jsonResponse({
          document: doc({ id: 'd9', status: 'failed', error: 'The PDF is encrypted.' }),
          versions: [{ id: 'd9', version: 1, status: 'failed', is_current: false }],
        }),
    });
    renderAt('/documents/d9');
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Processing failed: The PDF is encrypted.',
    );
    await waitFor(() => expect(screen.getByText('Not indexed yet')).toBeInTheDocument());
    expect(screen.queryByRole('button', { name: 'Reprocess' })).not.toBeInTheDocument();
  });
});
