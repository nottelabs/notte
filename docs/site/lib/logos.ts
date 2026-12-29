// Product marks from the console's McpHostLogos and the original Notte integration directory.
const pageLogos: Record<string, string> = {
  "control/playwright-vs-notte": "playwright.svg",
  "stealth/cloudflare-web-bot-auth": "cloudflare.svg",
  "integrations/secret-proxy": "mono/notte.svg",
  "control/cdp": "playwright.svg",
  "control/puppeteer": "puppeteer.svg",
  "integrations/agent-browser": "mono/vercel.svg",
  "integrations/selenium": "selenium.svg",
  "integrations/browser-use": "browser-use.png",
  "integrations/stagehand": "mono/stagehand.svg",
  "mcp": "mono/mcp.svg",
  "reference/mcp-tools": "mono/mcp.svg",
  "integrations/claude-code": "claude.svg",
  "integrations/codex": "mono/codex.svg",
  "integrations/cursor": "mono/cursor.svg",
  "integrations/windsurf": "mono/windsurf.svg",
  "integrations/claude-managed-agents": "claude.svg",
  "integrations/replit": "replit.svg",
  "integrations/docker-sandboxes": "docker.svg",
  "integrations/agent37": "mono/agent37.svg",
  "integrations/boat": "boat.svg",
  "integrations/boxd": "boxd.png",
  "integrations/daytona": "daytona.png",
  "integrations/e2b": "e2b.jpg",
  "integrations/smolmachines": "mono/smolmachines.svg",
  "integrations/langchain": "langchain.svg",
  "integrations/deepagents": "langchain.svg",
  "integrations/crewai": "crewai.svg",
  "integrations/agno": "agno.png",
  "integrations/openai-agents": "mono/openai.svg",
  "integrations/google-adk": "google.svg",
  "integrations/vercel-ai-sdk": "mono/vercel.svg",
  "integrations/mastra": "mastra.png",
  "integrations/inngest-agentkit": "inngest.png",
  "integrations/openclaw": "openclaw.jpg",
  "integrations/hermes": "hermes.webp",
  "integrations/prime-intellect": "primeintellect.jpg",
  "integrations/claude-agents": "claude.svg",
  "integrations/eve": "mono/vercel.svg",
  "integrations/fx": "fx.png",
  "integrations/openai-computer-use": "mono/openai.svg",
  "integrations/claude-computer-use": "mono/anthropic.svg",
  "integrations/gemini-computer-use": "gemini.svg",
  "integrations/openagi": "openagi.png",
  "integrations/tzafon": "tzafon.png",
  "integrations/trigger": "trigger.jpg",
  "integrations/n8n": "n8n.svg",
  "integrations/github-actions": "githubactions.svg",
  "integrations/temporal": "mono/temporal.svg",
  "integrations/val-town": "valtown.png",
  "integrations/pipedream": "pipedream.jpg",
  "integrations/runanywhere": "runanywhere.png",
  "integrations/watsonx": "ibm.jpg",
  "integrations/braintrust": "braintrust.png",
  "integrations/laminar": "laminar.png",
  "integrations/traceroot": "mono/traceroot.png",
  "integrations/agentcard": "agentcard.svg",
  "integrations/stripe-link": "stripe.svg",
  "secret-proxies/evervault": "evervault.png",
  "secret-proxies/vgs": "vgs.png",
  "integrations/box": "box.svg",
  "integrations/agentmail": "agentmail.png",
  "integrations/mongodb": "mongodb.svg",
  "integrations/e2e": "e2e.png",
  "integrations/onepassword": "1password.svg", // pragma: allowlist secret
  "integrations/bitwarden": "bitwarden.svg",
  "integrations/terraform": "terraform.svg",
  "reference/python": "python.svg",
  "reference/typescript": "typescript.svg",
  "get-started/agent-setup": "agents"
};

export const tabLogos: Record<string, string> = {
  cURL: "mono/curl.svg",
  "Coding agent": "agents",
  "Claude Code": "claude.svg",
  "Claude Desktop": "claude.svg",
  Codex: "mono/codex.svg",
  Cursor: "mono/cursor.svg",
  MCP: "mono/mcp.svg",
  Python: "python.svg",
  TypeScript: "typescript.svg",
};

const hosts: Record<string, string> = {
  "github.com": "mono/github.svg",
  "join.slack.com": "mono/slack.svg",
  "x.com": "mono/x.svg",
  "www.linkedin.com": "linkedin.svg",
  "www.ycombinator.com": "ycombinator.svg",
  "www.trustpilot.com": "trustpilot.svg",
  "www.producthunt.com": "producthunt.svg",
  "www.youtube.com": "youtube.svg",
};

export function logoForPage(path: string): string | undefined {
  const key = path.replace(/^\/docs\//, "").split(/[?#]/)[0];
  const sdk = key.match(/^reference\/(python|typescript)(?:\/|$)/);
  return pageLogos[sdk ? `reference/${sdk[1]}` : key];
}

export function logoForLink(href: string): string | undefined {
  const host = href.match(/^https?:\/\/([^/]+)/)?.[1];
  return host ? hosts[host] : logoForPage(href);
}

export function logoProps(file: string) {
  return {
    src: `/logos/${file}`,
    alt: "",
    className: file.startsWith("mono/") ? "brand-icon monochrome" : "brand-icon",
  };
}
