"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AskReply, cdmApi, MissedQuestion, ServiceFact, ServiceRef } from "../../lib/cdm-api";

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
const STATUS: Record<ServiceFact["status"], string> = {
  checked: "Checked",
  changed: "Document changed: check again",
  unchecked: "Not checked",
};
const SHOWN = 50;
const messageOf = (err: unknown) => (err instanceof Error && err.message) || "That did not work.";

/** What a customer's screen does: pick the service first, then read the checked answer. */
function TryIt({ onDone }: { onDone: () => void }) {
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
      setFailed(messageOf(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className={card}>
      <b className="text-sm">Try it as a customer</b>
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (question.trim()) send(question.trim()); }}>
        <input dir="auto" aria-label="Question" maxLength={500} value={question} onChange={(e) => setQuestion(e.target.value)}
          placeholder="أبا أقسط فاتورتي، بكم؟" className={field} />
        <button type="submit" disabled={busy || !question.trim()} className={dark}>{busy ? "Asking…" : "Ask"}</button>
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
  const [at, setAt] = useState("");
  const [failed, setFailed] = useState("");
  const act = async (work: () => Promise<unknown>) => {
    setFailed("");
    try {
      await work();
      onDone();
    } catch (err) {
      setFailed(messageOf(err));
    }
  };
  return (
    <li className="py-2 border-t border-[#E8E5DC] space-y-2">
      <p dir="auto">{item.question}</p>
      <p className="text-[#78716C]">Asked {item.times} time{item.times === 1 ? "" : "s"}; {REASONS[item.reason]}</p>
      <div className="flex flex-wrap gap-2">
        <select dir="auto" aria-label="Right service" value={at} onChange={(e) => setAt(e.target.value)} className={`${field} max-w-md`}>
          <option value="">Choose the right service</option>
          {services.map((s, i) => <option key={`${s.doc_id} ${s.service}`} value={i}>{s.name}</option>)}
        </select>
        <button type="button" disabled={at === ""} onClick={() => act(() => cdmApi.correctQuestion(item.question, services[Number(at)]))} className={dark}>Save</button>
        <button type="button" onClick={() => act(() => cdmApi.forgetQuestion(item.question))} className={light}>Remove</button>
      </div>
      {failed && <p role="alert" className="text-[#9F1239]">{failed}</p>}
    </li>
  );
}

/** The facts of one service next to what the document says. */
function FactEditor({ service, approverKey, onDone }: { service: ServiceFact; approverKey: string; onDone: () => void }) {
  const [values, setValues] = useState({ fee: service.fee, duration: service.duration, documents: service.documents });
  const [text, setText] = useState("");
  const [failed, setFailed] = useState("");
  useEffect(() => {
    let open = true;
    cdmApi.getServiceText(service).then((r) => open && setText(r.text)).catch((err) => open && setFailed(messageOf(err)));
    return () => { open = false; };
  }, [service]);
  const save = async () => {
    setFailed("");
    try {
      await cdmApi.saveServiceFact(service, values, approverKey);
      onDone();
    } catch (err) {
      setFailed(messageOf(err));
    }
  };
  const input = (key: keyof typeof values, label: string) => (
    <label className="block space-y-1"><span>{label}</span>
      <input dir="auto" value={values[key]} onChange={(e) => setValues({ ...values, [key]: e.target.value })} className={field} />
    </label>
  );
  return (
    <div className="grid gap-3 md:grid-cols-2 p-3 rounded-lg border border-[#E8E5DC] bg-[#FAFAF9]">
      <div className="space-y-1"><b>What the document says</b>
        <p dir="auto" className="whitespace-pre-line max-h-64 overflow-auto">{text || "Loading…"}</p>
      </div>
      <div className="space-y-2">
        {input("fee", "Fee, with its unit")}
        {input("duration", "Time")}
        {input("documents", "Documents needed")}
        <button type="button" onClick={save} disabled={!approverKey || !Object.values(values).some((v) => v.trim())} className={dark}>I checked this: save</button>
        {!approverKey && <p className="text-[#78716C]">Enter an approver key above to save.</p>}
        {failed && <p role="alert" className="text-[#9F1239]">{failed}</p>}
      </div>
    </div>
  );
}

export default function AnswersPage() {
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
      setFailed(messageOf(err));
    }
  }, []);
  useEffect(() => { void Promise.resolve().then(load); }, [load]);
  const matching = facts.filter((s) => s.name.includes(search.trim()));
  return (
    <div className="space-y-6 text-xs">
      <div>
        <h1 className="text-xl font-bold text-[#1C1917]">Service Answers</h1>
        <p className="text-[#78716C]">Customers confirm the service; the answer comes only from facts your staff checked. Upload documents first.</p>
      </div>
      {failed && <p role="alert" className="text-[#9F1239]">{failed}</p>}
      <TryIt onDone={load} />
      <section className={card}>
        <b className="text-sm">Questions for staff ({missed.length})</b>
        {missed.length === 0 ? <p>None waiting.</p> : (
          <ul>{missed.map((m) => <Missed key={m.question} item={m} services={facts} onDone={load} />)}</ul>
        )}
      </section>
      <section className={card}>
        <b className="text-sm">Checked facts ({facts.filter((s) => s.status === "checked").length} of {facts.length} services)</b>
        <div className="grid gap-2 md:grid-cols-2">
          <input dir="auto" aria-label="Find a service" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Find a service" className={field} />
          <input type="password" autoComplete="off" aria-label="Approver key" value={approverKey} onChange={(e) => setApproverKey(e.target.value)} placeholder="Approver key (not stored)" className={field} />
        </div>
        <ul>
          {matching.slice(0, SHOWN).map((s) => {
            const id = `${s.doc_id} ${s.service}`;
            return (
              <li key={id} className="py-2 border-t border-[#E8E5DC] space-y-2">
                <button type="button" aria-expanded={open === id} onClick={() => setOpen(open === id ? "" : id)} className="w-full flex flex-wrap justify-between gap-2 text-start">
                  <span dir="auto" className="font-semibold">{s.name}</span>
                  <span className={s.status === "changed" ? "text-[#92400E]" : "text-[#78716C]"}>{STATUS[s.status]}{s.fee ? `: ${s.fee}` : ""}</span>
                </button>
                {open === id && <FactEditor service={s} approverKey={approverKey} onDone={load} />}
              </li>
            );
          })}
        </ul>
        {matching.length > SHOWN && <p className="text-[#78716C]">Showing {SHOWN} of {matching.length}: search to narrow the list.</p>}
      </section>
    </div>
  );
}
