"use client";

import React, { useEffect, useState } from "react";
import { cdmApi, NetworkStatus, WorldModelReport } from "../lib/cdm-api";
import { useLanguage } from "./LanguageContext";

const pct = (v?: number | null) => (v == null ? "–" : `${Math.round(v * 100)}%`);
const when = (t?: number) => (t ? new Date(t * 1000).toLocaleString() : "");
const words = (s: string) => s.replace(/_/g, " ");

/** What a workflow's decision network and world model have learned. Both advise only; the rules and a person decide. */
export function WorkflowLearning({
  name, refresh, busy, canAct, onTrain, onTurnOff,
}: {
  name: string;
  refresh: number;
  busy: boolean;
  canAct: boolean;
  onTrain: () => void;
  onTurnOff: () => void;
}) {
  const { t } = useLanguage();
  const [network, setNetwork] = useState<NetworkStatus | null>(null);
  const [networkError, setNetworkError] = useState<string | null>(null);
  const [world, setWorld] = useState<WorldModelReport | null>(null);
  const [worldError, setWorldError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    cdmApi.getNetworkStatus(name)
      .then((s) => { if (live) { setNetwork(s); setNetworkError(null); } })
      .catch((e) => { if (live) { setNetwork(null); setNetworkError((e instanceof Error && e.message) || t("Could not load.", "تعذّر التحميل.")); } });
    cdmApi.getWorldModel(name)
      .then((w) => { if (live) { setWorld(w); setWorldError(null); } })
      .catch((e) => { if (live) { setWorld(null); setWorldError((e instanceof Error && e.message) || t("Could not load.", "تعذّر التحميل.")); } });
    return () => { live = false; };
  }, [name, refresh, t]);

  const net = network?.network;
  const last = network?.auto_retrain?.last;
  return (
    <section className="luxury-card p-4 rounded-xl space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-bold">{t("What this workflow has learned", "ما تعلّمه مسار العمل")}: {name}</h2>
        <span className="text-[#78716C]">{t("Both learn only from decided cases sent with learning allowed.", "يتعلّم كلاهما فقط من الحالات التي بُتّ فيها وأُذن بالتعلّم منها.")}</span>
        <span className="px-2 py-0.5 rounded-full border border-[#D6D3D1] text-[#57534E]">{t("Advice only: the rules and a person decide", "للاسترشاد فقط: القرار للقواعد وللموظف المختص")}</span>
      </div>

      <div className="space-y-1">
        <h3 className="font-semibold">{t("Decision network (learns which action your reviewers choose)", "شبكة القرار (تتعلّم الإجراء الذي يختاره المراجعون)")}</h3>
        {networkError && <p className="text-[#9F1239]">{networkError}</p>}
        {network && !net && (
          <p className="text-[#57534E]">{t(
            "Not in use. Training needs at least 30 decided cases, with at least two different actions chosen, sent with training allowed.",
            "غير مفعّلة. يتطلب التدريب 30 حالة على الأقل بُتّ فيها، اختير فيها إجراءان مختلفان على الأقل، وأُذن بالتعلّم منها.",
          )}</p>
        )}
        {net && (
          <>
            <p>
              {t(
                `Version ${net.version}, ${net.set_by === "auto:retrain" ? "retrained automatically" : `trained by ${net.set_by}`} ${when(net.set_at)}; reads ${net.encoder.startsWith("text-encoder") ? "meaning (text encoder)" : "words"}.`,
                `الإصدار ${net.version}، ${net.set_by === "auto:retrain" ? "أُعيد تدريبه تلقائياً" : `درّبه ${net.set_by}`} ${when(net.set_at)}؛ يقرأ ${net.encoder.startsWith("text-encoder") ? "المعنى (مُرمِّز النصوص)" : "الكلمات"}.`,
              )}
            </p>
            <p>
              {t(
                `On ${net.evaluation.tested_on ?? "–"} recent cases it never saw, it matched the reviewer ${pct(net.evaluation.network_agreement)} of the time; the rules matched ${pct(net.evaluation.rules_agreement)}.`,
                `على ${net.evaluation.tested_on ?? "–"} حالة حديثة لم يطّلع عليها، وافق المراجعَ في ${pct(net.evaluation.network_agreement)} منها؛ ووافقته القواعد في ${pct(net.evaluation.rules_agreement)}.`,
              )}
              {net.evaluation.retrained_because ? ` ${t("Retrained because:", "سبب إعادة التدريب:")} ${net.evaluation.retrained_because}` : ""}
            </p>
            {network.shadow.scored_and_decided > 0 && (
              <p>{t(
                `Since then, on ${network.shadow.scored_and_decided} decided cases: network ${pct(network.shadow.network_agreement)}, rules ${pct(network.shadow.rules_agreement)}.`,
                `ومنذ ذلك الحين، على ${network.shadow.scored_and_decided} حالة بُتّ فيها: الشبكة ${pct(network.shadow.network_agreement)}، والقواعد ${pct(network.shadow.rules_agreement)}.`,
              )}</p>
            )}
          </>
        )}
        {network?.auto_retrain && (
          <p className="text-[#57534E]">
            {net ? `${t("Retrains itself", "يُعاد تدريبه تلقائياً")} ${network.auto_retrain.retrains}.` : ""}
            {network.auto_retrain.training_now ? ` ${t("Retraining now.", "جارٍ إعادة التدريب الآن.")}` : ""}
            {last?.version ? ` ${t(`Last: version ${last.version}, ${when(last.at)}.`, `آخر تدريب: الإصدار ${last.version}، ${when(last.at)}.`)}` : ""}
            {last?.kept ? ` ${t("Last try:", "آخر محاولة:")} ${last.kept}` : ""}
            {last?.dropped ? ` ${t("Last try:", "آخر محاولة:")} ${last.dropped}` : ""}
            {last?.error ? ` ${t("Last try failed:", "تعذّرت آخر محاولة:")} ${last.error}` : ""}
          </p>
        )}
        {network && (
          <div className="flex flex-wrap gap-2 pt-1">
            <button type="button" disabled={busy || !canAct} onClick={onTrain}
              className="px-3 py-2 rounded-lg text-xs font-semibold bg-[#1C1917] text-white disabled:opacity-50">
              {net ? t("Train again now", "إعادة التدريب الآن") : t("Train", "تدريب")}
            </button>
            {net && (
              <button type="button" disabled={busy || !canAct} onClick={onTurnOff}
                className="px-3 py-2 rounded-lg text-xs font-semibold border border-[#E8E5DC] bg-white disabled:opacity-50">
                {t("Turn off", "إيقاف")}
              </button>
            )}
            {!canAct && <span className="text-[#78716C] self-center">{t("Enter an approver key above to train or turn off.", "أدخل مفتاح المعتمِد أعلاه للتدريب أو الإيقاف.")}</span>}
          </div>
        )}
      </div>

      <div className="space-y-1">
        <h3 className="font-semibold">{t("World model (learns what tends to follow each action)", "نموذج توقّع النتائج (يتعلّم ما يعقب كل إجراء عادةً)")}</h3>
        {worldError && <p className="text-[#9F1239]">{worldError}</p>}
        {world && (
          <>
            <p className="text-[#57534E]">
              {t(
                `Reads ${world.reads_text ? "facts, records and the message's meaning" : "facts and records"}; compares new cases with ${world.familiarity.compared_with} decided cases.`,
                `يقرأ ${world.reads_text ? "الوقائع والسجلات ومعنى الرسالة" : "الوقائع والسجلات"}؛ ويقارن الحالات الجديدة بـ ${world.familiarity.compared_with} حالة بُتّ فيها.`,
              )}
              {world.rebuilding ? ` ${t("Relearning from new outcomes now.", "جارٍ التعلّم من النتائج الجديدة الآن.")}` : ""}
            </p>
            {Object.keys(world.outcomes).length === 0 ? (
              <p className="text-[#57534E]">{t(
                "Nothing learned yet: it needs decided cases with learning allowed and their outcomes recorded.",
                "لم يتعلّم شيئاً بعد: يحتاج إلى حالات بُتّ فيها وأُذن بالتعلّم منها وسُجّلت نتائجها.",
              )}</p>
            ) : (
              <table className="w-full text-start">
                <thead className="text-[#78716C]">
                  <tr>
                    <th className="py-1">{t("Outcome", "النتيجة")}</th><th>{t("Cases", "الحالات")}</th><th>{t("Uses", "يعتمد على")}</th>
                    <th>{t("Error on recent cases (model / average)", "الخطأ في الحالات الحديثة (النموذج / المتوسط)")}</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(world.outcomes).map(([outcome, r]) => (
                    <tr key={outcome} className="border-t border-[#E8E5DC]">
                      <td className="py-1">{words(outcome)}</td>
                      <td>{r.cases}</td>
                      <td title={r.reason || r.neural?.reason || ""}>
                        {r.used === "this_case"
                          ? t(`this case (${r.case_model === "neural" ? "neural network" : "linear model"})`, `هذه الحالة (${r.case_model === "neural" ? "شبكة عصبية" : "نموذج خطي"})`)
                          : t("the average for each action", "متوسط كل إجراء")}
                      </td>
                      <td>{r.model_error != null ? `${r.model_error} / ${r.average_error}` : "–"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {world.goal && (
              <p>
                {t("Goal:", "الهدف:")} {world.goal.description?.replace(/\.$/, "") || Object.entries(world.goal.weights).map(([k, w]) => `${words(k)} ×${w}`).join(", ")}.
                {world.plan_check && (world.plan_check.followed.cases > 0 || world.plan_check.not_followed.cases > 0)
                  ? ` ${t(
                    `When reviewers chose the plan's best action (${world.plan_check.followed.cases} cases) the goal was met ${world.plan_check.followed.mean_goal_met ?? "–"} on average; otherwise (${world.plan_check.not_followed.cases} cases) ${world.plan_check.not_followed.mean_goal_met ?? "–"}. People chose for reasons, so this is not proof.`,
                    `عندما اختار المراجعون أفضل إجراء في الخطة (${world.plan_check.followed.cases} حالة) تحقّق الهدف بمتوسط ${world.plan_check.followed.mean_goal_met ?? "–"}؛ وفي غير ذلك (${world.plan_check.not_followed.cases} حالة) ${world.plan_check.not_followed.mean_goal_met ?? "–"}. اختار الموظفون لأسباب لديهم، فهذا ليس دليلاً قاطعاً.`,
                  )}`
                  : ""}
              </p>
            )}
          </>
        )}
      </div>
    </section>
  );
}
