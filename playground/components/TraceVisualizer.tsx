"use client";

import React from "react";
import { CognitiveProcessResponse } from "../lib/cdm-api";
import { CheckCircle2, AlertCircle, Eye, Database, Brain, ShieldAlert, GitCommit } from "lucide-react";
import { useLanguage } from "./LanguageContext";

interface TraceVisualizerProps {
  result: CognitiveProcessResponse | null;
  loading?: boolean;
}

export function TraceVisualizer({ result, loading }: TraceVisualizerProps) {
  const { t } = useLanguage();

  if (loading) {
    return (
      <div className="luxury-card p-12 rounded-xl text-center space-y-4 animate-pulse">
        <div className="inline-flex p-3 rounded-full bg-[#FAF9F5] text-[#1C1917] border border-[#E8E5DC]">
          <Brain className="w-6 h-6 animate-spin text-[#1C1917]" strokeWidth={1.75} />
        </div>
        <div className="space-y-1">
          <h4 className="text-sm font-semibold text-[#1C1917] tracking-tight">
            {t("Executing Multi-Stage Cognitive Pipeline", "جارٍ تنفيذ المراحل")}
          </h4>
          <p className="text-xs text-[#78716C] font-mono">
            {t("Perception → Working Memory → Reasoning Gate → Plan Generation → Calibration", "الفهم ← الذاكرة ← التحليل ← إعداد الخطة ← المعايرة")}
          </p>
        </div>
      </div>
    );
  }

  if (!result) {
    return (
      <div className="luxury-card p-16 rounded-xl text-center space-y-3">
        <Brain className="w-10 h-10 mx-auto text-[#A8A29E]" strokeWidth={1.75} />
        <h4 className="text-sm font-semibold text-[#1C1917]">{t("Awaiting Cognitive Scenario", "في انتظار الحالة")}</h4>
        <p className="text-xs text-[#78716C] max-w-sm mx-auto leading-relaxed">
          {t("Configure task narrative, structured features, and constraints on the left, then click Execute to trace live pipeline stages.", "أدخل وصف المهمة والبيانات والقيود في النموذج، ثم انقر على «تنفيذ» لمتابعة المراحل.")}
        </p>
      </div>
    );
  }

  const {
    reasoning_evidence,
    selected_plan,
    abstain,
    abstention_reason,
    execution_recommendation,
    confidence,
    calibrated_confidence,
    priority,
    risk,
    embedding_mode,
  } = result;

  const ruleActivations = reasoning_evidence?.rule_activations || [];
  const riskFactors = reasoning_evidence?.risk_factors || [];
  const safetyViolations = reasoning_evidence?.safety_violations || [];
  const perceivedEntities = reasoning_evidence?.perceived_entities || [];

  return (
    <div className="space-y-4">
      {/* Overview Top Metric Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {/* Decision */}
        <div className="luxury-card p-4 rounded-xl space-y-1">
          <span className="text-[10px] text-[#78716C] uppercase font-mono tracking-wider font-semibold">
            {t("Synthesized Decision", "القرار")}
          </span>
          <div className="text-base font-bold text-[#1C1917] truncate font-mono">
            {typeof result.decision === "object" ? JSON.stringify(result.decision) : String(result.decision)}
          </div>
          <div className="text-[10px] text-[#78716C] font-mono">
            {t("Mode:", "الوضع:")}{" "}<span className="font-semibold text-[#1C1917]">{embedding_mode || t("neural", "عصبي")}</span>
          </div>
        </div>

        {/* Confidence */}
        <div className="luxury-card p-4 rounded-xl space-y-1">
          <span className="text-[10px] text-[#78716C] uppercase font-mono tracking-wider font-semibold">
            {t("Calibrated Confidence", "درجة الثقة")}
          </span>
          <div className="text-base font-bold text-[#166534] font-mono">
            {(calibrated_confidence * 100).toFixed(1)}%
          </div>
          <div className="text-[10px] text-[#78716C] font-mono">
            {t("Raw model:", "النموذج الأصلي:")}{" "}{(confidence * 100).toFixed(1)}%
          </div>
        </div>

        {/* Risk Level */}
        <div className="luxury-card p-4 rounded-xl space-y-1">
          <span className="text-[10px] text-[#78716C] uppercase font-mono tracking-wider font-semibold">
            {t("Assessed Risk", "المخاطر المقدّرة")}
          </span>
          <div
            className={`text-base font-bold font-mono ${
              risk > 0.6 ? "text-[#9F1239]" : risk > 0.3 ? "text-[#92400E]" : "text-[#166534]"
            }`}
          >
            {(risk * 100).toFixed(1)}%
          </div>
          <div className="text-[10px] text-[#78716C] font-mono uppercase">
            {t("Priority: [", "الأولوية: [")}{priority}]
          </div>
        </div>

        {/* Gate State */}
        <div className="luxury-card p-4 rounded-xl space-y-1">
          <span className="text-[10px] text-[#78716C] uppercase font-mono tracking-wider font-semibold">
            {t("Execution Status", "حالة التنفيذ")}
          </span>
          <div
            className={`text-base font-bold font-mono ${
              result.execution_status === "rejected"
                ? "text-[#9F1239]"
                : result.execution_status === "needs_approval"
                ? "text-[#D97706]"
                : abstain
                ? "text-[#92400E]"
                : "text-[#166534]"
            }`}
          >
            {(result.execution_status || (abstain ? "ABSTAINED" : "AUTHORIZED")).toUpperCase().replace("_", " ")}
          </div>
          <div className="text-[10px] text-[#78716C] font-mono">
            {t("Policy:", "السياسة:")}{" "}{result.policy_check?.policy_status ? result.policy_check.policy_status.toUpperCase() : (abstain ? t("BLOCKED", "محظور") : t("PASSED", "مستوفاة"))}
          </div>
        </div>
      </div>

      {/* Human Approval Required Banner if pending approval */}
      {result.approval_requirements?.required && !abstain && (
        <div className="p-4 bg-[#FFFBEB] border border-[#FDE68A] rounded-xl flex items-start gap-3 shadow-xs">
          <AlertCircle className="w-5 h-5 text-[#B45309] flex-shrink-0 mt-0.5" strokeWidth={1.75} />
          <div className="text-xs space-y-1 font-sans">
            <span className="font-semibold text-[#92400E]">
              {t("Human Supervisor Approval Required • Role: [", "مطلوب موافقة المشرف • الدور: [")}{result.approval_requirements.approver_role || t("compliance_officer", "مسؤول الامتثال")}]
            </span>
            <p className="text-[#B45309] leading-relaxed">
              {result.approval_requirements.reason || `Action '${result.proposed_decision || result.decision}' requires explicit authorization before execution.`}
            </p>
            <p className="text-[#78716C] font-mono text-[11px] pt-1">
              {t("Execution Status:", "حالة التنفيذ:")}{" "}<span className="font-semibold text-[#D97706]">{t("NON-EXECUTABLE (Awaiting Approval)", "غير قابل للتنفيذ (في انتظار الموافقة)")}</span>{" "}{t("• Proposed Decision:", "• القرار المقترح:")}{" "}<span className="font-semibold text-[#1C1917]">{String(result.proposed_decision || result.decision)}</span>
            </p>
          </div>
        </div>
      )}

      {/* Abstention Warning Banner if triggered */}
      {abstain && (
        <div className="p-4 bg-[#FFFBEB] border border-[#FDE68A] rounded-xl flex items-start gap-3 shadow-xs">
          <AlertCircle className="w-5 h-5 text-[#92400E] flex-shrink-0 mt-0.5" strokeWidth={1.75} />
          <div className="text-xs space-y-1 font-sans">
            <span className="font-semibold text-[#92400E]">
              {t("Cognitive Safety Abstention Triggered", "امتنع النظام عن القرار حفاظاً على السلامة")}
            </span>
            <p className="text-[#B45309] leading-relaxed">
              {t("Reason:", "السبب:")}{" "}{abstention_reason || t("Uncertainty calibration or policy risk thresholds exceeded.", "تم تجاوز حدود عدم اليقين أو مخاطر السياسات.")}
            </p>
            <p className="text-[#92400E] font-mono text-[11px] pt-1">
              {t("Action Recommendation:", "الإجراء الموصى به:")}{" "}<span className="font-semibold">{execution_recommendation}</span>
            </p>
          </div>
        </div>
      )}

      {/* Pipeline Stages Breakdown */}
      <div className="space-y-3">
        <h4 className="text-xs font-mono uppercase text-[#78716C] tracking-wider font-semibold">
          {t("Cognitive Pipeline Trace Stages", "مراحل المعالجة")}
        </h4>

        {/* Stage 1: Perception */}
        <div className="luxury-card p-4 rounded-xl space-y-2">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-semibold text-[#1C1917]">
              <Eye className="w-4 h-4 text-[#1C1917]" strokeWidth={1.75} />
              <span>{t("1. Perception & Entity Grounding", "1. الفهم واستخراج البيانات")}</span>
            </div>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded-full luxury-pill-neutral">
              {t("Backbone:", "النموذج الأساسي:")}{" "}{embedding_mode || t("unknown", "غير معروف")}
            </span>
          </div>
          <div className="text-xs text-[#44403C] space-y-1.5">
            <div className="text-[11px] text-[#78716C]">{t("Ground truth perceived entities:", "البيانات المستخرجة:")}</div>
            {perceivedEntities.length > 0 ? (
              <div className="flex flex-wrap gap-1.5">
                {perceivedEntities.map((e, idx) => (
                  <span
                    key={idx}
                    className="px-2.5 py-0.5 rounded-md bg-[#FAF9F5] text-[#1C1917] text-[11px] font-mono border border-[#E8E5DC]"
                  >
                    {e}
                  </span>
                ))}
              </div>
            ) : (
              <span className="text-xs text-[#A8A29E] italic">{t("No named entities flagged.", "لم تُستخرج أي بيانات.")}</span>
            )}
          </div>
        </div>

        {/* Stage 2: Memory Retrieval */}
        <div className="luxury-card p-4 rounded-xl space-y-2">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-semibold text-[#1C1917]">
              <Database className="w-4 h-4 text-[#1C1917]" strokeWidth={1.75} />
              <span>{t("2. Memory Graph & Prior Knowledge", "2. الذاكرة والمعرفة السابقة")}</span>
            </div>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded-full luxury-pill-neutral">
              {t("Active Rules:", "القواعد السارية:")}{" "}{ruleActivations.length}
            </span>
          </div>
          <div className="space-y-1.5 text-xs">
            {ruleActivations.length > 0 ? (
              ruleActivations.map((rule, idx) => (
                <div
                  key={idx}
                  className="flex items-center justify-between bg-[#FAF9F5] p-2.5 rounded-lg border border-[#E8E5DC]"
                >
                  <span className="font-mono text-[#1C1917] font-semibold">{rule.rule_id}</span>
                  <span className="text-[#78716C] text-[11px]">{rule.matched_text || t("Pattern Match", "تطابق نمط")}</span>
                  <span className="font-mono text-[#78716C] text-[11px]">{t("wt:", "الوزن:")}{" "}{rule.weight}</span>
                </div>
              ))
            ) : (
              <div className="text-xs text-[#A8A29E] italic">{t("No domain rule conflicts retrieved.", "لا يوجد تعارض بين القواعد.")}</div>
            )}
          </div>
        </div>

        {/* Stage 3: Reasoning & Safety */}
        <div className="luxury-card p-4 rounded-xl space-y-2">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-semibold text-[#1C1917]">
              <ShieldAlert className="w-4 h-4 text-[#1C1917]" strokeWidth={1.75} />
              <span>{t("3. Safety & Governance Constraint Verification", "3. التحقق من ضوابط السلامة والحوكمة")}</span>
            </div>
            <span className={`text-[10px] font-mono px-2 py-0.5 rounded-full font-semibold ${
              safetyViolations.length > 0 ? "luxury-pill-rose" : "luxury-pill-green"
            }`}>
              {t("Violations:", "المخالفات:")}{" "}{safetyViolations.length}
            </span>
          </div>
          {safetyViolations.length > 0 ? (
            <div className="space-y-1">
              {safetyViolations.map((v, i) => (
                <div key={i} className="text-xs text-[#9F1239] flex items-center gap-1.5 font-mono">
                  <AlertCircle className="w-3.5 h-3.5 text-[#9F1239]" strokeWidth={1.75} />
                  <span>{v}</span>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-xs text-[#166534] flex items-center gap-1.5">
              <CheckCircle2 className="w-3.5 h-3.5" strokeWidth={1.75} />
              <span>{t("All active governance safety constraints verified satisfied.", "جميع ضوابط السلامة السارية مستوفاة.")}</span>
            </div>
          )}
          {riskFactors.length > 0 && (
            <div className="pt-1 text-xs">
              <span className="text-[#78716C]">{t("Risk Contributors:", "عوامل المخاطر:")}{" "}</span>
              <span className="text-[#92400E] font-mono font-medium">{riskFactors.join(", ")}</span>
            </div>
          )}
        </div>

        {/* Stage 4: Synthesized Operational Plan */}
        {selected_plan && (
          <div className="luxury-card p-4 rounded-xl space-y-2">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs font-semibold text-[#1C1917]">
                <GitCommit className="w-4 h-4 text-[#1C1917]" strokeWidth={1.75} />
                <span>{t("4. Synthesized Multi-Step Plan", "4. خطة التنفيذ")}</span>
              </div>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded-full luxury-pill-green font-semibold">
                {t("Steps:", "الخطوات:")}{" "}{selected_plan.steps?.length || 0}
              </span>
            </div>
            <div className="space-y-2 text-xs">
              {selected_plan.steps?.map((step, idx) => (
                <div
                  key={idx}
                  className="p-2.5 bg-[#FAF9F5] border border-[#E8E5DC] rounded-lg flex items-center justify-between"
                >
                  <div className="flex items-center gap-2.5">
                    <span className="font-mono text-[#78716C] text-[11px]">#{idx + 1}</span>
                    <span className="font-mono font-semibold text-[#1C1917]">{step.action}</span>
                    {step.requires_approval && (
                      <span className="text-[10px] px-2 py-0.5 rounded-full luxury-pill-amber font-mono font-semibold">
                        {t("HUMAN SIGN-OFF REQUIRED", "مطلوب موافقة بشرية")}
                      </span>
                    )}
                  </div>
                  {step.estimated_risk !== undefined && (
                    <span className="text-[11px] font-mono text-[#78716C]">
                      {t("risk:", "المخاطر:")}{" "}<span className="font-semibold text-[#1C1917]">{(step.estimated_risk * 100).toFixed(0)}%</span>
                    </span>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
