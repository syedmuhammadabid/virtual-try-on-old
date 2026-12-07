"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import {
  ApiError,
  createJob,
  getJobs,
  getMannequins,
  getQualityReport,
  getResults,
  submitReview,
} from "@/lib/api";
import { CATEGORIES, PROVIDERS } from "@/lib/types";
import type { ArtifactLink, JobView, MannequinInfo, QualityReport } from "@/lib/types";
import { zipStored } from "@/lib/zip";

type Background = "checker" | "light" | "dark";

export function Workflow() {
  const [mannequins, setMannequins] = useState<MannequinInfo[]>([]);
  const [history, setHistory] = useState<JobView[]>([]);
  const [mannequinId, setMannequinId] = useState("men");
  const [category, setCategory] = useState("polo");
  const [provider, setProvider] = useState("none");
  const [garment, setGarment] = useState<File | null>(null);
  const [details, setDetails] = useState<File[]>([]);
  const [job, setJob] = useState<JobView | null>(null);
  const [artifacts, setArtifacts] = useState<ArtifactLink[]>([]);
  const [report, setReport] = useState<QualityReport | null>(null);
  const [previews, setPreviews] = useState<Record<string, string>>({});
  const [background, setBackground] = useState<Background>("checker");
  const [zoom, setZoom] = useState(1);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const refreshHistory = useCallback(async () => {
    setHistory(await getJobs());
  }, []);

  useEffect(() => {
    void Promise.all([getMannequins(), getJobs()])
      .then(([loadedMannequins, loadedJobs]) => {
        setMannequins(loadedMannequins);
        setHistory(loadedJobs);
        if (loadedMannequins[0]) {
          setMannequinId(loadedMannequins[0].id);
        }
      })
      .catch((error: unknown) => {
        setLoadError(error instanceof Error ? error.message : "The API is not reachable.");
      });
  }, []);

  useEffect(() => {
    return () => {
      for (const url of Object.values(previews)) {
        URL.revokeObjectURL(url);
      }
    };
  }, [previews]);

  async function openJob(next: JobView) {
    setJob(next);
    setReport(null);
    setArtifacts([]);
    setPreviews((current) => {
      for (const url of Object.values(current)) {
        URL.revokeObjectURL(url);
      }
      return {};
    });
    if (next.status === "failed") {
      return;
    }
    const links = await getResults(next.id);
    setArtifacts(links);
    const images = links.filter((item) => item.role !== "quality_report");
    const urls: Record<string, string> = {};
    await Promise.all(
      images.map(async (item) => {
        const response = await fetch(item.url);
        urls[item.role] = URL.createObjectURL(await response.blob());
      }),
    );
    setPreviews(urls);
    if (links.some((item) => item.role === "quality_report")) {
      setReport(await getQualityReport(next.id));
    }
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);
    if (!garment) {
      setFormError("Choose one garment image.");
      return;
    }
    const body = new FormData();
    body.set("garment", garment);
    body.set("mannequin_id", mannequinId);
    body.set("category", category);
    body.set("provider", provider);
    for (const detail of details) {
      body.append("details", detail);
    }
    setBusy(true);
    try {
      const created = await createJob(body);
      await openJob(created);
      await refreshHistory();
    } catch (error: unknown) {
      setFormError(error instanceof ApiError ? error.message : "The job could not be created.");
    } finally {
      setBusy(false);
    }
  }

  async function downloadRole(role: string) {
    const artifact = artifacts.find((item) => item.role === role);
    const url = previews[role];
    if (!artifact || !url) {
      return;
    }
    triggerDownload(url, artifact.filename);
  }

  async function downloadAll() {
    const files = await Promise.all(
      artifacts
        .filter((item) => item.role !== "quality_report")
        .map(async (item) => {
          const response = await fetch(item.url);
          return { name: item.filename, data: new Uint8Array(await response.arrayBuffer()) };
        }),
    );
    if (files.length === 0 || !job) {
      return;
    }
    const zipped = zipStored(files);
    const bytes = zipped.buffer.slice(zipped.byteOffset, zipped.byteOffset + zipped.byteLength) as ArrayBuffer;
    const url = URL.createObjectURL(new Blob([bytes], { type: "application/zip" }));
    triggerDownload(url, `${job.product_name}_outputs.zip`);
    URL.revokeObjectURL(url);
  }

  async function review(status: "PASS" | "FAIL" | "REVIEW_REQUIRED") {
    if (!job) {
      return;
    }
    const updated = await submitReview(job.id, status, "");
    setJob(updated);
    await refreshHistory();
  }

  const selectedMannequin = mannequins.find((item) => item.id === mannequinId);

  return (
    <main className="mx-auto flex max-w-6xl flex-col gap-8 px-4 py-8 sm:px-6">
      <header className="flex flex-col gap-2">
        <p className="text-sm font-medium uppercase tracking-wide text-stone-500">Assessment workflow</p>
        <h1 className="text-3xl font-semibold">Virtual try-on</h1>
        <p className="max-w-3xl text-stone-700">
          Upload one garment, choose the locked mannequin, and run the pipeline. Paid inference is disabled, so a
          provider that cannot run ends in a failed job.
        </p>
      </header>
      {loadError ? (
        <p className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800" role="alert">
          {loadError}
        </p>
      ) : null}
      <div className="grid gap-6 lg:grid-cols-[340px_1fr]">
        <form className="flex flex-col gap-4 rounded-lg border border-stone-200 bg-white p-4" onSubmit={onSubmit}>
          <label className="flex flex-col gap-1 text-sm font-medium">
            Mannequin
            <select
              className="rounded-md border border-stone-300 px-2 py-2 font-normal"
              data-testid="mannequin-select"
              onChange={(event) => setMannequinId(event.target.value)}
              value={mannequinId}
            >
              {mannequins.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label} ({item.width}×{item.height})
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-sm font-medium">
            Category
            <select
              className="rounded-md border border-stone-300 px-2 py-2 font-normal"
              data-testid="category-select"
              onChange={(event) => setCategory(event.target.value)}
              value={category}
            >
              {CATEGORIES.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-sm font-medium">
            Provider
            <select
              className="rounded-md border border-stone-300 px-2 py-2 font-normal"
              data-testid="provider-select"
              onChange={(event) => setProvider(event.target.value)}
              value={provider}
            >
              {PROVIDERS.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-sm font-medium">
            Garment image
            <input
              accept="image/png,image/jpeg"
              className="font-normal"
              data-testid="garment-input"
              onChange={(event) => setGarment(event.target.files?.[0] ?? null)}
              type="file"
            />
          </label>
          <label className="flex flex-col gap-1 text-sm font-medium">
            Detail images
            <input
              accept="image/png,image/jpeg"
              className="font-normal"
              data-testid="detail-input"
              multiple
              onChange={(event) => setDetails(Array.from(event.target.files ?? []))}
              type="file"
            />
          </label>
          {selectedMannequin ? (
            <p className="text-sm text-stone-600">
              Canvas {selectedMannequin.width}×{selectedMannequin.height}.{" "}
              {selectedMannequin.available ? "Reference is available." : "Reference file is missing."}
            </p>
          ) : null}
          {formError ? (
            <p className="text-sm text-red-700" role="alert">
              {formError}
            </p>
          ) : null}
          <button
            className="rounded-md bg-stone-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            data-testid="submit-job"
            disabled={busy}
            type="submit"
          >
            {busy ? "Running" : "Run try-on"}
          </button>
        </form>
        <section className="flex flex-col gap-4">
          <JobResult
            artifacts={artifacts}
            background={background}
            job={job}
            onDownload={downloadRole}
            onDownloadAll={downloadAll}
            onReview={review}
            previews={previews}
            report={report}
            setBackground={setBackground}
            setZoom={setZoom}
            zoom={zoom}
          />
          <History jobs={history} onOpen={openJob} />
        </section>
      </div>
    </main>
  );
}

function JobResult({
  job,
  artifacts,
  previews,
  report,
  background,
  zoom,
  setBackground,
  setZoom,
  onDownload,
  onDownloadAll,
  onReview,
}: {
  job: JobView | null;
  artifacts: ArtifactLink[];
  previews: Record<string, string>;
  report: QualityReport | null;
  background: Background;
  zoom: number;
  setBackground: (value: Background) => void;
  setZoom: (value: number) => void;
  onDownload: (role: string) => void;
  onDownloadAll: () => void;
  onReview: (status: "PASS" | "FAIL" | "REVIEW_REQUIRED") => void;
}) {
  if (!job) {
    return <p className="text-sm text-stone-600">Run a job to see status and outputs.</p>;
  }
  return (
    <div className="flex flex-col gap-4 rounded-lg border border-stone-200 bg-white p-4">
      <p data-testid="job-status">
        Status: <span className="font-medium">{job.status}</span>
      </p>
      {job.error ? (
        <p className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800" data-testid="job-error" role="alert">
          {job.error.code}: {job.error.message}
        </p>
      ) : null}
      {previews.mannequin ? (
        <div className="flex flex-col gap-3" data-testid="gallery">
          <div className="flex flex-wrap gap-2">
            <button className="rounded border px-2 py-1 text-sm" data-testid="background-checker" onClick={() => setBackground("checker")} type="button">
              Checkerboard
            </button>
            <button className="rounded border px-2 py-1 text-sm" data-testid="background-light" onClick={() => setBackground("light")} type="button">
              Light
            </button>
            <button className="rounded border px-2 py-1 text-sm" data-testid="background-dark" onClick={() => setBackground("dark")} type="button">
              Dark
            </button>
            <label className="flex items-center gap-2 text-sm">
              Zoom
              <input
                data-testid="zoom"
                max={3}
                min={1}
                onChange={(event) => setZoom(Number(event.target.value))}
                step={0.25}
                type="range"
                value={zoom}
              />
            </label>
          </div>
          <div className="grid gap-3 md:grid-cols-2" data-testid="side-by-side">
            <Preview label="Mannequin" src={previews.mannequin} testId="preview-mannequin" zoom={zoom} />
            {previews.transparent ? (
              <Preview
                background={background}
                label="Transparent"
                src={previews.transparent}
                testId="preview-transparent"
                zoom={zoom}
              />
            ) : null}
          </div>
          {previews.overlay ? (
            <Preview label="Overlay" src={previews.overlay} testId="preview-overlay" zoom={zoom} />
          ) : null}
          <div className="flex flex-wrap gap-2">
            {artifacts
              .filter((item) => item.role !== "quality_report")
              .map((item) => (
                <button
                  className="rounded border px-2 py-1 text-sm"
                  data-testid={`download-${item.role}`}
                  key={item.role}
                  onClick={() => onDownload(item.role)}
                  type="button"
                >
                  Download {item.filename}
                </button>
              ))}
            <button className="rounded border px-2 py-1 text-sm" data-testid="download-all" onClick={onDownloadAll} type="button">
              Download ZIP
            </button>
          </div>
        </div>
      ) : null}
      {report ? (
        <div data-testid="quality-report">
          <h2 className="text-lg font-medium">Quality report</h2>
          <p className="text-sm text-stone-600">
            Machine {report.machine_status}. Visual {report.visual_status}.
            {report.synthetic_fixture ? " This result is a synthetic fixture." : ""}
          </p>
          <ul className="mt-2 flex flex-col gap-1 text-sm">
            {report.checks.map((check) => (
              <li key={check.name}>
                {check.name}: {check.status}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {job.status !== "failed" ? (
        <div className="flex gap-2">
          <button className="rounded border px-2 py-1 text-sm" onClick={() => onReview("PASS")} type="button">
            Accept
          </button>
          <button className="rounded border px-2 py-1 text-sm" onClick={() => onReview("FAIL")} type="button">
            Reject
          </button>
        </div>
      ) : null}
    </div>
  );
}

function Preview({
  label,
  src,
  zoom,
  background = "light",
  testId,
}: {
  label: string;
  src: string;
  zoom: number;
  background?: Background;
  testId: string;
}) {
  const frame = background === "checker" ? "checker" : background === "dark" ? "bg-neutral-900" : "bg-white";
  return (
    <figure className="flex flex-col gap-2">
      <figcaption className="text-sm font-medium">{label}</figcaption>
      <div className={`max-h-80 overflow-auto rounded border border-stone-200 ${frame}`}>
        {/* The preview is a generated blob, so next/image cannot optimize it. */}
        <img alt={label} data-testid={testId} src={src} style={{ width: `${zoom * 100}%`, height: "auto" }} />
      </div>
    </figure>
  );
}

function History({ jobs, onOpen }: { jobs: JobView[]; onOpen: (job: JobView) => void }) {
  return (
    <section className="rounded-lg border border-stone-200 bg-white p-4" data-testid="history">
      <h2 className="text-lg font-medium">History</h2>
      {jobs.length === 0 ? <p className="mt-2 text-sm text-stone-600">No jobs yet.</p> : null}
      <ul className="mt-2 flex flex-col gap-2">
        {jobs.map((item) => (
          <li key={item.id}>
            <button className="text-left text-sm underline" onClick={() => onOpen(item)} type="button">
              {item.product_name} · {item.status}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function triggerDownload(url: string, filename: string) {
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
}
