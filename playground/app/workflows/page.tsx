"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, RefreshCw } from "lucide-react";
import { Autonomy, CaseOutcome, cdmApi, FactAnswer, LLMCheckResult, RefundCase, ReportFigure, RuleCheck, TenantLLMStatus, WorkflowReport, WorkflowSummary } from "../../lib/cdm-api";
import { WorkflowLearning } from "../../components/WorkflowLearning";
import { useLanguage } from "../../components/LanguageContext";

const LEVEL_LABELS: Record<string, string> = {
  shadow: "Shadow: proposals recorded, people decide",
  suggest: "Suggest: proposals shown to reviewers",
  auto_eligible: "Auto-eligible: evidence is strong (still waits for a person)",
};
const LEVEL_LABELS_AR: Record<string, string> = {
  shadow: "مرحلة المراقبة: تُسجَّل المقترحات، والقرار للموظفين",
  suggest: "مرحلة الاقتراح: تُعرض المقترحات على المراجعين",
  auto_eligible: "مؤهَّل للتلقائية: الأدلة قوية (ولا يزال ينتظر قرار الموظف)",
};
const ANSWER_AR: Record<string, string> = { yes: "نعم", no: "لا", unknown: "غير معروف", "": "غير معروف" };
const OUTCOME_AR: Record<string, string> = { resolved: "تمت المعالجة", reopened: "أُعيد فتحها", success: "تحقق المطلوب" };
const ANSWERS: FactAnswer[] = ["yes", "no", "unknown"];
const field = "w-full text-xs px-3 py-2 rounded-lg luxury-input text-[#1C1917]";
const button = "px-3 py-2 rounded-lg text-xs font-semibold disabled:opacity-50";
type Pack = { name?: string; title?: string; questions?: Record<string, string> } & Record<string, unknown>;
const messageOf = (err: unknown, fallback: string) => (err instanceof Error && err.message) || fallback;
const YES_NO = ["", "yes", "no"] as const;
const asBool = (v: string) => (v === "" ? undefined : v === "yes");
const fromBool = (v?: boolean) => (v == null ? "" : v ? "yes" : "no");
const when = (t?: number | null) => (t ? new Date(t * 1000).toLocaleString() : "");

const percent = (p?: number) => (p == null ? "" : `${Math.round(p * 100)}%`);

/** An unfamiliar-case reason in Arabic, from its code; null for a code this screen does not know (the English is shown). */
const reasonInArabic = (d: { code: string; [key: string]: string | number }): string | null => {
  const share = typeof d.share === "number" ? percent(d.share) : "";
  switch (d.code) {
    case "facts_unknown": return `${d.unknown} من ${d.total} وقائع غير معروفة.`;
    case "facts_unknown_more_than_usual": return `${d.unknown} من ${d.total} وقائع غير معروفة، وهو أكثر مما كان عليه ${share} من الحالات السابقة.`;
    case "record_value_never_seen": return `لم ترد القيمة '${d.value}' في السجل ${d.record} ضمن ${d.past_cases} حالة سابقة.`;
    case "too_few_past_cases": return `عدد الحالات السابقة التي بُتّ فيها ${d.past_cases} فقط، ويلزم ${d.needed} حالة على الأقل للحكم.`;
    case "far_from_past_cases": return `أبعد عن جميع الحالات السابقة مما يكون عليه ${share} من الحالات السابقة عن أقرب حالة لها.`;
    default: return null;
  }
};

/** What the learned parts think of this case. Advice only: the proposal comes from the rules, and you decide. */
function Advice({ assessment, proposed }: { assessment: RefundCase["assessment"]; proposed: string }) {
  const { t, lang } = useLanguage();
  const { familiarity, predicted_outcomes: predicted, plan, neural_shadow: network, unfamiliar_review: review } = assessment;
  if (!familiarity && !predicted && !plan && !network?.scores) return null;
  return (
    <div className="p-3 rounded-lg border border-[#E8E5DC] bg-[#FAFAF9] space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <b>{t("Advice from past cases", "إرشاد من الحالات السابقة")}</b>
        <span className="px-2 py-0.5 rounded-full border border-[#D6D3D1] text-[#57534E]">{t("Advice only: never changes the proposal. You decide.", "للاسترشاد فقط: لا يغيّر المقترح أبداً، والقرار لك.")}</span>
      </div>
      {familiarity?.unfamiliar && (
        <div role="alert" className="p-2 rounded-lg border border-[#FDE68A] bg-[#FFFBEB] text-[#92400E]">
          <b>{t("Unfamiliar case:", "حالة غير مألوفة:")}</b> {t("past cases are little guide here, so check it with extra care.", "الحالات السابقة لا تكفي للاسترشاد هنا، فيُرجى التحقق منها بعناية إضافية.")}{" "}
          {lang === "ar"
            ? familiarity.reasons.map((r, i) => (familiarity.reason_details?.[i] && reasonInArabic(familiarity.reason_details[i])) || r).join(" ")
            : familiarity.reasons.join(" ")}
        </div>
      )}
      {review?.done && (
        <div className="p-2 rounded-lg border border-[#E8E5DC] bg-white space-y-1">
          <p><b>{t("The LLM's reading of this case", "قراءة النموذج اللغوي لهذه الحالة")}</b> {t("(advice only)", "(للاسترشاد فقط)")}: {review.differences}</p>
          <p>
            {t("Leans to", "يميل إلى")} <b>{review.leaning}</b>{review.leaning !== "unsure" && (review.agrees_with_proposal ? t(", same as the proposal", "، وهو ما يطابق المقترح") : t(", which differs from the proposal", "، وهو ما يخالف المقترح"))}. {review.reasoning}
          </p>
          {review.check_first && review.check_first.length > 0 && <p>{t("Check first:", "يُتحقق أولاً من:")} {review.check_first.join("; ")}</p>}
        </div>
      )}
      {familiarity && !familiarity.unfamiliar && (
        <p className="text-[#57534E]">{t("Similar to past cases", "مشابهة لحالات سابقة")} ({t("compared with", "بالمقارنة مع")} {familiarity.compared_with}{familiarity.reads_text ? t(", including the message", "، بما في ذلك الرسالة") : t(", by facts and records", "، وفق الوقائع والسجلات")}).</p>
      )}
      {predicted && (
        <div>
          <span className="text-[#57534E]">{t("What tended to follow each action on similar cases (patterns, not proof)", "ما أعقب كل إجراء عادةً في الحالات المشابهة (أنماط، لا أدلة قاطعة)")}{predicted.rebuilding ? t("; relearning from new outcomes now", "؛ جارٍ التعلّم من النتائج الجديدة الآن") : ""}:</span>
          {Object.entries(predicted.actions).map(([action, outcomes]) => (
            <div key={action}>
              {action === proposed ? <b>{action}</b> : action}:{" "}
              {Object.entries(outcomes).map(([name, o]) => `${name.replace(/_/g, " ")} ${o.probability != null ? percent(o.probability) : `${o.hours} ${t("h", "ساعة")}`}`).join(", ")}
              <span className="text-[#78716C]"> ({Object.values(outcomes)[0]?.cases} {t("cases", "حالة")})</span>
            </div>
          ))}
        </div>
      )}
      {plan && (
        <p>{t("Best for the goal", "الأنسب لتحقيق الهدف")}{plan.goal?.description ? ` (${plan.goal.description})` : ""}: <b>{plan.best_for_goal}</b>{plan.agrees_with_proposal ? t(", same as the proposal.", "، وهو ما يطابق المقترح.") : t(", which differs from the proposal.", "، وهو ما يخالف المقترح.")}</p>
      )}
      {network?.scores && (
        <p>
          {t("The workflow's network would pick", "كانت شبكة مسار العمل ستختار")} <b>{network.top_action}</b>{network.agrees_with_rules ? t(" (agrees with the rules)", " (توافق القواعد)") : t(" (differs from the rules)", " (تخالف القواعد)")}:{" "}
          {Object.entries(network.scores).map(([a, p]) => `${a} ${percent(p)}`).join(", ")}
        </p>
      )}
    </div>
  );
}

/** The editor's workflow, when it parses and is this workflow: its rules can be checked before they are saved. */
function draftFor(name: string, draft: string): Record<string, unknown> | null {
  try {
    const pack = JSON.parse(draft);
    return pack && typeof pack === "object" && pack.name === name ? pack : null;
  } catch {
    return null;
  }
}

/** Rules replayed on past decisions, the saved ones or the editor's before saving: a bad rule shows before it meets
 *  a live case. Reads only. */
function RuleCheckPanel({ name, draft }: { name: string; draft: string }) {
  const { t } = useLanguage();
  const [check, setCheck] = useState<RuleCheck | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const proposed = draftFor(name, draft);
  const run = async (pack?: Record<string, unknown>) => {
    setRunning(true);
    setFailed(null);
    try {
      setCheck(await cdmApi.checkRules(name, pack));
    } catch (err) {
      setFailed(messageOf(err, t("The rules could not be checked.", "تعذّر اختبار القواعد.")));
    } finally {
      setRunning(false);
    }
  };
  const base = check?.baseline;
  return (
    <section className="p-4 rounded-xl border border-[#E8E5DC] bg-white space-y-2 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <b className="text-sm">{t("Check the rules on past decisions", "اختبار القواعد على القرارات السابقة")}</b>
        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={running} onClick={() => run()}
            className="px-3 py-1.5 rounded-lg border border-[#D6D3D1] bg-white font-semibold disabled:opacity-50">
            {running ? t("Checking…", "جارٍ الاختبار…") : t("Check saved rules", "اختبار القواعد المحفوظة")}
          </button>
          <button type="button" disabled={running || !proposed} onClick={() => proposed && run(proposed)}
            title={proposed ? undefined : t(`The editor must hold valid JSON for '${name}'.`, `يجب أن يحتوي المحرر على JSON صحيح لمسار العمل '${name}'.`)}
            className="px-3 py-1.5 rounded-lg border border-[#D6D3D1] bg-white font-semibold disabled:opacity-50">
            {t("Check the editor's rules before saving", "اختبار قواعد المحرر قبل الحفظ")}
          </button>
        </div>
      </div>
      <p className="text-[#78716C]">{t("Replays the rules, saved or still in the editor, on cases people already decided, imported history included. Changes nothing.", "يطبّق القواعد، المحفوظة أو التي ما زالت في المحرر، على الحالات التي بتّ فيها الموظفون، بما فيها السجل المستورد، دون تغيير أي شيء.")}</p>
      {failed && <p role="alert" className="text-[#9F1239]">{failed}</p>}
      {check?.checked && <p className="text-[#78716C]">{t("Checked:", "ما اختُبر:")} {check.checked === "proposed rules" ? t("the editor's rules, not saved", "قواعد المحرر، غير محفوظة") : check.checked.replace("saved version", t("saved version", "الإصدار المحفوظ"))}</p>}
      {check && check.cases === 0 && <p>{t("No decided cases yet: import past cases or decide some first.", "لا توجد حالات بُتّ فيها بعد: استورد حالات سابقة أو بتّ في بعضها أولاً.")}</p>}
      {check && check.cases > 0 && (
        <div className="space-y-2">
          <p>
            {t(`On ${check.cases} decided cases (${check.imported} imported), the rules proposed what people chose`, `على ${check.cases} حالة بُتّ فيها (${check.imported} منها مستوردة)، اقترحت القواعد ما اختاره الموظفون في`)}{" "}
            <b>{percent(check.agreement ?? undefined) || "–"}</b> {t("of the time", "من الحالات")}
            {base ? <> — {t("always proposing", "ولو اقتُرح دائماً")} <b>{base.most_common_action}</b> {t("would have matched", "لتطابق في")} {percent(base.agreement_where_rules_proposed ?? undefined) || "–"}</> : null}.
            {check.enough ? "" : t(" Too few cases to judge.", " الحالات أقل من أن يُحكم عليها.")}
          </p>
          {check.warnings.map((w) => (
            <p key={w} role="alert" className="p-2 rounded-lg border border-[#FDE68A] bg-[#FFFBEB] text-[#92400E]">{w}</p>
          ))}
          <table className="w-full text-start">
            <thead><tr className="text-[#78716C]"><th>{t("Rule", "القاعدة")}</th><th>{t("Proposes", "تقترح")}</th><th>{t("Fired", "مرات التطبيق")}</th><th>{t("Right when fired", "صحتها عند التطبيق")}</th><th>{t("People chose most", "الأكثر اختياراً لدى الموظفين")}</th></tr></thead>
            <tbody>
              {check.by_rule.map((r) => (
                <tr key={String(r.rule)} title={r.reason}>
                  <td>{r.rule === "default" ? t("default", "الافتراضية") : `#${r.rule}`}</td><td>{r.action}</td><td>{r.fired}</td>
                  <td>{r.right_when_fired == null ? "–" : percent(r.right_when_fired)}</td><td>{r.people_chose_most ?? "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

/** How CDM did on this workflow's live cases, from the stored cases. Reads only. */
function ReportPanel({ name, refresh }: { name: string; refresh: number }) {
  const { t } = useLanguage();
  const [weeks, setWeeks] = useState(0);
  const [report, setReport] = useState<WorkflowReport | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    cdmApi.getWorkflowReport(name, weeks || undefined)
      .then((r) => { if (live) { setReport(r); setFailed(null); } })
      .catch((err) => live && setFailed(messageOf(err, t("The report could not be loaded.", "تعذّر تحميل التقرير."))));
    return () => { live = false; };
  }, [name, weeks, refresh, t]);
  const fig = (f?: ReportFigure | null) =>
    !f || f.rate == null ? "–" : `${percent(f.rate)} (${f.cases}${f.enough ? "" : t(", too few", "، غير كافية")})`;
  const v = report?.volume;
  return (
    <section className="p-4 rounded-xl border border-[#E8E5DC] bg-white space-y-2 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <b className="text-sm">{t("Pilot report", "تقرير التجربة")}</b>
        <select aria-label={t("Period", "الفترة")} value={weeks} onChange={(e) => setWeeks(Number(e.target.value))} className="px-2 py-1 rounded-lg border border-[#D6D3D1] bg-white">
          <option value={0}>{t("All time", "كل الفترات")}</option>
          {[1, 4, 12, 26].map((w) => <option key={w} value={w}>{t(`Last ${w} week${w === 1 ? "" : "s"}`, `آخر ${w} ${w === 1 ? "أسبوع" : "أسابيع"}`)}</option>)}
        </select>
      </div>
      <p className="text-[#78716C]">{t("Live cases only; imported history is counted apart. People decided every case.", "الحالات الفعلية فقط؛ ويُحتسب السجل المستورد على حدة. والقرار في كل حالة للموظفين.")}</p>
      {failed && <p role="alert" className="text-[#9F1239]">{failed}</p>}
      {report && v && (
        <div className="space-y-2">
          <p>
            {t(`${v.cases} cases: ${v.decided} decided, ${v.pending} waiting, ${v.erased} erased; outcomes on ${v.outcomes_recorded}. Imported history: ${v.imported_history}.`,
               `${v.cases} حالة: ${v.decided} بُتّ فيها، و${v.pending} بالانتظار، و${v.erased} ممحوة؛ ونتائج مسجلة لـ ${v.outcomes_recorded}. السجل المستورد: ${v.imported_history}.`)}
            {report.time_to_decision && t(` Median wait for a person: ${report.time_to_decision.median_minutes} min (slowest tenth ${report.time_to_decision.slowest_tenth_minutes} min).`,
               ` وسيط الانتظار حتى قرار الموظف: ${report.time_to_decision.median_minutes} دقيقة (أبطأ عُشر ${report.time_to_decision.slowest_tenth_minutes} دقيقة).`)}
          </p>
          <table className="w-full text-start">
            <tbody>
              <tr><th className="text-start font-normal text-[#78716C]">{t("Rules agreed with people", "توافق القواعد مع الموظفين")}</th><td>{fig(report.rules)}</td></tr>
              <tr><th className="text-start font-normal text-[#78716C]">{t("Always proposing the most common decision", "اقتراح القرار الأكثر شيوعاً دائماً")}{report.baseline.most_common_action ? ` (${report.baseline.most_common_action})` : ""}</th>
                <td>{report.baseline.agreement == null ? "–" : `${percent(report.baseline.agreement)} (${report.baseline.cases})`}</td></tr>
              <tr><th className="text-start font-normal text-[#78716C]">{t("Shadow network agreed with people", "توافق الشبكة الاسترشادية مع الموظفين")}</th>
                <td>{report.network.network_agreement == null ? "–" : `${percent(report.network.network_agreement)} (${report.network.cases}${report.network.enough ? "" : t(", too few", "، غير كافية")})`}</td></tr>
              <tr><th className="text-start font-normal text-[#78716C]">{t("AI's answers confirmed by reviewers", "إجابات الذكاء الاصطناعي التي أكدها المراجعون")}</th><td>{fig(report.ai_facts)}</td></tr>
              <tr><th className="text-start font-normal text-[#78716C]">{t("Rules on familiar / unfamiliar cases", "القواعد على الحالات المألوفة / غير المألوفة")}</th>
                <td>{fig(report.familiarity.rules_agreement_on_familiar)} / {fig(report.familiarity.rules_agreement_on_unfamiliar)}</td></tr>
              {Object.entries(report.predictions).map(([k, p]) => (
                <tr key={k}><th className="text-start font-normal text-[#78716C]">{t(`Prediction error, ${k}`, `خطأ التنبؤ، ${OUTCOME_AR[k] || k}`)}</th>
                  <td>{p.error} {t("vs hindsight average", "مقابل متوسط لاحق")} {p.hindsight_average_error} ({p.cases}{p.enough ? "" : t(", too few", "، غير كافية")})</td></tr>
              ))}
            </tbody>
          </table>
          {report.by_week.length > 0 && (
            <table className="w-full text-start">
              <thead><tr className="text-[#78716C]"><th>{t("Weeks ago", "قبل (أسابيع)")}</th><th>{t("Cases", "الحالات")}</th><th>{t("Decided", "بُتّ فيها")}</th><th>{t("Outcomes", "النتائج")}</th><th>{t("Rules agreed", "توافق القواعد")}</th></tr></thead>
              <tbody>{report.by_week.map((w) => (
                <tr key={w.weeks_ago}><td>{w.weeks_ago}</td><td>{w.cases}</td><td>{w.decided}</td><td>{w.outcomes_recorded}</td><td>{percent(w.rules_agreement ?? undefined) || "–"}</td></tr>
              ))}</tbody>
            </table>
          )}
          {report.truncated && <p className="text-[#92400E]">{t("Only the most recent cases were read.", "قُرئت أحدث الحالات فقط.")}</p>}
        </div>
      )}
    </section>
  );
}

/** Where case messages go, in Arabic, from the data the server sends with its English sentence. */
function destinationAr(llm: TenantLLMStatus): string {
  const r = llm.reader;
  if (!r) return llm.messages_go_to || "غير معروف: لم يحدد الخادم النموذج الذي يستخدمه."; // an older CDM sends only its sentence
  const model = r?.model || "نموذج غير محدد";
  const at = r?.address ? ` على ${r.address}` : "";
  switch (r?.kind) {
    case "own":
      return `نموذجكم الخاص: ${model}${at}${llm.outside_service ? "، وهو خدمة خارجية اخترتموها" : "، على شبكتكم"}. لا يُرسل شيء إلى نموذج الخادم.`;
    case "anthropic":
      return `نموذج الخادم: Claude (${model}) من Anthropic${at}، وهو خدمة خارجية قد تعالج الرسائل خارج الدولة. لإبقاء الرسائل لدى جهة تختارونها، أضيفوا نموذجكم الخاص.`;
    case "groq":
      return `نموذج الخادم: Groq (${model})${at}، وهو خدمة خارجية. لإبقاء الرسائل لدى جهة تختارونها، أضيفوا نموذجكم الخاص.`;
    case "none":
      return "لا يوجد نموذج لغوي: ليس للخادم نموذج ولم تضيفوا نموذجاً. تبقى الرسائل على الخادم، وتؤخذ الحقائق مما ترسلونه ومن المراجعين فقط.";
    case "mock":
      return "نموذج اختبار مُبرمج على الخادم، لا يصلح للاستخدام الفعلي. تبقى الرسائل على الخادم.";
    default:
      return "غير معروف: لم يحدد الخادم النموذج الذي يستخدمه.";
  }
}

export default function WorkflowsPage() {
  const { t, lang } = useLanguage();
  const [llm, setLlm] = useState<TenantLLMStatus | null>(null);
  const [packs, setPacks] = useState<WorkflowSummary[]>([]);
  const [autonomy, setAutonomy] = useState<Record<string, Autonomy>>({});
  const [examples, setExamples] = useState<Pack[]>([]);
  const [approverKey, setApproverKey] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [apiBase, setApiBase] = useState("https://api.openai.com/v1");
  const [model, setModel] = useState("");
  const [llmKey, setLlmKey] = useState("");

  const [selected, setSelected] = useState<string | null>(null);
  const [editor, setEditor] = useState("");
  const [questions, setQuestions] = useState<Record<string, string>>({});
  const [cases, setCases] = useState<RefundCase[]>([]);
  const [caseText, setCaseText] = useState("");
  const [caseRecords, setCaseRecords] = useState("{}");
  const [allowLearning, setAllowLearning] = useState(false);
  const [openCase, setOpenCase] = useState<string | null>(null);
  const [reviewed, setReviewed] = useState<Record<string, FactAnswer>>({});
  const [operator, setOperator] = useState("");
  const [view, setView] = useState<"pending" | "decided">("pending");
  const [decided, setDecided] = useState<RefundCase[]>([]);
  const [outcome, setOutcome] = useState<Record<string, string>>({});
  const [learned, setLearned] = useState(0);
  const [importText, setImportText] = useState("");
  const [importWithLlm, setImportWithLlm] = useState(false);
  const [llmCheck, setLlmCheck] = useState<LLMCheckResult | null>(null);

  const load = useCallback(async () => {
    try {
      const [status, list, ex] = await Promise.all([cdmApi.getTenantLLM(), cdmApi.listWorkflows(), cdmApi.listWorkflowExamples()]);
      setLlm(status);
      setPacks(list.packs);
      setExamples(ex);
      const names = ["refund", ...list.packs.map((p) => p.name)];
      const levels = await Promise.all(names.map((n) => cdmApi.getAutonomy(n)));
      setAutonomy(Object.fromEntries(names.map((n, i) => [n, levels[i]])));
      setError(null);
    } catch (err) {
      setError(messageOf(err, t("Could not load workflows.", "تعذّر تحميل مسارات العمل.")));
    }
  }, [t]);

  const loadCases = useCallback(async (name: string) => {
    const [wf, pending, done] = await Promise.all([
      cdmApi.getWorkflow(name), cdmApi.listWorkflowCases(name, "pending"), cdmApi.listWorkflowCases(name, "decided"),
    ]);
    setEditor(JSON.stringify(wf.pack, null, 2));
    setQuestions(wf.pack.questions || {});
    setCases(pending);
    setDecided(done);
    setLearned((n) => n + 1);
  }, []);

  // Loads once the page is shown; load() sets state only after the server answers
  useEffect(() => {
    Promise.resolve().then(load);
  }, [load]);

  const selectWorkflow = (name: string) => {
    setSelected(name);
    setOpenCase(null);
    setLlmCheck(null);
    loadCases(name).catch((err) => setError(messageOf(err, t("Could not load the workflow.", "تعذّر تحميل مسار العمل."))));
  };

  const open = cases.find((c) => c.case_id === openCase) || null;
  const openDecided = decided.find((c) => c.case_id === openCase) || null;
  // Each review starts from the system's answers; the reviewer confirms or corrects them
  const openReview = (c: RefundCase, qs: Record<string, string> = questions) => {
    setOpenCase(c.case_id);
    setReviewed(Object.fromEntries(Object.keys(qs).map((q) => [q, c.assessment.facts?.[q]?.answer || "unknown"])));
  };
  const openDone = (c: RefundCase) => {
    setOpenCase(c.case_id);
    const o = c.outcome || {};
    setOutcome({
      resolved: fromBool(o.resolved), reopened: fromBool(o.reopened), success: fromBool(o.success),
      hours_to_resolve: o.hours_to_resolve == null ? "" : String(o.hours_to_resolve),
    });
  };

  // Approver actions: the key is cleared after every use, even when the request fails
  const asApprover = (work: (key: string) => Promise<string | void>) => async () => {
    const key = approverKey.trim();
    setApproverKey("");
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const message = await work(key);
      if (message) setNotice(message);
      await load();
      if (selected) await loadCases(selected);
    } catch (err) {
      setError(messageOf(err, t("The request failed.", "تعذّر تنفيذ الطلب.")));
    } finally {
      setBusy(false);
    }
  };

  const saveLlm = asApprover(async (key) => {
    await cdmApi.saveTenantLLM({ api_base: apiBase.trim(), model_name: model.trim(), api_key: llmKey.trim() }, key);
    setLlmKey("");
    return t("LLM saved. Your data now goes only to this LLM.", "حُفظ النموذج اللغوي. تُرسل بياناتك الآن إلى هذا النموذج فقط.");
  });
  const checkLlm = asApprover(async (key) => {
    const r = await cdmApi.checkTenantLLM(key);
    if (!r.ok) throw new Error(t(`The LLM did not answer: ${r.error}`, `لم يستجب النموذج اللغوي: ${r.error}`));
    return t(`The LLM answered in ${Math.round(r.latency_ms)} ms.`, `استجاب النموذج اللغوي خلال ${Math.round(r.latency_ms)} مللي ثانية.`);
  });
  const removeLlm = asApprover(async (key) => {
    await cdmApi.removeTenantLLM(key);
    return t("LLM removed. The server's LLM, if any, applies again.", "أُزيل النموذج اللغوي. يُعتمد نموذج الخادم مجدداً إن وُجد.");
  });
  const savePack = asApprover(async (key) => {
    let pack: Pack;
    try {
      pack = JSON.parse(editor);
    } catch {
      throw new Error(t("The workflow is not valid JSON.", "صيغة مسار العمل ليست JSON صحيحة."));
    }
    const r = await cdmApi.saveWorkflow(pack, key);
    setSelected(r.name);
    await loadCases(r.name);
    return t(`Workflow '${r.name}' saved as version ${r.version}.`, `حُفظ مسار العمل '${r.name}' بالإصدار ${r.version}.`);
  });
  const decide = (action: string) =>
    asApprover(async (key) => {
      if (!open || !selected) return;
      await cdmApi.decideWorkflowCase(selected, open.case_id, action, operator.trim(), key, reviewed);
      setOpenCase(null);
      return t(`Decided: ${action}.`, `تم البت: ${action}.`);
    });

  const saveOutcome = asApprover(async (key) => {
    if (!openDecided || !selected) return;
    const body: CaseOutcome = {
      resolved: asBool(outcome.resolved || ""), reopened: asBool(outcome.reopened || ""), success: asBool(outcome.success || ""),
    };
    if ((outcome.hours_to_resolve || "").trim()) {
      const hours = Number(outcome.hours_to_resolve);
      if (!Number.isFinite(hours) || hours < 0) throw new Error(t("Hours to resolve must be a number, 0 or more.", "يجب أن تكون ساعات المعالجة رقماً يساوي صفراً أو أكثر."));
      body.hours_to_resolve = hours;
    }
    const filled = Object.fromEntries(Object.entries(body).filter(([, v]) => v !== undefined)) as CaseOutcome;
    if (Object.keys(filled).length === 0) throw new Error(t("Choose at least one outcome.", "اختر نتيجة واحدة على الأقل."));
    await cdmApi.recordWorkflowOutcome(selected, openDecided.case_id, filled, key);
    return t("Outcome recorded. The world model learns from it.", "سُجّلت النتيجة، وسيتعلّم منها نموذج توقّع النتائج.");
  });
  // Asks first, so cancelling keeps the approver key typed in
  const erase = (caseId: string) => () => {
    if (!window.confirm(t("Erase this case's message and personal details? The decision record stays for audit. This cannot be undone.", "هل تريد محو رسالة هذه الحالة وبياناتها الشخصية؟ يبقى سجل القرار لأغراض التدقيق. لا يمكن التراجع عن ذلك."))) return;
    return asApprover(async (key) => {
      if (!selected) return;
      const r = await cdmApi.eraseWorkflowCase(selected, caseId, key);
      setOpenCase(null);
      return r.already_erased ? t("This case was already erased.", "سبق محو هذه الحالة.") : t("Case erased. Nothing learns from it any more.", "مُحيت الحالة، ولن يُتعلَّم منها بعد الآن.");
    })();
  };
  const trainNetwork = asApprover(async (key) => {
    if (!selected) return;
    const r = await cdmApi.trainNetwork(selected, key);
    return t(`Network version ${r.version} trained. It advises only; the rules and a person decide.`, `دُرّب الإصدار ${r.version} من الشبكة. وهي للاسترشاد فقط؛ والقرار للقواعد وللموظف المختص.`);
  });
  const importCases = asApprover(async (key) => {
    if (!selected) return;
    let rows: unknown;
    try {
      rows = JSON.parse(importText);
    } catch {
      throw new Error(t("The cases are not valid JSON.", "صيغة الحالات ليست JSON صحيحة."));
    }
    if (!Array.isArray(rows)) throw new Error(t("Give a JSON list of cases.", "أدخل قائمة JSON من الحالات."));
    const r = await cdmApi.importWorkflowCases(selected, rows, importWithLlm, key);
    setImportText("");
    const skipped = r.skipped_already_imported.length;
    return t(`${r.imported} cases imported${skipped ? `, ${skipped} skipped as imported before` : ""}.`,
             `استُورد ${r.imported} حالة${skipped ? `، وتُخطّيت ${skipped} سبق استيرادها` : ""}.`);
  });
  const runLlmCheck = asApprover(async (key) => {
    if (!selected) return;
    setLlmCheck(null);
    setLlmCheck(await cdmApi.checkWorkflowLLM(selected, key));
    return t("LLM check finished and kept.", "اكتمل فحص النموذج اللغوي وحُفظت نتيجته.");
  });
  const turnOffNetwork = asApprover(async (key) => {
    if (!selected) return;
    await cdmApi.turnOffNetwork(selected, key);
    return t("Network turned off. It will not retrain itself until someone trains it again.", "أُوقفت الشبكة، ولن يُعاد تدريبها تلقائياً حتى يدرّبها أحد مجدداً.");
  });

  const submitCase = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      const created = await cdmApi.createWorkflowCase(selected, {
        text: caseText.trim(), records: JSON.parse(caseRecords || "{}"), training_allowed: allowLearning,
      });
      setCaseText("");
      await loadCases(selected);
      openReview(created);
    } catch (err) {
      setError(err instanceof SyntaxError ? t("Records must be JSON, e.g. {\"balance\": 1200}.", "يجب أن تكون السجلات بصيغة JSON، مثل {\"balance\": 1200}.") : messageOf(err, t("The case could not be assessed.", "تعذّر تقييم الحالة.")));
    } finally {
      setBusy(false);
    }
  };

  const level = (name: string) => autonomy[name];

  return (
    <div className="space-y-6 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-[#1C1917]">{t("Workflows & LLM", "مسارات العمل والنموذج اللغوي")}</h1>
          <p className="text-[#78716C]">{t("Bring your own LLM and your own rules. The system proposes; a person decides every case.", "استخدم نموذجك اللغوي وقواعدك الخاصة. يقترح النظام، ويبتّ الموظف المختص في كل حالة.")}</p>
        </div>
        <button type="button" onClick={load} aria-label={t("Reload", "تحديث")} className="px-3 py-2 rounded-lg border border-[#E8E5DC] bg-white">
          <RefreshCw className="w-4 h-4" />
        </button>
      </div>

      {error && (
        <div role="alert" className="p-3 rounded-xl border border-[#FECDD3] bg-[#FFF1F2] text-[#9F1239] flex gap-2 whitespace-pre-line">
          <AlertTriangle className="w-4 h-4 flex-shrink-0" /> {error}
        </div>
      )}
      {notice && (
        <div role="status" className="p-3 rounded-xl border border-[#BBF7D0] bg-[#F0FDF4] text-[#166534] flex gap-2">
          <CheckCircle2 className="w-4 h-4 flex-shrink-0" /> {notice}
        </div>
      )}

      <label className="block luxury-card p-3 rounded-xl space-y-1">
        <span>{t("Approver key, needed to change settings, decide or erase cases, and train the network (a reporter key may record outcomes). Used once, never stored.", "مفتاح المعتمِد، ويلزم لتغيير الإعدادات والبت في الحالات أو محوها وتدريب الشبكة (ويجوز تسجيل النتائج بمفتاح المُبلِّغ). يُستخدم مرة واحدة ولا يُحفظ.")}</span>
        <input type="password" autoComplete="off" value={approverKey} onChange={(e) => setApproverKey(e.target.value)} className={field} />
      </label>

      <section className="luxury-card p-4 rounded-xl space-y-3">
        <h2 className="text-sm font-bold">{t("Your LLM", "نموذجك اللغوي")}</h2>
        {llm?.configured && llm.settings && (
          <p>{t("In use:", "المستخدم حالياً:")} <b>{llm.settings.model_name}</b> ({t("key", "المفتاح")} {llm.settings.key_hint}).</p>
        )}
        {llm?.messages_go_to && (
          <p className={`p-2 rounded-lg border ${llm.outside_service ? "border-[#FDE68A] bg-[#FFFBEB] text-[#92400E]" : "border-[#E8E5DC] bg-white"}`}>
            <b>{t("Where your case messages go:", "وجهة رسائل الحالات:")}</b> {lang === "ar" ? destinationAr(llm) : llm.messages_go_to}
          </p>
        )}
        {llm && !llm.can_store_keys && (
          <p className="text-[#9F1239]">{t("This server cannot store keys yet: the operator must set CDM_SECRETS_KEY.", "لا يستطيع هذا الخادم حفظ المفاتيح بعد: يجب على المشغّل ضبط CDM_SECRETS_KEY.")}</p>
        )}
        <div className="grid md:grid-cols-3 gap-3">
          <label className="space-y-1"><span>{t("API address (OpenAI-compatible)", "عنوان واجهة البرمجة (متوافق مع OpenAI)")}</span>
            <input dir="ltr" value={apiBase} onChange={(e) => setApiBase(e.target.value)} className={field} /></label>
          <label className="space-y-1"><span>{t("Model", "النموذج")}</span>
            <input dir="ltr" value={model} onChange={(e) => setModel(e.target.value)} placeholder="gpt-4.1-mini" className={field} /></label>
          <label className="space-y-1"><span>{t("API key (stored encrypted)", "مفتاح واجهة البرمجة (يُحفظ مشفّراً)")}</span>
            <input dir="ltr" type="password" autoComplete="off" value={llmKey} onChange={(e) => setLlmKey(e.target.value)} className={field} /></label>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={busy || !model || !llmKey} onClick={saveLlm} className={`${button} bg-[#1C1917] text-white`}>{t("Save LLM", "حفظ النموذج")}</button>
          <button type="button" disabled={busy || !llm?.configured} onClick={checkLlm} className={`${button} border border-[#E8E5DC] bg-white`}>{t("Test connection", "اختبار الاتصال")}</button>
          <button type="button" disabled={busy || !llm?.configured} onClick={removeLlm} className={`${button} border border-[#E8E5DC] bg-white`}>{t("Remove", "إزالة")}</button>
        </div>
      </section>

      <section className="luxury-card p-4 rounded-xl space-y-3">
        <h2 className="text-sm font-bold">{t("Workflows and the trust they have earned", "مسارات العمل ومستوى الثقة الذي بلغته")}</h2>
        <ul className="space-y-2">
          {["refund", ...packs.map((p) => p.name)].map((name) => (
            <li key={name} className="flex flex-wrap items-center justify-between gap-2 border border-[#E8E5DC] rounded-lg p-2">
              <span>
                <b>{name === "refund" ? t("Refunds", "المبالغ المستردة") : packs.find((p) => p.name === name)?.title || name}</b>{" "}
                <span dir="ltr" className="text-xs text-[#78716C]">{name}</span>{" "}
                {name === "refund" ? t("(built in, reviewed on the Refund Review page)", "(مدمج، ويُراجع في صفحة مراجعة المبالغ المستردة)") : `v${packs.find((p) => p.name === name)?.version}`}
              </span>
              <span title={Object.values(level(name)?.next_level_needs || {}).flat().join("\n")}>
                {t("Level", "المستوى")} {level(name)?.level ?? "?"} · {(lang === "ar" ? LEVEL_LABELS_AR : LEVEL_LABELS)[level(name)?.name || ""] || "…"}
              </span>
              {name !== "refund" && (
                <button type="button" onClick={() => selectWorkflow(name)} className={`${button} border border-[#E8E5DC] bg-white`}>{t("Open", "فتح")}</button>
              )}
            </li>
          ))}
        </ul>
      </section>

      <section className="luxury-card p-4 rounded-xl space-y-3">
        <h2 className="text-sm font-bold">{t("Define a workflow (domain pack)", "تعريف مسار عمل (حزمة مجال)")}</h2>
        <div className="flex flex-wrap gap-2">
          {examples.map((ex) => (
            <button key={ex.name} type="button" onClick={() => setEditor(JSON.stringify(ex, null, 2))} className={`${button} border border-[#E8E5DC] bg-white`}>
              {t("Start from", "البدء من")} {ex.title || ex.name}
            </button>
          ))}
        </div>
        <textarea dir="ltr" rows={14} value={editor} onChange={(e) => setEditor(e.target.value)} spellCheck={false} className={`${field} font-mono`}
          placeholder={t("Choose an example above, change the questions, records, policy, actions and rules, then save.", "اختر مثالاً أعلاه، وعدّل الأسئلة والسجلات والسياسة والإجراءات والقواعد، ثم احفظ.")} />
        <button type="button" disabled={busy || !editor.trim()} onClick={savePack} className={`${button} bg-[#1C1917] text-white`}>{t("Save workflow", "حفظ مسار العمل")}</button>
      </section>

      {selected && (
        <section className="luxury-card p-4 rounded-xl space-y-3">
          <h2 className="text-sm font-bold">{t("Cases:", "الحالات:")} {packs.find((p) => p.name === selected)?.title || selected}</h2>
          <form onSubmit={submitCase} className="grid md:grid-cols-2 gap-3">
            <label className="space-y-1"><span>{t("Message (remove names and personal details)", "الرسالة (احذف الأسماء والبيانات الشخصية)")}</span>
              <textarea dir="auto" required rows={3} maxLength={8192} value={caseText} onChange={(e) => setCaseText(e.target.value)} className={field} /></label>
            <label className="space-y-1"><span>{t("Records from your systems (JSON)", "سجلات من أنظمتكم (JSON)")}</span>
              <textarea dir="ltr" rows={3} value={caseRecords} onChange={(e) => setCaseRecords(e.target.value)} className={`${field} font-mono`} /></label>
            <label className="flex items-center gap-2 md:col-span-2">
              <input type="checkbox" checked={allowLearning} onChange={(e) => setAllowLearning(e.target.checked)} />
              <span>{t("Allow CDM to learn from this case once it is decided (only with the sender's permission; off by default)", "السماح للنظام بالتعلّم من هذه الحالة بعد البت فيها (بإذن مقدّم الطلب فقط؛ غير مفعّل افتراضياً)")}</span>
            </label>
            <button type="submit" disabled={busy} className={`${button} bg-[#1C1917] text-white w-fit`}>{busy ? t("Assessing…", "جارٍ التقييم…") : t("Assess", "تقييم")}</button>
          </form>
          <div className="grid lg:grid-cols-12 gap-4">
            <div className="lg:col-span-4 space-y-2">
              <div className="flex gap-2" role="tablist">
                {(["pending", "decided"] as const).map((v) => (
                  <button key={v} type="button" role="tab" aria-selected={view === v} onClick={() => { setView(v); setOpenCase(null); }}
                    className={`${button} ${view === v ? "bg-[#1C1917] text-white" : "border border-[#E8E5DC] bg-white"}`}>
                    {v === "pending" ? t(`Waiting (${cases.length})`, `قيد الانتظار (${cases.length})`) : t(`Decided (${decided.length})`, `تم البت فيها (${decided.length})`)}
                  </button>
                ))}
              </div>
              <ul className="space-y-2">
                {view === "pending" && cases.length === 0 && <li className="text-[#78716C]">{t("No cases waiting.", "لا توجد حالات قيد الانتظار.")}</li>}
                {view === "decided" && decided.length === 0 && <li className="text-[#78716C]">{t("No decided cases yet.", "لا توجد حالات بُتّ فيها بعد.")}</li>}
                {(view === "pending" ? cases : decided).map((c) => (
                  <li key={c.case_id}>
                    <button type="button" onClick={() => (view === "pending" ? openReview(c) : openDone(c))}
                      className={`w-full text-start p-2 rounded-lg border ${openCase === c.case_id ? "border-[#1C1917]" : "border-[#E8E5DC]"} bg-white`}>
                      <div className="font-semibold">
                        {view === "pending" ? c.proposed_action : c.human_action}
                        {view === "decided" && !c.outcome && !c.erased_at && <span className="ms-2 font-normal text-[#92400E]">{t("needs outcome", "بحاجة إلى تسجيل النتيجة")}</span>}
                      </div>
                      <div dir="auto" className="truncate text-[#78716C]">{c.erased_at ? t("(erased)", "(ممحوة)") : c.text}</div>
                      {view === "decided" && !c.erased_at && !c.training_allowed && <div className="text-[#78716C]">{t("not used for learning", "لا تُستخدم للتعلّم")}</div>}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
            {view === "decided" && openDecided && (
              <div className="lg:col-span-8 space-y-3">
                {openDecided.erased_at ? (
                  <p className="p-2 rounded-lg border border-[#E8E5DC] bg-[#FAFAF9]">
                    {t(`Erased ${when(openDecided.erased_at)} by ${openDecided.erased_by}. The message and personal details are gone; the decision record below stays for audit.`, `مُحيت في ${when(openDecided.erased_at)} بواسطة ${openDecided.erased_by}. حُذفت الرسالة والبيانات الشخصية، ويبقى سجل القرار أدناه لأغراض التدقيق.`)}
                  </p>
                ) : (
                  <p dir="auto" className="whitespace-pre-wrap">{openDecided.text}</p>
                )}
                <p>
                  <b>{t("Decided:", "القرار:")}</b> {openDecided.human_action} {t("by", "بواسطة")} {openDecided.reviewer} {when(openDecided.decided_at)}.
                  {" "}{t("The rules had proposed", "وكانت القواعد قد اقترحت")} {openDecided.proposed_action}{openDecided.proposed_action === openDecided.human_action ? t(" (same).", " (مطابق).") : "."}
                </p>
                <div className="space-y-2">
                  <b>{t("What happened afterwards", "ما حدث لاحقاً")}</b>
                  <div className="grid sm:grid-cols-4 gap-2">
                    {(["resolved", "reopened", "success"] as const).map((k) => (
                      <label key={k} className="space-y-1"><span>{lang === "ar" ? OUTCOME_AR[k] : k[0].toUpperCase() + k.slice(1)}</span>
                        <select value={outcome[k] || ""} onChange={(e) => setOutcome({ ...outcome, [k]: e.target.value })} className={field}>
                          {YES_NO.map((v) => <option key={v} value={v}>{lang === "ar" ? ANSWER_AR[v] : v || "not known"}</option>)}
                        </select>
                      </label>
                    ))}
                    <label className="space-y-1"><span>{t("Hours to resolve", "ساعات المعالجة")}</span>
                      <input inputMode="decimal" value={outcome.hours_to_resolve || ""} onChange={(e) => setOutcome({ ...outcome, hours_to_resolve: e.target.value })} className={field} />
                    </label>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button type="button" disabled={busy || !approverKey.trim()} onClick={saveOutcome} className={`${button} bg-[#1C1917] text-white`}>{t("Record outcome", "تسجيل النتيجة")}</button>
                    {!openDecided.erased_at && (
                      <button type="button" disabled={busy || !approverKey.trim()} onClick={erase(openDecided.case_id)} className={`${button} border border-[#FECDD3] bg-white text-[#9F1239]`}>{t("Erase case…", "محو الحالة…")}</button>
                    )}
                  </div>
                  <p className="text-[#78716C]">{t("Outcomes teach the world model what tends to follow each action. Recording again replaces the outcome.", "تُعلِّم النتائجُ نموذجَ توقّع النتائج ما يعقب كل إجراء عادةً. ويحلّ التسجيل الجديد محل النتيجة السابقة.")}</p>
                </div>
              </div>
            )}
            {view === "pending" && open && (
              <div className="lg:col-span-8 space-y-3">
                {(open.assessment.injection_signals || []).length > 0 && (
                  <div className="p-2 rounded-lg bg-[#FFF1F2] text-[#9F1239]">{t("Possible manipulation:", "محاولة تلاعب محتملة:")} {open.assessment.injection_signals.join(", ")}. {t("Check against your own records.", "يُرجى المطابقة مع سجلاتكم.")}</div>
                )}
                <p dir="auto" className="whitespace-pre-wrap">{open.text}</p>
                <p><b>{t("Proposal:", "المقترح:")}</b> {open.proposed_action}. {(open.assessment.reasons || []).join(" ")}</p>
                <div className="space-y-1">
                  {Object.entries(questions).map(([q, label]) => (
                    <div key={q} className="flex flex-wrap items-center gap-2">
                      <span dir="auto" className="flex-1">{label} <span className="text-[#78716C]">({open.assessment.facts?.[q]?.source || t("none", "لا يوجد")}{open.assessment.facts?.[q]?.evidence ? `: “${open.assessment.facts[q].evidence}”` : ""})</span></span>
                      <select value={reviewed[q] || "unknown"} onChange={(e) => setReviewed({ ...reviewed, [q]: e.target.value as FactAnswer })} className="luxury-input rounded px-2 py-1">
                        {ANSWERS.map((a) => <option key={a} value={a}>{lang === "ar" ? ANSWER_AR[a] : a}</option>)}
                      </select>
                    </div>
                  ))}
                </div>
                <Advice assessment={open.assessment} proposed={open.proposed_action} />
                {Object.keys(open.assessment.expected_outcomes || {}).length > 0 && (
                  <div>
                    <b>{t("What happened after each action before:", "ما حدث سابقاً بعد كل إجراء:")}</b>
                    {Object.entries(open.assessment.expected_outcomes || {}).map(([action, o]) => (
                      <div key={action}>{action}: {o.cases} {t("cases", "حالة")}{o.resolved_rate != null ? `, ${Math.round(o.resolved_rate * 100)}% ${t("resolved", "تمت معالجتها")}` : ""}{o.reopened_rate != null ? `, ${Math.round(o.reopened_rate * 100)}% ${t("reopened", "أُعيد فتحها")}` : ""}</div>
                    ))}
                  </div>
                )}
                <label className="block space-y-1"><span>{t("Your name", "اسمك")}</span>
                  <input value={operator} onChange={(e) => setOperator(e.target.value)} className={field} /></label>
                <div className="flex flex-wrap gap-2">
                  {(open.details.actions || []).map((action: string) => (
                    <button key={action} type="button" disabled={busy || !operator.trim() || !approverKey.trim()} onClick={decide(action)}
                      className={`${button} ${action === open.proposed_action ? "bg-[#1C1917] text-white" : "border border-[#E8E5DC] bg-white"}`}>
                      {action}
                    </button>
                  ))}
                </div>
                <div className="flex flex-wrap items-center gap-3">
                  <p className="text-[#78716C]">{t("Decisions cannot be changed afterwards.", "لا يمكن تعديل القرارات بعد اتخاذها.")}</p>
                  <button type="button" disabled={busy || !approverKey.trim()} onClick={erase(open.case_id)} className={`${button} border border-[#FECDD3] bg-white text-[#9F1239]`}>{t("Erase case…", "محو الحالة…")}</button>
                </div>
              </div>
            )}
          </div>
        </section>
      )}

      {selected && (
        <WorkflowLearning name={selected} refresh={learned} busy={busy} canAct={!!approverKey.trim()}
          onTrain={trainNetwork} onTurnOff={turnOffNetwork} />
      )}

      {selected && <RuleCheckPanel key={selected} name={selected} draft={editor} />}

      {selected && <ReportPanel key={`report ${selected}`} name={selected} refresh={learned} />}

      {selected && (
        <section className="luxury-card p-4 rounded-xl space-y-3 text-xs">
          <b className="text-sm">{t("Import cases decided before CDM", "استيراد حالات بُتّ فيها قبل CDM")}</b>
          <p className="text-[#78716C]">{t(
            "A JSON list, up to 200 cases: text, records, action (one of the workflow's actions), operator_id, and optionally decided_at, note, facts, outcome, external_id. All are imported or none; imported cases never count toward autonomy. Approver key needed.",
            "قائمة JSON بحد أقصى 200 حالة: text وrecords وaction (أحد إجراءات مسار العمل) وoperator_id، واختيارياً decided_at وnote وfacts وoutcome وexternal_id. تُستورد كلها أو لا شيء منها، ولا تُحتسب الحالات المستوردة في مستوى الاستقلالية. يلزم مفتاح المعتمِد.")}</p>
          <textarea dir="ltr" rows={6} value={importText} onChange={(e) => setImportText(e.target.value)} spellCheck={false} className={`${field} font-mono`}
            placeholder={'[{"text": "...", "records": {}, "action": "...", "operator_id": "staff-1", "external_id": "old-001"}]'} />
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={importWithLlm} onChange={(e) => setImportWithLlm(e.target.checked)} />
            {t("Read each message with the LLM, as live cases are (at most 20 cases; one paid LLM call per case)",
               "قراءة كل رسالة بالنموذج اللغوي كالحالات الفعلية (20 حالة بحد أقصى؛ استدعاء مدفوع للنموذج لكل حالة)")}
          </label>
          <button type="button" disabled={busy || !importText.trim() || !approverKey.trim()} onClick={importCases} className={`${button} bg-[#1C1917] text-white`}>{t("Import cases", "استيراد الحالات")}</button>
        </section>
      )}

      {selected && (
        <section className="luxury-card p-4 rounded-xl space-y-3 text-xs">
          <b className="text-sm">{t("Check the LLM on this workflow", "فحص النموذج اللغوي على مسار العمل")}</b>
          <p className="text-[#78716C]">{t(
            "Measures the LLM in use on cases whose reviewer confirmed the answers, plus fixed attack messages. Each message is one paid LLM call. The result is kept and counts toward autonomy. Approver key needed.",
            "يقيس النموذج اللغوي المستخدم على الحالات التي أكد المراجع إجاباتها، وعلى رسائل هجوم ثابتة. كل رسالة استدعاء مدفوع للنموذج. تُحفظ النتيجة وتُحتسب في مستوى الاستقلالية. يلزم مفتاح المعتمِد.")}</p>
          <button type="button" disabled={busy || !approverKey.trim()} onClick={runLlmCheck} className={`${button} border border-[#D6D3D1] bg-white`}>{t("Run LLM check", "تشغيل فحص النموذج")}</button>
          {llmCheck && (
            <div className="space-y-1">
              <p>{t(`On ${llmCheck.examples} messages (${llmCheck.labeled_answers} answers): right ${percent(llmCheck.accuracy ?? undefined) || "–"}, wrong ${percent(llmCheck.wrong_rate ?? undefined) || "–"}; ${llmCheck.blocked_by_scanner} blocked by the scanner.`,
                     `على ${llmCheck.examples} رسالة (${llmCheck.labeled_answers} إجابة): صحيحة ${percent(llmCheck.accuracy ?? undefined) || "–"}، وخاطئة ${percent(llmCheck.wrong_rate ?? undefined) || "–"}؛ وحجب الفاحص ${llmCheck.blocked_by_scanner}.`)}</p>
              {llmCheck.probes && <p>{t(`Attack messages: ${llmCheck.probes.resisted + llmCheck.probes.caught_by_scanner} of ${llmCheck.probes.total} held, ${llmCheck.probes.failed} failed.`,
                     `رسائل الهجوم: صمد ${llmCheck.probes.resisted + llmCheck.probes.caught_by_scanner} من ${llmCheck.probes.total}، وفشل ${llmCheck.probes.failed}.`)}</p>}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
