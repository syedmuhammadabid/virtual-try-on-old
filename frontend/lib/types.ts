export type JobStatus = "failed" | "review_required" | "succeeded";

export type JobView = {
  id: string;
  status: JobStatus;
  provider: string;
  mannequin_id: string;
  category: string | null;
  product_name: string;
  error: { code: string; message: string } | null;
  review: { status: string; note: string } | null;
};

export type MannequinInfo = {
  id: string;
  label: string;
  width: number;
  height: number;
  available: boolean;
};

export type ArtifactLink = {
  role: string;
  filename: string;
  url: string;
};

export type QualityCheck = {
  name: string;
  status: "PASS" | "FAIL" | "REVIEW_REQUIRED";
  detail: string;
};

export type QualityReport = {
  machine_status: string;
  visual_status: string;
  review_status: string;
  synthetic_fixture: boolean;
  checks: QualityCheck[];
};

export const CATEGORIES = [
  { id: "polo", label: "Polo shirt" },
  { id: "half_zip", label: "Half-zip midlayer" },
  { id: "hoodie", label: "Hoodie" },
  { id: "cargo", label: "Cargo pants" },
  { id: "jogger", label: "Jogger pants" },
  { id: "trousers", label: "Trousers" },
  { id: "shorts", label: "Shorts" },
  { id: "belt", label: "Belt" },
  { id: "socks", label: "Socks" },
  { id: "cap", label: "Cap" },
  { id: "beanie", label: "Beanie" },
  { id: "tops", label: "Tops (family)" },
  { id: "bottoms", label: "Bottoms (family)" },
] as const;

export const PROVIDERS = [
  { id: "none", label: "None" },
  { id: "fashn_tryon_max", label: "FASHN Try-On Max (paid, disabled)" },
  { id: "fashn_vton_15", label: "FASHN VTON v1.5 (not loaded)" },
  { id: "leffa", label: "Leffa (not loaded)" },
] as const;
