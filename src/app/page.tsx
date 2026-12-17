import { getLedger, getSnapshot } from "@/lib/data";
import { buildView } from "@/lib/view";
import OracleApp from "@/components/OracleApp";
import { MODE_IDS } from "@/lib/modes";

export const dynamic = "force-dynamic";

export default async function Home({ searchParams }: { searchParams: Promise<{ mode?: string }> }) {
  const [snap, ledger, sp] = await Promise.all([getSnapshot(), getLedger(), searchParams]);
  const mode = MODE_IDS.find((m) => m === sp.mode);
  return <OracleApp data={buildView(snap, ledger)} initialMode={mode} />;
}
