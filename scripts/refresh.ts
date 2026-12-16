import fs from "node:fs/promises";
import path from "node:path";
import { refreshCore, refreshSentiment, type Snapshot } from "../src/lib/data";

async function main() {
  const seedPath = path.join(__dirname, "../src/data/seed.json");
  const prev = JSON.parse(await fs.readFile(seedPath, "utf8")) as Snapshot;
  let snap = await refreshCore(prev.teams && Object.keys(prev.teams).length ? prev : null);
  console.log("core ok", Object.keys(snap.teams).length, "teams");
  if (!process.argv.includes("--skip-sentiment")) {
    snap = await refreshSentiment(snap).catch((e) => {
      console.warn("sentiment failed", e.message);
      return { ...snap, sentiment: prev.sentiment, sentimentUpdatedAt: prev.sentimentUpdatedAt };
    });
  } else {
    snap = { ...snap, sentiment: prev.sentiment, sentimentUpdatedAt: prev.sentimentUpdatedAt };
  }
  await fs.writeFile(seedPath, JSON.stringify(snap, null, 1));
  console.log("wrote seed; sentiment:", snap.sentiment?.source, snap.sentiment?.windowEnd);
}
main();
