import {
  ConflictScene,
  DraftScene,
  SearchScene,
  SignScene,
  SplitScene,
  UploadScene,
} from './DemoScenes.jsx';

export const SCENES = [
  {
    id: 'upload',
    title: 'Add your documents',
    path: 'documents',
    caption:
      'Drop in PDF or Word files. The app reads them, cuts them into short passages, and indexes every passage so it can be found later.',
    Component: UploadScene,
  },
  {
    id: 'split',
    title: 'Split the regulator’s letter',
    path: 'letters',
    caption:
      'Upload a letter from a health authority. The app reads it and lists each separate question, with a topic, so nothing is missed.',
    Component: SplitScene,
  },
  {
    id: 'search',
    title: 'Find the evidence',
    path: 'questions/Q1',
    caption:
      'For each question, the app searches your documents and shows the most relevant passages first, with the file and page.',
    Component: SearchScene,
  },
  {
    id: 'draft',
    title: 'Draft a cited answer',
    path: 'questions/Q1/draft',
    caption:
      'The app writes a first draft. Every sentence points to its source. The app itself checks that quotes and numbers really appear there. If evidence is missing, it says so instead of guessing.',
    Component: DraftScene,
  },
  {
    id: 'conflict',
    title: 'Catch contradictions',
    path: 'conflicts',
    caption:
      'If two documents disagree, for example on shelf life, the app flags it. A serious contradiction blocks approval until a person resolves it.',
    Component: ConflictScene,
  },
  {
    id: 'sign',
    title: 'Review, approve, and sign',
    path: 'questions/Q1/review',
    caption:
      'People move the answer through review. The approver re-enters their password to sign. Every step is written to a tamper-evident audit log.',
    Component: SignScene,
  },
];

export const SCENE_MS = 7000;
