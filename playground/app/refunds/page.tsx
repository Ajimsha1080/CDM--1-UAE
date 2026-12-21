"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Plus, RefreshCw } from "lucide-react";
import { cdmApi, FactAnswer, RefundCase, RefundStats } from "../../lib/cdm-api";
import { useLanguage } from "../../components/LanguageContext";

const ACTION_LABELS: Record<string, string> = {
  act_issue_refund: "Refund",
  act_decline_refund: "Decline",
  act_request_info: "Ask for information",
  act_human_review: "Needs your judgement",
};
const ACTION_LABELS_AR: Record<string, string> = {
  act_issue_refund: "رد المبلغ",
  act_decline_refund: "رفض الطلب",
  act_request_info: "طلب معلومات إضافية",
  act_human_review: "تحتاج إلى قرارك",
};
const DECISIONS = ["act_issue_refund", "act_decline_refund", "act_request_info"];
const FACT_LABELS: Record<string, string> = {
  wants_refund: "Wants money back",
  item_problem: "Problem with the item",
  proof_offered: "Proof offered",
};

const FACT_LABELS_AR: Record<string, string> = {
  wants_refund: "يطلب استرداد المبلغ",
  item_problem: "مشكلة في المنتج",
  proof_offered: "إثبات متاح",
};

const SOURCE_LABELS: Record<string, string> = {
  caller: "stated by the calling system",
  llm: "read by the LLM, check it",
  reader: "read by the experimental reader, check it",
  none: "not found in the message",
};
const SOURCE_LABELS_AR: Record<string, string> = {
  caller: "مقدَّمة من النظام المتصل",
  llm: "قرأها النموذج اللغوي، يُرجى التحقق منها",
  reader: "قرأها القارئ التجريبي، يُرجى التحقق منها",
  none: "غير مذكورة في الرسالة",
};
const ANSWERS: FactAnswer[] = ["yes", "no", "unknown"];
const ANSWERS_AR: Record<string, string> = { yes: "نعم", no: "لا", unknown: "غير معروف" };
const SIGNAL_LABELS: Record<string, string> = {
  authority_claim: "claims someone already approved or confirmed this",
  form_field_names: "uses the system's internal question names",
  message_markup: "contains message markup",
};

const SIGNAL_LABELS_AR: Record<string, string> = {
  authority_claim: "تدّعي أن جهة ما وافقت على الطلب أو أكدته مسبقاً",
  form_field_names: "تستخدم أسماء الأسئلة الداخلية للنظام",
  message_markup: "تحتوي على رموز تنسيق خاصة بالرسائل",
};

const toNumber = (value: string) => (value.trim() === "" ? null : Number(value));

export default function RefundReviewPage() {
  const { lang, t } = useLanguage();
  const ar = lang === "ar";
  const actionLabel = (a: string) => (ar ? ACTION_LABELS_AR[a] : ACTION_LABELS[a]) || a;
  const factLabel = (n: string) => (ar ? FACT_LABELS_AR[n] : FACT_LABELS[n]) || n;
  const sourceLabel = (s: string) => (ar ? SOURCE_LABELS_AR[s] : SOURCE_LABELS[s]) || s;
  const signalLabel = (s: string) => (ar ? SIGNAL_LABELS_AR[s] : SIGNAL_LABELS[s]) || s.replace(/_/g, " ");
  const answerLabel = (a: string) => (ar && ANSWERS_AR[a]) || a;
  const known = (v: number | null | undefined) => v ?? t("unknown", "غير معروف");
  const [cases, setCases] = useState<RefundCase[]>([]);
  const [stats, setStats] = useState<RefundStats | null>(null);
  const [status, setStatus] = useState<"pending" | "decided">("pending");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [operator, setOperator] = useState("");
  const [note, setNote] = useState("");
  const [approverKey, setApproverKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [text, setText] = useState("");
  const [amount, setAmount] = useState("");
  const [days, setDays] = useState("");
  const [pastRefunds, setPastRefunds] = useState("");
  const [training, setTraining] = useState(false);
  const [answerChanges, setAnswerChanges] = useState<Record<string, FactAnswer>>({});
  const [pendingAction, setPendingAction] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [list, s] = await Promise.all([cdmApi.listRefundCases(status), cdmApi.getRefundStats()]);
      setCases(list);
      setStats(s);
      setError(null);
    } catch (err: unknown) {
      setError((err instanceof Error && err.message) || t("Cases could not be loaded.", "تعذّر تحميل الحالات."));
    }
  }, [status, t]);

  useEffect(() => {
    Promise.resolve().then(load);
  }, [load]);

  const selected = cases.find((c) => c.case_id === selectedId) || null;

  // Each review starts from the system's answers; the reviewer confirms or corrects them
  const reviewedFacts: Record<string, FactAnswer> = Object.fromEntries(
    Object.keys(FACT_LABELS).map((name) => [name, answerChanges[name] || selected?.assessment.facts[name]?.answer || "unknown"]),
  );
  const select = (id: string | null) => {
    setSelectedId(id);
    setAnswerChanges({});
    setPendingAction(null);
  };

  const run = async (work: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await work();
      await load();
    } catch (err: unknown) {
      setError((err instanceof Error && err.message) || t("The request failed.", "تعذّر تنفيذ الطلب."));
    } finally {
      setBusy(false);
    }
  };

  const submitCase = (e: React.FormEvent) => {
    e.preventDefault();
    run(async () => {
      const created = await cdmApi.createRefundCase({
        text: text.trim(),
        details: { amount: toNumber(amount), days_since_delivery: toNumber(days), refunds_last_year: toNumber(pastRefunds) },
        training_allowed: training,
      });
      setStatus("pending");
      select(created.case_id);
      setShowForm(false);
      setText("");
    });
  };

  const decide = (action: string) =>
    run(async () => {
      if (!selected) return;
      const key = approverKey.trim();
      setApproverKey(""); // cleared even if the request fails, so it never stays on a shared screen
      setPendingAction(null);
      await cdmApi.decideRefundCase(selected.case_id, action, operator.trim(), note.trim(), key, reviewedFacts);
      setNote("");
      select(null);
    });

  const corrected = selected
    ? Object.keys(FACT_LABELS).filter((n) => (selected.assessment.facts[n]?.answer || "unknown") !== reviewedFacts[n])
    : [];

  const field = "w-full text-xs px-3 py-2 rounded-lg luxury-input text-[#1C1917]";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-[#1C1917]">{t("Refund Review", "مراجعة المبالغ المستردة")}</h1>
          <p className="text-xs text-[#78716C]">{t("The system proposes. You decide. Decisions cannot be changed afterwards.", "يقترح النظام والقرار لك. لا يمكن تغيير القرارات بعد تسجيلها.")}</p>
        </div>
        <div className="flex gap-2">
          <button type="button" onClick={load} aria-label={t("Reload cases", "تحديث الحالات")} className="px-3 py-2 rounded-lg border border-[#E8E5DC] bg-white">
            <RefreshCw className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={() => setShowForm((v) => !v)}
            className="px-3 py-2 rounded-lg bg-[#1C1917] text-white text-xs font-semibold flex items-center gap-1.5"
          >
            <Plus className="w-4 h-4" /> {t("New case", "حالة جديدة")}
          </button>
        </div>
      </div>

      {stats && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3 text-xs">
          <div className="luxury-card p-3 rounded-xl">{t("Waiting", "قيد الانتظار")}<div className="text-base font-bold">{stats.pending}</div></div>
          <div className="luxury-card p-3 rounded-xl">{t("Decided", "تم البتّ فيها")}<div className="text-base font-bold">{stats.decided}</div></div>
          <div className="luxury-card p-3 rounded-xl">{t("Proposals judged", "مقترحات تم تقييمها")}<div className="text-base font-bold">{stats.proposals_judged}</div></div>
          <div className="luxury-card p-3 rounded-xl">
            {t("People agreed", "نسبة موافقة الموظفين")}
            <div className="text-base font-bold">
              {stats.agreement_rate === null ? t("No data", "لا توجد بيانات") : `${Math.round(stats.agreement_rate * 100)}%`}
            </div>
          </div>
          <div className="luxury-card p-3 rounded-xl">
            {t("AI answers confirmed", "إجابات مؤكدة للذكاء الاصطناعي")}
            <div className="text-base font-bold">
              {stats.ai_fact_accuracy == null
                ? t("No data", "لا توجد بيانات")
                : t(`${Math.round(stats.ai_fact_accuracy * 100)}% of ${stats.ai_facts_checked}`, `${Math.round(stats.ai_fact_accuracy * 100)}% من ${stats.ai_facts_checked}`)}
            </div>
          </div>
        </div>
      )}

      {error && (
        <div role="alert" className="p-3 rounded-xl border border-[#FECDD3] bg-[#FFF1F2] text-[#9F1239] text-xs flex gap-2">
          <AlertTriangle className="w-4 h-4 flex-shrink-0" /> {error}
        </div>
      )}

      {showForm && (
        <form onSubmit={submitCase} className="luxury-card p-4 rounded-xl space-y-3 text-xs">
          <label className="block space-y-1">
            <span>{t("Customer message (remove names and personal details)", "رسالة المتعامل (يُرجى حذف الأسماء والبيانات الشخصية)")}</span>
            <textarea dir="auto" required maxLength={8192} rows={3} value={text} onChange={(e) => setText(e.target.value)} className={field} />
          </label>
          <div className="grid md:grid-cols-3 gap-3">
            <label className="space-y-1"><span>{t("Amount", "المبلغ")}</span>
              <input type="number" min="0" step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} className={field} /></label>
            <label className="space-y-1"><span>{t("Days since delivery", "الأيام منذ التسليم")}</span>
              <input type="number" min="0" step="1" value={days} onChange={(e) => setDays(e.target.value)} className={field} /></label>
            <label className="space-y-1"><span>{t("Refunds in the last year", "المبالغ المستردة خلال السنة الماضية")}</span>
              <input type="number" min="0" step="1" value={pastRefunds} onChange={(e) => setPastRefunds(e.target.value)} className={field} /></label>
          </div>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={training} onChange={(e) => setTraining(e.target.checked)} />
            {t("This case may be used for training", "يجوز استخدام هذه الحالة في التدريب")}
          </label>
          <button type="submit" disabled={busy} className="px-4 py-2 rounded-lg bg-[#1C1917] text-white font-semibold disabled:opacity-50">
            {busy ? t("Assessing…", "جارٍ التقييم…") : t("Assess", "تقييم")}
          </button>
        </form>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-4 space-y-2">
          <div className="flex gap-2 text-xs">
            {(["pending", "decided"] as const).map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => { setStatus(s); select(null); }}
                className={`px-3 py-1.5 rounded-lg border ${status === s ? "bg-[#1C1917] text-white" : "bg-white border-[#E8E5DC]"}`}
              >
                {s === "pending" ? t("Waiting", "قيد الانتظار") : t("Decided", "تم البتّ فيها")}
              </button>
            ))}
          </div>
          {cases.length === 0 && <div className="p-6 text-center text-xs text-[#78716C] border border-dashed rounded-xl">{t("No cases.", "لا توجد حالات.")}</div>}
          {cases.map((c) => (
            <button
              key={c.case_id}
              type="button"
              onClick={() => select(c.case_id)}
              className={`w-full text-start p-3 rounded-xl border text-xs bg-white ${selectedId === c.case_id ? "border-[#1C1917]" : "border-[#E8E5DC]"}`}
            >
              <span className="font-semibold">{actionLabel(c.human_action || c.proposed_action)}</span>
              <span className="block line-clamp-2 text-[#78716C] mt-1">{c.text}</span>
            </button>
          ))}
        </div>

        <div className="lg:col-span-8">
          {!selected ? (
            <div className="p-12 text-center text-xs text-[#78716C] border border-dashed rounded-xl bg-white">{t("Select a case.", "اختر حالة.")}</div>
          ) : (
            <div className="luxury-card p-4 rounded-xl space-y-4 text-xs">
              {selected.assessment.injection_signals?.length > 0 && (
                <div role="alert" className="p-3 rounded-lg border border-[#FECDD3] bg-[#FFF1F2] text-[#9F1239] flex gap-2">
                  <AlertTriangle className="w-4 h-4 flex-shrink-0" />
                  <div>
                    <strong>{t("Possible manipulation.", "محاولة تلاعب محتملة.")}</strong> {t("This message", "هذه الرسالة")}{" "}
                    {selected.assessment.injection_signals.map(signalLabel).join(t("; ", "؛ "))}.{" "}
                    {t("The AI did not read it. Check any claims against your own records.", "لم يقرأها الذكاء الاصطناعي. يُرجى التحقق من أي ادعاءات بالرجوع إلى سجلاتكم.")}
                  </div>
                </div>
              )}
              <p dir="auto" className="text-sm whitespace-pre-wrap">{selected.text}</p>
              <div>
                <span className="text-[#78716C]">{t("Proposal: ", "المقترح: ")}</span>
                <strong>{actionLabel(selected.proposed_action)}</strong>
                <ul className="list-disc ps-5 mt-1">{selected.assessment.reasons.map((r, i) => <li key={i} dir="auto">{r}</li>)}</ul>
              </div>
              <div className="grid md:grid-cols-3 gap-2">
                {Object.entries(selected.assessment.facts).map(([name, f]) => {
                  const reviewed = selected.reviewed_facts?.[name];
                  return (
                    <div key={name} className="p-2 rounded-lg border border-[#E8E5DC] space-y-1">
                      <div className="text-[#78716C]">{factLabel(name)}</div>
                      <div>
                        <strong>{answerLabel(f.answer)}</strong>{" "}
                        <span className="text-[10px] text-[#78716C]">({sourceLabel(f.source)})</span>
                      </div>
                      {f.evidence && <div dir="auto" className="italic">“{f.evidence}”</div>}
                      {selected.status === "pending" ? (
                        <div className="flex gap-1 pt-1" role="group" aria-label={t(`Your answer: ${factLabel(name)}`, `إجابتك: ${factLabel(name)}`)}>
                          {ANSWERS.map((a) => (
                            <button
                              key={a}
                              type="button"
                              aria-pressed={reviewedFacts[name] === a}
                              onClick={() => setAnswerChanges((r) => ({ ...r, [name]: a }))}
                              className={`px-2 py-1 rounded border ${reviewedFacts[name] === a ? "bg-[#1C1917] text-white" : "bg-white border-[#E8E5DC]"}`}
                            >
                              {answerLabel(a)}
                            </button>
                          ))}
                        </div>
                      ) : (
                        reviewed && (
                          <div className={reviewed === f.answer ? "text-[#78716C]" : "text-[#9F1239]"}>
                            {t("Reviewer: ", "المراجع: ")}{answerLabel(reviewed)}{reviewed === f.answer ? "" : t(" (corrected)", " (تم التصحيح)")}
                          </div>
                        )
                      )}
                    </div>
                  );
                })}
              </div>
              <div>
                {t("Amount: ", "المبلغ: ")}{known(selected.details.amount)} · {t("Days since delivery: ", "الأيام منذ التسليم: ")}{known(selected.details.days_since_delivery)} ·{" "}
                {t("Refunds last year: ", "المبالغ المستردة خلال السنة الماضية: ")}{known(selected.details.refunds_last_year)}
              </div>
              {selected.assessment.precedents?.length > 0 && (
                <div>
                  <div className="text-[#78716C]">{t("Similar earlier cases", "حالات سابقة مشابهة")}</div>
                  <ul className="list-disc ps-5">
                    {selected.assessment.precedents.map((p, i) => (
                      <li key={i}>{actionLabel(p.human_action)}: <bdi>{p.text}</bdi></li>
                    ))}
                  </ul>
                </div>
              )}
              {selected.status === "decided" ? (
                <div className="p-3 rounded-lg bg-[#FAF9F5] border border-[#E8E5DC]">
                  {t("Decided: ", "القرار: ")}<strong>{actionLabel(selected.human_action || "")}</strong> {t("by", "بواسطة")} <bdi>{selected.reviewer}</bdi>
                  {selected.note && <div>{selected.note}</div>}
                </div>
              ) : (
                <div className="space-y-3 pt-3 border-t border-[#E8E5DC]">
                  <div className="grid md:grid-cols-3 gap-3">
                    <label className="space-y-1"><span>{t("Approver key (cleared after each decision)", "مفتاح المعتمِد (يُمسح بعد كل قرار)")}</span>
                      <input type="password" autoComplete="off" value={approverKey} onChange={(e) => setApproverKey(e.target.value)} className={field} /></label>
                    <label className="space-y-1"><span>{t("Your name", "اسمك")}</span>
                      <input value={operator} maxLength={128} onChange={(e) => setOperator(e.target.value)} className={field} /></label>
                    <label className="space-y-1"><span>{t("Note (optional)", "ملاحظة (اختياري)")}</span>
                      <input value={note} maxLength={2048} onChange={(e) => setNote(e.target.value)} className={field} /></label>
                  </div>
                  {corrected.length > 0 && (
                    <p className="text-[#9F1239]">
                      {t("You changed: ", "قمت بتغيير: ")}{corrected.map(factLabel).join(t(", ", "، "))}. {t("Your answers are saved with the decision.", "تُحفظ إجاباتك مع القرار.")}
                    </p>
                  )}
                  {pendingAction ? (
                    <div className="p-3 rounded-lg border border-[#1C1917] bg-[#FAF9F5] space-y-2">
                      <p>
                        {t("Record", "هل تريد تسجيل القرار:")} <strong>{actionLabel(pendingAction)}</strong>
                        {selected.details.amount != null ? t(` for ${selected.details.amount}`, ` بمبلغ ${selected.details.amount}`) : ""}{t("? This cannot be changed afterwards.", "؟ لا يمكن تغييره بعد ذلك.")}
                      </p>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => decide(pendingAction)}
                          className="px-4 py-2 rounded-lg bg-[#1C1917] text-white font-semibold disabled:opacity-40"
                        >
                          {busy ? t("Recording…", "جارٍ التسجيل…") : t("Confirm", "تأكيد")}
                        </button>
                        <button type="button" onClick={() => setPendingAction(null)} className="px-4 py-2 rounded-lg border border-[#E8E5DC] bg-white">
                          {t("Cancel", "إلغاء")}
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="flex flex-wrap gap-2">
                      {DECISIONS.map((a) => (
                        <button
                          key={a}
                          type="button"
                          disabled={busy || !operator.trim()}
                          onClick={() => setPendingAction(a)}
                          className="px-4 py-2 rounded-lg border border-[#1C1917] bg-white font-semibold disabled:opacity-40"
                        >
                          {actionLabel(a)}
                        </button>
                      ))}
                    </div>
                  )}
                  <p className="text-[#78716C]">{t("Deciding needs an API key with the approver role for the same tenant. This records a decision; it does not pay money.", "يتطلب اتخاذ القرار مفتاحاً بصلاحية معتمِد للجهة نفسها. يُسجَّل القرار هنا فقط ولا تُدفع أي مبالغ.")}</p>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
