import { getSnapshot } from "@/lib/data";
import { buildView } from "@/lib/view";
import OracleApp from "@/components/OracleApp";

export const dynamic = "force-dynamic";

export default async function Home() {
  const snap = await getSnapshot();
  return <OracleApp data={buildView(snap)} />;
}
