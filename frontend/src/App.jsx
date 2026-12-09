import { useEffect, useMemo, useState } from "react";
import {
  ArrowRight, ArrowUpRight, Check, CheckCircle2, ChevronDown, Clipboard, FileDown, FileType2,
  ClipboardCheck, FileCheck2, FileText, HelpCircle, Lightbulb, Loader2,
  MessageCircleQuestion, Pencil, RotateCcw, ShieldCheck, Sparkles, Target,
  WandSparkles, X
} from "lucide-react";

const EXAMPLE_REQUEST = "Build an agentic web application for data analysis";

function IconBadge({ children, tone = "blue" }) {
  return <span className={`icon-badge ${tone}`}>{children}</span>;
}

function SectionHeading({ icon: Icon, title, count, tone = "blue", subtitle }) {
  return (
    <div className="section-heading">
      <div className="section-heading-left">
        <IconBadge tone={tone}><Icon size={16} /></IconBadge>
        <div>
          <h3>{title}</h3>
          {subtitle && <p>{subtitle}</p>}
        </div>
      </div>
      {typeof count === "number" && <span className="count-pill">{count}</span>}
    </div>
  );
}


function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[char]);
}
function buildExportDocument(markdown, title) {
  const body = markdown.split(/\r?\n/).map(line => {
    const safe = escapeHtml(line).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/\*(.+?)\*/g, "<em>$1</em>");
    if (/^### /.test(line)) return "<h3>" + safe.slice(4) + "</h3>";
    if (/^## /.test(line)) return "<h2>" + safe.slice(3) + "</h2>";
    if (/^# /.test(line)) return "<h1>" + safe.slice(2) + "</h1>";
    if (/^---$/.test(line.trim())) return "<hr>";
    if (/^- /.test(line)) return "<p class='bullet'>• " + safe.slice(2) + "</p>";
    if (/^\d+\. /.test(line)) return "<p class='bullet'>" + safe + "</p>";
    return line.trim() ? "<p>" + safe + "</p>" : "<div class='space'></div>";
  }).join("");
  return "<!doctype html><html><head><meta charset='utf-8'><title>" + escapeHtml(title) + "</title><style>" +
    "body{font-family:Arial,sans-serif;color:#202938;line-height:1.6;max-width:850px;margin:48px auto;padding:0 42px}" +
    "h1{font-size:26px;color:#173b78;border-bottom:2px solid #dce6f5;padding-bottom:12px}" +
    "h2{font-size:18px;color:#2453a6;margin-top:28px;margin-bottom:8px}h3{font-size:15px}" +
    "p{font-size:11.5pt;margin:6px 0}.bullet{padding-left:16px}.space{height:5px}hr{border:0;border-top:1px solid #d5dce7;margin:24px 0}" +
    "@media print{body{margin:0 auto;padding:0 12mm}h1,h2,h3{break-after:avoid}}" +
    "</style></head><body>" + body + "</body></html>";
}
function downloadWord(markdown, title) {
  const blob = new Blob(["\ufeff", buildExportDocument(markdown, title)], { type: "application/msword;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = title.replace(/[^a-z0-9-_]+/gi, "-").replace(/^-|-$/g, "") + ".doc";
  document.body.appendChild(link); link.click(); link.remove(); URL.revokeObjectURL(url);
}
function saveAsPdf(markdown, title) {
  const printWindow = window.open("", "_blank");
  if (!printWindow) { window.alert("Your browser blocked the print window. Allow pop-ups for BriefReady and try again."); return; }
  printWindow.document.open();
  printWindow.document.write(buildExportDocument(markdown, title));
  printWindow.document.close();
  printWindow.onload = () => { printWindow.focus(); printWindow.print(); };
}

function App() {
  const [requestText, setRequestText] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState("");
  const [answers, setAnswers] = useState({});
  const [answerValidation, setAnswerValidation] = useState([]);
  const [revising, setRevising] = useState(false);
  const [revisionStage, setRevisionStage] = useState("");
  const [revisionOutcome, setRevisionOutcome] = useState("");
  const [revisionHistory, setRevisionHistory] = useState([]);
  const [revisionFeedback, setRevisionFeedback] = useState(null);
  const [showResults, setShowResults] = useState(false);
  const [editingBrief, setEditingBrief] = useState(false);
  const [reviewed, setReviewed] = useState(false);
  const [completedDeliverables, setCompletedDeliverables] = useState({});

  useEffect(() => {
    const handlePopState = () => {
      setShowResults(new URLSearchParams(window.location.search).get("view") === "brief");
    };
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  const apiBase = (import.meta.env.VITE_API_URL || "https://briefready-k9n2.onrender.com").replace(/\/$/, "");

  const fullBrief = useMemo(() => {
    if (!result) return "";
    const brief = result.project_brief || {};
    const isKnown = value => (
      typeof value === "string" &&
      value.trim() &&
      !["not specified", "to be confirmed", "unknown", "n/a"].includes(value.trim().toLowerCase())
    );
    const sections = [`# ${brief.project_title || "Project Brief"}`];

    if (isKnown(brief.objective)) {
      sections.push("", "## Project objective", brief.objective.trim());
    }

    if (isKnown(brief.target_users)) {
      sections.push("", "## Target users", brief.target_users.trim());
    }

    if (isKnown(brief.scope_summary)) {
      sections.push("", "## Project scope", brief.scope_summary.trim());
    }

    if (result.client_clarifications?.length) {
      const clarifications = result.client_clarifications
        .map(item => {
          let value = item;
          if (typeof value === "string") {
            const match = value.match(/^\\{\\s*['"]question['"]\\s*:\\s*(['"])(.*?)\\1\\s*,\\s*['"]answer['"]\\s*:\\s*(['"])(.*?)\\3\\s*\\}$/);
            if (match) value = { question: match[2], answer: match[4] };
            else return value.trim();
          }
          if (value && typeof value === "object") {
            const question = String(value.question || value.prompt || "").trim();
            const answer = String(value.answer || value.response || "").trim();
            if (question && answer) return `**${question}** — ${answer}`;
            return answer || question || "";
          }
          return "";
        })
        .filter(Boolean);
      if (clarifications.length) {
        sections.push("", "## Client-provided clarifications", ...clarifications.map(item => `- ${item}`));
      }
    }

    if (result.confirmed_requirements?.length) {
      sections.push(
        "",
        "## Confirmed requirements",
        ...result.confirmed_requirements.map(item =>
          `- **${item.title}:** ${item.description}${item.evidence?.quote ? `\n  - Evidence from original request: “${item.evidence.quote}”` : ""}`
        )
      );
    }

    if (result.unclear_requirements?.length) {
      sections.push(
        "",
        "## Items requiring clarification",
        ...result.unclear_requirements.map(item => `- **${item.phrase}:** ${item.why_unclear}\n  - Evidence from original request: “${item.phrase}”`)
      );
    }

    if (result.missing_decisions?.length) {
      sections.push(
        "",
        "## Decisions still needed",
        ...result.missing_decisions.map(item => `- **${item.decision}:** ${item.why_it_matters}`)
      );
    }

    if (result.deliverables?.length) {
      sections.push(
        "",
        "## Deliverables",
        ...result.deliverables.map((item, i) => `- [${completedDeliverables[i] ? "x" : " "}] **${item.item}**${item.details ? `: ${item.details}` : ""}`)
      );
    }

    if (result.client_questions?.length) {
      sections.push(
        "",
        "## Open questions for the client",
        ...result.client_questions.map((item, i) => `${i + 1}. ${item.question}`)
      );
    }

    if (brief.constraints?.length) {
      sections.push("", "## Known constraints", ...brief.constraints.map(item => `- ${item}`));
    }

    if (result.notes?.length) {
      sections.push("", "## Notes", ...result.notes.map(note => `- ${note}`));
    }

    sections.push("", "---", "*Only confirmed details and client-provided clarifications are presented as agreed information.*");
    return sections.join("\n").replace(/\n{3,}/g, "\n\n").trim();
  }, [result, completedDeliverables]);

  const copyText = async (text, label) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(label);
      window.setTimeout(() => setCopied(""), 1800);
    } catch {
      setError("Clipboard access was blocked. Please select and copy the text manually.");
    }
  };

  const analyze = async () => {
    if (requestText.trim().length < 20) {
      setError("Add a little more detail. Your request should be at least 20 characters.");
      return;
    }
    setLoading(true);
    setRevisionStage("");
    setRevisionOutcome("");
    setError("");
    setResult(null);
    setReviewed(false);
    setEditingBrief(false);
    setRevisionHistory([]);
    setRevisionFeedback(null);
    setAnswerValidation([]);
    setAnswers({});
    setCompletedDeliverables({});
    try {
      const response = await fetch(`${apiBase}/api/analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ request_text: requestText.trim() })
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || `Analysis failed (HTTP ${response.status}).`);
      setResult(data);
      setRevisionHistory([{ label: "Original AI draft", result: data }]);
      setShowResults(true);
      window.history.pushState({ view: "brief" }, "", `${window.location.pathname}?view=brief`);
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      setError(err.message || "Could not connect to BriefReady. Check that the backend is running.");
    } finally {
      setLoading(false);
    }
  };

  const submitAnswers = async () => {
    if (!result) return;
    const answered = (result.client_questions || [])
      .map((item, uiIndex) => ({ question: item.question, answer: (answers[uiIndex] || "").trim(), uiIndex }))
      .filter(item => item.answer.length > 0);
    if (!answered.length) return;

    setRevising(true);
    setRevisionStage("validating");
    setRevisionOutcome("");
    setError("");
    setRevisionFeedback(null);
    setAnswerValidation([]);
    try {
      const validationResponse = await fetch(apiBase + "/api/validate-answers", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          request_text: requestText.trim(),
          current_result: result,
          answers: answered.map(({ question, answer }) => ({ question, answer }))
        })
      });
      const validationData = await validationResponse.json().catch(() => ({}));
      if (!validationResponse.ok) {
        throw new Error(validationData.detail || ("Answer validation failed (HTTP " + validationResponse.status + ")."));
      }

      const evaluated = (validationData.results || []).map(item => ({
        ...item,
        uiIndex: answered[item.index]?.uiIndex
      }));
      setAnswerValidation(evaluated.map(item => ({
        uiIndex: item.uiIndex,
        status: item.status,
        reason: item.reason,
        unresolved_details: item.unresolved_details || []
      })));

      const accepted = evaluated.filter(item =>
        item.status === "accepted_complete" || item.status === "accepted_partial"
      );
      const rejected = evaluated.filter(item => item.status === "rejected");

      if (!accepted.length) {
        setRevisionOutcome("failed");
        setError("None of the submitted answers contained usable information. Your brief has not changed. Please revise the highlighted answers.");
        return;
      }

      const instruction = [
        "The following answers passed contextual semantic validation and are explicit client-provided clarifications.",
        "Use only information explicitly stated. Do not infer missing details or turn partial answers into complete decisions.",
        "For accepted_partial answers, incorporate useful information and preserve unresolved details as open decisions or follow-up client questions.",
        ...accepted.map((item, index) => [
          (index + 1) + ". Client question: " + item.question,
          "Client answer: " + item.answer,
          "Validation status: " + item.status,
          "Useful information: " + ((item.useful_information || []).join("; ") || "Use the answer as written"),
          "Still unresolved: " + ((item.unresolved_details || []).join("; ") || "None identified")
        ].join("\n")),
        "Update the complete project brief using accepted answers only. Remove only questions that are genuinely resolved; keep partial or unanswered decisions open. Preserve exact evidence quotes from the original request and independently proofread the updated brief."
      ].join("\n\n");

      setRevisionStage("revising");
      const draftResponse = await fetch(apiBase + "/api/revise-draft", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          request_text: requestText.trim(),
          current_result: result,
          edit_instruction: instruction
        })
      });
      const draftData = await draftResponse.json().catch(() => ({}));
      if (!draftResponse.ok) throw new Error(draftData.detail || ("Brief revision failed (HTTP " + draftResponse.status + ")."));

      setRevisionStage("proofreading");
      let proofreadData;
      let proofreadFailure = "";
      try {
        const proofreadResponse = await fetch(apiBase + "/api/proofread", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            request_text: requestText.trim(),
            revised_result: draftData.result
          })
        });
        proofreadData = await proofreadResponse.json().catch(() => ({}));
        if (!proofreadResponse.ok) {
          throw new Error(proofreadData.detail || ("Proofreading failed (HTTP " + proofreadResponse.status + ")."));
        }
      } catch (proofreadError) {
        proofreadFailure = proofreadError.message || "The proofreading request failed.";
        proofreadData = {
          result: draftData.result,
          proofreading_completed: false,
          proofreading_notes: ["The revised draft is available, but proofreading could not be completed: " + proofreadFailure]
        };
      }
      const data = {
        ...proofreadData,
        change_summary: draftData.change_summary || "The brief has been revised."
      };
      const nextVersion = revisionHistory.length;
      setRevisionHistory(items => [...items, { label: "Clarification " + nextVersion, result: data.result }]);
      setResult(data.result);
      setReviewed(false);
      setEditingBrief(false);
      setRevisionOutcome(data.proofreading_completed === false ? "proofread_failed" : "completed");
      setRevisionFeedback({
        summary: data.change_summary || "Validated client answers have been incorporated into the brief.",
        notes: [
          ...evaluated.filter(item => item.status === "accepted_partial").map(item =>
            "Partially accepted: " + item.question + ". Still needs clarification: " + ((item.unresolved_details || []).join("; ") || "Review the remaining open questions") + "."
          ),
          ...(data.proofreading_notes || [])
        ]
      });
      setAnswers(current => {
        const next = { ...current };
        accepted.forEach(item => { delete next[item.uiIndex]; });
        return next;
      });
      if (rejected.length) {
        setError(rejected.length + " answer(s) were rejected and left in the form. The valid answers were still applied. Please correct the highlighted answers or leave them blank.");
      }
    } catch (err) {
      setRevisionOutcome("failed");
      setError(err.message || "Could not validate or update the brief. Check the backend and try again.");
    } finally {
      setRevising(false);
      setRevisionStage("");
    }
  };


  const saveBriefEdits = () => {
    const invalidConfirmed = result.confirmed_requirements.some(item =>
      !item.evidence?.quote || !requestText.includes(item.evidence.quote.trim())
    );
    const invalidUnclear = result.unclear_requirements.some(item =>
      !item.phrase?.trim() || !requestText.includes(item.phrase.trim()) || (item.evidence_quote && !requestText.includes(item.evidence_quote.trim()))
    );
    if (invalidConfirmed || invalidUnclear) {
      setError("Save blocked: every confirmed requirement needs an exact source quote, and every unclear phrase must appear in the original request.");
      return;
    }
    setEditingBrief(false);
    setReviewed(false);
    setError("");
  };
  const updateBriefField = (field, value) => {
    setResult(current => ({ ...current, project_brief: { ...current.project_brief, [field]: value } }));
    setReviewed(false);
  };

  const updateRequirement = (index, field, value) => {
    setResult(current => ({
      ...current,
      confirmed_requirements: current.confirmed_requirements.map((item, i) => {
        if (i !== index) return item;
        if (field === "evidence.quote") {
          return { ...item, evidence: { ...(item.evidence || {}), quote: value } };
        }
        return { ...item, [field]: value };
      })
    }));
    setReviewed(false);
  };

  const updateUnclearRequirement = (index, field, value) => {
    setResult(current => ({
      ...current,
      unclear_requirements: current.unclear_requirements.map((item, i) =>
        i === index ? { ...item, [field]: value } : item
      )
    }));
    setReviewed(false);
  };

  const promoteAsConfirmed = index => {
    const item = result.unclear_requirements[index];
    const quote = String(item.evidence_quote || item.phrase || "").trim();
    if (!quote || !requestText.includes(quote)) {
      setError("This item cannot be marked confirmed until its evidence is an exact quote from the original client request.");
      return;
    }
    setResult(current => ({
      ...current,
      unclear_requirements: current.unclear_requirements.filter((_, i) => i !== index),
      confirmed_requirements: [...current.confirmed_requirements, {
        title: item.phrase,
        description: "The client explicitly mentioned this phrase. The human reviewer confirmed it at this level of specificity.",
        evidence: {
          quote,
          explanation: "Evidence verified against the original client request by the human reviewer."
        }
      }]
    }));
    setError("");
    setReviewed(false);
  };

  const reclassifyAsUnclear = index => {
    setResult(current => {
      const item = current.confirmed_requirements[index];
      return {
        ...current,
        confirmed_requirements: current.confirmed_requirements.filter((_, i) => i !== index),
        unclear_requirements: [...current.unclear_requirements, {
          phrase: item.evidence?.quote || item.title,
          why_unclear: "Moved to clarification by the human reviewer. Reconfirm the exact requirement with the client.",
          evidence_quote: item.evidence?.quote || item.title,
          question: ""
        }]
      };
    });
    setReviewed(false);
  };

  const removeConfirmedRequirement = index => {
    setResult(current => ({ ...current, confirmed_requirements: current.confirmed_requirements.filter((_, i) => i !== index) }));
    setReviewed(false);
  };

  const reset = () => {
    setAnswerValidation([]);
    setResult(null);
    setReviewed(false);
    setEditingBrief(false);
    setShowResults(false);
    window.history.pushState({}, "", window.location.pathname);
    setError("");
    setCopied("");
    setRevisionHistory([]);
    setRevisionFeedback(null);
    setAnswers({});
    setCompletedDeliverables({});
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <a className="brand" href="#" onClick={e => { e.preventDefault(); reset(); }}>
          <span className="brand-mark"><FileCheck2 size={19} strokeWidth={2.3} /></span>
          <span>brief<span className="brand-accent">ready</span></span>
        </a>
        <nav className="top-nav">
          <a href="#how-it-works">How it works</a>
          <span className="nav-divider" />
          <span className="principle"><ShieldCheck size={15} /> Evidence-first AI</span>
        </nav>
      </header>

      <main>
        {!showResults && <section className="hero">
          <div className="eyebrow"><span className="eyebrow-dot" /> CLARITY BEFORE YOU BUILD</div>
          <h1>Turn vague ideas into<br /><span>clear project briefs.</span></h1>
          <p className="hero-copy">Paste a client request. Get the facts, the gaps, and the right questions to ask — without making assumptions.</p>
        </section>}

        {!showResults && <section className="workspace">
          <div className="input-card">
            <div className="input-card-top">
              <div>
                <div className="step-label">YOUR STARTING POINT <span>01</span></div>
                <h2>What did the client ask for?</h2>
                <p>Use their original words. The more context you provide, the clearer the brief.</p>
              </div>
              <div className="input-illustration"><FileText size={24} /></div>
            </div>
            <label className="field-label" htmlFor="request">PROJECT REQUEST</label>
            <textarea
              id="request"
              value={requestText}
              onChange={e => setRequestText(e.target.value)}
              placeholder="e.g. I need a platform where customers can book appointments, make payments, and receive reminders..."
              maxLength={12000}
              disabled={loading}
            />
            <div className="input-meta">
              <button className="text-button" onClick={() => { setRequestText(EXAMPLE_REQUEST); setError(""); }}>
                <WandSparkles size={14} /> Try an example
              </button>
              <span>{requestText.length.toLocaleString()} / 12,000</span>
            </div>
            {error && <div className="error-banner"><X size={16} /> {error}</div>}
            <div className="submit-row">
              <div className="privacy-note"><ShieldCheck size={15} /> Avoid sensitive data. Your request is processed by Groq for AI analysis.</div>
              <button className="primary-button" onClick={analyze} disabled={loading || requestText.trim().length < 20}>
                {loading ? <><Loader2 className="spin" size={17} /> Analysing request</> : <>Analyse request <ArrowRight size={17} /></>}
              </button>
            </div>
            {loading && <div className="loading-hint"><span className="loading-pulse" /> Checking evidence, ambiguity and missing decisions…</div>}
          </div>
          <div className="trust-strip">
            <div><ShieldCheck size={17} /><span><strong>No invented requirements</strong><small>Only confirm what's in the request</small></span></div>
            <div><Target size={17} /><span><strong>Evidence-backed</strong><small>Every confirmed item has a quote</small></span></div>
            <div><MessageCircleQuestion size={17} /><span><strong>Better conversations</strong><small>Ask what matters before building</small></span></div>
          </div>
        </section>}

        {result && showResults && (
          <section className="results" id="analysis-results">
            <div className="results-top">
              <div>
                <div className="step-label">ANALYSIS &amp; REVIEW <span>02</span></div>
                <h2>Here's what we know so far.</h2>
                <p>The project brief is your working summary. The sections below show the evidence, gaps, and decisions behind it.</p>
              </div>
              <div className="result-actions">
                <button className="secondary-button" onClick={() => { setShowResults(false); window.history.pushState({}, "", window.location.pathname); window.scrollTo({ top: 0, behavior: "smooth" }); }}>
                  <ArrowRight size={15} style={{ transform: "rotate(180deg)" }} /> Back to start
                </button>
                <button className="secondary-button" onClick={() => downloadWord(fullBrief, result.project_brief?.project_title || "Project Brief")} disabled={!reviewed}>
                  <FileType2 size={15} /> Download Word
                </button>
                <button className="secondary-button" onClick={() => saveAsPdf(fullBrief, result.project_brief?.project_title || "Project Brief")} disabled={!reviewed}>
                  <FileDown size={15} /> Save as PDF
                </button>
                <button className="secondary-button copy-main" onClick={() => copyText(fullBrief, "brief")} disabled={!reviewed}>
                  {copied === "brief" ? <ClipboardCheck size={15} /> : <Clipboard size={15} />}
                  {copied === "brief" ? "Copied!" : "Copy brief"}
                </button>
              </div>
            </div>

            <div className="brief-card">
              <div className="brief-card-head">
                <div className="brief-label"><span className="brief-label-icon"><FileText size={15} /></span> PROJECT BRIEF <span className="draft-tag">DRAFT</span></div>
                <span className={reviewed ? "status-tag" : "editable-note"}>{reviewed ? "Human reviewed" : "AI-generated draft · Review before sharing"}</span>
              </div>
              <div className="brief-content">
                <div className="brief-title-row">
                  {editingBrief ? <input className="review-edit-input title-edit-input" aria-label="Project title" value={result.project_brief.project_title} onChange={e => updateBriefField("project_title", e.target.value)} /> : <h3>{result.project_brief.project_title}</h3>}
                  <div className="brief-title-actions"><button className={editingBrief ? "primary-button edit-save-button" : "secondary-button"} aria-label={editingBrief ? "Save brief edits" : "Edit brief and requirements"} onClick={() => { if (editingBrief) saveBriefEdits(); else { setEditingBrief(true); setReviewed(false); setError(""); } }}><Pencil size={13} /> {editingBrief ? "Save changes" : "Edit brief & requirements"}</button><span className="status-tag"><CheckCircle2 size={13} /> Version {revisionHistory.length || 1}</span></div>
                </div>
                <div className="brief-fields">
                  {[
                    ["objective", "OBJECTIVE"],
                    ["target_users", "TARGET USERS"],
                    ["scope_summary", "SCOPE SUMMARY"]
                  ].map(([field, label]) => (
                    <div className="brief-field" key={field}>
                      <span>{label}</span>
                      {editingBrief ? <textarea className="review-edit-input" rows={3} aria-label={label} value={result.project_brief[field]} onChange={e => updateBriefField(field, e.target.value)} /> : <p>{result.project_brief[field]}</p>}
                    </div>
                  ))}
                </div>
              </div>
              <div className="brief-card-foot"><ShieldCheck size={14} /> This is a working draft. Confirm details with your client before committing to scope.</div>
            </div>

            <section className="revision-panel">
              <div className="revision-panel-heading">
                <div>
                  <span className="step-label">CLARIFY THE REQUEST <span>03</span></span>
                  <h3>Answer a few questions to complete the brief</h3>
                  <p>These questions target the biggest gaps. Add the client's answers and BriefReady will update and proofread the draft in the background.</p>
                </div>
                <span className="revision-chip"><MessageCircleQuestion size={13} /> Guided clarification</span>
              </div>

              {result.client_questions?.length ? (
                <div className="clarification-form">
                  {result.client_questions.map((item, i) => (
                    <div className="clarification-answer" key={item.question}>
                      <div className="clarification-question">
                        <span className="question-number">0{i + 1}</span>
                        <div className="question-main">
                          <strong>{item.question}</strong>
                          <small>{item.reason}</small>
                        </div>
                        <span className={`priority-tag ${item.priority.toLowerCase()}`}>{item.priority}</span>
                      </div>
                      <label className="field-label" htmlFor={`client-answer-${i}`}>CLIENT'S ANSWER</label>
                      <textarea
                        id={`client-answer-${i}`}
                        className="answer-input"
                        rows={2}
                        value={answers[i] || ""}
                        onChange={event => { setAnswers(current => ({ ...current, [i]: event.target.value })); setAnswerValidation(current => current.filter(item => item.uiIndex !== i)); }}
                        placeholder="Enter the client's answer. Leave blank if this is still unknown."
                        disabled={revising}
                      />
                      {answerValidation.filter(item => item.uiIndex === i).map(item => (
                        <div className={item.status === "rejected" ? "answer-validation rejected" : "answer-validation accepted"} key={item.uiIndex}>
                          <strong>{item.status === "rejected" ? "Needs correction" : item.status === "accepted_partial" ? "Accepted · Partial answer" : "Accepted · Answer understood"}</strong>
                          {item.reason && <span>{item.reason}</span>}
                          {item.unresolved_details?.length > 0 && <span>Still open: {item.unresolved_details.join("; ")}</span>}
                        </div>
                      ))}
                    </div>
                  ))}
                </div>
              ) : (
                <div className="empty-state clarification-empty">
                  No open client questions remain. Review the brief and confirm any remaining decisions directly with the client.
                </div>
              )}

              <div className="revision-actions">
                <span>Only answered questions are used. Unanswered items stay open.</span>
                <button
                  className="primary-button"
                  onClick={submitAnswers}
                  disabled={revising || !Object.values(answers).some(value => value.trim().length > 0)}
                >
                  {revising ? <><Loader2 className="spin" size={16} /> {revisionStage === "validating" ? "Validating answers…" : revisionStage === "revising" ? "Revising brief…" : "Proofreading…"}</> : <><Sparkles size={16} /> Update draft with answers <ArrowRight size={16} /></>}
                </button>
              </div>
              {error && <div className="error-banner"><X size={16} /> {error}</div>}
              {revisionOutcome === "failed" && <div className="revision-failed" role="status"><X size={15} /> Revision failed. Your previous brief has been preserved.</div>}

              {revising && (
                <div className="background-update" role="status" aria-live="polite">
                  <span className="loading-pulse" />
                  <div className="workflow-progress">
                    <strong>{revisionStage === "validating" ? "Step 1 of 3 · Validating answers" : revisionStage === "revising" ? "Step 2 of 3 · Revising the brief" : "Step 3 of 3 · Proofreading"}</strong>
                    <span>{revisionStage === "validating" ? "Checking each answer against its question and the project context. Nothing is changed until validation finishes." : revisionStage === "revising" ? "Applying accepted information, preserving unresolved decisions, and checking source evidence." : "Running a separate final pass for grammar, consistency, duplicate questions, and unanswered details."}</span>
                  </div>
                </div>
              )}

              {revisionFeedback && (
                <div className="proofread-panel">
                  <div className="proofread-title"><CheckCircle2 size={16} /> {revisionOutcome === "proofread_failed" ? "Revision completed · proofreading needs review" : "Revision completed · proofread"}</div>
                  <p><strong>What changed:</strong> {revisionFeedback.summary}</p>
                  {revisionFeedback.notes.length > 0 && <ul>{revisionFeedback.notes.map((note, i) => <li key={i}>{note}</li>)}</ul>}
                  <p className="proofread-hint">Review the updated brief below. Earlier versions remain available in version history.</p>
                </div>
              )}

              {revisionHistory.length > 1 && (
                <div className="version-history">
                  <strong>Version history</strong>
                  <div>{revisionHistory.map((version, i) => (
                    <button key={i} className={version.result === result ? "version-button active" : "version-button"} onClick={() => { setResult(version.result); setReviewed(false); setEditingBrief(false); setAnswers({}); setRevisionFeedback({ summary: `Viewing ${version.label}. Select the latest version to continue with the newest clarifications.`, notes: [] }); }}>
                      {version.label} {version.result === result ? "· Current" : ""}
                    </button>
                  ))}</div>
                </div>
              )}
            </section>

            <div className="analysis-grid">
              <article className="analysis-card confirmed-card">
                <SectionHeading icon={CheckCircle2} title="Confirmed requirements" count={result.confirmed_requirements?.length || 0} tone="green" subtitle="Directly supported by the client's words" />
                <div className="card-body">
                  {result.confirmed_requirements?.length ? result.confirmed_requirements.map((item, i) => (
                    <div className="requirement-item" key={i}>
                      <div className="item-title"><Check size={15} /> {editingBrief ? <input className="review-edit-input" aria-label="Requirement title" value={item.title} onChange={e => updateRequirement(i, "title", e.target.value)} /> : item.title}</div>
                      {editingBrief ? <textarea className="review-edit-input" rows={2} aria-label="Requirement description" value={item.description} onChange={e => updateRequirement(i, "description", e.target.value)} /> : <p>{item.description}</p>}
                      <div className="evidence-quote"><span>EXACT EVIDENCE FROM ORIGINAL REQUEST</span>{editingBrief ? <textarea className="review-edit-input" rows={2} aria-label="Confirmed requirement evidence quote" value={item.evidence?.quote || ""} onChange={e => updateRequirement(i, "evidence.quote", e.target.value)} /> : <blockquote>“{item.evidence?.quote || "Evidence quote unavailable"}”</blockquote>}{item.evidence?.explanation && <small>{item.evidence.explanation}</small>}</div>
                      <div className="review-item-actions"><button className="text-button" onClick={() => reclassifyAsUnclear(i)}><HelpCircle size={13} /> Mark unclear</button><button className="text-button danger-text" onClick={() => removeConfirmedRequirement(i)}><X size={13} /> Remove</button></div>
                    </div>
                  )) : <EmptyState text="No requirements could be confirmed yet." />}
                </div>
              </article>

              <article className="analysis-card unclear-card">
                <SectionHeading icon={HelpCircle} title="Needs clarification" count={result.unclear_requirements?.length || 0} tone="amber" subtitle="Vague wording that could mean different things" />
                <div className="card-body">
                  {result.unclear_requirements?.length ? result.unclear_requirements.map((item, i) => (
                    <div className="gap-item" key={i}>
                      {editingBrief ? <>
                        <label className="field-label">UNCLEAR PHRASE</label>
                        <input className="review-edit-input" aria-label="Unclear phrase" value={item.phrase} onChange={e => updateUnclearRequirement(i, "phrase", e.target.value)} />
                        <label className="field-label">WHY IT NEEDS CLARIFICATION</label>
                        <textarea className="review-edit-input" rows={2} aria-label="Why unclear" value={item.why_unclear} onChange={e => updateUnclearRequirement(i, "why_unclear", e.target.value)} />
                        <label className="field-label">EVIDENCE QUOTE (MUST MATCH THE ORIGINAL REQUEST)</label>
                        <textarea className="review-edit-input" rows={2} aria-label="Unclear evidence quote" value={item.evidence_quote || item.phrase} onChange={e => updateUnclearRequirement(i, "evidence_quote", e.target.value)} />
                      </> : <>
                        <span className="phrase-tag">“{item.phrase}”</span>
                        <p>{item.why_unclear}</p>
                        <div className="evidence-quote"><span>SUPPORTING EVIDENCE FROM ORIGINAL REQUEST</span><blockquote>“{item.phrase}”</blockquote></div>
                      </>}
                      {editingBrief && <div className="review-item-actions"><button className="text-button" onClick={() => promoteAsConfirmed(i)}><CheckCircle2 size={13} /> Mark confirmed (verify quote)</button></div>}
                    </div>
                  )) : <EmptyState text="No unclear phrases identified." />}
                </div>
              </article>

              <article className="analysis-card missing-card">
                <SectionHeading icon={Lightbulb} title="Missing decisions" count={result.missing_decisions?.length || 0} tone="purple" subtitle="Important details the client hasn't specified" />
                <div className="card-body">
                  {result.missing_decisions?.length ? result.missing_decisions.map((item, i) => (
                    <div className="decision-item" key={i}>
                      <strong>{item.decision}</strong>
                      <p>{item.why_it_matters}</p>
                    </div>
                  )) : <EmptyState text="No additional decisions identified." />}
                </div>
              </article>

              <article className="analysis-card deliverables-card">
                <SectionHeading icon={Clipboard} title="Deliverables" count={result.deliverables?.length || 0} tone="blue" subtitle="Outputs explicitly requested by the client" />
                <div className="card-body">
                  {result.deliverables?.length ? result.deliverables.map((item, i) => (
                    <label className="deliverable-item" key={i}><input type="checkbox" checked={Boolean(completedDeliverables[i])} onChange={e => setCompletedDeliverables(current => ({ ...current, [i]: e.target.checked }))} /><div><strong>{item.item}</strong>{item.details && <p>{item.details}</p>}</div></label>
                  )) : <EmptyState text="No specific deliverables were explicitly requested. Clarify these with the client." />}
                </div>
              </article>
            </div>

            {result.notes?.length > 0 && <div className="note-banner"><Lightbulb size={16} /><span>{result.notes.join(" ")}</span></div>}

            <div className="human-review-bar">
              <div><strong>{reviewed ? "Review completed" : "Human review required"}</strong><p>{reviewed ? "This version has been reviewed by you. You can still make changes at any time." : "Edit the brief, reclassify or remove unsupported items, then mark this version as reviewed."}</p></div>
              <button className={reviewed ? "secondary-button" : "primary-button"} onClick={() => setReviewed(value => !value)} disabled={editingBrief}>{reviewed ? <><RotateCcw size={15} /> Reopen review</> : <><CheckCircle2 size={15} /> Mark as reviewed</>}</button>
            </div>
            <div className="bottom-actions">
              <button className="text-button" onClick={reset}><RotateCcw size={15} /> Start a new brief</button>
              <button className="primary-button" disabled={!reviewed} onClick={() => copyText(fullBrief, "brief")}>
                {copied === "brief" ? <><Check size={16} /> Copied to clipboard</> : <>Copy reviewed brief <ArrowUpRight size={16} /></>}
              </button>
            </div>
          </section>
        )}

        {!showResults && (
          <section className="how-section" id="how-it-works">
            <div className="how-intro"><span className="step-label">A BETTER WAY TO START <span>03</span></span><h2>Clarity, not guesswork.</h2><p>BriefReady separates what the client said from what still needs a decision.</p></div>
            <div className="how-grid">
              <div className="how-item"><span className="how-number">01</span><IconBadge><FileText size={18} /></IconBadge><h3>Paste the request</h3><p>Start with the client's actual words, even if they're messy or incomplete.</p></div>
              <div className="how-item"><span className="how-number">02</span><IconBadge tone="purple"><Sparkles size={18} /></IconBadge><h3>Find the gaps</h3><p>AI identifies confirmed details, vague phrases, and decisions still missing.</p></div>
              <div className="how-item"><span className="how-number">03</span><IconBadge tone="green"><FileCheck2 size={18} /></IconBadge><h3>Answer and review</h3><p>Answer the priority questions, let the brief update automatically, then review the evidence-backed draft.</p></div>
            </div>
          </section>
        )}
      </main>

      <footer className="footer"><a className="brand footer-brand" href="#"><span className="brand-mark"><FileCheck2 size={16} /></span><span>brief<span className="brand-accent">ready</span></span></a><span>Built for clearer client conversations.</span><span className="footer-principle"><ShieldCheck size={14} /> Never disguise an assumption as a requirement.</span></footer>
    </div>
  );
}

function EmptyState({ text }) {
  return <div className="empty-state">{text}</div>;
}

export default App;