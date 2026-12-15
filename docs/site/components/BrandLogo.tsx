import { logoProps, tabLogos } from "@/lib/logos";

export function BrandLogo({ file }: { file?: string }) {
  if (!file) return null;
  if (file === "agents") {
    return (
      <span className="agent-logos" aria-hidden="true">
        {["Claude Code", "Codex", "Cursor"].map(name => (
          <img key={name} {...logoProps(tabLogos[name])} alt="" />
        ))}
      </span>
    );
  }
  return <img {...logoProps(file)} alt="" />;
}
