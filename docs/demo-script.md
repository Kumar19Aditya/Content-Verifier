# 5-minute demo script

**Before you start:**
1. Run `python scripts/dev.py`.
2. Check that the System status page shows MongoDB and Qdrant ready.
3. Keep `data/demo_users.txt` open for the passwords.
4. Make sure the demo data is loaded (see the README).

Use two browser windows (or one normal and one private window) so you can switch roles quickly.

## 0:00 to 0:30 · The problem

"Regulators send letters full of questions. Answering them means finding evidence across a dossier, staying consistent with what we told other agencies, and getting sign-off. This copilot drafts, and people decide. It never sends anything to a regulator."

Show the sign-in page: three promises, local only, synthetic data only.

## 0:30 to 1:30 · Letter to questions (coordinator)

1. Sign in as **coordinator**. The **Dashboard** shows the questions by status, the topic mix, and the deadlines.
2. Open **Letters**, then **FDA Information Request**:
   - On the left is the letter, with each extracted question highlighted. On the right are the questions, with "Verbatim" badges: code confirmed every question's wording appears in the letter.
   - Point at the deadline badges and the topics.
3. Assign a question to **Erin Expert** with the dropdown (a toast confirms it).
4. Optional: open an FDA complete response letter to show real public data, including a "not found" flag where OCR broke a sentence.

## 1:30 to 3:00 · Evidence and a cited draft (expert)

1. Sign in as **expert**. Open **Questions**, then **FDA #2** (hepatotoxicity).
2. The **Answer** shows each claim with a "Supported" badge. Click a citation: the source panel opens the dossier page with the exact quote highlighted. Note: "every number in that claim is checked by code against this passage."
3. Scroll to **Evidence** (the reranked passages from current document versions) and **Similar past answers**.
4. Show a refusal: open **FDA #3** (thorough QT study). It says "Insufficient evidence" and lists what is missing. "No evidence, no answer."
5. Click **Ready for review**, then **Submit for approval**.

## 3:00 to 4:00 · Consistency (contradictions)

1. Open **Contradictions**. Show the critical dose conflict: a draft says *150 mg once daily* while the Clinical Overview says *twice daily*, side by side with quotes.
2. Show the ORR conflict (42.0% told to FDA versus 44.0% told to EMA, the same cutoff), found by plain code comparison.
3. "Serious conflicts block approval until someone resolves them with a written reason." Resolve one, with a reason.

## 4:00 to 4:45 · Approve and sign (approver)

1. Sign in as **approver**. Open the submitted question.
2. The **Review** tab shows the approval checks. Click **Approve and sign**, re-enter the password, and choose a meaning.
3. The signature appears with name, time, version, and the SHA-256 hash of the exact text. "If anyone changes it later, that's a new version; this one stays signed."
4. Open the letter and click **Export approved answers**. Open the DOCX: the answers, a numbered source list, and signature lines.

## 4:45 to 5:00 · Trust (admin)

Sign in as **admin**. Open **Audit log** and click **Verify chain**: "Chain intact". Every step you just saw is listed: who, what, when, old and new values, and reason, hash-chained.

**Close:** "It runs locally, on the free Groq plan, with an evaluation harness and a quality gate. The numbers are in the README, and so are the limitations."
