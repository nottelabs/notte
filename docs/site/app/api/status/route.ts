export const dynamic = "force-dynamic";

type StatusItem = {
  type: string;
  id: string;
  attributes: { name?: string; status_page_section_id?: number; status?: string };
};

function docsStatus(items: StatusItem[]) {
  const incidents = ["downtime", "degraded", "maintenance"];
  const selected = ["Core APIs", "Product websites"].flatMap(name => {
    const section = items.find(item => item.type === "status_page_section" && item.attributes.name === name);
    if (!section) return ["unknown"];
    const monitored = items
      .filter(item => item.type === "status_page_resource" && String(item.attributes.status_page_section_id) === section.id)
      .map(item => item.attributes.status)
      .filter(status => status !== "not_monitored");
    return monitored.length ? monitored : ["unknown"];
  });
  if (selected.every(status => status === "operational")) return "operational";
  return incidents.find(state => selected.includes(state)) ?? "unknown";
}

export async function GET() {
  try {
    const response = await fetch("https://status.notte.cc/index.json", {
      signal: AbortSignal.timeout(5000),
      cache: "no-store",
    });
    if (response.ok) {
      const state = docsStatus((await response.json()).included);
      if (state !== "unknown") {
        return Response.json({ state }, { headers: { "Cache-Control": "public, max-age=30, s-maxage=60" } });
      }
    }
  } catch {
    // The link still works when the status provider cannot be reached.
  }
  return Response.json({ state: "unknown" }, { headers: { "Cache-Control": "no-store" } });
}
