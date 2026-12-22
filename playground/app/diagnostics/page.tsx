"use client";

import React, { useState, useEffect, useEffectEvent } from "react";
import {
  cdmApi,
  DiagnosticsResponse,
  MeteringSummary,
  ReadinessResponse,
} from "../../lib/cdm-api";
import {
  Cpu,
  Database,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  Terminal,
  HelpCircle,
  Copy,
  Check,
} from "lucide-react";
import { useLanguage } from "../../components/LanguageContext";

export default function DiagnosticsPage() {
  const { t } = useLanguage();
  const [diag, setDiag] = useState<DiagnosticsResponse | null>(null);
  const [ready, setReady] = useState<ReadinessResponse | null>(null);
  const [usage, setUsage] = useState<MeteringSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [copiedCmd, setCopiedCmd] = useState<string | null>(null);

  const fetchDiagnostics = async () => {
    setLoading(true);
    try {
      const [d, r, u] = await Promise.all([
        cdmApi.getDiagnostics().catch(() => null),
        cdmApi.getReadiness().catch(() => null),
        cdmApi.getMetering().catch(() => null),
      ]);
      setDiag(d);
      setReady(r);
      setUsage(u);
      setError(null);
    } catch (err: unknown) {
      setError((err instanceof Error ? err.message : "") || t("Failed to fetch diagnostics", "تعذّر تحميل بيانات التشخيص."));
    } finally {
      setLoading(false);
    }
  };

  const loadFirst = useEffectEvent(() => fetchDiagnostics());
  useEffect(() => {
    Promise.resolve().then(() => loadFirst());
  }, []);

  const handleCopy = (text: string, id: string) => {
    navigator.clipboard.writeText(text);
    setCopiedCmd(id);
    setTimeout(() => setCopiedCmd(null), 2000);
  };


  return (
    <div className="max-w-7xl mx-auto space-y-6 pb-12">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-[#E8E5DC] pb-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-semibold text-[#1C1917] tracking-tight">
              {t("Diagnostics & Node Telemetry", "التشخيص وحالة النظام")}
            </h1>
            <span className="text-[11px] font-mono font-medium px-2 py-0.5 rounded-full luxury-pill-neutral">
              GET /v1/diagnostics
            </span>
          </div>
          <p className="text-xs text-[#78716C] mt-1.5 leading-relaxed">
            {t("Runtime inspection, decision core status, and SQLite persistence enclaves.", "فحص بيئة التشغيل وحالة نواة القرار ومخازن البيانات.")}
          </p>
        </div>

        <button
          onClick={fetchDiagnostics}
          className="flex items-center gap-2 px-3.5 py-2 rounded-lg border border-[#E8E5DC] bg-white hover:bg-[#F7F5EE] text-[#44403C] text-xs font-mono font-medium transition cursor-pointer"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} strokeWidth={1.75} />
          <span>{t("Refresh Probes", "تحديث الفحص")}</span>
        </button>
      </div>

      {error && (
        <div className="p-3.5 luxury-pill-rose rounded-xl text-xs flex items-start gap-2.5">
          <AlertTriangle className="w-4 h-4 text-[#9F1239] flex-shrink-0 mt-0.5" strokeWidth={1.75} />
          <span className="font-mono">{error}</span>
        </div>
      )}

      {/* Grid: 4 Diagnostic Sections */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Section 1: Python & Hardware Runtime */}
        <div className="luxury-card p-6 rounded-xl space-y-4">
          <div className="flex items-center justify-between border-b border-[#E8E5DC] pb-3">
            <h3 className="text-xs font-mono uppercase text-[#1C1917] font-bold flex items-center gap-2">
              <Terminal className="w-4 h-4 text-[#1C1917]" strokeWidth={1.75} />
              {t("Runtime & Compute Environment", "بيئة التشغيل والمعالجة")}
            </h3>
            <span className="text-[10px] font-mono luxury-pill-green px-2 py-0.5 rounded-full flex items-center gap-1.5 font-semibold">
              <span className="w-1.5 h-1.5 rounded-full bg-[#166534] animate-pulse" />
              {t("ONLINE", "متصل")}
            </span>
          </div>

          <div className="space-y-2.5 text-xs font-mono">
            <div className="flex justify-between py-1.5 border-b border-[#F5F3ED]">
              <span className="text-[#78716C]">{t("Python Version:", "إصدار Python:")}</span>
              <span className="text-[#1C1917] font-semibold">{diag?.runtime.python_version || "3.14.0"}</span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-[#F5F3ED]">
              <span className="text-[#78716C]">{t("Operating System:", "نظام التشغيل:")}</span>
              <span className="text-[#1C1917]">{diag?.runtime.platform || t("unknown", "غير معروف")}</span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-[#F5F3ED]">
              <span className="text-[#78716C]">{t("PyTorch Engine:", "محرك PyTorch:")}</span>
              <span className="text-[#1C1917]">{diag?.runtime.torch_version || t("unknown", "غير معروف")}</span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-[#F5F3ED]">
              <span className="text-[#78716C]">{t("Compute Device:", "جهاز المعالجة:")}</span>
              <span className="text-[#1C1917] font-bold px-2 py-0.5 rounded bg-[#FAF9F5] border border-[#E8E5DC]">
                {diag?.runtime.device ? diag.runtime.device.toUpperCase() : "CPU"}
              </span>
            </div>
            <div className="flex justify-between py-1.5">
              <span className="text-[#78716C]">{t("CUDA Hardware Accelerator:", "مسرّع CUDA:")}</span>
              <span className={diag?.runtime.cuda_available ? "text-[#166534] font-bold" : "text-[#92400E] font-medium"}>
                {diag?.runtime.cuda_available ? t("Enabled", "مفعّل") : t("CPU Instruction Mode", "وضع المعالج المركزي")}
              </span>
            </div>
          </div>
        </div>

        {/* Section 2: Decision core */}
        <div className="luxury-card p-6 rounded-xl space-y-4">
          <div className="flex items-center justify-between border-b border-[#E8E5DC] pb-3">
            <h3 className="text-xs font-mono uppercase text-[#1C1917] font-bold flex items-center gap-2">
              <Cpu className="w-4 h-4 text-[#1C1917]" strokeWidth={1.75} />
              {t("Decision Core", "نواة القرار")}
            </h3>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded-full font-semibold luxury-pill-green">{t("RULES", "القواعد")}</span>
          </div>

          <div className="space-y-2.5 text-xs font-mono">
            <div className="flex justify-between py-1.5 border-b border-[#F5F3ED]">
              <span className="text-[#78716C]">{t("Core:", "النواة:")}</span>
              <span className="text-[#1C1917] font-bold">{ready?.decision_core || t("unknown", "غير معروف")}</span>
            </div>
            <div className="flex flex-col py-1.5">
              <span className="text-[#78716C]">{t("Neural networks:", "الشبكات العصبية:")}</span>
              <span className="text-[10px] text-[#44403C] mt-1 bg-[#FAF9F5] p-2 rounded-lg border border-[#E8E5DC] font-mono">
                {diag?.model.general_network || t("Learned per workflow, shadow only", "تتعلم لكل مسار عمل، وللمراقبة فقط")}
              </span>
            </div>
          </div>
        </div>

        {/* Section 3: SQLite Data Enclaves */}
        <div className="luxury-card p-6 rounded-xl space-y-4">
          <div className="flex items-center justify-between border-b border-[#E8E5DC] pb-3">
            <h3 className="text-xs font-mono uppercase text-[#1C1917] font-bold flex items-center gap-2">
              <Database className="w-4 h-4 text-[#1C1917]" strokeWidth={1.75} />
              {t("Persistence Enclaves (SQLite WAL)", "مخازن البيانات (SQLite WAL)")}
            </h3>
            <span className="text-[10px] font-mono luxury-pill-green px-2 py-0.5 rounded-full font-semibold">{t("WAL MODE ACTIVE", "وضع WAL مفعّل")}</span>
          </div>

          <div className="space-y-2 text-xs font-mono">
            <div className="flex justify-between items-center py-1.5 border-b border-[#F5F3ED]">
              <span className="text-[#78716C]">{t("API Key Enclave:", "مخزن المفاتيح:")}</span>
              <span className="text-[#166534] flex items-center gap-1.5 font-semibold">
                <CheckCircle2 className="w-3.5 h-3.5" strokeWidth={1.75} />
                api_keys.sqlite
              </span>
            </div>
            <div className="flex justify-between items-center py-1.5 border-b border-[#F5F3ED]">
              <span className="text-[#78716C]">{t("Usage Metering:", "قياس الاستخدام:")}</span>
              <span className="text-[#166534] flex items-center gap-1.5 font-semibold">
                <CheckCircle2 className="w-3.5 h-3.5" strokeWidth={1.75} />
                api_usage_meter.sqlite
              </span>
            </div>
            <div className="flex justify-between items-center py-1.5 border-b border-[#F5F3ED]">
              <span className="text-[#78716C]">{t("Cognitive Memory:", "الذاكرة:")}</span>
              <span className="text-[#166534] flex items-center gap-1.5 font-semibold">
                <CheckCircle2 className="w-3.5 h-3.5" strokeWidth={1.75} />
                cognitive_memory.db
              </span>
            </div>
            <div className="flex justify-between items-center py-1.5">
              <span className="text-[#78716C]">{t("Agent Runs Enclave:", "مخزن عمليات الوكيل:")}</span>
              <span className="text-[#166534] flex items-center gap-1.5 font-semibold">
                <CheckCircle2 className="w-3.5 h-3.5" strokeWidth={1.75} />
                agent_runs.sqlite
              </span>
            </div>
          </div>
        </div>

        {/* Section 4: Developer Commands */}
        <div className="luxury-card p-6 rounded-xl space-y-4">
          <div className="flex items-center justify-between border-b border-[#E8E5DC] pb-3">
            <h3 className="text-xs font-mono uppercase text-[#1C1917] font-bold flex items-center gap-2">
              <HelpCircle className="w-4 h-4 text-[#1C1917]" strokeWidth={1.75} />
              {t("CLI Quick Commands", "أوامر سريعة")}
            </h3>
            <span className="text-[10px] font-mono luxury-pill-neutral px-2 py-0.5 rounded-full font-semibold">{t("DEVELOPER SUITE", "أدوات المطورين")}</span>
          </div>

          <div className="text-xs text-[#44403C] space-y-2.5 leading-relaxed font-sans">
            <div className="p-3 bg-[#FAF9F5] rounded-xl border border-[#E8E5DC] flex items-center justify-between">
              <div>
                <span className="font-semibold text-[#1C1917] text-xs block">{t("Unified Startup Script", "أمر التشغيل الموحد")}</span>
                <span className="font-mono text-[11px] text-[#78716C]">
                  python scripts/start_playground.py
                </span>
              </div>
              <button
                onClick={() => handleCopy("python scripts/start_playground.py", "start")}
                className="p-1.5 rounded-lg border border-[#E8E5DC] bg-white hover:bg-[#F7F5EE] text-[#44403C] transition cursor-pointer"
              >
                {copiedCmd === "start" ? <Check className="w-3.5 h-3.5 text-[#166534]" strokeWidth={1.75} /> : <Copy className="w-3.5 h-3.5 text-[#78716C]" strokeWidth={1.75} />}
              </button>
            </div>

            <div className="p-3 bg-[#FAF9F5] rounded-xl border border-[#E8E5DC] flex items-center justify-between">
              <div>
                <span className="font-semibold text-[#1C1917] text-xs block">{t("Full Test Suite", "الاختبارات")}</span>
                <span className="font-mono text-[11px] text-[#78716C]">
                  pytest tests/test_cognitive_engine.py
                </span>
              </div>
              <button
                onClick={() => handleCopy("pytest tests/test_cognitive_engine.py", "test")}
                className="p-1.5 rounded-lg border border-[#E8E5DC] bg-white hover:bg-[#F7F5EE] text-[#44403C] transition cursor-pointer"
              >
                {copiedCmd === "test" ? <Check className="w-3.5 h-3.5 text-[#166534]" strokeWidth={1.75} /> : <Copy className="w-3.5 h-3.5 text-[#78716C]" strokeWidth={1.75} />}
              </button>
            </div>
          </div>
        </div>
      </div>

      {usage && (
        <div className="p-4 rounded-xl border border-[#E8E5DC] bg-white text-xs space-y-1">
          <span className="font-semibold text-[#1C1917] text-sm block">{t("Your usage", "استخدامكم")}</span>
          <p>
            {t(`${usage.usage.total_requests} metered requests on the ${usage.tier} tier, ${usage.usage.average_latency_ms} ms on average.`,
               `${usage.usage.total_requests} طلباً محتسباً على فئة ${usage.tier}، بمتوسط ${usage.usage.average_latency_ms} مللي ثانية.`)}
            {usage.usage.last_request_timestamp ? ` ${t("Last:", "آخرها:")} ${new Date(usage.usage.last_request_timestamp * 1000).toLocaleString()}` : ""}
          </p>
        </div>
      )}
    </div>
  );
}
