import type { ArtifactLink, JobView, MannequinInfo, QualityReport } from "@/lib/types";

type ErrorBody = {
  code?: string;
  message?: string;
};

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

export async function getMannequins(): Promise<MannequinInfo[]> {
  return readJson<MannequinInfo[]>("/api/v1/mannequins");
}

export async function getJobs(): Promise<JobView[]> {
  return readJson<JobView[]>("/api/v1/jobs");
}

export async function createJob(form: FormData): Promise<JobView> {
  return readJson<JobView>("/api/v1/jobs", { method: "POST", body: form });
}

export async function getResults(jobId: string): Promise<ArtifactLink[]> {
  const body = await readJson<{ artifacts: ArtifactLink[] }>(`/api/v1/jobs/${jobId}/results`);
  return body.artifacts;
}

export async function getQualityReport(jobId: string): Promise<QualityReport> {
  return readJson<QualityReport>(`/api/v1/jobs/${jobId}/quality-report`);
}

export async function submitReview(jobId: string, status: string, note: string): Promise<JobView> {
  return readJson<JobView>(`/api/v1/jobs/${jobId}/review`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status, note }),
  });
}

async function readJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  const text = await response.text();
  const payload = text ? (JSON.parse(text) as T & ErrorBody) : ({} as T & ErrorBody);
  if (!response.ok) {
    throw new ApiError(payload.message || "The request failed.", response.status);
  }
  return payload;
}
