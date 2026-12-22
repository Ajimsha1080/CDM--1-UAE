"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AskReply, cdmApi, MissedQuestion, ServiceFact, ServiceRef } from "../../lib/cdm-api";
import { useLanguage } from "../../components/LanguageContext";

const field = "w-full text-xs px-3 py-2 rounded-lg luxury-input text-[#1C1917]";
const button = "px-3 py-2 rounded-lg text-xs font-semibold disabled:opacity-50";
const dark = `${button} bg-[#1C1917] text-white`;
const light = `${button} border border-[#D6D3D1] bg-white`;
const card = "p-4 rounded-xl border border-[#E8E5DC] bg-white space-y-3";
const REASONS: Record<MissedQuestion["reason"], string> = {
  not_found: "no service found",
  none_fit: "customer said none of these",
  not_checked: "service confirmed, facts not checked yet",
};
const REASONS_AR: Record<MissedQuestion["reason"], string> = {
  not_found: "لم يُعثر على خدمة",
  none_fit: "أفاد المتعامل بأن أياً منها لا ينطبق",
  not_checked: "تأكدت الخدمة، ولم يُتحقق من بياناتها بعد",
};
const STATUS: Record<ServiceFact["status"], string> = {
  checked: "Checked",
  changed: "Document changed: check again",
  unchecked: "Not checked",
};
const STATUS_AR: Record<ServiceFact["status"], string> = {
  checked: "تم التحقق",
  changed: "تغيّر المستند: يلزم التحقق مجدداً",
  unchecked: "لم يُتحقق منها",
};
const SHOWN = 50;
const messageOf = (err: unknown, fallback: string) => (err instanceof Error && err.message) || fallback;

/** What a customer's screen does: pick the service first, then read the checked answer. */
function TryIt({ onDone }: { onDone: () => void }) {
  const { t } = useLanguage();
  const [question, setQuestion] = useState("");
  const [asked, setAsked] = useState("");
  const [reply, setReply] = useState<AskReply | null>(null);
  const [failed, setFailed] = useState("");
  const [busy, setBusy] = useState(false);
  const send = async (text: string, choice?: ServiceRef, noneFit = false) => {
    setBusy(true);
    setFailed("");
    try {
      setReply(await cdmApi.askDocuments(text, choice, noneFit));
      setAsked(text);
      onDone();
    } catch (err) {
      setFailed(messageOf(err, t("That did not work.", "تعذّر تنفيذ الطلب.")));
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className={card}>
      <b className="text-sm">{t("Try it as a customer", "جرّبها كما يراها المتعامل")}</b>
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (question.trim()) send(question.trim()); }}>
        <input dir="auto" aria-label={t("Question", "السؤال")} maxLength={500} value={question} onChange={(e) => setQuestion(e.target.value)}
          placeholder="أبا أقسط فاتورتي، بكم؟" className={field} />
        <button type="submit" disabled={busy || !question.trim()} className={dark}>{busy ? t("Asking…", "جارٍ الإرسال…") : t("Ask", "اسأل")}</button>
      </form>
      {failed && <p role="alert" className="text-[#9F1239]">{failed}</p>}
      {reply && (
        <div dir="auto" aria-live="polite" className="p-3 rounded-lg border border-[#E8E5DC] bg-[#FAFAF9] space-y-2">
          <p className="whitespace-pre-line">{reply.message}</p>
          {reply.status === "confirm" && (
            <div className="flex flex-wrap gap-2">
              {reply.choices?.map((c) => (
                <button key={`${c.doc_id} ${c.service}`} type="button" disabled={busy} onClick={() => send(asked, c)} className={light}>{c.name}</button>
              ))}
              <button type="button" disabled={busy} onClick={() => send(asked, undefined, true)} className={light}>{reply.none_label}</button>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

/** One question that got no answer: staff say which service it is about. */
function Missed({ item, services, onDone }: { item: MissedQuestion; services: ServiceFact[]; onDone: () => void }) {
  const { t, lang } = useLanguage();
  const [at, setAt] = useState("");
  const [failed, setFailed] = useState("");
  const act = async (work: () => Promise<unknown>) => {
    setFailed("");
    try {
      await work();
      onDone();
    } catch (err) {
      setFailed(messageOf(err, t("That did not work.", "تعذّر تنفيذ الطلب.")));
    }
  };
  return (
    <li className="py-2 border-t border-[#E8E5DC] space-y-2">
      <p dir="auto">{item.question}</p>
      <p className="text-[#78716C]">{t(`Asked ${item.times} time${item.times === 1 ? "" : "s"}`, `طُرح ${item.times} ${item.times === 1 ? "مرة" : "مرات"}`)}{t("; ", "؛ ")}{(lang === "ar" ? REASONS_AR : REASONS)[item.reason]}</p>
      <div className="flex flex-wrap gap-2">
        <select dir="auto" aria-label={t("Right service", "الخدمة الصحيحة")} value={at} onChange={(e) => setAt(e.target.value)} className={`${field} max-w-md`}>
          <option value="">{t("Choose the right service", "اختر الخدمة الصحيحة")}</option>
          {services.map((s, i) => <option key={`${s.doc_id} ${s.service}`} value={i}>{s.name}</option>)}
        </select>
        <button type="button" disabled={at === ""} onClick={() => act(() => cdmApi.correctQuestion(item.question, services[Number(at)]))} className={dark}>{t("Save", "حفظ")}</button>
        <button type="button" onClick={() => act(() => cdmApi.forgetQuestion(item.question))} className={light}>{t("Remove", "إزالة")}</button>
      </div>
      {failed && <p role="alert" className="text-[#9F1239]">{failed}</p>}
    </li>
  );
}

/** The facts of one service next to what the document says. */
function FactEditor({ service, approverKey, onDone }: { service: ServiceFact; approverKey: string; onDone: () => void }) {
  const { t } = useLanguage();
  const [values, setValues] = useState({ fee: service.fee, duration: service.duration, documents: service.documents });
  const [text, setText] = useState("");
  const [failed, setFailed] = useState("");
  useEffect(() => {
    let open = true;
    cdmApi.getServiceText(service).then((r) => open && setText(r.text)).catch((err) => open && setFailed(messageOf(err, t("The document could not be loaded.", "تعذّر تحميل المستند."))));
    return () => { open = false; };
  }, [service, t]);
  const save = async () => {
    setFailed("");
    try {
      await cdmApi.saveServiceFact(service, values, approverKey);
      onDone();
    } catch (err) {
      setFailed(messageOf(err, t("That did not work.", "تعذّر تنفيذ الطلب.")));
    }
  };
  // Staff answer the service again until someone checks it anew
  const remove = async () => {
    if (!window.confirm(t("Remove the checked facts? Staff answer this service until someone checks it again.",
      "إزالة البيانات المتحقق منها؟ سيتولى الموظفون الإجابة عن هذه الخدمة حتى يُتحقق منها مجدداً."))) return;
    setFailed("");
    try {
      await cdmApi.removeServiceFact(service, approverKey);
      onDone();
    } catch (err) {
      setFailed(messageOf(err, t("That did not work.", "تعذّر تنفيذ الطلب.")));
    }
  };
  const input = (key: keyof typeof values, label: string) => (
    <label className="block space-y-1"><span>{label}</span>
      <input dir="auto" value={values[key]} onChange={(e) => setValues({ ...values, [key]: e.target.value })} className={field} />
    </label>
  );
  return (
    <div className="grid gap-3 md:grid-cols-2 p-3 rounded-lg border border-[#E8E5DC] bg-[#FAFAF9]">
      <div className="space-y-1"><b>{t("What the document says", "ما ورد في المستند")}</b>
        <p dir="auto" className="whitespace-pre-line max-h-64 overflow-auto">{text || t("Loading…", "جارٍ التحميل…")}</p>
      </div>
      <div className="space-y-2">
        {input("fee", t("Fee, with its unit", "الرسوم، مع وحدتها"))}
        {input("duration", t("Time", "المدة"))}
        {input("documents", t("Documents needed", "المستندات المطلوبة"))}
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={save} disabled={!approverKey || !Object.values(values).some((v) => v.trim())} className={dark}>{t("I checked this: save", "تم التحقق: حفظ")}</button>
          {service.status !== "unchecked" && (
            <button type="button" onClick={remove} disabled={!approverKey} className={`${light} text-[#9F1239]`}>{t("Remove checked facts", "إزالة البيانات المتحقق منها")}</button>
          )}
        </div>
        {!approverKey && <p className="text-[#78716C]">{t("Enter an approver key above to save.", "أدخل مفتاح المعتمِد أعلاه للحفظ.")}</p>}
        {failed && <p role="alert" className="text-[#9F1239]">{failed}</p>}
      </div>
    </div>
  );
}

export default function AnswersPage() {
  const { t, lang } = useLanguage();
  const [facts, setFacts] = useState<ServiceFact[]>([]);
  const [missed, setMissed] = useState<MissedQuestion[]>([]);
  const [failed, setFailed] = useState("");
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState("");
  const [approverKey, setApproverKey] = useState("");
  const load = useCallback(async () => {
    try {
      const [f, m] = await Promise.all([cdmApi.getServiceFacts(), cdmApi.getMissedQuestions()]);
      setFacts(f);
      setMissed(m);
      setFailed("");
    } catch (err) {
      setFailed(messageOf(err, t("That did not work.", "تعذّر تنفيذ الطلب.")));
    }
  }, [t]);
  useEffect(() => { void Promise.resolve().then(load); }, [load]);
  // Names whose pages carry no fee, channels or documents are often a guide's introduction or headings: shown last
  const matching = facts.filter((s) => s.name.includes(search.trim())).sort((a, b) => Number(b.details !== false) - Number(a.details !== false));
  return (
    <div className="space-y-6 text-xs">
      <div>
        <h1 className="text-xl font-bold text-[#1C1917]">{t("Service Answers", "إجابات الخدمات")}</h1>
        <p className="text-[#78716C]">{t("Customers confirm the service; the answer comes only from facts your staff checked. Upload documents first.", "يؤكد المتعامل الخدمة المطلوبة، ولا تصدر الإجابة إلا من بيانات تحقق منها موظفوكم. يُرجى رفع المستندات أولاً.")}</p>
      </div>
      {failed && <p role="alert" className="text-[#9F1239]">{failed}</p>}
      <TryIt onDone={load} />
      <section className={card}>
        <b className="text-sm">{t("Questions for staff", "أسئلة بانتظار الموظفين")} ({missed.length})</b>
        {missed.length === 0 ? <p>{t("None waiting.", "لا توجد أسئلة بانتظار الرد.")}</p> : (
          <ul>{missed.map((m) => <Missed key={m.question} item={m} services={facts} onDone={load} />)}</ul>
        )}
      </section>
      <section className={card}>
        <b className="text-sm">{t("Checked facts", "البيانات التي تم التحقق منها")} ({t(`${facts.filter((s) => s.status === "checked").length} of ${facts.length} services`, `${facts.filter((s) => s.status === "checked").length} من ${facts.length} خدمة`)})</b>
        <div className="grid gap-2 md:grid-cols-2">
          <input dir="auto" aria-label={t("Find a service", "البحث عن خدمة")} value={search} onChange={(e) => setSearch(e.target.value)} placeholder={t("Find a service", "البحث عن خدمة")} className={field} />
          <input type="password" autoComplete="off" aria-label={t("Approver key", "مفتاح المعتمِد")} value={approverKey} onChange={(e) => setApproverKey(e.target.value)} placeholder={t("Approver key (not stored)", "مفتاح المعتمِد (لا يُحفظ)")} className={field} />
        </div>
        <ul>
          {matching.slice(0, SHOWN).map((s) => {
            const id = `${s.doc_id} ${s.service}`;
            return (
              <li key={id} className="py-2 border-t border-[#E8E5DC] space-y-2">
                <button type="button" aria-expanded={open === id} onClick={() => setOpen(open === id ? "" : id)} className="w-full flex flex-wrap justify-between gap-2 text-start">
                  <span dir="auto" className={s.details === false ? "text-[#78716C]" : "font-semibold"}>
                    {s.name}{s.details === false && <span className="text-xs"> · {t("may not be a service", "قد لا تكون خدمة")}</span>}
                  </span>
                  <span className={s.status === "changed" ? "text-[#92400E]" : "text-[#78716C]"}>{(lang === "ar" ? STATUS_AR : STATUS)[s.status]}{s.fee ? `: ${s.fee}` : ""}</span>
                </button>
                {open === id && <FactEditor service={s} approverKey={approverKey} onDone={load} />}
              </li>
            );
          })}
        </ul>
        {matching.length > SHOWN && <p className="text-[#78716C]">{t(`Showing ${SHOWN} of ${matching.length}: search to narrow the list.`, `يُعرض ${SHOWN} من ${matching.length}: استخدم البحث لتضييق القائمة.`)}</p>}
      </section>
    </div>
  );
}
