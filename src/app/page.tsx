import { getLedger, getSnapshot } from "@/lib/data";
import { buildView } from "@/lib/view";
import OracleApp from "@/components/OracleApp";

export const dynamic = "force-dynamic";

export default async function Home() {
  const [snap, ledger] = await Promise.all([getSnapshot(), getLedger()]);
  return <OracleApp data={buildView(snap, ledger)} />;
}
