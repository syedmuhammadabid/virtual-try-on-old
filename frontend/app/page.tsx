export default function HomePage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col gap-6 px-6 py-16">
      <p className="text-sm font-medium uppercase tracking-wide text-stone-500">
        Phase 1 shell
      </p>
      <h1 className="text-3xl font-semibold">Virtual try-on</h1>
      <p className="text-lg leading-relaxed text-stone-700">
        The assessment workflow is not available yet. This page confirms the
        Next.js shell. Garment upload, mannequin selection, and results arrive
        in a later phase.
      </p>
      <dl className="grid gap-4 rounded-lg border border-stone-200 bg-white p-5 text-sm">
        <div>
          <dt className="font-medium">Mannequin</dt>
          <dd className="text-stone-600">
            assets/00_mannequin/men_mannequin.png, 1122 by 1402
          </dd>
        </div>
        <div>
          <dt className="font-medium">Inference</dt>
          <dd className="text-stone-600">
            Paid APIs are disabled. No local model is loaded, so this shell
            cannot generate an image.
          </dd>
        </div>
      </dl>
    </main>
  );
}
