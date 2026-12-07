"use client";

export default function Error({
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-4 px-6 py-16">
      <h1 className="text-2xl font-semibold">The page could not be shown.</h1>
      <button
        className="w-fit rounded-md bg-stone-900 px-4 py-2 text-sm text-white"
        onClick={reset}
        type="button"
      >
        Try again
      </button>
    </main>
  );
}
