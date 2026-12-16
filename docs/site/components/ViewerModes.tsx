"use client";

import { useState } from "react";
import { ArrowLeft, ArrowRight, Check, LockKeyhole, Monitor, PanelRight, RotateCw, Smartphone } from "lucide-react";

const modes = ["full", "embed", "theatre", "embed-minimal"] as const;

export function ViewerModes() {
  const [mode, setMode] = useState<typeof modes[number]>("embed");
  const [mobile, setMobile] = useState(false);
  const [steps, setSteps] = useState(false);
  const [interactive, setInteractive] = useState(true);
  const [enabled, setEnabled] = useState(false);
  const [details, setDetails] = useState(false);
  const hasSteps = mode === "full" || mode === "embed";
  const canClick = interactive && enabled;
  return (
    <figure className="viewer-demo">
      <figcaption>
        <span>Layout preview</span>
        <div className="viewer-options" role="group" aria-label="Preview viewport">
          <button aria-pressed={!mobile} onClick={() => setMobile(false)}><Monitor size={14} />Desktop</button>
          <button aria-pressed={mobile} onClick={() => setMobile(true)}><Smartphone size={14} />Mobile</button>
        </div>
      </figcaption>
      <div role="group" aria-label="Preview viewer modes" className="viewer-options">
        {modes.map(value => (
          <button key={value} aria-pressed={value === mode} onClick={() => {
            setMode(value);
            setSteps(false);
            setEnabled(false);
          }}>{value}</button>
        ))}
      </div>
      <div className="viewer-frame" data-mobile={mobile}>
        {hasSteps && <div className="viewer-heading">
          {mode === "full" && <>
            <img className="only-light" src="/notte-mark.svg" alt="" width="16" />
            <img className="only-dark" src="/notte-mark-white.svg" alt="" width="16" />
            Browser session
          </>}
          <button aria-expanded={steps} onClick={() => setSteps(!steps)}>
            <PanelRight size={14} />{steps ? "Hide steps" : "Show steps"}
          </button>
        </div>}
        <div className="viewer-workspace">
          <div className="viewer-window">
            {mode !== "embed-minimal" && <div className="viewer-address" aria-hidden="true">
              <ArrowLeft size={13} /><ArrowRight size={13} /><RotateCw size={12} />
              <span><LockKeyhole size={11} /> example.com</span>
            </div>}
            <div className="viewer-site">
              <strong>Example Domain</strong>
              <span /><span />
              {details && <p>This is a sample page inside the viewer.</p>}
              <button disabled={!canClick} onClick={() => setDetails(!details)}>
                {details ? "Show less" : "Learn more"}
              </button>
              {interactive && !enabled &&
                <button className="viewer-unlock" onClick={() => setEnabled(true)}>
                  <span>Click to interact</span>
                </button>}
            </div>
          </div>
          {hasSteps && steps && <div className="viewer-steps">
            <strong>Steps</strong>
            {["Open page", "Read page"].map(step => <span key={step}><Check size={13} />{step}</span>)}
          </div>}
        </div>
      </div>
      <div className="viewer-settings">
        <button role="switch" aria-checked={interactive} onClick={() => {
          setInteractive(!interactive);
          setEnabled(false);
        }}><span aria-hidden="true" />Interactive</button>
        <code>mode={mode}&amp;interactive={interactive ? 1 : 0}</code>
      </div>
    </figure>
  );
}
