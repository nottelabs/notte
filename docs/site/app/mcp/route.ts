// Keep a migration message at the old docs-only endpoint for existing clients.
export function GET() {
  return new Response("The documentation MCP has retired. Read https://docs.notte.cc/llms.txt for the Markdown index.\n", {
    status: 410,
    headers: { "Cache-Control": "no-store" },
  });
}

export const POST = GET;
