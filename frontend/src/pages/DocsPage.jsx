import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router';
import { motion, useScroll, useSpring } from 'motion/react';
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ClipboardCheck,
  Compass,
  FileStack,
  Gauge,
  HelpCircle,
  History,
  Info,
  Lightbulb,
  ListTree,
  PenLine,
  PlayCircle,
  Scale,
  Search,
  ShieldCheck,
  Sparkles,
  UserPlus,
} from 'lucide-react';
import { PublicFooter } from '../components/public/PublicFooter.jsx';
import { PublicHeader } from '../components/public/PublicHeader.jsx';

const CALLOUT = {
  tip: { icon: Lightbulb, cls: 'bg-emerald-50 text-emerald-900 ring-emerald-200', label: 'Tip' },
  note: { icon: Info, cls: 'bg-sky-50 text-sky-900 ring-sky-200', label: 'Good to know' },
  warn: {
    icon: AlertTriangle,
    cls: 'bg-amber-50 text-amber-900 ring-amber-200',
    label: 'Important',
  },
};

function Callout({ kind = 'note', children }) {
  const { icon: Icon, cls, label } = CALLOUT[kind];
  return (
    <div className={`my-5 flex gap-3 rounded-xl p-4 text-sm leading-relaxed ring-1 ${cls}`}>
      <Icon className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
      <div>
        <p className="font-semibold">{label}</p>
        <div className="mt-0.5">{children}</div>
      </div>
    </div>
  );
}

function Steps({ items }) {
  return (
    <ol className="my-5 space-y-3">
      {items.map((item, i) => (
        <li key={item} className="flex gap-3">
          <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-brand-600 text-xs font-bold text-white">
            {i + 1}
          </span>
          <span className="pt-0.5 text-slate-700">{item}</span>
        </li>
      ))}
    </ol>
  );
}

function Terms({ items }) {
  return (
    <dl className="my-5 grid gap-3 sm:grid-cols-2">
      {items.map(([term, meaning]) => (
        <div key={term} className="rounded-xl border border-slate-200 bg-white p-4">
          <dt className="font-semibold text-slate-900">{term}</dt>
          <dd className="mt-1 text-sm text-slate-600">{meaning}</dd>
        </div>
      ))}
    </dl>
  );
}

function Flow({ items }) {
  return (
    <div className="my-5 flex flex-wrap items-center gap-2">
      {items.map((s, i) => (
        <span key={s} className="flex items-center gap-2">
          <span
            className={`rounded-full px-3 py-1 text-xs font-semibold ${
              i === items.length - 1
                ? 'bg-emerald-100 text-emerald-800'
                : 'bg-brand-50 text-brand-700 ring-1 ring-brand-100'
            }`}
          >
            {s}
          </span>
          {i < items.length - 1 && (
            <ArrowRight className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
          )}
        </span>
      ))}
    </div>
  );
}

const P = ({ children }) => <p className="my-3 leading-relaxed text-slate-700">{children}</p>;
const B = ({ children }) => <strong className="font-semibold text-slate-900">{children}</strong>;

const SECTIONS = [
  {
    id: 'welcome',
    title: 'Welcome',
    icon: Compass,
    keywords: 'introduction overview what is',
    body: (
      <>
        <P>
          When a medicine is being reviewed, the health authority (for example the FDA or EMA) sends
          letters full of questions. Answering them means hunting through hundreds of pages for
          proof, writing careful replies, and getting them approved.
        </P>
        <P>
          <B>HA Question Copilot</B> helps with that work. It reads the letter, lists each question,
          finds the passages in your documents that answer it, and writes a first draft where every
          sentence shows where it came from. Your team then checks, edits, approves, and signs.
        </P>
        <Callout kind="note">
          The app is an assistant, not a decision maker. It never approves anything and never sends
          anything to a regulator. People do that.
        </Callout>
      </>
    ),
  },
  {
    id: 'terms',
    title: 'Key words explained',
    icon: BookOpen,
    keywords: 'glossary terms definitions vocabulary',
    body: (
      <>
        <P>A few words you will see everywhere in the app:</P>
        <Terms
          items={[
            ['Health authority', 'The government body that reviews medicines, such as the FDA.'],
            ['Letter', 'A document from the health authority that contains questions.'],
            ['Question', 'One thing the authority wants answered. A letter usually has several.'],
            ['Evidence', 'A passage in your own documents that helps answer a question.'],
            ['Citation', 'A small numbered link in an answer that points to its evidence.'],
            ['Draft', 'A proposed answer. It is not final until an approver signs it.'],
            ['Contradiction', 'Two of your documents saying different things about the same fact.'],
            ['Audit log', 'A permanent record of who changed what, and when.'],
          ]}
        />
      </>
    ),
  },
  {
    id: 'account',
    title: 'Getting an account',
    icon: UserPlus,
    keywords: 'register sign up login password role approve',
    body: (
      <>
        <Steps
          items={[
            'Click Register at the top of any page.',
            'Enter your name, work email, and a password of at least 12 characters.',
            'Wait for an administrator to approve your request. They also choose your role.',
            'Sign in with your email and password.',
          ]}
        />
        <P>Your role decides what you can do:</P>
        <div className="my-5 overflow-x-auto rounded-xl border border-slate-200 bg-white">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs font-semibold text-slate-500">
              <tr>
                <th className="px-4 py-3">Role</th>
                <th className="px-4 py-3">What they do</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-slate-700">
              <tr>
                <td className="px-4 py-3 font-semibold">Coordinator</td>
                <td className="px-4 py-3">
                  Uploads documents and letters, checks and assigns questions, exports approved
                  answers.
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3 font-semibold">Expert</td>
                <td className="px-4 py-3">
                  Creates and edits drafts, resolves contradictions, sends drafts for review.
                </td>
              </tr>
              <tr>
                <td className="px-4 py-3 font-semibold">Approver</td>
                <td className="px-4 py-3">Reviews drafts, approves or returns them, and signs.</td>
              </tr>
              <tr>
                <td className="px-4 py-3 font-semibold">Admin</td>
                <td className="px-4 py-3">
                  Approves new accounts, sets roles, reads the audit log.
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <Callout kind="tip">Forgot your password? Ask an administrator to reset it.</Callout>
      </>
    ),
  },
  {
    id: 'tour',
    title: 'A tour of the screens',
    icon: Sparkles,
    keywords: 'dashboard menu navigation pages screens',
    body: (
      <>
        <P>The menu on the left (or behind the ☰ button on a phone) takes you to:</P>
        <Terms
          items={[
            [
              'Dashboard',
              'Where every question stands, what is due soon, and how long each stage takes.',
            ],
            ['Letters', 'Regulator letters you have uploaded, and the questions found in each.'],
            [
              'Questions',
              'Every question in one list. Filter by status, topic, or who it is assigned to.',
            ],
            ['Contradictions', 'Places where your documents disagree, waiting for a decision.'],
            ['Documents', 'Your uploaded files and whether they are ready to search.'],
            ['Users (admins)', 'Account requests, roles, and turning accounts on or off.'],
            ['Audit log (admins)', 'The permanent record of every change.'],
            ['System status', 'Whether the database, search, and AI connection are working.'],
          ]}
        />
        <Callout kind="note">
          The meter at the top right shows how much of today’s free AI allowance is left.
        </Callout>
      </>
    ),
  },
  {
    id: 'documents',
    title: 'Step 1: Add your documents',
    icon: FileStack,
    keywords: 'upload pdf word docx files index',
    body: (
      <>
        <P>
          The app can only answer from documents it has. Coordinators upload them on the{' '}
          <B>Documents</B> page.
        </P>
        <Steps
          items={[
            'Open Documents and choose the product.',
            'Drag PDF or Word (.docx) files onto the upload area. Each file can be up to 25 MB.',
            'Wait for the status to change to ready. The app is reading the file and splitting it into short passages it can search.',
          ]}
        />
        <Callout kind="warn">
          Only upload public or synthetic (made-up) documents. Text is sent to an online AI service
          to write drafts.
        </Callout>
        <Callout kind="note">
          Files are checked before they are accepted. PDFs with hidden scripts and broken files are
          refused. Any instructions written inside a document are treated as plain text and never
          followed.
        </Callout>
      </>
    ),
  },
  {
    id: 'letters',
    title: 'Step 2: Add a regulator letter',
    icon: ListTree,
    keywords: 'letter split questions topics assign',
    body: (
      <>
        <Steps
          items={[
            'Open Letters and upload the letter (PDF or Word), with the date your response is due.',
            'The app reads it and lists each separate question with a topic, such as Quality or Clinical. This takes a minute or two.',
            'Check the list. Coordinators can fix the wording or topic of any question.',
            'Assign each question to an expert.',
          ]}
        />
        <Callout kind="tip">
          The original wording of every question is kept, so you can always compare it with the
          letter.
        </Callout>
      </>
    ),
  },
  {
    id: 'drafting',
    title: 'Step 3: Draft an answer',
    icon: PenLine,
    keywords: 'draft generate answer evidence insufficient',
    body: (
      <>
        <P>
          Experts open a question and click <B>Draft answer</B>. The app searches your documents,
          picks the best evidence, and writes a draft.
        </P>
        <P>
          Each sentence ends with a small number, like{' '}
          <sup className="rounded bg-brand-100 px-1 text-[10px] font-bold text-brand-700">1</sup>.
          That is its citation.
        </P>
        <Callout kind="note">
          If your documents do not contain enough evidence, the app says{' '}
          <B>“Not enough evidence”</B> instead of making something up. That is on purpose.
        </Callout>
        <P>You can edit the draft freely. Every saved version is kept.</P>
      </>
    ),
  },
  {
    id: 'citations',
    title: 'Step 4: Check the sources',
    icon: Search,
    keywords: 'citation source quote number check verify',
    body: (
      <>
        <P>
          Click any citation number to open the exact passage, with its file name and page. You do
          not have to trust the draft: you can see the proof.
        </P>
        <P>
          Before you even look, the app has already run its own checks, using ordinary code rather
          than AI:
        </P>
        <ul className="my-4 space-y-2">
          {[
            'Every quoted sentence really appears in the cited passage.',
            'Every number (doses, months, percentages) matches the source.',
          ].map((t) => (
            <li key={t} className="flex gap-2 text-slate-700">
              <CheckCircle2
                className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600"
                aria-hidden="true"
              />{' '}
              {t}
            </li>
          ))}
        </ul>
        <P>Anything that fails a check is clearly marked so you can fix it.</P>
      </>
    ),
  },
  {
    id: 'contradictions',
    title: 'Step 5: Resolve contradictions',
    icon: Scale,
    keywords: 'contradiction conflict disagree resolve block',
    body: (
      <>
        <P>
          Sometimes two documents disagree, for example one says the shelf life is 24 months and
          another says 18. The app finds these and lists them on the <B>Contradictions</B> page.
        </P>
        <P>
          A <B>serious</B> contradiction blocks approval of the affected answers. An expert or
          approver reads both passages, decides which is right, and writes a short reason.
        </P>
        <Callout kind="tip">
          Often the answer is simple: one document is an older version. Say so in the reason.
        </Callout>
      </>
    ),
  },
  {
    id: 'review',
    title: 'Step 6: Review, approve, and sign',
    icon: ClipboardCheck,
    keywords: 'review approve sign signature status workflow export',
    body: (
      <>
        <P>Every question moves through these stages:</P>
        <Flow
          items={['New', 'Assigned', 'Drafting', 'In review', 'Pending approval', 'Approved']}
        />
        <Steps
          items={[
            'The expert sends the draft for review.',
            'Reviewers can comment. The expert can return it to drafting to make changes.',
            'The expert sends it for approval.',
            'The approver approves and signs by re-entering their password, or returns it with a reason.',
          ]}
        />
        <P>
          When answers are approved, a coordinator or approver can download them as a Word file from
          the letter’s page, ready to send through your normal channels.
        </P>
        <Callout kind="warn">
          The app never sends anything to a regulator. Sending is always done by your team, outside
          the app.
        </Callout>
      </>
    ),
  },
  {
    id: 'audit',
    title: 'The audit log',
    icon: History,
    keywords: 'audit log history trail tamper',
    body: (
      <>
        <P>
          Every change to important data, such as an edit, a status change, or a signature, is
          written to the audit log at the same moment. It records who did it, when, what changed,
          and why.
        </P>
        <P>
          Each entry is linked to the one before it, like links in a chain. If anyone altered an old
          entry, the chain would break and the check would show it.
        </P>
      </>
    ),
  },
  {
    id: 'limits',
    title: 'AI usage limits',
    icon: Gauge,
    keywords: 'quota limit groq waiting usage',
    body: (
      <>
        <P>
          The app uses a free AI service that allows a limited number of requests per minute and per
          day. The meter at the top of the app shows what is left.
        </P>
        <P>
          When a limit is reached, work is not lost. Jobs wait, and carry on by themselves when the
          allowance returns. The <B>System status</B> page shows how many are waiting.
        </P>
      </>
    ),
  },
  {
    id: 'safety',
    title: 'Safety rules',
    icon: ShieldCheck,
    keywords: 'safety rules security privacy',
    body: (
      <>
        <ul className="my-4 space-y-2.5">
          {[
            'Weak evidence produces “not enough evidence”, never a guess.',
            'Quotes and numbers are checked by code, not by the AI.',
            'Instructions inside uploaded files are ignored.',
            'The AI cannot change a status, approve, or sign.',
            'Every important change is recorded in the audit log.',
            'The app runs only on your computer and never contacts a regulator.',
            'Use only public or synthetic documents.',
          ].map((t) => (
            <li key={t} className="flex gap-2 text-slate-700">
              <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-brand-600" aria-hidden="true" />{' '}
              {t}
            </li>
          ))}
        </ul>
      </>
    ),
  },
  {
    id: 'faq',
    title: 'Questions and answers',
    icon: HelpCircle,
    keywords: 'faq help problems',
    body: (
      <div className="my-4 space-y-3">
        {[
          [
            'I registered but cannot sign in.',
            'Your request is waiting for an administrator. You will be able to sign in once they approve it.',
          ],
          [
            'A document is stuck on “Processing”.',
            'Large files take a few minutes. If it shows Failed, open it to see why, then upload a fixed copy.',
          ],
          [
            'The draft says “Not enough evidence”.',
            'Upload the document that contains the answer, then draft again.',
          ],
          [
            'I cannot approve an answer.',
            'Check the Contradictions page. A serious contradiction blocks approval until it is resolved.',
          ],
          [
            'Can I undo an approval?',
            'An expert can send an approved answer back to review, with a reason. It is recorded in the audit log.',
          ],
        ].map(([q, a]) => (
          <details
            key={q}
            className="group rounded-xl border border-slate-200 bg-white p-4 open:shadow-sm"
          >
            <summary className="cursor-pointer list-none font-semibold text-slate-900 marker:hidden">
              <span className="flex items-center justify-between gap-3">
                {q}
                <ArrowRight
                  className="h-4 w-4 shrink-0 text-slate-400 transition group-open:rotate-90"
                  aria-hidden="true"
                />
              </span>
            </summary>
            <p className="mt-2 text-sm text-slate-600">{a}</p>
          </details>
        ))}
      </div>
    ),
  },
];

function useActiveSection(ids) {
  const [active, setActive] = useState(ids[0]);
  useEffect(() => {
    if (typeof IntersectionObserver === 'undefined') return undefined;
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries.filter((e) => e.isIntersecting);
        if (visible.length) setActive(visible[0].target.id);
      },
      { rootMargin: '-90px 0px -65% 0px' },
    );
    ids.forEach((id) => {
      const el = document.getElementById(id);
      if (el) observer.observe(el);
    });
    return () => observer.disconnect();
  }, [ids]);
  return active;
}

export function DocsPage() {
  const [query, setQuery] = useState('');
  const { scrollYProgress } = useScroll();
  const progress = useSpring(scrollYProgress, { stiffness: 200, damping: 30 });
  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return SECTIONS;
    return SECTIONS.filter((s) => `${s.title} ${s.keywords}`.toLowerCase().includes(q));
  }, [query]);
  const ids = useMemo(() => shown.map((s) => s.id), [shown]);
  const active = useActiveSection(ids);

  return (
    <div className="min-h-screen bg-slate-50">
      <PublicHeader />
      <motion.div
        aria-hidden="true"
        className="fixed inset-x-0 top-16 z-40 h-0.5 origin-left bg-gradient-to-r from-brand-500 to-teal-400"
        style={{ scaleX: progress }}
      />
      <header className="relative overflow-hidden border-b border-slate-200 bg-white pt-16">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-24 right-0 h-80 w-[40rem] rounded-full bg-gradient-to-l from-brand-100 via-sky-50 to-transparent blur-3xl"
        />
        <div className="relative mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
          <motion.div
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5 }}
          >
            <span className="inline-flex items-center gap-1.5 rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700 ring-1 ring-brand-100">
              <BookOpen className="h-3.5 w-3.5" aria-hidden="true" /> User guide
            </span>
            <h1 className="mt-4 text-4xl font-semibold tracking-tight text-slate-900 sm:text-5xl">
              How to use HA Question Copilot
            </h1>
            <p className="mt-4 max-w-2xl text-lg text-slate-600">
              Everything explained in plain language, from getting an account to signing your first
              answer. No technical knowledge needed.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <label className="relative w-full max-w-sm">
                <span className="sr-only">Search the guide</span>
                <Search
                  className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-slate-400"
                  aria-hidden="true"
                />
                <input
                  type="search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search the guide, e.g. “signature”"
                  className="w-full rounded-xl border border-slate-300 bg-white py-3 pr-4 pl-10 text-sm shadow-sm outline-none transition focus:border-brand-400 focus:ring-4 focus:ring-brand-100"
                />
              </label>
              <Link
                to="/demo"
                className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-3 text-sm font-semibold text-white transition hover:bg-slate-800"
              >
                <PlayCircle className="h-4 w-4" aria-hidden="true" /> Watch the demo instead
              </Link>
            </div>
          </motion.div>
        </div>
      </header>

      <div className="mx-auto grid max-w-7xl gap-10 px-4 py-12 sm:px-6 lg:grid-cols-[240px_minmax(0,1fr)] lg:px-8">
        <aside className="lg:sticky lg:top-24 lg:self-start">
          <nav aria-label="Guide contents">
            <p className="mb-3 text-xs font-semibold tracking-wider text-slate-400 uppercase">
              Contents
            </p>
            <ul className="flex gap-1.5 overflow-x-auto pb-2 lg:flex-col lg:overflow-visible lg:pb-0">
              {shown.map((s) => {
                const on = s.id === active;
                return (
                  <li key={s.id} className="shrink-0">
                    <a
                      href={`#${s.id}`}
                      className={`relative flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm whitespace-nowrap transition ${
                        on
                          ? 'font-semibold text-brand-700'
                          : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                      }`}
                    >
                      {on && (
                        <motion.span
                          layoutId="docs-active"
                          className="absolute inset-0 rounded-lg bg-brand-50 ring-1 ring-brand-100"
                          transition={{ type: 'spring', stiffness: 400, damping: 34 }}
                        />
                      )}
                      <s.icon className="relative h-4 w-4 shrink-0" aria-hidden="true" />
                      <span className="relative">{s.title}</span>
                    </a>
                  </li>
                );
              })}
            </ul>
          </nav>
        </aside>

        <main className="min-w-0 space-y-6">
          {shown.length === 0 && (
            <p className="rounded-2xl border border-dashed border-slate-300 p-10 text-center text-slate-500">
              Nothing matches “{query}”. Try another word.
            </p>
          )}
          {shown.map((s) => (
            <motion.section
              key={s.id}
              id={s.id}
              aria-labelledby={`${s.id}-title`}
              initial={{ opacity: 0, y: 20 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: '-40px' }}
              transition={{ duration: 0.5 }}
              className="scroll-mt-24 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8"
            >
              <div className="flex items-center gap-3">
                <span className="grid h-10 w-10 place-items-center rounded-xl bg-gradient-to-br from-brand-500 to-teal-400 text-white shadow-md shadow-brand-500/20">
                  <s.icon className="h-5 w-5" aria-hidden="true" />
                </span>
                <h2
                  id={`${s.id}-title`}
                  className="text-2xl font-semibold tracking-tight text-slate-900"
                >
                  {s.title}
                </h2>
              </div>
              <div className="mt-3">{s.body}</div>
            </motion.section>
          ))}
          <div className="rounded-2xl bg-gradient-to-br from-brand-600 to-teal-600 p-8 text-white">
            <h2 className="text-xl font-semibold">Ready to start?</h2>
            <p className="mt-1 text-brand-100">
              Request an account and an administrator will set you up.
            </p>
            <Link
              to="/register"
              className="mt-5 inline-flex items-center gap-2 rounded-xl bg-white px-5 py-2.5 font-semibold text-brand-700 transition hover:bg-brand-50"
            >
              Create an account <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>
        </main>
      </div>
      <PublicFooter />
    </div>
  );
}
