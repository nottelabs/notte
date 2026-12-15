import { BrandLogo } from "@/components/BrandLogo";
import { tabLogos } from "@/lib/logos";
import {
  ListChecks, RotateCcw, Users, KeyRound, Smartphone, AppWindow, PanelsTopLeft, Scaling, House, CircleHelp, Info, Rocket, MousePointerClick, TvMinimal, SquareAsterisk, Waypoints, Download, ShieldCheck, Eye,
  SquareFunction, LifeBuoy, LayoutGrid, Bot, Webhook, TriangleAlert, FileText, Clock, Activity, BookOpen, Box, Bug, Code, Cpu, CreditCard, Database, Globe, Layers, Lock, Monitor, Sparkles, Table2, Terminal, Wallet, Workflow, Wrench, Tag, Gauge, Github, Slack, Twitter, Linkedin, Star, Award, Youtube, History, type LucideIcon,
} from "lucide-react";

const ICONS: Record<string, LucideIcon> = {
  "list-checks": ListChecks, retry: RotateCcw, users: Users, key: KeyRound, phone: Smartphone, "app-window": AppWindow, panels: PanelsTopLeft, resize: Scaling,
  home: House, question: CircleHelp, info: Info, rocket: Rocket, pointer: MousePointerClick, sessions: TvMinimal,
  auth: SquareAsterisk, proxies: Waypoints, fetch: Download, shield: ShieldCheck, eye: Eye, function: SquareFunction, help: LifeBuoy,
  grid: LayoutGrid, robot: Bot, api: Webhook, alert: TriangleAlert, clock: Clock, lock: Lock, database: Database, globe: Globe, table: Table2, sparkles: Sparkles, code: Code, box: Box, layers: Layers, monitor: Monitor, workflow: Workflow, cpu: Cpu, activity: Activity, card: CreditCard, wrench: Wrench, terminal: Terminal, book: BookOpen, wallet: Wallet, bug: Bug, tag: Tag, gauge: Gauge, filetext: FileText, github: Github, slack: Slack, x: Twitter, linkedin: Linkedin, star: Star, award: Award, youtube: Youtube, history: History,
};

export function Icon({ name, logo, size = 16 }: { name?: string; logo?: string; size?: number }) {
  if (logo) return <BrandLogo file={logo} />;
  if (name === "python" || name === "typescript") return <BrandLogo file={name === "python" ? tabLogos.Python : tabLogos.TypeScript} />;
  if (name === "mcp") return <BrandLogo file={tabLogos.MCP} />;
  if (name === "agents") return <BrandLogo file="agents" />;
  const C = (name && ICONS[name]) || FileText;
  return <C size={size} aria-hidden />;
}
