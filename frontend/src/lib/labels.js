export const TOPIC_LABELS = {
  efficacy: 'Efficacy',
  safety: 'Safety',
  clinical_pharmacology: 'Clinical pharmacology',
  quality: 'Quality / CMC',
  nonclinical: 'Nonclinical',
  labeling: 'Labeling',
  risk_management: 'Risk management',
  facilities_gmp: 'Facilities / GMP',
  administrative: 'Administrative',
};

export const TOPIC_TONES = {
  efficacy: 'blue',
  safety: 'red',
  clinical_pharmacology: 'violet',
  quality: 'teal',
  nonclinical: 'amber',
  labeling: 'green',
  risk_management: 'amber',
  facilities_gmp: 'slate',
  administrative: 'slate',
};

export const STATUS_LABELS = {
  new: 'New',
  assigned: 'Assigned',
  drafting: 'Drafting',
  in_review: 'In review',
  pending_approval: 'Pending approval',
  approved: 'Approved',
};

export const STATUS_TONES = {
  new: 'slate',
  assigned: 'blue',
  drafting: 'violet',
  in_review: 'amber',
  pending_approval: 'teal',
  approved: 'green',
};

export const LETTER_STATUS = {
  queued: { label: 'Queued', tone: 'slate' },
  splitting: { label: 'Splitting', tone: 'blue' },
  split: { label: 'Ready for review', tone: 'green' },
  failed: { label: 'Failed', tone: 'red' },
};
